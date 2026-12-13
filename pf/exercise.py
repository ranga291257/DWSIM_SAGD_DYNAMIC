"""SCN-101 training exercise: OTSG-3 trips, the operator cuts pad steam at T+6 min, at T+12 min, or never.

  python pf/exercise.py            every case, the historian samples, the journals and the reports: out/exercise_scn101/

Every case starts from IC-NORMAL and differs only in its action list (CASES). Nothing here changes the steam model, its
parameters, or the 120-day historian. Two settings are varied for comparison:
  turn-up      largest steam rate of one OTSG, x design. 1.12 is the model default; 1.10 and 1.15 are run as a band.
  drum lambda  closed-loop time of LIC-5702. 120 s is the model default (D-61); one reference run uses the old 300 s.

Written per case (folder out/exercise_scn101/<case>/):
  historian.csv   Time,Asset,Signal,Value,Unit,Quality,Source tag (the delivered form), model points only.
                  OP is the simulated controller output and SP the simulated set point. Points the model does not
                  have are left out and listed in mapping.csv.
  journal.csv     one row per event: disturbance, action start and end, equipment state, true crossing, measured alarm,
                  acknowledgement, alarm return, trip limit reached, settled.
Valve positions and pad steam set points have no tag in the master, so they carry CALC. tags. They are calculated by
the model; they are not valve feedback.
"""
import hashlib
import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import build_historian as bh  # noqa: E402
from pf import ic_normal as icn  # noqa: E402
from pf.plant import CoupledPlant  # noqa: E402
from pf.steam_section import N_OTSG, N_PAD, P  # noqa: E402

OUT = ROOT / "out" / "exercise_scn101"
SCENARIO, PLACEMENT = "SCN-101", "PL-002"
T0_CLOCK = datetime(2026, 1, 22, 14, 10)                 # the PL-002 anchor time, so the sample lines up with the historian
DT = 5                                                   # recording interval, s
LEAD = 1800                                              # normal operation before the trip, s
AFTER = 5400                                             # run length after the trip, s (restart would begin here)
DRUM_LAMBDA = 120.0
TURNUP = 1.12

# one owner per manipulated variable: an action may only move what its actor owns
OWNER = {"OTSG-3 burner": "initiating event", "OTSG-3 pass flow": "operator (scripted)", "pad steam set-point factor": "operator (scripted)",
         "firing demand": "PIC-5601", "fuel": "AIC-5x20 trim on BFW ratio", "LV-5x41": "LIC-5x41", "LV-5702": "LIC-5702",
         "PV-5701": "PIC-5701", "pad steam valves": "pad flow controllers"}


def trip(t=LEAD):
    return dict(id="TRIP", t=t, kind="trip", target="OTSG-3 burner", actor="initiating event", unit=2,
                trigger="main flame failure")


def cooling_back():
    """Pass flow back to full cooling flow just before the purge. The step down at T+30 is the model's own (cooling_full_time)."""
    return dict(id="COOL", t=LEAD + 85 * 60, kind="cooling_back", target="OTSG-3 pass flow", actor="operator (scripted)", unit=2,
                trigger="5 min before the purge")


def pad(aid, t, factor, minutes, trigger):
    return dict(id=aid, t=t, kind="pad_steam", target="pad steam set-point factor", actor="operator (scripted)",
                factor=factor, minutes=minutes, trigger=trigger)


def cut(minute):
    return pad("CUT", LEAD + minute * 60, 0.88, 10, f"scheduled at T+{minute} min")


