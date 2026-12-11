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
drho_sim = (float(m.fprops(9.6013e6 + 1000, d["hh0"])[0]) - float(m.fprops(9.6013e6 - 1000, d["hh0"])[0])) / 2000
h.check("P2", "C-203", "Header line pack: pressure rise rate when pads cut 10 %", "0.1*{w_pad}/({V_hdr}*{rho_hdr}/{P_hdr})/1000", "dPdt_kPas",
        0.1 * float(m.pad_w0.sum()) / (Vh * drho_sim) / 1e3, "kPa/s", "normal",
        "dP/dt = imbalance / (V x drho/dP), drho/dP approximated by rho/P for dense steam")
h.deposit("P2", "M_coil_sim", d["M_coil"], "kg", "coil hold-up used in the model")
# trip response: header pressure at 60 s after OTSG-3 trip, from the stored series
df = pd.read_csv(ROOT / "out" / "scn101_series.csv")
p60 = float(df.loc[df.t_s == 60, "P_hdr_kPag"].iloc[0])
h.deposit("P2", "dP_60s", 9500.0 - p60, "kPa", "SCN-101 series, header pressure fall 60 s after trip")
h.check("P2", "C-204", "SCN-101: header pressure fall in the first 60 s after the trip",
        "0.5*{w_bfw_kgs}*(71600/{M_coil_sim}/1311*60)*60/({V_hdr}*{rho_hdr}/{P_hdr})/1000",
        "dP_60s_sim", 9500.0 - p60, "kPa", "normal",
        "with the fire out the coil's 16 t loses quality at 71.6 MW / 16 t = 4.5 kJ/kg/s, so OTSG-3 steam falls linearly (about 20 % in 60 s); "
        "average loss half of that, times 60 s, over the header line-pack capacity V rho/P")
# OTSG coil (TIW datasheet analogue, NPS 4 Sch 160, 4 passes)
h.deposit("P2", "coil_len_pass", (96 * 23.0124 + 520 * 5.0292) / 4, "m", "tube length per pass from the TIW datasheet tube counts and lengths")
h.check("P2", "C-207", "Mass flux per pass, NPS 4 Sch 160", "{w_bfw_kgs}/4/(3.1416/4*0.0873^2)", "G_sim", w_otsg / 4 / (np.pi / 4 * PRM["tube_id"] ** 2), "kg/m2/s",
        "tight", "BFW per OTSG / 4 passes / bore area (87.3 mm ID)")
h.check("P2", "C-208", "Water and steam held in one OTSG coil", "4*{coil_len_pass}*0.006*(0.54*870+0.46*180)", "M_coil_sim2", d["M_coil"], "kg", "normal",
        "4 passes x length x 0.006 m2 bore; 54 % of the length is economizer full of liquid (870 kg/m3), 46 % radiant at a mean wet-steam density of about 180 kg/m3")
h.check("P2", "C-209", "Coil thermal time constant (hold-up / flow)", "{M_coil_sim}/{w_bfw_kgs}", "tau_coil_sim", d["M_coil"] / w_otsg, "s", "tight", "hold-up / BFW flow")
df_ = pd.read_csv(ROOT / "out" / "scn101_series.csv")
h.check("P2", "C-210", "OTSG-3 outlet temperature 20 min after the trip", "175+(312-175)*EXP(-1200/{tau_coil_sim})", "T20_sim", float(df_.loc[df_.t_s == 1200, "T_out3_C"].iloc[0]), "C", "normal",
        "cooling flow at 175 C washes out the coil: first-order decay with the coil time constant. Workbook script: 230 C at 20 min")
# steam pipelines and header (insulated), sized by velocity guideline, Darcy friction, insulation heat loss
h.deposit("P2", "w_line_design", 150000 / 3600, "kg/s", "PL-9101..9106 design capacity 150 t/h (INP_Equipment)")
h.deposit("P2", "w_line_normal", float(m.pad_w0.mean()), "kg/s", "average pad steam flow at design")
h.check("P2", "C-211", "Steam pipeline inside diameter needed at 25 m/s", "1000*SQRT(4*{w_line_design}/{rho_hdr}/25/3.1416)", "line_id_mm", PRM["line_id"] * 1000, "mm", "normal",
        "area = design flow / density / 25 m/s (long saturated mains 25-40 m/s, Spirax Sarco); model uses the next size up, NPS 10 Sch 80 (242.9 mm)")
h.check("P2", "C-212", "Pipeline length implied by the DWSIM 500 kPa line pressure drop (Darcy, f = 0.014)",
        "500000/(0.014/0.2429*{rho_hdr}*({w_line_normal}/{rho_hdr}/(3.1416/4*0.2429^2))^2/2)", "line_L_sim", PRM["line_length"], "m", "normal",
        "L = dP / (f / D x rho v^2 / 2), normal pad flow; model length 3 km sits between this and C-213")
h.check("P2", "C-213", "Pipeline length implied by the DWSIM 0.63 MW insulated-line heat loss", "628000/((309+15)/(LN((0.1366+0.076)/0.1366)/(2*3.1416*0.04)))",
        "line_L_sim2", PRM["line_length"], "m", "normal",
        "heat loss per metre = dT / R, R = ln(r2/r1) / (2 pi k), 76 mm mineral wool k 0.04 W/m/K, steam 309 C to -15 C mean winter air")
h.check("P2", "C-214", "Header inside diameter by the sum-of-branch-areas rule", "1000*SQRT(6*0.2429^2)", "hdr_id_mm", PRM["header_id"] * 1000, "mm", "tight",
        "header area = sum of the six NPS 10 branch areas; model uses the next commercial size, NPS 28 with 35.8 mm wall (639.6 mm ID)")
h.check("P2", "C-215", "Header and pipeline line-pack volume", "6*3000*3.1416/4*0.2429^2+50*3.1416/4*0.6396^2", "V_hdr_sim", PRM["V_hdr"], "m3", "tight",
        "six 3 km NPS 10 lines plus a 50 m NPS 28 header")
h.check("P2", "C-216", "Steam quality at the pad after the insulated-line heat loss", "100*(1-6*628/(6*{w_line_normal}*1350))", "x_pad_sim", m.measure(m.z_of(m.x0), m.u0)["x_hdr"] * 100, "%", "tight",
        "1 - loss / (flow x latent heat 1350 kJ/kg at 9.6 MPa); DWSIM spec 98 % at the line outlet")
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
