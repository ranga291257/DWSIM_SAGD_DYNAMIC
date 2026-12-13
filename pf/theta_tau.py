"""Dead time (theta) and time constant (tau) of every computed tag, fitted to this model's scenario runs, set beside the
BS_SAGD_WIN11 table INP_Response_Paths (read only).

  python pf/theta_tau.py          runs the four event-only cases (about 1 min, cached in out/work/event_only_*.csv)

BS_SAGD_WIN11 draws a scenario's effect on a tag as: the initiating change as a ramp of the step duration, then a dead
time theta and a first-order lag tau (INP_Response_Paths, matched on the tag name; first matching row wins); operator
moves are separate scripted steps. So the fit uses event-only runs of the coupled plant: the initiating event of each
scenario and nothing else (no operator action; trips and controllers act as modelled), RUN_H hours from the design
steady state. Input u(t) = ramp of the event's duration from t = 0; output y = y0 + K * lag(u delayed by theta). The fit
runs from the event to the tag's largest deviation. Only tags that move at least MIN_MOVE of span are fitted. A tag whose
largest deviation comes in the last 5 % of the run is still moving: its tau is a lower bound, never a proposal.

Fit error = RMS residual / |K|. Below GOOD_FIT the first-order shape describes the tag and the fitted theta / tau are a
proposal for INP_Response_Paths; above it the response has a shape the table cannot draw (overshoot, inverse response,
two time scales) and only the timing is reported.
Writes out/theta_tau.csv and out/THETA_TAU.md. Nothing is written to the source project.
"""
import re
import sys

import numpy as np
import openpyxl
import pandas as pd
from scipy.optimize import least_squares

from concurrent.futures import ProcessPoolExecutor

from pf import config
from pf.build_historian import MAP, evaluate
from pf.run_scn102 import RAMP_MIN as RAMP_102
from pf.run_scn103_104 import RAMP_103
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
DT = 5.0
MIN_MOVE = 0.01                       # fraction of span
GOOD_FIT = 0.10                       # RMS residual / |K|
TAU_MAX = 10.0                        # upper bound of tau in the fit, x fitted time; a fit that ends there found no time constant
RUN_H = 8.0
EVENTS = {"SCN-101": ("OTSG-3 trip (BMS)", 0.0), "SCN-102": ("WP-1304 short circuit", RAMP_102 * 60),
          "SCN-103": ("FWKO A fines (tight emulsion)", RAMP_103 * 60), "SCN-104": ("treater B grid drop", 0.0)}


def event_only(sid):
    """The scenario's initiating event alone on the coupled plant (cached)."""
    f = OUT / "work" / f"event_only_{sid.lower().replace('-', '')}.csv"
    if f.exists():
        return sid, f
    import pf.run_phase6 as r6
    import pf.run_scn102 as s102
    import pf.run_scn103_104 as s34
    from pf.plant import CoupledPlant
    t_end = RUN_H * 3600
    if sid == "SCN-101":
        df = CoupledPlant().run(t_end, [(0.0, lambda pl: pl.steam.trip(2))], every=DT)
    else:
        setup = {"SCN-102": lambda p, st: p.field.wells[3].start_short_circuit(s102.F_MAX, s102.RAMP_MIN),
                 "SCN-103": lambda p, st: p.oil.A.set_fines(s34.FINES_103, s34.RAMP_103),
                 "SCN-104": lambda p, st: setattr(p.oil.B, "E", 6.0)}[sid]
        df = r6.run_hooked(setup, lambda p, st: None, t_end, every=DT)
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, index=False)
    return sid, f


def spans():
    wb = openpyxl.load_workbook(ROOT / "register" / "SAGD_DYN_Master.xlsx", read_only=True, data_only=True)
    out = {}
    for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:]:
        if r[0] and r[9] is not None and r[10] is not None:
            out[r[0]] = float(r[10]) - float(r[9])
    return out


