# Decision log and findings

Written by Claude during an unattended session on 2026-12-10, at the owner's instruction to "take your
own decisions". Each decision is reversible; the owner should review the ones marked REVIEW.

## Decisions

| ID | Decision | Why | Review |
|---|---|---|---|
| D-1 | Keep project-owned copies of the workbook (`register/SAGD_DYN_Master.xlsx`) and DWSIM flowsheets (`cases/flowsheets/`), plus an untouched snapshot for diffs | Owner said to rename and keep them | |
| D-2 | **Superseded 2026-12-11** (owner allowed changes to the master with a change column). `tools/update_master.py` now writes `INP_Dyn_Steam`, `INP_Dyn_Well` and `DYN_Change_Log` into the master and adds a 'Dyn change' column to any original sheet it changes. Round trip checked: no charts, tables, macros or validation in the workbook; 33 formula cells lose cached values until Excel recalculates (README, REF_Design_Basis, INP_Wells total row, OUT_Power_Load). Backups in `register/backup/` (git-ignored since 2026-12-11; git history is the record) | |
| D-3 | IF97 properties built by unrolled Newton on the forward equations (4 steps), not the backward equations | Needs no extra coefficient tables; tested to 1e-13 outside the blend bands | |
| D-4 | Blend band +-0.5 kJ/kg at each saturation line (was 2) | Density changes about 2 % over 2 kJ/kg just inside the dome at 10 MPa; 0.5 keeps the in-band error under 1 % | |
| D-5 | Steam section runs at 1 s steps always | Header pressure loop tau is 120 s; coarser steps would distort sampled controllers (plan 3.5) | |
| D-6 | OTSG tube is flow-through with a first-order enthalpy lag (design hold-up 1.8 t), not a closed mixed node | A mixed closed node drew 90 kg/s back out of the separator on quench, then a free-pressure version collapsed to 1.8 MPa. Cost: tube hold-up change (up to 22 t during a quench) is outside the mass balance. It is output as `M_tube*_kg` | REVIEW |
| D-7 | **Reversed 2026-12-11.** Separator steam outlet now has a check valve (`sep_outlet_check = 1`). Earlier: reverse flow allowed | After D-10 was corrected, reverse flow let the header lose ~12 kg/s of steam into the tripped OTSG and collapse to 5.9 MPa, which is not credible | REVIEW |
| D-8 | (still in force) Separator overflow to the flash drum above 100 % level (20 s lag) and level-valve cut-off when empty | Without them the separator flooded past its own volume or went to negative mass. Neither is in the workbook | REVIEW |
| D-9 | Level valve LV-5x41 sized to pass the full BFW flow when open (22 % open at design) | Workbook note on LIC-5141 etc. | |
| D-10 | BFW header fixed at 12,500 kPag. **Corrected 2026-12-11:** pad back pressure is the injector wellhead pressure PI-1334, 3,155 kPag (stated), not the 8,500 kPag first assumed | Found when reading the well loops for Phase 3. Effect on SCN-101 before the correction: header min 8755 kPag; after (with D-7 and D-13 also changed): 7544 kPag | REVIEW (BFW pump curve) |
| D-11 | **Replaced by D-30 (2026-12-11).** Was 636 m3 from 6 x 1.5 km x NPS 12 | | |
| D-12 | Controllers tuned on hold and step tests only. One change: quality trim gain 0.4 to 0.004 (units error: loop gain was 52, now 0.5) | Plan section 5 rule 1 | |
| D-13 | `BFW max = 1.12 x design` (was 1.10) | At 1.10 four OTSGs match the 88 % pad cut exactly, so with flow-controlled pads the header had no surplus and never recovered. 112 % is within the typical 110 to 115 % turn-up | REVIEW |
| D-14 | Alarm tolerance: a limit missed by under about 2 % of scale counts as met (owner instruction 2026-12-11) | | | |

## Findings (physics disagrees with, or goes beyond, the workbook)

