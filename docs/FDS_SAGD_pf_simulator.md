# Functional Design Specification, as built
## Blue Star SAGD facility: pressure-flow dynamic simulator

| | |
|---|---|
| Document | FDS-SAGD-001, revision A (as built, end of Phase 6) |
| Date | 11 Dec 2026 |
| Status | Proof of concept. Describes what the code does today, not what a final product should do. |
| Code | `pf/` and `models/` (Python 3.14, CasADi 3.8.2), master data in `register/`, flowsheets in `cases/flowsheets/`, results in `out/` |
| Companion documents | `SAGD_DYNAMIC_PLAN.md` (plan and phase gates), `out/decision_log.md` (decisions D-n and findings F-n), `docs/ASSUMPTIONS_REVIEW.md` (assumptions register), `out/HANDCHECK.md` (hand checks) |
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
- Hand-check workbook for every stage.

**Not in scope (not built):**
- The emulsion property surrogate of plan section 3.2. Oil treating uses settling rules anchored on the workbook, not DWSIM flashes.
- Inlet separator, diluent system, slop tank and vapour recovery dynamics; fuel gas system.
- Relief and flare loads; start-up and shutdown from cold.
- All six pads in well-pair detail.
- OPC UA. No code refers to OPC.

## 2. References

| Ref | Document | Use |
|---|---|---|
| R1 | `register/SAGD_DYN_Master.xlsx` | The project's master workbook. Tags, normals, alarm limits (INP_Instruments), alarm rules (INP_Alarm_Rules), scenarios, response patterns. Dynamic data in INP_Dyn_Steam, INP_Dyn_Well, INP_Dyn_Oil, INP_Dyn_Water; every change to an original row in DYN_Change_Log (77 entries) with a "Dyn change" column on the sheet |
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
| — | `tools/update_master.py` | Writes the dynamic data and the change log into R1 | R1 |
| — | `tools/regenerate_all.py` | Rebuilds every output and reruns every check (section 8.4) | all of `out/` |

**DWSIM's role.** DWSIM 10.3 supplies the steady state that every section starts from (R3) and is the reference for the design-state tests. The time loop never calls DWSIM. Steam properties are computed directly from IF97 (no surrogate error); DWSIM's own dynamic mode is not used.

## 4. Process simulated

### 4.1 Steam section (42 unknowns)

| Item | As built |
|---|---|
| BFW supply | HP BFW header as an algebraic unknown on a pump curve: held at 12,500 kPag (PIC-4518, variable speed) up to the five-pump capacity of 800 t/h, then falling to a shut-off head of 1.15 × rated (D-39) |
| OTSG coil, each of five | NPS 4 Sch 160 (87.3 mm ID), 4 passes, 28.9 m³, from R4. Flow-through tube with a first-order enthalpy lag; hold-up 14,960 kg, time constant 352 s (D-6, D-28). Firing heat as a lagged state (τ 20 s). Design: 152.8 t/h BFW per OTSG, 78 % quality at 10,000 kPag |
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
| F2 | Steam section solution | Implicit Euler, dt = 1 s always (D-5). Newton on all 42 unknowns at once, tolerance 1e-8 (scaled residual), at most 30 iterations, line search halving to 1e-3. A failed step is retried as two half steps, down to 1/256 s | all steam tests |
| F3 | Steam unknowns | Per OTSG: tube flow, tube enthalpy, firing heat, separator pressure, separator liquid mass (5 × 5). Flash drum P and liquid mass. Header P and h. Six pipelines P and h. BFW header P. 42 in all | — |
| F4 | Steam properties | IF97 regions 1 and 2 in pressure and enthalpy; unrolled Newton on the forward equations; liquid, two-phase and vapour blended by a quintic smoothstep over ±0.5 kJ/kg at each saturation line (D-3, D-4). Exact derivatives from CasADi | `test_steam_props.md` |
| F5 | Other sections | Explicit Euler, dt = 1 s; every time constant is 5 s or longer | section tests |
| F6 | Mass conservation | Steam section closes to 6.7e-14 over a 20 min trip run (coil hold-up change is outside the balance by design, D-6) | conservation test |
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
| LIC-5702 flash drum | drum level | LV-5702 disposal | 50 % | lambda 300 s |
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