def table():
    """INP_Response_Paths of the source project, read only."""
    wb = openpyxl.load_workbook(config.SOURCE_PROJECT / "BS_SAGD_Assets_Rev2.xlsx", read_only=True, data_only=True)
    rows = list(wb["INP_Response_Paths"].iter_rows(values_only=True))
    return [dict(zip(rows[0], r, strict=True)) for r in rows[1:] if r[0]]


def lookup(tbl, tag):
    for r in tbl:
        if re.search(r["Tag pattern"], tag):
            return r
    return None


def model(t, ramp, K, theta, tau):
    """Ramp of `ramp` s from t = 0, delayed by theta, through a first-order lag tau (exact discretisation), times K."""
    u = np.clip((t - theta) / ramp, 0.0, 1.0) if ramp > 0 else (t >= theta).astype(float)
    a = np.exp(-DT / max(tau, 1e-3))
    y = np.empty_like(u)
    acc = 0.0
    for i, ui in enumerate(u):
        acc = a * acc + (1 - a) * ui
        y[i] = acc
    return K * y


def fit(t, y, ramp):
    K0 = y[-1]
    i63 = int(np.argmax(np.abs(y) >= 0.63 * abs(K0))) if K0 else 0
    x0 = [K0, 0.0, max(t[i63] - ramp / 2, DT)]
    hi_t = max(t[-1], DT * 2)
    r = least_squares(lambda x: model(t, ramp, *x) - y, x0, bounds=([-np.inf, 0.0, 1.0], [np.inf, hi_t, TAU_MAX * hi_t]))
    K, theta, tau = r.x
    err = float(np.sqrt(np.mean(r.fun ** 2)) / abs(K)) if K else float("inf")
    return K, theta, tau, err


