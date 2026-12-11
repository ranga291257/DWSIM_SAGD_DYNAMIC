# Steam property test (CasADi IF97 vs iapws)

- Tsat error, 200 points: max 0.00e+00 K
- 10,000 points (13 s): 5,000 random, 5,000 within +-2 kJ/kg of a saturation line
  - random: density rel. error max 8.72e-14, 99th pct 1.51e-14; T error max 0.000 K
  - band: density rel. error max 7.83e-03, 99th pct 1.42e-03; T error max 0.015 K
  - outside bands: density rel. error max 1.70e-13; inside bands: max 7.83e-03
- Derivatives vs iapws finite difference, 390 points away from saturation (>20 kJ/kg): worst relative error 2.59e-04; 0 of 1170 above 2 %
- Smoothness across both bands, 25 pressures: largest step in d(rho)/dh between 0.005 kJ/kg samples 1.70e-02 of its range (a kink would show as order 1e-1)
- Speed: 37 us per property call (python overhead included)

**PASS**