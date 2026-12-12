# Sensitivity study of the assumed parameters (Morris)

Not a surrogate model and no neural network: every case runs the real model. Purpose: rank which assumed inputs change the scenario results, so the owner knows which data to supply first.

170 runs (10 trajectories per scenario, 4-level grid, step 2/3 of the range, seed 20261211), 407 s wall on 8 workers. Each run is the scenario's own section model with the listed parameters changed (`pf/params.py` OVERRIDES); everything else as in the base model. EE = change in the output when one parameter moves over its whole range. mu* ranks importance; sigma large against mu* means nonlinear or interacting. Script: `pf/sensitivity.py`.

## SCN-101

| Parameter | Range | Basis of the range |
|---|---|---|
| line_length | 2000 to 10000 | literature 2 to 10 km (register) |
| bfw_max | 1.05 to 1.15 | 1.10 never recovers (register); burner margin 15 % |
| tau_ovf | 10 to 60 | modelling device; 0.5x to 3x the 20 s default |
| empty_margin | 120 to 361 | 0.5x to 1.5x of 0.3 m below 0 % in a 4.0 ft vessel (241 kg) |

| Output | Base model | Range over the runs |
|---|---|---|
| header pressure low point, kPag | 8195 | 5210 to 9014 |
| PIC-5601 L alarm time, min | 4.917 | 3.25 to 8.583 (5 runs without the alarm) |
| expected alarms raised (of 8) | 8 | 7 to 8 |

| Output | Parameter | mu* | mu | sigma |
|---|---|---|---|---|
| P_hdr_min_kPag | bfw_max | 3.33e+03 | 3.33e+03 | 1.37e+03 |
| P_hdr_min_kPag | line_length | 1.72e+03 | 1.72e+03 | 1.35e+03 |
| P_hdr_min_kPag | tau_ovf | 2.12 | 2.12 | 2.94 |
| P_hdr_min_kPag | empty_margin | 0 | 0 | 0 |
| t_PIC5601_L_min | line_length | 4.75 | 4.75 | 0.462 |
| t_PIC5601_L_min | bfw_max | 1.77 | 1.77 | 0.592 |
| t_PIC5601_L_min | tau_ovf | 0.0156 | 0.0156 | 0.0442 |
| t_PIC5601_L_min | empty_margin | 0 | 0 | 0 |
| n_expected | line_length | 0.45 | -0.45 | 0.725 |
| n_expected | bfw_max | 0.3 | -0.3 | 0.632 |
| n_expected | tau_ovf | 0 | 0 | 0 |
| n_expected | empty_margin | 0 | 0 | 0 |

Figure: `out/sensitivity_scn101.png`

## SCN-102

| Parameter | Range | Basis of the range |
|---|---|---|
| dT_ref | 5 to 20 | 20 K: SIF never trips, 10 K: trips (register) |
| steam_cooling_eff | 0.05 to 0.3 | 0.5x to 3x the 0.1 default; decides TI-1354 peak (F-7) |

| Output | Base model | Range over the runs |
|---|---|---|
| TI-1354 motor winding peak, C (H 250) | 238.5 | 238.5 to 240 |
| TT-1394 HH (SIF) time, min | 31.58 | 25.92 to 31.58 (17 runs without the alarm) |
| expected alarms raised (of 5) | 4 | 2 to 4 |

| Alarm | Runs that raise it |
|---|---|
| TI-1354 H | 0 of 30 |
| TT-1394 HH | 13 of 30 |

| Output | Parameter | mu* | mu | sigma |
|---|---|---|---|---|
| TI1354_peak_C | dT_ref | 1.73 | 1.73 | 0.184 |
| TI1354_peak_C | steam_cooling_eff | 0.369 | -0.369 | 0.21 |
| t_TT1394_HH_min | steam_cooling_eff | 0 | 0 | 0 |
| t_TT1394_HH_min | dT_ref | nan | nan | nan |
| n_expected | dT_ref | 3 | -3 | 2.09e-16 |
| n_expected | steam_cooling_eff | 0 | 0 | 0 |

Figure: `out/sensitivity_scn102.png`

## SCN-103