OTSG states RUNNING → TRIPPED → PURGE → FIRING → RUNNING. On a trip the fuel goes to zero and the pass flow drops to the cooling flow (26 / 38.2 t/h, workbook CE-H5-001). On light-off the BFW demand and fuel ramp back over 30 min. Operator pad steam cuts ramp the pad set-points.

Scenario events (`docs/ASSUMPTIONS_REVIEW.md` lists which are stated by the workbook and which are assumed):

| Scenario | Initiating event as modelled |
|---|---|
| SCN-000 | Ambient TI-6001 −24 °C ± 7 °C sine over one day; field rate Ornstein-Uhlenbeck drift 1 %, 720 min, fixed random seed |
| SCN-101 | Flame loss on OTSG-3; operator pad steam cut and relight as the workbook |
| SCN-102 | Steam short circuit at WP-1304 to 35 % of injected steam over 40 min (assumed); operator speed cut, steam cut, restart, alarm-anchored |
| SCN-103 | FWKO A fines factor 0.7 over 40 min (assumed); operator demulsifier and temperature, alarm-anchored |
| SCN-104 | Treater B grid to 6 kV (workbook step 1); divert on LACT HH; reset at 90 min |
| SCN-105 | WAC bed C usable capacity to 62 % over 60 min (assumed) |
| SCN-106 | Ambient 0 to −42 °C over 90 min (assumed). Parked, see L5 |

## 7. Interfaces

| Interface | As built |
|---|---|
| Python API | `SteamSim().run(t_end, events=[(t, fn)])`; `CoupledPlant(ambient=fn, drift=True).run(t_end, events, every)`; `.rows` or `.table()` for the series; `kpis()` for SOR, bitumen, steam, recycle, make-up per steam |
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

### 8.2 One coupled step (dt = 1 s)

1. Steam: controllers from the last measurements; valve lags; Newton on the 42 unknowns (`F`, `J`, `numpy.linalg.solve`); measurements (`out_fn`).
2. Field: each Pad 3 well pair gets its steam supply ratio; lumped pads follow their injection.
3. Oil: emulsion from the field after the transport delay, split equally to trains A and B.
4. Water: produced water from oil treating; BFW, LP condensate and blowdown recycle from steam.
5. Glycol loads from dilbit and produced-water flows; ambient from the scenario.
6. Record a row every `every` seconds.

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
- Results do not change: the SCN-000 drift has a fixed random seed, and the parallel outputs were compared with the serial ones row by row (difference 0).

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

`python tools/regenerate_all.py` rebuilds every git-ignored output (`out/*.csv`, `build/`) and reruns every gate, scenario and hand check. Exit code 0 only if every step returns 0. Gate scripts that report FAIL for a known finding (F-7, F-10, F-13) list it and still return 0; any new failure fails the rebuild.

## 9. Verification status (rebuild of 11 Dec 2026, compiled, parallel)

**Gate tests**

| Test | Result | Notes |
|---|---|---|
| Steam properties | PASS | Density to 1e-13 outside the blend bands, within 0.8 % inside; T within 0.015 K; derivatives within 2.6e-4 of `iapws` |
| Steam section | PASS 7/7 | Design state against DWSIM (header 308.02 °C, quality 99.33 %, pad line 97.1 % against 98 %); hold 2 h (header drift 0.9 kPa); mass conservation 6.7e-14; line-pack step 3.7 against 3.3 kPa/s by hand; speed; compiled = interpreted; 61 parameters, 13 assumed |
| Well pair | 4/5 | Pad 3 holds at INP_Wells rates; small-signal θ 316 s, τ 870 s (workbook 300 / 900). SCN-102 misses TI-1354 H (F-7) |
| Oil treating | 5/6 | Hold; SCN-104 4 of 4; both scenarios end at baseline. SCN-103 misses LIC-2202A H (F-10) |
| Water and utilities | 4/5 | Glycol hold; SCN-105 1 of 1. SCN-106 0 of 7 (F-13, parked) |
| Phase 6 coupled plant | PASS with known findings | KPIs within 0.04 % of the workbook; 6 h hold; SCN-000 3 days with no alarms; SCN-101 8 of 8; SCN-104 4 of 4; SCN-102 and 103 with the known misses only |

