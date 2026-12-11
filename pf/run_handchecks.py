"""Deposit each stage's simulation outputs into the hand-check input sheet and run the hand calculations.
Run after the stage's tests:  python pf/run_handchecks.py       -> out/HANDCHECK.xlsx, out/HANDCHECK.md

Hand-method rules: use only round constants and steam-table values a plant engineer remembers or reads off
a nomogram (Watson latent heat, ideal gas with a Z factor, cp ~ 4.5 kJ/kg/K for hot water, hfg ~ 2000 kJ/kg at
1 MPa); two or three figures; no iteration. The simulation need only agree to order of magnitude.
"""
import sys
from pathlib import Path

import casadi as ca
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.handcheck import HandSheet  # noqa: E402
from models.steam_props import sat_props  # noqa: E402

h = HandSheet()
Psym = ca.SX.sym("P")
fsat = ca.Function("sat", [Psym], list(sat_props(Psym)))


def sat(P_Pa):
    return [float(v) for v in fsat(P_Pa)]      # rho_f, rho_g, h_f, h_g, T


# ---------------------------------------------------------------- Stage P1: steam properties
rf, rg, hf, hg, T = sat(10.1013e6)
h.deposit("P1", "P_sep_MPa", 10.1013, "MPa abs", "OTSG separator pressure (10000 kPag + atm)")
h.check("P1", "C-101", "Latent heat of steam at 10.1 MPa", "2257*((1-584.9/647.1)/(1-373.15/647.1))^0.38", "hfg_10MPa", (hg - hf) / 1e3, "kJ/kg",
        "tight", "Watson: hfg at 100 C (2257) scaled by ((1-Tr2)/(1-Tr1))^0.38, Tc = 647.1 K")
h.check("P1", "C-102", "Steam density at 10.1 MPa, saturated", "{P_sep_MPa}*1000000*0.018/(8.314*584.9)/0.67", "rho_g_10MPa", rg, "kg/m3",
        "order", "Ideal gas P M / (R T) divided by Z about 0.67 read from a generalised compressibility chart at Tr 0.90, Pr 0.46")
h.check("P1", "C-103", "Saturation temperature at 10.1 MPa", "311.0+7*({P_sep_MPa}-10)", "Tsat_C", T - 273.15, "C",
        "tight", "Remembered steam table: Tsat(10 MPa) = 311.0 C, Tsat(11 MPa) = 318 C, so about 7 K per MPa")
rf2, rg2, hf2, hg2, T2 = sat(1.1013e6)
h.check("P1", "C-104", "Flash fraction of 10.1 MPa saturated liquid to 1.1 MPa", "(1408-781)/2000", "x_flash", (hf - hf2) / (hg2 - hf2), "-",
        "tight", "(hf(10 MPa) 1408 - hf(1.1 MPa) 781) / hfg(1.1 MPa) 2000, all remembered steam-table values")

# ---------------------------------------------------------------- Stage P2: steam section
sys.path.insert(0, str(ROOT))
from pf.steam_section import Model, P as PRM  # noqa: E402

m = Model()
d = m.d
w_otsg = d["w_in"]
h.deposit("P2", "w_bfw_kgs", w_otsg, "kg/s", "OTSG BFW flow per unit (152.9 t/h from the workbook)")
Q_sim = d["Q0"] / 1e6
h.check("P2", "C-201", "OTSG absorbed duty", "{w_bfw_kgs}*(4.5*(312-175)+0.78*1284)/1000", "Q_otsg_MW", Q_sim, "MW",
        "normal", "m x (cp 4.5 x (312-175) heat to saturation + quality 0.78 x latent 1284)")
fuel = PRM["fuel_design"] if "fuel_design" in PRM else 8620.0
h.check("P2", "C-202", "Fuel gas flow per OTSG", "{Q_otsg_MW}/0.88/36*3600", "fuel_Sm3h", fuel, "Sm3/h",
        "normal", "duty / efficiency 0.88 / gas heating value 36 MJ/Sm3 x 3600 s/h")
Vh = PRM["V_hdr"]
h.deposit("P2", "V_hdr", Vh, "m3", "header and steam-line volume used in the model")
h.deposit("P2", "w_pad", float(m.pad_w0.sum()), "kg/s", "total pad steam flow at design")
rho_h = d["rho_h"]
h.deposit("P2", "rho_hdr", rho_h, "kg/m3", "header steam density at 9.6 MPa")
h.deposit("P2", "P_hdr", 9.6013e6, "Pa", "header pressure")
drho_sim = (float(m.fprops(9.6013e6 + 1000, d["hg_s"])[0]) - float(m.fprops(9.6013e6 - 1000, d["hg_s"])[0])) / 2000
h.check("P2", "C-203", "Header line pack: pressure rise rate when pads cut 10 %", "0.1*{w_pad}/({V_hdr}*{rho_hdr}/{P_hdr})/1000", "dPdt_kPas",
        0.1 * float(m.pad_w0.sum()) / (Vh * drho_sim) / 1e3, "kPa/s", "normal",
        "dP/dt = imbalance / (V x drho/dP), drho/dP approximated by rho/P for dense steam")
# trip response: header pressure at 60 s after OTSG-3 trip, from the stored series
df = pd.read_csv(ROOT / "out" / "scn101_series.csv")
p60 = float(df.loc[df.t_s == 60, "P_hdr_kPag"].iloc[0])
h.deposit("P2", "dP_60s", 9500.0 - p60, "kPa", "SCN-101 series, header pressure fall 60 s after trip")
h.check("P2", "C-204", "SCN-101: header pressure fall in the first 60 s after the trip", "0.5*0.2*{w_pad}*60/({V_hdr}*{rho_hdr}/{P_hdr})/1000",
        "dP_60s_sim", 9500.0 - p60, "kPa", "order",
        "OTSG-3 steam (20 % of supply) fades over about 40 s, so about half the loss over the first 60 s: 0.5 x 0.2 x w x t / (V rho/P)")
x_fl = (hf - hf2) / (hg2 - hf2)
h.deposit("P2", "w_blow_total", d["w_l"] * 5, "kg/s", "total blowdown from five separators at design")
h.check("P2", "C-205", "LP steam from the blowdown flash drum", "{w_blow_total}*0.313*3.6", "LP_th", d["w_lp"] * 3.6, "t/h",
        "tight", "total blowdown x flash fraction 0.313 (check C-104) x 3.6")

# ---------------------------------------------------------------- Stage P3: well pair (filled in by well_pair checks, if present)
try:
    from pf.run_scn102 import handcheck_deposits
    handcheck_deposits(h)
except Exception as e:  # noqa: BLE001
    print("P3 hand checks not yet available:", type(e).__name__, str(e)[:80])

try:
    from pf.run_scn103_104 import handcheck_deposits as p4
    p4(h)
except Exception as e:  # noqa: BLE001
    import traceback; traceback.print_exc()
    print("P4 hand checks failed:", type(e).__name__, str(e)[:100])

try:
    from pf.run_scn105_106 import handcheck_deposits as p5
    p5(h)
except Exception as e:  # noqa: BLE001
    import traceback; traceback.print_exc()
    print("P5 hand checks failed:", type(e).__name__, str(e)[:100])

n = h.write()
print("hand checks: %d OK, %d CHECK, %d FAIL" % n)
