"""Phase 7, step 2: turn the 120-day model run into a historian in the source project's delivered form.

Base: the delivered scripted historian (D:\\data\\BS_SAGD_WIN11\\databricks, read only). Every point the model computes
(MAP below, about 150 PVs plus their SP and OP) replaces the scripted point; every other point is copied unchanged, so
the result has the same 1,789 points. Treatment of computed points follows the source project's historian.py exactly:
  measured = truth + noise (INP_Signal_Noise sd, % span; no scripted drift: the physics moves the value),
  transmitter saturation and quality (INP_Run_Settings quality_low_pct / quality_high_pct / sat_margin_pct_span),
  swinging-door compression of truth (comp_dev_pct_span, comp_max_s), archived value = measured,
  alarms ON / ACK / RTN from INP_Instruments limits and INP_Alarm_Rules deadband and delays on the 5 s measured values,
  SP = normal (cascade flow set-points follow the PV; ESP speed set-points from the model),
  OP = op_normal + op_gain x 100 x (PV - normal) / span (the source's rule; the model's valve positions are not exported).
Mapping modes: abs (model value in the point's units), ratio (normal x model / model design), dev (normal + model - model
design); ratio and dev are used where the model's design value differs from the workbook normal (D-46 coupling rule).
TWINS (D-69) are further points that measure something the model already computes (a second transmitter on the same
equipment, or the parts of a computed total) and whose scripted copy differed from it by more than 2 % of scale. Flows after the
disposal tank T-4701 stay scripted: the model has no such tank. They are
kept apart from MAP, which other programs use as the list of model loops.

Writes out/historian/: historian/<day>.csv.gz, events.csv, points.csv, records.csv, aliases.csv, answer_key/placements.csv,
STAMP.json (historian_sha256 by the source's own content hash), README.md, build.json (per-point checks for the gates).
Usage: python pf/build_historian.py [--raw DIR] [--scripted DIR]
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import config, master  # noqa: E402
SCRIPTED = config.SCRIPTED_HISTORIAN                           # delivered scripted historian: read only (pf/config.py)
RAW = ROOT / "out" / "work" / "hist_raw"
OUT = ROOT / "out" / "historian"
DT = 5.0


def build_map():
    """loop tag -> (expression over raw columns, mode). Expressions are column names or 'a+b' sums with a scale '*k'."""
    m = {"PIC-5601": ("P_hdr_kPag", "abs"), "FI-5602": ("w_pad_total_th", "abs"), "TI-5603": ("T_hdr_C", "abs"),
         "PIC-5701": ("P_fd_kPag", "abs"), "LIC-5702": ("lvl_fd_pct", "abs"), "FIC-5710": ("water_bdr_m3d", "abs"),
         "PIC-4518": ("P_bfw_kPag", "abs"), "FI-4519": ("w_bfw_total_th", "abs"),
         "LIC-2202A": ("oil_lic_pct_A", "abs"), "LIC-2202B": ("oil_lic_pct_B", "abs"),
         "AI-2207A": ("oil_wc_pct_A", "abs"), "AI-2207B": ("oil_wc_pct_B", "abs"),
         "EI-2306A": ("oil_grid_kV_A", "abs"), "EI-2306B": ("oil_grid_kV_B", "abs"),
         "AI-2308A": ("oil_bsw_pct_A", "abs"), "AI-2308B": ("oil_bsw_pct_B", "abs"), "AT-2603": ("oil_lact_bsw_pct", "abs"),
         "FI-2105": ("field_L_cpf_kgs", "ratio"), "FQI-2601": ("oil_oil_out_m3h_A+oil_oil_out_m3h_B", "ratio"),
         "TIC-2402": ("gly_T_dilbit_tanks_C", "abs"), "TI-2606": ("gly_T_lact_C", "abs"), "TIC-3102": ("gly_T_water_skim_C", "abs"),
         "FI-3103": ("oil_water_out_m3h_A+oil_water_out_m3h_B", "ratio"),
         "TI-3204A": ("gly_T_skim_tank_A_C", "abs"), "TI-3204B": ("gly_T_skim_tank_B_C", "abs"),
         "LIC-3501": ("water_T3501_lvl_pct", "dev"), "FIC-3502": ("water_F3502_m3d", "ratio"), "FIC-4102": ("water_makeup_m3d", "ratio"),
         "LIC-4501": ("water_T4501_lvl_pct", "abs"), "AT-4410C": ("wac_C_hardness", "abs"), "AT-4410D": ("wac_D_hardness", "dev"),
         "TIC-6503": ("gly_T_supply_C", "abs"), "TI-6504": ("gly_T_return_C", "abs"), "FI-6505": ("gly_glycol_flow_m3h", "abs"),
         "TI-6001": ("ambient_C", "abs")}
    for j in range(1, 7):
        m[f"FI-561{j}"] = (f"w_pad{j}_kgs*3.6", "abs")
        m[f"FI-1{j}20"] = (f"w_pad{j}_kgs*3.6", "abs")
        m[f"PIC-1{j}10"] = (f"P_padhdr{j}_kPag", "abs")
    for i in range(1, 6):
        m.update({f"AIC-5{i}20": (f"quality{i}_pct", "abs"), f"FIC-5{i}21": (f"fuel{i}_Sm3h", "abs"), f"AIC-5{i}32": (f"o2_{i}_pct", "abs"),
                  f"PI-5{i}37": (f"P_sep{i}_kPag", "abs"), f"LIC-5{i}41": (f"lvl_sep{i}_pct", "abs"),
                  f"FI-5{i}42": (f"w_steam{i}_kgs*3.6", "abs"), f"BS-5{i}88": (f"flame{i}", "abs")})
    for k in range(1, 10):
        w = f"wp130{k}_"
        m.update({f"TDIC-136{k}": (w + "subcool_C", "abs"), f"TI-135{k}": (w + "motor_temp_C", "abs"),
                  f"TT-139{k}": (w + "wellhead_temp_C", "abs"), f"SIC-137{k}": (w + "esp_speed_Hz", "abs"),
                  f"II-137{k}": (w + "esp_current_A", "abs")})
    return m


def build_twins():
    """loop tag -> (expression, mode) as in MAP, for the points whose scripted copy contradicted the model (D-69)."""
    m = {"PT-5681": ("P_hdr_kPag", "abs"), "LT-5781": ("lvl_fd_pct", "abs"), "FT-4582": ("w_bfw_total_th*0.2", "abs"),
         "FI-5714": ("w_lp_kgs*3.6", "abs"), "FI-5711": ("w_disp_kgs*86.4+water_bdr_m3d*-1", "abs"),
         "FQI-6101": ("+".join(f"fuel{i}_Sm3h*24" for i in range(1, 6)), "dev"),      # gas bought takes the whole fuel swing
         "FQI-1820": ("water_makeup_m3d", "ratio"), "FI-9601": ("water_makeup_m3d", "ratio"),
         "FIC-3205": ("water_pw_m3d", "ratio"), "FIC-3401": ("water_pw_m3d", "ratio"),
         "FI-2412": ("oil_oil_out_m3h_A+oil_oil_out_m3h_B", "ratio"), "FI-9203": ("pad3_at_cpf", "ratio")}
    for i in range(1, 6):
        m.update({f"PT-5{i}87": (f"P_sep{i}_kPag", "abs"), f"LT-5{i}86": (f"lvl_sep{i}_pct", "abs"), f"TI-5{i}38": (f"T_out{i}_C", "abs")})
        for k in range(1, 5):                                                          # four equal passes; kg/s to t/h per pass
            m.update({f"FIC-5{i}1{k}": (f"w_bfw{i}_kgs*0.9", "abs"), f"FT-5{i}8{k}": (f"w_bfw{i}_kgs*0.9", "abs")})
    for a in "ABCDE":                                                                  # five equal pumps; F is on standby
        m[f"FIC-4503{a}"] = ("w_bfw_total_th*0.2", "abs")
    for w in range(1, 5):                                                              # source wells; well 5 is off
        m[f"FI-180{w}"] = ("water_makeup_m3d", "ratio")
    for a in "AB":
        m.update({f"FI-2309{a}": (f"oil_oil_out_m3h_{a}", "ratio"), f"FI-2305{a}": (f"treater_water_{a}", "ratio"),
                  f"FI-2206{a}": (f"fwko_water_{a}", "ratio"), f"TI-2205{a}": (f"oil_T_C_{a}", "abs"), f"FI-3303{a}": ("water_pw_m3d", "ratio")})
    return m


def treater_water(a):
    """Water leaving treater a, m3/h: water in the FWKO oil less water in the treated oil (pf/oil_treating.py, Train._out)."""
    def f(df):
        wc, bsw = df[f"oil_wc_pct_{a}"].astype(float) / 100, df[f"oil_bsw_pct_{a}"].astype(float) / 100
        return df[f"oil_oil_out_m3h_{a}"] * (wc / (1 - wc) - bsw / (1 - bsw))
    return f


def pad3_at_cpf(df):
    """Pad 3 liquid at the plant inlet: produced flow after the emulsion line delay (about 2 h)."""
    from pf.plant import Field
    x = df["field_L3_kgs"].to_numpy(float)
    n = int(Field().delay[3] / DT)
    return np.concatenate([np.full(n, x[0]), x[:-n]])


DERIVED = {"pad3_at_cpf": (["field_L3_kgs"], pad3_at_cpf)}                  # name -> (raw columns, function of the raw frame)
for _a in "AB":
    _c = [f"oil_wc_pct_{_a}", f"oil_bsw_pct_{_a}", f"oil_oil_out_m3h_{_a}"]
    DERIVED[f"treater_water_{_a}"] = (_c, treater_water(_a))
    DERIVED[f"fwko_water_{_a}"] = ([*_c, f"oil_water_out_m3h_{_a}"], lambda df, a=_a: df[f"oil_water_out_m3h_{a}"] - treater_water(a)(df))

MAP = build_map()
TWINS = build_twins()
COMPUTED = {**MAP, **TWINS}                                                 # MAP first: its loops keep their noise sequence
SP_FOLLOWS_PV = {"FIC-5121", "FIC-5221", "FIC-5321", "FIC-5421", "FIC-5521", "FIC-3502", "FIC-4102", "FIC-5710",   # cascade set-points
                 *(t for t in TWINS if t.startswith(("FIC-5", "FIC-4503")))}
SP_COLUMN = {f"SIC-137{k}": f"wp130{k}_esp_sp_Hz" for k in range(1, 10)}


def cols_of(expr):
    return [re.sub(r"\*.*$", "", c) for c in expr.split("+")]


def evaluate(expr, df):
    tot = 0.0
    for c in expr.split("+"):
        name, _, k = c.partition("*")
        tot = tot + df[name].to_numpy(np.float64) * (float(k) if k else 1.0)
    return tot


def settings():
    wb = master.wb()
    rs = {r[0]: r[1] for r in wb["INP_Run_Settings"].iter_rows(values_only=True) if r[0]}
    noise = [(re.compile(r[0]), float(r[1] or 0)) for r in list(wb["INP_Signal_Noise"].iter_rows(values_only=True))[1:] if r[0]]
    inst = {}
    for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:]:
        if r[0]:
            inst[r[0]] = {"LL": r[12], "L": r[13], "H": r[14], "HH": r[15], "function": r[7]}
    rules = {}
    for r in list(wb["INP_Alarm_Rules"].iter_rows(values_only=True))[1:]:
        if r[1]:
            rules.setdefault(r[1], []).append(dict(rid=r[0], type=r[4], db=float(r[5] or 0), on=float(r[6] or 0), off=float(r[7] or 0),
                                                   cls=r[9] or "ALARM"))
    steps = {}
    for r in list(wb["INP_Scenario_Steps"].iter_rows(values_only=True))[1:]:
        if r[0] and r[9]:
            steps.setdefault(r[0], set()).add(r[9])
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}
    for sid, r in scen.items():
        steps.setdefault(sid, set()).add(r[3])
    return rs, noise, inst, rules, steps


# ------------------------------------------------------------------ algorithms, as the source historian.py
def swinging_door(x, e, maxgap):
    keep, s, n = [0], 0, len(x)
    while s < n - 1:
        w = 512
        while True:
            end = min(n, s + 1 + w)
            dt = np.arange(1, end - s)
            seg = x[s + 1:end]
            up = np.minimum.accumulate((seg + e - x[s]) / dt)
            lo = np.maximum.accumulate((seg - e - x[s]) / dt)
            bad = np.flatnonzero(lo > up)
            if bad.size:
                nxt = s + bad[0]
                break
            if end >= n:
                nxt = n - 1
                break
            if end - s > maxgap:
                nxt = s + maxgap
                break
            w *= 4
        nxt = min(max(nxt, s + 1), s + maxgap)
        m = nxt - s
        sl = (seg[:m] - x[s]) / dt[:m]
        upp = np.concatenate(([np.inf], up[:m - 1]))
        lop = np.concatenate(([-np.inf], lo[:m - 1]))
        ok = np.flatnonzero((sl <= upp + 1e-12) & (sl >= lop - 1e-12))
        nxt = s + 1 + int(ok[-1])
        keep.append(nxt)
        s = nxt
    return np.array(keep, dtype=np.int64)


def runs_complete(mask, k):
    if k <= 1:
        return np.flatnonzero(mask)
    cs = np.concatenate([[0], np.cumsum(mask, dtype=np.int64)])
    return np.flatnonzero((cs[k:] - cs[:-k]) == k) + k - 1


def alarms_for(meas, rules, lims, onoff, rng, st, live):
    ev = []
    for a in rules:
        lim = lims.get(a["type"])
        if lim is None:
            continue
        lim, typ = float(lim), a["type"]
        if typ in ("H", "HH"):
            on, off = meas > lim, meas < lim - a["db"]
        else:
            on = (meas <= lim) if onoff else (meas < lim)
            off = (meas > lim) if onoff else (meas > lim + a["db"])
        if live is not None and typ in ("L", "LL") and a["cls"] != "TRIP":
            on = on & live
        if not on.any():
            continue
        c_on = runs_complete(on, max(1, int(round(a["on"] / DT)) + 1))
        c_off = runs_complete(off, max(1, int(round(a["off"] / DT))))
        pos = 0
        while True:
            k = np.searchsorted(c_on, pos)
            if k >= len(c_on):
                break
            i_on = int(c_on[k])
            j = np.searchsorted(c_off, i_on + 1)
            i_rtn = int(c_off[j]) if j < len(c_off) else None
            ack = max(float(st["ack_min_s"]), rng.normal(float(st["ack_delay_mean_s"]), float(st["ack_delay_sd_s"])))
            ev.append((i_on, 0.0, typ, lim, "ON"))
            ev.append((i_on, round(ack), typ, lim, "ACK"))
            if i_rtn is not None:
                ev.append((i_rtn, 0.0, typ, lim, "RTN"))
                pos = i_rtn + 1
            else:
                break
    return ev


# ------------------------------------------------------------------ per-loop worker
def loop_jobs(pts, pid_of, noise, inst, rules, loops=MAP):
    """One job (loop, point ids, spec) per model-computed loop; also used by pf/exercise.py, so both treat a loop alike."""
    jobs = []
    for k, loop in enumerate(loops):
        pv = f"BS.{loop}.PV"
        if pv not in pid_of:
            continue
        r = pts.loc[pid_of[pv]]
        nsd = next(sd for rx, sd in noise if rx.search(loop))
        lims = {t: inst.get(loop, {}).get(t) for t in ("LL", "L", "H", "HH")}
        spec = dict(k=k, lo=float(r["Range low"]), hi=float(r["Range high"]), normal=float(r["Normal"]), noise_sd=nsd,
                    unit=r["Unit"], discrete=r["Unit"] == "on/off", rules=rules.get(loop, []),
                    lims={t: v for t, v in lims.items() if v is not None})
        pids = {pt: pid_of.get(f"BS.{loop}.{pt}") for pt in ("PV", "SP", "OP")}
        jobs.append((loop, pids, spec))
    return jobs


G = {}


def init_worker(g):
    G.update(g)


def measure(truth, spec, st):
    """Measured value and quality flag on the 5 s grid, and the loop's random generator (alarms_for goes on with it)."""
    lo, hi = spec["lo"], spec["hi"]
    span = hi - lo or 1.0
    rng = np.random.default_rng([int(st["seed"]), 100000 + spec["k"]])
    meas = truth + rng.standard_normal(len(truth)) * spec["noise_sd"] * span / 100.0
    lo_q, hi_q = lo + span * float(st["quality_low_pct"]) / 100, lo + span * float(st["quality_high_pct"]) / 100
    sat = float(st["sat_margin_pct_span"]) / 100.0 * span
    if spec["discrete"]:
        meas = truth.copy()
    meas = np.clip(meas, lo_q - sat, hi_q + sat)
    return meas, ((meas < lo_q) | (meas > hi_q)).astype(np.int8), rng, (lo_q - sat, hi_q + sat)


