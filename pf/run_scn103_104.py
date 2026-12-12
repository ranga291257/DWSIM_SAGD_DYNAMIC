"""SCN-103 (FWKO A interface upset, tight emulsion) and SCN-104 (treater B grid trip, dilbit off-spec on BS&W).
Only initiating events and the operator actions of INP_Scenario_Steps are applied; alarms must follow.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.alarms import Alarms  # noqa: E402
from pf.oil_treating import Plant  # noqa: E402

FINES_103, RAMP_103 = 0.7, 40.0     # event definition (assumed, REVIEW): fines factor and growth time
SIGNALS = {"LIC-2202A": "lic_pct_A", "AI-2207A": "wc_pct_A", "AI-2308A": "bsw_pct_A", "LIC-2202B": "lic_pct_B",
           "AI-2207B": "wc_pct_B", "AI-2308B": "bsw_pct_B", "EI-2306B": "grid_kV_B", "EI-2306A": "grid_kV_A", "AT-2603": "lact_bsw_pct"}
EXP103 = ["LIC-2202A H", "AI-2207A H"]
EXP104 = ["EI-2306B L", "AI-2308B H", "AT-2603 H", "AT-2603 HH"]


def _log(p, df):
    pass


def run103(t_end=8 * 3600, fines=FINES_103):
    p = Plant()
    rows = []
    p.A.set_fines(fines, RAMP_103)
    t_a, act = None, set()
    over = 0
    while p.t < t_end:
        p.step(1.0)
        # anchor: first LIC-2202A H (60 %) or AI-2207A H (20 %) alarm, 5 s on-delay
        trig = p.A.out["lic_pct"] > 60 or p.A.out["wc_pct"] > 20
        over = over + 1 if trig else 0
        if t_a is None and over >= 5:
            t_a = p.t - 5
        if t_a is not None:
            r = p.t - t_a
            if "dose" not in act and r >= 180:
                p.A.dose = 85 / 60.0; act.add("dose")
            if "temp" not in act and r >= 300:
                p.A.T = 135.0; act.add("temp")
            if "restore" not in act and r >= 6000:
                p.A.dose = 1.0; p.A.T = 130.0; act.add("restore")
            if "fines_off" not in act and r >= 2400:                 # fines wash out as the Pad 5 flowback ends (event definition)
                p.A.fines_rate = 0.0; p.A.fines_target = 0.0; act.add("fines_off")
            if "fines_off" in act and p.A.fines > 0:
                p.A.fines = max(0.0, p.A.fines - fines / 3600.0)
        if int(p.t) % 5 == 0:
            rr = dict(p.out); rr["t_s"] = p.t; rows.append(rr)
    return p, pd.DataFrame(rows), t_a


def run104(t_end=10 * 3600):
    p = Plant()
    rows = []
    p.B.E = 6.0                                    # transformer trips: grid voltage collapses to 6 kV (workbook step 1)
    act, hh, t_hh = set(), 0, None
    while p.t < t_end:
        p.step(1.0)
        hh = hh + 1 if p.lact > 0.5 else 0
        if t_hh is None and hh >= 60:
            t_hh = p.t
            p.diverted = True                       # operator diverts dilbit to slop on AT-2603 HH
        if p.t >= 90 * 60 and "restore" not in act:
            p.B.E = 18.0; act.add("restore")        # grid restored (workbook step 9)
        if p.t >= 180 * 60 and p.diverted and "sales" not in act:
            p.diverted = False; act.add("sales")
        if int(p.t) % 5 == 0:
            rr = dict(p.out); rr["t_s"] = p.t; rows.append(rr)
    return p, pd.DataFrame(rows), t_hh


def check(df, expected):
    ev = Alarms().evaluate(df, SIGNALS)
    got = {}
    for t, tag, kind, lim, val, _prio in ev:
        got.setdefault(f"{tag} {kind}", (t, val, lim))
    return got, [k for k in expected if k not in got], [k for k in got if k not in expected]


if __name__ == "__main__":
    for name, fn, exp in (("SCN-103", run103, EXP103), ("SCN-104", run104, EXP104)):
        p, df, t_a = fn()
        df.to_csv(ROOT / "out" / f"{name.lower().replace('-', '')}_series.csv", index=False)
        got, miss, extra = check(df, exp)
        print(name, "anchor %s min" % (round(t_a / 60) if t_a else None))
        for k in exp:
            print("   ", k, ("t=%.0f min value %.2f limit %g" % (got[k][0] / 60, got[k][1], got[k][2])) if k in got else "MISSING")
        print("    extra:", {k: round(got[k][0] / 60) for k in extra})
        cols = [c for c in ("lic_pct_A", "wc_pct_A", "rag_m3_A", "bsw_pct_A", "bsw_pct_B", "grid_kV_B", "lact_bsw_pct", "diverted") if c in df]
        print(df[["t_s"] + cols].iloc[::480].round(2).to_string(index=False))


def handcheck_deposits(h):
    from pf.oil_treating import Plant
    p = Plant(); A = p.A
    h.deposit("P4", "S04_kgh", 793713.4, "kg/h", "OUT_Sim_Streams CPF S04, FWKO feed (both trains)")
    h.check("P4", "C-401", "FWKO feed per train", "{S04_kgh}/2/930", "Qf_sim", A.Q_f, "m3/h", "tight",
            "stream mass flow / 2 trains / mixture density 930 kg/m3 (between the 925 and 935 kg/m3 phase densities)")
    h.check("P4", "C-402", "FWKO volume at 20 min residence", "{Qf_sim}*20/60", "V_fwko_sim", A.V_f, "m3", "tight",
            "feed rate x residence; compare the workbook's 140 interface hold-up")
    h.check("P4", "C-403", "Separation ratio t/t_settle of the FWKO from the 10 % water-in-oil rule", "-LN((0.27*{Qf_sim}*0.1/0.9)/(0.73*{Qf_sim}))", "xi0_sim", A.xi0, "-", "tight",
            "oil 27 %, water 73 % of feed; oil carries 10/90 water per oil; carried water / feed water = exp(-xi)")
    A2 = Plant().A; A2.T = 135.0
    h.check("P4", "C-404", "Separation speed-up from +5 C at 130 C", "1/0.5^(5/25)", "T_gain_sim", A2.xi() / A.xi(), "-", "tight",
            "rule of thumb: heavy-oil viscosity halves per 25 C near 130 C (model: Andrade B = 4500 K)")
    h.check("P4", "C-405", "Treater separation ratio from the two design rules", "LN(10/0.3)", "xi0t_sim", A.xit0, "-", "tight", "ln(10 % in / 0.3 % out)")
    p2 = Plant(); p2.B.E = 6.0
    for _ in range(14400): p2.step()
    h.check("P4", "C-406", "Treater B BS&W at 6 kV (steady)", "10*EXP(-3.5*(1+0.63*(6/18)^2)/1.63)", "bsw6_sim", p2.B.bsw * 100, "vol %", "tight",
            "ANCHOR, not independent: the field constant 0.63 was chosen so this gives the workbook's own SCN-104 end value of 1.0 %")
    h.deposit("P4", "bsw_B6", p2.B.bsw * 100, "vol %", "treater B steady BS&W at 6 kV")
    p3, df, t_hh = run104(t_end=4 * 3600)
    h.check("P4", "C-407", "Time to LACT BS&W high-high (0.5 %) after the treater B trip", "30+(25+20)*(-LN(1-(0.5-0.3)/(({bsw_B6}-0.3)/2)))",
            "t_hh_sim", t_hh / 60.0, "min", "normal",
            "dead time 30 min + (treater lag 25 min + LACT lag 20 min) x -ln(1 - fraction of the final rise needed)")
    p4, df3, t_a = run103()
    h.deposit("P4", "wc_peak", df3["wc_pct_A"].max(), "vol %", "FWKO A peak oil water cut in SCN-103")
    h.check("P4", "C-408", "FWKO A water cut with tight emulsion (steady value for fines 0.7)", "100*(0.73*{Qf_sim}*EXP(-3.19*(1-0.25*0.7)^2))/((0.73*{Qf_sim}*EXP(-3.19*(1-0.25*0.7)^2))+0.27*{Qf_sim})",
            "wc_peak_sim", df3["wc_pct_A"].max(), "vol %", "order",
            "xi falls with droplet size squared; the peak in the run is lower than steady state because the ramp and the oil-zone lag (27 min) prevent it settling")
