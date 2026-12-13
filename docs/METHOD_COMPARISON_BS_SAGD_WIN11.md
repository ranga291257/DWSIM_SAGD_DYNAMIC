# Two ways to make a SAGD historian: scripted response (BS_SAGD_WIN11) and dynamic simulation (this project)

| | |
|---|---|
| Date | 11 Dec 2026; revised 12 Dec 2026 for decisions D-56 to D-70 (section 8) |
| Compares | `D:\mfactor\IntelX-onboarding\BS_SAGD_WIN11` (read only; nothing written there) with this project, `D:\poc\DWSIM_SAGD_DYNAMIC` |
| Sources read | BS_SAGD_WIN11 `README.md`, `scripts/historian.py` (signal model and gates H1 to H7), `scripts/scenarios.py` (capsule windows, gates G1 to G4), `BS_SAGD_Assets_Rev2.xlsx` sheets `INP_Response_Paths` and `INP_DOE` (read only). This project: `docs/FDS_SAGD_pf_simulator.md`, `out/decision_log.md`, `pf/run_historian.py`, `pf/build_historian.py` |
| Status | Review of the first comparison given in conversation (corrections in section 6), brought up to date with this project on 12 Dec 2026 (changes in section 8) |

## 1. The two methods in one paragraph each

**BS_SAGD_WIN11: steady-state DWSIM, one case per scenario, dead time and first-order lag added on top.**
DWSIM solves a base case and one steady-state case per scenario (`INP_DOE`: six cases, DOE-000 and DOE-101, 102,
103, 104, 106, each changing one or two workbook inputs). For every tag, the scenario's contribution is the
difference between its case and the base case. That difference is applied through a ramp of the step duration,
then a dead time θ and a first-order lag τ, and added to the baseline (normal + drift + sine / OU noise). θ and τ
come from `INP_Response_Paths`: 18 rows matched on the **tag name** by regular expression. Ten rows name tag groups
(for example `^TDIC-1\d{3}$` 300 s / 900 s); seven are defaults by instrument type; the last is a catch-all. Direct
STEP / RAMP / STATE moves in `INP_Scenario_Steps` set a tag's trajectory outright. Controller output is algebraic,
`OP = op_normal + op_gain × 100 × (PV − normal) / span`. Levels are the exception: they integrate in − out of their
flows (`inventory.py`), and level controllers run a PI that trims a real outflow. Trips, equipment states and
operator changes are scripted events. 5 s scan, swinging-door archive, 1,789 points, about 2 min for the full
historian on 16 cores.

**This project: one coupled dynamic simulation.**
The plant is integrated at dt = 1 s. Steam section: implicit Euler with Newton on 42 unknowns and IAPWS-IF97
properties. Field, oil treating, water and glycol: lumped mass / heat balances, explicit Euler. Controllers are PI
loops with limits and cascades (for example TDIC to ESP speed), with burner management and SIF trips in the model.
Only the initiating event of each scenario and the operator actions (alarm-anchored hooks) are imposed; how far
and how fast each tag moves, which alarms fire and how the plant recovers are results. 391 points (219 loops) are
computed; the other points of the 1,789 are copied from the scripted historian (Phase 7). Of the 391, 140 points
(86 loops) replace scripted copies that contradicted the model by more than 2 % of scale (D-69). Every scenario
starts from a stored normal steady state, loaded 2 h before its initiating event (D-53). The 120-day run takes
about 28 s per simulated day on one core (56 min), or about 4.1 min in nine parallel pieces cut at those loads, with a 5 s step on quiet days (D-70, D-71).
One training exercise exists: the SCN-101 OTSG trip with the pad steam cut at T+6 min, T+12 min or never
(`pf/exercise.py`, FDS section 9.1).

## 2. Point by point

