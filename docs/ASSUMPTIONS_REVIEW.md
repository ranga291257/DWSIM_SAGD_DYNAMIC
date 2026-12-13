# Assumptions register (before Phase 6)

Generated 2026-12-11 from the master workbook sheets INP_Dyn_Steam, INP_Dyn_Well, INP_Dyn_Oil and INP_Dyn_Water; plant-level section added from INP_Dyn_Plant the same day (audit step 3). **Impact** is how much the value changes a scenario result; **hand check** points to `HANDCHECK.md`.

Since the review began, the HP separators and the flash drum were sized to the owner's reference PFD (70-V-611, 70-V-612; D-40 to D-44), with the level hold-ups changed to match. Earlier, five assumptions were removed by hand calculation or literature: pad back pressure (3,155 kPag, confirmed), OTSG coil (TIW datasheet), pipeline size and header (sized by velocity and sum of areas), separator and flash drum volumes (Souders-Brown), LP header pressure (350 kPag, workbook), economizer density (804 kg/m3, integrated), BFW pump curve (800 t/h capacity), OTSG turndown (4:1).

## Parameters

| Parameter | Value | Impact | Basis and hand check | Needs your input |
|---|---|---|---|---|
| line_length | 3000 | HIGH | Line pack and how fast header pressure moves. 3 km sits between 2.6 km (friction, C-212) and 3.4 km (heat loss, C-213); literature 2 to 10 km | Typical CPF-to-pad distance for the real facility? |
| bfw_max | 1.12 | HIGH | 112 % turn-up; TIW datasheet burner margin is 15 %. At 110 % the header never recovers in SCN-101 | Real OTSG maximum firing? |
| tau_ovf / empty_margin / sep_outlet_check | 20 | HIGH | Modelling devices for the outage of a tripped OTSG: overflow relief, level-valve cut-off, check valve. Not in the workbook. Decide what the plant actually does with the cooling flow of a tripped OTSG | Is there an isolation valve or overflow line? What is done with the cooling water? |
| dT_ref | 10 | HIGH | Latent-heat credit in the wellbore stream; decides whether SIF-1384 trips (20 K: never; 10 K: trips) | Wellhead temperature behaviour with live steam? |
| fwko_residence / treater_residence | 20 | HIGH | 20 and 25 min typical; I found no published figure. Stokes plausibility: 15 cP oil, 81 kg/m3 density difference, 0.7 m settling in 20 min needs about 440 micron drops, a normal coalesced size | FWKO and treater dimensions (plan question 5) |
| fines_effect / demulsifier_effect | 0.25 | HIGH | Droplet size response to fines and dose; decides how large SCN-103's water cut becomes and how fast the operator actions help | Demulsifier bottle-test data |
| rag_formation / rag_decay / interface_water0 / interface_water_min | 0.125 | HIGH | Decide whether LIC-2202A H can occur in SCN-103: the controller drains free water first (30 % of span); no data on valve capacity or probe type | FWKO interface instrument and water valve capacity? |
| glycol_freeze_T / freeze_rate / thaw_rate / blockage_exponent / wall_film_ratio | -14 | HIGH | No data at all. A flowing bank stays at +25 C wall temperature even at -42 C, so freezing needs a low-flow bundle; SCN-106 is parked | Flow split across the six coolers, or an instruction to assume one |
| (resolved) sep_height / fd_height | 4.7 | MEDIUM | Sized from the workbook level spans plus standard disengagement heights; set vessel volume, so vapour-space pressure response, not level response | none |
| bfw_cooling_low / cooling_full_time | 10 t/h per pass / 30 min | HIGH | Cooling flow step-down after an OTSG trip. Carries 6.8 MW without boiling against about 5 MW from a dense brick lining (`docs/OTSG_TRIP_COOLING_SURVEY.md`) | Cooling flow and time from the OTSG manual; lining type |
| startup_override_max / startup_override_steady | 75 min / 5 min | HIGH | Start-up override of SIF-5x86 on a unit being relit. Without it OTSG-3 cannot restart (F-24); not in the workbook | Site start-up procedure |
| trip_delay | 5 s | LOW | Level must stay past its trip limit this long | none |
| (resolved) tube_flow_through | - | - | Replaced 12 Dec 2026 by coil_storage: coil water is in the mass balance (D-64) | none |
| u_design | 0.6 | MEDIUM | Valves pass design flow at 60 % open; LV-5x41 and LV-5702 are exceptions sized by rule (D-9, D-37) | none |
| h_pool0 / H_minus_h0 | 3 | MEDIUM | Pool depth 3 m, chamber head 7.5 m set the subcool gain (1.45 C/Hz, workbook implies 1.3); not a reservoir model | Subcool-vs-ESP-speed field data? |
| tau_pool / tau_subcool_lag / theta_d | 600 | MEDIUM | Split of the workbook's 300 s / 900 s pattern into 50 s delay and 600 + 450 s lags; fitted 316 / 870 s | none |
| steam_cooling_eff | 0.1 | MEDIUM | Motor cooling by steam 10 % of liquid; decides TI-1354 peak (238 C, limit 250) | ESP motor winding data; the workbook's 227 C normal looks like a placeholder |
| andrade_B | 4500 | MEDIUM | 4500 K gives -13 % viscosity for +5 C at 130 C; rule of thumb (viscosity halves per 25 C) agrees (C-404) | Dilbit viscosity data if available |
| electrostatic_c | 0.63 | MEDIUM | Calibrated so 6 kV gives the workbook's own 1.0 % BS&W; an anchor, not an independent value | none |
| T_ambient0 / air_capacity_ratio / fan_min / heater_slipstream / loop_residence | 0 | MEDIUM | Air cooler and loop calibration on 40/75 C and 33 MW (hand check C-503) | Cooler bundle layout and louvre minimum airflow |
| hardness_in / bed_volume / resin_capacity / breakthrough_width | 8 | MEDIUM | Hand-sized: 16 bed volumes per hour, 3.5 eq/L, 8 mg/L hardness gives a 57 day run (C-502) | WLS effluent hardness |
| header_length | 50 | LOW | 50 m header, 16 m3 against 834 m3 of line | none |
| dP_tube_sep | 1e+05 | LOW | 100 kPa tube outlet to separator; datasheet coil drop scales to 1.3 MPa at 152.9 t/h, leaving 1.1 MPa for the pass flow valve (45 % of the 2.4 MPa total, a normal control valve share) | none |
| tau_Q / tau_valve | 20 | LOW | 20 s firing lag and 5 s valve stroke; typical values | Valve stroke times if known |
| pump_shutoff | 1.15 | LOW | 1.15 x rated head; SCN-101 reaches only 815 t/h so the sag is 59 kPa | none |
| dP_pv_min | 1e+05 | LOW | 100 kPa fully open pad pressure valve drop | none |
| tau_channel_heal / tau_channel_close | 7200 | LOW | Only affect the recovery tail | none |
| oil_zone_frac | 0.4 | LOW | 40 % oil zone; sets the 27 min lag of water cut | none |
| glycol_density / glycol_cp | 1050 | LOW | 30 wt % ethylene glycol at 60 C, within 3 % of handbook | Glycol concentration if known |
| duty_flow_exponent | 0.6 | LOW | User duty varies as glycol flow^0.6 | none |
| cp_mix / T_ground | 3.927 | LOW | Round values | none |

