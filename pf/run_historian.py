"""Phase 7, step 1: one continuous run of the coupled plant over the historian period (INP_Run_Settings days, 120),
with every scenario placement of INP_Scenario_Schedule applied in place. The baseline (SCN-000 ambient and field-rate
drift) runs between scenarios. Every scenario starts from the stored normal steady state (IC-NORMAL, pf/ic_normal.py,
decision D-53): IC_LEAD_S before each initiating event the plant state is loaded from out/work/ic_normal.pkl, so a
scenario never inherits what an earlier one left behind and copies of a scenario start from the same plant state.
Weather (ambient) is a boundary condition and stays that of the date; the glycol loop is settled at that ambient as part
of the load (D-68), so a load leaves no mark in the glycol temperatures. Each load is recorded in run.json (ic_load:
the signals that moved most at the load).

Placement timing. The workbook anchors each placement on its first alarm (T0 rule "First alarm", INP_Scenarios).
The initiating event is therefore started at T0 minus the model's own lead from event to anchor alarm, measured on the
Phase 6 coupled runs (out/phase6_scn10x.csv) and the SCN-105 run. Where the model never raises the anchor alarm
(SCN-103 LIC-2202A H, F-10; SCN-106, F-13) the event starts at the workbook's first-step offset
(OUT_Scenario_Windows "First step (T min)"). Operator actions are alarm-anchored hooks, as in the scenario runs.

Output: out/work/hist_raw/<YYYY-MM-DD>.parquet (every recorded column every 5 s, float32), out/work/hist_raw/events_model.csv
(equipment states, trips and operator actions from the model), out/work/hist_raw/run.json (placements, leads, timing).
Usage: python pf/run_historian.py [--days N] [--trial]      (--trial: 2 days with the eight placements 5 h apart)
       python pf/run_historian.py --resume                  (continue a stopped run from its last finished day)

Resume. At the end of every simulated day the whole run state (plant, placements and their hook state, event log,
recording clock) is pickled to out/work/hist_raw/checkpoint.pkl, after that day's parquet file is written. --resume
loads it, removes any parquet file of a later (unfinished) day, and continues; the result is byte-identical to an
uninterrupted run. The steam equation model (SteamSim.m) is not pickled: it holds local functions and never changes
during a run, so it is rebuilt from the workbook. A fresh start (no --resume) deletes the old files and checkpoint.
"""
import json
import os
import pickle
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import master  # noqa: E402
from pf.plant import CoupledPlant, scn000_ambient  # noqa: E402
from pf.water_utilities import WacBed  # noqa: E402
import pf.run_phase6 as r6  # noqa: E402
import pf.run_scn101 as s101  # noqa: E402
import pf.run_scn105_106 as s56  # noqa: E402
import pf.ic_normal as icn  # noqa: E402

RAW = ROOT / "out" / "work" / "hist_raw"
CHECKPOINT = RAW / "checkpoint.pkl"
EVERY = 5.0
IC_LEAD_S = 2 * 3600.0                 # load IC-NORMAL this long before each initiating event (outside every window)
LENGTH_H = {"SCN-101": 4, "SCN-102": 6, "SCN-103": 8, "SCN-104": 8, "SCN-105": 4, "SCN-106": 6}
ANCHOR_SRC = {"SCN-101": ("phase6_scn101.csv", None), "SCN-102": ("phase6_scn102.csv", None), "SCN-103": ("phase6_scn103.csv", None),
              "SCN-104": ("phase6_scn104.csv", None), "SCN-105": ("scn105_series.csv", s56.SIG105)}


def settings():
    wb = master.wb()
    rs = {r[0]: r[1] for r in wb["INP_Run_Settings"].iter_rows(values_only=True) if r[0]}
    sched = [r for r in list(wb["INP_Scenario_Schedule"].iter_rows(values_only=True))[1:] if r[0]]
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}
    win = {r[0]: r for r in list(wb["OUT_Scenario_Windows"].iter_rows(values_only=True))[1:] if r[0]}
    return rs, sched, scen, win