| Parameter | Range | Basis of the range |
|---|---|---|
| fwko_residence | 15 to 30 | typical FWKO 15 to 30 min |
| treater_residence | 20 to 35 | typical treater 20 to 35 min |
| fines_effect | 0.125 to 0.5 | 0.5x to 2x the 0.25 default |
| demulsifier_effect | 0.125 to 0.5 | 0.5x to 2x the 0.25 default |
| rag_formation | 0.0625 to 0.25 | 0.5x to 2x the 0.125 default |
| rag_decay | 1800 to 7200 | 0.5 to 2 h (default 1 h) |
| interface_water0 | 50 to 90 | free water in the interface zone, 70 m3 +- 20 |
| interface_water_min | 7 to 49 | drain cut-off 15 % to 45 % of span below normal (default 30 %: 28 m3) |

| Output | Base model | Range over the runs |
|---|---|---|
| LIC-2202A interface peak, % (H 60) | 45.66 | 45.25 to 92.28 |
| AI-2207A water cut peak, % (H 20) | 20.37 | 13.57 to 30.23 |
| AI-2308A treater BS&W peak, % (H 0.5) | 0.5163 | 0.352 to 0.8168 |
| expected alarms raised (of 2) | 1 | 0 to 2 |

| Alarm | Runs that raise it |
|---|---|
| LIC-2202A H | 29 of 90 |
| AI-2207A H | 67 of 90 |
| AI-2308A H | 68 of 90 |

| Output | Parameter | mu* | mu | sigma |
|---|---|---|---|---|
| LIC2202A_peak_pct | rag_formation | 20.2 | 20.2 | 15.8 |
| LIC2202A_peak_pct | rag_decay | 12 | 12 | 10.4 |
| LIC2202A_peak_pct | interface_water_min | 9.35 | 9.35 | 11.5 |
| LIC2202A_peak_pct | interface_water0 | 7.48 | -7.48 | 11.3 |
| LIC2202A_peak_pct | fines_effect | 4.84 | -3.1 | 6.73 |
| LIC2202A_peak_pct | demulsifier_effect | 2.27 | -2.08 | 2.3 |
| LIC2202A_peak_pct | fwko_residence | 1.25 | 1.25 | 1.71 |
| LIC2202A_peak_pct | treater_residence | 0 | 0 | 0 |
| AI2207A_peak_pct | fines_effect | 8.63 | 8.63 | 3.46 |
| AI2207A_peak_pct | demulsifier_effect | 2.72 | -2.72 | 3.52 |
| AI2207A_peak_pct | fwko_residence | 0.89 | -0.89 | 0.822 |
| AI2207A_peak_pct | rag_formation | 0.276 | -0.276 | 0.765 |
| AI2207A_peak_pct | rag_decay | 0.184 | -0.184 | 0.399 |
| AI2207A_peak_pct | interface_water0 | 0.094 | 0.094 | 0.198 |
| AI2207A_peak_pct | interface_water_min | 0.0487 | -0.0487 | 0.154 |
| AI2207A_peak_pct | treater_residence | 0 | 0 | 0 |
| AI2308A_peak_pct | fines_effect | 0.243 | 0.243 | 0.12 |
| AI2308A_peak_pct | demulsifier_effect | 0.0716 | -0.0716 | 0.0811 |
| AI2308A_peak_pct | treater_residence | 0.0384 | -0.0384 | 0.0183 |
| AI2308A_peak_pct | fwko_residence | 0.0234 | -0.00359 | 0.0302 |
| AI2308A_peak_pct | rag_formation | 0.0113 | -0.0113 | 0.0253 |
| AI2308A_peak_pct | rag_decay | 0.00747 | -0.00747 | 0.0153 |
| AI2308A_peak_pct | interface_water0 | 0.00629 | 0.00629 | 0.0149 |
| AI2308A_peak_pct | interface_water_min | 0.00169 | -0.00169 | 0.00535 |
| n_expected | fines_effect | 0.9 | 0.6 | 1.05 |
| n_expected | rag_formation | 0.6 | 0.6 | 0.775 |
| n_expected | rag_decay | 0.45 | 0.45 | 0.725 |
| n_expected | fwko_residence | 0.3 | -0.3 | 0.632 |
| n_expected | interface_water0 | 0.3 | -2.22e-17 | 0.707 |
| n_expected | interface_water_min | 0.3 | 0 | 0.707 |
| n_expected | demulsifier_effect | 0 | 0 | 0 |
| n_expected | treater_residence | 0 | 0 | 0 |

Figure: `out/sensitivity_scn103.png`

