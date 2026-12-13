# Functional Design Specification, as built
## Blue Star SAGD facility: pressure-flow dynamic simulator

| | |
|---|---|
| Document | FDS-SAGD-001, revision F (as built: Phases 0 to 6 complete, Phase 7 in progress; includes diagrams, the SCN-101 exercise and what is ahead) |
| Date | 12 Dec 2026 |
| Status | Proof of concept. Describes what the code does today, not what a final product should do. |
| Code | `pf/` and `models/` (Python 3.14, CasADi 3.8.2), master data in `register/`, flowsheets in `cases/flowsheets/`, results in `out/` |
| Companion documents | `docs/QA_AUDIT_2026-12-11.md` (audit and cleanup order), `SAGD_DYNAMIC_PLAN.md` (plan and phase gates), `out/decision_log.md` (decisions D-n and findings F-n), `docs/ASSUMPTIONS_REVIEW.md` (assumptions register), `out/HANDCHECK.md` (hand checks), `docs/METHOD_COMPARISON_BS_SAGD_WIN11.md` (this method against the scripted historian method) |
| Method source | Gas well pad project `D:\poc\dwsim_dynamic`, `docs/FDS_wellpad_pf_simulator.md` |

---

## 1. Purpose and scope

The Blue Star workbook describes plant transients as scripted steps: an alarm occurs because a script moves a value past its limit. This simulator replaces the script with physics. **Only the initiating event and the operator's actions are applied. Pressures, flows, levels, temperatures and alarms must follow from mass and energy balances, valve laws and controllers.**

What "done" means (plan section 1):
1. The workbook scenarios SCN-101 to SCN-106 and normal operation SCN-000 run on the model, and the alarms the workbook expects appear because of the physics.
2. Every stage is checked against a hand calculation, a DWSIM result or a workbook value.
3. The historian export has the source project's normalised form.

**In scope (built):**
- Steam section: five OTSGs H-5101 to H-5501, five HP separators V-5104 to V-5504, header HDR-5601, six steam pipelines PL-9101 to PL-9106 with pad pressure valves, blowdown flash drum V-5701, HP BFW pumps as a pump curve.
- Field: Pad 3 as nine well pairs in detail (WP-1301 to WP-1309); Pads 1, 2, 4, 5 and 6 lumped; emulsion pipelines as a transport delay.
- Oil treating: FWKO A and B with electrostatic treaters A and B, blend to the LACT.
- Water: de-oiling, de-oiled water tank T-3501, warm lime softener and WAC as a lag, BFW tank T-4501 with make-up, WAC beds C and D (separately), glycol cooling loop.
- Alarm evaluation from the workbook's limits and rules; historian export for the steam section.
- Phase 7 (in progress, section 12.1): a 120-day continuous run with the scenario placements, a historian built in the source project's form, a gate against the source project's own checks, a scripted-against-computed comparison and a change list for the source workbook.
- Hand-check workbook for every stage.

**Not in scope (not built):**
- The emulsion property surrogate of plan section 3.2. Oil treating uses settling rules anchored on the workbook, not DWSIM flashes.
- Inlet separator, diluent system, slop tank and vapour recovery dynamics; fuel gas system.
- Relief and flare loads; start-up and shutdown from cold.
- All six pads in well-pair detail.
- OPC UA. No code refers to OPC.

Section 12 lists what is ahead.

## 2. References

| Ref | Document | Use |
|---|---|---|
| R1 | `register/SAGD_DYN_Master.xlsx` | The project's master workbook. Tags, normals, alarm limits (INP_Instruments), alarm rules (INP_Alarm_Rules), scenarios, response patterns. Dynamic data in INP_Dyn_Steam, INP_Dyn_Well, INP_Dyn_Oil, INP_Dyn_Water, INP_Dyn_Plant (checked against the code by `python pf/master.py --sync`); every change to an original row in DYN_Change_Log (77 entries) with a "Dyn change" column on the sheet |
| R2 | `register/BS_SAGD_Assets_Rev2_source_copy.xlsx` | Untouched snapshot of the source workbook Rev2.4, for diffs only. The source project itself is read only |
| R3 | `cases/flowsheets/SAGD_DYN_{FIELD,CPF,STEAM}_SS.dwxml`, `SAGD_DYN_sim_base.json` | DWSIM 10.3 steady states (copies). Design point of every section |
| R4 | TIW Western OH-280-4-4P-2400-MG datasheet (rev 3, 2016) | OTSG coil geometry (D-28) |
| R5 | Owner's reference PFD (70-V-611, 70-V-612); COSIA SAGD Reference Facilities report (Candor, 2018) | Separator and flash drum sizing (D-40, D-41) |
| R6 | `out/test_*.md`, `out/HANDCHECK.md`, `out/test_phase6.md` | Verification evidence (section 9) |

## 3. System overview

| Phase | Module | What it does | Writes |
|---|---|---|---|
| 0 | `tools/phase0_baseline.py`, `tools/workbook_survey.py` | Opens the flowsheets in DWSIM; surveys the workbook | `out/PHASE0_BASELINE.md`, `docs/analysis/` |
| 1 | `models/steam_props.py` | IAPWS-IF97 pressure-enthalpy properties as CasADi expressions | — |
| 2 | `pf/steam_section.py` | Steam section equations, parameters, design state | — |
| 2 | `pf/steam_sim.py` | Controllers, burner management, time loop, recorder | — |
| 2 | `pf/codegen.py` | Compiles the steam equations to C (section 8.3) | `build/casadi/*.dll` |
| 3 | `pf/well_pair.py` | Lumped SAGD well pair | — |
| 4 | `pf/oil_treating.py` | FWKO, treater and LACT trains | — |
| 5 | `pf/water_utilities.py` | WAC beds and glycol loop | — |
| 6 | `pf/plant.py` | Couples all sections: water loop, field, `CoupledPlant` | — |
| — | `pf/alarms.py` | Alarm evaluation on any computed series | — |
| — | `pf/test_*.py`, `pf/run_scn*.py`, `pf/run_phase6.py` | Phase gates and scenarios | `out/test_*.md`, `out/*_series.csv`, `out/phase6_*.csv` |
| — | `pf/run_handchecks.py`, `tools/handcheck.py` | Hand checks of every stage | `out/HANDCHECK.xlsx`, `out/HANDCHECK.md` |
| — | `pf/export_historian.py` | Normalised historian of the steam section SCN-101 | `out/historian_scn101_steam.csv` |
| — | `pf/master.py` | The single reader of the master workbook; sheets read once per process; `--check` finds formula cells with no stored value | — |
| 7 | `pf/run_historian.py` | 120-day run with every scenario placement applied | `out/work/hist_raw/*.parquet` |
| 7 | `pf/build_historian.py` | Historian in the source form: noise, quality, compression, alarms | `out/historian/` |
| 7 | `pf/test_phase7.py`, `pf/compare_scripted.py` | Gate against the source project's checks; scripted against computed | `out/test_phase7.md`, `out/COMPARISON.md` (not yet generated) |
| 7 | `tools/change_list.py` | Change list for the source workbook | `out/SOURCE_CHANGE_LIST.md`, `.xlsx` |
| — | `tools/update_master.py` | Writes the dynamic data and the change log into R1 | R1 |
| — | `tools/regenerate_all.py` | Rebuilds every output and reruns every check (section 8.4) | all of `out/` |

**DWSIM's role.** DWSIM 10.3 supplies the steady state that every section starts from (R3) and is the reference for the design-state tests. The time loop never calls DWSIM. Steam properties are computed directly from IF97 (no surrogate error); DWSIM's own dynamic mode is not used. Section 3.0 shows the handover.

### 3.0 How DWSIM and pf work together

The dynamics are the `pf` model. DWSIM sets the starting point; it does not take part in the time loop. The handover has four steps.

**Step 1: DWSIM gives the design point (offline, once).** Three DWSIM 10.3 steady-state flowsheets (FIELD, CPF, STEAM, `cases/flowsheets/SAGD_DYN_*_SS.dwxml`) were solved in DWSIM. Their results were exported to `SAGD_DYN_sim_base.json`, and that file is the design point the code reads. At run time `pf` reads the JSON, not DWSIM. `pf/dwsim_boot.py` opens DWSIM only in `tools/phase0_baseline.py`, which checks that the flowsheets still open and that the JSON matches the source project.

**Step 2: each section starts from its design state (`pf/steam_section.py`, `pf/oil_treating.py`, `pf/well_pair.py`, `pf/water_utilities.py`).** Each section builds its own state at the design point. The steam section reads its design values from the JSON. The field, oil treating and water sections take theirs from the workbook and their registered parameters. Every number that is not a workbook value or a DWSIM result is registered with a unit, a basis and a confidence (`pf/params.py`).

**Step 3: sections are joined by ratios (`pf/plant.py`, D-46).** A flow that crosses a battery limit (for example pad steam, produced water, BFW) is passed as a ratio to its design value. Because every section starts at its design state and the ratios are 1.0 at design, the coupled plant starts exactly steady.

**Step 4: settle to a stored normal steady state (`pf/ic_normal.py`, D-53).** The coupled plant runs 24 h at design conditions with no drift and design ambient, and the result is stored in `out/work/ic_normal.pkl`. It is within 0.35 % of the DWSIM design point (makeup, LP flash and blowdown move most). A 6 h hold must keep every recorded signal flat. Each scenario loads this state 2 h before its initiating event, so no scenario inherits another's state.

