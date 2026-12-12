# Dead time and time constant from the dynamic model, against INP_Response_Paths

BS_SAGD_WIN11 draws each scenario's effect on a tag as a ramp, then a dead time theta and a first-order lag tau taken from `INP_Response_Paths` (18 rows matched on the tag name). Here the same shape is fitted to this project's coupled event-only runs (the initiating event and nothing else, no operator action, 8 h from the design steady state), from the event to the tag's largest deviation. Tags that move at least 1 % of span are fitted. Fit error = RMS residual / size of the move; below 10 % the first-order shape fits and the result is a proposal. Script: `pf/theta_tau.py`. The source project is read only; proposals go to the change list for the owner.

| Scenario | Initiating event (ramp) | Tags fitted | Good fit | Shape the table cannot draw | Still moving at the end |
|---|---|---|---|---|---|
| SCN-101 | OTSG-3 trip (BMS) (0 min) | 53 | 32 | 19 | 2 |
| SCN-102 | WP-1304 short circuit (40 min) | 9 | 4 | 1 | 4 |
| SCN-103 | FWKO A fines (tight emulsion) (40 min) | 6 | 2 | 0 | 4 |
| SCN-104 | treater B grid drop (0 min) | 2 | 0 | 0 | 2 |

## Proposals: 37 tags with a good fit

Median over the scenarios that move the tag. tau ratio = fitted / workbook.

| Tag | Causes | Fitted theta, s | Fitted tau, s | Workbook theta, s | Workbook tau, s | tau ratio | Workbook row |
|---|---|---|---|---|---|---|---|
| FIC-4102 | SCN-101, SCN-103 | 2795 | 12871 | 0 | 30 | 4.3e+02 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FI-4519 | SCN-101 | 0 | 6550 | 0 | 30 | 2.2e+02 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FIC-3502 | SCN-103 | 1409 | 5453 | 0 | 30 | 1.8e+02 | `^(FI|FIC|FQI|FT|FFIC)-` |
| LIC-4501 | SCN-101 | 58 | 13204 | 0 | 300 | 44 | `^(LI|LIC|LT)-` |
| LIC-5702 | SCN-101 | 0 | 5400 | 0 | 300 | 18 | `^(LI|LIC|LT)-` |
| PI-5537 | SCN-101 | 26 | 963 | 0 | 60 | 16 | `^(PI|PIC|PT|PDI)-` |
| PI-5437 | SCN-101 | 26 | 963 | 0 | 60 | 16 | `^(PI|PIC|PT|PDI)-` |
| PI-5137 | SCN-101 | 26 | 963 | 0 | 60 | 16 | `^(PI|PIC|PT|PDI)-` |
| PI-5237 | SCN-101 | 26 | 963 | 0 | 60 | 16 | `^(PI|PIC|PT|PDI)-` |
| PI-5337 | SCN-101 | 0 | 887 | 0 | 60 | 15 | `^(PI|PIC|PT|PDI)-` |
| LIC-5541 | SCN-101 | 0 | 3350 | 0 | 300 | 11 | `^(LI|LIC|LT)-` |
| LIC-5141 | SCN-101 | 0 | 3350 | 0 | 300 | 11 | `^(LI|LIC|LT)-` |
| LIC-5241 | SCN-101 | 0 | 3350 | 0 | 300 | 11 | `^(LI|LIC|LT)-` |
| LIC-5441 | SCN-101 | 0 | 3350 | 0 | 300 | 11 | `^(LI|LIC|LT)-` |
| FIC-5521 | SCN-101 | 3 | 307 | 0 | 30 | 10 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FIC-5121 | SCN-101 | 3 | 307 | 0 | 30 | 10 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FIC-5221 | SCN-101 | 3 | 307 | 0 | 30 | 10 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FIC-5421 | SCN-101 | 3 | 307 | 0 | 30 | 10 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FI-5542 | SCN-101 | 0 | 241 | 0 | 30 | 8 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FI-5242 | SCN-101 | 0 | 241 | 0 | 30 | 8 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FI-5142 | SCN-101 | 0 | 241 | 0 | 30 | 8 | `^(FI|FIC|FQI|FT|FFIC)-` |
| FI-5442 | SCN-101 | 0 | 241 | 0 | 30 | 8 | `^(FI|FIC|FQI|FT|FFIC)-` |
| LIC-5341 | SCN-101 | 28 | 2350 | 0 | 300 | 7.8 | `^(LI|LIC|LT)-` |
| PIC-5601 | SCN-101 | 51 | 922 | 0 | 120 | 7.7 | `^PIC-5601$` |
| FI-5342 | SCN-101 | 0 | 203 | 0 | 30 | 6.8 | `^(FI|FIC|FQI|FT|FFIC)-` |
| SIC-1374 | SCN-102 | 1639 | 38 | 0 | 10 | 3.8 | `^(SIC|II|EI)-` |
| AIC-5320 | SCN-101 | 2 | 688 | 60 | 300 | 2.3 | `^(AI|AIC|AT)-` |
| TI-5603 | SCN-101 | 51 | 985 | 30 | 600 | 1.6 | `^(TI|TIC|TT|TDIC)-` |
| AIC-5120 | SCN-101 | 11 | 330 | 60 | 300 | 1.1 | `^(AI|AIC|AT)-` |
| AIC-5220 | SCN-101 | 11 | 330 | 60 | 300 | 1.1 | `^(AI|AIC|AT)-` |
| AIC-5420 | SCN-101 | 11 | 330 | 60 | 300 | 1.1 | `^(AI|AIC|AT)-` |
| AIC-5520 | SCN-101 | 11 | 330 | 60 | 300 | 1.1 | `^(AI|AIC|AT)-` |
| FIC-5321 | SCN-101 | 0 | 5 | 0 | 30 | 0.17 | `^(FI|FIC|FQI|FT|FFIC)-` |
| II-1374 | SCN-102 | 0 | 1 | 0 | 10 | 0.1 | `^(SIC|II|EI)-` |
| AIC-5332 | SCN-101 | 0 | 5 | 60 | 300 | 0.017 | `^(AI|AIC|AT)-` |
| TT-1394 | SCN-102 | 1494 | 1 | 120 | 600 | 0.0017 | `^(TI|TT)-1\d{3}$` |
| TI-1354 | SCN-102 | 0 | 1 | 120 | 600 | 0.0017 | `^(TI|TT)-1\d{3}$` |