| # | Point | BS_SAGD_WIN11 | This project | Better, and why |
|---|---|---|---|---|
| 1 | Cause of an alarm | The scenario moves a value past its limit; gate H2 requires every expected alarm and G2 / H1 require the T0 anchor to be first. The alarm story is an input | An alarm fires only if the plant model reaches the limit | **This project.** An alarm that was written in cannot confirm the story |
| 2 | Shape of a transient | Every tag matching a pattern has the same θ and τ, whatever the upset and wherever it starts (the response of `PIC-5601` to an OTSG trip and to a pad change is the same 0 s / 120 s lag). One shape: delay then first-order | The shape comes from volumes, valve characteristics and controller tuning. Gives overshoot, inverse response, oscillation and responses that differ by cause | **This project** |
| 3 | Nonlinearity and interaction | Contributions add (superposition). The size of a move comes from a steady-state difference, so it is exact at the end state, but nothing limits it on the way: no valve hits its stop, no controller winds up, one tag's move does not change another's | Valve and speed limits, controller saturation, SIF trips, burner relight and separator inventory interact as they happen | **This project** |
| 4 | End states | Each scenario end state is a full DWSIM steady state: mass, heat and phase equilibrium balance exactly | Starts from the DWSIM design (Phase 6 KPIs within 0.04 % of the workbook). The end state of an upset is the model's own, with lumped models outside the steam section | **BS_SAGD_WIN11, for end states only**, because it uses the full flowsheet |
| 5 | Conservation during the transient | Levels and their flows close a volume balance (gate H7). Pressures, temperatures and the flows not tied to a level move independently | Steam section conserves mass and energy every step; other sections are lumped balances, so pressure, flow and temperature stay consistent with each other | **This project** |
| 6 | Controllers | Level loops: PI on the inventory model. Other loops: OP is an algebraic function of the PV deviation; SP moves only by scripted operator changes | Every loop is a PI with limits; cascades act in the model; the operator hooks change set points when an alarm occurs. **Limit:** the 120-day historian does not deliver the simulated OP; its OP is calculated from the PV as in the source, and has the wrong direction for PIC-5601 (F-21). Only the exercise sample carries the simulated SP and OP (D-59) | **This project** in the model and the exercise sample; **equal** in the 120-day historian, where OP is algebraic in both |
| 7 | Trips and equipment states | Scripted events (TRIP, EQUIPMENT_STATE), with their effect on tags written as steps | The SIF and burner logic trip on the simulated values; their effect follows from the model. Since D-64 / D-65: cooling water after an OTSG trip, coil water inventory, the level trips SIF-5x86 and SIF-5781, and a start-up override, so OTSG-3 relights and is at load at T+130 | **This project** |
| 8 | Delivering the workbook's expected alarms | All of them, by construction | Not all: F-7 (SCN-102 TI-1354 H missed by 3.8 % of scale), F-10 (SCN-103 LIC-2202A H missed, extra AI-2308A H), F-13 (SCN-106, none of 7 alarms; the coolers cannot freeze as specified), F-23 (SCN-101, 7 of 8: LIC-5702 H no longer occurs after the drum level retune the owner accepted, D-61) | **BS_SAGD_WIN11** when the deliverable must match the workbook story. **This project** when the question is whether the story can happen: these findings are things the workbook owner needs to know (for example the 227 °C ESP winding normal is 2 °C above the fluid and looks like a placeholder) |
| 9 | Repeated copies of a scenario | Same alarm times at every copy (gate H4) | Since D-53 every copy starts from the same stored steady state, so the underlying response is identical (SCN-103 copies 0.0000 % of span apart). Only the ambient of the date and instrument noise differ: AI-2308A H grazes its limit and fires 1.67 min apart (F-18). The field-rate drift has been off since D-53 (found in D-70) | **Equal** for the answer key. The price in this project is that a scenario no longer inherits what an earlier one left |
| 10 | Speed | About 2 min, 16 workers. A tag's trajectory does not depend on any other tag, so tags compute in parallel | About 4.1 min on 8 cores (56 min on one core at 1 s). A time-stepped coupled model must run in order; the run is cut only where the plant is reset to the stored steady state, 2 h before each scenario | **BS_SAGD_WIN11** |
| 11 | Coverage | All 1,789 points | 391 computed points (219 loops); the other 1,398 copied from the scripted historian. Still scripted: OTSG burner fuel pressure, air flow, fan and stack temperature, flows after disposal tank T-4701, WAC and after-filter flows | **BS_SAGD_WIN11** |
| 12 | Adding or changing a scenario | Rows in the workbook and the scenario generator page; gates G1 to G4 check it before any build. No code | An initiating event and hooks in code; sometimes new model detail (SCN-106 would need a maldistributed cooler bundle) | **BS_SAGD_WIN11** |
| 13 | Traceability | Every value traces to workbook rows (normal, DOE difference, θ, τ, noise) | Traces through the FDS, assumptions register, hand checks and decision log; a value is the result of many parameters | **BS_SAGD_WIN11** |
| 14 | New what-if questions (second trip during an upset, sticking valve, different tuning) | Only through new DOE cases and steps, and the response shape stays the table's | Run them. Example: the SCN-101 exercise, where the lowest header pressure is 8,085 kPag with the cut at T+6, 7,118 at T+12 and 5,406 with no cut | **This project** |
| 15 | What the assumptions are | Behaviour: θ and τ per tag group (stated as "Basis", for example "Five OTSG trains plus header volume"). An owner rarely has these numbers | Physical: volumes, line sizes, residence times, valve sizes, tuning (`docs/ASSUMPTIONS_REVIEW.md`, with confidence ratings). An owner can look these up on datasheets | **This project**, because its assumptions can be checked against documents |
| 16 | Use as training or test data for analytics | Patterns are clean and repeatable; a model trained on it may learn the table's θ and τ rather than plant behaviour | Responses are coupled and depend on plant state | **This project** for realism; **BS_SAGD_WIN11** for an exact, known answer key |
| 17 | Engineering and test maturity | 258 tests, delivery pipeline, Neo4j knowledge graph, demo tooling | Phase gates that stop on a failed or stopped check (F-22), 12 golden hashes, hand checks (52 OK, 1 CHECK), 48 pytest tests, installable package. No delivery pipeline, knowledge graph or demo front end | **BS_SAGD_WIN11**, by a smaller margin |
| 18 | Operator action | Scripted steps; the outcome is the same whatever the operator does and whenever | The action list is an input and the outcome follows from it (row 14). Since D-73 and D-80 the actions also come live from an operator page, at 1 to 300 times real time; no scoring, no DCS link | **This project** |