| ID | Finding |
|---|---|
| F-1 | SCN-101: all 8 expected alarms occur, in order: BS-5388 LL and AIC-5332 H (5 s), FIC-5321 L (10 s), AIC-5320 L (20 s), PI-5337 L (55 s), LIC-5341 H (120 s), PIC-5601 L (160 s), LIC-5702 H (365 s). Run ends at baseline. Header pressure minimum 8755 kPag (workbook script: 8800) |
| F-2 | **Updated 2026-12-11:** with D-7, D-10, D-13 changed and the 2 % tolerance (D-14), SCN-101 has all 8 expected alarms (LIC-5702 H peaks at 73.8 % against 75 %) and 4 extras: PI-5137, 5237, 5437, 5537 L, the other OTSG outlets falling with the shared header. Header minimum 7544 kPag (workbook script 8800), recovered in about 90 min. Earlier text: SCN-101 was **not a clean pass**: 7 extra alarms occur. PI-5137, 5237, 5437, 5537 L at 220 s (the other four OTSG outlets fall with the header, as they share it); PIC-5601 H at 7715 s (3.7 kPa over 9900 on recovery); LIC-5341 L (30.0 %) and LIC-5702 L (24.9 %) at relight, both borderline. The first four look physical and the workbook list probably should include them. The last three are controller tuning and need a step-test tuning pass |
| F-3 | After the trip the cold cooling water condenses about 12 kg/s of header steam in the tripped separator. With the level valve at full open the separator reaches 100 % level and the overflow relief carries about 1.7 kg/s for the rest of the 90-minute outage. In the plant this is a flood risk the workbook does not mention |
| F-4 | The workbook's scripted OTSG-3 outlet temperature (312 to 230 C over 20 min) is slower than the model (about 208 C at 3 min, 176 C by 10 min). The model has no tube metal heat store beyond a 20 s lag |
| F-5 | Speed: 0.81 ms per 1 s step for 29 states, dense Jacobian |

## Phase 3 decisions and findings (2026-12-11)

