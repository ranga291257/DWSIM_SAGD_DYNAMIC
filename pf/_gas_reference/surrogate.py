"""Phase 5: neural-network surrogate of the DWSIM flash, exported to CasADi.

Run from the project folder:  python -m pf.surrogate          (train, second round, report)
                              python -m pf.surrogate report   (report from the saved models only)
Reads out/doe_<fluid>.parquet. Writes models/surrogate_<fluid>.json, out/doe_<fluid>_round2.parquet,
out/surrogate_report.md and out/surrogate_<fluid>.png.

Design
  - Small tanh networks (scikit-learn), so every output is smooth in pressure, temperature and composition.
  - One network gives the three phase mass fractions. A smooth "keep positive, then divide by the sum"
    step makes them non-negative and sum to one. There is no hard phase switch anywhere.
  - Density and enthalpy of each phase come from separate networks trained only where that phase exists.
  - Mixture density and enthalpy have their own network (used for valves: inlet density, constant enthalpy).
  - Outside the sampled envelope the surrogate is not used: `Surrogate.flash` calls DWSIM and counts the call.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

from pf.doe import C, FLUIDS, OUT, PHASES, ROOT, envelope_text, window

MODELS = ROOT / "models"
EPS = 1e-3            # smoothing width of the "keep positive" step on phase fractions
TEST_SHARE = 0.15
HEADS = {             # head: (targets, layer sizes)
    # Frac head widened after review: phase-split max errors at dew/bubble drove the slug level miss (L3).
    "frac": (["gas_mass", "cond_mass", "water_mass"], (96, 96)),
    "gas": (["log_gas_rho", "gas_h"], (48, 48)),
    "cond": (["cond_rho", "cond_h"], (64, 64)),
    "water": (["water_rho", "water_h"], (32, 32)),
    "mix": (["log_mix_rho", "mix_h"], (64, 64)),
}
UNITS = {"gas_mass": "mass fraction", "cond_mass": "mass fraction", "water_mass": "mass fraction",
         "gas_rho": "% of value", "cond_rho": "% of value", "water_rho": "% of value", "mix_rho": "% of value",
         "gas_h": "kJ/kg", "cond_h": "kJ/kg", "water_h": "kJ/kg", "mix_h": "kJ/kg"}


SCALE = {"P_Pa": 1e-5, "T_K": 1.0, "z_water": 100.0, "z_slug": 100.0, "z_n2": 100.0, "x_h2s": 100.0}
_NOMINAL = {}


def nominal(name):
    """Value of a composition input a caller does not give: 0 for added water/slug/N2, the design basis for H2S."""
    if name == "x_h2s":
        if "x_h2s" not in _NOMINAL:
            from pf.envelope import load
            _NOMINAL["x_h2s"] = float(load()["fluids"]["well"]["x_h2s_nominal"])
        return _NOMINAL["x_h2s"]
    return 0.0


def features(df, inputs):
    return np.column_stack([(df[c].to_numpy() if c in df else np.full(len(df), nominal(c))) * SCALE[c] for c in inputs])


def rows_for(head, df):
    if head == "frac":
        return np.ones(len(df), bool)
    if head == "mix":
        return (df["check"] != "repaired").to_numpy()
    if head == "water":
        return ((df["water_mass"] > 0) & df["water_props_ok"]).to_numpy()
    return (df[f"{head}_mass"] > 0).to_numpy()


def targets(head, df):
    cols = []
    for name in HEADS[head][0]:
        if head == "mix":
            # Train mix on volume/enthalpy additivity of the phase heads where every phase that is
            # present has properties. Falls back to the DWSIM mixture column only when a phase is
            # missing props (keeps the head defined everywhere).
            gm, cm, wm = df["gas_mass"].to_numpy(), df["cond_mass"].to_numpy(), df["water_mass"].to_numpy()
            if name == "log_mix_rho":
                inv = np.zeros(len(df))
                ok = np.ones(len(df), bool)
                for w, col in ((gm, "gas_rho"), (cm, "cond_rho"), (wm, "water_rho")):
                    present = w > 1e-6
                    has = present & df[col].notna().to_numpy() & (df[col].to_numpy() > 0)
                    inv = np.where(has, inv + w / df[col].to_numpy(), inv)
                    ok &= ~present | has
                mix = np.where(ok & (inv > 0), 1.0 / inv, df["mix_rho"].to_numpy())
                cols.append(np.log(np.maximum(mix, 1e-12)))
            else:
                h = np.zeros(len(df))
                ok = np.ones(len(df), bool)
                for w, col in ((gm, "gas_h"), (cm, "cond_h"), (wm, "water_h")):
                    present = w > 1e-6
                    has = present & df[col].notna().to_numpy()
                    h = np.where(has, h + w * df[col].to_numpy(), h)
                    ok &= ~present | has
                cols.append(np.where(ok, h, df["mix_h"].to_numpy()))
            continue
        cols.append(np.log(df[name[4:]].to_numpy()) if name.startswith("log_") else df[name].to_numpy())
    return np.column_stack(cols)


def fit_head(x, y, layers, seed=0):
    from sklearn.neural_network import MLPRegressor
    xm, xs, ym, ys = x.mean(0), x.std(0) + 1e-12, y.mean(0), y.std(0) + 1e-12
    net = MLPRegressor(hidden_layer_sizes=layers, activation="tanh", solver="lbfgs", alpha=1e-7,
                       max_iter=5000, max_fun=200000, tol=1e-11, random_state=seed)
    net.fit((x - xm) / xs, (y - ym) / ys)
    return {"x_mean": xm.tolist(), "x_std": xs.tolist(), "y_mean": ym.tolist(), "y_std": ys.tolist(),
            "weights": [w.tolist() for w in net.coefs_], "biases": [b.tolist() for b in net.intercepts_]}


def run_head(h, x):
    """Plain numpy forward pass of one head."""
    a = (x - np.array(h["x_mean"])) / np.array(h["x_std"])
    last = len(h["weights"]) - 1
    for i, (w, b) in enumerate(zip(h["weights"], h["biases"])):
        a = a @ np.array(w) + np.array(b)
        if i < last:
            a = np.tanh(a)
    return a * np.array(h["y_std"]) + np.array(h["y_mean"])


def smooth_fractions(raw, lib=np):
    """Non-negative fractions that sum to one, with no kink."""
    pos = 0.5 * (raw + lib.sqrt(raw * raw + EPS * EPS))
    return pos / (pos.sum(axis=1, keepdims=True) if lib is np else lib.sum2(pos))


def _apply_mix_consistency(out, lib=np):
    """Replace mix_rho / mix_h by phase additivity when every present phase has properties."""
    gm, cm, wm = out["gas_mass"], out["cond_mass"], out["water_mass"]
    if lib is np:
        inv = np.zeros_like(gm)
        h = np.zeros_like(gm)
        ok = np.ones_like(gm, bool)
        for w, rho, hh in ((gm, out.get("gas_rho"), out.get("gas_h")),
                           (cm, out.get("cond_rho"), out.get("cond_h")),
                           (wm, out.get("water_rho"), out.get("water_h"))):
            if rho is None or hh is None:
                ok = False
                break
            present = w > 1e-6
            inv = np.where(present, inv + w / np.maximum(rho, 1e-12), inv)
            h = np.where(present, h + w * hh, h)
        if ok is not False:
            out["mix_rho"] = np.where(ok & (inv > 0), 1.0 / inv, out["mix_rho"])
            out["mix_h"] = np.where(ok, h, out["mix_h"])
        return out
    # CasADi scalar path: always enforce (phases with near-zero mass contribute nothing)
    inv = gm / (out["gas_rho"] + 1e-12) + cm / (out["cond_rho"] + 1e-12) + wm / (out["water_rho"] + 1e-12)
    out["mix_rho"] = 1.0 / (inv + 1e-12)
    out["mix_h"] = gm * out["gas_h"] + cm * out["cond_h"] + wm * out["water_h"]
    return out


def predict(model, x):
    """All surrogate outputs for an array of inputs (same scaling as `features`)."""
    out = {}
    frac = smooth_fractions(run_head(model["heads"]["frac"], x))
    for k, name in enumerate(HEADS["frac"][0]):
        out[name] = frac[:, k]
    for head in ("gas", "cond", "water", "mix"):
        h = model["heads"].get(head)
        if h is None:
            continue
        y = run_head(h, x)
        for k, name in enumerate(HEADS[head][0]):
            out[name[4:] if name.startswith("log_") else name] = np.exp(y[:, k]) if name.startswith("log_") else y[:, k]
    # Fill missing phase props with safe defaults so mix consistency can run
    out.setdefault("gas_rho", np.full(len(x), 50.0))
    out.setdefault("gas_h", np.full(len(x), out.get("mix_h", np.zeros(len(x)))))
    out.setdefault("cond_rho", np.full(len(x), 600.0))
    out.setdefault("cond_h", np.full(len(x), out.get("mix_h", np.zeros(len(x)))))
    out.setdefault("water_rho", np.full(len(x), 1000.0))
    out.setdefault("water_h", np.full(len(x), out.get("mix_h", np.zeros(len(x)))))
    return _apply_mix_consistency(out)


def casadi_function(model):
    """The same surrogate as one CasADi function: inputs vector -> named outputs. Gives exact derivatives."""
    import casadi as ca
    x = ca.MX.sym("x", len(model["inputs"]))

    def head(h):
        a = (x - ca.DM(h["x_mean"])) / ca.DM(h["x_std"])
        last = len(h["weights"]) - 1
        for i, (w, b) in enumerate(zip(h["weights"], h["biases"])):
            a = ca.DM(w).T @ a + ca.DM(b)
            if i < last:
                a = ca.tanh(a)
        return a * ca.DM(h["y_std"]) + ca.DM(h["y_mean"])

    raw = head(model["heads"]["frac"])
    pos = 0.5 * (raw + ca.sqrt(raw * raw + EPS * EPS))
    frac = pos / ca.sum1(pos)
    names, values = list(HEADS["frac"][0]), [frac[0], frac[1], frac[2]]
    got = {"gas_mass": frac[0], "cond_mass": frac[1], "water_mass": frac[2]}
    for key in ("gas", "cond", "water", "mix"):
        h = model["heads"].get(key)
        if h is None:
            continue
        y = head(h)
        for k, name in enumerate(HEADS[key][0]):
            n = name[4:] if name.startswith("log_") else name
            v = ca.exp(y[k]) if name.startswith("log_") else y[k]
            names.append(n)
            values.append(v)
            got[n] = v
    # Thermo consistency: mixture from phase additivity when phase heads exist (review ML note).
    if all(k in got for k in ("gas_rho", "cond_rho", "gas_h", "cond_h")):
        wm = got["water_mass"]
        wr = got.get("water_rho", 1000.0)
        wh = got.get("water_h", got.get("mix_h", 0.0))
        inv = got["gas_mass"] / (got["gas_rho"] + 1e-12) + got["cond_mass"] / (got["cond_rho"] + 1e-12) + wm / (wr + 1e-12)
        mix_rho = 1.0 / (inv + 1e-12)
        mix_h = got["gas_mass"] * got["gas_h"] + got["cond_mass"] * got["cond_h"] + wm * wh
        for i, n in enumerate(names):
            if n == "mix_rho":
                values[i] = mix_rho
            elif n == "mix_h":
                values[i] = mix_h
    return ca.Function(f"flash_{model['fluid']}", [x], values, ["x"], names)


def split(df, seed=11):
    """Held-out rows, chosen once and kept out of every training round."""
    return np.random.default_rng(seed).random(len(df)) < TEST_SHARE


THREADS_PER_JOB = 2


def _fit_job(job):
    from threadpoolctl import threadpool_limits
    key, x, y, layers = job
    t0 = time.perf_counter()
    with threadpool_limits(THREADS_PER_JOB):
        head = fit_head(x, y, layers)
    return key, head, len(x), time.perf_counter() - t0


def train_all(data, pool):
    """Train every head of every fluid at once, one network per worker process."""
    jobs, models = [], {}
    for fluid, (df, test) in data.items():
        inputs = FLUIDS[fluid]["inputs"]
        x = features(df, inputs)
        models[fluid] = {"fluid": fluid, "inputs": inputs, "envelope": envelope_text(fluid), "window": window(fluid), "heads": {}}
        for head, (_, layers) in HEADS.items():
            pick = rows_for(head, df) & ~test
            if pick.sum() < 500:            # too few points to train on (for example free water in the dry gas)
                continue
            jobs.append(((fluid, head), x[pick], targets(head, df[pick]), layers))
    jobs.sort(key=lambda j: -len(j[1]) * sum(j[3]))      # biggest first, so the pool stays busy
    for (fluid, head), h, rows, secs in pool.map(_fit_job, jobs):
        models[fluid]["heads"][head] = h
        print(f"    {fluid}/{head}: {rows:,} rows, {secs:.0f} s", flush=True)
    for m in models.values():                            # keep the head order fixed
        m["heads"] = {k: m["heads"][k] for k in HEADS if k in m["heads"]}
    return models


def errors(model, df):
    """Absolute error of every output on every row (empty where the phase is absent). Densities in %."""
    pred = predict(model, features(df, model["inputs"]))
    err = {}
    for head, (names, _) in HEADS.items():
        if head not in model["heads"]:
            continue
        ok = rows_for(head, df)
        for name in names:
            name = name[4:] if name.startswith("log_") else name
            e = np.abs(pred[name] - df[name].to_numpy())
            if name.endswith("_rho"):
                e = 100.0 * e / df[name].to_numpy()
            err[name] = np.where(ok, e, np.nan)
    return pd.DataFrame(err, index=df.index)


def error_table(model, df, test):
    e = errors(model, df)
    rows = []
    for label, pick in (("all held-out points", test), ("held-out, base sample", test & (df["round"] == 0).to_numpy()),
                        ("held-out, at phase boundaries", test & (df["round"] > 0).to_numpy())):
        for name in e.columns:
            v = e.loc[pick, name].dropna()
            if len(v):
                rows.append({"set": label, "output": name, "unit": UNITS[name], "points": len(v), "mean": v.mean(),
                             "p99": v.quantile(0.99), "max": v.max()})
    return pd.DataFrame(rows)


def second_round(fluid, model, df, test, runner, count=1500):
    """Flash new points next to the training points the first network fits worst."""
    e = errors(model, df)[~test]
    score = (e / e.mean()).max(axis=1)                      # worst output, each scaled by its own mean error
    worst = score.sort_values(ascending=False).index[:count]
    dim = len(model["inputs"])
    u = df.loc[worst, [f"u{k}" for k in range(dim)]].to_numpy()
    rng = np.random.default_rng(5)
    new = np.clip(np.vstack([u + rng.normal(0, 0.015, u.shape) for _ in range(2)]), 0.0, 1.0)
    failed = []
    extra = runner(fluid, new, 4, failed)
    return extra, len(failed)


class Surrogate:
    """What the solver uses: CasADi function inside the envelope, DWSIM outside it."""

    def __init__(self, fluid):
        self.model = json.loads((MODELS / f"surrogate_{fluid}.json").read_text())
        self.fluid, self.inputs = fluid, self.model["inputs"]
        self.function = casadi_function(self.model)
        self.fallbacks = 0
        self._flasher = None

    def scaled(self, **values):
        return features(pd.DataFrame([values]), self.inputs)[0]

    def inside(self, **values):
        """True if the point lies in the sampled window (saved with the model)."""
        from pf.envelope import t_min
        w = self.model["window"]
        if not (w["P_min_Pa"] <= values["P_Pa"] <= w["P_max_Pa"]):
            return False
        if not (t_min(w, values["P_Pa"]) <= values["T_K"] <= w["T_max_K"]):
            return False
        from pf.envelope import n2_max
        if "z_n2" in self.inputs and values.get("z_n2", 0.0) > n2_max(w, values["P_Pa"]) + 1e-9:
            return False
        if "z_water_cold" in w and "z_water" in self.inputs:
            from pf.doe import water_max
            if values.get("z_water", 0.0) > float(water_max(w, values["T_K"])) + 1e-9:
                return False                    # free water below 0 degC: ice / hydrate, not trained on
        return all(w[k][0] <= values.get(k, nominal(k)) <= w[k][1]
                   for k in ("z_water", "z_slug", "z_n2", "x_h2s") if k in self.inputs)

    def beyond_design(self, **values):
        """Which design limit a state breaks, or None. The solver reports these as events."""
        w = self.model["window"]
        if values["P_Pa"] > w["P_design_Pa"]:
            return "above design pressure"
        if values["T_K"] < w["T_design_min_K"]:
            return "below design minimum temperature"
        if values["T_K"] > w["T_design_max_K"]:
            return "above design maximum temperature"
        return None

    def flash(self, **values):
        """Named outputs at one point. Falls back to a real DWSIM flash outside the envelope."""
        if self.inside(**values):
            out = self.function(self.scaled(**values))
            return dict(zip(self.function.name_out(), (float(v) for v in out)))
        from pf.doe import Flasher
        self._flasher = self._flasher or Flasher()
        self.fallbacks += 1
        r = self._flasher.flash(self._flasher.composition(self.fluid, values), values["P_Pa"], values["T_K"])
        return {k: r[k] for k in self.function.name_out() if k in r}


def plot(fluid, model, df, test):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, soft = "#191919", "#666666"
    e = errors(model, df)[test]
    d = df[test]
    panels = [("cond_mass", "Condensate mass fraction: absolute error"), ("mix_h", "Mixture enthalpy: absolute error (kJ/kg)")]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4), sharey=True)
    for ax, (name, title) in zip(axes, panels):
        v = e[name].to_numpy()
        ok = np.isfinite(v)
        order = np.argsort(v[ok])                      # draw the largest errors last so they are visible
        top = np.nanquantile(v, 0.995)
        sc = ax.scatter((d["T_K"].to_numpy()[ok] - C)[order], (d["P_Pa"].to_numpy()[ok] / 1e5)[order], c=v[ok][order],
                        cmap="Blues", vmin=0, vmax=top, s=5, linewidths=0, rasterized=True)
        bar = fig.colorbar(sc, ax=ax, pad=0.02)
        bar.outline.set_visible(False)
        bar.ax.tick_params(colors=soft, length=0)
        ax.set_title(f"{title}\nmean {np.nanmean(v):.4f}, 99 % of points below {np.nanquantile(v, 0.99):.4f}", loc="left", fontsize=10.5, color=ink)
        ax.set_xlabel("Temperature (°C)", color=soft)
        ax.set_facecolor("#f7f7f7")
        ax.tick_params(colors=soft, length=0)
        for side in ax.spines.values():
            side.set_visible(False)
    axes[0].set_ylabel("Pressure (bar)", color=soft)
    fig.suptitle(f"Surrogate error on held-out DWSIM flashes, fluid '{fluid}' (colour scale ends at the 99.5th percentile)",
                 x=0.01, ha="left", fontsize=12, color=ink)
    fig.tight_layout()
    fig.savefig(OUT / f"surrogate_{fluid}.png", dpi=130)
    plt.close(fig)


def load_data(fluid):
    df = pd.read_parquet(OUT / f"doe_{fluid}.parquet")
    base_rows = len(df)
    for extra in (OUT / f"doe_{fluid}_round2.parquet", OUT / f"doe_{fluid}_round3.parquet",
                  OUT / f"doe_{fluid}_round4.parquet", OUT / f"doe_{fluid}_round5.parquet"):
        if extra.exists():
            df = pd.concat([df, pd.read_parquet(extra)], ignore_index=True)
    test = np.zeros(len(df), bool)
    test[:base_rows] = split(df.iloc[:base_rows])       # refinement-round points are never test points
    return df, test


def report(tables, notes):
    lines = ["# Surrogate report", "",
             "Made by `pf/surrogate.py`. Errors are measured on DWSIM flashes that were held out of training"
             f" ({100 * TEST_SHARE:.0f} % of the first design of experiment, chosen at random once).",
             "Density errors are in % of the DWSIM value. Fractions are mass fractions. 'p99' means 99 % of points have a smaller error.", ""]
    for fluid, (first, final) in tables.items():
        lines += [f"## Fluid '{fluid}'", "", FLUIDS[fluid]["about"] + " Window: " + envelope_text(fluid) + ".", ""]
        lines += [f"- {n}" for n in notes[fluid]] + [""]
        lines += ["| Set | Output | Unit | Points | Mean error | p99 | Max | Mean error after round 1 |", "|---|---|---|---|---|---|---|---|"]
        before = first.set_index(["set", "output"])["mean"] if first is not None else None
        for r in final.to_dict("records"):
            was = "" if before is None else f"{before.get((r['set'], r['output']), float('nan')):.4g}"
            lines.append(f"| {r['set']} | {r['output']} | {r['unit']} | {r['points']:,} | {r['mean']:.4g} | {r['p99']:.4g} | {r['max']:.4g} | {was} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    from pf.doe import WORKERS, FlashPool
    MODELS.mkdir(exist_ok=True)
    only_report = "report" in sys.argv[1:]
    tables, notes, first = {}, {f: [] for f in FLUIDS}, {f: None for f in FLUIDS}
    data = {f: load_data(f) for f in FLUIDS}
    t_start = time.perf_counter()
    if only_report:
        models = {f: json.loads((MODELS / f"surrogate_{f}.json").read_text()) for f in FLUIDS}
    else:
        workers = max(1, (os.cpu_count() or 2) // THREADS_PER_JOB - 1)
        print(f"  training on {workers} worker processes, {THREADS_PER_JOB} threads each", flush=True)
        def save_models(ms):
            for fluid, model in ms.items():
                (MODELS / f"surrogate_{fluid}.json").write_text(json.dumps(model))

        with ProcessPoolExecutor(workers) as pool:
            models = train_all(data, pool)
        save_models(models)
        flash_pool = None
        for round_name, path_of, count in (("Second", lambda f: OUT / f"doe_{f}_round2.parquet", 1500),
                                           ("Third", lambda f: OUT / f"doe_{f}_round3.parquet", 2000)):
            todo = [f for f in FLUIDS if not path_of(f).exists()]
            if not todo:
                for fluid in FLUIDS:
                    if path_of(fluid).exists():
                        notes[fluid].append(f"{round_name} round: using existing {path_of(fluid).name}.")
                continue
            flash_pool = flash_pool or FlashPool()
            for fluid in todo:
                df, test = data[fluid]
                if first[fluid] is None:
                    first[fluid] = error_table(models[fluid], df, test)
                extra, bad = second_round(fluid, models[fluid], df, test, flash_pool, count=count)
                extra.to_parquet(path_of(fluid), index=False)
                notes[fluid].append(f"{round_name} round: {len(extra):,} new DWSIM flashes next to the worst-fitted "
                                    f"training points ({bad} rejected).")
                print(f"  {fluid}: {round_name.lower()} round, {len(extra):,} flashes", flush=True)
            data = {f: load_data(f) for f in FLUIDS}
            with ProcessPoolExecutor(workers) as pool:
                models = train_all(data, pool)
            save_models(models)
        if flash_pool is not None:
            flash_pool.close()
        save_models(models)
    print(f"  training and second round took {time.perf_counter() - t_start:.0f} s", flush=True)
    for fluid, model in models.items():
        df, test = data[fluid]
        tables[fluid] = (first[fluid], error_table(model, df, test))
        missing = [h for h in HEADS if h not in model["heads"]]
        if missing:
            notes[fluid].append(f"No network for: {', '.join(missing)} (fewer than 500 points with that phase).")
        # the CasADi function must give the same numbers as the plain forward pass, and we time it
        fn = casadi_function(model)
        x = features(df.iloc[:2000], model["inputs"])
        ref = predict(model, x)
        t0 = time.perf_counter()
        got = np.array([[float(v) for v in fn(row)] for row in x])
        per_call = (time.perf_counter() - t0) / len(x)
        gap = max(np.max(np.abs(got[:, k] - ref[name])) for k, name in enumerate(fn.name_out()))
        notes[fluid].append(f"Training rows: {int((~test).sum()):,}; held-out rows: {int(test.sum()):,}.")
        notes[fluid].append(f"CasADi function against the plain network on 2,000 points: largest difference {gap:.1e}. "
                            f"One CasADi evaluation takes {1e6 * per_call:.0f} microseconds.")
        plot(fluid, model, df, test)
    text = report(tables, notes)
    (OUT / "surrogate_report.md").write_text(text, encoding="utf-8")
    print(text)