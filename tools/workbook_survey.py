"""Survey the Blue Star SAGD asset workbook for dynamic-modelling readiness.

Read-only. Writes CSV tables and one summary JSON to docs/analysis/.
Run:  python tools/workbook_survey.py
Every count quoted in docs/WORKBOOK_ANALYSIS.md comes from this script.
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WB = ROOT / "register" / "BS_SAGD_Assets_Rev2_source_copy.xlsx"
OUT = ROOT / "docs" / "analysis"
OUT.mkdir(parents=True, exist_ok=True)


def sheet(xl, name):
    df = xl.parse(name, dtype=str).fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def main():
    xl = pd.ExcelFile(WB)
    S = {}

    # 1. sheet inventory
    inv = []
    for n in xl.sheet_names:
        df = xl.parse(n, header=None)
        inv.append({"sheet": n, "kind": n.split("_")[0] if "_" in n else "-", "rows": int(df.dropna(how="all").shape[0]) - 1,
                    "columns": int(df.dropna(how="all", axis=1).shape[1])})
    pd.DataFrame(inv).to_csv(OUT / "sheet_inventory.csv", index=False)
    S["sheets"] = len(inv)

    eq, ins, idx = sheet(xl, "INP_Equipment"), sheet(xl, "INP_Instruments"), sheet(xl, "INP_Instrument_Index")
    pv, dic = sheet(xl, "INP_Property_Values"), sheet(xl, "REF_Property_Dictionary")
    invy, sif, alm = sheet(xl, "INP_Inventory"), sheet(xl, "INP_SIF"), sheet(xl, "INP_Alarm_Rules")
    wells, conn = sheet(xl, "INP_Wells"), sheet(xl, "INP_Connections")

    S["equipment"] = len(eq)
    S["loops"] = len(ins)
    S["loops_by_function"] = ins["Function"].value_counts().to_dict()
    wells = wells[wells["Well pair"].str.startswith("WP-")]
    S["well_pairs"] = len(wells)
    S["sif"] = len(sif)
    S["alarm_rules"] = len(alm)
    S["connections"] = len(conn)
    S["equipment_on_a_connection"] = int(len(set(conn["From tag"]) | set(conn["To tag"])))

    eq.groupby(["Area", "Class"]).size().unstack(0).fillna(0).astype(int).to_csv(OUT / "equipment_by_class_area.csv")
    ins["isa"] = ins["Loop tag"].str.extract(r"^([A-Z]+)-")
    ins.groupby(["Area", "isa"]).size().unstack(0).fillna(0).astype(int).to_csv(OUT / "loops_by_isa_area.csv")

    # 2. property coverage: which dictionary properties have any value
    have = pv.groupby("Property ID").size()
    cov = dic[["Property ID", "Preferred name", "Default unit"]].copy()
    cov["values"] = cov["Property ID"].map(have).fillna(0).astype(int)
    cov.sort_values("values", ascending=False).to_csv(OUT / "property_coverage.csv", index=False)
    S["dictionary_properties"] = len(cov)
    S["dictionary_properties_with_values"] = int((cov["values"] > 0).sum())

    # 3. what a dynamic model needs, against what the workbook holds
    n_ctrl_valves = int((idx["Class"] == "INST.VLV.CTRL").sum())
    n_xv = int(idx["Class"].isin(["INST.VLV.XV", "INST.VLV.SDV"]).sum())
    pumps = eq[eq["Class"].str.startswith("ROT.PUMP")]
    vessels = eq[eq["Class"].str.startswith("STAT.PV") | eq["Class"].isin(["STAT.TANK", "STAT.CLAR", "STAT.FLOT"])]
    hx = eq[eq["Class"].str.startswith("STAT.HX")]
    lines = eq[eq["Class"].isin(["PIPE.PL", "PIPE.HDR"])]
    ctrl = ins[ins["Function"] == "Control"]
    dt_vol = pv[pv["Property ID"].isin(["volume", "working_capacity", "nominal_capacity"])]
    eq_dt = dict(zip(eq["Tag"], eq["Design type"], strict=True))
    vol_subjects = set(dt_vol["Subject"])
    with_vol = [t for t in vessels["Tag"] if t in vol_subjects or eq_dt.get(t, "") in vol_subjects]
    inv_vessels = set(invy["Vessel"])
    n = lambda prop: int(have.get(prop, 0))
    need = [
        ("Vessel and tank volume", len(vessels), len(with_vol), "volume / working_capacity on the design type"),
        ("Vessel hold-up per level span", len(vessels), int(vessels["Tag"].isin(inv_vessels).sum()), "INP_Inventory 'Holdup per 100 %' (most rows say assumed)"),
        ("Vessel diameter and length", len(vessels), min(n("inside_diameter"), n("tan_tan_length")), "inside_diameter, tan_tan_length"),
        ("Control valve Cv", n_ctrl_valves, n("rated_cv"), "rated_cv"),
        ("Control valve characteristic", n_ctrl_valves, n("inherent_characteristic"), "inherent_characteristic"),
        ("Valve stroke time", n_ctrl_valves + n_xv, n("stroke_time"), "stroke_time"),
        ("Valve fail action", len(idx), int((idx["Fail action"] != "").sum()), "INP_Instrument_Index 'Fail action'"),
        ("Shutdown valve closure time", n_xv, n("required_closure_time"), "required_closure_time"),
        ("Pump head (curve or rated)", len(pumps), n("rated_differential_head") + n("rated_differential_pressure"), "rated_differential_head / pressure"),
        ("Pump rated flow", len(pumps), int(pumps["Design capacity"].ne("").sum()), "INP_Equipment 'Design capacity'"),
        ("Exchanger area or UA", len(hx), n("heat_transfer_area"), "heat_transfer_area"),
        ("Exchanger duty", len(hx), int(hx["Design capacity"].ne("").sum()), "INP_Equipment 'Design capacity' (MW)"),
        ("Pipeline length and diameter", len(lines), min(n("length"), n("inside_diameter")), "length, inside_diameter (only NPS ranges in Notes)"),
        ("Controller tuning", len(ctrl), int(invy["Lambda (min)"].ne("").sum()), "INP_Inventory 'Lambda (min)' for level loops only"),
        ("Relief set pressure", "-", n("set_pressure"), "set_pressure"),
        ("SIF process safety time", len(sif), int(sif["Process safety time (s)"].ne("").sum()), "INP_SIF"),
        ("SIF safe state", len(sif), int(sif["Safe state"].ne("").sum()), "INP_SIF"),
        ("SIF SIL assigned", len(sif), int((~sif["SIL"].str.contains("TBD")).sum()), "INP_SIF (all 'TBD (LOPA)')"),
        ("Design pressure and temperature", len(eq), int(eq["Design pressure (kPag)"].ne("").sum()), "INP_Equipment"),
        ("Instrument range", len(ins), int(ins["Range high"].ne("").sum()), "INP_Instruments"),
        ("Normal value", len(ins), int(ins["Normal (design)"].ne("").sum()), "INP_Instruments"),
        ("Alarm or trip limit (any)", len(ins), int((ins[["LL / trip low", "L", "H", "HH / trip high"]] != "").any(axis=1).sum()), "INP_Instruments"),
    ]
    gap = pd.DataFrame(need, columns=["Dynamic model needs", "Items", "Have a value", "Where"])
    gap.to_csv(OUT / "dynamic_data_gap.csv", index=False)
    S["dynamic_data_gap"] = gap.to_dict("records")

    # 4. vessels: capacity, conditions, hold-up source
    v = vessels[["Tag", "Area", "Unit", "Class", "Service", "Design capacity", "Capacity unit", "Op. pressure (kPag)",
                 "Op. temperature (°C)", "Design pressure (kPag)", "Design temperature (°C)"]].copy()
    hold = invy.groupby("Vessel").agg(levels=("Level tag", lambda s: "; ".join(s)), modes=("Mode", lambda s: "; ".join(sorted(set(s)))),
                                      holdup=("Holdup per 100 %", lambda s: "; ".join(s)), unit=("Balance unit", "first"))
    v = v.merge(hold, left_on="Tag", right_index=True, how="left").fillna("")
    v["design-type volume (m3)"] = [next((r["Value"] for _, r in dt_vol[dt_vol["Subject"].isin([t, eq_dt.get(t, "")])].iterrows()), "") for t in v["Tag"]]
    v.to_csv(OUT / "vessels_and_tanks.csv", index=False)
    S["vessels_and_tanks"] = len(v)
    S["vessels_with_inventory_row"] = int((v["levels"] != "").sum())
    S["inventory_rows"] = len(invy)
    S["inventory_modes"] = invy["Mode"].value_counts().to_dict()
    S["inventory_holdup_assumed"] = int(invy["Basis"].str.contains("assumed", case=False).sum())

    # 5. control loops and their final elements
    c = ctrl[["Loop tag", "Area", "Unit", "Equipment", "Service", "Final element / output", "Units", "Range low", "Range high",
              "Normal (design)", "LL / trip low", "L", "H", "HH / trip high"]].copy()
    fe = c["Final element / output"]
    c["final element kind"] = [("cascade / ratio" if re.search(r"cascade|trim|ratio|demand", f, re.I) else
                                "speed (VFD)" if re.search(r"VFD|speed|SY-|SIC-", f) else
                                "valve" if re.search(r"\b[A-Z]*V-\d", f) else "other / blank") for f in fe]
    c.to_csv(OUT / "control_loops.csv", index=False)
    S["control_loops"] = len(c)
    S["control_final_element_kinds"] = c["final element kind"].value_counts().to_dict()
    S["control_loops_by_area"] = c["Area"].value_counts().sort_index().to_dict()

    # 6. safety functions and trips
    sif[["SIF", "Area", "Unit", "Initiating conditions", "Final elements / action", "ESD level", "Process safety time (s)",
         "Required response time (s)"]].to_csv(OUT / "sif_list.csv", index=False)
    S["sif_by_area"] = sif["Area"].value_counts().sort_index().to_dict()
    S["sis_bms_loops"] = int(ins["Function"].isin(["SIS", "BMS"]).sum())
    S["alarm_types"] = alm["Alarm type"].value_counts().to_dict()

    # 7. wells
    for col in ("Design bitumen (bbl/d)", "Steam (t/h)", "Pad SOR"):
        x = pd.to_numeric(wells[col], errors="coerce").dropna()
        S[f"wells {col}"] = {"min": round(float(x.min()), 2), "mean": round(float(x.mean()), 2), "max": round(float(x.max()), 2),
                             "sum": round(float(x.sum()), 1)}

    # 8. existing scripted dynamics that a physics model replaces
    steps = sheet(xl, "INP_Scenario_Steps")
    S["scenario_steps"] = len(steps)
    S["scenario_step_moves"] = steps["Move"].value_counts().to_dict()
    S["scenarios"] = sheet(xl, "INP_Scenarios")[["Scenario ID", "Name", "Primary asset", "T0 anchor", "Expected alarms"]].to_dict("records")
    S["response_paths"] = len(sheet(xl, "INP_Response_Paths"))

    (OUT / "summary.json").write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
    print(gap.to_string(index=False))
    for k in ("sheets", "equipment", "loops", "loops_by_function", "well_pairs", "sif", "alarm_rules", "connections", "equipment_on_a_connection",
              "dictionary_properties", "dictionary_properties_with_values", "vessels_and_tanks", "vessels_with_inventory_row", "inventory_rows",
              "inventory_modes", "inventory_holdup_assumed", "control_loops", "control_final_element_kinds", "control_loops_by_area",
              "sif_by_area", "sis_bms_loops", "alarm_types", "scenario_steps", "scenario_step_moves", "response_paths"):
        print(k, S[k])
    for k in S:
        if k.startswith("wells "):
            print(k, S[k])


if __name__ == "__main__":
    main()