**Scenario alarms**

| Scenario | Expected alarms found | Notes |
|---|---|---|
| SCN-101 OTSG-3 trip | 8 of 8 | Extras: PI-5137, 5237, 5437, 5537 L (shared header); LIC-5341 L and LIC-5702 L at relight (separator and drum briefly run dry as the coil water flashes) |
| SCN-102 steam breakthrough | 4 of 5 | TI-1354 H missed by 3.8 % of scale (F-7) |
| SCN-103 FWKO interface | 1 of 2 | LIC-2202A H missed (F-10); extra AI-2308A H (treater A knock-on) |
| SCN-104 treater grid trip | 4 of 4 | |
| SCN-105 WAC breakthrough | 1 of 1 | |
| SCN-106 glycol freeze | 0 of 7 | Parked (F-13) |

**Hand checks** (`out/HANDCHECK.md`): 49 OK, 1 CHECK, 0 FAIL. The CHECK is C-204 (header fall in the first 60 s of SCN-101: 115 kPa in the model against 59 kPa by a lumped hand method, F-14). Hand checks found four real errors during the build (F-8, F-11, C-204 method, C-604 missing lag).

## 10. Limitations and known issues

| ID | Issue | Effect |
|---|---|---|
| L1 | Many dynamic values are estimates (`docs/ASSUMPTIONS_REVIEW.md`: 13 of 61 steam, 11 of 29 well, 11 of 23 oil, 17 of 26 water parameters are assumed) | Alarm timing is plausible, not validated against the plant |
| L2 | OTSG coil is flow-through; its hold-up change (up to 15 t in a quench) is outside the mass balance (D-6) | Output as `M_tube*_kg` |
| L3 | Overflow relief, level-valve cut-off and separator check valve are modelling devices, not workbook data (D-7, D-8) | Decide what the plant does with a tripped OTSG's cooling water |
| L4 | Well pair is lumped, not a reservoir model; SIF-1384 trip depends on the assumed wellbore latent-heat credit (D-17) | SCN-102 timing is sensitive to it |
| L5 | SCN-106: a flowing glycol bank cannot freeze at −42 °C (wall stays about +25 °C). Needs the cooler flow split or a low-flow bundle model | 0 of 7 alarms |
| L6 | SCN-103: the interface alarm needs the rag layer to exceed the level controller's authority; no data on probe type or water valve capacity | LIC-2202A H missed |
| L7 | TI-1354 normal (227 °C) is 2 °C above the fluid and looks like a placeholder | TI-1354 H missed by 3.8 % |
| L8 | WAC beds are not coupled to the water loop; SCN-105 and SCN-106 are not run on the coupled plant | — |
| L9 | Oil treating uses settling rules, not the emulsion surrogate of the plan | No DWSIM flash behind the emulsion side |
| L10 | Compiled functions need gcc; without it the interpreter runs about 4 times slower (same results) | Speed only |

## 11. Open items

1. Owner's typical values: CPF-to-pad distance, FWKO and treater dimensions, FWKO interface instrument and water valve capacity, glycol cooler flow split (plan question 5).
2. TI-1354 normal and alarm limits (L7).
3. Data ownership before any result leaves this machine (plan question 7). No git remote yet.
4. Phase 7: historian for the whole plant, comparison of scripted and computed series, change list for the source workbook.