## 3. Verdict

Neither method is better overall; they answer different questions.

- **BS_SAGD_WIN11** is the better *product*. It is fast and complete, and every value traces to a workbook row. It
  guarantees the scenario story, which makes it the right tool for demos, onboarding, an AI test set with a known
  answer key, and scenarios that can be added without code.
- **This project** is the better *physics*. It wins wherever the question is "would the plant actually do this?":
  transient shape, interaction, saturation, controllers, trips and conservation. It also checks the workbook. It
  has found three scenarios where the scripted story does not hold as specified (F-7, F-10, F-13), which the
  scripted method cannot find because it builds the story in. It has also found two things about the plant itself:
  the flash drum level tuning dated from a larger drum (D-58, D-61), and OTSG-3 cannot relight after a trip without
  a start-up override of its separator level trip (F-24, D-65).

Counting the rows: this project is better on 10 points (1, 2, 3, 5, 6, 7, 14, 15, 16, 18), BS_SAGD_WIN11 on 6 (4,
10, 11, 12, 13, 17), one is equal (9) and one depends on the use (8). The count matters less than the kind of point. BS_SAGD_WIN11 wins on
speed, coverage and ease of use; this project wins on whether the data is physically right.

## 4. Using the two together

1. **Hybrid historian (built).** Phase 7 already takes the 391 computed points from this project and the other
   points from BS_SAGD_WIN11, in BS_SAGD_WIN11's delivery format (`pf/build_historian.py`), and compares the two
   (`pf/compare_scripted.py`, `out/COMPARISON.md`). Scripted points that repeat or add up to a model value and
   differed from it by more than 2 % of scale now come from the model (D-69).
2. **Calibrate the θ / τ table from the model (done 11 Dec 2026, repeated 12 Dec 2026: `pf/theta_tau.py`, `out/THETA_TAU.md`, change list P-6).** Step each scenario's initiating event in
   this model and fit a dead time and first-order lag to each computed tag. The result is a θ / τ per tag *and per
   cause*, set beside the 18 rows of `INP_Response_Paths`. BS_SAGD_WIN11 keeps its 2-minute build and gains timing
   with a physical basis. Where one first-order lag fits poorly (inverse response, oscillation), the fit residual
   says so. The output is a proposal in the change list for the workbook owner; this project never writes to
   the source workbook. The repeat of 12 Dec 2026 rejects fits whose τ sits at the upper bound: 28 tags are
   proposed, not the 37 of 11 Dec (D-67).
