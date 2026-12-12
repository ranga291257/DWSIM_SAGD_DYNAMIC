"""Sensitivity study of the HIGH-importance assumed parameters (Morris elementary effects). Not a surrogate model:
every case runs the real model; the purpose is to rank which assumed inputs change the scenario results.

  python pf/sensitivity.py [--r 10] [--workers 8]

For each scenario, the parameters that the assumptions register (docs/ASSUMPTIONS_REVIEW.md) rates HIGH for it are
varied over the ranges in FACTORS; every other parameter keeps its value. Design: r Morris trajectories on a 4-level
grid (step 2/3 of the range), (k + 1) runs each, fixed seed. Each run is the scenario's own section model (the same
runs as the scenario gates) in a fresh process, with the values set through pf.params.OVERRIDES before the model is
imported; the steam section runs interpreted (SAGD_CODEGEN=0) so no compiled library is made per case.

Elementary effect EE = change in an output when one parameter moves over its whole range (output units).
mu* = mean |EE| ranks importance; sigma = spread of EE (large: nonlinear or interacting).
Writes out/sensitivity_runs.csv (every run), out/SENSITIVITY.md (ranking per output, alarm counts) and
out/sensitivity_<scenario>.png.
"""
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
LEVELS, DELTA, SEED = 4, 2.0 / 3.0, 20261211

# scenario -> [(parameter, low, high, basis of the range)]; defaults in the model are inside every range
FACTORS = {
    "SCN-101": [("line_length", 2000.0, 10000.0, "literature 2 to 10 km (register)"),
                ("bfw_max", 1.05, 1.15, "1.10 never recovers (register); burner margin 15 %"),
                ("tau_ovf", 10.0, 60.0, "modelling device; 0.5x to 3x the 20 s default"),
                ("empty_margin", 120.0, 361.0, "0.5x to 1.5x of 0.3 m below 0 % in a 4.0 ft vessel (241 kg)")],
    "SCN-102": [("dT_ref", 5.0, 20.0, "20 K: SIF never trips, 10 K: trips (register)"),
                ("steam_cooling_eff", 0.05, 0.3, "0.5x to 3x the 0.1 default; decides TI-1354 peak (F-7)")],
    "SCN-103": [("fwko_residence", 15.0, 30.0, "typical FWKO 15 to 30 min"),
                ("treater_residence", 20.0, 35.0, "typical treater 20 to 35 min"),
                ("fines_effect", 0.125, 0.5, "0.5x to 2x the 0.25 default"),
                ("demulsifier_effect", 0.125, 0.5, "0.5x to 2x the 0.25 default"),
                ("rag_formation", 0.0625, 0.25, "0.5x to 2x the 0.125 default"),
                ("rag_decay", 1800.0, 7200.0, "0.5 to 2 h (default 1 h)"),
                ("interface_water0", 50.0, 90.0, "free water in the interface zone, 70 m3 +- 20"),
                ("interface_water_min", 7.0, 49.0, "drain cut-off 15 % to 45 % of span below normal (default 30 %: 28 m3)")],
}
OUTPUTS = {
    "SCN-101": [("P_hdr_min_kPag", "header pressure low point, kPag"), ("t_PIC5601_L_min", "PIC-5601 L alarm time, min"),
                ("n_expected", "expected alarms raised (of 8)")],
    "SCN-102": [("TI1354_peak_C", "TI-1354 motor winding peak, C (H 250)"), ("t_TT1394_HH_min", "TT-1394 HH (SIF) time, min"),
                ("n_expected", "expected alarms raised (of 5)")],
    "SCN-103": [("LIC2202A_peak_pct", "LIC-2202A interface peak, % (H 60)"), ("AI2207A_peak_pct", "AI-2207A water cut peak, % (H 20)"),
                ("AI2308A_peak_pct", "AI-2308A treater BS&W peak, % (H 0.5)"), ("n_expected", "expected alarms raised (of 2)")],
}
ALARMS = {"SCN-101": [], "SCN-102": ["TI-1354 H", "TT-1394 HH"], "SCN-103": ["LIC-2202A H", "AI-2207A H", "AI-2308A H"]}