def leads(scen, win):
    """Seconds from initiating event to anchor alarm in the model; None if the model never raises the anchor."""
    out = {}
    for sid, (f, sig) in ANCHOR_SRC.items():
        anchor = scen[sid][5]
        df = pd.read_csv(ROOT / "out" / f)
        al = r6.Alarms().evaluate(df, sig or r6.signals())
        t = [a[0] for a in al if f"{a[1]} {a[2]}" == anchor]
        out[sid] = float(t[0]) if t else None
    out["SCN-106"] = None
    for sid in out:
        out[sid] = dict(lead_s=out[sid], anchor=scen[sid][5], first_step_min=float(win[sid][6]))
    return out


# ------------------------------------------------------------------ scenario hooks (relative time r = t - start)
def ev(st, p, asset, etype, action, source):
    st["log"].append((p.t, asset, etype, action, source))


def setup101(p, st):
    st.update(i=0)


def hook101(p, st, r):
    msgs = {0: ("PK-5303", "TRIP", "BMS trip", "BS-5388 LL"), 1: ("HDR-5601", "OPERATOR_CHANGE", "Pad steam set points to 88 %", "Board operator"),
            2: ("H-5301", "OPERATOR_CHANGE", "Pass flow back to 26 t/h before the purge", "Board operator"),
            3: ("H-5301", "OPERATOR_ENTRY", "BMS reset, purge started", "Board operator"), 4: ("H-5301", "OPERATOR_CHANGE", "Light-off, firing ramp 30 min", "Board operator"),
            5: ("HDR-5601", "OPERATOR_CHANGE", "Pad steam set points back to 100 %", "Board operator")}
    while st["i"] < len(s101.EVENTS) and r >= s101.EVENTS[st["i"]][0]:
        s101.EVENTS[st["i"]][1](p.steam)
        ev(st, p, *msgs[st["i"]])
        st["i"] += 1


MSG = {"SCN-102": {"cut": ("P-1304", "OPERATOR_CHANGE", "ESP speed cut to 38 Hz", "SIC-1374"),
                   "steam": ("INJ-1304", "OPERATOR_CHANGE", "Injection steam cut to 65 %", "Board operator"),
                   "restart": ("P-1304", "OPERATOR_CHANGE", "ESP restart at 36 Hz", "SIC-1374"),
                   "back": ("INJ-1304", "OPERATOR_CHANGE", "Injection steam back to 100 %", "Board operator"),
                   "auto": ("PRD-1304", "OPERATOR_CHANGE", "Subcool control TDIC-1364 back to auto", "TDIC-1364")},
       "SCN-103": {"dose": ("V-2201A", "OPERATOR_CHANGE", "Demulsifier dose raised (x 1.42)", "Board operator"),
                   "temp": ("V-2201A", "OPERATOR_CHANGE", "Treating temperature 130 to 135 C", "Board operator"),
                   "restore": ("V-2201A", "OPERATOR_CHANGE", "Demulsifier dose and temperature back to normal", "Board operator")},
       "SCN-104": {"restore": ("V-2301B", "OPERATOR_CHANGE", "Grid B reset to 18 kV", "EI-2306B"),
                   "sales": ("PK-2602", "OPERATOR_CHANGE", "LACT back to sales", "AT-2603")}}


def wrap(sid, setup, hook):
    """Use a Phase 6 alarm-anchored hook in place, logging each operator action it takes."""
    def s(p, st):
        setup(p, st)

    def h(p, st, r):
        before = set(st.get("done", ()))
        div = p.oil.diverted
        hook(p, st)
        for k in set(st.get("done", ())) - before:
            if k in MSG.get(sid, {}):
                ev(st, p, *MSG[sid][k])
        if sid == "SCN-104" and p.oil.diverted and not div:
            ev(st, p, "PK-2602", "OPERATOR_CHANGE", "LACT divert to off-spec tank", "AT-2603")
    return s, h


def setup105(p, st):
    C, D = p.wac["C"], p.wac["D"]
    C.L, C.cap_factor, C.in_service, D.L, D.in_service = 0.80, 1.0, True, 0.0, False      # SCN-105 condition: bed C late in its run
    st.update(t_a=None, over=0, act=set(), rate=(1 - s56.FOUL_END) / (s56.FOUL_MIN * 60))