```mermaid
sequenceDiagram
    autonumber
    participant DW as DWSIM 10.3 (offline)
    participant JS as sim_base.json and workbook
    participant SEC as pf sections (steam, field, oil treating, water, glycol)
    participant CP as CoupledPlant (pf/plant.py)
    participant IC as IC-NORMAL (pf/ic_normal.py)
    participant RUN as Scenario run (pf/run_historian.py)
    participant HI as Historian (out/historian)
    DW->>JS: steady-state results exported (design point)
    JS->>SEC: design state of each section, with parameters registered
    SEC->>CP: sections joined by ratios to design (D-46)
    CP->>IC: settle 24 h at design, hold 6 h, store state (D-53)
    IC->>RUN: load stored state 2 h before the initiating event
    loop every dt = 1 s, no DWSIM call
        RUN->>CP: step (controllers, trips, operator actions, alarms)
        CP->>HI: recorded signals
    end
```

What DWSIM does and does not do in this pipeline:

| Role | DWSIM 10.3 | pf |
|---|---|---|
| Steady-state design point | Yes (offline, flowsheets, exported to JSON) | Reads the JSON |
| Dynamic integration | No (DWSIM dynamic mode is not used) | Yes: implicit Euler with Newton, CasADi Jacobian |
| Steam and water properties | Not used at run time | IAPWS-IF97, compiled (D-51) |
| Alarms, controllers, trips, operator actions | No | Yes |
| Check of the design point | `tools/phase0_baseline.py` opens the flowsheets | Gates compare with the design point |

### 3.1 System context

Inputs are read only. The one write path into the master is `tools/update_master.py`, run by hand.

```mermaid
flowchart LR
    subgraph IN["Inputs (read only)"]
        WB["Master workbook<br/>register/SAGD_DYN_Master.xlsx<br/>limits, rules, normals, scenarios"]
        FS["DWSIM 10.3 steady states<br/>cases/flowsheets + sim_base.json"]
        SC["Delivered scripted historian<br/>D:/data/BS_SAGD_WIN11/databricks"]
    end
    subgraph SIM["Simulator (pf/, models/)"]
        CORE["Section models and CoupledPlant<br/>dt = 1 s"]
        AL["Alarm evaluation"]
        HB["Historian builder"]
    end
    subgraph OUT["Outputs (out/)"]
        CSV["Scenario series CSV"]
        HIST["Historian<br/>Time, Asset, Signal, Value, Unit, Quality, Source tag"]
        REP["Gate reports and hand checks"]
    end
    OWN["Project owner and reviewer"]
    WB --> CORE
    FS --> CORE
    CORE --> CSV --> AL --> REP
    CORE --> HB
    SC --> HB --> HIST
    HIST --> REP
    REP --> OWN
    CORE -. "dynamic parameters (update_master.py, by hand)" .-> WB
```

### 3.2 Modules and dependencies

An arrow means "is imported or read by". `pf/master.py` is the single reader of the workbook.

```mermaid
flowchart TB
    subgraph P0["Properties, design basis, reader"]
        SP["models/steam_props.py<br/>IF97 in pressure and enthalpy"]
        CG["pf/codegen.py<br/>CasADi to C with gcc"]
        MS["pf/master.py<br/>cached workbook reader"]
    end
    subgraph SEC["Section models"]
        SS["pf/steam_section.py<br/>Model: 42 unknowns, F, J, out"]
        SM["pf/steam_sim.py<br/>SteamSim, PI, burner states"]
        WP["pf/well_pair.py<br/>WellPair"]
        OT["pf/oil_treating.py<br/>Train A and B, Plant"]
        WU["pf/water_utilities.py<br/>WacBed, Glycol"]
    end
    PL["pf/plant.py<br/>WaterLoop, Field, CoupledPlant"]
    AL["pf/alarms.py<br/>Alarms.evaluate"]
    subgraph RUN["Scenario runners and gates"]
        R1["run_scn101 to 106, run_phase6"]
        T["test_*.py gates"]
        HC["run_handchecks.py"]
    end
    subgraph H7["Phase 7"]
        RH["run_historian.py"]
        BH["build_historian.py"]
        CS["compare_scripted.py"]
        T7["test_phase7.py"]
    end
    SP --> SS
    CG --> SS
    SS --> SM
    MS --> WP
    MS --> PL
    MS --> AL
    SM --> PL
    WP --> PL
    OT --> PL
    WU --> PL
    PL --> R1
    AL --> R1
    R1 --> T
    R1 --> HC
    PL --> RH --> BH --> T7
    BH --> CS
    MS --> BH
```

### 3.3 Classes

`OilPlant` is `oil_treating.Plant`, imported under that name in `plant.py`. `WacBed` is built and tested but not yet part of the coupled plant (L8).

```mermaid
classDiagram
    class CoupledPlant {
        +step(dt)
        +run(t_end, events, every, dt)
        +kpis()
        +record()
    }
    class SteamSim {
        +trip(i)
        +purge(i)
        +light_off(i, ramp_minutes)
        +pad_steam(factor, minutes)
        +step(dt)
        +run(t_end, events, dt, every)
        +table()
    }
    class Model {
        +F(z, z_old, u, dt)
        +J(z, z_old, u, dt)
        +out_fn(z, u)
        +newton()
    }
    class PI {
        +call(e, dt)
    }
    class Field {
        +step(dt, pad_steam_ratio)
        +bitumen_m3d()
    }
    class WellPair {
        +step(dt)
        +esp_speed(Hz, auto)
        +esp_stop_restart(Hz)
        +start_short_circuit(f_max, minutes)
        +steam_factor(f)
    }
    class OilPlant {
        +step(dt)
    }
    class Train {
        +set_feed(Q_f)
        +set_fines(f, minutes)
        +clear_fines()
        +step(dt)
    }
    class WaterLoop {
        +step(dt, pw_in, bdr, lpc, bfw)
    }
    class Glycol {
        +step(dt)
    }
    class WacBed {
        +regenerate()
        +step(dt)
    }
    class Alarms {
        +evaluate(df, signals, t0)
    }
    CoupledPlant *-- SteamSim
    CoupledPlant *-- Field
    CoupledPlant *-- OilPlant
    CoupledPlant *-- WaterLoop
    CoupledPlant *-- Glycol
    SteamSim *-- Model
    SteamSim o-- PI : controllers
    Field "1" o-- "9" WellPair : Pad 3 in detail
    OilPlant *-- "2" Train : A and B
    Alarms ..> CoupledPlant : reads the recorded series
```

### 3.4 One coupled step, in the order the code runs it

The steam section runs last, so it sees the other sections' outputs one step late. The other sections see the steam measurements of the step before.

```mermaid
sequenceDiagram
    autonumber
    participant CP as CoupledPlant
    participant ST as SteamSim
    participant FD as Field
    participant OL as OilPlant
    participant WL as WaterLoop
    participant GL as Glycol
    CP->>ST: read last measurements (pad flows, BFW, LP condensate, blowdown)
    CP->>ST: set Pad 3 steam demand from the injector set points
    CP->>FD: step(dt, steam delivered / design, per pad)
    FD-->>CP: emulsion arriving at the CPF after the transport delay
    CP->>OL: set_feed for trains A and B, then step(dt)
    OL-->>CP: produced water and dilbit flows
    CP->>WL: step(dt, produced water, blowdown, LP condensate, BFW)
    CP->>GL: loads from dilbit and water flows, ambient temperature
    CP->>GL: step(dt)
    CP->>ST: step(dt), Newton on 42 unknowns
    CP->>CP: t = t + dt
```

### 3.5 OTSG burner states

One state per OTSG, held in `SteamSim.state`. Trips come from events or the SIF; purge and light-off are operator actions in the scenario hooks.

```mermaid
stateDiagram-v2
    [*] --> RUN
    RUN --> TRIP : trip(i)
    TRIP --> PURGE : purge(i)
    PURGE --> FIRING : light_off(i, ramp 30 min)
    FIRING --> RUN : firing ramp reaches 1.0
```

### 3.6 Where a parameter lives

The code is the source of truth for dynamic parameters. The workbook sheets are written from it by `tools/update_master.py` and are not read by the model. Since audit step 3 every rebuild compares them with the code (`python pf/master.py --sync`: names, values, units, basis, confidence), so a stale sheet fails the rebuild (audit V4). The list of sheets and modules is `PARAM_SHEETS` in `pf/master.py`, shared by the writer and the check. The 20 plant-level parameters are in INP_Dyn_Plant (audit V5).

```mermaid
flowchart LR
    WBIN["Workbook inputs<br/>INP_Instruments, INP_Alarm_Rules, INP_Wells, ..."] --> CODE
    CODE["PARAMS in each section module<br/>value, unit, basis, confidence"] --> UM["tools/update_master.py"]
    UM --> DYN["INP_Dyn_Steam, Well, Oil, Water, Plant<br/>in the master"]
    DYN --> AR["docs/ASSUMPTIONS_REVIEW.md<br/>(written by hand)"]
    CODE --> SYNC["pf/master.py --sync<br/>rebuild step"]
    DYN --> SYNC
```

### 3.7 Rebuild pipeline

`python tools/regenerate_all.py`. Stage 1 runs at the same time on 8 workers; stage 2 reads the CSVs of stage 1; the third group is added by `--historian`.