def build_cases():
    trips = {"cut_6": [trip(), cut(6), cooling_back()], "cut_12": [trip(), cut(12), cooling_back()], "no_cut": [trip(), cooling_back()]}
    c = {"normal_load": dict(actions=[pad("LOAD_DOWN", 3600, 0.95, 30, "planned load change"),
                                      pad("LOAD_UP", 9000, 1.00, 30, "planned load change")], t0=3600, t_end=14400)}
    c.update({n: dict(actions=a) for n, a in trips.items()})
    c.update({f"{n}_{round(b * 100)}": dict(actions=a, turnup=b, sample=False) for b in (1.10, 1.15) for n, a in trips.items()})
    c["cut_6_drum300"] = dict(actions=trips["cut_6"], drum_lambda=300.0, sample=False)
    for n, v in c.items():
        v.setdefault("t0", LEAD)
        v.setdefault("t_end", LEAD + AFTER)
        v.setdefault("turnup", TURNUP)
        v.setdefault("drum_lambda", DRUM_LAMBDA)
        v.setdefault("sample", True)
        v["name"] = n
    return c


CASES = build_cases()


def action_text(a):
    """Journal text, always from the action's own parameters."""
    if a["kind"] == "trip":
        return f"OTSG-{a['unit'] + 1} burner trip"
    if a["kind"] == "cooling_back":
        return f"OTSG-{a['unit'] + 1} pass flow back to {P['bfw_cooling'] * 38.2:.0f} t/h per pass"
    if a["kind"] == "purge":                                        # purge, light_off and xv_reset: pf/exercise_live.py only
        return f"OTSG-{a['unit'] + 1} purge started"
    if a["kind"] == "light_off":
        return f"OTSG-{a['unit'] + 1} light-off requested, ramp {a['minutes']:g} min"
    if a["kind"] == "xv_reset":
        return "XV-5783 reset"
    return f"Pad steam set points to {a['factor'] * 100:.0f} % of normal over {a['minutes']:g} min"


def check_actions(actions):
    """One owner per manipulated variable, no repeated action, no two ramps on one variable at the same time."""
    ids = [a["id"] for a in actions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"action applied twice: {ids}")
    for a in actions:
        if OWNER.get(a["target"]) != a["actor"]:
            raise ValueError(f"{a['id']}: {a['target']} belongs to {OWNER.get(a['target'])}, not {a['actor']}")
    ramps = sorted((a["t"], a["t"] + a["minutes"] * 60, a["id"]) for a in actions if a["kind"] == "pad_steam")
    for (_, end, i), (start, _, j) in zip(ramps, ramps[1:], strict=False):
        if start < end:
            raise ValueError(f"{j} starts before {i} has finished its ramp")


