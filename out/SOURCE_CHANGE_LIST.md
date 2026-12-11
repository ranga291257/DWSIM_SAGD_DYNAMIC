# Change list for the source workbook

Generated 2026-12-11 from `register/SAGD_DYN_Master.xlsx` (sheet DYN_Change_Log). The source workbook is at Rev2.4; this project never writes to it. Apply by hand, or not at all: every item is independent.

- 77 row-level changes in 15 groups, already applied to this project's master (section 1)
- 5 new sheets of dynamic data (section 2)
- 5 proposals from the findings, for the owner to decide (section 3)
- 16 drafted REF_Change_Log rows (section 4)

## 1. Changes applied in the project master

| ID | Kind | Sheet | Row key | Field | Old | New | Confidence |
|---|---|---|---|---|---|---|---|
| DYN-001 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SSEP:001, Property ID=inside_diameter | inside_diameter |  | 1219 mm | derived |
| DYN-001 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SSEP:001, Property ID=tan_tan_length | tan_tan_length |  | 3048 mm | derived |
| DYN-001 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SSEP:001, Property ID=volume | volume |  | 3.56 m³ | derived |
| DYN-001 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SSEP:001, Property ID=orientation | orientation |  | vertical — | derived |
| DYN-003 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SEP:008, Property ID=inside_diameter | inside_diameter |  | 1311 mm | derived |
| DYN-003 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SEP:008, Property ID=tan_tan_length | tan_tan_length |  | 5700 mm | derived |
| DYN-003 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SEP:008, Property ID=volume | volume |  | 7.69 m³ | derived |
| DYN-003 | ADDED | INP_Property_Values | Subject=DT:STAT.PV.SEP:008, Property ID=orientation | orientation |  | vertical — | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5141 | Holdup per 100 % | 5 | 0.97 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5141 | Basis | OTSG HP separator: BFW in, steam out, blowdown LV holds the level (5 t over the span, assu | OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the | derived |
| DYN-005 | CHANGED | INP_Instruments | Loop tag=LIC-5141 | Notes |  | LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5104 (4.0 ft ID x 10.0 ft T/ | derived |
| DYN-006 | CHANGED | INP_Instruments | Loop tag=LT-5186 | Notes |  | SIF-5186 level trip on V-5104: same 0.3 to 1.5 m range as LIC-5141; LL 10 % = 0.42 m, HH 9 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5241 | Holdup per 100 % | 5 | 0.97 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5241 | Basis | OTSG HP separator: BFW in, steam out, blowdown LV holds the level (5 t over the span, assu | OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the | derived |
| DYN-005 | CHANGED | INP_Instruments | Loop tag=LIC-5241 | Notes |  | LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5204 (4.0 ft ID x 10.0 ft T/ | derived |
| DYN-006 | CHANGED | INP_Instruments | Loop tag=LT-5286 | Notes |  | SIF-5286 level trip on V-5204: same 0.3 to 1.5 m range as LIC-5241; LL 10 % = 0.42 m, HH 9 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5341 | Holdup per 100 % | 5 | 0.97 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5341 | Basis | OTSG HP separator: BFW in, steam out, blowdown LV holds the level (5 t over the span, assu | OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the | derived |
| DYN-005 | CHANGED | INP_Instruments | Loop tag=LIC-5341 | Notes |  | LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5304 (4.0 ft ID x 10.0 ft T/ | derived |
| DYN-006 | CHANGED | INP_Instruments | Loop tag=LT-5386 | Notes |  | SIF-5386 level trip on V-5304: same 0.3 to 1.5 m range as LIC-5341; LL 10 % = 0.42 m, HH 9 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5441 | Holdup per 100 % | 5 | 0.97 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5441 | Basis | OTSG HP separator: BFW in, steam out, blowdown LV holds the level (5 t over the span, assu | OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the | derived |
| DYN-005 | CHANGED | INP_Instruments | Loop tag=LIC-5441 | Notes |  | LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5404 (4.0 ft ID x 10.0 ft T/ | derived |
| DYN-006 | CHANGED | INP_Instruments | Loop tag=LT-5486 | Notes |  | SIF-5486 level trip on V-5404: same 0.3 to 1.5 m range as LIC-5441; LL 10 % = 0.42 m, HH 9 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5541 | Holdup per 100 % | 5 | 0.97 | derived |
| DYN-002 | CHANGED | INP_Inventory | Level tag=LIC-5541 | Basis | OTSG HP separator: BFW in, steam out, blowdown LV holds the level (5 t over the span, assu | OTSG HP separator: BFW in, steam out, blowdown LV holds the level. Hold-up 0.97 t over the | derived |
| DYN-005 | CHANGED | INP_Instruments | Loop tag=LIC-5541 | Notes |  | LT range 0-100 % = 0.3 to 1.5 m above the bottom tangent of V-5504 (4.0 ft ID x 10.0 ft T/ | derived |
| DYN-006 | CHANGED | INP_Instruments | Loop tag=LT-5586 | Notes |  | SIF-5586 level trip on V-5504: same 0.3 to 1.5 m range as LIC-5541; LL 10 % = 0.42 m, HH 9 | derived |
| DYN-004 | CHANGED | INP_Inventory | Level tag=LIC-5702 | Holdup per 100 % | 10 | 3.59 | derived |
| DYN-004 | CHANGED | INP_Inventory | Level tag=LIC-5702 | Basis | Blowdown flash drum: level LV on the blowdown to disposal | Blowdown flash drum: level LV on the blowdown to disposal. Hold-up 3.59 t over the span: 0 | derived |
| DYN-007 | CHANGED | INP_Instruments | Loop tag=LIC-5702 | Notes |  | LT range 0-100 % = 0.5 to 3.5 m above the bottom tangent of V-5701 (4.3 ft ID x 18.7 ft T/ | derived |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=nps | nps |  | NPS 10 Sch 80 — | derived |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=wall_thickness | wall_thickness |  | 15.09 mm | derived |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=inside_diameter | inside_diameter |  | 242.9 mm | derived |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=length | length |  | 3000 m | assumed |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=volume | volume |  | 139.0 m³ | derived |
| DYN-008 | ADDED | INP_Property_Values | Subject=DT:PIPE.PL:002, Property ID=material_of_construction | material_of_construction |  | carbon steel A106 Gr B, insulated (assumed) — | assumed |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9101 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9102 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9103 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9104 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9105 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-009 | CHANGED | INP_Equipment | Tag=PL-9106 | Notes | NPS 8 to 12, insulated | NPS 10 Sch 80 (242.9 mm ID, 15.09 mm wall), 3 km, insulated; 139 m3 line pack; 500 kPa fri | derived |
| DYN-010 | ADDED | INP_Property_Values | Subject=DT:PIPE.HDR:004, Property ID=nps | nps |  | NPS 28 — | derived |
| DYN-010 | ADDED | INP_Property_Values | Subject=DT:PIPE.HDR:004, Property ID=wall_thickness | wall_thickness |  | 35.8 mm | derived |
| DYN-010 | ADDED | INP_Property_Values | Subject=DT:PIPE.HDR:004, Property ID=inside_diameter | inside_diameter |  | 639.6 mm | derived |
| DYN-010 | ADDED | INP_Property_Values | Subject=DT:PIPE.HDR:004, Property ID=length | length |  | 50 m | assumed |
| DYN-010 | ADDED | INP_Property_Values | Subject=DT:PIPE.HDR:004, Property ID=volume | volume |  | 16.1 m³ | derived |
| DYN-011 | CHANGED | INP_Equipment | Tag=HDR-5601 | Notes |  | NPS 28, 35.8 mm wall (639.6 mm ID), 50 m, insulated; sized so its area equals the six NPS  | derived |
| DYN-013 | ADDED | REF_Property_Dictionary | Property ID=number_of_passes | number_of_passes |  | number_of_passes | stated |
| DYN-013 | ADDED | REF_Property_Dictionary | Property ID=tube_length_per_pass | tube_length_per_pass |  | tube_length_per_pass | stated |
| DYN-013 | ADDED | REF_Property_Dictionary | Property ID=liquid_holdup | liquid_holdup |  | liquid_holdup | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=nps | nps |  | FIRED.OTSG.nps | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=wall_thickness | wall_thickness |  | FIRED.OTSG.wall_thickness | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=material_of_construction | material_of_construction |  | FIRED.OTSG.material_of_construction | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=volume | volume |  | FIRED.OTSG.volume | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=number_of_passes | number_of_passes |  | FIRED.OTSG.number_of_passes | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=tube_length_per_pass | tube_length_per_pass |  | FIRED.OTSG.tube_length_per_pass | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=FIRED.OTSG, Property ID=liquid_holdup | liquid_holdup |  | FIRED.OTSG.liquid_holdup | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=PIPE.PL, Property ID=inside_diameter | inside_diameter |  | PIPE.PL.inside_diameter | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=PIPE.PL, Property ID=volume | volume |  | PIPE.PL.volume | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=PIPE.PL, Property ID=material_of_construction | material_of_construction |  | PIPE.PL.material_of_construction | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=PIPE.HDR, Property ID=inside_diameter | inside_diameter |  | PIPE.HDR.inside_diameter | stated |
| DYN-014 | ADDED | REF_Class_Properties | Class ID=PIPE.HDR, Property ID=volume | volume |  | PIPE.HDR.volume | stated |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=nps | nps |  | NPS 4 Sch 160 (coil tube) — | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=wall_thickness | wall_thickness |  | 13.49 mm | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=material_of_construction | material_of_construction |  | SA-335-P22 (coil tubes) — | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=number_of_passes | number_of_passes |  | 4 — | stated |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=tube_length_per_pass | tube_length_per_pass |  | 1206 m | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=volume | volume |  | 28.9 m³ | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=liquid_holdup | liquid_holdup |  | 14960 kg | derived |
| DYN-012 | ADDED | INP_Property_Values | Subject=DT:FIRED.OTSG:001, Property ID=datasheet_ref | datasheet_ref |  | analogue: TIW Western OH-280-4-4P-2400-MG rev 3 (2016) — | derived |
| DYN-015 | CHANGED | INP_Equipment | Tag=H-5101 | Notes | 81.4 MW fired LHV; 4 passes; 78 % quality | 81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m pe | derived |
| DYN-015 | CHANGED | INP_Equipment | Tag=H-5201 | Notes | 81.4 MW fired LHV; 4 passes; 78 % quality | 81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m pe | derived |
| DYN-015 | CHANGED | INP_Equipment | Tag=H-5301 | Notes | 81.4 MW fired LHV; 4 passes; 78 % quality | 81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m pe | derived |
| DYN-015 | CHANGED | INP_Equipment | Tag=H-5401 | Notes | 81.4 MW fired LHV; 4 passes; 78 % quality | 81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m pe | derived |
| DYN-015 | CHANGED | INP_Equipment | Tag=H-5501 | Notes | 81.4 MW fired LHV; 4 passes; 78 % quality | 81.4 MW fired LHV; 4 passes; 78 % quality. Coil NPS 4 Sch 160 SA-335-P22, about 1,206 m pe | derived |

Reason and basis of each group:

- **DYN-001**: No vessel dimensions in the workbook. One separator per OTSG (owner, option 1): 0.59 m3/s of steam at K 0.17 m/s needs 1.15 m ID, next size 4.0 ft; T/T 10 ft at L/D 2.5 as the reference *Basis:* owner's reference PFD: common HP steam separator 70-V-611, 8.5 ft ID x 21.2 ft T/T for 5 OTSGs (K about 0.17 m/s at Blue Star flows)
- **DYN-003**: No vessel dimensions in the workbook; the reference LP separator carries Blue Star's 2.6 m3/s of flash steam at K 0.155 m/s *Basis:* owner's reference PFD: LP steam separator 70-V-612, 4.3 ft ID x 18.7 ft T/T
- **DYN-002**: 5 t over the span was marked assumed and is 6 m of level range in a 4.0 ft vessel; 1.2 m range x 1.167 m2 x 690 kg/m3 = 0.97 t *Basis:* DYN-001 vessel 4.0 ft x 10 ft
- **DYN-005**: instrument range tied to the vessel geometry *Basis:* DYN-001
- **DYN-006**: trip levels expressed in vessel height *Basis:* DYN-001
- **DYN-004**: 10 t over the span is more than the whole 7.7 m3 reference drum; 3.0 m range x 1.349 m2 x 887 kg/m3 = 3.59 t *Basis:* DYN-003 vessel 4.3 ft x 18.7 ft
- **DYN-007**: instrument range tied to the vessel geometry; valve sizing basis *Basis:* DYN-003, decision log D-37
- **DYN-008**: No line size or length in the workbook (note says NPS 8 to 12, insulated) *Basis:* out/HANDCHECK.md C-211 to C-215; decision log D-30 to D-34
- **DYN-009**: note narrowed from 'NPS 8 to 12, insulated' to the hand-sized line *Basis:* out/HANDCHECK.md C-211 to C-215; decision log D-30 to D-34
- **DYN-010**: No header size in the workbook *Basis:* out/HANDCHECK.md C-211 to C-215; decision log D-30 to D-34
- **DYN-011**: header size recorded on the equipment row *Basis:* out/HANDCHECK.md C-211 to C-215; decision log D-30 to D-34
- **DYN-013**: needed to record the OTSG coil; no existing property fits *Basis:* dynamic model coil hold-up (D-28)
- **DYN-014**: lets the class carry the new sized values *Basis:* DYN-008, DYN-010, DYN-012
- **DYN-012**: No coil data in the workbook; similar-duty SAGD OTSG datasheet used (owner approved) *Basis:* decision log D-28; HANDCHECK C-207 to C-210
- **DYN-015**: coil geometry recorded on the equipment row *Basis:* decision log D-28

## 2. New sheets

| Sheet | Rows | Assumed |
|---|---|---|
| INP_Dyn_Steam | 61 | 13 |
| INP_Dyn_Well | 29 | 11 |
| INP_Dyn_Oil | 23 | 11 |
| INP_Dyn_Water | 26 | 17 |
| INP_Dyn_Plant | 20 | 5 |

## 3. Proposals (not applied; owner decides)

| ID | Sheet | Item | Proposal | Evidence |
|---|---|---|---|---|
| P-1 | INP_Scenarios | SCN-101 Expected alarms | add PI-5137 L; PI-5237 L; PI-5437 L; PI-5537 L | F-2: the other four OTSG outlets share HDR-5601 and fall with it after the OTSG-3 trip |
| P-2 | INP_Scenarios | SCN-103 Expected alarms | add AI-2308A H | F-10: treater A BS&W rises to 0.55 % with the FWKO A carry-over (physical knock-on) |
| P-3 | INP_Instruments / OUT_Tag_Normals | TI-1354 normal and H limit | review 227 C normal (2 C above the fluid) | F-7: the model peaks at 238 C against the 250 C limit; the normal looks like a placeholder |
| P-4 | INP_Scenarios | SCN-103 Expected alarms | review LIC-2202A H | F-10: the interface controller drains free water and holds the level; the alarm needs probe type and water valve capacity |
| P-5 | INP_Scenarios | SCN-106 causal sequence | review the freeze chain | F-13: a flowing glycol bank cannot freeze at -42 C; the chain needs a low-flow bundle (cooler flow split) |

## 4. Drafted REF_Change_Log rows

| Rev | Date | Sheet | Change | By |
|---|---|---|---|---|
| Rev2.5 (proposed) | 2026-12-11 | INP_Property_Values | DYN-001 (added, 4 rows): No vessel dimensions in the workbook. One separator per OTSG (owner, option 1): 0.59 m3/s of steam at K 0.17 m/s needs 1.15 m ID, next size 4.0 ft; T/T 10 ft at L/D 2.5 as the reference | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Property_Values | DYN-003 (added, 4 rows): No vessel dimensions in the workbook; the reference LP separator carries Blue Star's 2.6 m3/s of flash steam at K 0.155 m/s | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Inventory | DYN-002 (changed, 10 rows): 5 t over the span was marked assumed and is 6 m of level range in a 4.0 ft vessel; 1.2 m range x 1.167 m2 x 690 kg/m3 = 0.97 t | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Instruments | DYN-005 (changed, 5 rows): instrument range tied to the vessel geometry | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Instruments | DYN-006 (changed, 5 rows): trip levels expressed in vessel height | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Inventory | DYN-004 (changed, 2 rows): 10 t over the span is more than the whole 7.7 m3 reference drum; 3.0 m range x 1.349 m2 x 887 kg/m3 = 3.59 t | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Instruments | DYN-007 (changed, 1 rows): instrument range tied to the vessel geometry; valve sizing basis | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Property_Values | DYN-008 (added, 6 rows): No line size or length in the workbook (note says NPS 8 to 12, insulated) | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Equipment | DYN-009 (changed, 6 rows): note narrowed from 'NPS 8 to 12, insulated' to the hand-sized line | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Property_Values | DYN-010 (added, 5 rows): No header size in the workbook | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Equipment | DYN-011 (changed, 1 rows): header size recorded on the equipment row | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | REF_Property_Dictionary | DYN-013 (added, 3 rows): needed to record the OTSG coil; no existing property fits | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | REF_Class_Properties | DYN-014 (added, 12 rows): lets the class carry the new sized values | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Property_Values | DYN-012 (added, 8 rows): No coil data in the workbook; similar-duty SAGD OTSG datasheet used (owner approved) | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Equipment | DYN-015 (changed, 5 rows): coil geometry recorded on the equipment row | Claude for R. Seshadri (dynamic project) |
| Rev2.5 (proposed) | 2026-12-11 | INP_Dyn_Steam; INP_Dyn_Well; INP_Dyn_Oil; INP_Dyn_Water; INP_Dyn_Plant | New sheets INP_Dyn_Steam, INP_Dyn_Well, INP_Dyn_Oil, INP_Dyn_Water, INP_Dyn_Plant: dynamic model parameters with unit, basis and confidence (159 rows) | Claude for R. Seshadri (dynamic project) |