def build_loop(job):
    """job: (loop, pid_pv, pid_sp, pid_op, spec). Returns archived rows, alarm events and checks."""
    loop, pids, spec = job
    st = G["st"]
    expr, mode = COMPUTED[loop]
    raw = [c for name in cols_of(expr) for c in (DERIVED[name][0] if name in DERIVED else [name])]
    df = pd.concat([pd.read_parquet(f, columns=sorted(set(raw + ([SP_COLUMN[loop]] if loop in SP_COLUMN else []))))
                    for f in G["files"]], ignore_index=True)
    for name in cols_of(expr):
        if name in DERIVED:
            df[name] = DERIVED[name][1](df)
    x = evaluate(expr, df)
    x0 = float(x[0])                                                   # model design value (t = 0 is the design state)
    lo, hi, normal = spec["lo"], spec["hi"], spec["normal"]
    span = hi - lo or 1.0
    if mode == "ratio":
        truth = normal * x / x0 if x0 else x
    elif mode == "dev":
        truth = normal + (x - x0)
    else:
        truth = x
    n = len(truth)
    meas, qual, rng, clip = measure(truth, spec, st)
    sat = float(st["sat_margin_pct_span"]) / 100.0 * span
    dev_pct, maxgap = float(st["comp_dev_pct_span"]), int(float(st["comp_max_s"]) / DT)
    rows, errs = [], {}

    def archive(name, tru, mea, q, rr=span):
        e = 1e-9 if spec["discrete"] else dev_pct * rr / 100.0
        keep = swinging_door(tru, e, maxgap)
        qc = np.flatnonzero(np.diff(q)) + 1
        keep = np.union1d(keep, np.union1d(qc, qc - 1))
        rec = np.interp(np.arange(n), keep, mea[keep])
        errs[name] = float(np.max(np.abs(rec - tru)) / rr * 100.0)
        rows.append((pids[name], keep.astype(np.int64), mea[keep], q[keep]))

    archive("PV", np.clip(truth, *clip), meas, qual)
    if pids.get("SP") is not None:
        if loop in SP_COLUMN:
            sp = df[SP_COLUMN[loop]].to_numpy(np.float64)
        elif loop in SP_FOLLOWS_PV:
            sp = truth.copy()
        else:
            sp = np.full(n, normal)
        archive("SP", sp, sp, np.zeros(n, np.int8))
    if pids.get("OP") is not None:
        op = float(st["op_normal_pct"]) + float(st["op_gain"]) * 100.0 * (truth - normal) / span
        op = np.where(truth <= lo + sat, 0.0, np.clip(op, 0, 100))
        archive("OP", op, op, np.zeros(n, np.int8), rr=100.0)
    live = truth > lo + float(st["standby_live_pct_span"]) / 100.0 * span if normal == 0 else None
    ev = alarms_for(meas, spec["rules"], spec["lims"], spec["unit"] == "on/off", rng, st, live)
    chk = dict(loop=loop, mode=mode, model_design=x0, normal=normal, span=span, design_dev_pct_span=abs(x0 - normal) / span * 100,
               arch_err_pct=errs, noise_sd=spec["noise_sd"], tmin=float(truth.min()), tmax=float(truth.max()),
               n_arch=int(sum(len(r[1]) for r in rows)))
    return loop, rows, ev, chk, truth.astype(np.float32)


