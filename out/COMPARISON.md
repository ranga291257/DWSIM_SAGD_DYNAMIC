# Scripted against computed historian

Scripted: the delivered historian (alarms placed by scripted steps). Computed: this project's physics model (only the initiating event and the operator actions are applied). Times in minutes from T0 (the placement's anchor). First placement of each scenario; the copies are compared in the Phase 7 gate (H4).

## PL-001 SCN-106: Glycol air cooler winter freeze (EA-6503A)

T0 2026-01-14T05:30:00, window -132 to +219 min. Figure: `out/comparison/PL-001_SCN-106.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| TIC-6503 L | +0.5 | not raised |
| FI-6505 L | +35.2 | not raised |
| TIC-2402 H | +70.6 | not raised |
| TIC-3102 H | +72.5 | not raised |
| TI-2606 H | +57.4 | not raised |
| TI-3204A H | +69.8 | not raised |
| TI-3204B H | +67.2 | not raised |

Computed alarms not in the expected list: none.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| TIC-6503 | °C | 40 | 24.04 (+20) | 37.38 (-68) | 5.7 |
| FI-6505 | m³/h | 900 | 416.4 (+90) | 899.4 (-132) | 15.5 |
| TIC-2402 | °C | 40 | 47.5 (+100) | 40.04 (+219) | 3.4 |
| TIC-3102 | °C | 85 | 94.66 (+102) | 85.09 (+135) | 2.8 |
| TI-2606 | °C | 40 | 47.34 (+94) | 40.03 (+208) | 3.3 |
| TI-3204A | °C | 87 | 95.66 (+86) | 86.99 (+219) | 3.0 |
| TI-3204B | °C | 87 | 96.28 (+93) | 86.97 (+219) | 3.2 |

## PL-002 SCN-101: OTSG-3 trip on main flame failure and restart

T0 2026-01-22T14:10:00, window -6 to +197 min. Figure: `out/comparison/PL-002_SCN-101.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| BS-5388 LL | +0.1 | +0.0 |
| PIC-5601 L | +2.2 | +5.2 |
| FIC-5321 L | +1.6 | +0.2 |
| AIC-5320 L | +0.7 | +1.1 |
| AIC-5332 H | +0.8 | +0.5 |
| PI-5337 L | +2.6 | +1.5 |
| LIC-5341 H | +14.7 | +2.6 |
| LIC-5702 H | +15.2 | +5.5 |

Computed alarms not in the expected list: LIC-5341 L, LIC-5702 L, PI-5137 L, PI-5237 L, PI-5437 L, PI-5537 L, TI-5603 L.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| BS-5388 | on/off | 1 | 0 (+0) | 0 (-0) | 2.0 |
| PIC-5601 | kPag | 9500 | 8791 (+3) | 8213 (+14) | 3.5 |
| FIC-5321 | Sm³/h | 8620 | 2.296 (+2) | -27.5 (+100) | 4.4 |
| AIC-5320 | % | 78 | 59.25 (+1) | 59.25 (+2) | 10.2 |
| AIC-5332 | vol % dry | 2.5 | 10.25 (+1) | 10.25 (+0) | 20.1 |
| PI-5337 | kPag | 10000 | 8982 (+5) | 838.6 (+51) | 46.2 |
| LIC-5341 | % | 50 | 70.36 (+15) | 100.1 (+118) | 41.6 |
| LIC-5702 | % | 50 | 80.67 (+18) | 100.2 (+18) | 16.4 |
| FI-5602 | t/h | 596.2 | 595.4 (+6) | 595.7 (+6) | 1.4 |

## PL-003 SCN-103: FWKO A interface upset (tight emulsion)

T0 2026-02-03T09:40:00, window -56 to +179 min. Figure: `out/comparison/PL-003_SCN-103.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| LIC-2202A H | +0.2 | not raised |
| AI-2207A H | +14.2 | +19.8 |

Computed alarms not in the expected list: AI-2308A H.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| LIC-2202A | % | 45 | 68.55 (+20) | 45.64 (+40) | 7.6 |
| AI-2207A | vol % | 10 | 22.16 (+20) | 20.15 (+23) | 9.1 |

## PL-004 SCN-102: Steam breakthrough at producer WP-1304

T0 2026-02-17T02:15:00, window -42 to +183 min. Figure: `out/comparison/PL-004_SCN-102.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| TDIC-1364 L | -0.3 | +0.2 |
| TI-1354 H | +7.5 | not raised |
| TT-1394 HH | +6.2 | +21.0 |
| SIC-1374 L | +6.1 | +21.4 |
| II-1374 L | +6.1 | +1.6 |

Computed alarms not in the expected list: none.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| TDIC-1364 | °C | 13.5 | 2.018 (+61) | -0.02399 (+61) | 14.7 |
| TI-1354 | °C | 227 | 252.4 (+11) | 238.1 (+31) | 4.1 |
| TT-1394 | °C | 192 | 226.1 (+7) | 224.8 (+23) | 14.8 |
| SIC-1374 | Hz | 47 | -0.1255 (+6) | -0.1824 (+60) | 14.4 |
| II-1374 | A | 64 | 0.1245 (+6) | -0.3069 (+21) | 7.3 |

## PL-005 SCN-104: Dilbit off-spec on BS&W (treater B grid trip)

T0 2026-03-04T20:30:00, window -20 to +1565 min. Figure: `out/comparison/PL-005_SCN-104.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| EI-2306B L | +0.2 | +0.1 |
| AI-2308B H | +9.6 | +8.4 |
| AT-2603 H | +49.4 | +52.1 |
| AT-2603 HH | +60.2 | +70.2 |

Computed alarms not in the expected list: none.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| EI-2306B | kV | 18 | 5.911 (+90) | 5.906 (+0) | 0.6 |
| AI-2308B | vol % | 0.3 | 1.008 (+90) | 1.007 (+86) | 1.4 |
| AT-2603 | vol % | 0.3 | 0.6399 (+126) | 0.633 (+128) | 0.9 |

## PL-006 SCN-105: WAC C hardness breakthrough

T0 2026-03-19T11:00:00, window -18 to +123 min. Figure: `out/comparison/PL-006_SCN-105.png`

| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |
|---|---|---|
| AT-4410C H | -0.2 | +0.7 |

Computed alarms not in the expected list: none.

| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |
|---|---|---|---|---|---|
| AT-4410C | mg/L CaCO₃ | 0.1 | 0.9372 (+90) | 1.385 (+8) | 7.4 |