def main():
    sp, tbl = spans(), table()
    with ProcessPoolExecutor(max_workers=len(EVENTS)) as ex:
        files = dict(ex.map(event_only, EVENTS))
    rows = []
    for sid, (what, ramp) in EVENTS.items():
        df = pd.read_csv(files[sid])
        t = df["t_s"].to_numpy(float)
        for tag, (expr, _mode) in MAP.items():
            if tag not in sp or tag == "TI-6001" or tag.startswith("BS-"):
                continue
            try:
                x = evaluate(expr, df)
            except KeyError:
                continue
            y = x - x[0]
            k = int(np.argmax(np.abs(y)))
            if abs(y[k]) < MIN_MOVE * sp[tag] or k < 3:
                continue
            K, theta, tau, err = fit(t[:k + 1], y[:k + 1], ramp)
            moving = k >= 0.95 * (len(t) - 1)
            wbk = lookup(tbl, tag)
            rows.append(dict(scenario=sid, tag=tag, move_pct_span=100 * y[k] / sp[tag], t_peak_min=t[k] / 60,
                             theta_s=theta, tau_s=tau, fit_err=err, still_moving=moving, good=err < GOOD_FIT and not moving and tau < 0.99 * TAU_MAX * t[k],
                             wb_pattern=wbk["Tag pattern"] if wbk else None, wb_basis=wbk["Basis"] if wbk else None,
                             wb_theta_s=float(wbk["theta (s)"]) if wbk else np.nan, wb_tau_s=float(wbk["tau (s)"]) if wbk else np.nan))
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "theta_tau.csv", index=False)
    good = res[res.good]
    prop = (good.groupby("tag").agg(theta_s=("theta_s", "median"), tau_s=("tau_s", "median"), n=("scenario", "size"),
                                    causes=("scenario", lambda s: ", ".join(s)), wb_theta_s=("wb_theta_s", "first"),
                                    wb_tau_s=("wb_tau_s", "first"), wb_pattern=("wb_pattern", "first"))
            .reset_index())
    prop["tau_ratio"] = prop["tau_s"] / prop["wb_tau_s"].replace(0, np.nan)
    L = ["# Dead time and time constant from the dynamic model, against INP_Response_Paths", "",
         "BS_SAGD_WIN11 draws each scenario's effect on a tag as a ramp, then a dead time theta and a first-order lag tau taken "
         "from `INP_Response_Paths` (18 rows matched on the tag name). Here the same shape is fitted to this project's coupled "
         f"event-only runs (the initiating event and nothing else, no operator action, {RUN_H:.0f} h from the design steady state), "
         "from the event to the tag's largest deviation. "
         f"Tags that move at least {MIN_MOVE * 100:.0f} % of span are fitted. Fit error = RMS residual / size of the move; "
         f"below {GOOD_FIT * 100:.0f} % the first-order shape fits and the result is a proposal. Script: `pf/theta_tau.py`. "
         "The source project is read only; proposals go to the change list for the owner.", "",
         "| Scenario | Initiating event (ramp) | Tags fitted | Good fit | Shape the table cannot draw | Still moving at the end |", "|---|---|---|---|---|---|"]
    for sid, (what, ramp) in EVENTS.items():
        g = res[res.scenario == sid]
        L.append(f"| {sid} | {what} ({ramp / 60:.0f} min) | {len(g)} | {int(g.good.sum())} | "
                 f"{int((~g.good & ~g.still_moving).sum())} | {int(g.still_moving.sum())} |")
    L += ["", f"## Proposals: {len(prop)} tags with a good fit", "",
          "Median over the scenarios that move the tag. tau ratio = fitted / workbook.", "",
          "| Tag | Causes | Fitted theta, s | Fitted tau, s | Workbook theta, s | Workbook tau, s | tau ratio | Workbook row |",
          "|---|---|---|---|---|---|---|---|"]
    for r in prop.sort_values("tau_ratio", ascending=False).itertuples():
        L.append(f"| {r.tag} | {r.causes} | {r.theta_s:.0f} | {r.tau_s:.0f} | {r.wb_theta_s:.0f} | {r.wb_tau_s:.0f} | "
                 f"{r.tau_ratio:.2g} | `{r.wb_pattern}` |")
    multi = good.groupby("tag").filter(lambda g: len(g) > 1)
    if len(multi):
        L += ["", "## Same tag, different cause", "",
              "The table gives one theta / tau per tag whatever the cause; the model gives these:", "",
              "| Tag | Scenario | theta, s | tau, s |", "|---|---|---|---|"]
        L += [f"| {r.tag} | {r.scenario} | {r.theta_s:.0f} | {r.tau_s:.0f} |" for r in multi.sort_values(["tag", "scenario"]).itertuples()]
    bad = res[~res.good & ~res.still_moving].sort_values("fit_err", ascending=False)
    L += ["", f"## Shape the table cannot draw: {len(bad)} tag responses", "",
          "Fit error at or above the limit (overshoot, inverse response, two time scales), or a fit that ends at the upper bound of tau. Timing only.", "",
          "| Scenario | Tag | Move, % of span | Peak at, min | Fit error, % |", "|---|---|---|---|---|"]
    L += [f"| {r.scenario} | {r.tag} | {r.move_pct_span:+.1f} | {r.t_peak_min:.1f} | {r.fit_err * 100:.0f} |" for r in bad.itertuples()]
    mv = res[res.still_moving].sort_values(["scenario", "tag"])
    L += ["", f"## Still moving at the end of the {RUN_H:.0f} h run: {len(mv)} tag responses", "",
          "Slower than the run (or drifting); the fitted tau is a lower bound. Not proposed.", "",
          "| Scenario | Tag | Move, % of span | tau at least, s |", "|---|---|---|---|"]
    L += [f"| {r.scenario} | {r.tag} | {r.move_pct_span:+.1f} | {r.tau_s:.0f} |" for r in mv.itertuples()]
    (OUT / "THETA_TAU.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"theta/tau: {len(res)} tag responses fitted, {len(good)} good, {len(prop)} tag proposals -> out/THETA_TAU.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