# ------------------------------------------------------------------ the run
class Run:
    """One case: the coupled plant, its action list and how far the list has been applied."""

    def __init__(self, case):
        check_actions(case["actions"])
        self.case, self.k, self.applied = case, 0, []
        p = self.p = CoupledPlant()
        p.t = 0.0
        icn.load(p, icn.IC_FILE.read_bytes())
        p.steam.log.clear()
        p.steam.pic_hdr.hi = case["turnup"]
        lic, scale = p.steam.fd_lic, p.steam.tn["fd_l_lambda"] / case["drum_lambda"]
        lic.kc, lic.ti = lic.kc * scale, lic.ti / scale             # lambda rule: Kc = 2/(K lambda), Ti = 2 lambda; integral kept, so bumpless
        self.record()

    def record(self):
        p = self.p
        st, m = p.steam, p.steam.m
        p.record()
        cmd = getattr(st, "cmd", st.u)                              # no controller output before the first step: the stored position
        f_sp = getattr(st, "f_sp", st.fuel)
        r = {"x_dem_pct": 100 * getattr(st, "dem", st.pic_hdr.u), "x_fdp_cmd": 100 * cmd[-2], "x_fdp_pos": 100 * st.u[-2],
             "x_fdl_cmd": 100 * cmd[-1], "x_fdl_pos": 100 * st.u[-1],
             "x_wv_cmd_A": 100 * p.oil.A.u, "x_wv_cmd_B": 100 * p.oil.B.u}
        for i in range(N_OTSG):
            r[f"x_fuel_sp{i+1}"] = f_sp[i]
            r[f"x_qtrim{i+1}"] = 100 * (st.qtrim[i].u - st.qtrim[i].lo) / (st.qtrim[i].hi - st.qtrim[i].lo)
            r[f"x_lv_cmd{i+1}"], r[f"x_lv_pos{i+1}"] = 100 * cmd[3 * i + 2], 100 * st.u[3 * i + 2]
            r[f"x_state{i+1}"] = st.state[i]
        for j in range(N_PAD):
            k = 3 * N_OTSG + j
            r[f"x_pad_sp{j+1}"] = 3.6 * m.pad_w0[j] * st.pad_factor * st.pad_sp[j]
            r[f"x_padv_cmd{j+1}"], r[f"x_padv_pos{j+1}"] = 100 * cmd[k], 100 * st.u[k]
        p.rows[-1].update(r)

    def apply(self, a):
        if a["kind"] == "trip":
            self.p.steam.trip(a["unit"])
        elif a["kind"] == "cooling_back":
            self.p.steam.cooling_back(a["unit"])
        else:
            self.p.steam.pad_steam(a["factor"], a["minutes"])
        self.applied.append(dict(a, t_applied=self.p.t))

    def run(self, until):
        p, acts = self.p, self.case["actions"]
        while p.t < until - 1e-9:
            while self.k < len(acts) and acts[self.k]["t"] <= p.t + 1e-9:
                self.apply(acts[self.k])
                self.k += 1
            p.step(1.0)
            if round(p.t) % DT == 0:
                self.record()
        return self

    def table(self):
        return pd.DataFrame(self.p.rows)

    def checkpoint(self):
        """Plant state, records and the position in the action list: everything a restart needs to go on without repeating an action."""
        return pickle.dumps(dict(case=self.case, k=self.k, applied=self.applied, plant=icn.snapshot(self.p)))

    @classmethod
    def restore(cls, blob):
        s = pickle.loads(blob)
        r = cls.__new__(cls)
        r.case, r.k, r.applied = s["case"], s["k"], s["applied"]
        r.p = pickle.loads(s["plant"])
        r.p.steam.m = CoupledPlant().steam.m                        # static equations: rebuilt, not stored
        return r


def simulate(name, via_checkpoint=False):
    """(table, applied actions, steam section log) of one case. via_checkpoint: stop just before the pad steam cut, store, restore, go on."""
    case = CASES[name]
    r = Run(case)
    if via_checkpoint:
        r = Run.restore(r.run(next(a["t"] for a in case["actions"] if a["id"] == "CUT")).checkpoint())
    r.run(case["t_end"])
    return r.table(), r.applied, list(r.p.steam.log)


# ------------------------------------------------------------------ points: what each tag carries
# loop -> (SP, OP); SP/OP = (column or constant, class, note), or a text saying why the point is left out
NO_SP = "the model has no controller or set point here"
NO_OP = "the model has no controller output here"


def point_sources():
    s = {"PIC-5601": ((P["P_hdr_design"] / 1e3 - 101.325, "fixed set point", ""),
                      ("x_dem_pct", "model command", "firing demand, % of design BFW flow per running OTSG; limit = turn-up (112 %)")),
         "PIC-5701": ((P["P_fd"] / 1e3 - 101.325, "fixed set point", ""), ("x_fdp_cmd", "model command", "LP steam valve")),
         "LIC-5702": ((50.0, "fixed set point", ""), ("x_fdl_cmd", "model command", "LV-5702")),
         "LIC-3501": ((None, "fixed set point", "point normal"), "cascade: its output is the FIC-3502 set point, m3/d"),
         "LIC-4501": ((None, "fixed set point", "point normal"), "cascade: its output is the FIC-4102 set point, m3/d"),
         "FIC-3502": (("PV", "model command", "LIC-3501 output; the model's flow follows it at once, so SP = PV"), NO_OP),
         "FIC-4102": (("PV", "model command", "LIC-4501 output; the model's flow follows it at once, so SP = PV"), NO_OP)}
    for t in "AB":
        s[f"LIC-2202{t}"] = ((None, "fixed set point", "point normal"), (f"x_wv_cmd_{t}", "model command", "water outlet valve"))
    for i in range(1, N_OTSG + 1):
        s[f"AIC-5{i}20"] = ((100 * P["quality_design"], "fixed set point", ""),
                            (f"x_qtrim{i}", "model command", "fuel trim, % of its -20 to +20 % range"))
        s[f"FIC-5{i}21"] = ((f"x_fuel_sp{i}", "model command", "BFW flow x ratio x quality trim"),
                            "the model lags the fuel flow itself; it has no fuel valve opening")
        s[f"LIC-5{i}41"] = ((50.0, "fixed set point", ""), (f"x_lv_cmd{i}", "model command", f"LV-5{i}41"))
    for k in range(1, 10):
        s[f"TDIC-136{k}"] = ((None, "fixed set point", "point normal"), f"cascade: its output is the SIC-137{k} set point, Hz")
        s[f"SIC-137{k}"] = ((f"wp130{k}_esp_sp_Hz", "model command", f"TDIC-136{k} output"), NO_OP)
    return s


