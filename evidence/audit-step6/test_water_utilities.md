# Water and utilities tests

- **PASS** glycol loop hold 2 h: supply 40.00 C, return 75.00 C, flow 900 m3/h, skim 85.00 C
- **PASS** SCN-105 expected alarms: AT-4410C H at 15 min (value 0.53); extra: none
- **PASS** SCN-105 ends at baseline: C 0.10, D 0.10 mg/L, C in service True
- **FAIL (known)** SCN-106 expected alarms: occurred: ; missing: ['TIC-6503 L', 'FI-6505 L', 'TIC-2402 H', 'TIC-3102 H', 'TI-2606 H', 'TI-3204A H', 'TI-3204B H'] (known finding F-13)
- **PASS** parameter gate: 26 parameters, 17 assumed

**PASS with known findings** (1 check(s) fail only on findings already in the decision log)