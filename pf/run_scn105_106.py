"""SCN-105 (WAC C hardness breakthrough) and SCN-106 (glycol air cooler freeze). Only initiating events and the
operator actions of INP_Scenario_Steps are applied; alarms must follow from the models."""
import sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.alarms import Alarms  # noqa: E402
from pf.water_utilities import Glycol, WacBed  # noqa: E402

FOUL_END, FOUL_MIN = 0.62, 60.0           # SCN-105 event (assumed, REVIEW): usable capacity falls to 62 % over 60 min
AMB_END, AMB_RATE = -42.0, 42.0 / (90 * 60)   # SCN-106 event (assumed, REVIEW): ambient 0 to -42 C over 90 min
SIG105 = {"AT-4410C": "hardness_C", "AT-4410D": "hardness_D"}
SIG106 = {"TIC-6503": "T_supply_C", "FI-6505": "glycol_flow_m3h", "TIC-2402": "T_dilbit_tanks_C", "TIC-3102": "T_water_skim_C",
          "TI-2606": "T_lact_C", "TI-3204A": "T_skim_tank_A_C", "TI-3204B": "T_skim_tank_B_C", "TI-6504": "T_return_C"}
EXP105 = ["AT-4410C H"]
EXP106 = ["TIC-6503 L", "FI-6505 L", "TIC-2402 H", "TIC-3102 H", "TI-2606 H", "TI-3204A H", "TI-3204B H"]


def run105(t_end=4 * 3600):
    C, D = WacBed(x0=0.80), WacBed(x0=0.0)
    D.in_service = False
    rows, t_a, over, act, regen_t0 = [], None, 0, set(), None
    t = 0.0
    foul_rate = (1 - FOUL_END) / (FOUL_MIN * 60)
    while t < t_end:
        if C.cap_factor > FOUL_END:
            C.cap_factor = max(FOUL_END, C.cap_factor - foul_rate)
        C.step(); D.step(); t += 1
        over = over + 1 if C.hardness > 0.5 else 0
        if t_a is None and over >= 30:
            t_a = t - 30
        if t_a is not None:
            r = t - t_a
            if "D_in" not in act and r >= 300: D.in_service = True; act.add("D_in")
            if "C_out" not in act and r >= 480: C.in_service = False; act.add("C_out")
            if "regen" not in act and r >= 5400: C.regenerate(); act.add("regen")      # HCl + NaOH + rinse complete at +90 min
            if "C_in" not in act and r >= 6000: C.in_service = True; act.add("C_in")
            if "D_out" not in act and r >= 6180: D.in_service = False; act.add("D_out")
        if int(t) % 5 == 0:
            rows.append(dict(t_s=t, hardness_C=C.reading, hardness_D=D.reading, loadfrac_C=C.x, capfac_C=C.cap_factor, svc_C=C.in_service, svc_D=D.in_service))
    return C, pd.DataFrame(rows), t_a


def run106(t_end=8 * 3600):
    g = Glycol()
    g.ramp = (AMB_END, AMB_RATE)
    rows, t_a, low, act = [], None, 0, set()
    while g.t < t_end:
        g.step()
        low = low + 1 if g.out["T_supply_C"] < 30 else 0
        if t_a is None and low >= 5:
            t_a = g.t - 5
        if t_a is not None:
            r = g.t - t_a
            if "heat" not in act and r >= 300: g.heater_on, g.heater_sp = True, 75.0; act.add("heat")
            if "fans" not in act and r >= 480: g.fans_off = True; act.add("fans")
            if "bypass" not in act and r >= 2400: g.bypass = True; act.add("bypass")
            if "normal" not in act and r >= 9000: g.heater_on, g.heater_sp, g.fans_off = False, 60.0, False; act.add("normal")
        if int(g.t) % 5 == 0:
            rr = dict(g.out); rr["t_s"] = g.t; rows.append(rr)
    return g, pd.DataFrame(rows), t_a


