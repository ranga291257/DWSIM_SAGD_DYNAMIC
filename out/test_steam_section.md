# Steam section tests

- **PASS** design state: largest net flow / its scale 1.2e-06; against DWSIM streams: header T 308.02 (ref 308.02), header quality % 99.33 (ref 99.3), pad total t/h 595.95 (ref 596.0), LP steam t/h 53.04 (ref 53.0), disposal t/h 115.06 (ref 115.06), OTSG quality % 78.04 (ref 78.0)
- **PASS** hold 2 h: max drift P_hdr_kPag 1.09, P_sep3_kPag 1.04, quality3_pct 0.0379, lvl_sep3_pct 0.0194, lvl_fd_pct 0.0699, P_fd_kPag 0.0547, w_pad_total_th 0.00939, T_hdr_C 0.0083; Newton failures 0; step rejections 0
- **PASS** conservation, mass (trip run, 20 min): sum of (change in held mass - boundary flow x dt) = 0.000 kg against 261723 kg through; relative 1.9e-12
- **PASS** step: header line pack: dP/dt just after closing pads 10 %: model 4.7 kPa/s, hand calculation 4.3 kPa/s (Delta w 16.6 kg/s, V 636 m3, drho/dP 6.10e-06)
- **PASS** speed: 0.81 ms per 1 s step, 1231 times faster than real time (29 states)
- **PASS** parameter gate: 35 parameters, 19 assumed, none without unit, basis or confidence

**PASS**