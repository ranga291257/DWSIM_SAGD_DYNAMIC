"""Phase 7 gate: the computed historian in out/historian/ against the source project's own historian checks
(H1 to H7 of historian.py, the delivery format and hash checks of delivery.py / deliv.py, question gate Q1), re-implemented
here because this project may not run or write in the source project.

Placement windows: the delivered window (answer_key) widened to cover the model's own capsule (event start to end of the
operator sequence), since the physics may start earlier or recover later than the script.
Usage: python pf/test_phase7.py            -> out/test_phase7.md
"""
import gzip
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import master  # noqa: E402
from pf import known_findings as kf  # noqa: E402
from pf.gates import Gate  # noqa: E402
OUT = ROOT / "out" / "historian"
HEADER = "Time,Asset,Signal,Value,Unit,Quality,Source tag"
TIME_RX = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d-07:00$")
QUAL = {"Good", "Uncertain_EngineeringUnitsExceeded"}
DRIVERS = {"TI-6001"}                                    # boundary conditions, not process values
H5_LATE_S = 24 * 3600.0                                  # H5 proof: back within 1 % this long after the window (slowest lag: field tau_pad_response 24 h)


def main():
    g = Gate("Phase 7 historian gate", ROOT / "out" / "test_phase7.md", echo=True)   # placements vary with run length: no expects
    report = g.check

    b = json.loads((OUT / "build.json").read_text(encoding="utf-8"))
    stamp, run, checks = b["stamp"], b["run"], {c["loop"]: c for c in b["checks"]}
    start = datetime.fromisoformat(run["start_mst"])
    files = sorted((OUT / "historian").glob("*.csv.gz"))

    # ---- F1 format, F3 point coverage
    bad, seen, n_rows, qual = [], set(), 0, defaultdict(int)
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            head = fh.readline().rstrip("\n")
            if head != HEADER:
                bad.append(f"{f.name}: header")
            prev = ""
            for ln in fh:
                p = ln.rstrip("\n").split(",")
                n_rows += 1
                if len(p) != 7 or not TIME_RX.match(p[0]) or p[5] not in QUAL or p[0][:10] != f.name[:10] or p[0] < prev:
                    bad.append(f"{f.name}: {ln[:80]}")
                    if len(bad) > 5:
                        break
                    continue
                float(p[3])
                prev = p[0]
                seen.add(p[6])
                qual[p[5]] += 1
    report("format (delivery/deliv reader)", not bad and len(files) == run["days"],
           f"{len(files)} day files for {run['days']} days, {n_rows:,} rows, header exact, ISO time with -07:00, day matches file, "
           f"sorted, 7 fields, Quality {dict(qual)}" + (f"; problems: {bad[:5]}" if bad else ""))
    sha = hashlib.sha256()
    for f in files:
        sha.update(f.name.encode())
        with gzip.open(f, "rb") as fh:
            for blk in iter(lambda: fh.read(1 << 20), b""):
                sha.update(blk)
    report("STAMP historian_sha256 (source content hash)", sha.hexdigest() == stamp["historian_sha256"], sha.hexdigest()[:16])
    pts = pd.read_csv(OUT / "points.csv", dtype=str, keep_default_na=False)
    missing = [t for t in pts["Source tag"] if t not in seen]
    report("Q1 every point has archived values", not missing, f"{len(pts) - len(missing)} of {len(pts)} points" + (f"; missing {missing[:8]}" if missing else ""))

    # ---- model design against workbook normals (abs-mapped points)
    dev = {k: round(c["design_dev_pct_span"], 2) for k, c in checks.items() if c["mode"] == "abs" and k not in DRIVERS and c["design_dev_pct_span"] > 2.0}
    report("model design value = workbook normal (within 2 % of span) for directly mapped points", not dev,
           f"{sum(1 for c in checks.values() if c['mode'] == 'abs')} direct, {sum(1 for c in checks.values() if c['mode'] != 'abs')} by ratio or offset" + (f"; off: {dev}" if dev else ""))

    # ---- events, placements
    ev = pd.read_csv(OUT / "events.csv", dtype=str, keep_default_na=False)
    ev["t"] = [(datetime.fromisoformat(t[:19]) - start).total_seconds() for t in ev["Time"]]
    on = ev[(ev["Event type"] == "ALARM") & (ev["State/Action"] == "ON")].copy()
    on["key"] = [re.match(r"^(\S+ \S+)", s).group(1) for s in on["Source"]]
    on["loop"] = [k.split()[0] for k in on["key"]]
    on = on[on["loop"].isin(checks)]                                     # computed loops only; scripted ones are the source's
    wb = master.wb()
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}
    akey = {r["Placement ID"]: r for _, r in pd.read_csv(OUT / "answer_key" / "placements.csv", dtype=str).iterrows()}
    wins = []
    for q in run["placements"]:
        T0 = (datetime.fromisoformat(q["T0"]) - start).total_seconds()
        ws, we = q["t_start"] - 600, q["t_end"]
        a = akey.get(q["pid"])
        if a is not None and abs((datetime.fromisoformat(a["T0"][:19]) - start).total_seconds() - T0) < 1:
            ws = min(ws, (datetime.fromisoformat(a["Window start"][:19]) - start).total_seconds())
            we = max(we, (datetime.fromisoformat(a["Window end"][:19]) - start).total_seconds())
        wins.append((q, T0, ws, we))
    first_times = {}
    for q, T0, ws, we in wins:
        sid, pid = q["sid"], q["pid"]
        exp = [s.strip() for s in str(scen[sid][9]).split(";") if s.strip() and s.strip() != "None"]
        w = on[(on["t"] >= ws) & (on["t"] <= we)].sort_values("t")
        got = dict(zip(w["key"][::-1], w["t"][::-1], strict=True))                     # first occurrence of each
        first_times[pid] = {k: (t - T0) / 60 for k, t in got.items()}
        anchor = scen[sid][5]
        first = w.iloc[0]["key"] if len(w) else None
        h1 = first == anchor and abs(got.get(anchor, 1e9) - T0) <= 60
        miss = [e for e in exp if e not in got]
        h1_ids, h1_rest = kf.explain(sid, [anchor])                         # the anchor itself is a known miss
        report(f"H1 {pid} {sid} first alarm is the anchor {anchor} within 1 min of T0", h1,
               f"first alarm {first or 'none'} at T{(got[first] - T0) / 60:+.2f} min" if first else "no alarm in the window",
               known=h1_ids if not h1_rest else ())
        ids, rest = kf.explain(sid, miss)
        report(f"H2 {pid} {sid} expected alarms", not miss,
               f"{len(exp) - len(miss)} of {len(exp)}; missing {miss or 'none'}; extra {sorted(set(got) - set(exp)) or 'none'}",
               known=ids if not rest else ())
    inside = np.zeros(len(on), bool)
    for q, T0, ws, we in wins:
        inside |= (on["t"].to_numpy() >= ws) & (on["t"].to_numpy() <= we)
    outside = on[~inside]
    report("H3 no alarm of a computed loop outside the placement windows", outside.empty,
           f"{len(on)} alarm ON events of computed loops, {len(outside)} outside" + (f": {list(zip(outside['Time'], outside['key'], strict=True))[:8]}" if len(outside) else ""))
    tr = np.load(ROOT / "out" / "work" / "hist_truth.npz")
    by_sid = defaultdict(list)
    for q, *_ in wins:
        by_sid[q["sid"]].append(q)
    for sid, qs in by_sid.items():
        if len(qs) < 2:
            continue
        a, c = first_times[qs[0]["pid"]], first_times[qs[1]["pid"]]
        common = set(a) & set(c)
        diff = {k: round(abs(a[k] - c[k]), 2) for k in common if abs(a[k] - c[k]) > 1.0}
        # a known H4 finding counts only if the loop's truth is the same in both copies (then noise alone moved the alarm)
        ids, proof = [], []
        for k in diff:
            loop, fid = k.split()[0], kf.for_gate("H4", k, sid)
            n = int((qs[0]["t_end"] - qs[0]["t_start"]) / 5)
            x = [tr[loop][int(q["t_start"] / 5):int(q["t_start"] / 5) + n] for q in qs]
            same = float(np.max(np.abs(x[0] - x[1]))) / checks[loop]["span"] * 100
            proof.append(f"{loop} truth differs by {same:.4f} % of span between copies")
            if fid and same < 0.01:
                ids.append(fid)
        known = ids if diff and len(ids) == len(diff) and set(a) == set(c) else ()
        report(f"H4 {sid} copies {qs[0]['pid']} and {qs[1]['pid']} give the same alarm times within 1 min", not diff and set(a) == set(c),
               f"{len(common)} alarms in both; differences over 1 min: {diff or 'none'}; only in one: {sorted(set(a) ^ set(c)) or 'none'}"
               + (f"; {'; '.join(proof)}" if proof else ""), known=sorted(set(known)))

    # ---- H5 end at baseline, H6 archive error, H7 levels
    h5 = []
    for q, T0, ws, we in wins:
        i0, i1 = int(max(ws - 300, 0) / 5), int(min(we, run["days"] * 86400 - 5) / 5)
        for loop, c in checks.items():
            if loop in DRIVERS:
                continue
            x = tr[loop]
            d = abs(float(x[i1]) - float(x[i0])) / c["span"] * 100
            if d > 1.0:
                i2 = int(min(we + H5_LATE_S, run["days"] * 86400 - 5) / 5)       # back later? (proof for a known finding)
                late = abs(float(x[i2]) - float(x[i0])) / c["span"] * 100
                h5.append((q["pid"], loop, round(d, 2), round(late, 2)))
    h5_ids = {kf.for_gate("H5", loop) for _, loop, _, late in h5 if late <= 1.0}
    h5_known = sorted(h5_ids) if h5 and None not in h5_ids and all(late <= 1.0 and kf.for_gate("H5", loop) for _, loop, _, late in h5) else ()
    report("H5 every computed loop ends its placement within 1 % of span of its value before the window", not h5,
           f"{len(wins)} placements x {len(checks)} loops; outside (placement, loop, % at window end, % {H5_LATE_S/3600:.0f} h later): "
           f"{sorted(h5, key=lambda r: -r[2])[:10] or 'none'}" + (f" ({len(h5)} in all)" if len(h5) > 10 else ""), known=h5_known)
    h6 = {k: round(max(c["arch_err_pct"].values()), 3) for k, c in checks.items()
          if not k.startswith("BS-") and max(c["arch_err_pct"].values()) > 0.25 + 5 * c["noise_sd"]}
    report("H6 archive within 0.25 % + 5 noise sd of truth (linear interpolation)", not h6,
           f"worst {max((max(c['arch_err_pct'].values()) for k, c in checks.items() if not k.startswith('BS-')), default=0):.3f} % of span" + (f"; over: {h6}" if h6 else ""))
    lv = {k: (round(c["tmin"], 1), round(c["tmax"], 1)) for k, c in checks.items() if k.startswith("LIC") and (c["tmin"] < 0 or c["tmax"] > 100)}
    report("H7 levels within 0 to 100 %", not lv, f"{sum(1 for k in checks if k.startswith('LIC'))} level loops" + (f"; outside: {lv}" if lv else ""))

    return g.finish(f"{g.n_known} checks fail only on findings already in the decision log", trailing_newline=True)