def run_case(sid, overrides):
    """One scenario run in this (fresh) process with the given parameter values. Returns the outputs."""
    import pf.params as pp
    pp.OVERRIDES.clear()
    pp.OVERRIDES.update(overrides)
    t0 = time.time()
    if sid == "SCN-101":
        import pf.run_scn101 as m
        df = m.run().table()
        c = m.check(df)
        t = c["first"].get("PIC-5601 L")
        out = dict(P_hdr_min_kPag=float(df["P_hdr_kPag"].min()), t_PIC5601_L_min=t[0] / 60 if t else math.nan,
                   n_expected=len(m.EXPECTED) - len(c["missing"]), alarms=";".join(sorted(c["first"])))
    elif sid == "SCN-102":
        import pf.run_scn102 as m
        _w, df, _t_a = m.run()
        _ev, got = m.check(df)
        t = got.get("TT-1394 HH")
        out = dict(TI1354_peak_C=float(df["motor_temp_C"].max()), t_TT1394_HH_min=t[0] / 60 if t else math.nan,
                   n_expected=sum(1 for e in m.EXPECTED if e in got), alarms=";".join(sorted(got)))
    else:
        import pf.run_scn103_104 as m
        _p, df, _t_a = m.run103()
        got, miss, _extra = m.check(df, m.EXP103)
        out = dict(LIC2202A_peak_pct=float(df["lic_pct_A"].max()), AI2207A_peak_pct=float(df["wc_pct_A"].max()),
                   AI2308A_peak_pct=float(df["bsw_pct_A"].max()), n_expected=len(m.EXP103) - len(miss), alarms=";".join(sorted(got)))
    out["wall_s"] = time.time() - t0
    return out


def trajectories(k, r, rng):
    """r Morris trajectories of k + 1 points on the LEVELS grid; each step moves one factor by +-DELTA."""
    grid = np.arange(LEVELS) / (LEVELS - 1)
    out = []
    for _ in range(r):
        x = rng.choice(grid, size=k)
        pts, moved = [x.copy()], []
        for i in rng.permutation(k):
            x = x.copy()
            x[i] = x[i] + DELTA if x[i] + DELTA <= 1 + 1e-9 else x[i] - DELTA
            pts.append(x)
            moved.append(i)
        out.append((pts, moved))
    return out


def to_values(sid, u):
    return {name: lo + float(ui) * (hi - lo) for (name, lo, hi, _b), ui in zip(FACTORS[sid], u, strict=True)}


def effects(sid, runs):
    """mu, mu*, sigma of the elementary effects of every factor on every output (output units per full range)."""
    rows = []
    for o, _label in OUTPUTS[sid]:
        ee = {f[0]: [] for f in FACTORS[sid]}
        for _traj, g in runs.groupby("traj"):
            g = g.sort_values("step")
            for a, b in zip(g.iloc[:-1].itertuples(), g.iloc[1:].itertuples(), strict=True):
                du = b.u[b.moved] - a.u[b.moved]
                ya, yb = getattr(a, o), getattr(b, o)
                if math.isfinite(ya) and math.isfinite(yb):
                    ee[FACTORS[sid][b.moved][0]].append((yb - ya) / du)
        for f, v in ee.items():
            v = np.array(v)
            rows.append(dict(output=o, factor=f, n=len(v), mu=v.mean() if len(v) else math.nan,
                             mu_star=np.abs(v).mean() if len(v) else math.nan, sigma=v.std(ddof=1) if len(v) > 1 else math.nan))
    return pd.DataFrame(rows)


