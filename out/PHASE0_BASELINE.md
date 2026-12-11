# Phase 0 baseline, 2026-12-10

Script: `python tools/phase0_baseline.py`. Result file: `out/phase0_baseline.json`.

| Check | Result |
|---|---|
| `sim_base.json` vs `OUT_Sim_Streams` (T within 0.5 C, P within 1 kPa) | 126 of 126 streams match; none missing either way |
| FIELD flowsheet opens in DWSIM 10.3 (read-only copy in `out/work/`) | yes, 62 objects |
| CPF flowsheet opens | yes, 115 objects |
| STEAM flowsheet opens | yes, 29 objects |
| Workbook survey reruns | yes, no error |
| Runtime | pythonnet + .NET 10, DWSIM at `D:\Packages\dwsim-mcp` |

Not checked: that stream flows and enthalpies (not only T and P) match, and that DWSIM
recalculates to the stored values. Do that at the start of Phase 1.

Solver reuse: the gas solver was kept in `pf/_gas_reference/` for reference only (removed 2026-12-11). It imports gas-project
modules, uses temperature states and tracks nitrogen, so it is a structural template, not code to run.
The steam section needs a new P-h solver core.
