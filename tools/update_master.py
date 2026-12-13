"""Write the dynamic data and every change into the project's master workbook (register/SAGD_DYN_Master.xlsx).



What it does (idempotent; the previous master is backed up to register/backup/ first):

  - INP_Dyn_Steam, _Well, _Oil, _Water, _Plant: parameter sheets generated from the models' PARAMS (list in
    pf/master.py PARAM_SHEETS; `python pf/master.py --sync` checks that the sheets still match the code)

    (Parameter | Value | Unit | Basis | Confidence | Dyn change)

  - DYN_Change_Log: one row per change to the original workbook or to a flowsheet

    (ID | Date | Kind | Sheet or file | Row key | Field | Old value | New value | Reason | Basis | Confidence | Status)

  - a 'Dyn change' column on every original sheet that has changed rows, holding the change ID of the row

Changes to original rows are listed in CHANGES below (kind CHANGED or ADDED). A row that is not in the original

workbook is added at the end of its sheet. Nothing in an original cell is overwritten without a log entry.

Usage: python tools/update_master.py

"""


import shutil


from datetime import date

from pathlib import Path



import openpyxl

from openpyxl.styles import Font, PatternFill



ROOT = Path(__file__).resolve().parent.parent


from pf import master  # noqa: E402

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

    ch.append(dict(id="DYN-016", kind="CHANGED", sheet="INP_Inventory", match={"Level tag": "LIC-5702"}, field="Lambda (min)", new=2,
                   reason="5 min dates from a 10 t drum; the hold-up is now 3.59 t (DYN-004), 5 x 3.59 / 10 = 1.8, use 2 min. The drum then peaks at 65 % after one OTSG trip and stays below its 90 % trip (LT-5781)",
                   basis="owner accepted 12 Dec 2026 (D-58, D-61); runs in pf/exercise.py", confidence="derived"))
    cool = "docs/OTSG_TRIP_COOLING_SURVEY.md; owner approved 12 Dec 2026 (D-63, D-64). 30 min and 10 t/h are estimates: vendor manual needed"
    tags = [f"FIC-53{k}" for k in (11, 12, 13, 14)] + [f"FT-538{k}" for k in (1, 2, 3, 4)]
    for n, (tag, (t0, dur, a, b, msg)) in enumerate((t, v) for t in tags for v in (
            (30, 2, 26, 10, "OTSG-3 pass BFW to low cooling flow"), (85, 2, 10, 26, "OTSG-3 pass BFW back to cooling flow before the purge"))):
        ch.append(dict(id="DYN-017", kind="ADDED", sheet="INP_Scenario_Steps", match={"Scenario ID": "SCN-101", "Step": 202 + n},
                       values={"T offset (min)": t0, "Duration (min)": dur, "Target": tag, "Move": "RAMP", "From": a, "To": b, "Message": msg,
                               "Basis": "Tube cooling after a trip (DYN-017)"},
                       new=f"{tag} {a} to {b} t/h at T+{t0}", reason="the hot lining needs less water after the first 30 min; full cooling flow loads the one flash drum",
                       basis=cool, confidence="assumed"))
    ch.append(dict(id="DYN-007", kind="CHANGED", sheet="INP_Instruments", match={"Loop tag": "LIC-5702"}, field="Notes",

                   new="LT range 0-100 % = 0.5 to 3.5 m above the bottom tangent of V-5701 (4.3 ft ID x 18.7 ft T/T, vertical); 3.59 t of water over the range. LV-5702 sized for the upset flow 70.7 kg/s + 10 %, Kv 113 m3/h (DYN-007)",

                   reason="instrument range tied to the vessel geometry; valve sizing basis", basis="DYN-003, decision log D-37", confidence="derived"))

    # ---------------------------------------------------------------- steam pipelines, CPF header, OTSG coil
    hc = "out/HANDCHECK.md C-211 to C-215; decision log D-30 to D-34"
    pl_src = "DYN-008 hand sizing: 150 t/h at 25 m/s needs 198 mm ID -> NPS 10 Sch 80; wall 14.9 mm needed for 10,450 kPag at 340 C (A106 B, S about 125 MPa); length between 2.6 km (DWSIM 500 kPa drop) and 3.4 km (DWSIM 0.63 MW loss)"
    for prop, val, unit in (("nps", "NPS 10 Sch 80", "—"), ("wall_thickness", 15.09, "mm"), ("inside_diameter", 242.9, "mm"),
                            ("length", 3000, "m"), ("volume", 139.0, "m³"), ("material_of_construction", "carbon steel A106 Gr B, insulated (assumed)", "—")):
        conf = "assumed" if prop in ("length", "material_of_construction") else "derived"
        ch.append(dict(id="DYN-008", kind="ADDED", sheet="INP_Property_Values", match={"Subject": "DT:PIPE.PL:002", "Property ID": prop},
                       values={"Value": val, "Unit as entered": unit, "Source": pl_src, "Confidence": conf},
                       new=f"{val} {unit}", reason="No line size or length in the workbook (note says NPS 8 to 12, insulated)", basis=hc, confidence=conf))
    for k in range(1, 7):
        ch.append(dict(id="DYN-009", kind="CHANGED", sheet="INP_Equipment", match={"Tag": f"PL-910{k}"}, field="Notes",
                       new="NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa friction and 0.63 MW heat loss at normal flow (DYN-009)",
                       reason="note narrowed from 'NPS 8 to 12, insulated' to the hand-sized line", basis=hc, confidence="derived"))
    hdr_src = "DYN-010 hand sizing: header area = sum of the six NPS 10 branch areas, sqrt(6) x 242.9 = 595 mm ID; NPS 26 with the required wall gives 594 mm, so NPS 28 with a 35.8 mm wall (639.6 mm ID); length assumed"
    for prop, val, unit in (("nps", "NPS 28", "—"), ("wall_thickness", 35.8, "mm"), ("inside_diameter", 639.6, "mm"), ("length", 50, "m"), ("volume", 16.1, "m³")):
        conf = "assumed" if prop == "length" else "derived"
        ch.append(dict(id="DYN-010", kind="ADDED", sheet="INP_Property_Values", match={"Subject": "DT:PIPE.HDR:004", "Property ID": prop},
                       values={"Value": val, "Unit as entered": unit, "Source": hdr_src, "Confidence": conf},
                       new=f"{val} {unit}", reason="No header size in the workbook", basis=hc, confidence=conf))
    ch.append(dict(id="DYN-011", kind="CHANGED", sheet="INP_Equipment", match={"Tag": "HDR-5601"}, field="Notes",
                   new="NPS 28, 35.8 mm wall (639.6 mm ID), 50 m, insulated; sized so its area equals the six NPS 10 pipeline areas (DYN-011)",
                   reason="header size recorded on the equipment row", basis=hc, confidence="derived"))
    for pid, name, definition, dtype, qty, unit in (("number_of_passes", "Number of passes", "Parallel flow circuits through a fired coil.", "integer", "—", "—"),
                                                    ("tube_length_per_pass", "Tube length per pass", "Developed tube length of one flow circuit, return bends excluded.", "number", "length", "m"),
                                                    ("liquid_holdup", "Liquid hold-up", "Mass of water and steam held in the equipment at design.", "number", "mass", "kg")):
        ch.append(dict(id="DYN-013", kind="ADDED", sheet="REF_Property_Dictionary", match={"Property ID": pid},
                       values={"Preferred name": name, "Definition": definition, "Data type": dtype, "Quantity": qty, "Default unit": unit},
                       new=pid, reason="needed to record the OTSG coil; no existing property fits", basis="dynamic model coil hold-up (D-28)", confidence="stated"))
    for cls, props in (("FIRED.OTSG", ("nps", "wall_thickness", "material_of_construction", "volume", "number_of_passes", "tube_length_per_pass", "liquid_holdup")),
                       ("PIPE.PL", ("inside_diameter", "volume", "material_of_construction")), ("PIPE.HDR", ("inside_diameter", "volume"))):
        for pid in props:
            ch.append(dict(id="DYN-014", kind="ADDED", sheet="REF_Class_Properties", match={"Class ID": cls, "Property ID": pid},
                           values={"Requirement": "O", "Release-required": "N", "Basis": "DYN-014: added with the dynamic model sizing"},
                           new=f"{cls}.{pid}", reason="lets the class carry the new sized values", basis="DYN-008, DYN-010, DYN-012", confidence="stated"))
    coil_src = ("DYN-012 analogue: TIW Western OTSG datasheet OH-280-4-4P-2400-MG rev 3 (2016), 81.9 MW, 4 flow circuits: radiant 96 tubes x 23.01 m, "
                "economizer 520 tubes x 5.03 m, NPS 4 Sch 160 SA-335-P22 (114.3 mm OD, 13.49 mm wall)")
    for prop, val, unit, conf in (("nps", "NPS 4 Sch 160 (coil tube)", "—", "derived"), ("wall_thickness", 13.49, "mm", "derived"),
                                  ("material_of_construction", "SA-335-P22 (coil tubes)", "—", "derived"), ("number_of_passes", 4, "—", "stated"),
                                  ("tube_length_per_pass", 1206, "m", "derived"), ("volume", 28.9, "m³", "derived"), ("liquid_holdup", 14960, "kg", "derived"),
                                  ("datasheet_ref", "analogue: TIW Western OH-280-4-4P-2400-MG rev 3 (2016)", "—", "derived")):
        src_txt = coil_src + ("; hold-up: economizer liquid 804 kg/m3, radiant mean 179 kg/m3" if prop == "liquid_holdup" else "")
        ch.append(dict(id="DYN-012", kind="ADDED", sheet="INP_Property_Values", match={"Subject": "DT:FIRED.OTSG:001", "Property ID": prop},
                       values={"Value": val, "Unit as entered": unit, "Source": src_txt, "Confidence": conf},
                       new=f"{val} {unit}", reason="No coil data in the workbook; similar-duty SAGD OTSG datasheet used (owner approved)", basis="decision log D-28; HANDCHECK C-207 to C-210", confidence=conf))
    for k in range(1, 6):
        ch.append(dict(id="DYN-015", kind="CHANGED", sheet="INP_Equipment", match={"Tag": f"H-5{k}01"}, field="Notes",
                       new="81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m per pass, 28.9 m3, 15.0 t of water and steam at design (analogue TIW OH-280-4-4P-2400-MG; DYN-015)",
                       reason="coil geometry recorded on the equipment row", basis="decision log D-28", confidence="derived"))

    return ch