3. **Feed the findings back.** F-7, F-10 and F-13 go to the workbook owner as questions on alarm limits and
   scenario design (already in `out/decision_log.md` and the FDS, section 10).

## 5. Limits of this comparison

- BS_SAGD_WIN11 was read from its README, two module docstrings and two workbook sheets, not run here. Its timing
  (about 2 min on 16 cores) is the figure its README states.
- This project's 120-day timing is from the runs of 12 Dec 2026: 56.2 min on one core (D-68), 11.8 min in nine
  parallel pieces with identical output (D-70).
- The exercise case with no pad steam cut is a trend only: no low-pressure protection is modelled.
- Heat returned by the furnace lining and stored in the tube steel after a trip is not modelled (F-25).
- Neither method has been compared with measured plant data; both are synthetic. "Better physics" means more
  consistent with conservation and control behaviour, not shown to match a real plant.

## 6. Corrections made in review

The first version, given in conversation, was checked against the sources listed above. Changes:

| First version said | Review found | Effect |
|---|---|---|
| θ and τ belong to response *paths* | Matched on the tag name (18 rows, mostly instrument-type defaults); the same tag lags the same way for any cause | Strengthens point 2 |
| "DOE" cases | Six single cases, one per scenario (one or two inputs changed each); not a sampled design of experiments | Wording in section 1 |
| All controller outputs are algebraic | Level loops run a PI on the inventory model; other loops are algebraic | Point 6 now "equal for levels" |
| Conservation only for levels | Levels close a volume balance checked daily (H7) | Point 5 wording |
| No trips | Trips and equipment states exist as scripted events | Point 7 added |
| Ours about 60 min | About 34 s per day, about 68 min for 120 days | Point 10 |
| (missing) | Test and delivery maturity | Point 17 added, for BS_SAGD_WIN11 |

## 7. Use for demonstration and operator training

| Use | Take it from | Why |
|---|---|---|
| Demonstration of cause and effect | This project, SCN-101 exercise, model points only | Same trip, three operator timings, three outcomes (row 14). Carries the simulated SP and OP |
| Familiarisation of operators | This project: exercise reports and the videos narrated from recorded events (D-60) | The sequence shown is what the model did, not what the workbook expected |
| Scored practice | This project, after scoring is added | Live operator input with pause, restore and replay exists (D-73, D-80); a scoring rule does not |
| Qualified training on the plant's control system | Neither | Needs the project's DCS logic and graphics connected to a dynamic model. This project can serve as an independent check of that model |
| Full 1,789-point historian, analytics test set with a known answer key, scenarios added without code | BS_SAGD_WIN11, or the hybrid historian | Rows 10 to 13 |

All six scenarios have an operator station since 13 Dec 2026 (D-80, FDS section 9.3). For use with operators: SCN-101 and
SCN-104 are ready; SCN-102 and SCN-103 are usable with their missing alarm stated (F-7, F-10); SCN-105 for familiarisation
only (the beds are not coupled); SCN-106 for learning the controls only (F-13). `out/exercise_scn101/placements.md` rates
the eight placements of the historian.

Do not teach from OP in the 120-day historian of either method (row 6, F-21).

## 8. Changes in the revision of 12 Dec 2026

| Row or section | 11 Dec 2026 | Now | Decision |
|---|---|---|---|
| 1, and row 11 | 391 points computed | Same count; 140 of them replace scripted copies that contradicted the model | D-69 |
| 6 | "This project for most loops" | OP in the 120-day historian is algebraic in both methods; simulated OP only in the exercise sample | F-21, D-59 |
| 7 | Trips on simulated values | Adds trip cooling, coil inventory, level trips, start-up override; restart works | D-64, D-65 |
| 8 | Three findings | Adds F-23 (SCN-101, 7 of 8 alarms, intended) | D-61 |
| 9 | Copies differ; depends on the use | Copies start from one stored state; equal | D-53, F-18 |
| 10 | 68 min on one core | 56 min on one core, 12 min in nine pieces, 4.1 min with a 5 s step on quiet days | D-70, D-71 |
| 14 | "Run them" | SCN-101 exercise as the example | D-56 |
| 17 | No unit test suite | 48 tests; gates stop on a failed check | F-22 |
| 18 | (missing) | Operator action row added | D-56 |
| 4, item 2 | 37 tags proposed | 28 tags proposed | D-67 |
| 7 | (missing) | Use for demonstration and operator training | |