def plot(sid, eff):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    outs = OUTPUTS[sid]
    fig, axes = plt.subplots(1, len(outs), figsize=(4.2 * len(outs), 3.6), squeeze=False)
    for ax, (o, label) in zip(axes[0], outs, strict=True):
        e = eff[eff.output == o].sort_values("mu_star")
        ax.barh(e.factor, e.mu_star, color="#4472c4", label="mu*")
        ax.errorbar(e.mu_star, e.factor, xerr=e.sigma, fmt="none", ecolor="#333333", capsize=3, label="sigma")
        ax.set_title(label, fontsize=9)
        ax.set_xlabel("change over the full range")
        ax.grid(axis="x", alpha=0.3)
    fig.suptitle(f"{sid}: sensitivity study, Morris (bar mu*, whisker sigma)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / f"sensitivity_{sid.lower().replace('-', '')}.png", dpi=110)
    plt.close(fig)


def main(r=10, workers=None):
    os.environ.update(SAGD_CODEGEN="0", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    workers = workers or max(1, (os.cpu_count() or 2) // 2)
    rng = np.random.default_rng(SEED)
    cases = []                                                             # (sid, traj, step, u, moved, overrides)
    for sid, fac in FACTORS.items():
        for j, (pts, moved) in enumerate(trajectories(len(fac), r, rng)):
            for s, u in enumerate(pts):
                cases.append((sid, j, s, u, moved[s - 1] if s else -1, to_values(sid, u)))
    base = {sid: {} for sid in FACTORS}
    t0 = time.time()
    print(f"{len(cases)} runs + {len(FACTORS)} base runs on {workers} workers", flush=True)
    with ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1) as ex:
        base_f = {sid: ex.submit(run_case, sid, {}) for sid in FACTORS}
        futs = [ex.submit(run_case, c[0], c[5]) for c in cases]
        res = []
        for i, f in enumerate(futs):
            res.append(f.result())
            if (i + 1) % 20 == 0:
                print(f"{i + 1}/{len(futs)} runs, {time.time() - t0:.0f} s", flush=True)
        base = {sid: f.result() for sid, f in base_f.items()}
    rows = []
    for c, o in zip(cases, res, strict=True):
        rows.append(dict(scenario=c[0], traj=c[1], step=c[2], u=c[3], moved=c[4], **c[5], **o))
    df = pd.DataFrame(rows)
    df.drop(columns=["u"]).to_csv(OUT / "sensitivity_runs.csv", index=False)
    lines = ["# Sensitivity study of the assumed parameters (Morris)", "",
             "Not a surrogate model and no neural network: every case runs the real model. Purpose: rank which assumed "
             "inputs change the scenario results, so the owner knows which data to supply first.", "",
             f"{len(cases)} runs ({r} trajectories per scenario, 4-level grid, step 2/3 of the range, seed {SEED}), "
             f"{time.time() - t0:.0f} s wall on {workers} workers. Each run is the scenario's own section model with the "
             "listed parameters changed (`pf/params.py` OVERRIDES); everything else as in the base model. "
             "EE = change in the output when one parameter moves over its whole range. mu* ranks importance; "
             "sigma large against mu* means nonlinear or interacting. Script: `pf/sensitivity.py`.", ""]
    for sid in FACTORS:
        g = df[df.scenario == sid].copy()
        eff = effects(sid, g)
        plot(sid, eff)
        lines += [f"## {sid}", "", "| Parameter | Range | Basis of the range |", "|---|---|---|"]
        lines += [f"| {n} | {lo:g} to {hi:g} | {b} |" for n, lo, hi, b in FACTORS[sid]]
        lines += ["", "| Output | Base model | Range over the runs |", "|---|---|---|"]
        for o, label in OUTPUTS[sid]:
            v = g[o].dropna()
            lines.append(f"| {label} | {base[sid][o]:.4g} | {v.min():.4g} to {v.max():.4g}" + (f" ({len(g) - len(v)} runs without the alarm)" if len(v) < len(g) else "") + " |")
        if ALARMS[sid]:
            lines += ["", "| Alarm | Runs that raise it |", "|---|---|"]
            for a in ALARMS[sid]:
                n = g["alarms"].fillna("").str.split(";").apply(lambda s, a=a: a in s).sum()
                lines.append(f"| {a} | {n} of {len(g)} |")
        lines += ["", "| Output | Parameter | mu* | mu | sigma |", "|---|---|---|---|---|"]
        for o, _label in OUTPUTS[sid]:
            for e in eff[eff.output == o].sort_values("mu_star", ascending=False).itertuples():
                lines.append(f"| {o} | {e.factor} | {e.mu_star:.3g} | {e.mu:.3g} | {e.sigma:.3g} |")
        lines += ["", f"Figure: `out/sensitivity_{sid.lower().replace('-', '')}.png`", ""]
    (OUT / "SENSITIVITY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Morris: {len(cases)} runs, {time.time() - t0:.0f} s -> out/SENSITIVITY.md")
    return 0


if __name__ == "__main__":
    a = sys.argv
    sys.exit(main(int(a[a.index("--r") + 1]) if "--r" in a else 10, int(a[a.index("--workers") + 1]) if "--workers" in a else None))