CHANGES = build_changes()








def style_header(ws):

    for c in ws[1]:

        c.font = Font(bold=True)

        c.fill = PatternFill("solid", fgColor="DDDDDD")





def main():

    backup = ROOT / "register" / "backup"

    backup.mkdir(exist_ok=True)

    shutil.copy2(MASTER, backup / f"SAGD_DYN_Master_before_{TODAY}_{len(list(backup.glob('*')))}.xlsx")

    wb = openpyxl.load_workbook(MASTER)



    # ---- parameter sheets

    for sheet, modname in master.PARAM_SHEETS.items():

        if sheet in wb.sheetnames:

            del wb[sheet]

        ws = wb.create_sheet(sheet)

        ws.append(master.PARAM_HEADER)

        for k, v in master.collect_params(modname).items():

            ws.append([k, master.param_cell(v["value"]), v["unit"], v["basis"], v["confidence"], "NEW (dynamic parameter)"])

        style_header(ws)

        for col, w in zip("ABCDEF", (28, 16, 18, 90, 12, 24), strict=True):

            ws.column_dimensions[col].width = w



    # ---- change log and original-sheet changes

    logged = {}                                                   # entries keep the date they were first logged
    if "DYN_Change_Log" in wb.sheetnames:
        logged = {(r[0], r[3], r[4], r[5], str(r[7])): r[1] for r in wb["DYN_Change_Log"].iter_rows(min_row=2, values_only=True)}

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

        field = c.get("field") or c["match"].get("Property ID")
        when = logged.get((c["id"], c["sheet"], key, field, str(c.get("new"))), TODAY)
        lg.append([c["id"], when, c["kind"], c["sheet"], key, field, old,

                   c.get("new"), c["reason"], c["basis"], c["confidence"], c.get("status", "applied")])

    if not CHANGES:

        lg.append(["", TODAY, "NONE", "", "", "", "", "", "No change to the original workbook or the flowsheets has been needed so far. "

                   "Add entries to CHANGES in tools/update_master.py; this sheet and a 'Dyn change' column on the changed sheet are then written.",

                   "", "", ""])

    for col, w in zip("ABCDEFGHIJKL", (9, 11, 11, 24, 16, 20, 14, 14, 80, 40, 11, 10), strict=True):

        lg.column_dimensions[col].width = w

    wb.save(MASTER)

    print("master updated:", len(wb.sheetnames), "sheets;", len(CHANGES), "change(s) logged;", ", ".join(master.PARAM_SHEETS))
    n_bad = len(master.formula_cells_without_value(MASTER))
    if n_bad:
        print(f"NOTE: {n_bad} formula cell(s) now have no stored value (openpyxl drops them on save). "
              "Open the master in Excel and save it once, then run: python pf/master.py --check")





if __name__ == "__main__":

    main()

