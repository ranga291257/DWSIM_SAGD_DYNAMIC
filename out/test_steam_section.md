# Steam section tests

- **PASS** design state: largest net flow / its scale 1.2e-06; against DWSIM streams: header T 308.02 (ref 308.02), header quality % 97.63 (ref 98.0), pad total t/h 595.95 (ref 596.0), LP steam t/h 53.04 (ref 53.0), disposal t/h 115.06 (ref 115.06), OTSG quality % 78.04 (ref 78.0)
- **PASS** hold 2 h: max drift P_hdr_kPag 0.975, P_sep3_kPag 0.94, quality3_pct 0.0379, lvl_sep3_pct 0.0176, lvl_fd_pct 0.0678, P_fd_kPag 0.0459, w_pad_total_th 0.00579, T_hdr_C 0.0074; Newton failures 0; step rejections 0
- **PASS** conservation, mass (trip run, 20 min): sum of (change in held mass - boundary flow x dt) = 0.000 kg against 259283 kg through; relative 4.9e-14
- **PASS** step: header line pack: dP/dt just after closing pads 10 %: model 3.5 kPa/s, hand calculation 3.1 kPa/s (Delta w 16.6 kg/s, V 850 m3, drho/dP 6.21e-06)
- **PASS** speed: 0.85 ms per 1 s step, 1170 times faster than real time (29 states)
- **PASS** parameter gate: 47 parameters, 20 assumed, none without unit, basis or confidence

**PASS**