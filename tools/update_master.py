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
SOURCE = ROOT / "register" / "BS_SAGD_Assets_Rev2_source_copy.xlsx"     # untouched snapshot: old values come from here


def build_changes():
    """Every change to an original sheet. match = {column header: value} identifies the row (all must match);
    ADDED rows that already exist are not added twice; CHANGED takes its old value from the untouched source copy."""
    ch = []
    ref_hp = "owner's reference PFD: common HP steam separator 70-V-611, 8.5 ft ID x 21.2 ft T/T for 5 OTSGs (K about 0.17 m/s at Blue Star flows)"
    ref_lp = "owner's reference PFD: LP steam separator 70-V-612, 4.3 ft ID x 18.7 ft T/T"
    # 1. HP separator dimensions on the shared design type (V-5104, 5204, 5304, 5404, 5504)
    for prop, val, unit in (("inside_diameter", 1219, "mm"), ("tan_tan_length", 3048, "mm"), ("volume", 3.56, "m³"), ("orientation", "vertical", "—")):
        ch.append(dict(id="DYN-001", kind="ADDED", sheet="INP_Property_Values", match={"Subject": "DT:STAT.PV.SSEP:001", "Property ID": prop},
                       values={"Value": val, "Unit as entered": unit, "Source": "DYN-001 sizing: Souders-Brown K 0.17 m/s; " + ref_hp, "Confidence": "derived"},
                       new=f"{val} {unit}", reason="No vessel dimensions in the workbook. One separator per OTSG (owner, option 1): 0.59 m3/s of steam at K 0.17 m/s needs 1.15 m ID, next size 4.0 ft; T/T 10 ft at L/D 2.5 as the reference",
                       basis=ref_hp, confidence="derived"))
    # 2. Blowdown flash drum V-5701 dimensions = the reference LP steam separator
    for prop, val, unit in (("inside_diameter", 1311, "mm"), ("tan_tan_length", 5700, "mm"), ("volume", 7.69, "m³"), ("orientation", "vertical", "—")):
        ch.append(dict(id="DYN-003", kind="ADDED", sheet="INP_Property_Values", match={"Subject": "DT:STAT.PV.SEP:008", "Property ID": prop},
                       values={"Value": val, "Unit as entered": unit, "Source": "DYN-003: " + ref_lp + "; at Blue Star flash 1.93 m/s, K 0.155 m/s", "Confidence": "derived"},
                       new=f"{val} {unit}", reason="No vessel dimensions in the workbook; the reference LP separator carries Blue Star's 2.6 m3/s of flash steam at K 0.155 m/s",
                       basis=ref_lp, confidence="derived"))
    # 3. level hold-ups follow the vessel: 1.2 m range in a 4.0 ft vessel, 3.0 m range in a 4.3 ft vessel
    for k in range(1, 6):
        lic = f"LIC-5{k}41"
        ch.append(dict(id="DYN-002", kind="CHANGED", sheet="INP_Inventory", match={"Level tag": lic}, field="Holdup per 100 %", new=0.97,
                       reason="5 t over the span was marked assumed and is 6 m of level range in a 4.0 ft vessel; 1.2 m range x 1.167 m2 x 690 kg/m3 = 0.97 t",
                       basis="DYN-001 vessel 4.0 ft x 10 ft", confidence="derived"))
        ch.append(dict(id="DYN-002", kind="CHANGED", sheet="INP_Inventory", match={"Level tag": lic}, field="Basis",
                       new="OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the span: 0.3 to 1.5 m above the bottom tangent of a 4.0 ft x 10 ft vessel (DYN-002). LV sized for full BFW flow at start-up",
                       reason="basis text follows the new hold-up", basis="DYN-001", confidence="derived"))
        ch.append(dict(id="DYN-005", kind="CHANGED", sheet="INP_Instruments", match={"Loop tag": lic}, field="Notes",
                       new=f"LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5{k}04 (4.0 ft ID x 10.0 ft T/T, vertical); 0.97 t of water over the range (DYN-005)",
                       reason="instrument range tied to the vessel geometry", basis="DYN-001", confidence="derived"))
        ch.append(dict(id="DYN-006", kind="CHANGED", sheet="INP_Instruments", match={"Loop tag": f"LT-5{k}86"}, field="Notes",
                       new=f"SIF-5{k}86 level trip on V-5{k}04: same 0.3 to 1.5 m range as LIC-5{k}41; LL 10 % = 0.42 m, HH 90 % = 1.38 m above the bottom tangent (DYN-006)",
                       reason="trip levels expressed in vessel height", basis="DYN-001", confidence="derived"))
    ch.append(dict(id="DYN-004", kind="CHANGED", sheet="INP_Inventory", match={"Level tag": "LIC-5702"}, field="Holdup per 100 %", new=3.59,
                   reason="10 t over the span is more than the whole 7.7 m3 reference drum; 3.0 m range x 1.349 m2 x 887 kg/m3 = 3.59 t",
                   basis="DYN-003 vessel 4.3 ft x 18.7 ft", confidence="derived"))
    ch.append(dict(id="DYN-004", kind="CHANGED", sheet="INP_Inventory", match={"Level tag": "LIC-5702"}, field="Basis",
                   new="Blowdown flash drum: level LV on the blowdown to disposal. Hold-up 3.59 t over the span: 0.5 to 3.5 m above the bottom tangent of a 4.3 ft x 18.7 ft vessel (DYN-004)",
                   reason="basis text follows the new hold-up", basis="DYN-003", confidence="derived"))
    ch.append(dict(id="DYN-007", kind="CHANGED", sheet="INP_Instruments", match={"Loop tag": "LIC-5702"}, field="Notes",
                   new="LT range 0-100 % = 0.5 to 3.5 m above the bottom tangent of V-5701 (4.3 ft ID x 18.7 ft T/T, vertical); 3.59 t of water over the range. LV-5702 sized for the upset flow 70.7 kg/s + 10 %, Kv 113 m3/h (DYN-007)",
                   reason="instrument range tied to the vessel geometry; valve sizing basis", basis="DYN-003, decision log D-37", confidence="derived"))
    return ch