def hook105(p, st, r):
    C, D = p.wac["C"], p.wac["D"]
    if C.cap_factor > s56.FOUL_END:
        C.cap_factor = max(s56.FOUL_END, C.cap_factor - st["rate"])
    C.step(); D.step()
    st["over"] = st["over"] + 1 if C.hardness > 0.5 else 0
    if st["t_a"] is None and st["over"] >= 30:
        st["t_a"] = r - 30
    if st["t_a"] is None:
        return
    a, act = r - st["t_a"], st["act"]
    for key, at, fn, msg in (("D_in", 300, lambda: setattr(D, "in_service", True), ("V-4401D", "EQUIPMENT_STATE", "STANDBY -> IN SERVICE", "Board operator")),
                             ("C_out", 480, lambda: setattr(C, "in_service", False), ("V-4401C", "EQUIPMENT_STATE", "IN SERVICE -> REGENERATION", "Board operator")),
                             ("regen", 5400, C.regenerate, ("V-4401C", "OPERATOR_ENTRY", "Regeneration complete (HCl, NaOH, rinse)", "Field operator")),
                             ("C_in", 6000, lambda: setattr(C, "in_service", True), ("V-4401C", "EQUIPMENT_STATE", "REGENERATION -> IN SERVICE", "Board operator")),
                             ("D_out", 6180, lambda: setattr(D, "in_service", False), ("V-4401D", "EQUIPMENT_STATE", "IN SERVICE -> STANDBY", "Board operator"))):
        if key not in act and a >= at:
            fn(); act.add(key); ev(st, p, *msg)


def end105(p, st):
    C, D = p.wac["C"], p.wac["D"]
    C.regenerate(); C.in_service, D.in_service = True, False
    C.reading = D.reading = C.leak0


def setup106(p, st):
    st.update(t_a=None, low=0, act=set())


def amb_dev106(r):
    """INP_Scenario_Steps SCN-106 step 1: TI-6001 DEV -12 C from T-120 min, reached over 30 min, back to 0 at T0."""
    if r < 0 or r > 120 * 60:
        return 0.0
    if r < 30 * 60:
        return -12.0 * r / (30 * 60)
    return -12.0 * (1 - (r - 30 * 60) / (90 * 60))


def hook106(p, st, r):
    g = p.glycol
    st["low"] = st["low"] + 1 if g.out["T_supply_C"] < 30 else 0
    if st["t_a"] is None and st["low"] >= 5:
        st["t_a"] = r - 5
    if st["t_a"] is None:
        return
    a, act = r - st["t_a"], st["act"]
    for key, at, attrs, msg in (("heat", 300, dict(heater_on=True, heater_sp=75.0), "Trim heater E-6504 on, 75 C"),
                                ("fans", 480, dict(fans_off=True), "Air cooler fans stopped"),
                                ("bypass", 2400, dict(bypass=True), "Frozen bank section bypassed"),
                                ("normal", 9000, dict(heater_on=False, heater_sp=60.0, fans_off=False), "Glycol loop back to normal")):
        if key not in act and a >= at:
            for k, v in attrs.items():
                setattr(g, k, v)
            act.add(key); ev(st, p, "EA-6503A", "OPERATOR_CHANGE", msg, "TIC-6503")


HOOKS = {"SCN-101": (setup101, hook101, None),
         "SCN-102": (*wrap("SCN-102", r6.scn102_setup, r6.scn102_hook), None),
         "SCN-103": (*wrap("SCN-103", r6.scn103_setup, r6.scn103_hook), None),
         "SCN-104": (*wrap("SCN-104", r6.scn104_setup, r6.scn104_hook), None),
         "SCN-105": (setup105, hook105, end105),
         "SCN-106": (setup106, hook106, None)}


class Ambient:
    """SCN-000 ambient plus every SCN-106 placement's ambient deviation (a class, not a closure, so it can be pickled)."""
    def __init__(self, pls):
        self.pls = pls

    def __call__(self, t):
        a = scn000_ambient(t)
        for q in self.pls:
            if q["sid"] == "SCN-106":
                a += amb_dev106(t - q["t_start"])
        return a