def calc_points():
    """Signals the model calculates and the master has no tag for: (tag, asset, signal, unit, span, column, note)."""
    out = [("CALC.LV-5702.POS", "V-5701", "blowdown_drum_level_valve_calculated_position", "%", 100.0, "x_fdl_pos", "LV-5702"),
           ("CALC.PV-5701.POS", "V-5701", "blowdown_drum_pressure_valve_calculated_position", "%", 100.0, "x_fdp_pos", "LP steam valve")]
    for i in range(1, N_OTSG + 1):
        out.append((f"CALC.LV-5{i}41.POS", f"V-5{i}04", "hp_separator_level_valve_calculated_position", "%", 100.0, f"x_lv_pos{i}", f"LV-5{i}41"))
    for j in range(1, N_PAD + 1):
        a = f"HDR-1{j}01"
        out += [(f"CALC.PAD{j}_STEAM.SP", a, "pad_steam_flow_set_point", "t/h", 150.0, f"x_pad_sp{j}", "design flow x operator factor x injector demand"),
                (f"CALC.PAD{j}_STEAM.OP", a, "pad_steam_valve_command", "%", 100.0, f"x_padv_cmd{j}", "pad flow controller output"),
                (f"CALC.PAD{j}_STEAM.POS", a, "pad_steam_valve_calculated_position", "%", 100.0, f"x_padv_pos{j}", "pad steam valve")]
    return out


def context():
    """Point list, historian rules and loop jobs, as pf/build_historian.py reads them."""
    rs, noise, inst, rules, _ = bh.settings()
    pts = pd.read_csv(bh.SCRIPTED / "points.csv", dtype=str, keep_default_na=False)
    pts["pid"] = range(len(pts))
    pid_of = dict(zip(pts["Source tag"], pts["pid"], strict=True))
    return dict(st=dict(rs), inst=inst, pts=pts, by_tag=pts.set_index("Source tag"), jobs=bh.loop_jobs(pts, pid_of, noise, inst, rules))


def have_columns(loop, cols):
    return all(c in cols for c in bh.cols_of(bh.MAP[loop][0]))


def archive(x, span, st):
    """Kept sample numbers of a noise-free series (swinging door, as the historian)."""
    return bh.swinging_door(np.asarray(x, float), float(st["comp_dev_pct_span"]) * span / 100, int(float(st["comp_max_s"]) / DT))


def clock(t, t0):
    return (T0_CLOCK + timedelta(seconds=float(t) - t0)).strftime("%Y-%m-%dT%H:%M:%S") + "-07:00"


