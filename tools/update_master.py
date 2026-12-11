"""Write the dynamic data and every change into the project's master workbook (register/SAGD_DYN_Master.xlsx).

What it does (idempotent; the previous master is backed up to register/backup/ first):
  - INP_Dyn_Steam, INP_Dyn_Well, INP_Dyn_Oil: parameter sheets generated from the models' PARAMS
    (Parameter | Value | Unit | Basis | Confidence | Dyn change)
  - DYN_Change_Log: one row per change to the original workbook or to a flowsheet
    (ID | Date | Kind | Sheet or file | Row key | Field | Old value | New value | Reason | Basis | Confidence | Status)
  - a 'Dyn change' column on every original sheet that has changed rows, holding the change ID of the row
Changes to original rows are listed in CHANGES below (kind CHANGED or ADDED). A row that is not in the original
workbook is added at the end of its sheet. Nothing in an original cell is overwritten without a log entry.
Usage: python tools/update_master.py
"""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MASTER = ROOT / "register" / "SAGD_DYN_Master.xlsx"
TODAY = date.today().isoformat()

# Changes to the original workbook or flowsheets. Add entries here (never edit the master by hand).
# kind: ADDED (new row) | CHANGED (existing value) | FLOWSHEET (steady-state file edit)
# For ADDED / CHANGED rows give sheet, key_col (header of the key column), key, and for CHANGED the field.
CHANGES = [
    # Example of the form (none needed yet):
    # dict(id="DYN-001", kind="CHANGED", sheet="INP_Instruments", key_col="Loop tag", key="TI-1354", field="Normal (design)",
    #      new=250, reason="...", basis="...", confidence="assumed"),
]

PARAM_SHEETS = {
    "INP_Dyn_Steam": "pf.steam_section",
    "INP_Dyn_Well": "pf.well_pair",
}
OPTIONAL_PARAM_MODULES = {"INP_Dyn_Oil": "pf.oil_treating", "INP_Dyn_Water": "pf.water_utilities"}


def style_header(ws):
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")


def collect_params(modname):
    mod = __import__(modname, fromlist=["PARAMS"])
    if modname.endswith("well_pair"):
        mod.WellPair()                        # PARAMS is filled when a pair is built
    if modname.endswith("oil_treating"):
        mod.Plant()
    if modname.endswith("water_utilities"):
        mod.Glycol()
        mod.WacBed()
    return mod.PARAMS


def main():
    backup = ROOT / "register" / "backup"
    backup.mkdir(exist_ok=True)
    shutil.copy2(MASTER, backup / f"SAGD_DYN_Master_before_{TODAY}_{len(list(backup.glob('*')))}.xlsx")
    wb = openpyxl.load_workbook(MASTER)

    # ---- parameter sheets
    mods = dict(PARAM_SHEETS)
    for sh, m in OPTIONAL_PARAM_MODULES.items():
        try:
            __import__(m)
            mods[sh] = m
        except ImportError:
            pass
    for sheet, modname in mods.items():
        if sheet in wb.sheetnames:
            del wb[sheet]
        ws = wb.create_sheet(sheet)
        ws.append(["Parameter", "Value", "Unit", "Basis", "Confidence", "Dyn change"])
        for k, v in collect_params(modname).items():
            val = json.dumps(v["value"]) if isinstance(v["value"], (list, tuple)) else v["value"]
            ws.append([k, val, v["unit"], v["basis"], v["confidence"], "NEW (dynamic parameter)"])
        style_header(ws)
        for col, w in zip("ABCDEF", (28, 16, 18, 90, 12, 24)):
            ws.column_dimensions[col].width = w

    # ---- change log and original-sheet changes
    if "DYN_Change_Log" in wb.sheetnames:
        del wb["DYN_Change_Log"]
    lg = wb.create_sheet("DYN_Change_Log")
    lg.append(["ID", "Date", "Kind", "Sheet or file", "Row key", "Field", "Old value", "New value", "Reason", "Basis", "Confidence", "Status"])
    style_header(lg)
    for c in CHANGES:
        ws = wb[c["sheet"]] if c["kind"] != "FLOWSHEET" else None
        old = None
        if ws is not None:
            hdr = [x.value for x in ws[1]]
            kc = hdr.index(c["key_col"]) + 1
            if "Dyn change" not in hdr:
                ws.cell(1, len(hdr) + 1, "Dyn change").font = Font(bold=True)
                hdr.append("Dyn change")
            dc = hdr.index("Dyn change") + 1
            row = next((r for r in range(2, ws.max_row + 1) if ws.cell(r, kc).value == c["key"]), None)
            if c["kind"] == "ADDED":
                if row is None:
                    row = ws.max_row + 1
                    ws.cell(row, kc, c["key"])
                    for f, v in c.get("values", {}).items():
                        ws.cell(row, hdr.index(f) + 1, v)
            else:
                fc = hdr.index(c["field"]) + 1
                old = ws.cell(row, fc).value
                ws.cell(row, fc, c["new"])
            ws.cell(row, dc, f"{c['kind']} {c['id']}")
        lg.append([c["id"], TODAY, c["kind"], c.get("sheet") or c.get("file"), c.get("key"), c.get("field"), old if old is not None else c.get("old"),
                   c.get("new"), c["reason"], c["basis"], c["confidence"], c.get("status", "applied")])
    if not CHANGES:
        lg.append(["", TODAY, "NONE", "", "", "", "", "", "No change to the original workbook or the flowsheets has been needed so far. "
                   "Add entries to CHANGES in tools/update_master.py; this sheet and a 'Dyn change' column on the changed sheet are then written.",
                   "", "", ""])
    for col, w in zip("ABCDEFGHIJKL", (9, 11, 11, 24, 16, 20, 14, 14, 80, 40, 11, 10)):
        lg.column_dimensions[col].width = w
    wb.save(MASTER)
    print("master updated:", len(wb.sheetnames), "sheets;", len(CHANGES), "change(s) logged;", ", ".join(mods))


if __name__ == "__main__":
    main()