def save_checkpoint(state):
    """Pickle the run state without the steam equation model; write to a temporary file, then rename."""
    p = state["p"]
    m, p.steam.m = p.steam.m, None
    try:
        tmp = CHECKPOINT.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL))
        os.replace(tmp, CHECKPOINT)
    finally:
        p.steam.m = m


def load_checkpoint():
    state = pickle.loads(CHECKPOINT.read_bytes())
    state["p"].steam.m = CoupledPlant(ambient=state["ambient"], drift=True).steam.m     # static: rebuilt from the workbook
    return state


def main(days=None, trial=False, resume=False):
    if resume:
        if not CHECKPOINT.exists():
            print(f"no checkpoint in {CHECKPOINT.relative_to(ROOT)}: start a new run without --resume")
            return 1
        return run(load_checkpoint())
    rs, sched, scen, win = settings()
    start = datetime.fromisoformat(str(rs["start_mst"]))
    days = days or (2 if trial else int(rs["days"]))
    ld = leads(scen, win)
    pls = []
    for k, (pid, sid, t0, _copy, *_r) in enumerate(sorted((r for r in sched if r[1] != "SCN-000"), key=lambda r: str(r[2]))):
        T0 = (start + timedelta(hours=3 + 5 * k)) if trial else datetime.fromisoformat(str(t0))
        lead = ld[sid]["lead_s"]
        t_start = (T0 - start).total_seconds() - (lead if lead is not None else -ld[sid]["first_step_min"] * 60)
        if sid == "SCN-106":
            t_start = (T0 - start).total_seconds() + ld[sid]["first_step_min"] * 60          # ambient DEV starts at T-120
        pls.append(dict(pid=pid, sid=sid, T0=T0.isoformat(), t0_s=(T0 - start).total_seconds(), t_start=t_start,
                        t_end=t_start + LENGTH_H[sid] * 3600, lead_s=lead, anchor=ld[sid]["anchor"],
                        timing="model lead" if lead is not None else "workbook first step"))
    t_total = days * 86400.0
    pls = [q for q in pls if q["t_start"] < t_total]
    RAW.mkdir(parents=True, exist_ok=True)
    for f in list(RAW.glob("*.parquet")) + [CHECKPOINT]:
        f.unlink(missing_ok=True)
    if not icn.IC_FILE.exists() and icn.main():
        print("IC-NORMAL is not a steady state: see out/ic_normal.md")
        return 1
    ic = icn.IC_FILE.read_bytes()
    ambient = Ambient(pls)
    p = CoupledPlant(ambient=ambient, drift=True)
    icn.load(p, ic)                                                            # the run starts at normal too
    icn.settle_weather(p)
    p.wac = {"C": WacBed(x0=0.0), "D": WacBed(x0=0.0)}
    p.wac["D"].in_service = False
    log = []
    for q in pls:
        q["st"] = {"log": log}
    return run(dict(p=p, ambient=ambient, pls=pls, active=[], log=log, day=0, nxt=0.0, wall_before=0.0,
                    n_state=list(p.steam.state), tripped=[w.tripped for w in p.field.wells],
                    start=start, days=days, trial=trial, ld=ld, ic=ic))


