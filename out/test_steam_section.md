# Steam section tests

- **PASS** design state: largest net flow / its scale 6.1e-06; against DWSIM streams: header T 308.02 (ref 308.02), header quality % 99.33 (ref 99.3), pad line quality % 97.11 (ref 98.0), BFW header kPag 12500.00 (ref 12500.0), pad total t/h 595.95 (ref 596.0), LP steam t/h 53.04 (ref 53.0), disposal t/h 115.06 (ref 115.06), OTSG quality % 78.04 (ref 78.0)
- **PASS** hold 2 h: max drift P_hdr_kPag 0.93, P_sep3_kPag 0.904, quality3_pct 0.0379, lvl_sep3_pct 0.0912, lvl_fd_pct 0.186, P_fd_kPag 0.0485, w_pad_total_th 0.00262, T_hdr_C 0.00706; Newton failures 0; step rejections 0
- **PASS** conservation, mass (trip run, 20 min): sum of (change in held mass - boundary flow x dt) = 0.000 kg against 260182 kg through; relative 6.7e-14
- **PASS** step: pipeline line pack: dP/dt of pipeline 1 just after closing the pad valves 10 %: model 3.7 kPa/s, hand calculation 3.3 kPa/s (Delta w 2.84 kg/s, V 139 m3, drho/dP 6.14e-06; model also feeds the line from the header through friction)
- **PASS** speed: 0.32 ms per 1 s step, 3092 times faster than real time (42 states); model functions: F cached, J cached, out cached
- **PASS** compiled model equals interpreted model: largest relative difference in F, J and outputs over 200 random states: 0.0e+00
- **PASS** parameter gate: 61 parameters, 13 assumed, none without unit, basis or confidence

**PASS**