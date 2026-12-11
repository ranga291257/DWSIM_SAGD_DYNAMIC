"""Phase 0 baseline: does the source project's sim_base.json match OUT_Sim_Streams,
and do the three base flowsheets open in DWSIM 10.3?

Read-only on the source project. Writes out/phase0_baseline.json and prints a summary.
Usage:  python tools/phase0_baseline.py [--no-dwsim]
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf import config  # noqa: E402

SRC = config.SOURCE_PROJECT
WB = ROOT / "register" / "SAGD_DYN_Master.xlsx"
FS = ROOT / "cases" / "flowsheets"   # project copies; SRC is used only to detect that the source changed
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

TOL_T, TOL_P = 0.5, 1.0   # degC, kPa: sim_base is rounded in the workbook to 2 dp / 0 dp


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def compare_streams():
    base = json.load(open(FS / "SAGD_DYN_sim_base.json"))
    wb = openpyxl.load_workbook(WB, read_only=True, data_only=True)
    rows = list(wb["OUT_Sim_Streams"].iter_rows(values_only=True))
    rows = rows[1:]
    table = {(r[0], r[1]): r for r in rows}
    res = {"matched": 0, "missing_in_workbook": [], "mismatch": [], "workbook_only": 0}
    seen = set()
    for sim, streams in base["sims"].items():
        for name, v in streams.items():
            r = table.get((sim, name))
            seen.add((sim, name))
            if r is None:
                res["missing_in_workbook"].append(f"{sim}:{name}")
                continue
            dT, dP = abs(v["T_C"] - r[2]), abs(v["P_kPag"] - r[3])
            if dT > TOL_T or dP > TOL_P:
                res["mismatch"].append({"stream": f"{sim}:{name}", "T_json": v["T_C"], "T_xlsx": r[2],
                                        "P_json": v["P_kPag"], "P_xlsx": r[3]})
            else:
                res["matched"] += 1
    res["workbook_only"] = len(set(table) - seen)
    return res


def open_flowsheets():
    sys.path.insert(0, str(ROOT))   # local pf/dwsim_boot.py; works on copies so the source is never touched
    from pf.dwsim_boot import open_flowsheet  # noqa
    work = OUT / "work"
    work.mkdir(exist_ok=True)
    res = {}
    for n in ("FIELD", "CPF", "STEAM"):
        src = FS / f"SAGD_DYN_{n}_SS.dwxml"
        dst = work / src.name
        shutil.copyfile(src, dst)
        try:
            fs = open_flowsheet(dst)
            objs = list(fs.SimulationObjects.Values)
            res[n] = {"opened": True, "objects": len(objs)}
        except Exception as e:  # noqa
            res[n] = {"opened": False, "error": repr(e)[:300]}
    return res


if __name__ == "__main__":
    out = {"workbook_sha256": sha(WB),
           "source_sim_base_sha256": sha(SRC / "output" / "sim_base.json"),
           "project_copy_matches_source": sha(FS / "SAGD_DYN_sim_base.json") == sha(SRC / "output" / "sim_base.json"),
           "streams": compare_streams()}
    if "--no-dwsim" not in sys.argv:
        out["flowsheets"] = open_flowsheets()
    json.dump(out, open(OUT / "phase0_baseline.json", "w"), indent=1)
    s = out["streams"]
    print(f"streams matched {s['matched']}, mismatched {len(s['mismatch'])}, "
          f"not in workbook {len(s['missing_in_workbook'])}, workbook-only rows {s['workbook_only']}")
    for m in s["mismatch"][:10]:
        print("  MISMATCH", m)
    print("flowsheets:", out.get("flowsheets", "skipped"))
