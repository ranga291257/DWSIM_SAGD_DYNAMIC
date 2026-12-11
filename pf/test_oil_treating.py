"""Phase 4 gate tests. Run: python pf/test_oil_treating.py   (writes out/test_oil_treating.md)"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.oil_treating import Plant, PARAMS  # noqa: E402
import pf.run_scn103_104 as sc  # noqa: E402

lines = ["# Oil treating tests", ""]
ok_all = True
def report(name, ok, detail):
    global ok_all
    ok_all &= bool(ok)
    lines.append(f"- **{'PASS' if ok else 'FAIL'}** {name}: {detail}")

p = Plant()
for _ in range(7200): p.step()
o = p.out
report("hold 2 h", abs(o["lic_pct_A"] - 45) < 0.1 and abs(o["wc_pct_A"] - 10) < 0.05 and abs(o["bsw_pct_B"] - 0.3) < 0.005 and abs(o["lact_bsw_pct"] - 0.3) < 0.005,
       f"interface {o['lic_pct_A']:.2f} %, FWKO oil water {o['wc_pct_A']:.2f} vol %, treater B BS&W {o['bsw_pct_B']:.3f} %, LACT {o['lact_bsw_pct']:.3f} %")

def tol_miss(df, got, miss, inst_tags):
    out = {}
    from pf.alarms import Alarms
    A = Alarms()
    for k in miss:
        tag, kind = k.split()
        col = sc.SIGNALS[tag]
        lim = float(A.inst[tag][kind]); rng = None
        out[k] = (df[col].max() if kind in ("H", "HH") else df[col].min(), lim)
    return out

for name, fn, exp in (("SCN-103", sc.run103, sc.EXP103), ("SCN-104", sc.run104, sc.EXP104)):
    pl, df, t_a = fn()
    got, miss, extra = sc.check(df, exp)
    from pf.alarms import Alarms
    A = Alarms()
    real = []
    notes = []
    for k in miss:
        tag, kind = k.split(); col = sc.SIGNALS[tag]
        lim = float(A.inst[tag][kind])
        peak = df[col].max() if kind in ("H", "HH") else df[col].min()
        import openpyxl
        wb = openpyxl.load_workbook(ROOT / "register" / "SAGD_DYN_Master.xlsx", read_only=True, data_only=True)
        r = next(x for x in wb["INP_Instruments"].iter_rows(values_only=True) if x[0] == tag)
        scale = float(r[10]) - float(r[9])
        pct = abs(peak - lim) / scale * 100
        notes.append(f"{k} missed (peak {peak:.2f} vs {lim:g}, {pct:.1f} % of scale)")
        if pct > 2.0: real.append(k)
    report(f"{name} expected alarms", not real,
           "occurred: " + ", ".join(f"{k} at {got[k][0]/60:.0f} min" for k in exp if k in got) + ("; " + "; ".join(notes) if notes else "")
           + f"; extra alarms: {[k + ' at %.0f min' % (got[k][0]/60) for k in extra] or 'none'}")
    end = df.iloc[-1]
    report(f"{name} ends at baseline", abs(end["lic_pct_A"] - 45) < 1 and abs(end["bsw_pct_B"] - 0.3) < 0.02 and abs(end["lact_bsw_pct"] - 0.3) < 0.02,
           f"interface {end['lic_pct_A']:.1f} %, BS&W B {end['bsw_pct_B']:.2f} %, LACT {end['lact_bsw_pct']:.2f} %")
gate = [k for k, v in PARAMS.items() if not (v['unit'] and v['basis'] and v['confidence'])]
report("parameter gate", not gate, f"{len(PARAMS)} parameters, {sum(1 for v in PARAMS.values() if v['confidence']=='assumed')} assumed")
lines += ["", f"**{'PASS' if ok_all else 'FAIL'}**"]
(ROOT / "out" / "test_oil_treating.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
