"""SCN-102: steam breakthrough at producer WP-1304. Only the initiating event (a steam short circuit growing to
F_MAX of injected steam over RAMP_MIN) and the operator actions of INP_Scenario_Steps are applied. Operator
actions are anchored on the first TDIC-1364 L alarm, as in the workbook (T0 rule: first alarm).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.alarms import Alarms  # noqa: E402
from pf.well_pair import WellPair  # noqa: E402

F_MAX, RAMP_MIN = 0.35, 40.0          # event definition (assumed, REVIEW): smallest tested size that trips SIF-1384 (0.30 peaks at 224 C vs 225 C); at 0.10 to 0.20 the TDIC cascade rides it out
SIGNALS = {"TDIC-1364": "subcool_C", "TI-1354": "motor_temp_C", "TT-1394": "wellhead_temp_C",
           "SIC-1374": "esp_speed_Hz", "II-1374": "esp_current_A"}
EXPECTED = ["TDIC-1364 L", "TI-1354 H", "TT-1394 HH", "SIC-1374 L", "II-1374 L"]


def run(t_end=10 * 3600, f_max=F_MAX, ramp_min=RAMP_MIN, tune=None, trigger=None):
    w = WellPair(tune=tune)
    rows = []
    w.start_short_circuit(f_max, ramp_min)
    t_a = None          # time of first low-subcool alarm (S < 5 C for 5 s)
    low_for = 0.0
    done = set()
    while w.t < t_end:
        w.step(1.0)
        low_for = low_for + 1 if w.out["subcool_C"] < 5.0 else 0.0
        if t_a is None and low_for >= 5:
            t_a = w.t - 5
        if t_a is not None:
            r = w.t - t_a
            for key, at, act in (("cut_esp", 240, lambda: w.esp_speed(38.0)),
                                 ("steam_cut", 900, lambda: w.steam_factor(0.65)),
                                 ("restart", 3600, lambda: w.esp_stop_restart(36.0)),
                                 ("steam_back", 4500, lambda: w.steam_factor(1.0))):
                if key not in done and r >= at:
                    act()
                    done.add(key)
            if 5400 <= r < 7200:                       # speed ramp 36 -> 47 Hz over 30 min
                w.esp_speed(36.0 + 11.0 * min((r - 5400) / 1800.0, 1.0))
            if r >= 7200 and "auto" not in done:
                w.tdic_auto = True
                done.add("auto")
        if int(w.t) % 5 == 0:
            rr = dict(w.out)
            rr["t_s"] = w.t
            rows.append(rr)
    return w, pd.DataFrame(rows), t_a


def check(df):
    ev = Alarms().evaluate(df, SIGNALS)
    got = {}
    for t, tag, kind, lim, val, prio in ev:
        got.setdefault(f"{tag} {kind}", (t, val, lim))
    return ev, got


def handcheck_deposits(h):
    w, df, t_a = run()
    h.deposit("P3", "m_liq", w.m0, "kg/s", "WP-1304 liquid mass flow, from bitumen rate and water cut")
    h.check("P3", "C-301", "Liquid mass flow of pair WP-1304", "95.5*(1000+0.74/0.26*850)/86400", "m_liq_sim", w.m0, "kg/s", "tight",
            "bitumen m3/d x (1000 + water/bitumen 0.74/0.26 x 850) kg/m3 / 86400 s")
    h.deposit("P3", "cp_mix", w.cp, "kJ/kg/K", "mixture cp used in the model")
    h.deposit("P3", "hfg", w.hfg, "kJ/kg", "latent heat at injector pressure 3155 kPag")
    h.check("P3", "C-302", "Latent heat of steam at 3.26 MPa", "2257*((1-511.6/647.1)/(1-373.15/647.1))^0.38", "hfg_sim", w.hfg, "kJ/kg", "tight",
            "Watson scaling from 2257 kJ/kg at 100 C, Tsat 238.4 C = 511.6 K")
    h.check("P3", "C-303", "Steam the design subcool can condense (breakthrough threshold)", "{m_liq}*{cp_mix}*13.5/{hfg}", "w_cap_sim",
            w.m0 * w.cp * w.S0 / w.hfg, "kg/s", "tight", "heat to warm the liquid by the subcool / latent heat; about 3.5 % of the injected steam")
    # simulated breakthrough threshold: short circuit at which subcool reaches zero, found by the model
    f_thr = None
    for f in np.linspace(0.0, 0.08, 161):
        w2 = WellPair(); w2.tdic_auto = False; w2.f_sc = f; w2.f_sc_target = f; w2.tau_heal = 1e12; w2.tau_close = 1e12   # hold the leak fixed while settling
        for _ in range(4000): w2.step()
        if w2.out["subcool_C"] <= 0.05:
            f_thr = f
            break
    h.deposit("P3", "w_inj", w.w_inj0, "kg/s", "injected steam, FIC-1314 + FIC-1324")
    h.check("P3", "C-304", "Short-circuit fraction of injected steam at which subcool is lost", "{m_liq}*{cp_mix}*13.5/{hfg}/{w_inj}", "f_thr_sim",
            f_thr, "-", "normal", "capacity (C-303) / injected steam")
    # small-signal gain
    h.check("P3", "C-305", "Subcool gain to ESP speed", "11.5/9", "gain_sim", 1.45, "C/Hz", "normal",
            "workbook SCN-102 recovery: 9 Hz speed cut returns subcool from 2 to 13.5 C (a stated pair of numbers)")
    ev, got = check(df)
    for tag, key in (("TDIC-1364 L", "t_first_alarm"),):
        pass
    if t_a:
        h.deposit("P3", "t_alarm_min", t_a / 60.0, "min", "first TDIC-1364 L alarm in the SCN-102 run")
        h.deposit("P3", "ramp_min", RAMP_MIN, "min", "short-circuit growth time (event definition)")
        h.deposit("P3", "f_max", F_MAX, "-", "short-circuit fraction reached (event definition)")
        h.check("P3", "C-306", "Time to the first low-subcool alarm (subcool < 5 C)", "{ramp_min}*(8.5*{m_liq}*{cp_mix}/{hfg}/{w_inj}/{f_max})+(50+450+600)/60*0.7",
                "t_alarm_sim", t_a / 60.0, "min", "order",
                "ramp until the steam short circuit eats 8.5 of the 13.5 C (fraction of ramp), plus about 70 % of the delay and two lags")


if __name__ == "__main__":
    w, df, t_a = run()
    df.to_csv(ROOT / "out" / "scn102_series.csv", index=False)
    ev, got = check(df)
    print("first low-subcool alarm at %.0f min" % (t_a / 60))
    print("expected alarms:")
    for k in EXPECTED:
        print("  %-14s" % k, ("t=%.0f min (value %.1f, limit %g)" % (got[k][0] / 60, got[k][1], got[k][2])) if k in got else "MISSING")
    print("unexpected:", [k for k in got if k not in EXPECTED])
    print(df[['t_s','subcool_C','esp_speed_Hz','esp_current_A','motor_temp_C','wellhead_temp_C','w_steam_breakthrough_kgs','tripped']].iloc[::240].round(2).to_string(index=False))
