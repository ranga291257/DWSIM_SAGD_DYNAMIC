# Phase 6 coupled plant

- **PASS** plant KPIs at steady state within 1 % of the workbook: bitumen_bbld 3e+04 (workbook 3e+04, 0.00 %), steam_cwe_m3d 1.43e+04 (workbook 1.43e+04, 0.00 %), SOR 2.999 (workbook 3, 0.04 %), pw_recycle_frac 0.8977 (workbook 0.8979, 0.03 %), makeup_per_steam 0.1246 (workbook 0.1246, 0.00 %)
- **PASS** coupled hold 6 h: max drift P_hdr_kPag 0.843, water_T3501_lvl_pct 2.11e-08, water_T4501_lvl_pct 0.0117, oil_lic_pct_A 1.2e-07, wp1304_subcool_C 8.16e-11, SOR 1.27e-05
- **PASS** SCN-000 3 days (ambient -24 +-7 C, field rate OU 1 %): alarms: none; mean KPIs: bitumen_bbld 0.76 %, steam_cwe_m3d 0.00 %, SOR 0.73 %, pw_recycle_frac 0.06 %; make-up mean 1895 m3/d against 1896 from the water balance (makeup per steam 6.3 % off design, as it must be: it balances a -0.73 % change in produced water); field rate range -2.3 to +0.8 %; BFW tank 59.7-60.4 %; glycol supply 36.1-40.4 C; 291 s wall
- **PASS** SCN-101 on the coupled plant: expected found 8 of 8; missing none; extra {'PI-5137 L': 6, 'PI-5237 L': 6, 'PI-5437 L': 6, 'PI-5537 L': 6, 'LIC-5341 L': 123, 'LIC-5702 L': 125}; BFW tank 59.0-60.4 %, Pad 3 WP-1304 subcool min 13.5 C, bitumen min 29736 bbl/d
- **FAIL (known)** SCN-102 on the coupled plant: expected found 4 of 5; missing ['TI-1354 H'], known finding TI-1354 H (F-7); extra none; BFW tank 59.8-60.1 %, Pad 3 WP-1304 subcool min 0.0 C, bitumen min 29398 bbl/d
- **FAIL (known)** SCN-103 on the coupled plant: expected found 1 of 2; missing ['LIC-2202A H'], known finding LIC-2202A H (F-10); extra {'AI-2308A H': 66}; BFW tank 59.7-60.2 %, Pad 3 WP-1304 subcool min 13.5 C, bitumen min 29999 bbl/d
- **PASS** SCN-104 on the coupled plant: expected found 4 of 4; missing none; extra none; BFW tank 60.0-60.0 %, Pad 3 WP-1304 subcool min 13.5 C, bitumen min 29999 bbl/d

**PASS with known findings** (2 scenario(s) miss only alarms already explained in the decision log; 293 s wall, parallel)