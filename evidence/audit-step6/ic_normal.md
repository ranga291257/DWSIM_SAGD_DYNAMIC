# IC-NORMAL: stored normal steady state

Coupled plant started at the DWSIM design point (D-46) and settled 24 h with no drift and design ambient; that state is stored (`out/work/ic_normal.pkl`) and loaded before every scenario. The stored state was then held 6 h: 316 recorded signals, flat means every value within 0.1 % of its stored value (of 1 unit for signals near zero).

**PASS**: 0 signals move more than 0.1 %.

| Signal | DWSIM design | Stored steady state | After 6 h hold | Largest move in hold, % |
|---|---|---|---|---|
| water_makeup_m3d | 1782 | 1788.21 | 1788.2 | 0.0004 |
| water_T4501_lvl_pct | 60 | 59.9999 | 60 | 0.0001 |
| makeup_per_steam | 0.12459 | 0.125024 | 0.125023 | 0.0000 |
| water_wls_out_m3d | 17093.2 | 17099.2 | 17099.2 | 0.0000 |
| water_sludge_water_m3d | 87.21 | 87.241 | 87.241 | 0.0000 |
| water_wls_feed_m3d | 17442 | 17448.2 | 17448.2 | 0.0000 |
| water_regen_waste_m3d | 261.63 | 261.723 | 261.723 | 0.0000 |
| pw_recycle_frac | 0.897654 | 0.89731 | 0.89731 | 0.0000 |
| w_lp_kgs | 14.7321 | 14.7645 | 14.7645 | 0.0000 |
| water_lpc_m3d | 1272 | 1275.66 | 1275.66 | 0.0000 |

Largest differences between the DWSIM design point and the stored steady state:

| Signal | DWSIM design | Stored | Difference, % |
|---|---|---|---|
| water_makeup_m3d | 1782 | 1788.21 | 0.348 |
| water_lpc_m3d | 1272 | 1275.66 | 0.287 |
| w_disp_kgs | 31.96 | 32.0303 | 0.220 |
| w_lp_kgs | 14.7321 | 14.7645 | 0.220 |
| w_blow5_kgs | 9.33844 | 9.35894 | 0.220 |
| w_blow4_kgs | 9.33844 | 9.35894 | 0.220 |
| w_blow3_kgs | 9.33844 | 9.35894 | 0.220 |
| w_blow2_kgs | 9.33844 | 9.35894 | 0.220 |
| w_blow1_kgs | 9.33844 | 9.35894 | 0.220 |
| water_bfw_m3d | 18337 | 18346 | 0.049 |