## Same tag, different cause

The table gives one theta / tau per tag whatever the cause; the model gives these:

| Tag | Scenario | theta, s | tau, s |
|---|---|---|---|
| FIC-4102 | SCN-101 | 98 | 13430 |
| FIC-4102 | SCN-103 | 5491 | 12311 |

## Shape the table cannot draw: 20 tag responses

Fit error at or above the limit: overshoot, inverse response or two time scales. Timing only.

| Scenario | Tag | Move, % of span | Peak at, min | Fit error, % |
|---|---|---|---|---|
| SCN-101 | PIC-1510 | -11.8 | 261.2 | 13 |
| SCN-101 | PIC-1310 | -11.8 | 261.2 | 13 |
| SCN-101 | PIC-1210 | -11.8 | 261.2 | 13 |
| SCN-101 | PIC-1610 | -11.8 | 261.2 | 13 |
| SCN-101 | FI-5615 | -5.1 | 261.2 | 12 |
| SCN-101 | FI-1520 | -5.1 | 261.2 | 12 |
| SCN-101 | FI-5614 | -5.1 | 261.2 | 12 |
| SCN-101 | FI-1420 | -5.1 | 261.2 | 12 |
| SCN-101 | FI-1320 | -5.2 | 261.2 | 12 |
| SCN-101 | FI-5613 | -5.2 | 261.2 | 12 |
| SCN-101 | FI-1220 | -5.2 | 261.2 | 12 |
| SCN-101 | FI-5612 | -5.2 | 261.2 | 12 |
| SCN-101 | FI-1120 | -5.3 | 261.2 | 12 |
| SCN-101 | FI-5611 | -5.3 | 261.2 | 12 |
| SCN-101 | PIC-1410 | -11.8 | 261.2 | 12 |
| SCN-101 | PIC-1110 | -11.8 | 261.2 | 12 |
| SCN-101 | FI-1620 | -5.0 | 261.2 | 12 |
| SCN-101 | FI-5616 | -5.0 | 261.2 | 12 |
| SCN-101 | FI-5602 | -7.7 | 261.2 | 12 |
| SCN-102 | TDIC-1364 | -27.0 | 282.1 | 10 |

## Still moving at the end of the 8 h run: 12 tag responses

Slower than the run (or drifting); the fitted tau is a lower bound. Not proposed.

| Scenario | Tag | Move, % of span | tau at least, s |
|---|---|---|---|
| SCN-101 | AI-2207A | -1.5 | 287985 |
| SCN-101 | AI-2207B | -1.5 | 287985 |
| SCN-102 | AI-2207A | -1.9 | 1380 |
| SCN-102 | AI-2207B | -1.9 | 1380 |
| SCN-102 | FIC-3502 | -1.6 | 6350 |
| SCN-102 | FIC-4102 | +5.1 | 288000 |
| SCN-103 | AI-2207A | +45.0 | 1578 |
| SCN-103 | AI-2308A | +20.3 | 2402 |
| SCN-103 | AT-2603 | +10.1 | 2875 |
| SCN-103 | LIC-2202A | +8.9 | 5176 |
| SCN-104 | AI-2308B | +35.0 | 1499 |
| SCN-104 | AT-2603 | +17.5 | 5169 |