## Plant-level parameters (INP_Dyn_Plant, Phase 6 coupling)

The 12 stated values (water balance flows, tank hold-ups and level-controller lambdas, SCN-000 field-rate noise) are copied from the workbook and are not listed. Impact ratings are mine, from what each value controls in the coupled runs.

| Parameter | Value | Impact | Basis and hand check | Needs your input |
|---|---|---|---|---|
| tau_pad_response | 86400 s (24 h) | HIGH | Lumped pad production follows its steam injection ratio with a one-day lag. Sets how slowly a steam upset reaches the oil and water sections, so it sets the timing of every plant-wide transient in SCN-000 and the historian | How fast pad production answers a steam rate change (days? hours?) |
| lumped_pad_water_cut | 0.74 | MEDIUM | AI-1304 Pad 3 test separator normal, applied to all six pads. Sets produced water to the FWKO and so the water loop | Water cut per pad, if they differ |
| emulsion_line_id / emulsion_line_length | 0.3366 m / 3000 m | MEDIUM | NPS 14 Std (middle of the workbook's "NPS 12 to 16" for PL-9201..9206); 3 km as the steam lines (D-31). Together they give the transport delay below | Emulsion line sizes and lengths per pad |
| emulsion_transport_delay (derived) | 7917 s (2.2 h) | MEDIUM | Line volume / design liquid flow, mean of six pads | follows the two values above |
| tau_deoil | 3600 s | LOW | Skim tanks, IGF and ORF lumped as one lag on the produced water path | De-oiling train volumes |
| other_losses (derived) | 28.9 m3/d | LOW | Closes the design water balance; the workbook's own closure line is 33 m3/d | none |
| tau_wls (derived) | 3963 s | LOW | WLS clearwell T-4207 800 m3 / WLS feed | none |

## Scenario event definitions

| Scenario | Event | Status | Needs your input |
|---|---|---|---|
| SCN-101 | Flame loss on OTSG-3 | stated by the workbook | none |
| SCN-102 | Steam short circuit 35 % of injected steam, growing over 40 min | assumed: smallest size tested that trips SIF-1384 (30 % peaks 1 C short; 10 to 20 % is absorbed by the TDIC cascade) | Real breakthrough magnitude and speed |
| SCN-103 | Fines factor 0.7 over 40 min, washing out from +40 min | assumed: gives the workbook's 22 % water cut | Cause and size of the tight emulsion |
| SCN-104 | Grid to 6 kV | stated (workbook step 1) | none |
| SCN-105 | Usable resin capacity falls to 62 % over 60 min | assumed | Fouling mechanism |
| SCN-106 | Ambient 0 to -42 C over 90 min | assumed; no alarm results, see parked item | none |

## Modelling devices (not physical data)

- Tube is flow-through with a lagged enthalpy; hold-up change not in the mass balance (D-6, D-28).
- Separator overflow to the flash drum and level-valve cut-off when empty (D-8).
- Lumped well pair with transport delay and two lags fitted to the workbook's response pattern (D-15).
- Process outlet temperatures in the glycol loop carried as deviations from the workbook's normals (D-25).

## 3D pictures of the plant (display only, D-81, D-82)

None of these enters a calculation. They are the `ASSUMED`, `SIZE` and layout values of `pf/scene3d.py`; the vessels, the header and the pad lines use the model's sizes.

| Item | Value | Basis | Needs your input |
|---|---|---|---|
| Layout | One row of OTSGs at 10 m pitch, separator behind each, header and flash drum on the steam side | assumed; no plot plan in the workbook | Plot plan |
| OTSG radiant section | 4.3 m diameter, 16 m long, horizontal | assumed, typical for about 150 t/h | Vendor drawing |
| Convection section and stack | 3.5 x 5 x 9 m; stack 1.6 m by 15 m | assumed | Vendor drawing |
| Well pair | Producer drawn 20 m below grade, 900 m of length as 32 m, injector 5 m above the producer; only the chamber head (10.5 m) is the model's | assumed for the picture | Well survey |
| FWKO, treater, softener bed | Diameters 3.66, 3.0 and 3.0 m; the volumes are the model's | assumed diameter | Vendor drawings |
| Off-spec tank, expansion drum | 13 m x 11.3 m; 2.8 m x 6.5 m; volumes from the workbook | assumed diameter | Tank data sheets |
| Air cooler bays, heater, pumps, LACT, regeneration package | Drawn at typical size | assumed | Vendor drawings |
| Level range in the vessel | In the middle of the height | assumed position; the range itself (1.2 m, 3.0 m) is the model's | Level instrument data |

## Sensitivity study results (repeated 12 Dec 2026 with the present model, same ranking)

Which of the HIGH assumptions actually change the scenario results (`pf/sensitivity.py`, `out/SENSITIVITY.md`; Morris,
170 runs). Ask the owner for these first:

| Rank | Parameter | Decides | Data to ask for |
|---|---|---|---|
| 1 | bfw_max | SCN-101 header pressure low point (largest effect, about 3,300 kPa over 1.05 to 1.15) | Real OTSG maximum firing |
| 2 | line_length | SCN-101 header low point and PIC-5601 L time (5.5 min over 2 to 10 km) | CPF-to-pad distance |
| 3 | rag_formation, rag_decay, interface_water_min | Whether LIC-2202A H occurs in SCN-103 (29 of 90 runs; F-10) | Rag layer behaviour, FWKO water valve capacity, interface probe type |
| 4 | fines_effect, demulsifier_effect | SCN-103 water cut peak (AI-2207A) | Demulsifier bottle tests |
| 5 | dT_ref | Whether the SCN-102 SIF trips (13 of 30 runs) | Wellhead temperature behaviour with live steam |
| low | steam_cooling_eff, fwko_residence, treater_residence, tau_ovf | Small effects on the outputs studied | |
| none | empty_margin | No effect on the SCN-101 outputs | |

F-7 (TI-1354 H missed) holds over every run: the winding peak stays 238.5 to 240 C against 250 C.

## Result summary the assumptions feed

| Scenario | Expected alarms | Missed | Cause of the miss |
|---|---|---|---|
| SCN-101 | 7 of 8 | LIC-5702 H (71 vs 75 %) | intended: faster drum level control, F-23 (extras at relight: separator 3 empty about 30 min) |
| SCN-102 | 4 of 5 | TI-1354 H (238 vs 250, 3.8 %) | winding thermal lag and trip first; 227 C normal looks like a placeholder |
| SCN-103 | 1 of 2 | LIC-2202A H (45.7 vs 60, 14 %) | level controller drains free water; needs valve capacity and probe type |
| SCN-104 | 4 of 4 | none | |
| SCN-105 | 1 of 1 | none | |
| SCN-106 | 0 of 7 | all | flowing bank cannot freeze; needs the cooler flow split |