# Gas project solver, for reference only

Copied 2026-12-10 from D:\poc\dwsim_dynamic\pf. NOT runnable here: imports pf.network, pf.data_gap,
pf.doe, which were not copied. Gas-specific parts: temperature as the energy state, nitrogen
tracking, gas/condensate/water vessel split, neural-network properties for every fluid.
Reuse the structure (implicit Euler + Newton, CasADi Jacobian, controllers between steps,
step rejection), not the code. Steam sections need P-h states (plan 3.1).