```mermaid
flowchart TB
    subgraph S1["Stage 1 (parallel)"]
        a1["Phase 6 coupled plant<br/>six runs on a process pool"]
        a2["SCN-101, 102, 103 and 104, 105 and 106 series"]
        a3["steam section and steam properties gates"]
        a4["well pair, oil treating, water gates"]
    end
    subgraph S2["Stage 2"]
        b1["hand checks"]
        b2["historian export, steam, SCN-101"]
        b3["source change list"]
        b4["master formulas stored"]
        b5["master parameters match code"]
        b6["known findings in decision log"]
    end
    subgraph S3["With --historian, about 8 min"]
        c1["120-day run"] --> c2["historian build"] --> c3["Phase 7 gate and scripted against computed"]
    end
    S1 --> S2
    S2 -.-> S3
```

### 3.8 Phase 7 pipeline

```mermaid
flowchart LR
    RH["run_historian.py<br/>120 days, 8 placements,<br/>9 parallel pieces"] --> RAW["out/work/hist_raw<br/>parquet, 5 s, all columns"]
    RAW --> BH["build_historian.py<br/>noise, quality, compression,<br/>alarms ON, ACK, RTN"]
    SCR["Scripted historian<br/>1,789 points, read only"] --> BH
    MST["Master: INP_Run_Settings, INP_Signal_Noise,<br/>INP_Instruments, INP_Alarm_Rules"] --> BH
    BH --> HOUT["out/historian<br/>day files, events, points,<br/>answer key, STAMP"]
    HOUT --> G7["test_phase7.py<br/>H1 to H7, format, Q1"]
    HOUT --> CMP["compare_scripted.py<br/>out/COMPARISON.md"]
    SCR --> CMP
```

**How the 120-day run is computed (`pf/run_historian.py`, D-70 to D-72).**

| Item | As built |
|---|---|
| Pieces | The period is cut at the eight IC-NORMAL loads (2 h before each initiating event), which gives nine pieces of 8.4 to 20.2 days. A load makes the plant independent of everything before it, so the pieces run side by side, one process each, on every processor thread. A cut is never inside a placement |
| Clock | Each piece runs on the calendar clock and starts on the second the piece before it ends, so weather and drift are those of the date |
| Join | One file per day, one event list. The join stops with an error if any 5 s step is missing or doubled |
| Time step | 1 s from each load until 24 h after the end of its placement (8.9 % of the period); 5 s, the recording interval, on the quiet days, where only weather and field-rate drift move the plant. Step changes land on the same clock seconds in a one-core and a parallel run |
| Field-rate drift | SCN-000 drift (Ornstein-Uhlenbeck, 1 %, 720 min, fixed seed) as a function of the calendar on a 60 s grid, a boundary condition like the ambient. Held at zero during the 1 s spans, so every scenario starts from, runs on and recovers to the stored steady state; it returns over 12 h after that |
| Options | `--serial`: one piece on one core (the reference). `--resume`: continues every unfinished piece from its last finished day |
| Proof | Nine pieces against one core at 1 s: all 673,920,000 values, the time steps and the events identical (D-70). 5 s quiet step against 1 s: values in the 1 s spans identical, quiet days within 0.007 % of scale (D-71). One core against parallel with the final scheme: identical on 30 days (D-72). A 30-day run killed midway and resumed equals the full run |
| Wall time | 56.2 min on one core at 1 s; 11.8 min in nine pieces; 4.1 min with the 5 s quiet step, drift and all threads (Ryzen 7 7700). The 20.2-day piece sets the finish |

## 4. Process simulated

### 4.1 Steam section (42 unknowns)

| Item | As built |
|---|---|
| BFW supply | HP BFW header as an algebraic unknown on a pump curve: held at 12,500 kPag (PIC-4518, variable speed) up to the five-pump capacity of 800 t/h, then falling to a shut-off head of 1.15 × rated (D-39) |
| OTSG coil, each of five | NPS 4 Sch 160 (87.3 mm ID), 4 passes, 28.9 m³, from R4. The water content follows the outlet enthalpy and closes the mass balance: outflow = inflow less the change in content (D-64, replaces D-6). Design hold-up 14,960 kg, 25.9 t when full of cold feed water, time constant 352 s (D-28). Firing heat as a lagged state (τ 20 s). Design: 152.8 t/h BFW per OTSG, 78 % quality at 10,000 kPag |
| HP separators V-5x04 | Equilibrium vessels, 4.0 ft ID × 10.0 ft T/T, 3.56 m³, sized by Souders-Brown at K 0.17 m/s from R5 (D-41). Level LIC-5x41 over a 0.97 t span. Steam outlet has a check valve (D-7); overflow to the flash drum above 100 % level and level-valve cut-off when empty (D-8) |
| Header HDR-5601 | NPS 28, 640 mm ID, 50 m, 16 m³ node at 9,500 kPag design (D-32) |
| Pipelines PL-9101 to 9106 | Six nodes, NPS 10 Sch 80 (242.9 mm ID), 3 km each, 139 m³ (D-30, D-31). Friction to the DWSIM 500 kPa drop; heat loss 0.63 MW each (D-34, D-38) |
| Pad steam | Pad pressure valve PV-1x10 holds the pad header at 5,500 kPag (PIC-1110; smooth minimum with the line pressure less 100 kPa when fully open). Pad flow valves work across 5,500 to 3,155 kPag (injector wellhead PI-1334, D-27) |
| Flash drum V-5701 | 4.3 ft × 18.7 ft, 7.69 m³ (reference vessel 70-V-612), 1,000 kPag. LP steam to 350 kPag; disposal LV-5702 sized for the largest credible upset (D-37) |
| Combustion | Fuel to OTSG by ratio to BFW flow, trimmed on quality. Air and O₂ as algebra; flame signal from the burner state |

### 4.2 Field

| Item | As built |
|---|---|
| Pad 3 | Nine `WellPair` objects at the INP_Wells rates (5,100 bbl/d, 99.9 t/h steam). Each: injector, steam short circuit, liquid pool whose depth sets producer subcool, ESP, producer wellhead. Dead time 50 s plus lags 600 / 450 s, fitted to the workbook's subcool pattern (θ 316 s, τ 870 s against 300 / 900) (D-15 to D-18) |
| Pads 1, 2, 4, 5, 6 | Lumped. Production follows the steam injection ratio with a one-day lag (assumed) |
| Rate drift | Every pad's liquid rate is multiplied by (1 + drift). SCN-000 runs: the field's own random walk. 120-day run: a function of the calendar, zero around each placement (section 3.8, D-72); measured sd 0.97 %, range -4.0 to +3.5 % |
| Coupling | Pad steam supply = delivered pad steam / injector set points. Emulsion reaches the CPF after the pipeline transport delay: 3 km of NPS 14, 2.2 h at design (C-603) |

### 4.3 Oil treating

Two trains (A, B), each FWKO plus electrostatic treater, blended to the LACT. Water left in oil = exp(−ξ), with ξ = residence time / settling time, anchored on the workbook rules (FWKO oil 10 vol % water, treated dilbit 0.3 vol % BS&W) and scaled by Stokes (Andrade viscosity, droplet size, density difference). Fines tighten the emulsion; demulsifier and temperature loosen it; treater grid voltage adds coalescence. FWKO 142 m³ (20 min), treater 25 min (assumed). LACT BS&W is the blend delayed 30 min with a 20 min lag (D-19 to D-23).

### 4.4 Water and utilities

| Item | As built |
|---|---|
| Water loop | Produced water through a 1 h de-oiling lag to T-3501 (2,600 m³, LIC-3501); WLS, filters and WAC as a 1.1 h lag; 2 % losses; BFW tank T-4501 (3,500 m³, LIC-4501) resetting make-up FIC-4102. LP condensate and the 1,379 m³/d blowdown recycle come from the steam model (D-48) |
| WAC beds C and D | Loading fraction with a sigmoid breakthrough; 14.8 m³ beds, 3.5 eq/L, 57-day run (D-24). Not coupled to the water loop |
| Glycol loop | ε-NTU air cooler, 900 m³/h, 40 / 75 °C, 33.1 MW; loads follow dilbit and produced-water flows; trim heater slipstream and bundle bypass; freeze kinetics assumed (D-25, D-26, D-49) |

## 5. Functional requirements as built

