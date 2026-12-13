# DWSIM_SAGD_DYNAMIC

Dynamic (pressure-flow) simulator for the fictional Blue Star SAGD facility. Sister project of
`D:\poc\dwsim_dynamic`, which proved the method on a gas well pad.

**Status (2026-12-12): Phases 0 to 7 built; Phase 7 gate passes with known findings (F-7, F-10, F-13, F-18, F-19, F-23). QA audit steps 0 to 9 done (`docs/QA_AUDIT_2026-12-11.md`).**
The as-built design is in `docs/FDS_SAGD_pf_simulator.md`. The steam equations are compiled to C on first run
(gcc from MSYS2; falls back to the CasADi interpreter, same results) and independent runs go in parallel:
`python tools/regenerate_all.py` rebuilds everything in about 2 minutes, then `python -m pytest` answers "is it green?" (unit tests and every gate).

Setup once: `python -m pip install -r requirements.txt pytest setuptools`, then `python -m pip install -e . --no-build-isolation` (makes `pf`, `models` and `tools` importable from any folder; `docs/ENVIRONMENT.md`).

## Read in this order

1. `SAGD_DYNAMIC_PLAN.md`: the plan.
2. `docs/WORKBOOK_ANALYSIS.md`: what the Blue Star workbook holds and what it lacks for
   dynamic modelling.
3. `docs/analysis/`: the survey tables behind the analysis.

## Layout

| Path | What |
|---|---|
| `SAGD_DYNAMIC_PLAN.md` | Plan, revision 1 |
| `docs/FDS_SAGD_pf_simulator.md` | Functional design specification, as built |
| `docs/WORKBOOK_ANALYSIS.md` | Workbook analysis |
| `docs/analysis/` | Generated survey tables and `summary.json` |
| `register/SAGD_DYN_Master.xlsx` | The project's working master workbook. `INP_Dyn_` sheets are added here. Starts identical to the source copy. |
| `cases/flowsheets/SAGD_DYN_*_SS.dwxml` | The three DWSIM steady-state flowsheets (FIELD, CPF, STEAM) and `SAGD_DYN_sim_base.json`, copied from the source project 2026-12-10. |
| `register/BS_SAGD_Assets_Rev2_source_copy.xlsx` | Untouched snapshot, kept only to diff against the master. |
| (snapshot detail) | Read-only copy of the source workbook, Rev2.4, taken 2026-12-10 (source commit `26f5c34`, SHA-256 starts `2336503e81ca8ccd`) |
| `tools/workbook_survey.py` | Regenerates the survey: `python tools/workbook_survey.py` |
| `models/steam_props.py` | IF97 pressure-enthalpy properties for CasADi |
| `pf/` | Steam section model, simulation, alarms, tests (the gas-project solver reference copy was removed 2026-12-11; the original stays in D:\poc\dwsim_dynamic) |
| `pf/exercise.py` | SCN-101 training exercise, three operator responses: `python pf/exercise.py`, then read `out/exercise_scn101/SUMMARY.md` |
| `out/HANDCHECK.xlsx`, `out/HANDCHECK.md` | Hand checks of every stage: simulation outputs and slide-rule style calculations as live formulas |
| `out/decision_log.md` | Decisions taken and findings, to review |
| `out/` | Test reports, SCN-101 series and historian export |

## Rules

1. `D:\mfactor\IntelX-onboarding\BS_SAGD_WIN11` is the source project. Never write there.
2. The workbook copy in `register/` is a snapshot. Refresh it deliberately, then rerun the
   survey.
3. Never invent a tag or a value. Estimates are labelled with a basis and a confidence.
4. Free DWSIM 10.3 only; local; DWSIM's own dynamic mode is not used.
5. The data is synthetic. The source project sits in a MetaFactor repository; confirm ownership
   before any result leaves this machine (plan, section 9 question 7).