CHANGES = build_changes()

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
    src = openpyxl.load_workbook(SOURCE, read_only=True, data_only=True)
    for c in CHANGES:
        ws = wb[c["sheet"]]
        hdr = [x.value for x in ws[1]]
        if "Dyn change" not in hdr:
            ws.cell(1, len(hdr) + 1, "Dyn change").font = Font(bold=True)
            hdr.append("Dyn change")
        dc = hdr.index("Dyn change") + 1
        cols = {k: hdr.index(k) + 1 for k in c["match"]}
        def find(sheet_ws, h):
            cidx = {k: h.index(k) for k in c["match"]}
            for r_i, row in enumerate(sheet_ws.iter_rows(min_row=2, values_only=True), start=2):
                if all(row[cidx[k]] == v for k, v in c["match"].items()):
                    return r_i, row
            return None, None
        row, _ = find(ws, hdr)
        old = None
        if c["kind"] == "ADDED":
            if row is None:
                row = ws.max_row + 1
                for k, v in {**c["match"], **c.get("values", {})}.items():
                    ws.cell(row, hdr.index(k) + 1, v)
        else:
            sws = src[c["sheet"]]
            shdr = [x.value for x in next(sws.iter_rows(min_row=1, max_row=1))]
            _, srow = find(sws, shdr)
            old = srow[shdr.index(c["field"])] if srow is not None else None
            ws.cell(row, hdr.index(c["field"]) + 1, c["new"])
        prev = ws.cell(row, dc).value or ""
        tagtxt = f"{c['kind']} {c['id']}"
        if tagtxt not in prev:
            ws.cell(row, dc, (prev + "; " if prev else "") + tagtxt)
        key = ", ".join(f"{k}={v}" for k, v in c["match"].items())
        lg.append([c["id"], TODAY, c["kind"], c["sheet"], key, c.get("field") or c["match"].get("Property ID"), old,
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
