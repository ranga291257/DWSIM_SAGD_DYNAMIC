# Blue Star SAGD workbook: analysis for dynamic modelling

Date: 2026-12-10. Workbook analysed: `BS_SAGD_Assets_Rev2.xlsx`, Rev2.4, from
`D:\mfactor\IntelX-onboarding\BS_SAGD_WIN11` (last commit touching it: `26f5c34`, 2026-12-06).
A read-only copy is in `register/BS_SAGD_Assets_Rev2_source_copy.xlsx`.

Every count in this document comes from `tools/workbook_survey.py`. Its tables are in
`docs/analysis/`. Rerun the script after any workbook change.

## 1. Summary

1. The workbook describes **what the plant is and how it is instrumented** very well. It has 488
   equipment items, 1,037 loops with ranges, normals and alarm limits, 96 safety functions and
   1,656 alarm rules.
2. It describes **how the plant moves in time** only by prescription. Today's time series come
   from three devices, none of which is physics:
   - 18 first-order-plus-dead-time response patterns (`INP_Response_Paths`);
   - 144 scripted scenario steps that ramp or step named tags (`INP_Scenario_Steps`);
   - 52 level integrators (`INP_Inventory`), which are a real mass balance but with fixed
     flows and assumed hold-ups.
3. The workbook holds **almost none of the data a pressure-flow dynamic model needs**: no valve
   Cv, no pump head, no vessel dimensions, no line lengths, no exchanger areas, no stroke times
   and no fail actions (section 4). The property dictionary already defines these properties.
   They are empty.
4. The gap is the same kind the gas well-pad project had, but about ten times larger. It is
   closed the same way: a set of estimate sheets, every value tagged with its basis.
5. The workbook already contains good **acceptance data** for a dynamic model: three converged
   steady-state simulations, a design check against them, expected alarm sequences for six
   scenarios, and 32 demo questions with the evidence each must return.

## 2. What the workbook holds

67 sheets: 36 input (`INP_`, 15,104 rows), 12 reference (`REF_`, 3,823 rows), 18 generated
(`OUT_`, 1,399 rows) and a README.

### 2.1 The plant

| Item | Value | Sheet |
|---|---|---|
| Capacity | 30,000 bbl/d dry bitumen, design SOR 3.0 | `REF_Design_Basis` |
| Wells | 6 pads × 9 well pairs = 54 pairs; each pair has an injector, a producer and an ESP on a VFD | `INP_Wells` |
| Bitumen per pair | 486 to 636 bbl/d, mean 556 | `INP_Wells` |
| Steam per pair | 10.2 to 12.0 t/h, total 596 t/h | `INP_Wells` |
| Steam generation | 5 OTSGs, 152.9 t/h BFW each, 78 % quality, 10,000 kPag | `REF_Design_Basis`, `INP_Equipment` |
| Areas | 9 areas, 59 units | `INP_Areas` |
| Equipment | 488 items, 45 classes | `INP_Equipment`, `REF_Taxonomy` |
| Loops | 1,037: 464 indicate, 376 control, 169 SIS, 15 BMS, 13 F&G | `INP_Instruments` |
| Field devices | 1,334 instrument tags, including 216 control valves and 82 on/off or shutdown valves | `INP_Instrument_Index` |
| Safety functions | 96 (60 in the field, 22 on the OTSGs, 11 in oil treating) | `INP_SIF`, `INP_SIF_Elements` |
| Alarm rules | 1,656: 703 H, 594 L, 238 HH, 121 LL | `INP_Alarm_Rules` |
| Process connections | 115 links; 83 of 488 items sit on a link | `INP_Connections` |

Where the 376 control loops sit: Area 1 field 234, Area 5 steam 55, Area 4 water treatment 32,
Area 2 oil treating 24, Area 6 utilities 21, Area 3 de-oiling 10.

Final elements of the control loops: 216 valves, 88 speed drives (54 of them ESP VFDs), 67
cascade or ratio outputs, 5 blank.

### 2.2 The steady-state simulations

Three DWSIM flowsheets, linked at battery limits and iterated by `sim.py`:

| Simulation | Covers | Property package | Objects | Lumping |
|---|---|---|---|---|
| FIELD | Pads, steam lines, emulsion lines | Peng-Robinson, immiscible water | 25 | Each pad is one producer feed and one steam path |
| CPF | Oil treating, de-oiling, water treatment | Peng-Robinson, immiscible water | 44 | Trains A/B lumped; water treatment is heat and mass balance only |
| STEAM | BFW preheat, HP pumps, OTSGs, blowdown | Steam Tables (IAPWS-IF97) | 10 | Five OTSGs lumped into one heater |

- Fluids (`INP_Fluids`): bitumen is a surrogate of n-octacosane 42 % and pyrene 58 % by mass,
  tuned to 1,010 kg/m³. Diluent is C5/C6/C7/toluene. Produced gas is 70 % methane, 25 % CO₂,
  1 % H₂S.
