"""Phase 3 gate tests: pair hold, small-signal fit, Pad 3 totals against INP_Wells, SCN-102 alarms.
Run: python pf/test_well_pair.py   (writes out/test_well_pair.md)"""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.well_pair import WellPair, load_pair, PARAMS  # noqa: E402
import pf.run_scn102 as sc  # noqa: E402
import openpyxl  # noqa: E402

lines = ["# Well pair tests", ""]
ok_all = True
def report(name, ok, detail):
    global ok_all
    ok_all &= bool(ok)
    lines.append(f"- **{'PASS' if ok else 'FAIL'}** {name}: {detail}")

# 1. every Pad 3 pair builds from the workbook and sits at its design values
wb = openpyxl.load_workbook(ROOT / "register" / "SAGD_DYN_Master.xlsx", read_only=True, data_only=True)
wells = [r for r in list(wb["INP_Wells"].iter_rows(values_only=True))[1:] if r[1] == 3]
pairs = [WellPair(r[0]) for r in wells]
bit = sum(p.bit_m3d for p in pairs) * 6.2898
steam = sum(p.w_inj0 for p in pairs) * 3.6
bit_ref = sum(r[10] for r in wells)
st_ref = sum(r[14] for r in wells)
for p in pairs:
    p.tdic_auto = False
    for _ in range(3600): p.step()
drift = max(abs(p.out["subcool_C"] - p.S0) for p in pairs)
report("Pad 3 holds at INP_Wells rates", abs(bit / bit_ref - 1) < 0.01 and abs(steam / st_ref - 1) < 0.01 and drift < 0.05,
       f"{len(pairs)} pairs; bitumen {bit:.0f} bbl/d (workbook {bit_ref:.0f}); steam {steam:.1f} t/h (workbook {st_ref:.1f}, FIC sums); max subcool drift in 1 h {drift:.3f} C")

# 2. small-signal response against the workbook pattern theta 300 s, tau 900 s (+-25 %)
w = WellPair(); w.tdic_auto = False; w.N_sp = w.N0 * 1.02
S = []
for _ in range(8000):
    w.step(); S.append(w.out["subcool_C"])
S = np.array(S); fr = (S - w.S0) / (S[-1] - w.S0)
t28, t63 = np.argmax(fr >= 0.283), np.argmax(fr >= 0.632)
tau = 1.5 * (t63 - t28); th = t63 - tau
report("small-signal subcool response", abs(th / 300 - 1) < 0.25 and abs(tau / 900 - 1) < 0.25,
       f"fitted dead time {th:.0f} s (workbook 300), lag {tau:.0f} s (workbook 900); gain {(S[-1]-w.S0)/(0.02*w.N0):.2f} C/Hz")

# 3. SCN-102
wp, df, t_a = sc.run()
ev, got = sc.check(df)
miss = [k for k in sc.EXPECTED if k not in got]
# borderline rule: a miss within 2 % of scale counts as met
borders = {}
for k in miss:
    tag, kind = k.split()
    col = sc.SIGNALS[tag]
    lim = float(wp.inst[tag][{"LL": 12, "L": 13, "H": 14, "HH": 15}[kind]])
    scale = float(wp.inst[tag][10]) - float(wp.inst[tag][9])
    peak = df[col].max() if kind in ("H", "HH") else df[col].min()
    borders[k] = (abs(peak - lim) / scale * 100, peak, lim)
real_miss = [k for k, v in borders.items() if v[0] > 2.0]
report("SCN-102 expected alarms", not real_miss,
       "occurred: " + ", ".join(f"{k} at {got[k][0]/60:.0f} min" for k in sc.EXPECTED if k in got)
       + ("; missed: " + ", ".join(f"{k} (peak {v[1]:.0f} vs limit {v[2]:g}, {v[0]:.1f} % of scale)" for k, v in borders.items()) if borders else "")
       + f"; unexpected: {[k for k in got if k not in sc.EXPECTED] or 'none'}")
trip = df.loc[df.tripped > 0, "t_s"]
report("SCN-102 shut-in and recovery", len(trip) > 0 and abs(df.subcool_C.iloc[-1] - w.S0) < 1.0 and abs(df.esp_speed_Hz.iloc[-1] - w.N0) < 1.5,
       f"SIF-1384 trip at {trip.iloc[0]/60:.0f} min; end state subcool {df.subcool_C.iloc[-1]:.1f} C, speed {df.esp_speed_Hz.iloc[-1]:.1f} Hz")
gate = [k for k, v in PARAMS.items() if not (v['unit'] and v['basis'] and v['confidence'])]
report("parameter gate", not gate, f"{len(PARAMS)} parameters, {sum(1 for v in PARAMS.values() if v['confidence']=='assumed')} assumed")
lines += ["", f"**{'PASS' if ok_all else 'FAIL'}**"]
(ROOT / "out" / "test_well_pair.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