| ID | Function | Implementation | Verified by |
|---|---|---|---|
| F1 | Start from the DWSIM steady state | Each section's design state is computed from R3 and the workbook; the coupled plant passes flows across battery limits as ratios to design, so it starts exactly steady (D-46) | design-state and hold tests |
| F2 | Steam section solution | Implicit Euler, dt = 1 s (D-5); 5 s on the quiet days of the 120-day run only (D-71). Newton on all 42 unknowns at once, tolerance 1e-8 (scaled residual), at most 30 iterations, line search halving to 1e-3. A failed step is retried as two half steps, down to 1/256 s | all steam tests |
| F3 | Steam unknowns | Per OTSG: tube flow, tube enthalpy, firing heat, separator pressure, separator liquid mass (5 × 5). Flash drum P and liquid mass. Header P and h. Six pipelines P and h. BFW header P. 42 in all | — |
| F4 | Steam properties | IF97 regions 1 and 2 in pressure and enthalpy; unrolled Newton on the forward equations; liquid, two-phase and vapour blended by a quintic smoothstep over ±0.5 kJ/kg at each saturation line (D-3, D-4). Exact derivatives from CasADi | `test_steam_props.md` |
| F5 | Other sections | Explicit Euler, dt = 1 s; every time constant is 5 s or longer. Whole-second steps are accepted; the 120-day run uses 5 s on its quiet days (D-71) | section tests |
| F6 | Mass conservation | Steam section, coil water included, closes to 4e-12 over a 20 min trip run (D-64) | conservation test |
| F7 | Controls | Sampled PI loops once per step (section 6) | hold, step, scenarios |
| F8 | Events and operator actions | Timed callbacks `(t, fn)`, or hooks that fire from the plant state (alarm-anchored, as the workbook times its operator actions) | scenarios |
| F9 | Alarms | Limits from INP_Instruments, deadband and on/off delays from INP_Alarm_Rules. A limit missed by under about 2 % of scale counts as met (D-14) | scenario reports |
| F10 | Parameters | Every number that is not a workbook value or a DWSIM result is registered with unit, basis and confidence (stated, derived, assumed). A gate fails a section if any is missing. Written to R1 by `tools/update_master.py` | parameter gate in each test |
| F11 | Hand checks | Each stage deposits simulation outputs into `HANDCHECK.xlsx` sheet INPUT; the hand calculation is a live Excel formula in sheet HAND using round constants and remembered steam-table values. Tolerance tight ±10 %, normal ±25 %, order ×2 | `HANDCHECK.md` |
| F12 | Speed | Required faster than real time. Measured 0.32 to 0.40 ms per 1 s step for the steam section and 0.63 ms for the coupled plant, about 1,600 × real time (section 8.3) | speed test |
| F13 | Output | Time series every 5 s (scenarios) or 300 s (SCN-000) to CSV; historian in the source project's normalised long form (columns Time, Asset, Signal, Value, Unit, Quality, Source tag) | `out/` |

## 6. Control functions

### 6.1 Loops

All tuning values are estimates, tuned on hold and step tests only, never against a scenario's alarm list (plan section 5, rule 1).

| Loop | Measures | Moves | Set-point | Tuning |
|---|---|---|---|---|
| PIC-5601 firing master | header pressure | BFW demand of all running OTSGs, 0.25 to 1.12 × design | 9,500 kPag | Kc 2e-7 per Pa, Ti 240 s |
| BFW pass flow (each OTSG; no tag mapped in the model) | BFW flow | pass flow valve | demand × design flow | Kc 0.5 (normalised), Ti 20 s |
| AIC-5x20 quality trim (each OTSG) | steam quality | fuel ratio trim, ±20 % | 78 % | Kc 0.009 per %, Ti 380 s (lambda, D-29) |
| FIC-5x21 fuel (each OTSG) | fuel flow | fuel valve (5 s lag) | ratio to measured BFW × trim (8,620 Sm³/h at design) | ideal with lag |
| LIC-5x41 (each separator) | separator level | LV-5x41 blowdown | 50 % | lambda 180 s: Kc = 2/(Kλ), Ti = 2λ |
| Pad steam flow (six pads; tags not mapped) | pad steam flow | pad flow valve | design × operator factor × injector demand | Kc 0.5 (normalised), Ti 20 s |
| PIC-1110 pad header | pad header pressure | PV-1x10 | 5,500 kPag | ideal (smooth minimum, section 4.1) |
| PIC-5701 flash drum | drum pressure | LP steam valve | 1,000 kPag | Kc 6e-6 per Pa, Ti 120 s |
| LIC-5702 flash drum | drum level | LV-5702 disposal | 50 % | lambda 120 s (was 300 s; D-61) |
| PIC-4518 BFW header | BFW header pressure | pump speed | 12,500 kPag | ideal up to pump capacity, then pump curve |
| TDIC-1364 / SIC-1374 (Pad 3) | producer subcool | ESP speed | workbook normal | cascade, `well_pair.py` |
| LIC-2202A/B, treater loops | FWKO interface, treater levels | water and oil valves | workbook normals | `oil_treating.py` |
| LIC-3501, LIC-4501 | tank levels | FIC-3502, make-up FIC-4102 | workbook normals | lambda 120 and 180 min |
| TIC-6503 glycol | supply temperature | air cooler fans, down to the louvre minimum | 40 °C | `water_utilities.py` |

### 6.2 PI algorithm

Positional PI with conditional integration (anti-windup):

```
out = I + Kc·e
I  ← I + (Kc/Ti)·e·Δt   only if out is inside its limits, or e drives it back inside
u  = clamp(I + Kc·e, lo, hi)
```

Valve positions then follow the command through a first-order 5 s stroke lag.

### 6.3 Burner management and operator procedures

OTSG states RUNNING → TRIPPED → PURGE → FIRING → RUNNING. On a trip the fuel goes to zero and the pass flow drops to the cooling flow (26 / 38.2 t/h, workbook CE-H5-001), then to 10 t/h after 30 min; the operator brings it back to 26 t/h 5 min before the purge (estimates, `docs/OTSG_TRIP_COOLING_SURVEY.md`). Level trips: SIF-5x86 closes the fuel of its OTSG at 10 or 90 % separator level, SIF-5781 closes XV-5783 at 90 % drum level, each after 5 s. At light-off the unit's SIF-5x86 goes on start-up override until its level has stayed within 30 to 70 % for 5 min at load, 75 min at most (assumed, F-24). On light-off the BFW demand and fuel ramp back over 30 min. Operator pad steam cuts ramp the pad set-points.

Scenario events (`docs/ASSUMPTIONS_REVIEW.md` lists which are stated by the workbook and which are assumed):

| Scenario | Initiating event as modelled |
|---|---|
| SCN-000 | Ambient TI-6001 −24 °C ± 7 °C sine over one day; field rate Ornstein-Uhlenbeck drift 1 %, 720 min, fixed random seed. In the 120-day run the drift is a function of the calendar and is held at zero from each IC-NORMAL load until 24 h after its placement (D-72) |
| SCN-101 | Flame loss on OTSG-3; operator pad steam cut and relight as the workbook |
| SCN-102 | Steam short circuit at WP-1304 to 35 % of injected steam over 40 min (assumed); operator speed cut, steam cut, restart, alarm-anchored |
| SCN-103 | FWKO A fines factor 0.7 over 40 min (assumed); operator demulsifier and temperature, alarm-anchored |
| SCN-104 | Treater B grid to 6 kV (workbook step 1); divert on LACT HH; reset at 90 min |
| SCN-105 | WAC bed C usable capacity to 62 % over 60 min (assumed) |
| SCN-106 | Ambient 0 to −42 °C over 90 min (assumed). Parked, see L5 |

## 7. Interfaces

| Interface | As built |
|---|---|
| Python API | `SteamSim().run(t_end, events=[(t, fn)])`; `CoupledPlant(ambient=fn, drift=True).run(t_end, events, every)` (`drift` may also be a function of time giving the field-rate deviation, D-72); `.rows` or `.table()` for the series; `kpis()` for SOR, bitumen, steam, recycle, make-up per steam |
| Command line | `python pf/test_<section>.py`, `python pf/run_scn<nnn>.py`, `python pf/run_phase6.py [--days N] [--serial]`, `python pf/run_handchecks.py`, `python pf/export_historian.py [--t0 ISO]`, `python tools/regenerate_all.py [--serial]`, `python tools/update_master.py` |
| Environment | `SAGD_CODEGEN=0` runs the CasADi interpreter instead of the compiled functions; `SAGD_CC` names a C compiler |
| Input files | R1 (limits, rules, normals, scenarios), R3 (design states) |
| Output files | CSV series and historian, markdown reports, `HANDCHECK.xlsx` |
| OPC UA | **Not built** |

## 8. Software design

### 8.1 Classes

- `models.steam_props`: `props_ph(P, h)` → density, temperature, quality; `sat_props(P)`; `make_function()`.
- `steam_section.Model` builds the equations once as CasADi functions: `F(z, z_old, u, dt)` residuals, `J` their Jacobian, `out_fn(z, u)` measurements; `newton()` solves one step.
- `steam_sim.SteamSim` holds controllers, burner states, operator ramps and the recorder.
- `well_pair.WellPair`, `oil_treating.Plant` (trains A and B), `water_utilities.WacBed` and `Glycol`: explicit sections in plain Python.
- `plant.WaterLoop`, `plant.Field`, `plant.CoupledPlant`: the coupled plant.
- Shared (audit step 7): `params.Registry`, one per model module under the name `PARAMS` (`param()` records value, unit, basis and confidence, and rejects any confidence other than stated, derived or assumed); `control.PI`, the one PI controller used by the steam section and the coupled plant; `config` (machine paths); `gates.Gate` and `known_findings` (gate reports).

### 8.2 One coupled step (dt = 1 s)

The order below is the order of `CoupledPlant.step` (diagram in section 3.4). Revision A listed the steam section first; the code runs it last.

1. Steam to field: delivered pad steam over design gives each pad's supply ratio; Pad 3 demand is the sum of its injector set points.
2. Field: each Pad 3 well pair gets its steam supply ratio; lumped pads follow their injection; the emulsion arrives at the CPF after the transport delay.
3. Oil: emulsion split equally to trains A and B; both trains step.
4. Water: produced water from oil treating; BFW, LP condensate and blowdown recycle from the steam measurements of the previous step.
5. Glycol: loads from dilbit and produced-water flows; ambient temperature from the scenario.
6. Steam: controllers from the last measurements; valve lags; Newton on the 42 unknowns (`F`, `J`, `numpy.linalg.solve`); measurements (`out_fn`).
7. Time advances; a row is recorded every `every` seconds.

### 8.3 Computation speed: compiled model and parallel runs

