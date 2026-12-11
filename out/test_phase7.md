# Phase 7 historian gate

- **PASS** format (delivery/deliv reader): 2 day files for 2 days, 45,654 rows, header exact, ISO time with -07:00, day matches file, sorted, 7 fields, Quality {'Good': 45633, 'Uncertain_EngineeringUnitsExceeded': 21}
- **PASS** STAMP historian_sha256 (source content hash): 34decb9af5314a7a
- **PASS** Q1 every point has archived values: 1789 of 1789 points
- **PASS** model design value = workbook normal (within 2 % of span) for directly mapped points: 126 direct, 7 by ratio or offset
- **FAIL (known)** H1 PL-001 SCN-106 first alarm is the anchor TIC-6503 L within 1 min of T0: no alarm in the window (known finding F-13)
- **FAIL (known)** H2 PL-001 SCN-106 expected alarms: 0 of 7; missing ['TIC-6503 L', 'FI-6505 L', 'TIC-2402 H', 'TIC-3102 H', 'TI-2606 H', 'TI-3204A H', 'TI-3204B H']; extra none (known finding F-13)
- **PASS** H1 PL-002 SCN-101 first alarm is the anchor BS-5388 LL within 1 min of T0: first alarm BS-5388 LL at T+0.00 min
- **PASS** H2 PL-002 SCN-101 expected alarms: 8 of 8; missing none; extra ['LIC-5341 L', 'LIC-5702 L', 'PI-5137 L', 'PI-5237 L', 'PI-5437 L', 'PI-5537 L', 'TI-5603 L']
- **FAIL (known)** H1 PL-003 SCN-103 first alarm is the anchor LIC-2202A H within 1 min of T0: first alarm AI-2207A H at T+23.25 min (known finding F-10)
- **FAIL (known)** H2 PL-003 SCN-103 expected alarms: 1 of 2; missing ['LIC-2202A H']; extra ['AI-2308A H', 'II-1374 L', 'SIC-1374 L', 'TDIC-1364 L', 'TT-1394 HH'] (known finding F-10)
- **PASS** H1 PL-004 SCN-102 first alarm is the anchor TDIC-1364 L within 1 min of T0: first alarm TDIC-1364 L at T+0.25 min
- **FAIL (known)** H2 PL-004 SCN-102 expected alarms: 4 of 5; missing ['TI-1354 H']; extra ['AI-2308B H', 'EI-2306B L'] (known finding F-7)
- **PASS** H1 PL-005 SCN-104 first alarm is the anchor EI-2306B L within 1 min of T0: first alarm EI-2306B L at T+0.08 min
- **PASS** H2 PL-005 SCN-104 expected alarms: 4 of 4; missing none; extra ['AT-4410C H']
- **PASS** H1 PL-006 SCN-105 first alarm is the anchor AT-4410C H within 1 min of T0: first alarm AT-4410C H at T+0.58 min
- **PASS** H2 PL-006 SCN-105 expected alarms: 1 of 1; missing none; extra none
- **FAIL (known)** H1 PL-007 SCN-103 first alarm is the anchor LIC-2202A H within 1 min of T0: first alarm AI-2207A H at T+19.33 min (known finding F-10)
- **FAIL (known)** H2 PL-007 SCN-103 expected alarms: 1 of 2; missing ['LIC-2202A H']; extra ['AI-2308A H', 'AT-4410C H'] (known finding F-10)
- **PASS** H1 PL-008 SCN-105 first alarm is the anchor AT-4410C H within 1 min of T0: first alarm AT-4410C H at T+1.00 min
- **PASS** H2 PL-008 SCN-105 expected alarms: 1 of 1; missing none; extra none
- **PASS** H3 no alarm of a computed loop outside the placement windows: 29 alarm ON events of computed loops, 0 outside
- **FAIL** H4 SCN-103 copies PL-003 and PL-007 give the same alarm times within 1 min: 2 alarms in both; differences over 1 min: {'AI-2207A H': 3.92}; only in one: ['AT-4410C H', 'II-1374 L', 'SIC-1374 L', 'TDIC-1364 L', 'TT-1394 HH']
- **PASS** H4 SCN-105 copies PL-006 and PL-008 give the same alarm times within 1 min: 1 alarms in both; differences over 1 min: none; only in one: none
- **FAIL** H5 every computed loop ends its placement within 1 % of span of its value before the window: 8 placements x 133 loops; outside: [('PL-004', 'EI-2306B', 40.0), ('PL-004', 'AI-2308B', 28.67), ('PL-003', 'FIC-4102', 7.71), ('PL-008', 'FIC-4102', 5.28), ('PL-004', 'AT-2603', 3.8), ('PL-006', 'FIC-4102', 3.29), ('PL-005', 'FIC-4102', 3.26), ('PL-007', 'FIC-4102', 3.15), ('PL-003', 'TDIC-1364', 2.35), ('PL-004', 'FIC-4102', 1.95)] (29 in all)
- **PASS** H6 archive within 0.25 % + 5 noise sd of truth (linear interpolation): worst 2.073 % of span
- **PASS** H7 levels within 0 to 100 %: 10 level loops

**FAIL** (7 checks fail only on findings already in the decision log)