def fmt_time(start, i):
    return (start + timedelta(seconds=float(i) * DT)).strftime("%Y-%m-%dT%H:%M:%S") + "-07:00"


def write_day(job):
    day_name, scripted_path, comp, start, i0, out_dir, pts_vals = job
    with gzip.open(scripted_path, "rt", encoding="utf-8", newline="") as f:
        head = f.readline()
        lines = f.read().splitlines()
    drop = G["computed_tags"]
    pid_of = G["pid_of"]
    rows = []
    for ln in lines:                                                   # scripted rows of points the model does not compute
        tag = ln.rsplit(",", 1)[1]
        if tag in drop:
            continue
        rows.append((ln[:19], pid_of.get(tag, 99999), ln))
    for pid, idx, val, q in comp:                                      # computed rows
        a, u, s = pts_vals[pid]
        t = fmt_time(start, idx)
        rows.append((t[:19], pid, f"{t},{a},{s},{val:.6g},{u},{'Good' if q == 0 else 'Uncertain_EngineeringUnitsExceeded'},{G['src_tag'][pid]}"))
    rows.sort(key=lambda r: (r[0], r[1]))
    p = out_dir / day_name
    with gzip.open(p, "wt", encoding="utf-8", newline="") as f:
        f.write(head)
        f.write("\n".join(r[2] for r in rows) + "\n")
    return day_name, len(rows)


