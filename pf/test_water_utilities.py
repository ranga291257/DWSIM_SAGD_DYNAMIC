"""Phase 5 gate tests. Run: python pf/test_water_utilities.py  (writes out/test_water_utilities.md)"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.water_utilities import Glycol, WacBed, PARAMS  # noqa: E402
import pf.run_scn105_106 as sc  # noqa: E402
lines = ["# Water and utilities tests", ""]; ok_all = True
def report(name, ok, detail):
    global ok_all; ok_all &= bool(ok); lines.append(f"- **{'PASS' if ok else 'FAIL'}** {name}: {detail}")
g = Glycol()
for _ in range(7200): g.step()
report("glycol loop hold 2 h", abs(g.out["T_supply_C"] - 40) < 0.2 and abs(g.out["T_return_C"] - 75) < 0.2 and abs(g.out["T_water_skim_C"] - 85) < 0.2,
       f"supply {g.out['T_supply_C']:.2f} C, return {g.out['T_return_C']:.2f} C, flow {g.out['glycol_flow_m3h']:.0f} m3/h, skim {g.out['T_water_skim_C']:.2f} C")
C, d5, t5 = sc.run105(); got, miss, extra = sc.check(d5, sc.SIG105, sc.EXP105)
end = d5.iloc[-1]
report("SCN-105 expected alarms", not miss, f"AT-4410C H at {got['AT-4410C H'][0]/60:.0f} min (value {got['AT-4410C H'][1]:.2f}); extra: {extra or 'none'}" if not miss else f"missing {miss}")
report("SCN-105 ends at baseline", end.hardness_C < 0.2 and end.hardness_D < 0.2 and end.svc_C and not end.svc_D, f"C {end.hardness_C:.2f}, D {end.hardness_D:.2f} mg/L, C in service {bool(end.svc_C)}")
G, d6, t6 = sc.run106(); got, miss, extra = sc.check(d6, sc.SIG106, sc.EXP106)
report("SCN-106 expected alarms", not miss, ("occurred: " + ", ".join(f"{k} at {got[k][0]/60:.0f} min" for k in sc.EXP106 if k in got) + f"; missing: {miss}") if miss else "all occurred")
report("parameter gate", not [k for k, v in PARAMS.items() if not (v['unit'] and v['basis'] and v['confidence'])], f"{len(PARAMS)} parameters, {sum(1 for v in PARAMS.values() if v['confidence']=='assumed')} assumed")
lines += ["", f"**{'PASS' if ok_all else 'FAIL'}**"]
(ROOT / "out" / "test_water_utilities.md").write_text("\n".join(lines), encoding="utf-8"); print("\n".join(lines))
