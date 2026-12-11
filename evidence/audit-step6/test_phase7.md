# Phase 7 historian gate

- **PASS** format (delivery/deliv reader): 120 day files for 120 days, 2,577,553 rows, header exact, ISO time with -07:00, day matches file, sorted, 7 fields, Quality {'Good': 2576660, 'Uncertain_EngineeringUnitsExceeded': 893}
- **PASS** STAMP historian_sha256 (source content hash): 856587b17fc8fc7d
- **PASS** Q1 every point has archived values: 1789 of 1789 points
- **PASS** model design value = workbook normal (within 2 % of span) for directly mapped points: 126 direct, 7 by ratio or offset
- **FAIL (known)** H1 PL-001 SCN-106 first alarm is the anchor TIC-6503 L within 1 min of T0: no alarm in the window (known finding F-13)
- **FAIL (known)** H2 PL-001 SCN-106 expected alarms: 0 of 7; missing ['TIC-6503 L', 'FI-6505 L', 'TIC-2402 H', 'TIC-3102 H', 'TI-2606 H', 'TI-3204A H', 'TI-3204B H']; extra none (known finding F-13)
- **PASS** H1 PL-002 SCN-101 first alarm is the anchor BS-5388 LL within 1 min of T0: first alarm BS-5388 LL at T+0.00 min
- **PASS** H2 PL-002 SCN-101 expected alarms: 8 of 8; missing none; extra ['LIC-5341 L', 'LIC-5702 L', 'PI-5137 L', 'PI-5237 L', 'PI-5437 L', 'PI-5537 L', 'TI-5603 L']
- **FAIL (known)** H1 PL-003 SCN-103 first alarm is the anchor LIC-2202A H within 1 min of T0: first alarm AI-2207A H at T+19.75 min (known finding F-10)
- **FAIL (known)** H2 PL-003 SCN-103 expected alarms: 1 of 2; missing ['LIC-2202A H']; extra ['AI-2308A H'] (known finding F-10)
- **PASS** H1 PL-004 SCN-102 first alarm is the anchor TDIC-1364 L within 1 min of T0: first alarm TDIC-1364 L at T+0.25 min
- **FAIL (known)** H2 PL-004 SCN-102 expected alarms: 4 of 5; missing ['TI-1354 H']; extra none (known finding F-7)
- **PASS** H1 PL-005 SCN-104 first alarm is the anchor EI-2306B L within 1 min of T0: first alarm EI-2306B L at T+0.08 min
- **PASS** H2 PL-005 SCN-104 expected alarms: 4 of 4; missing none; extra none
- **PASS** H1 PL-006 SCN-105 first alarm is the anchor AT-4410C H within 1 min of T0: first alarm AT-4410C H at T+0.67 min
- **PASS** H2 PL-006 SCN-105 expected alarms: 1 of 1; missing none; extra none
- **FAIL (known)** H1 PL-007 SCN-103 first alarm is the anchor LIC-2202A H within 1 min of T0: first alarm AI-2207A H at T+18.75 min (known finding F-10)
- **FAIL (known)** H2 PL-007 SCN-103 expected alarms: 1 of 2; missing ['LIC-2202A H']; extra ['AI-2308A H'] (known finding F-10)
- **PASS** H1 PL-008 SCN-105 first alarm is the anchor AT-4410C H within 1 min of T0: first alarm AT-4410C H at T+0.67 min
- **PASS** H2 PL-008 SCN-105 expected alarms: 1 of 1; missing none; extra none
- **PASS** H3 no alarm of a computed loop outside the placement windows: 29 alarm ON events of computed loops, 0 outside
- **FAIL (known)** H4 SCN-103 copies PL-003 and PL-007 give the same alarm times within 1 min: 2 alarms in both; differences over 1 min: {'AI-2308A H': 1.67}; only in one: none; AI-2308A truth differs by 0.0000 % of span between copies (known finding F-18)
- **PASS** H4 SCN-105 copies PL-006 and PL-008 give the same alarm times within 1 min: 1 alarms in both; differences over 1 min: none; only in one: none
- **FAIL (known)** H5 every computed loop ends its placement within 1 % of span of its value before the window: 8 placements x 133 loops; outside (placement, loop, % at window end, % 24 h later): [('PL-003', 'FIC-4102', 2.32, 0.0), ('PL-007', 'FIC-4102', 2.32, 0.0), ('PL-002', 'FIC-4102', 1.58, 0.67), ('PL-004', 'FIC-4102', 1.36, 0.0)] (known finding F-19)
- **PASS** H6 archive within 0.25 % + 5 noise sd of truth (linear interpolation): worst 2.391 % of span
- **PASS** H7 levels within 0 to 100 %: 10 level loops

**PASS with known findings** (9 checks fail only on findings already in the decision log)