def run(S):
    """The day loop. S holds everything that changes during the run, so it can be checkpointed and resumed."""
    p, ambient, pls, active, log = S["p"], S["ambient"], S["pls"], S["active"], S["log"]
    start, days, trial, ld = S["start"], S["days"], S["trial"], S["ld"]
    n_state, tripped = S["n_state"], S["tripped"]
    day, nxt = S["day"], S["nxt"]
    t_total = days * 86400.0
    for f in RAW.glob("*.parquet"):                                            # a later day was cut short: redo it
        if f.stem > (start + timedelta(days=day - 1)).date().isoformat():
            f.unlink()
    if day:
        print(f"resuming at day {day + 1}/{days} (t = {p.t:.0f} s)", flush=True)
    rows, t_wall, day0 = [], time.time(), day

    def record():
        p.record()
        r = p.rows.pop()
        r["wac_C_hardness"], r["wac_D_hardness"] = p.wac["C"].reading, p.wac["D"].reading
        r["ambient_C"] = ambient(p.t)
        rows.append(r)

    def flush(d):
        df = pd.DataFrame(rows).astype("float32")
        df["t_s"] = [r["t_s"] for r in rows]                                  # keep time exact
        df.to_parquet(RAW / f"{(start + timedelta(days=d)).date().isoformat()}.parquet", index=False)
        rows.clear()

    def load_ic(q):
        p.record(); before = p.rows.pop()
        icn.load(p, S["ic"])
        settle_s = icn.settle_weather(p)
        p.record(); after = p.rows.pop()
        mv = sorted(((abs(after[k] - v) / max(abs(v), 1.0), k, v, after[k]) for k, v in before.items()
                     if k != "t_s" and isinstance(v, (int, float))), reverse=True)
        q["ic_load"] = dict(t_s=p.t, glycol_settle_s=settle_s, largest=[(k, round(float(a), 4), round(float(b), 4)) for _, k, a, b in mv[:5]])
        n_state[:] = list(p.steam.state)                                       # a load is not a plant event
        tripped[:] = [w.tripped for w in p.field.wells]

    while p.t < t_total - 1e-9:
        for q in pls:                                                          # load IC-NORMAL before each placement
            if "ic_load" not in q and p.t >= q["t_start"] - IC_LEAD_S - 1e-9:
                if active:                                                     # never load into a running scenario
                    q["ic_load"] = dict(t_s=p.t, skipped=f"{active[0]['pid']} still running")
                else:
                    load_ic(q)
        for q in pls:                                                          # start and end placements
            if q not in active and "done" not in q and p.t >= q["t_start"] - 1e-9:
                HOOKS[q["sid"]][0](p, q["st"]); active.append(q)
            if q in active and p.t >= q["t_end"] - 1e-9:
                if HOOKS[q["sid"]][2]:
                    HOOKS[q["sid"]][2](p, q["st"])
                active.remove(q); q["done"] = True
        for q in active:
            HOOKS[q["sid"]][1](p, q["st"], p.t - q["t_start"])
        if p.t >= nxt - 1e-9:
            record(); nxt += EVERY
        p.step(1.0)
        for i, s in enumerate(p.steam.state):                                  # equipment states and trips from the model
            if s != n_state[i]:
                log.append((p.t, f"H-5{i+1}01", "EQUIPMENT_STATE", f"{n_state[i]} -> {s}", f"DCS / MCC status: H-5{i+1}01"))
                n_state[i] = s
        for k, w in enumerate(p.field.wells):
            if w.tripped != tripped[k]:
                if w.tripped:
                    log.append((p.t, f"P-130{k+1}", "TRIP", "SIF trip, ESP stopped", f"TT-139{k+1} HH"))
                tripped[k] = w.tripped
        if p.t >= (day + 1) * 86400 - 1e-9:
            flush(day)
            day += 1
            S.update(day=day, nxt=nxt, wall_before=S["wall_before"] + time.time() - t_wall)
            t_wall = time.time()
            save_checkpoint(S)
            el = S["wall_before"]
            print(f"day {day}/{days} done, {el/60:.1f} min wall, {el/day:.0f} s per day", flush=True)
    if rows:
        flush(day)
    pd.DataFrame(log, columns=["t_s", "Asset", "Event type", "State/Action", "Source"]).to_csv(RAW / "events_model.csv", index=False)
    meta = dict(start_mst=start.isoformat(), days=days, trial=trial, every_s=EVERY, wall_s=S["wall_before"] + time.time() - t_wall,
                resumed_at_day=day0 or None,
                placements=[{k: v for k, v in q.items() if k not in ("st", "done")} for q in pls], leads=ld)
    (RAW / "run.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    print(f"historian run: {days} days, {len(pls)} placements, {meta['wall_s']/60:.1f} min wall")
    return 0


if __name__ == "__main__":
    d = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else None
    sys.exit(main(d, "--trial" in sys.argv, "--resume" in sys.argv))