- Battery limits (`INP_Battery_Limit`): S01 emulsion (field to CPF), S15 HP steam (steam to
  field), S13A boiler feed water (CPF to steam), S12 and S12D blowdown and S17C condensate
  (steam to CPF), plus three tear streams.
- Results: mass balance error at most 0.008 % in all three (`OUT_Sim_Balance`); 126 stream rows
  in `OUT_Sim_Streams`; all 20 design streams within ±3 % (`OUT_Design_Check`).
- Separation quality is set by rule, not by thermodynamics (`INP_Rules`): FWKO oil carries
  10 vol % water, treated dilbit 0.3 vol % BS&W. Peng-Robinson splits oil and water too cleanly
  to give these.

### 2.3 How dynamics are produced today

| Device | Sheet | What it does | Physics? |
|---|---|---|---|
| Response paths | `INP_Response_Paths`, 18 rows | Dead time plus first-order lag per tag pattern, for example steam header pressure tau 120 s, producer subcool theta 300 s and tau 900 s | No. Assumed constants. |
| Scenario steps | `INP_Scenario_Steps`, 144 rows | 76 ramps, 25 steps, 30 events and others, applied to named tags | No. The response is written by hand, so cause and effect are asserted. |
| DOE cases | `INP_DOE`, 9 rows | A second steady state per scenario; tags ramp from base to case | Steady states only. |
| Inventory | `INP_Inventory`, 52 rows | Level = integral of inflows minus outflows, with PI, batch, swing and operator modes | Yes, mass balance. Flows are not pressure driven. |
| Noise | `INP_Signal_Noise`, 8 rows | Gaussian noise and slow drift | No. |

The source project's own limits list states this: "Dynamics between steady states are made up"
(`docs/design/08_assumptions_limits_findings.md`, section 1 item 1).

### 2.4 The six scenarios

| ID | Event | Main asset | First alarm | Expected alarms |
|---|---|---|---|---|
| SCN-101 | OTSG-3 flame failure, trip and restart | H-5301 | BS-5388 LL | 8, including HP header pressure low and separator levels high |
| SCN-102 | Steam breakthrough at producer WP-1304 | PRD-1304 | TDIC-1364 L | 5, ending in an SIS shut-in on wellhead temperature |
| SCN-103 | FWKO A interface upset, tight emulsion | V-2201A | LIC-2202A H | 2 |
| SCN-104 | Treater B grid trip, dilbit off-spec on BS&W | V-2301B | EI-2306B L | 4, with a 30-minute tank dead time before the LACT alarm |
| SCN-105 | WAC C hardness breakthrough | V-4401C | AT-4410C H | 1 |
| SCN-106 | Glycol air cooler freeze in a cold snap | EA-6503A | TIC-6503 L | 7, across glycol, dilbit cooling and produced water cooling |

SCN-000 is normal operation: daily ambient cycle and slow drift of pad rates.

## 3. What a dynamic model can take from the workbook as it stands

| Need | Source | Quality |
|---|---|---|
| Topology of the main process paths | `INP_Sim_Objects` (79), `INP_Sim_Connections` (127), `INP_Connections` (115) | Good for the lumped plant. Individual trains and wells must be expanded from tag patterns. |
| Steady-state initial condition | `OUT_Sim_Streams`, `output/sim_base.json`, the three `.dwxml` files | Good. Converged and design-checked. |
| Operating and design pressure and temperature | `INP_Equipment` | 391 of 488 items. |
| Controller set-points, measured variable, final element | `INP_Instruments` | All 376 control loops have a normal value and a named final element. |
| Alarm and trip limits | `INP_Instruments`, `INP_Alarm_Rules` | 963 of 1,037 loops have at least one limit. Deadbands and delays are in the alarm rules. |
| Trip logic: initiator, voting, final element | `INP_SIF`, `INP_SIF_Elements` (363 rows) | Good. Three final elements are free text. |
| Level hold-ups | `INP_Inventory` | 44 of 60 vessels and tanks. 30 of the 52 rows say "assumed". |
| Tank working volumes | `INP_Design_Types` + `INP_Property_Values` | 31 of 60 vessels and tanks. |
| Well rates and shares | `INP_Wells` | All 54 pairs. |
| Equipment capacities (flow, duty, power) | `INP_Equipment` | All pumps have a rated flow; all 26 exchangers have a duty. |
| Scenario definitions and expected alarms | `INP_Scenarios`, `OUT_Scenario_Windows` | Good. These become acceptance tests. |

## 4. What is missing for a pressure-flow model

"Items" is how many things need the value. "Have a value" is how many rows the workbook holds.