def check(df, sig, expected):
    ev = Alarms().evaluate(df, sig)
    got = {}
    for t, tag, kind, lim, val, prio in ev:
        got.setdefault(f"{tag} {kind}", (t, val, lim))
    return got, [k for k in expected if k not in got], [k for k in got if k not in expected]


if __name__ == "__main__":
    C, d5, t5 = run105()
    d5.to_csv(ROOT / "out" / "scn105_series.csv", index=False)
    got, miss, extra = check(d5, SIG105, EXP105)
    print("SCN-105 anchor", t5 and round(t5 / 60), "min | expected:", {k: round(got[k][0] / 60) for k in EXP105 if k in got}, "missing", miss, "extra", extra)
    print(d5[["t_s", "hardness_C", "hardness_D", "loadfrac_C", "svc_C", "svc_D"]].iloc[::300].round(2).to_string(index=False))
    g, d6, t6 = run106()
    d6.to_csv(ROOT / "out" / "scn106_series.csv", index=False)
    got, miss, extra = check(d6, SIG106, EXP106)
    print("SCN-106 anchor", t6 and round(t6 / 60), "min | expected:", {k: round(got[k][0] / 60) for k in EXP106 if k in got}, "missing", miss, "extra", {k: round(got[k][0] / 60) for k in extra})
    print(d6[["t_s", "T_ambient_C", "T_supply_C", "T_return_C", "glycol_flow_m3h", "frozen_frac", "T_dilbit_tanks_C", "T_water_skim_C", "fan_u"]].iloc[::480].round(1).to_string(index=False))


def handcheck_deposits(h):
    C = WacBed(x0=0.0)
    g = Glycol()
    h.deposit("P5", "hard_in", C.hard_in, "mg/L", "assumed WLS effluent hardness")
    h.deposit("P5", "flow_m3d", C.flow_m3d, "m3/d", "WAC service flow, stated in SCN-105")
    h.check("P5", "C-501", "WAC bed resin volume at 16 bed volumes per hour", "{flow_m3d}/24/16", "bed_sim", C.bed_m3, "m3", "tight", "flow per hour / 16 BV/h")
    h.check("P5", "C-502", "WAC service run between regenerations", "({bed_sim}*1000*3.5*50)/({flow_m3d}/24*{hard_in}*1000/1000)/24", "run_days_sim", 1 / C.rate_x() / 86400, "days", "tight",
            "resin L x 3.5 eq/L x 50 g/eq divided by hardness load g/h (flow m3/h x mg/L = g/h)")
    h.deposit("P5", "F_gly", g.F0, "m3/h", "glycol circulation, FI-6505 normal")
    h.check("P5", "C-503", "Glycol loop duty from flow and the 35 K rise", "{F_gly}*1050*3.6*35/3600/1000", "Q_gly_sim", g.Q0 / 1000, "MW", "tight", "m3/h x 1050 kg/m3 x 3.6 kJ/kg/K x 35 K / 3600 s")
    _, d6, _ = run106(t_end=4 * 3600)
    Ts_sim = float(d6["T_supply_C"].iloc[-1])
    h.check("P5", "C-505", "Glycol supply temperature at -42 C ambient with fans at minimum (no heater)", "75-(1-EXP(-662/378))*(378/945)*(75+42)", "Ts_cold_sim", Ts_sim, "C", "normal",
            "epsilon-NTU: UA 662 kW/K, air capacity 378 kW/K at the 25 % louvre minimum, glycol 945 kW/K, return held at 75 C")
    h.check("P5", "C-506", "Tube wall temperature of the glycol bundle at -42 C (freeze check)", "-42+0.7*(0.5*(75+40)+42)", "Twall_sim", float(-42 + 0.7 * (0.5 * (d6['T_return_C'].iloc[-1] + Ts_sim) + 42)), "C", "normal",
            "wall = ambient + 0.7 x (mean glycol - ambient); about +25 C, far above the -14 C freeze point, so a flowing bank does not freeze")