def content_sha256(files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.name.encode())
        with gzip.open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    return h.hexdigest()


def main(raw=RAW, scripted=SCRIPTED):
    t_wall = time.time()
    rs, noise, inst, rules, steps = settings()
    meta = json.loads((raw / "run.json").read_text(encoding="utf-8"))
    start = datetime.fromisoformat(meta["start_mst"])
    files = sorted(raw.glob("*.parquet"))
    days = [f.stem for f in files]
    pts = pd.read_csv(scripted / "points.csv", dtype=str, keep_default_na=False)
    pts["pid"] = range(len(pts))
    pid_of = dict(zip(pts["Source tag"], pts["pid"], strict=True))
    st = dict(rs)
    jobs = loop_jobs(pts, pid_of, noise, inst, rules, COMPUTED)
    computed_tags = {f"BS.{j[0]}.{pt}" for j in jobs for pt in ("PV", "SP", "OP") if f"BS.{j[0]}.{pt}" in pid_of}
    g = dict(st=st, files=[str(f) for f in files], computed_tags=computed_tags, pid_of=pid_of,
             src_tag=dict(zip(pts["pid"], pts["Source tag"], strict=True)))
    workers = max(1, (os.cpu_count() or 2) // 2)
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker, initargs=(g,)) as ex:
        res = list(ex.map(build_loop, jobs))
    print(f"{len(res)} computed loops built ({time.time() - t_wall:.0f} s)", flush=True)

    # ---- archive rows by day
    n_day = int(86400 / DT)
    comp_by_day = {d: [] for d in range(len(days))}
    for loop, rows, ev, _chk, _ in res:
        for pid, idx, val, q in rows:
            for i, v, qq in zip(idx, val, q, strict=True):
                comp_by_day.setdefault(int(i // n_day), []).append((pid, int(i), float(v), int(qq)))
    pts_vals = {int(p): (a, u, s) for p, a, u, s in zip(pts["pid"], pts["Asset"], pts["Unit"], pts["Signal"], strict=True)}
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "historian").mkdir(parents=True)
    (OUT / "answer_key").mkdir()
    wjobs = [(f"{d}.csv.gz", scripted / "historian" / f"{d}.csv.gz", comp_by_day.get(k, []), start, k * n_day, OUT / "historian", pts_vals)
             for k, d in enumerate(days)]
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker, initargs=(g,)) as ex:
        written = list(ex.map(write_day, wjobs))
    print(f"{len(written)} day files written ({time.time() - t_wall:.0f} s)", flush=True)

    # ---- events: computed alarms + model events + scripted events not replaced
    ev_rows = []
    for loop, rows, ev, _chk, _ in res:
        r = pts.loc[pid_of[f"BS.{loop}.PV"]]
        for i, d, typ, lim, s in ev:
            ev_rows.append((i * DT + d, r["Asset"], "ALARM", s, f"{loop} {typ} ({lim:g} {r['Unit']})"))
    em = pd.read_csv(raw / "events_model.csv")
    for t, a, et, sa, src in em.itertuples(index=False):
        ev_rows.append((float(t), a, et, sa, src))
    t_end_s = len(days) * 86400.0
    pl = pd.read_csv(scripted / "answer_key" / "placements.csv", dtype=str)
    win = []
    for _, r in pl.iterrows():
        ws = (datetime.fromisoformat(r["Window start"][:19]) - start).total_seconds()
        we = (datetime.fromisoformat(r["Window end"][:19]) - start).total_seconds()
        win.append((ws, we, r["Scenario ID"]))
    sev = pd.read_csv(scripted / "events.csv", dtype=str, keep_default_na=False)
    kept = []
    for r in sev.itertuples(index=False):
        t = (datetime.fromisoformat(r[0][:19]) - start).total_seconds()
        if t >= t_end_s:
            continue
        et, src = r[2], r[4]
        if et == "ALARM" and re.match(r"^(\S+) (LL|L|H|HH)\b", src) and re.match(r"^(\S+)", src).group(1) in COMPUTED:
            continue                                                    # replaced by the computed alarm
        if et == "TRIP":
            continue                                                    # trips come from the model
        if et != "ALARM" and any(ws <= t <= we and r[1] in steps.get(sid, ()) for ws, we, sid in win if sid != "SCN-000"):
            continue                                                    # scripted scenario action: the model's own actions replace it
        kept.append((t, *r[1:]))
    allev = sorted(ev_rows + kept, key=lambda e: (e[0], e[1]))
    with open(OUT / "events.csv", "w", encoding="utf-8", newline="") as f:
        f.write("Time,Asset,Event type,State/Action,Source\n")
        for t, a, et, sa, src in allev:
            ts = (start + timedelta(seconds=round(t))).strftime("%Y-%m-%dT%H:%M:%S") + "-07:00"
            q = lambda s: f'"{s}"' if ("," in str(s) or '"' in str(s)) else str(s)  # noqa: E731
            f.write(f"{ts},{q(a)},{et},{q(sa)},{q(src)}\n")

    # ---- answer key with the model's observed alarms in each window
    obs = []
    on = [(t, src) for t, a, et, sa, src in allev if et == "ALARM" and sa == "ON"]
    for (ws, we, sid), (_, r) in zip(win, pl.iterrows(), strict=True):
        T0 = (datetime.fromisoformat(r["T0"][:19]) - start).total_seconds()
        got = [f"{re.match(r'^(\S+ \S+)', s).group(1)} T{(t - T0) / 60:+.1f}" for t, s in on if ws <= t <= we]
        obs.append("; ".join(got))
    pl["Observed alarms (T min)"] = obs
    pl = pl[[(datetime.fromisoformat(r[:19]) - start).total_seconds() < t_end_s for r in pl["Window start"]]]
    pl.to_csv(OUT / "answer_key" / "placements.csv", index=False)
    for f in ("points.csv", "records.csv", "aliases.csv"):
        shutil.copy2(scripted / f, OUT / f)
    day_files = sorted((OUT / "historian").glob("*.csv.gz"))
    sha = content_sha256(day_files)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    scripted_stamp = json.loads((scripted / "STAMP.json").read_text(encoding="utf-8"))
    stamp = {"historian_sha256": sha, "builder": "DWSIM_SAGD_DYNAMIC pf/build_historian.py", "model_commit": commit,
             "built_at": datetime.now().isoformat(timespec="seconds"), "days": len(days), "trial": meta.get("trial", False),
             "computed_loops": len(res), "computed_points": len(computed_tags),
             "scripted_base": str(scripted), "scripted_base_historian_sha256": scripted_stamp.get("historian_sha256")}
    (OUT / "STAMP.json").write_text(json.dumps(stamp, indent=1), encoding="utf-8")
    (OUT / "build.json").write_text(json.dumps(dict(stamp=stamp, run=meta, checks=[r[3] for r in res],
                                                    windows=[dict(ws=a, we=b, sid=c) for a, b, c in win]), indent=1, default=str), encoding="utf-8")
    np.savez_compressed(ROOT / "out" / "work" / "hist_truth.npz", **{r[0]: r[4] for r in res})
    readme = f"""# Computed historian (DWSIM_SAGD_DYNAMIC)

Same form as the delivered Blue Star historian (`Time,Asset,Signal,Value,Unit,Quality,Source tag`; one gzip CSV per MST day;
events.csv, points.csv, answer_key/placements.csv, STAMP.json with the same content hash).

- {len(res)} loops ({len(computed_tags)} points: PV, SP, OP) come from the physics model: one continuous {len(days)}-day run of the
  coupled plant with every placement of INP_Scenario_Schedule applied as an initiating event and alarm-anchored operator actions.
- The other {len(pts) - len(computed_tags)} points are copied unchanged from the delivered scripted historian ({scripted}).
- Alarms of computed loops, trips, OTSG states and the operator actions of computed scenarios come from the model; other
  events are the delivered ones.
- Noise, compression, quality and the OP rule follow the source project's historian.py. Model commit {commit}.
- Built {stamp['built_at']}. Synthetic data for demos and training; not plant data.
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    print(f"historian built: {len(days)} days, {len(res)} computed loops, {len(allev)} events, sha256 {sha[:16]} ({time.time() - t_wall:.0f} s)")
    return 0


if __name__ == "__main__":
    a = sys.argv
    raw = Path(a[a.index("--raw") + 1]) if "--raw" in a else RAW
    scr = Path(a[a.index("--scripted") + 1]) if "--scripted" in a else SCRIPTED
    sys.exit(main(raw, scr))