def handcheck_deposits(h):
    """P7 hand checks on the 120-day run (skipped if the historian has not been built)."""
    bj = OUT / "build.json"
    raw = ROOT / "out" / "work" / "hist_raw"
    if not bj.exists() or not raw.exists():
        h.not_run("P7", "C-701 to C-703", "no 120-day run: python tools/regenerate_all.py --historian")
        return
    b = json.loads(bj.read_text(encoding="utf-8"))
    run, checks = b["run"], {c["loop"]: c for c in b["checks"]}
    if run.get("trial"):
        return
    files = sorted(raw.glob("*.parquet"))
    df = pd.concat([pd.read_parquet(f, columns=["t_s", "water_pw_m3d", "water_bfw_m3d", "water_makeup_m3d", "water_T4501_lvl_pct"])
                    for f in files], ignore_index=True)
    h.deposit("P7", "pw120", float(df.water_pw_m3d.mean()), "m3/d", "120-day mean produced water to T-3501 (model)")
    h.deposit("P7", "bfw120", float(df.water_bfw_m3d.mean()), "m3/d", "120-day mean BFW to the OTSGs (model)")
    h.check("P7", "C-701", "120-day mean make-up water from the water balance", "1782+(14281-{pw120})+({bfw120}-18337)", "mu120_sim",
            float(df.water_makeup_m3d.mean()), "m3/d", "tight", "make-up replaces produced water lost and supplies extra BFW (as C-605, over the whole historian)")
    q = next(p for p in run["placements"] if p["sid"] == "SCN-101")
    i0, i1 = int(q["t_start"] / 5), int((q["t_start"] + 90 * 60) / 5)
    seg = df.iloc[max(i0 - 12, 0):i1]
    bfw_extra = float(seg.water_bfw_m3d.iloc[12:].mean() - seg.water_bfw_m3d.iloc[:12].mean())
    h.deposit("P7", "bfw_extra", bfw_extra, "m3/d", "SCN-101 placement: mean extra BFW draw during the 90 min outage (model)")
    h.check("P7", "C-702", "BFW tank T-4501 level change over the SCN-101 outage (90 min), before make-up responds",
            "-{bfw_extra}/24*1.5/3500*100", "dL4501_sim", float(seg.water_T4501_lvl_pct.iloc[-1] - seg.water_T4501_lvl_pct.iloc[0]), "%", "order",
            "- extra draw m3/h x 1.5 h / 35 m3 per %; the make-up controller (lambda 180 min) has barely started, so the model change is a little smaller")
    c = checks["TI-6001"]
    h.deposit("P7", "n_days", run["days"], "d", "historian length")
    h.check("P7", "C-703", "Archived values of the ambient TI-6001 (swinging door on a pure daily sine)",
            "0.763*2*3.1416*SQRT(7/(8*0.0025*90))*{n_days}", "narch_sim", c["n_arch"], "-", "order",
            "chord of a sine within the door e = 0.25 % of the 90 C span: segment L = sqrt(8 e / |x''|), |x''| = A w^2 |sin|; "
            "segments per day = 0.763 x 2 pi x sqrt(A / (8 e)), A = 7 C")


if __name__ == "__main__":
    sys.exit(main())