| ID | Decision or finding |
|---|---|
| D-15 | Well pair is a transparent lumped model, not a reservoir model (plan 3.4). Lags from INP_Response_Paths (theta 300 s, tau 900 s subcool; 120 / 600 s field temperatures). Delay 50 s and lags 600 / 450 s chosen so the fitted small-signal response is theta 316 s, tau 870 s (REVIEW: chosen to the workbook's own pattern, as the plan allows) |
| D-16 | SCN-102 initiating event: steam short circuit growing to 35 % of injected steam over 40 min (assumed, REVIEW). Smallest tested size that trips SIF-1384; at 10 to 20 % the TDIC cascade rides the event out; 30 % peaks at 224 C against 225 C |
| D-17 | Wellbore heat retention exp(-UA/C), C includes latent heat credited over 10 K (assumed, REVIEW). At 20 K the trip is not reached even with a 50 % short circuit. The HH trip depends on this poorly known two-phase wellbore behaviour |
| D-18 | Short-circuit channel seals when injection is cut (tau 20 min) and heals slowly otherwise (tau 2 h), both assumed. Without healing the speed never returns to 47 Hz |
| F-7 | SCN-102: 4 of 5 expected alarms occur (TDIC-1364 L at 10 min, II-1374 L at 12 min, TT-1394 HH and SIC-1374 L at 32 min). TI-1354 H (250 C) is missed: peak 238 C, 3.8 % of scale, outside the 2 % tolerance. Steady-state physics gives only about 245 C and the SIF trips the ESP before the winding heats up. The workbook's normal winding temperature (227 C) is only 2 C above the fluid, which looks like a placeholder. Not changed; owner to decide whether TI-1354 normal and alarm limits should be revised |
| F-8 | A hand check (C-304) exposed a bug in my own test harness (channel healing was active while measuring the breakthrough threshold). Fixed. The hand-check sheet is doing its job |

## Phase 4 decisions and findings (2026-12-11)

| ID | Decision or finding |
|---|---|
| D-19 | Oil treating is modelled per train as FWKO + treater (A and B separate) plus a blend to the LACT; the inlet separator, diluent system, slop tank dynamics and VRU are NOT modelled. Separation by settling: water left in oil = exp(-xi), xi anchored on the workbook's own rules (10 vol % FWKO oil water, 0.3 vol % treated BS&W) and scaled by Stokes (viscosity, droplet size, density difference) |
| D-20 | Vessel volumes from typical residence times (FWKO 20 min, treater 25 min), assumed. FWKO volume 142 m3 agrees with the workbook's 140 interface hold-up |
| D-21 | SCN-103 initiating event: fines factor 0.7 over 40 min (assumed, REVIEW), washing out from +40 min as the workbook's own AI-2207A script recovers. SCN-104 initiating event: grid to 6 kV (workbook step 1) |
| D-22 | Treater field constant c = 0.63 is calibrated so a 6 kV grid gives 1.0 % BS&W, the workbook's own SCN-104 end value (anchor, not independent; stated in hand check C-406) |
| D-23 | LACT BS&W = treater blend delayed 30 min with a 20 min lag (INP_Response_Paths, stated) |
| F-9 | SCN-104: 4 of 4 expected alarms, no extras. AT-2603 HH at 73 min against the operator's divert at 75 min in the workbook |
| F-10 | SCN-103: AI-2207A H occurs (peak 20.9 %, limit 20); **LIC-2202A H does not** (peak 45.7 against 60, 14 % of scale): the level controller drains free water to hold the interface while the rag layer grows, with 30 % of span available before the drain cuts off. Extra: AI-2308A H at 66 min (treater A BS&W rises to 0.55 % with the FWKO carry-over; physical knock-on the workbook does not list). The interface alarm would need the rag to exceed the controller's authority; the workbook gives no data on valve capacity or probe type |
| F-11 | A hand check (C-404) exposed a sign error in my model (temperature slowed separation). Fixed; hand checks are doing their job. The tolerance was tightened so a near miss cannot hide |

## Phase 5 decisions and findings (2026-12-11)

| ID | Decision or finding |
|---|---|
| D-24 | WAC beds: loading-fraction model with a sigmoid breakthrough (width 4 % of capacity). Bed volume (14.8 m3 at 16 BV/h), resin capacity (3.5 eq/L) and hardness in (8 mg/L) are hand-sized, assumed. Service run comes out at 57 days, consistent with 'resin exhausts over days'. Initiating event: usable capacity falls to 62 % over 60 min (fouling), assumed, REVIEW |
| D-25 | Glycol loop: epsilon-NTU air cooler calibrated on 40/75 C at 0 C ambient; 900 m3/h x 1050 kg/m3 x 3.6 kJ/kg/K x 35 K = 33.1 MW (hand check C-503). Process users lose duty as flow^0.6; outlet temperatures carried as deviations from the workbook's normals because the workbook's lumped duties do not close (dilbit 11.8 MW + water 20.7 MW + 0.5 MW fuel gas heater = 33.1 MW, but the stream data imply 28.6 MW for the water cooler) |
| D-26 | Trim heater E-6504 is a 10 % slipstream, off at the design state, switched on by the operator. Bypass isolates the frozen bank section and leaves 80 % of the cooler capacity. Freeze point -14 C (low-concentration glycol), freeze and thaw rates and the blockage exponent are assumed |
| F-12 | SCN-105: expected alarm AT-4410C H occurs at 15 min (0.53 mg/L against 0.5), no extras, ends at baseline |
| F-13 | **SCN-106: none of the 7 expected alarms occur; not a pass.** At -42 C ambient with fans at the louvre minimum, supply temperature settles at 34 C (hand check 36 C), above the 30 C low alarm. The tube wall stays about +25 C, far above the freeze point, so a flowing bank cannot freeze. Freezing needs a low-flow bundle (maldistribution, a part-closed inlet valve), and one frozen bundle of six cannot cut total circulation by 45 % as the workbook's chain requires. A single-bundle model with unequal flow, or workbook data on the actual flow split and bundle valves, is needed. Not forced |

## OTSG coil and pad pressure, fixed from the literature (2026-12-11, owner approved)

| ID | Decision or finding |
|---|---|
| D-27 | Pad back pressure 3,155 kPag (PI-1334) **confirmed**: Alberta SAGD injection pressures 1,800 to 4,000 kPag (Christina Lake), 3,500 to 4,500 kPa (Surmont), MOPs 4,040 to 5,500 kPag; workbook design basis gives reservoir operating pressure 3,000 kPag and MOP 3,800 kPag. Steam line pressure drop CPF to pad is still not modelled |
| D-28 | OTSG coil **replaced (D-6 revised)**: geometry from the TIW Western OH-280-4-4P-2400-MG datasheet (rev 3, 2016), a SAGD OTSG of 81.9 MW with 4 flow circuits: NPS 4 Sch 160 SA-335-P22 (114.3 mm OD, 13.49 mm wall, 87.3 mm ID); radiant 96 tubes x 23.01 m, economizer 520 tubes x 5.03 m; about 1,200 m per pass, 28.9 m3. Hold-up 16.0 t (economizer liquid 870 kg/m3, radiant mean wet-steam density 179 kg/m3 from 1/rho linear in quality), coil time constant 377 s (was 1.8 t and 41 s). Mass flux 1,770 kg/m2/s per pass. The owner's 6 inch ID would give about 580 kg/m2/s, low for horizontal boiling at 78 % quality; not used |
| D-29 | Quality trim retuned by lambda rule for the new coil lag, on a +1 point set-point step: Kc 0.009 per %, Ti 380 s (was 0.004, 120 s). No overshoot on the step; removes the AIC-5320 H alarm at relight in SCN-101 |
| F-4 | **Resolved by D-28.** OTSG-3 outlet temperature 20 min after the trip is now 220 C (workbook 230 C; was 176 C); OTSG-3 steam fades over about 10 min (workbook 15 min) |
| F-2 | **Updated after D-28 and D-29:** SCN-101 has 7 of 8 expected alarms. LIC-5702 H is missed: flash drum level peaks at 69.0 % against 75 % (6 % of scale), because the slower trip spreads the blowdown surge. Header minimum 8,219 kPag (workbook 8,800; was 7,544). Extras: PI-5137, 5237, 5437, 5537 L (other OTSGs share the header), and at relight LIC-5341 L (27 %) and LIC-5702 L (22 %), about 3 % of scale below their limits: as OTSG-3 starts steaming its coil water turns to steam and less liquid reaches the separator |

## Steam pipelines and header sized by hand (2026-12-11, owner request)

| ID | Decision or finding |
|---|---|
| D-30 | Pipelines PL-9101..9106: **NPS 10 Sch 80** (242.9 mm ID). 150 t/h design at 53 kg/m3 and 25 m/s (long saturated-steam mains; Spirax Sarco 25-40 m/s, lower for wet steam) needs 198 mm; NPS 8 Sch 80 (194 mm) is too small. Wall: 10,450 kPag at 340 C needs about 14.9 mm with S about 125 MPa (A106 B, approximate), 1.6 mm corrosion and 12.5 % mill tolerance; Sch 80 is 15.1 mm. Within the workbook note 'NPS 8 to 12, insulated'. Velocity at normal flow 11 m/s |
| D-31 | **Length 3 km per pad** (assumed). Two hand estimates from the DWSIM specs: 2.6 km from the 500 kPa line drop (Darcy, f 0.014, normal flow) and 3.4 km from the 0.63 MW line heat loss (76 mm mineral wool, k 0.04 W/m/K, 309 C to -15 C). Literature: pads 2 to 10 km from the central plant |
| D-32 | **Header HDR-5601: NPS 28, 35.8 mm wall (640 mm ID), 50 m** (length assumed). Sum-of-branch-areas rule gives sqrt(6) x 242.9 = 595 mm ID; NPS 26 with the required wall gives 594 mm, just short. The velocity rule alone (660 t/h at 25 m/s) would allow NPS 20, so the area rule is the conservative choice |
| D-33 | Line-pack volume **850 m3** (was 636): six 3 km lines 834 m3 plus header 16 m3, lumped at header pressure; line friction still not modelled (the 500 kPa line drop of the DWSIM spec is not in the dynamic model) |
| D-34 | Insulated-line heat loss **3.77 MW** (DWSIM FIELD duties, 0.61 to 0.65 MW per line) taken out of the header steam. Pad steam quality 97.6 % (DWSIM spec 98 % at the line outlet; hand check C-216 98.3 %) |
| F-2 | **Updated after D-30 to D-34:** SCN-101 has 7 of 8 expected alarms; LIC-5702 H still missed (flash drum peak 69.0 % against 75 %). Header minimum 8,412 kPag (workbook 8,800; earlier 8,217 and 7,544). PIC-5601 L now at 335 s |

## Steps 1 to 3 of the pre-Phase-6 review (2026-12-11, owner approved)

| ID | Decision or finding |
|---|---|
| D-35 | **HP separators sized by Souders-Brown** (GPSA K 0.107 m/s at 7 barg less 0.003 per 7 bar = 0.067 m/s at 100 bar): vertical, 1.83 m required, 78 in (1.981 m) chosen, 4.7 m tangent to tangent, 14.5 m3 (was 20 m3, a guess). Height from the workbook's 5 t span (2.35 m) plus 0.3 low-low, 0.6, 1.0 disengagement, 0.45 demister (heights assumed). K values are from secondary sources, not the GPSA book itself |
| D-36 | **Flash drum sized the same way** (K 0.106 m/s at 10 barg): vertical, 1.59 m required, 66 in (1.676 m) chosen, 7.9 m, 17.4 m3 (was 40 m3). The level span (10 t) and so the level response do not depend on this volume; the vapour space and pressure response do |
| D-37 | **LV-5702 sized for the largest credible upset, not 60 % open at normal flow:** 4 OTSGs at 112 % blowdown plus OTSG-3's 28.9 kg/s cooling flow = 70.7 kg/s, plus 10 % margin, Kv 113 m3/h; 41 % open at the design flow (was 50 %). A 60 % rule left the valve 17 kg/s short in the outage and the drum overfilled to 348 % level; the old 50 % had only just been enough |
| D-38 | **Six pipeline nodes with friction:** header (16 m3) feeds each NPS 10 line (139 m3) through the DWSIM 500 kPa friction drop; each line loses 0.63 MW; the pad valve PV-1x10 holds the pad header at 5,500 kPag (workbook PIC-1110) and follows the line pressure when fully open (100 kPa minimum drop, assumed). The pad FIC valves now work across 5,500 to 3,155 kPag. Line quality at the pad 97.1 % (DWSIM 98 %) |
| D-39 | **BFW header on a pump curve:** held at 12,500 kPag up to the five-pump capacity of 800 t/h (PIC-4518 with variable speed), then falling with a shut-off head of 1.15 x rated (assumed). SCN-101 peaks at 815 t/h, so the header sags only 59 kPa (0.5 %); the fixed-pressure assumption was sound. Hand check C-220 agrees (58.9 kPa) |
| F-2 | **Updated after D-35 to D-39:** SCN-101 has 7 of 8 expected alarms; LIC-5702 H missed again (flash drum peaks at 69.2 % against 75 %, 5.8 % of scale; with an upset-sized valve the drum is never overwhelmed). Header minimum 8,318 kPag (workbook 8,800); pad line minimum 7,848 kPag; pad header held at 5,500 kPag throughout. Extras: PI-5137, 5237, 5437, 5537 L (shared header) and LIC-5341 L at 27.7 % (2.3 % of scale below 30, within tolerance) |
| F-14 | Hand check C-204 (header fall in the first 60 s) reads 101 kPa in the model against 55 by my lumped-volume hand method, a factor 1.8. The header is now a small node leading the line packs through friction, so my lumped method underestimates it; flagged as order of magnitude only |

## HP separators and flash drum to the owner's reference PFD (2026-12-11, owner option 1)

| ID | Decision or finding |
|---|---|
| D-40 | **Supersedes D-35 and D-36.** Owner supplied a reference PFD: common HP steam separator 70-V-611 (8.5 ft ID x 21.2 ft T/T) for five 80 MW, 6-pass OTSGs, and LP steam separator 70-V-612 (4.3 ft x 18.7 ft). The COSIA SAGD Reference Facilities report (Candor Engineering, 2018) confirms the arrangement in text: 77 wt% steam at 9.9 MPa to one HP separator, liquid to an LP flash at 1.1 MPa. At Blue Star's flows the reference vessels run at K 0.167 and 0.155 m/s, about 2.5 times the GPSA wire-mesh value I had used (hand check C-221) |
| D-41 | Owner chose to **keep five separators** (V-5104 to V-5504, with LIC-5x41 and SIF-5x86). Sized at K 0.17: 1.15 m required, **4.0 ft ID x 10.0 ft T/T** (L/D 2.5 as the reference), 3.56 m3. Flash drum V-5701 = **the reference vessel, 4.3 ft x 18.7 ft**, 7.69 m3 |
| D-42 | **Level hold-ups follow the vessels** (changed in the master, DYN-002 and DYN-004): separator 0.97 t over 0.3 to 1.5 m (was 5 t, which would be 6 m of range in this vessel); drum 3.59 t over 0.5 to 3.5 m (was 10 t, more than the whole reference drum). Level control loops are retuned automatically by the lambda rule; levels now move about five times faster |
| D-43 | Measured levels are clamped to the transmitter range 0 to 100 %; the true level is output as lvl_*_true. The flash drum disposal valve now has the same empty cut-off as the separators |
| D-44 | Master workbook updated by tools/update_master.py with 31 logged changes: dimensions on the design types DT:STAT.PV.SSEP:001 and DT:STAT.PV.SEP:008 (ADDED), hold-ups and basis text in INP_Inventory, range notes on LIC-5x41, LT-5x86 and LIC-5702 in INP_Instruments (CHANGED). Old values from the untouched source copy; rerunning the tool changes nothing |
| F-2 | **SCN-101 now has all 8 expected alarms**: BS-5388 LL and AIC-5332 H at 5 s, FIC-5321 L 10 s, AIC-5320 L 40 s, PI-5337 L 95 s, LIC-5341 H 155 s, PIC-5601 L 295 s, LIC-5702 H 330 s. Header minimum 8,195 kPag (workbook 8,800). Extras: PI-5137, 5237, 5437, 5537 L (shared header), and at relight LIC-5341 L and LIC-5702 L: when OTSG-3 refires its coil water flashes and the separator and then the drum briefly run dry (true levels -26 % and -14 %) |
| F-14 | C-204 (header fall in the first 60 s) now 115 kPa in the model against 59 by my lumped hand method (1.94): the smaller separators hold less steam to cushion the header. Still order of magnitude only |

| D-45 | Master updated with the pipeline, header and OTSG coil sizing (owner request): DYN-008/009 pipelines PL-9101..9106 (design type DT:PIPE.PL:002 properties; equipment notes narrowed from 'NPS 8 to 12' to NPS 10 Sch 80, 3 km); DYN-010/011 header HDR-5601 (NPS 28, 35.8 mm wall, 50 m); DYN-012/015 OTSG coil on DT:FIRED.OTSG:001 and H-5101..5501 notes; DYN-013 three new dictionary properties (number_of_passes, tube_length_per_pass, liquid_holdup) and DYN-014 twelve class-property rows so the classes carry them. 77 logged changes in all; rerun-safe |

## Phase 6: coupled plant (2026-12-11)

| ID | Decision or finding |
|---|---|
| D-46 | Sections coupled around the DWSIM design point (pf/plant.py): each keeps its validated design state, and flows crossing a battery limit are passed as ratios to design. The coupled plant starts exactly steady and every section test stays valid |
| D-47 | Field: Pad 3 as nine WellPair objects (steam supply = delivered pad steam / injector set points; Pad 3 steam demand = sum of the set points); Pads 1, 2, 4, 5, 6 lumped, production following injection with a one-day lag (assumed). Emulsion reaches the CPF after the pipeline transport delay: 3 km NPS 14 (middle of the workbook's NPS 12 to 16), 2.2 h at design (hand check C-603) |
| D-48 | Water loop: produced water through a one-hour de-oiling lag (skim tanks, IGF, ORF; assumed) to T-3501 (LIC-3501, 2,600 m3, lambda 120 min); WLS, filters and WAC as a lag of 1.1 h (clearwell 800 m3 / feed); losses 2 % (R-SLUDGE + R-REGEN); T-4501 BFW tank (LIC-4501, 3,500 m3, lambda 180 min) resetting make-up, as the workbook. LP condensate and the 1,379 m3/d blowdown recycle come from the steam model. Balance closed on the steam model's own design flows (other losses 29 m3/d; workbook closure line 33) |
| D-49 | Glycol loads follow dilbit and produced-water flow; ambient from SCN-000 (TI-6001: -24 C mean, +-7 C, one-day period). WAC beds are not coupled (they run at a fixed flow) |
| F-15 | Coupled KPIs at design within 0.04 % of the workbook (bitumen 29,999 bbl/d, steam 14,303 m3/d, SOR 2.999, recycle 0.8977, make-up per steam 0.1246). 6 h coupled hold: header within 0.8 kPa, BFW tank within 0.012 % |
| F-16 | SCN-000, 3 days: no alarms; field rate drifted -2.3 to +0.8 %; bitumen and SOR within 0.8 % on average; make-up per steam 6.3 % above design on average, which is correct: make-up balances the water loop, so a 1 % fall in produced water raises it by about 8 % (hand check C-605: 1,896 m3/d by balance against 1,895 in the model). The plan's 1 % KPI gate is applied at steady state, where it passes |
| F-17 | Scenarios on the coupled plant give the same alarm results as the separate sections (SCN-101 8 of 8; SCN-102 4 of 5; SCN-103 1 of 2; SCN-104 4 of 4). Cross-section effects are small for these events: SCN-101 dips bitumen to 29,736 bbl/d (pad steam cut) and moves the BFW tank 59.0 to 60.4 %; SCN-102 dips bitumen to 29,398 bbl/d (WP-1304 shut in). No new alarm appears in another section |
| D-50 | Independent runs go in parallel (owner request): run_phase6.py sends its six runs (design hold, SCN-000, SCN-101 to 104) to a process pool; regenerate_all.py runs its ten independent steps at once (8 workers, one BLAS thread each), then hand checks and historian, which read their CSVs. A single run stays serial in time (each implicit-Euler step needs the last). Results are unchanged: the SCN-000 drift is seeded. `--serial` keeps the old behaviour |
| D-51 | Steam residuals, Jacobian and measurements compiled to C (owner agreed): `pf/codegen.py`, gcc -O2 without fast-math, cached by a hash of the function in `build/casadi/`, interpreter fallback (`SAGD_CODEGEN=0`). Bit-identical to the interpreter (new gate test, 200 random states; every series of a full rebuild). Coupled step 2.50 to 0.63 ms; full rebuild 315 to 108 s. Documented in FDS section 8.3 |
| D-52 | Plant-level parameters into the master (audit V4, V5): the 20 `plant.PARAMS` are written to a new sheet INP_Dyn_Plant by `tools/update_master.py` (the only change to the master: 126 new cells, checked cell by cell against the file before; backup in register/backup). `python pf/master.py --sync` compares all five INP_Dyn_* sheets with the code and is a rebuild step. The 5 assumed and 3 derived values are in `docs/ASSUMPTIONS_REVIEW.md` with impact and the input needed. No model value changed |
| D-53 | Owner decision (11 Dec 2026): every scenario starts from a stored normal steady state. pf/ic_normal.py settles the coupled plant 24 h at design conditions (no drift, design ambient) and stores it in out/work/ic_normal.pkl; a 6 h hold of the stored state moves no signal more than 0.0004 % (out/ic_normal.md). The stored state is within 0.35 % of the DWSIM design point (makeup, LP flash, blowdown). pf/run_historian.py loads it 2 h before each initiating event (never while a scenario is running); ambient stays that of the date (boundary condition). Supersedes the Phase 7 rule 'nothing is spliced': a scenario no longer inherits what an earlier one left. Start-up and shutdown initial conditions come later |
