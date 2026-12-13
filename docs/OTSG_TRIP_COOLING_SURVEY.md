# Tube cooling after an OTSG trip: survey and proposal

12 Dec 2026. Question: after the burner trips, how long must water keep flowing through the tubes, and where does it go?
Status: **approved and in the model since 12 Dec 2026 (D-64, D-65). The flow and time are still estimates. Lining heat itself is not in the model (F-25).**

## Answer

1. **Keep the water flowing after a trip.** The hot lining keeps heating the tubes after the fuel is shut. Published patents and training texts agree.
2. **It does not need full cooling flow for the whole outage.** About 30 min at 26 t/h per pass, then about 10 t/h per pass, is enough by hand check, even with a brick lining.
3. **The lining type decides how serious a dry tube is.** With ceramic fibre the heat is small. With dense brick a dry tube comes close to the P22 limit. We do not know our lining.
4. **No public OTSG manual was found that gives the flow or the time.** The vendor manual must confirm both.

## What the sources say

| Point | Source |
|---|---|
| After loss of power, hot refractory keeps making steam. Tubes left without water may be damaged. Cure: enough stored water, or a small separately powered pump. Safe below about 500 °C. These are fluid-bed boilers, which store much more heat than an OTSG | [US8047162B2](https://patents.google.com/patent/US8047162B2/en), [US9989244B2](https://patents.google.com/patent/US9989244B2/en) |
| Carbon steel tubes cannot run dry; alloy 800/825 tubes can (heat recovery type OTSG). Left-over heat boils the remaining water away | [IST paper WP0602](https://otsg.com/ist-uploads/2019/09/WP0602.pdf) |
| Only the water keeps tubes below furnace temperature. Carbon steel loses strength quickly above 427 °C (800 °F) | [National Board](https://www.nationalboard.org/PrintPage.aspx?pageID=238) |
| Fired heater with tube flow lost **while firing**: tubes reached 1,710 °F (932 °C) and burst. The flow meter still read normal because the flow was diverted after it | [CSB, Marathon Martinez](https://www.csb.gov/assets/1/6/marathon_martinez_2025-03-12_forpublication.pdf) |
| Tubes bow from uneven heating and low flow | [E2G](https://e2g.com/industry-insights-ar/midstream-fired-heater-reliability-and-best-practices/) |
| Do not put cold water on dry, overheated tubes: keep the fuel off and let them cool | [Boiler operator guide](https://open-exam-prep.com/study-guides/mt-boiler-operator/combustion-safeguards-emergency-procedures/boiler-emergency-procedures) (training text) |
| Common fired heater lining: ceramic fibre on the walls, firebrick on the floor and near the burner | [Fired heater guide](https://www.esteemprojects.com/library/guidelines-for-fired-heater-design/index.html) |
| The OTSG lining radiates to the back of the tubes | [OTSG furnace study](https://www.mdpi.com/2305-7084/6/2/23) |
| Once-through power boilers keep a minimum flow (about 30 %) and drain the separator to a flash tank | [US4068475A](https://patents.google.com/patent/US4068475), [feedwater paper](https://www.researchgate.net/publication/271398964_Discussion_of_Ultra-supercritical_Units_Feed_Water_Control_Strategy) |
| SAGD reference plant: separator water goes to blowdown flash, then disposal. Nothing on trips | [COSIA reference report](https://oilsandsalliance.ca/wp-content/uploads/2025/10/GHG-EPA-COSIA-SAGD-Reference-Facilities-Report-180816CAN_DMS_1011603216.2_Redacted-2_with-advisory.pdf) |

## Hand check of the lining heat

`python tools/handcheck_lining.py`. Heat conduction through the wall, radiation to the back of the radiant tubes, no purge air
cooling. Radiant lining 509 m², radiant tube steel 74 t. Lining types, thickness and the 900 to 1,000 °C hot face are **assumed**.

| Lining (assumed) | Heat in first hour, MW | Water needed, no boiling, t/h per pass | Hottest tube if dry from the start, °C |
|---|---|---|---|
| Ceramic fibre, 200 mm | 0.5 to 0.6 | 1 | 363 to 371 |
| Insulating brick, 230 mm | 1.8 to 2.2 | 3 | 473 to 504 |
| Dense brick, 230 mm | 4.2 to 5.1 | 6 to 7 | 555 to 603 |

Tube limit: P22 is used up to about 560 to 595 °C ([forum discussion of the code tables](https://www.eng-tips.com/threads/maximum-temperature-for-a-335-p22.448825); confirm in ASME II-D).

- Water at 26 t/h per pass, heated from 175 to 312 °C, takes away 17.8 MW. At 10 t/h per pass it takes away 6.8 MW, above the worst case in the table.
- The first few minutes are higher, up to about 25 MW for an instant. Full cooling flow must therefore come first.
- Bowing needs no overheating. A 50 °C difference across an NPS 4 tube bows a 5 m span by about 19 mm.
- The hottest local spot will be above these averages. This is an order-of-magnitude check, not a design.

## Proposal for the model

| Item | Now | Proposed | Basis |
|---|---|---|---|
| Trip to T+30 min | 26 t/h per pass | 26 t/h per pass | Workbook CE-H5-001 |
| T+30 min to just before purge | 26 t/h per pass | 10 t/h per pass | Hand check; 26 % of design, near the 25 % minimum in the model |
| Purge and light-off | 26 t/h per pass | back to 26 t/h per pass before purge | Must be above the 20 t/h low-low flow trip before fuel can open |
| Zero flow while furnace is hot | not prevented | not allowed; logged as a fault if it happens | Sources above |
| Flow lost and tubes dry | not modelled | no water and no fuel until tube skin is cool | Training text; needs a site limit |
| Water route | separator 3 to V-5701 | same: V-5701, coolers, then T-3501 or disposal | Power boiler and SAGD practice |

Effect on V-5701: inflow falls from about 254 to 190 t/h, against its 185 t/h rating. The first 30 min still exceed the rating; with LIC-5702 at 2 min the level peaks at 71 % (model with coil water storage).
Low pass flow alarms (25 t/h) will stand during the 10 t/h period. They should be shown, not hidden.

Then, in the same change: water storage in the coil, and the separator 3 and V-5701 level trips (F-20).

## Needed from the plant or vendor

1. Cooling flow and time after a trip, from the OTSG manual.
2. Lining type and thickness in the radiant section.
3. Tube skin temperature below which water may be stopped, and above which it must not be put back.
4. What feeds the tubes if BFW pumps lose power.
