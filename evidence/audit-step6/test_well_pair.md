# Well pair tests

- **PASS** Pad 3 holds at INP_Wells rates: 9 pairs; bitumen 5100 bbl/d (workbook 5100); steam 99.9 t/h (workbook 99.9, FIC sums); max subcool drift in 1 h 0.000 C
- **PASS** small-signal subcool response: fitted dead time 316 s (workbook 300), lag 870 s (workbook 900); gain -1.45 C/Hz
- **FAIL (known)** SCN-102 expected alarms: occurred: TDIC-1364 L at 10 min, TT-1394 HH at 32 min, SIC-1374 L at 32 min, II-1374 L at 12 min; missed: TI-1354 H (peak 238 vs limit 250, 3.8 % of scale); unexpected: none (known finding F-7)
- **PASS** SCN-102 shut-in and recovery: SIF-1384 trip at 32 min; end state subcool 13.6 C, speed 46.9 Hz
- **PASS** parameter gate: 29 parameters, 11 assumed

**PASS with known findings** (1 check(s) fail only on findings already in the decision log)