def build_sample(name, df, ctx, raw_file):
    """Historian rows of one case and, per loop, what the journal needs (archived PV, truth, alarm events)."""
    case, st, tags, src = CASES[name], ctx["st"], ctx["by_tag"], point_sources()
    bh.G.update(st=st, files=[str(raw_file)])
    rows, loops = [], {}

    def add(tag, asset, signal, unit, idx, val, q=None):
        for n, i in enumerate(idx):
            good = q is None or q[n] == 0
            rows.append((int(i), tag, f"{clock(i * DT, case['t0'])},{asset},{signal},{val[n]:.6g},{unit},"
                                      f"{'Good' if good else 'Uncertain_EngineeringUnitsExceeded'},{tag}"))

    for loop, _pids, spec in ctx["jobs"]:
        if not have_columns(loop, df.columns):
            continue
        _, arch, ev, chk, truth = bh.build_loop((loop, {"PV": f"BS.{loop}.PV"}, spec))
        _, keep, val, q = arch[0]
        r = tags.loc[f"BS.{loop}.PV"]
        add(f"BS.{loop}.PV", r["Asset"], r["Signal"], r["Unit"], keep, val, q)
        loops[loop] = dict(truth=truth.astype(float), meas=bh.measure(truth.astype(float), spec, st)[0], ev=ev, spec=spec, unit=r["Unit"], asset=r["Asset"])
        span = spec["hi"] - spec["lo"] or 1.0
        for pt, source in zip(("SP", "OP"), src.get(loop, (NO_SP, NO_OP)), strict=True):
            tag = f"BS.{loop}.{pt}"
            if isinstance(source, str) or tag not in tags.index:
                continue
            col = source[0]
            x = truth.astype(float) if col == "PV" else df[col].to_numpy(float) if isinstance(col, str) else \
                np.full(len(df), spec["normal"] if col is None else float(col))
            k = archive(x, 100.0 if pt == "OP" else span, st)
            add(tag, tags.loc[tag, "Asset"], tags.loc[tag, "Signal"], tags.loc[tag, "Unit"], k, x[k])
    for tag, asset, signal, unit, span, col, _note in calc_points():
        x = df[col].to_numpy(float)
        k = archive(x, span, st)
        add(tag, asset, signal, unit, k, x[k])
    rows.sort(key=lambda r: (r[0], r[1]))
    return [r[2] for r in rows], loops


# scripted points that measure the same thing as a model signal
TWINS = {"PT-5387": "P_sep3_kPag", "LT-5386": "lvl_sep3_pct", "LT-5781": "lvl_fd_pct"}