| Dynamic model needs | Items | Have a value | Where it would live |
|---|---|---|---|
| Control valve Cv | 216 | 0 | `rated_cv` |
| Control valve characteristic | 216 | 0 | `inherent_characteristic` |
| Valve stroke time | 298 | 0 | `stroke_time` |
| Valve fail action | 1,334 | 0 | `INP_Instrument_Index` "Fail action" |
| Shutdown valve closure time | 82 | 0 | `required_closure_time` |
| Pump head, rated or curve | 108 | 0 | `rated_differential_head` |
| Vessel diameter and length | 60 | 0 | `inside_diameter`, `tan_tan_length` |
| Vessel and tank volume | 60 | 31 | `volume`, `working_capacity` |
| Vessel hold-up per level span | 60 | 44 | `INP_Inventory` |
| Exchanger area or UA | 26 | 0 | `heat_transfer_area` |
| Pipeline length and diameter | 31 | 0 | `length`, `inside_diameter`; only NPS ranges in notes |
| Controller tuning | 376 | 33 | `INP_Inventory` lambda, level loops only |
| Relief valve set pressure | not listed | 0 | `set_pressure`; no relief valves are tagged |
| SIF process safety time | 96 | 0 | `INP_SIF` |
| SIF safe state | 96 | 0 | `INP_SIF` |
| SIF SIL | 96 | 0 | all "TBD (LOPA)" |

Of the 156 properties in `REF_Property_Dictionary`, 35 have any value in `INP_Property_Values`.

Vessels with neither a volume nor an inventory row: the four WAC exchangers V-4401A to D, the
VRU discharge scrubber V-2804, the fuel gas mixing drum V-6104, and the air and nitrogen
receivers. The six pad drain drums and the glycol storage tank have a volume but no inventory
row.

### 4.1 Missing physics, not just missing numbers

These have no sheet at all:

1. **Reservoir and well behaviour.** The wells are fixed rates. Nothing describes the steam
   chamber, the liquid pool above the producer, or how subcool responds to ESP speed. SCN-102
   scripts subcool falling from 13.5 to 2 °C; it does not compute it.
2. **OTSG tube-side dynamics.** No tube volume, metal mass or firing response. SCN-101 scripts
   the steam flow and header pressure.
3. **Steam line pack.** Six steam pipelines and the headers have no length or diameter, so the
   rate of pressure fall after a trip cannot be calculated.
4. **Emulsion separation.** Water carry-over is a fixed rule. SCN-103 and SCN-104 change the rule
   value. There is no residence-time or rag-layer model.
5. **Water quality.** Hardness, silica, TDS and oil are a steady-state rule balance. SCN-105
   scripts the hardness rise.
6. **Glycol loop.** Glycol-side duties are set by rule. SCN-106 changes two outlet temperature
   specifications.
7. **Combustion side.** Fuel, air and O₂ loops exist as tags only.

## 5. Findings that affect the plan

1. **Sign conventions and units are consistent** enough to automate: pressures in kPag, flows
   in the unit named on each loop, hold-ups in m³ or t per 100 % level.
2. **Lumped and detailed views disagree by design.** DWSIM has one FWKO; the register has
   V-2201A and B with separate loops. The existing tag map spreads lumped results to trains. A
   dynamic model that is to make A differ from B, as SCN-103 and SCN-104 require, must model
   the trains separately.
3. **The well pads dominate the tag count.** 234 of 376 control loops and 60 of 96 safety
   functions are in the field. Each well pair has the same nine loops and one shutdown
   function. One well-pair model, instanced 54 times, covers them.
4. **Steam is the simplest fluid and has the most valuable scenario.** Pure water properties
   are exact from IAPWS-IF97, so no surrogate error enters. SCN-101 touches header pressure,
   five OTSGs, the blowdown system and all six pads.
5. **Time scales span five orders of magnitude.** Steam header pressure moves in seconds. FWKO
   interface control has a 20-minute lambda. The BFW tank level loop has a 180-minute lambda.
   Dilbit tanks swing over about a day. WAC resin exhausts over days.
6. **The workbook's own rules apply to any change sent back.** Never invent a tag or value;
   every link carries source and confidence; every change gets a `REF_Change_Log` row; `OUT_`
   sheets are never hand-edited; close Excel before a script writes. The source project also
   states "DWSIM steady state only", so dynamic work belongs in this separate project.
7. **Earlier work exists on one SAGD vessel.** `D:\poc\dwsim_dynamic` holds a free-DWSIM dynamic
   model of the blowdown flash drum V-5701 (`v5701_basis.py`). Its lesson, recorded in that
   project's README and `docs/PRODUCTS.md`: do not reuse the hydrocarbon neural network for
   steam; use steam tables.

## 6. Tables produced by the survey

| File in `docs/analysis/` | Content |
|---|---|
| `sheet_inventory.csv` | Every sheet with row and column counts |
| `equipment_by_class_area.csv` | Equipment count by class and area |
| `loops_by_isa_area.csv` | Loop count by ISA letters and area |
| `property_coverage.csv` | Each dictionary property and how many values it has |
| `dynamic_data_gap.csv` | The table in section 4 |
| `vessels_and_tanks.csv` | All 60 vessels and tanks with capacity, conditions, level tags and hold-up |
| `control_loops.csv` | All 376 control loops with final element and limits |
| `sif_list.csv` | All 96 safety functions |
| `summary.json` | Every count in this document |