**Where the time goes.** A profile of 30 simulated minutes of the coupled plant (December 2026) showed 80 % of the time inside CasADi evaluating `F`, `J` and `out_fn`. The rest was the Python sections, controllers and the 42 × 42 linear solve (0.03 ms, too small for a sparse solver or multithreaded linear algebra to help).

**Compiled model (`pf/codegen.py`).** CasADi writes the residual, Jacobian and measurement functions out as C source. gcc compiles them into libraries, and `casadi.external` loads them in place of the interpreter. The equations are the same expressions. Only the way they are evaluated changes: machine code instead of walking the expression graph one operation at a time.

| Item | As built |
|---|---|
| Functions compiled | `F` (residuals), `J` (Jacobian), `out` (measurements). Not compiled: `flow`, `acc` (tests only) and the design-time property calls |
| Compiler | gcc from MSYS2 MinGW-w64 (`C:\msys64\mingw64\bin\gcc.exe`), free and local. Flags `-O2 -shared -fPIC -static-libgcc`. No `-ffast-math`, so floating-point operations keep CasADi's order |
| Cache | `build/casadi/<name>_<hash>.dll` (git-ignored). The hash is SHA-1 over the serialised function, which holds its structure and every constant. Any model or parameter change compiles a fresh library; a stale library is never used |
| First compile | About 48 s once (F 8 s, J 35 s, out 5 s); afterwards the cached libraries load in under a second |
| Parallel safety | Each process compiles to its own temporary file; the first to finish is kept |
| Fallback | No compiler found, compile failure or `SAGD_CODEGEN=0`: the interpreter is used and the reason is reported in the speed test line |
| Accuracy | Bit-identical to the interpreter. Gate test "compiled model equals interpreted model": largest relative difference over 200 random states in F, J and outputs is 0. Every scenario series of a full rebuild was compared with the interpreted rebuild: largest difference 0 |

**Parallel runs.** A single run cannot be split across cores: each implicit Euler step needs the state from the step before. Independent runs can.

- `pf/run_phase6.py` sends its six runs (design hold, SCN-000, SCN-101 to 104) to a process pool, one core each; the report keeps a fixed order. `--serial` runs them one after another.
- `tools/regenerate_all.py` runs its ten independent steps at once on 8 workers (the physical core count of the 8-core, 16-thread Ryzen 7 7700), then the hand checks and historian, which read the scenario CSVs. Each child is held to one maths-library thread (`OMP_NUM_THREADS=1` and equivalents) so processes do not compete for cores.
- `pf/run_historian.py` cuts the 120 days at the eight IC-NORMAL loads and runs the nine pieces side by side (D-70): 11.8 min against 56.2 min on one core, output identical value for value. A cut is never inside a placement; joining stops if a 5 s step is missing. The step is 1 s from each load until 24 h after its placement and 5 s on the quiet days (D-71), and every thread is used, which brings the run to 4.1 min; scenario values are unchanged and quiet days differ by at most 0.007 % of scale. Details in section 3.8.
- Results do not change with the number of processes: the SCN-000 drift has a fixed random seed, and the parallel outputs were compared with the serial ones row by row (difference 0).

**Measured (11 Dec 2026, Ryzen 7 7700):**

| Measure | Interpreted, serial | Interpreted, parallel | Compiled, parallel |
|---|---|---|---|
| Steam section, per 1 s step | 2.84 ms | — | 0.32 to 0.40 ms |
| Coupled plant, per 1 s step | 2.50 ms | — | 0.63 ms |
| SCN-000, 3 simulated days | 283 s | 283 s | 84 s |
| Phase 6 gate (six runs) | about 10 min | 293 s | 85 s |
| Full rebuild (12 steps) | about 11 min | 315 s | 108 s |

At 0.63 ms per step the coupled plant runs about 1,600 times faster than real time: a 4-week historian (2.4 million steps) takes about 25 min. With compiled functions, the Python controllers and sections are now most of the remaining time.

### 8.4 Rebuild

`python tools/regenerate_all.py` rebuilds every git-ignored output (`out/*.csv`, `build/`) and reruns every gate, scenario and hand check. Exit code 0 only if every step returns 0. The well pair, oil treating, water and utilities, Phase 6 and Phase 7 gates share `pf/gates.py`: a gate returns 0 when it passes, or when every failure is listed in `pf/known_findings.py` (the one copy of decision log F-7, F-10, F-13, keyed by scenario and alarm); the report then ends `**PASS with known findings**` and shows each one as `FAIL (known)`. Any other failure returns 1, and so does a listed finding that no longer occurs, so the list cannot go stale. The steam properties and steam section gates have no known findings and set their own exit codes. `python pf/known_findings.py` checks that every listed id is in the decision log (a rebuild step). Reports in `out/` (gate reports, hand checks, change list, comparison) are rebuilt but not tracked by git, since every rebuild changes their timings; `python tools/regenerate_all.py --snapshot TAG` copies them to `evidence/TAG/`, which is committed as the evidence of a phase or audit step. Machine paths are in `pf/config.py` (environment overrides), versions in `requirements.txt` and `docs/ENVIRONMENT.md`; `python tools/clean.py` lists regenerable files (dry run by default). `python -m pytest` runs the alarm unit tests (`tests/test_alarms.py`: limit, deadband, on- and off-delay, flame) and every gate script (`tests/test_gates.py`, a gate passes when its script exits 0). The code is an installed package (`pyproject.toml`, `pip install -e .`), so no script changes `sys.path`; `python pf/<script>.py` and `python -m pf.<script>` both work.

### 8.5 Surrogate models and the sensitivity study

Two different uses of many-run studies; only the second is in this project.

| Part | Surrogate (design of experiment, then a neural network)? | Why |
|---|---|---|
| Steam and water | No, not needed | IAPWS-IF97 is exact and compiled to C (D-51); there is no slow flash to replace. This is the difference from `D:\poc\dwsim_dynamic`, whose gas properties came from DWSIM flashes |
| Oil-water emulsion | Planned (plan 3.2), not built | Oil treating uses settling rules anchored on the workbook (L9). A surrogate would come in only if the emulsion properties need DWSIM flashes; later item (12.4) |
| Sensitivity study (`pf/sensitivity.py`) | Not a surrogate | Every case runs the real model. It ranks which assumed inputs change the scenario results |

Sensitivity study (first run 11 Dec 2026, repeated 12 Dec 2026 with the D-64 / D-65 model, D-67; `out/SENSITIVITY.md`, figures `out/sensitivity_scn10x.png`). Morris elementary effects: 14
parameters rated HIGH in the assumptions register, 10 trajectories, 170 runs of the scenario section models, 7 min on 8
cores. Parameters are changed through `pf/params.py` OVERRIDES (empty in every normal run). Findings:

- SCN-101: header pressure low point is set by `bfw_max` (OTSG turn-up) and `line_length`; the PIC-5601 L alarm time by
  `line_length`. `tau_ovf` and `empty_margin` have no effect on these outputs.
  The ranking did not change with the new model. All 50 runs raise the same 7 of 8 alarms and no second OTSG trips.
  The cooling step-down and start-up override values are not in the study: they act after the header low point.
- SCN-102: TI-1354 H is never raised in 30 runs (peak 238.5 to 240 C against 250 C), so F-7 holds over the plausible
  ranges. `dT_ref` alone decides whether the SIF trips (TT-1394 HH in 13 of 30 runs).
- SCN-103: LIC-2202A H is raised in 29 of 90 runs, driven by `rag_formation`, `rag_decay` and the interface drain
  cut-off (`interface_water_min`), so F-10 depends on assumptions the owner can check (valve capacity, probe type,
  rag behaviour). The water cut (AI-2207A) is set by `fines_effect`, then `demulsifier_effect`.

### 8.6 Dead time and time constant for BS_SAGD_WIN11

`pf/theta_tau.py` fits the shape BS_SAGD_WIN11 uses for every scenario effect (ramp of the event, dead time theta,
first-order lag tau; `INP_Response_Paths`, read only) to event-only runs of the coupled plant: the initiating event of
SCN-101 to 104 and nothing else, 8 h from the design steady state. Repeated 12 Dec 2026 (D-67): 69 tag responses move at
least 1 % of span: 28 fit the first-order shape within 10 % (28 tags proposed, change list P-6), 27 have a shape the table
cannot draw (two time scales on the pad headers and flows, TDIC-1364) or no time constant the fit could find, 14 are still
moving after 8 h. In SCN-101 the cooling flow falls at 30 min by itself, a second input, so the water side is not a single
step response. Most workbook tau are 2 to 400 times shorter than
the model (PIC-5601: 120 s against 183 s dead time + 793 s; hand check: 63 % of the fall at 1,065 s). The fitted values inherit the model's
assumptions (8.5: `line_length` and `bfw_max` set the header). Report `out/THETA_TAU.md`.

## 9. Verification status (rebuild of 11 Dec 2026, compiled, parallel)

**Gate tests**