def contradictions(df):
    """Note per scripted twin: its range in the delivered historian against the model, T0 to T+90 min."""
    from pf.compare_scripted import on_grid, read_window
    end = T0_CLOCK + timedelta(seconds=AFTER)
    data, out = read_window(bh.SCRIPTED, list(TWINS), T0_CLOCK, end), {}
    for tag, col in TWINS.items():
        g, v = on_grid(data[tag], T0_CLOCK, end), df[col].to_numpy(float)[LEAD // DT:]
        if g is not None:
            worst = int(np.argmax(np.abs(g - v)))
            out[tag] = f"contradicts the model: at T+{worst * DT / 60:.0f} min scripted {g[worst]:.0f}, model {v[worst]:.0f}"
    return out


def mapping(ctx, cols, twin_notes=None):
    """One row per point of the delivered historian plus the CALC points: what it is, or why it is not in the sample."""
    src = point_sources()
    out = []
    for r in ctx["pts"].itertuples(index=False):
        tag = r[0]
        _, loop, pt = tag.split(".", 2)
        if loop not in bh.MAP:
            cls, inc, note = "scripted", "no", (twin_notes or {}).get(loop, "no model value; left out because it can contradict the model points")
        elif not have_columns(loop, cols):
            cls, inc, note = "not run", "no", "needs the WAC beds or the weather, which this example does not run"
        elif pt == "PV":
            expr, mode = bh.MAP[loop]
            cls, inc = "model value", "yes"
            note = expr + {"abs": "", "ratio": "; scaled to the point normal (ratio)", "dev": "; shifted to the point normal"}[mode]
        else:
            source = src.get(loop, (NO_SP, NO_OP))[pt == "OP"]
            cls, inc, note = ("omitted", "no", source) if isinstance(source, str) else (source[1], "yes", source[2])
        out.append((tag, r.Asset, r.Signal, r.Unit, cls, inc, note))
    out += [(t, a, s, u, "calculated estimate", "yes", f"{n}; calculated by the model, not a plant tag, not feedback") for t, a, s, u, _, _, n in calc_points()]
    return pd.DataFrame(out, columns=["Source tag", "Asset", "Signal", "Unit", "Class", "In sample", "Note"])


# ------------------------------------------------------------------ journal
FIELDS = ["event_id", "action_id", "run", "scenario", "placement", "sim_time_s", "t_from_T0_min", "tag", "value", "unit",
          "actor", "trigger", "status", "cause_id", "record_type", "text"]
SETTLE_S = 600
# signal, unit, column, target column or value, band (1 % of span; levels 2 %)
SETTLED = [("PIC-5601", "kPag", "P_hdr_kPag", P["P_hdr_design"] / 1e3 - 101.325, 120.0),
           ("FI-5602", "t/h", "w_pad_total_th", "pad_sp", 8.0),
           ("LIC-5341", "%", "lvl_sep3_pct", 50.0, 2.0),
           ("LIC-5702", "%", "lvl_fd_pct", 50.0, 2.0)]
ORDER = {k: n for n, k in enumerate(("disturbance", "action start", "equipment state", "true crossing", "measured alarm", "trip limit reached",
                                     "acknowledgement", "true return", "alarm return", "action end", "settled", "not settled"))}


def settled(v, target, band, i0):
    """('in band' | 'settled' | 'not settled', sample number from which the signal stays in its band to the end)."""
    out = np.flatnonzero(np.abs(np.asarray(v, float) - target) > band)
    out = out[out >= i0]
    if not out.size:
        return "in band", i0
    k = int(out[-1]) + 1
    return ("settled", k) if (len(v) - 1 - k) * DT >= SETTLE_S else ("not settled", len(v) - 1)


def crossings(truth, spec, st):
    """True limit crossings: the historian's own alarm logic with no noise and no delay."""
    rules = [dict(a, on=0.0, off=0.0) for a in spec["rules"]]
    live = truth > spec["lo"] + float(st["standby_live_pct_span"]) / 100 * (spec["hi"] - spec["lo"]) if spec["normal"] == 0 else None
    ev = bh.alarms_for(truth, rules, spec["lims"], spec["unit"] == "on/off", np.random.default_rng(0), st, live)
    return [e for e in ev if e[4] != "ACK"]


def trip_limits(df, ctx):
    """LT-5x86 and LT-5781 trip settings against the model levels (5 s on-delay, as the model's own trips)."""
    out = []
    checks = [(f"LT-5{i}86", f"lvl_sep{i}_pct", i) for i in range(1, N_OTSG + 1)] + [("LT-5781", "lvl_fd_pct", 0)]
    for tag, col, unit in checks:
        v = df[col].to_numpy(float)
        for kind in ("LL", "HH"):
            lim = ctx["inst"].get(tag, {}).get(kind)
            if lim is None:
                continue
            hit = v >= float(lim) if kind == "HH" else v <= float(lim)
            i = bh.runs_complete(hit, 2)
            if i.size:
                k = int(i[0])
                off = unit and df[f"x_state{unit}"].iloc[k] == "TRIPPED"
                why = "fuel valves already closed" if off else \
                    ("closes blowdown inlet XV-5783" if not unit else "closes the fuel valves")
                out.append((k, tag, kind, float(lim), float(v[k]), why))
    return out


def journal(name, df, applied, log, loops, ctx):
    case, st = CASES[name], ctx["st"]
    t0, ev = case["t0"], []

    def add(t, rtype, tag="", value=None, unit="", actor="", trigger="", status="", text="", action="", key=None, cause=None):
        ev.append(dict(action_id=action, run=name, scenario=SCENARIO if name != "normal_load" else "", placement=PLACEMENT if name != "normal_load" else "",
                       sim_time_s=round(float(t)), t_from_T0_min=round((float(t) - t0) / 60, 2), tag=tag,
                       value="" if value is None else f"{value:.5g}", unit=unit, actor=actor, trigger=trigger, status=status,
                       record_type=rtype, text=text, key=key, cause=cause))

    factor = df["pad_factor"].to_numpy(float)
    ts = df["t_s"].to_numpy(float)
    for a in applied:
        kind = "disturbance" if a["kind"] == "trip" else "action start"
        steam = a["kind"] == "pad_steam"
        add(a["t_applied"], kind, tag="HDR-5601" if steam else f"H-5{a['unit'] + 1}01" if "unit" in a else "V-5701",
            value=100 * a["factor"] if steam else None, unit="% target" if steam else "", actor=a["actor"],
            trigger=a["trigger"], status="applied", text=action_text(a), action=a["id"], key=("act", a["id"]))
        if a["kind"] == "pad_steam":
            nxt = min((b["t_applied"] for b in applied if b["kind"] == "pad_steam" and b["t_applied"] > a["t_applied"]), default=np.inf)
            done = np.flatnonzero((ts > a["t_applied"]) & (ts <= nxt) & (np.abs(factor - a["factor"]) < 1e-9))   # a later action ends this one
            if done.size:
                add(ts[done[0]], "action end", tag="HDR-5601", value=100 * factor[done[0]], unit="%", actor=a["actor"], trigger="ramp complete",
                    status="complete", text=f"Pad steam set points at {100 * factor[done[0]]:.0f} %", action=a["id"], cause=("act", a["id"]))
    for t, unit, change in log:
        if "->" in change:                                          # burner states; the set-point entries of the log are the actions above
            act = next((a["id"] for a in applied if a["kind"] == "trip" and a["t_applied"] == t), None)
            add(t, "equipment state", tag="H-5301" if unit == "OTSG-3" else unit, actor="burner management (model)", trigger="trip" if act else "",
                status=change.split("->")[1].strip(), text=f"{unit} {change}", key=("state", unit, t), cause=("act", act) if act else None)
        elif "SIF-" in change:
            add(t, "equipment state", tag="H-5301" if unit == "OTSG-3" else unit, actor="safety system (model)", trigger=change.split(":")[0],
                status="tripped", text=f"{unit} {change}")
    flame = next((e["key"] for e in ev if e["record_type"] == "equipment state" and e["status"] == "TRIPPED"), None)
    for loop, L in loops.items():
        cause = flame if loop == "BS-5388" else None                # the only alarm whose cause is written in the code
        for i, _, kind, lim, s in crossings(L["truth"], L["spec"], st):
            on = s == "ON"
            add(i * DT, "true crossing" if on else "true return", tag=loop, value=L["truth"][i], unit=L["unit"], actor="model",
                trigger=f"{kind} {lim:g}", status="crossed" if on else "returned", cause=cause if on else None,
                text=f"{loop} model value {'past' if on else 'back inside'} {kind} limit {lim:g} {L['unit']}")
        key = None
        for i, d, kind, lim, s in L["ev"]:
            if s == "ON":
                key = ("alarm", loop, kind, i)
            rtype, actor, word = {"ON": ("measured alarm", "alarm system", "in alarm"), "ACK": ("acknowledgement", "simulated operator", "acknowledged"),
                                  "RTN": ("alarm return", "alarm system", "returned to normal")}[s]
            v = None if s == "ACK" else L["meas"][i]
            add(i * DT + d, rtype, tag=loop, value=v, unit=L["unit"] if v is not None else "", actor=actor, trigger=f"{kind} {lim:g}", status=word,
                text=f"{loop} {kind} {word}", key=key if s == "ON" else None, cause=cause if s == "ON" else key)
    for k, tag, kind, lim, v, why in trip_limits(df, ctx):
        add(k * DT, "trip limit reached", tag=tag, value=v, unit="%", actor="model", trigger=f"{kind} {lim:g}", status="limit reached",
            text=f"{tag} {kind} trip limit reached ({why})")
    i0 = int(t0 // DT)
    for tag, unit, col, target, band in SETTLED:
        v = df[col].to_numpy(float)
        tgt = df[[f"x_pad_sp{j+1}" for j in range(N_PAD)]].sum(axis=1).to_numpy(float) if target == "pad_sp" else np.full(len(v), target)
        what, k = settled(v - tgt, 0.0, band, i0)
        if what == "in band":
            continue
        ok = what == "settled"
        add(k * DT, what, tag=tag, value=v[k], unit=unit, actor="model", trigger=f"within {band:g} {unit} of set point for {SETTLE_S // 60} min",
            status="settled" if ok else "not recovered at end of run",
            text=f"{tag} {'back within' if ok else 'not back within'} {band:g} {unit} of its set point ({tgt[k]:.5g})")
    ev = [e for e in ev if e["sim_time_s"] <= case["t_end"]]
    ev.sort(key=lambda e: (e["sim_time_s"], ORDER[e["record_type"]], e["tag"], e["trigger"]))
    ids = {}
    for n, e in enumerate(ev, 1):
        e["event_id"] = f"{name}-{n:03d}"
        if e["key"] is not None:
            ids[e["key"]] = e["event_id"]
    for e in ev:
        e["cause_id"] = ids.get(e["cause"], "") if e["cause"] else ""
    return pd.DataFrame(ev)[FIELDS]


# ------------------------------------------------------------------ one case, start to finish
def work(job):
    name, via_checkpoint = job
    return name, via_checkpoint, simulate(name, via_checkpoint)


def write_case(name, result, ctx):
    df, applied, log = result
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    raw = d / "series.parquet"
    df.to_parquet(raw, index=False)
    if not CASES[name]["sample"]:
        return
    lines, loops = build_sample(name, df, ctx, raw)
    (d / "historian.csv").write_text("Time,Asset,Signal,Value,Unit,Quality,Source tag\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    journal(name, df, applied, log, loops, ctx).to_csv(d / "journal.csv", index=False, lineterminator="\n")


def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def same_run(a, b):
    """Largest difference between two runs of one case, and whether their actions and equipment states agree."""
    num = a[0].select_dtypes("number").columns
    if a[0].shape != b[0].shape:
        return float("inf"), False
    return float(np.abs(a[0][num].to_numpy(float) - b[0][num].to_numpy(float)).max()), a[1] == b[1] and a[2] == b[2]


def main():
    if not icn.IC_FILE.exists():
        print("no stored normal state: python pf/ic_normal.py")
        return 1
    jobs = [(n, False) for n in CASES] + [("cut_12", False), ("cut_12", True)]
    with ProcessPoolExecutor(max(1, min(len(jobs), (os.cpu_count() or 2) // 2))) as ex:
        res = list(ex.map(work, jobs))
    runs = {n: r for n, _, r in res[:len(CASES)]}
    ctx = context()
    OUT.mkdir(parents=True, exist_ok=True)
    for n, r in runs.items():
        write_case(n, r, ctx)
    mapping(ctx, runs["cut_6"][0].columns, contradictions(runs["cut_6"][0])).to_csv(OUT / "mapping.csv", index=False, lineterminator="\n", encoding="utf-8")
    rep, ck = same_run(runs["cut_12"], res[-2][2]), same_run(runs["cut_12"], res[-1][2])
    meta = dict(scenario=SCENARIO, placement=PLACEMENT, T0=T0_CLOCK.isoformat(), lead_s=LEAD, drum_lambda_s=DRUM_LAMBDA,
                cases={n: {k: v for k, v in c.items() if k != "name"} for n, c in CASES.items()},
                repeat_cut_12=dict(max_difference=rep[0], same_events=rep[1]),
                checkpoint_cut_12=dict(max_difference=ck[0], same_events=ck[1]),
                inputs={"ic_normal.pkl": sha(icn.IC_FILE), "SAGD_DYN_Master.xlsx": sha(ROOT / "register" / "SAGD_DYN_Master.xlsx")})
    (OUT / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    from pf import exercise_report
    return exercise_report.main()


if __name__ == "__main__":
    sys.exit(main())
