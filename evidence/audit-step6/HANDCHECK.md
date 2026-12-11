# Hand checks

Generated 2026-12-11 18:04. Simulation outputs are in `HANDCHECK.xlsx` sheet INPUT; the hand calculation is a live formula in sheet HAND (arithmetic and remembered steam-table values only). Tolerance: tight +-10 %, normal +-25 %, order a factor 2.

| Stage | Check | What | Hand | Simulation | Unit | Sim/hand | Verdict |
|---|---|---|---|---|---|---|---|
| P1 | C-101 | Latent heat of steam at 10.1 MPa | 1285 | 1311 | kJ/kg | 1.02 | OK |
|  |  | *Watson: hfg at 100 C (2257) scaled by ((1-Tr2)/(1-Tr1))^0.38, Tc = 647.1 K*: `2257*((1-584.9/647.1)/(1-373.15/647.1))^0.38` |  |  |  |  |  |
| P1 | C-102 | Steam density at 10.1 MPa, saturated | 55.81 | 56.15 | kg/m3 | 1.01 | OK |
|  |  | *Ideal gas P M / (R T) divided by Z about 0.67 read from a generalised compressibility chart at Tr 0.90, Pr 0.46*: `{P_sep_MPa}*1000000*0.018/(8.314*584.9)/0.67` |  |  |  |  |  |
| P1 | C-103 | Saturation temperature at 10.1 MPa | 311.7 | 311.7 | C | 1.00 | OK |
|  |  | *Remembered steam table: Tsat(10 MPa) = 311.0 C, Tsat(11 MPa) = 318 C, so about 7 K per MPa*: `311.0+7*({P_sep_MPa}-10)` |  |  |  |  |  |
| P1 | C-104 | Flash fraction of 10.1 MPa saturated liquid to 1.1 MPa | 0.3135 | 0.3155 | - | 1.01 | OK |
|  |  | *(hf(10 MPa) 1408 - hf(1.1 MPa) 781) / hfg(1.1 MPa) 2000, all remembered steam-table values*: `(1408-781)/2000` |  |  |  |  |  |
| P2 | C-201 | OTSG absorbed duty | 68.68 | 71.63 | MW | 1.04 | OK |
|  |  | *m x (cp 4.5 x (312-175) heat to saturation + quality 0.78 x latent 1284)*: `{w_bfw_kgs}*(4.5*(312-175)+0.78*1284)/1000` |  |  |  |  |  |
| P2 | C-202 | Fuel gas flow per OTSG | 8139 | 8620 | Sm3/h | 1.06 | OK |
|  |  | *duty / efficiency 0.88 / gas heating value 36 MJ/Sm3 x 3600 s/h*: `{Q_otsg_MW}/0.88/36*3600` |  |  |  |  |  |
| P2 | C-203 | Pipeline line pack: pressure rise rate when the pad valve closes 10 % | 3.654 | 3.702 | kPa/s | 1.01 | OK |
|  |  | *dP/dt = imbalance / (V x drho/dP), drho/dP approximated by rho/P for dense steam; model also feeds the line through friction*: `0.1*{w_pad1}/({V_line}*{rho_line}/{P_line})/1000` |  |  |  |  |  |
| P2 | C-204 | SCN-101: header pressure fall in the first 60 s after the trip | 59.35 | 115 | kPa | 1.94 | CHECK (order of magnitude only) |
|  |  | *with the fire out the coil's 16 t loses quality at 71.6 MW / 16 t = 4.5 kJ/kg/s, so OTSG-3 steam falls linearly (about 20 % in 60 s); average loss half of that, times 60 s, over the header line-pack capacity V rho/P*: `0.5*{w_bfw_kgs}*(71600/{M_coil_sim}/1311*60)*60/({V_hdr}*{rho_hdr}/{P_hdr})/1000` |  |  |  |  |  |
| P2 | C-207 | Mass flux per pass, NPS 4 Sch 160 | 1773 | 1772 | kg/m2/s | 1.00 | OK |
|  |  | *BFW per OTSG / 4 passes / bore area (87.3 mm ID)*: `{w_bfw_kgs}/4/(3.1416/4*0.0873^2)` |  |  |  |  |  |
| P2 | C-208 | Water and steam held in one OTSG coil | 1.496e+04 | 1.496e+04 | kg | 1.00 | OK |
|  |  | *4 passes x length x 0.006 m2 bore; 54 % of the length is economizer full of liquid (mean 804 kg/m3: 899 to 689 along the tube), 46 % radiant at a mean wet-steam density of about 180 kg/m3*: `4*{coil_len_pass}*0.006*(0.54*804+0.46*180)` |  |  |  |  |  |
| P2 | C-209 | Coil thermal time constant (hold-up / flow) | 352.3 | 352.3 | s | 1.00 | OK |
|  |  | *hold-up / BFW flow*: `{M_coil_sim}/{w_bfw_kgs}` |  |  |  |  |  |
| P2 | C-210 | OTSG-3 outlet temperature 20 min after the trip | 179.5 | 214.5 | C | 1.19 | OK |
|  |  | *cooling flow at 175 C washes out the coil: first-order decay with the coil time constant. Workbook script: 230 C at 20 min*: `175+(312-175)*EXP(-1200/{tau_coil_sim})` |  |  |  |  |  |
| P2 | C-211 | Steam pipeline inside diameter needed at 25 m/s | 199.9 | 242.9 | mm | 1.21 | OK |
|  |  | *area = design flow / density / 25 m/s (long saturated mains 25-40 m/s, Spirax Sarco); model uses the next size up, NPS 10 Sch 80 (242.9 mm)*: `1000*SQRT(4*{w_line_design}/{rho_hdr}/25/3.1416)` |  |  |  |  |  |
| P2 | C-212 | Pipeline length implied by the DWSIM 500 kPa line pressure drop (Darcy, f = 0.014) | 2598 | 3000 | m | 1.15 | OK |
|  |  | *L = dP / (f / D x rho v^2 / 2), normal pad flow; model length 3 km sits between this and C-213*: `500000/(0.014/0.2429*{rho_hdr}*({w_line_normal}/{rho_hdr}/(3.1416/4*0.2429^2))^2/2)` |  |  |  |  |  |
| P2 | C-213 | Pipeline length implied by the DWSIM 0.63 MW insulated-line heat loss | 3411 | 3000 | m | 0.88 | OK |
|  |  | *heat loss per metre = dT / R, R = ln(r2/r1) / (2 pi k), 76 mm mineral wool k 0.04 W/m/K, steam 309 C to -15 C mean winter air*: `628000/((309+15)/(LN((0.1366+0.076)/0.1366)/(2*3.1416*0.04)))` |  |  |  |  |  |
| P2 | C-214 | Header inside diameter by the sum-of-branch-areas rule | 595 | 639.6 | mm | 1.07 | OK |
|  |  | *header area = sum of the six NPS 10 branch areas; model uses the next commercial size, NPS 28 with 35.8 mm wall (639.6 mm ID)*: `1000*SQRT(6*0.2429^2)` |  |  |  |  |  |
| P2 | C-215 | Header and pipeline line-pack volume | 850.2 | 850.3 | m3 | 1.00 | OK |
|  |  | *six 3 km NPS 10 lines plus a 50 m NPS 28 header*: `6*3000*3.1416/4*0.2429^2+50*3.1416/4*0.6396^2` |  |  |  |  |  |
| P2 | C-216 | Steam quality at the pad after the insulated-line heat loss | 98.31 | 97.11 | % | 0.99 | OK |
|  |  | *1 - loss / (flow x latent heat 1350 kJ/kg at 9.6 MPa); DWSIM spec 98 % at the line outlet*: `100*(1-6*628/(6*{w_line_normal}*1350))` |  |  |  |  |  |
| P2 | C-217 | HP separator diameter by Souders-Brown | 1.148 | 1.219 | m | 1.06 | OK |
|  |  | *K = 0.17 m/s (loading of the owner's reference separator 70-V-611), v = K sqrt((rho_l - rho_g)/rho_g), area = vapour flow / v; model uses the next size, 4.0 ft*: `SQRT(4*({w_v_sep}/{rho_g_sep})/0.17/SQRT(({rho_f_sep}-{rho_g_sep})/{rho_g_sep})/3.1416)` |  |  |  |  |  |
| P2 | C-218 | Flash drum diameter by Souders-Brown | 1.252 | 1.311 | m | 1.05 | OK |
|  |  | *same rule, K 0.17; model uses the owner's reference LP separator 70-V-612, 4.3 ft*: `SQRT(4*({w_lp}/{rho_g_fd})/0.17/SQRT(({rho_f_fd}-{rho_g_fd})/{rho_g_fd})/3.1416)` |  |  |  |  |  |
| P2 | C-219 | LV-5702 flow coefficient Kv for the upset case plus 10 % | 112.7 | 112.7 | m3/h | 1.00 | OK |
|  |  | *Kv = Q sqrt(SG / dP bar), 7 bar across the valve (1,100 down to 400 kPa abs)*: `1.1*{w_upset}/{rho_f_fd}*3600*SQRT({rho_f_fd}/1000/7)` |  |  |  |  |  |
| P2 | C-221 | Souders-Brown K implied by the owner's reference HP separator 70-V-611 at Blue Star flows | 0.1669 | 0.17 | m/s | 1.02 | OK |
|  |  | *five OTSGs' steam through one 8.5 ft vessel: velocity / sqrt((rho_l - rho_g)/rho_g); the model sizes with K 0.17*: `5*{w_v_sep}/{rho_g_sep}/(3.1416/4*(8.5*0.3048)^2)/SQRT(({rho_f_sep}-{rho_g_sep})/{rho_g_sep})` |  |  |  |  |  |
| P2 | C-222 | HP separator hold-up per 100 % level (1.2 m range, 4.0 ft vessel) | 962.1 | 966.2 | kg | 1.00 | OK |
|  |  | *area x level range x water density; was 5 t in the workbook (INP_Inventory, assumed), now 0.97 t (DYN-002)*: `3.1416/4*(4*0.3048)^2*1.2*{rho_f_sep}` |  |  |  |  |  |
| P2 | C-223 | Flash drum hold-up per 100 % level (3.0 m range, 4.3 ft vessel) | 3572 | 3593 | kg | 1.01 | OK |
|  |  | *area x level range x water density; was 10 t, more than the whole 7.7 m3 reference drum, now 3.59 t (DYN-004)*: `3.1416/4*(4.3*0.3048)^2*3.0*{rho_f_fd}` |  |  |  |  |  |
| P2 | C-220 | BFW header pressure sag at the SCN-101 peak flow (pump curve) | 52.78 | 52.78 | kPa | 1.00 | OK |
|  |  | *shut-off head 1.15 x rated; head falls as 1 - 0.15 (Q^2/Qcap^2 - 1) above the 800 t/h capacity of five 160 t/h pumps, differential 10.5 MPa*: `0.15*10500*(({Q_bfw_peak}/800)^2-1)` |  |  |  |  |  |
| P2 | C-205 | LP steam from the blowdown flash drum | 52.61 | 53.04 | t/h | 1.01 | OK |
|  |  | *total blowdown x flash fraction 0.313 (check C-104) x 3.6*: `{w_blow_total}*0.313*3.6` |  |  |  |  |  |
| P3 | C-301 | Liquid mass flow of pair WP-1304 | 3.779 | 3.779 | kg/s | 1.00 | OK |
|  |  | *bitumen m3/d x (1000 + water/bitumen 0.74/0.26 x 850) kg/m3 / 86400 s*: `95.5*(1000+0.74/0.26*850)/86400` |  |  |  |  |  |
| P3 | C-302 | Latent heat of steam at 3.26 MPa | 1727 | 1773 | kJ/kg | 1.03 | OK |
|  |  | *Watson scaling from 2257 kJ/kg at 100 C, Tsat 238.4 C = 511.6 K*: `2257*((1-511.6/647.1)/(1-373.15/647.1))^0.38` |  |  |  |  |  |
| P3 | C-303 | Steam the design subcool can condense (breakthrough threshold) | 0.113 | 0.113 | kg/s | 1.00 | OK |
|  |  | *heat to warm the liquid by the subcool / latent heat; about 3.5 % of the injected steam*: `{m_liq}*{cp_mix}*13.5/{hfg}` |  |  |  |  |  |
| P3 | C-304 | Short-circuit fraction of injected steam at which subcool is lost | 0.03457 | 0.0345 | - | 1.00 | OK |
|  |  | *capacity (C-303) / injected steam*: `{m_liq}*{cp_mix}*13.5/{hfg}/{w_inj}` |  |  |  |  |  |
| P3 | C-305 | Subcool gain to ESP speed | 1.278 | 1.45 | C/Hz | 1.13 | OK |
|  |  | *workbook SCN-102 recovery: 9 Hz speed cut returns subcool from 2 to 13.5 C (a stated pair of numbers)*: `11.5/9` |  |  |  |  |  |
| P3 | C-306 | Time to the first low-subcool alarm (subcool < 5 C) | 15.32 | 10.32 | min | 0.67 | OK |
|  |  | *ramp until the steam short circuit eats 8.5 of the 13.5 C (fraction of ramp), plus about 70 % of the delay and two lags*: `{ramp_min}*(8.5*{m_liq}*{cp_mix}/{hfg}/{w_inj}/{f_max})+(50+450+600)/60*0.7` |  |  |  |  |  |
| P4 | C-401 | FWKO feed per train | 426.7 | 426.7 | m3/h | 1.00 | OK |
|  |  | *stream mass flow / 2 trains / mixture density 930 kg/m3 (between the 925 and 935 kg/m3 phase densities)*: `{S04_kgh}/2/930` |  |  |  |  |  |
| P4 | C-402 | FWKO volume at 20 min residence | 142.2 | 142.2 | m3 | 1.00 | OK |
|  |  | *feed rate x residence; compare the workbook's 140 interface hold-up*: `{Qf_sim}*20/60` |  |  |  |  |  |
| P4 | C-403 | Separation ratio t/t_settle of the FWKO from the 10 % water-in-oil rule | 3.192 | 3.185 | - | 1.00 | OK |
|  |  | *oil 27 %, water 73 % of feed; oil carries 10/90 water per oil; carried water / feed water = exp(-xi)*: `-LN((0.27*{Qf_sim}*0.1/0.9)/(0.73*{Qf_sim}))` |  |  |  |  |  |
| P4 | C-404 | Separation speed-up from +5 C at 130 C | 1.149 | 1.147 | - | 1.00 | OK |
|  |  | *rule of thumb: heavy-oil viscosity halves per 25 C near 130 C (model: Andrade B = 4500 K)*: `1/0.5^(5/25)` |  |  |  |  |  |
| P4 | C-405 | Treater separation ratio from the two design rules | 3.507 | 3.507 | - | 1.00 | OK |
|  |  | *ln(10 % in / 0.3 % out)*: `LN(10/0.3)` |  |  |  |  |  |
| P4 | C-406 | Treater B BS&W at 6 kV (steady) | 1.005 | 1.001 | vol % | 1.00 | OK |
|  |  | *ANCHOR, not independent: the field constant 0.63 was chosen so this gives the workbook's own SCN-104 end value of 1.0 %*: `10*EXP(-3.5*(1+0.63*(6/18)^2)/1.63)` |  |  |  |  |  |
| P4 | C-407 | Time to LACT BS&W high-high (0.5 %) after the treater B trip | 68.07 | 73.98 | min | 1.09 | OK |
|  |  | *dead time 30 min + (treater lag 25 min + LACT lag 20 min) x -ln(1 - fraction of the final rise needed)*: `30+(25+20)*(-LN(1-(0.5-0.3)/(({bsw_B6}-0.3)/2)))` |  |  |  |  |  |
| P4 | C-408 | FWKO A water cut with tight emulsion (steady value for fines 0.7) | 23.57 | 20.37 | vol % | 0.86 | OK |
|  |  | *xi falls with droplet size squared; the peak in the run is lower than steady state because the ramp and the oil-zone lag (27 min) prevent it settling*: `100*(0.73*{Qf_sim}*EXP(-3.19*(1-0.25*0.7)^2))/((0.73*{Qf_sim}*EXP(-3.19*(1-0.25*0.7)^2))+0.27*{Qf_sim})` |  |  |  |  |  |
| P5 | C-501 | WAC bed resin volume at 16 bed volumes per hour | 14.84 | 14.84 | m3 | 1.00 | OK |
|  |  | *flow per hour / 16 BV/h*: `{flow_m3d}/24/16` |  |  |  |  |  |
| P5 | C-502 | WAC service run between regenerations | 56.97 | 56.97 | days | 1.00 | OK |
|  |  | *resin L x 3.5 eq/L x 50 g/eq divided by hardness load g/h (flow m3/h x mg/L = g/h)*: `({bed_sim}*1000*3.5*50)/({flow_m3d}/24*{hard_in}*1000/1000)/24` |  |  |  |  |  |
| P5 | C-503 | Glycol loop duty from flow and the 35 K rise | 33.08 | 33.08 | MW | 1.00 | OK |
|  |  | *m3/h x 1050 kg/m3 x 3.6 kJ/kg/K x 35 K / 3600 s*: `{F_gly}*1050*3.6*35/3600/1000` |  |  |  |  |  |
| P5 | C-505 | Glycol supply temperature at -42 C ambient with fans at minimum (no heater) | 36.32 | 34.18 | C | 0.94 | OK |
|  |  | *epsilon-NTU: UA 662 kW/K, air capacity 378 kW/K at the 25 % louvre minimum, glycol 945 kW/K, return held at 75 C*: `75-(1-EXP(-662/378))*(378/945)*(75+42)` |  |  |  |  |  |
| P5 | C-506 | Tube wall temperature of the glycol bundle at -42 C (freeze check) | 27.65 | 24.46 | C | 0.88 | OK |
|  |  | *wall = ambient + 0.7 x (mean glycol - ambient); about +25 C, far above the -14 C freeze point, so a flowing bank does not freeze*: `-42+0.7*(0.5*(75+40)+42)` |  |  |  |  |  |
| P6 | C-605 | SCN-000 mean make-up from the water balance | 1896 | 1895 | m3/d | 1.00 | OK |
|  |  | *make-up replaces produced water lost to the field-rate drift and supplies extra BFW*: `1782+(14281-{pw_mean})+({bfw_mean}-18337)` |  |  |  |  |  |
| P6 | C-601 | Plant SOR at design | 2.999 | 2.999 | - | 1.00 | OK |
|  |  | *steam (m3/d cold water equivalent) / bitumen (m3/d)*: `{steam_cwe}/({bitumen_bbld}/6.2898)` |  |  |  |  |  |
| P6 | C-602 | Produced-water recycle fraction at design | 0.8979 | 0.8977 | - | 1.00 | OK |
|  |  | *1 - (blowdown to disposal + WAC regeneration waste) / (produced water + make-up), the workbook's definition*: `1-(1379+261)/(14281+1782)` |  |  |  |  |  |
| P6 | C-603 | Emulsion pipeline transport delay, CPF to pad 3 km NPS 14 | 2.192 | 2.199 | h | 1.00 | OK |
|  |  | *line volume / emulsion flow*: `3.1416/4*0.3366^2*3000/{q_pad}/3600` |  |  |  |  |  |
| P6 | C-604 | BFW tank level fall in 2 h with the make-up stopped | 2.287 | 2.242 | % | 0.98 | OK |
|  |  | *lost make-up reaches the tank through the WLS first-order lag (tau 3,963 s): volume = rate x (t - tau (1 - exp(-t/tau))), over 35 m3 per %*: `1782/86400*(7200-3963*(1-EXP(-7200/3963)))/3500*100` |  |  |  |  |  |
| P7 | C-701 | 120-day mean make-up water from the water balance | 1792 | 1790 | m3/d | 1.00 | OK |
|  |  | *make-up replaces produced water lost and supplies extra BFW (as C-605, over the whole historian)*: `1782+(14281-{pw120})+({bfw120}-18337)` |  |  |  |  |  |
| P7 | C-702 | BFW tank T-4501 level change over the SCN-101 outage (90 min), before make-up responds | -0.8564 | -0.8674 | % | 1.01 | OK |
|  |  | *- extra draw m3/h x 1.5 h / 35 m3 per %; the make-up controller (lambda 180 min) has barely started, so the model change is a little smaller*: `-{bfw_extra}/24*1.5/3500*100` |  |  |  |  |  |
| P7 | C-703 | Archived values of the ambient TI-6001 (swinging door on a pure daily sine) | 1134 | 964 | - | 0.85 | OK |
|  |  | *chord of a sine within the door e = 0.25 % of the 90 C span: segment L = sqrt(8 e / |x''|), |x''| = A w^2 |sin|; segments per day = 0.763 x 2 pi x sqrt(A / (8 e)), A = 7 C*: `0.763*2*3.1416*SQRT(7/(8*0.0025*90))*{n_days}` |  |  |  |  |  |

**52 OK, 1 CHECK, 0 FAIL** of 53