| Test | Result | Notes |
|---|---|---|
| Steam properties | PASS | Density to 1e-13 outside the blend bands, within 0.8 % inside; T within 0.015 K; derivatives within 2.6e-4 of `iapws` |
| Steam section | PASS 10/10 | Design state against DWSIM (header 308.02 °C, quality 99.33 %, pad line 97.1 % against 98 %); hold 2 h (header drift 0.9 kPa); mass conservation 4e-12 with the coil water included; three level trips forced once each; line-pack step 3.7 against 3.3 kPa/s by hand; speed; compiled = interpreted; 71 parameters, 17 assumed |
| Well pair | 4/5 | Pad 3 holds at INP_Wells rates; small-signal θ 316 s, τ 870 s (workbook 300 / 900). SCN-102 misses TI-1354 H (F-7) |
| Oil treating | 5/6 | Hold; SCN-104 4 of 4; both scenarios end at baseline. SCN-103 misses LIC-2202A H (F-10) |
| Water and utilities | 4/5 | Glycol hold; SCN-105 1 of 1. SCN-106 0 of 7 (F-13, parked) |
| Phase 6 coupled plant | PASS with known findings | KPIs within 0.04 % of the workbook; 6 h hold; SCN-000 3 days with no alarms; SCN-101 8 of 8; SCN-104 4 of 4; SCN-102 and 103 with the known misses only |

**Scenario alarms**

| Scenario | Expected alarms found | Notes |
|---|---|---|
| SCN-101 OTSG-3 trip | 7 of 8 | LIC-5702 H missed by design (F-23). Extras: PI-5137, 5237, 5437, 5537 L (shared header); LIC-5341 L; PIC-5701 H at relight. Separator 3 runs empty for about 30 min after the relight |
| SCN-102 steam breakthrough | 4 of 5 | TI-1354 H missed by 3.8 % of scale (F-7) |
| SCN-103 FWKO interface | 1 of 2 | LIC-2202A H missed (F-10); extra AI-2308A H (treater A knock-on) |
| SCN-104 treater grid trip | 4 of 4 | |
| SCN-105 WAC breakthrough | 1 of 1 | |
| SCN-106 glycol freeze | 0 of 7 | Parked (F-13) |

**Hand checks** (`out/HANDCHECK.md`): 52 OK, 1 CHECK, 0 FAIL. The CHECK is C-204 (header fall in the first 60 s of SCN-101: 149 kPa in the model against 59 kPa by hand). It is explained (F-14): the hand method counts only the quality loss; the BFW cutback and the drop in line friction give the rest. Hand checks found four real errors during the build (F-8, F-11, C-204 method, C-604 missing lag).

**Phase 7 historian gate** (`out/test_phase7.md`, full 120-day run, 12 Dec 2026)

| Check | Result |
|---|---|
| Format (delivery reader): header, ISO time with -07:00, sorted, 7 fields; STAMP content hash; every point has values (1,789 of 1,789); design value equals workbook normal within 2 % of span (193 direct, 26 by ratio or offset) | PASS |
| H3 no computed-loop alarm outside a placement window; H6 archive within 0.25 % + 5 noise sd of truth; H7 levels within 0 to 100 % | PASS |
| H1 and H2 for SCN-103 (two placements), SCN-102, SCN-106 and H2 for SCN-101 | FAIL (known: F-10, F-7, F-13, F-23), 8 checks |
| H4 SCN-103 copies PL-003 and PL-007 give the same alarm times within 1 min | FAIL (known: F-18). Both copies start from IC-NORMAL (D-53) and their truth is identical; AI-2308A H only grazes its limit (0.516 against 0.5 %), so noise moves the crossing 1.67 min. The gate proves the truth is identical before it counts the finding |
| H5 every computed loop ends its placement within 1 % of span of its value before the window | FAIL (known: F-19). Only FIC-4102 and the six source-water meters that read the same flow (make-up, LIC-4501 lambda 180 min; after SCN-101 also the field's one-day lag), 1.4 to 4.3 % at window end (4.3 % after SCN-101); back within 1 % 24 h later, which the gate checks |

Results above are from the 120-day run of 12 Dec 2026 (D-68) with every scenario started from the stored normal steady state (IC-NORMAL, `pf/ic_normal.py`, `out/ic_normal.md`, D-53; 56.2 min wall on one core, 11.8 min in nine parallel pieces with identical output, D-70): 120 day files, 934 events, historian hash 028af7ceb21be4f6 (D-72: field-rate drift 1 % on the quiet days, held at zero from each load until 24 h after its placement; run 4.1 min with the 5 s quiet step, D-71). The glycol loop is settled at the weather of the date at each load, so a load leaves no mark in the glycol temperatures (D-68). OTSG-3 in SCN-101 is the only OTSG trip in the 120 days, and its header pressure follows the single SCN-101 run within 1.5 kPa. IC-NORMAL is the coupled plant settled 24 h at design (within 0.35 % of the DWSIM design point; a 6 h hold moves no signal more than 0.0004 %). It is loaded 2 h before each initiating event; ambient stays that of the date, and the glycol supply stays within 39.9 to 40.1 °C after every load (D-68). The scripted-against-computed report is `out/COMPARISON.md` with figures in `out/comparison/`.

### 9.1 SCN-101 training exercise (12 Dec 2026)

`python pf/exercise.py` (about a minute) runs the OTSG-3 trip with three operator responses and writes `out/exercise_scn101/`. `SUMMARY.md` there is the place to start.

```mermaid
flowchart LR
    IC["IC-NORMAL"] --> A["Action list<br/>trip, pad steam cut"]
    A --> R["Coupled plant, 1 s"]
    R --> H["historian.csv<br/>model PV, real SP and OP"]
    R --> J["journal.csv<br/>events with IDs and causes"]
    H --> C["comparison.md, plot,<br/>hand checks"]
    J --> C
```

| Pad steam cut to 88 % | Lowest header pressure, kPag | At T+90, kPag |
|---|---|---|
| At T+6 min | 8,085 | 9,500 |
| At T+12 min | 7,118 | 8,831 |
| Never | 5,406 | 5,406 |

- **Sensitivity:** at 110 % OTSG turn-up the header does not recover even with the early cut; at 115 % its alarm resets by about T+25 (D-57).
- **Flash drum:** with LIC-5702 at lambda 120 s (D-61) the drum peaks at 71 % and stays clear of its 90 % trip. SCN-101 then raises 7 of its 8 workbook alarms (F-23).
- **Never** is a trend only: no low-pressure protection is modelled.
- **Tests:** `tests/test_exercise.py` covers repeatability, restart from a checkpoint, event links and the point mapping, with deliberate faults to prove the checks fail. Hand checks E-01 to E-10 are within tolerance.
- **The eight placements** are rated for training use in `placements.md`.

### 9.2 SCN-101 exercise, interactive (12 Dec 2026, D-73)

`python pf/exercise_live.py` serves a page on this machine only (`http://127.0.0.1:8101`; add `?role=trainee` to hide the instructor controls). The plant, the stored start, the recorder and the journal are those of section 9.1; only the source of the actions differs.

```mermaid
flowchart LR
    T["Trainee<br/>pad steam, cooling flow,<br/>purge, light-off, XV reset"] --> S["Session<br/>one lock, one clock"]
    I["Instructor<br/>run, pause, speed, trip,<br/>save, restore, replay"] --> S
    S --> R["Coupled plant, 1 s"]
    R --> P["Page: trends, OTSG states,<br/>alarms, events"]
    R --> D["Debrief<br/>out/exercise_live/"]
```

- **Trip:** OTSG-3, 5 min after the start (`--trip-at`), or any unit from the instructor's button.
- **Speed:** 1, 10, 60 or 300 times real time. A step takes about 0.5 ms, so the clock holds at every speed (measured: 660 s of plant time in 10.9 s at 60 times).
- **Refused actions** change nothing and say why (purge of a running unit, light-off before purge, XV reset above the trip limit).
- **Saved states:** the start and the moment before the trip are kept automatically; the instructor can save others. A restored state gives the same future as the first time.
- **Shown:** model values without instrument noise; alarms are true limit crossings by the historian's own rules.
- **Debrief:** series, historian sample (model points, simulated SP and OP), journal without acknowledgements, and `debrief.md` / `debrief.png`: this session against the same event with no operator action (section 9.3).
- **Proof:** a session with the actions of the scripted T+6 case gives that case value for value; its alarm list equals the true crossings of its journal (`tests/test_exercise_live.py`).
- **Not there:** faceplates for single loops (the trainee cannot take a controller to manual), malfunctions other than a burner trip, alarm acknowledgement, a link to a control system.

### 9.3 Operator station for all scenarios (13 Dec 2026, D-80)

The page of section 9.2 now serves SCN-101 to SCN-106. Start one with `python pf/exercise_live.py --scenario SCN-104`, or change it on the page (instructor). Only the initiating event is imposed; the scripted operator hooks of `pf/run_phase6.py` and `pf/run_historian.py` are left out and the trainee does, or does not do, those actions.

| Scenario | Initiating event | Operator controls | What the model does not do (shown on the page) |
|---|---|---|---|
| SCN-101 | OTSG burner trip | Pad steam, cooling flow, purge, light-off, XV-5783 reset | No low-pressure protection |
| SCN-102 | Steam short circuit at WP-1304 | ESP speed, injection steam, ESP restart, subcool control to auto | TI-1354 H is not reached (F-7) |
| SCN-103 | Fines at train A | Demulsifier dose, treating temperature | LIC-2202A H is not reached, AI-2308A H comes instead (F-10) |
| SCN-104 | Treater B grid to 6 kV | Grid voltage, LACT divert and back to sales | Diversion changes no tank level or sales volume |
| SCN-105 | Resin fouling in bed C | Beds in and out of service, regeneration (82 min) | Beds are not coupled: hard water does not reach the OTSGs |
| SCN-106 | Cold snap, 12 °C in 30 min | Trim heater, fans, bypass | The cooler does not freeze; none of the 7 expected alarms (F-13) |

- **Structure:** `pf/exercise_live.py` holds the session, the web server and SCN-101; `pf/exercise_live_scenarios.py` one class per further scenario (event, controls, trends, limits). The page is built from what the class returns, so a new scenario needs no change to the page.
- **Interlocks of the station, not of the plant:** no bed can be taken out while no other is in service; the LACT goes back to sales only below AT-2603 HH. Both are choices of this project, to be confirmed by the site procedure.
- **SCN-103:** the fines end 40 min after the upset shows (interface above 60 % or water cut above 20 %), as in the scripted run, or 100 min after the event if good operation keeps it from showing.
- **SCN-106:** the session starts at 04:00 of a January night (SCN-000 weather), with the glycol loop settled at that temperature.
- **Debrief:** SCN-101 as in 9.2. The others: series, historian sample, journal, and the key figures. Table and plot show two runs: **operator acts** (this session, blue) and **no action** (grey dashed), the same event from the same moment with nobody acting, which the debrief runs itself to the same end time (about 3 s per hour of plant time; D-83). The scripted runs are not shown; they stay as test references. SP and OP points are written only where the model has them (`mapping.csv` of section 9.1).
- **Proof:** with no action, SCN-102, 103 and 104 follow the scripted runs up to the first scripted operator action within 1e-4 (`tests/test_exercise_live_scenarios.py`, which also tries every control and its refusals).
- **Videos:** `python tools/make_live_video.py` writes one narrated video per scenario to `out/video/` (not in git): no action first, replay, then the operator's actions with pointer, typing and clicks. Every figure spoken comes from the run; a story that names an alarm the run did not raise stops the tool.
- **Not there:** scoring, alarm acknowledgement, loop faceplates with manual mode, more than one event in a session, a link to a control system.

### 9.4 3D picture of the plant on the station (13 Dec 2026, D-81, D-82)

Each scenario page has a card with its part of the plant in 3D. It is a display of values the model already has; nothing goes back into the model. The points up to the table were written for the steam plant (SCN-101); the table gives the other pictures.

```mermaid
flowchart LR
    L["pf/scene3d.py<br/>layout, pure Python"] --> B["tools/build_scene3d.py<br/>Blender, no window"]
    B --> G["out/scene3d/*.glb<br/>one per picture"]
    P["Plant, last record"] --> S["scene() of the scenario<br/>in /state"]
    G --> W["Page, three.js"]
    S --> W
```

- **Build:** `python tools/build_scene3d.py` (Blender 5.3 here; about 2 seconds, one Blender per picture, all at once), or `python tools/regenerate_all.py --scene3d`. It writes `out/scene3d/<picture>.glb` and fetches three.js 0.170.0 once, each file checked by SHA-256. Neither is in git. The page loads both from this machine only.
- **Without the files** or without WebGL the card is hidden and the page is as in 9.3.
- **Video:** in the video layout the card sits at the bottom of the right column, with the two operator forms side by side and four alarm rows in view. The SCN-101 story points at it three times (tour, after the trip, at light-off); it stops if the header alarm or the firing state it names is not in the run. Edge draws it in software (SwiftShader), so no graphics card is needed.
- **Layout:** schematic, not the site layout (the workbook has no plot plan). One row of OTSGs seen from the steam side, OTSG-1 and pad 1 on the left; separator behind each OTSG; header, pad take-offs and flash drum in front.
- **Sizes:** HP separators 1.22 m by 3.05 m and flash drum 1.31 m by 5.70 m with 1.2 m and 3.0 m of level range, the model's own values (`sep_diameter`, `fd_height` ...). Header NPS 28 by 50 m and pad lines NPS 10 (the first 6 m drawn) are also the model's. OTSG and stack are assumed for the picture (`ASSUMED` in `pf/scene3d.py`).
- **Shown:** 22 items, node name = workbook tag. Grey while normal; OTSG in the colour of its state as on the tile (tripped, purge, firing); an item with an active alarm red and pulsing (PIC-5601 on the header, LIC-5x41 on a separator, LIC-5702 on the drum); XV-5783 red when closed; the liquid in each vessel at its level.
- **Use:** drag turns, wheel zooms, double click goes to an item, a click shows its values and marks the tile of its OTSG. Actions stay on the tile buttons.
- **Checks:** the build compares the file with the layout (every node, every extent within 1 cm) and with the model: liquid drawn at 100 % against the level span, 0.93 t against 0.97 t (separator) and 3.45 t against 3.59 t (drum); by hand 0.785 x 1.2² x 1.2 x 690 = 0.94 t and 0.785 x 1.3² x 3.0 x 887 = 3.5 t. `tests/test_scene3d.py`: tags are workbook tags, no two items overlap, the scene follows a trip, a run with the picture equals a run without it, only `.glb` and `.js` files of `out/scene3d/` are served, and a changed layout is found.

**The other pictures (D-82)**

| Picture | Scenario | Items | Sizes from the model or the workbook | Shown |
|---|---|---|---|---|
| `well` | SCN-102 | Injector, producer, ESP, XV-1384, steam chamber | Chamber head 10.5 m = pool depth 3.0 + head 7.5 (`h_pool0`, `H_minus_h0`); length and depth are not to scale | Liquid pool depth; chamber orange while more than 2 % of the steam takes the short path; pump and XV-1384 red after SIF-1384 |
| `oil` | SCN-103, 104 | FWKO and treater A and B, LACT, XV-2604, T-2701 | FWKO 142 m³ (20 min residence), treater 54 m³ (25 min), tank 1,500 m³ | Water in each FWKO up to the interface LIC-2202; LACT and divert valve red when diverted |
| `soft` | SCN-105 | Four WAC beds with their service flow, PK-4402 | Resin 14.8 m³ per bed | Used share of the resin, growing from the inlet side down; bed state as on the tile; beds A and B are marked "not in the model" |
| `glycol` | SCN-106 | EA-6503A to F, E-6504, pumps, V-6501, supply, return, ambient | Drum 40 m³ | Fans stopped, frozen or bypassed; heater amber when off; temperatures |

- **Colours** are those of the tiles plus the alarm list: a tag with an active alarm makes its item red (`ALARM_ITEM`).
- **Level in a lying vessel or in the chamber:** the page cuts the full shape at the level; a standing vessel is scaled.
- **No instrument exists** for the pool depth, the short circuit or the used share of the resin. The picture shows model values to explain what happens; for an examination without this help, leave out the model files.
- **Model limit:** after an ESP trip the pool fills from 3 m to its 10.5 m within minutes. The effective pool area (about 0.17 m²) is a tuning value for the response time, so this speed is not that of a real well. The video says so.
- **Checks:** every size above within 2 % of the model or workbook and of the hand figure (FWKO 427 m³/h x 20 min = 142 m³; treater 129 x 25 min = 54 m³; bed 5,700 / 24 / 16 = 14.8 m³; tank 0.785 x 13² x 11.3 = 1,500 m³); water drawn in the FWKO at 100 % 135 m³ against the span of 140 m³. Each picture is tested through its event and its operator actions, and against the same run without a picture.
- **Videos:** each story points at the picture three times and stops if a colour it names is not in the run. `make_live_video.py` renders the scenarios at the same time, one process each, up to the number of physical cores.

## 10. Limitations and known issues

| ID | Issue | Effect |
|---|---|---|
| L1 | Many dynamic values are estimates (`docs/ASSUMPTIONS_REVIEW.md`: 17 of 71 steam, 11 of 29 well, 11 of 23 oil, 17 of 26 water parameters are assumed) | Alarm timing is plausible, not validated against the plant |
| L2 | **Resolved 12 Dec 2026 (D-64):** the OTSG coil stores water. Still left out: heat coming back from the furnace lining and heat stored in the tube steel (F-25) | With a fibre lining the header minimum would be about 90 kPa higher, with dense brick about 330 |
| L3 | Overflow relief, level-valve cut-off and separator check valve are modelling devices, not workbook data (D-7, D-8) | Decide what the plant does with a tripped OTSG's cooling water |
| L4 | Well pair is lumped, not a reservoir model; SIF-1384 trip depends on the assumed wellbore latent-heat credit (D-17) | SCN-102 timing is sensitive to it |
| L5 | SCN-106: a flowing glycol bank cannot freeze at −42 °C (wall stays about +25 °C). Needs the cooler flow split or a low-flow bundle model | 0 of 7 alarms |
| L6 | SCN-103: the interface alarm needs the rag layer to exceed the level controller's authority; no data on probe type or water valve capacity | LIC-2202A H missed |
| L7 | TI-1354 normal (227 °C) is 2 °C above the fluid and looks like a placeholder | TI-1354 H missed by 3.8 % |
| L8 | WAC beds are not coupled to the water loop; SCN-105 and SCN-106 are not run on the coupled plant | — |
| L9 | Oil treating uses settling rules, not the emulsion surrogate of the plan | No DWSIM flash behind the emulsion side |
| L10 | Compiled functions need gcc; without it the interpreter runs about 4 times slower (same results) | Speed only |
| L11 | **Resolved 11 Dec 2026 (audit step 2).** The well pair, oil treating and water gate scripts returned exit code 0 even when they reported FAIL | Now fixed by `pf/gates.py` and `pf/known_findings.py` (section 8.4) |
| L12 | **Resolved 11 Dec 2026 (audit step 3).** 20 plant-level parameters (`plant.PARAMS`: 5 assumed, 3 derived, 12 stated) were in no workbook sheet and not in `docs/ASSUMPTIONS_REVIEW.md`; now in INP_Dyn_Plant and the register | Pad response lag, produced-water cut and emulsion line assumptions are not reviewable in the register (audit V5) |

| L13 | The separator level trips (SIF-5x86: LT-5x86 at 90 and 10 %) and the flash drum trip (SIF-5781: LT-5781 at 90 %, closes XV-5783) are modelled since D-64. The relight needs a start-up override of SIF-5x86 that the workbook does not have; override rules, 30 min and 10 t/h cooling flow are assumed (F-24) | Separator 3 is empty for about 30 min after the relight. Restart is not ready for training until the site procedure confirms it |
| L14 | The LACT divert in SCN-104 is a flag; no oil goes to the off-spec tank | Alarm timing only |
| L15 | OP in the 120-day historian is calculated from PV, not simulated; 86 further points that repeat or add up to model values now come from the model (D-69). Still scripted, with the source's own timing: burner fuel pressure, air flow, fan and stack temperature of the OTSGs, the flows after disposal tank T-4701, WAC and after-filter flows | Use the exercise sample (section 9.1) where commands matter (F-21) |

## 11. Open items

0. Closed 12 Dec 2026: the 120-day historian was run again with the present model (D-66, D-68).

1. Owner's typical values: CPF-to-pad distance, FWKO and treater dimensions, FWKO interface instrument and water valve capacity, glycol cooler flow split (plan question 5).
2. TI-1354 normal and alarm limits (L7).
3. Data ownership before any result leaves this machine (plan question 7). No git remote yet.
4. Phase 7: owner review of the comparison and the change list (section 12.1); the full run, the steady-state start of every scenario (D-53) and the H4 / H5 triage (F-18, F-19) are done.
5. Cleanup in the order of `docs/QA_AUDIT_2026-12-11.md` section 3.

---

## 12. What is ahead

Status at 11 Dec 2026. Green is built and gated, amber is built but not yet accepted, blue is the next work, dashed is later and not in the plan's scope.

```mermaid
flowchart LR
    classDef done fill:#d8f0d8,stroke:#2e7d32,color:#000
    classDef wip fill:#fff3cd,stroke:#b58900,color:#000
    classDef next fill:#e3f0fb,stroke:#1565c0,color:#000
    classDef later fill:#eeeeee,stroke:#777777,stroke-dasharray: 4 3,color:#000
    P0["Phase 0<br/>baseline"]:::done --> P1["Phase 1<br/>steam properties"]:::done --> P2["Phase 2<br/>steam section<br/>SCN-101"]:::done --> P3["Phase 3<br/>well pair<br/>SCN-102"]:::done --> P4["Phase 4<br/>oil treating<br/>SCN-103, 104"]:::done --> P5["Phase 5<br/>water, utilities<br/>SCN-105, 106"]:::done --> P6["Phase 6<br/>coupled plant"]:::done
    P6 --> P7["Phase 7<br/>historian, comparison,<br/>change list"]:::wip
    P7 --> N1["120-day run<br/>(done 12 Dec)"]:::done
    N1 --> N2["Every scenario from IC-NORMAL (D-53),<br/>H4, H5 triaged (F-18, F-19)"]:::done
    N2 --> N3["Comparison report,<br/>delivery acceptance"]:::next
    P6 --> N4["Cleanup in audit order<br/>(QA_AUDIT section 3)"]:::next
    N3 --> L1["Six pads in detail"]:::later
    N3 --> L2["Start-up and shutdown"]:::later
    N3 --> L3["Relief and flare"]:::later
    N3 --> L4["Operator training use"]:::later
    N3 --> L5["OPC UA"]:::later
```

### 12.1 Phase 7 (in progress)

| Item | State | What is left |
|---|---|---|
| Run the whole plant for 120 days with the eight scenario placements (`pf/run_historian.py`) | Done: full 120-day run repeated on 12 Dec 2026 (D-68), 56.2 min wall on one core; 11.8 min in nine parallel pieces cut at the IC-NORMAL loads, identical output (D-70); 4.1 min with a 5 s step on quiet days (D-71), the field-rate drift restored (D-72) and every thread used; resumable with `--resume` (audit step 4) | None |
| Build the historian in the source form (`pf/build_historian.py`) | Built; 219 computed loops, 391 computed points (D-69), the other points copied from the scripted base so the total stays 1,789 | Done from the full run (48 s) |
| Gate (`pf/test_phase7.py`, H1 to H7, format, Q1) | PASS with known findings on the full run (D-68): format, hash, Q1, H3, H6, H7 pass; 10 checks fail only on known findings F-7, F-10, F-13, F-18, F-19, F-23 | None |
| Scripted against computed (`pf/compare_scripted.py`) | Done: `out/COMPARISON.md`, 6 scenarios, figures in `out/comparison/` | Owner review |
| Change list for the source workbook (`tools/change_list.py`) | Built: `out/SOURCE_CHANGE_LIST.md` and `.xlsx`, 94 changes in 17 groups | Owner review |
| OPC UA | Not built, optional in the plan | Decision by the owner |
| Gate of the plan: the source project's delivery and question checks accept the historian | Re-implemented here (this project may not write in the source). Not yet passing in full | Closes with the three items above |

### 12.2 Cleanup before further modelling

The audit `docs/QA_AUDIT_2026-12-11.md` lists the findings and the order of work. In short: commit and tag the baseline, make every gate return a true exit code with one known-findings list, check that the workbook and the code agree on parameters, add the 20 plant-level parameters to the master, make the historian run resumable, then pin the environment and remove duplicated helpers. Each step is accepted by comparing output hashes with the baseline.

### 12.3 Modelling gaps that need owner input

| Gap | Finding | Needed to close | Effect now |
|---|---|---|---|
| TI-1354 normal value looks like a placeholder | F-7, L7 | Real normal and alarm limits | SCN-102 misses TI-1354 H by 3.8 % of scale |
| FWKO interface probe and water valve capacity | F-10, L6 | Instrument type, valve size | SCN-103 misses LIC-2202A H |
| Glycol cooler flow split and bundle valves | F-13, L5 | Data, then a single-bundle model with unequal flow | SCN-106: 0 of 7 alarms |
| Cooling and restart of a tripped OTSG | L2, L3, L13, F-24, F-25 | Vendor manual: cooling flow and time, lining type; site start-up procedure: separator level override | 30 min, 10 t/h and the override are assumed; restart on HOLD for training |
| Flash drum and blowdown cooler capacity during a trip | D-58 | Rating for about 258 t/h in, against 185 t/h | Coolers downstream are not modelled |
| Typical CPF-to-pad distance, vessel dimensions | Plan question 5 | Owner's typical values | Alarm timing is plausible, not validated (L1) |
| Data ownership | Plan question 7 | Owner's confirmation | No result leaves this machine; no git remote |

### 12.4 Later, outside the current plan

| Item | Depends on | Size |
|---|---|---|
| Couple the WAC beds into the water loop and run SCN-105 and SCN-106 on the coupled plant (L8) | Phase 7 done | Small |
| Emulsion property surrogate in place of the settling rules (L9) | DWSIM flashes of the emulsion, owner data on fines | Large |
| All six pads in well-pair detail | Run time of 54 pairs, to be measured | Medium |
| Start-up and shutdown from cold | Cold-start data and a start-up model for the OTSG coils | Large |
| Relief and flare loads | Relief valve sizing data | Medium |
| Operator-training use (faceplates, malfunction library) | All six scenarios have an operator station (section 9.3). Still needed: loop faceplates with manual mode, scoring, more malfunctions | Large |
| OPC UA server | Owner decision | Medium |

### 12.5 Revision history

| Rev | Date | Change |
|---|---|---|
| A | 11 Dec 2026 | As built, end of Phase 6 |
| J | 13 Dec 2026 | Sections 9.2 and 9.3: the debrief compares with "no action" in place of the scripted run (D-83) |
| I | 13 Dec 2026 | Section 9.4: 3D pictures for SCN-102 to SCN-106 and in their videos; videos and 3D models built in parallel (D-82) |
| H | 13 Dec 2026 | Added section 9.4: 3D picture of the steam plant on the SCN-101 page and in its video, built with Blender (D-81) |
| G | 13 Dec 2026 | Added section 9.3: operator station for SCN-101 to SCN-106 (D-80) |
| F | 12 Dec 2026 | 86 scripted loops now from the model (D-69); 120-day run in nine parallel pieces (D-70), 5 s step on quiet days (D-71), field-rate drift restored as a calendar function (D-72): section 3.8 table, F2, F5, 4.2, 7, 8.3, 9, 12.1. Removed the outdated statement that the glycol supply dips after a load. Interactive exercise, section 9.2 (D-73) |
| E | 12 Dec 2026 | Coil water storage, cooling flow step-down, level trips and start-up override (D-64, D-65); L2 and L13 rewritten; 120-day run repeated; glycol settled at the weather of the date at each load (D-68) |
| D | 12 Dec 2026 | Added section 9.1 (SCN-101 exercise), limitations L13 to L15; LIC-5702 at 2 min (D-61); F-14 closed |
| C | 11 Dec 2026 | Added section 3.0 (how DWSIM and pf work together, with sequence diagram); corrected the DWSIM paragraph in section 3 to say the run reads the exported JSON, not the DWSIM engine |
| B | 11 Dec 2026 | Added sections 3.1 to 3.8 (diagrams), Phase 7 status, section 12 (what is ahead). Corrected the step order in 8.2 (the steam section runs last) and the statement on gate exit codes in 8.4. Added limitations L11 and L12 |
