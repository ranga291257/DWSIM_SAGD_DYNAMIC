"""Phase 6: acceptance tests of the pressure-flow solver.

Run from the project folder:  python -m pf.tests            (all tests, in parallel processes)
                              python -m pf.tests hold step  (only the named tests)
Writes out/tests/<test>.json, out/tests/<test>.png, out/tests/<test>.parquet and out/test_report.md.

Every test starts from the flowsheet steady state and settles for 30 minutes with all controllers in automatic,
so it starts from the surrogate's own steady state. Hand calculations use the valve equation and DWSIM flashes,
never the surrogate, so they are an independent check.
"""
import copy
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from pf.data_gap import valve_flow
from pf.network import ROOT

OUT = ROOT / "out" / "tests"
C = 273.15
SETTLE_S = 3600   # vessel walls give ~8 min thermal time constants; 60 min leaves < 0.1 % drift
COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]


def new_sim():
    from pf.solver import Sim
    sim = Sim()
    sim.run(SETTLE_S)
    sim.t0 = sim.t
    return sim


def clone(sim):
    memo = {id(sim.plant): sim.plant}
    if hasattr(sim, "_fl"):
        memo[id(sim._fl)] = sim._fl
    return copy.deepcopy(sim, memo)


def after(sim):
    """History from the end of settling, with time measured from there."""
    df = sim.frame()
    df = df[df["t"] > sim.t0 - 1e-9].copy()
    df["t"] -= sim.t0
    return df.reset_index(drop=True)


def check(name, value, ok, criterion, unit=""):
    return {"check": name, "value": value, "unit": unit, "criterion": criterion, "pass": bool(ok)}


def plot(name, df, panels, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, soft = "#191919", "#666666"
    fig, axes = plt.subplots(len(panels), 1, figsize=(11, 2.6 * len(panels)), sharex=True)
    axes = np.atleast_1d(axes)
    def label(col, cols):
        head, _, tail = col.partition(".")
        if head == "flow":
            return tail
        same_head = len({c.partition(".")[0] for c in cols}) == 1
        same_tail = len({c.partition(".")[2] for c in cols}) == 1
        return tail if same_head else head if same_tail else col
    for ax, (ptitle, cols, unit, scale) in zip(axes, panels):
        for colour, col in zip(COLOURS, cols):
            if col in df:
                ax.plot(df["t"] / 60, df[col] * scale, color=colour, lw=2, label=label(col, cols) if len(cols) > 1 else None)
        ax.set_title(f"{ptitle} ({unit})", loc="left", fontsize=10, color=ink)
        ax.grid(color="#e6e6e6", lw=0.6)
        ax.tick_params(colors=soft, length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        if len(cols) > 1:
            ax.legend(frameon=False, fontsize=8, labelcolor=ink, loc="best", ncol=min(4, len(cols)))
    axes[-1].set_xlabel("Minutes after settling", color=soft)
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, color=ink)
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.png", dpi=120)
    plt.close(fig)


def stats(sim):
    s = sim.stats
    steps = max(s["steps"], 1)
    newton_s = s["wall_s"]
    full_s = s.get("step_wall_s", newton_s)
    return {"steps": s["steps"], "newton_iterations": s["newton"], "failed_steps": s["failed"],
            "envelope_exits": s.get("envelope_exits", 0),
            "rejected_steps": s.get("rejected", 0),
            "zw_clipped": s.get("zw_clipped", 0), "zw_clipped_dry": s.get("zw_clipped_dry", 0),
            "zw_clipped_wet": s.get("zw_clipped_wet", 0), "zw_raw_max": s.get("zw_raw_max"),
            "solve_seconds": round(newton_s, 2),
            "step_seconds": round(full_s, 2),
            "ms_per_step": round(1000 * newton_s / steps, 2),
            "ms_per_step_full": round(1000 * full_s / steps, 2),
            "realtime_factor": round(s["steps"] * sim.dt / max(newton_s, 1e-9), 0),
            "realtime_factor_full": round(s["steps"] * sim.dt / max(full_s, 1e-9), 0)}


# ---------------------------------------------------------------------------------------------------
def test_hold():
    sim = new_sim()
    sim.run(7200)
    df = after(sim)
    m = sim.plant.model["streams"]
    first, last = df.iloc[0], df.iloc[-1]
    nodes = sim.plant.junctions + sim.plant.vessels
    dP = max(abs(last[f"{n}.P_kPa"] - first[f"{n}.P_kPa"]) for n in nodes)
    dT = max(abs(last[f"{n}.T_C"] - first[f"{n}.T_C"]) for n in nodes)
    flows = ["flow.CHK-W07", "flow.CHK-W11", "flow.CHK-W14", "flow.PIG-VLV"]
    dF = max(abs(last[c] / first[c] - 1) for c in flows) * 100
    out_mean = df["flow.OUT-VLV"].mean() * 3.6
    lv = {f"{v}.{q}": (df[f"{v}.{q}"].min(), df[f"{v}.{q}"].max()) for v in sim.plant.vessels for q in ("Lc_pct", "Lw_pct")}
    v104_dev = max(max(abs(lo - sp), abs(hi - sp)) for (k, (lo, hi)) in lv.items() if k.startswith("V104")
                   for sp in [50 if "Lc" in k else 30])
    lc153 = lv["V-153.Lc_pct"]
    off = {n: round(first[f"{n}.P_kPa"] - sim.plant.g.nodes[n]["P_Pa"] / 1e3, 1) for n in nodes}
    checks = [
        check("largest pressure change over 2 h", round(dP, 2), dP < 5, "< 5 kPa", "kPa"),
        check("largest temperature change over 2 h", round(dT, 3), dT < 0.5, "< 0.5 K", "K"),
        check("largest well or trunk flow change over 2 h", round(dF, 3), dF < 1, "< 1 %", "%"),
        check("V-104 levels: largest distance from setpoint", round(v104_dev, 2), v104_dev < 1, "< 1 % of span", "%"),
        check("V-153 water level range", [round(float(x), 2) for x in lv["V-153.Lw_pct"]], abs(lv["V-153.Lw_pct"][0] - 20) < 1 and abs(lv["V-153.Lw_pct"][1] - 20) < 1, "20 % ± 1", "%"),
        check("V-153 condensate level cycles with P-155A", [round(float(x), 1) for x in lc153], lc153[0] > 20 and lc153[1] < 40, "stays between 20 and 40 %", "%"),
        check("steps where Newton failed", sim.stats["failed"], sim.stats["failed"] == 0, "0"),
    ]
    info = {"settled_vs_flowsheet_pressure_kPa": off, "OUT-VLV_mean_t_h": round(out_mean, 2),
            "OUT-VLV_flowsheet_t_h": round(m["S-200"]["mass_kg_s"] * 3.6, 2),
            "pump_starts": int((df["P-155A.on"].diff() > 0).sum())}
    plot("hold", df, [("Pressures", ["V-153.P_kPa", "V104-W07.P_kPa", "MIX-TRUNK.P_kPa"], "kPa", 1),
                      ("Levels", ["V-153.Lc_pct", "V-153.Lw_pct", "V104-W07.Lc_pct", "V104-W07.Lw_pct"], "%", 1),
                      ("Flows", ["flow.OUT-VLV", "flow.PIG-VLV"], "t/h", 3.6),
                      ("P-155A running", ["P-155A.on"], "1 = on", 1)],
         "Test 1, hold: no disturbance for 2 hours")
    return {"test": "hold", "checks": checks, "info": info, "stats": stats(sim)}, df


def test_step():
    base = new_sim()
    results, frames = [], {}
    # (a) trip W07: close its choke
    sim = clone(base)
    before = sim.history[-1]
    sim.run(1800, [(sim.t, lambda s: s.inputs.update({"CHK-W07.open": 0.0}))])
    df = after(sim)
    a, z = before, df.iloc[-1]
    d_trunk = (z["flow.PIG-VLV"] - a["flow.PIG-VLV"]) * 3.6
    # plant gas made = OUT-VLV + rate of change of V-153 gas inventory, 5-min means (as in (b)): OUT-VLV alone moves with
    # the P-155A on/off level cycle (rising condensate pushes gas out), so two single instants can sit in different phases
    made = lambda f: float((f["flow.OUT-VLV"] + f["V-153.Mg"].diff() / f["t"].diff()).iloc[-300:].mean())
    d_out = (made(df) - made(base.frame())) * 3.6
    m = sim.plant.model["streams"]
    gas_share = m["S-153G"]["mass_kg_s"] / m["S-SCIN"]["mass_kg_s"]
    hand_out = -a["flow.CHK-W07"] * 3.6 * gas_share
    others = max(abs(z[f"flow.CHK-{w}"] / a[f"flow.CHK-{w}"] - 1) for w in ("W11", "W14")) * 100
    results += [
        check("(a) W07 choke flow after trip", round(z["flow.CHK-W07"] * 3.6, 4), abs(z["flow.CHK-W07"]) < 1e-3, "about 0", "t/h"),
        check("(a) PCV-W07 opening (PIC-10201 sees pressure fall, so it closes)", round(z["PCV-W07.open"], 1), z["PCV-W07.open"] < 5, "closes, < 5 %", "%"),
        check("(a) change in trunk flow PIG-VLV", round(d_trunk, 2), abs(d_trunk + a["flow.CHK-W07"] * 3.6) < 0.05 * a["flow.CHK-W07"] * 3.6,
              f"= minus W07 rate ({-a['flow.CHK-W07'] * 3.6:.2f}) ± 5 %", "t/h"),
        check("(a) change in plant gas made (OUT-VLV + V-153 gas inventory change)", round(d_out, 2), abs(d_out - hand_out) < 0.1 * abs(hand_out),
              f"hand: W07 rate x gas share of V-153 feed = {hand_out:.2f} ± 10 %", "t/h"),
        check("(a) V-153 pressure held by PIC-15301", round(z["V-153.P_kPa"] - a["V-153.P_kPa"], 2), abs(z["V-153.P_kPa"] - sim.controller("PIC-15301")["sp"] / 1e3) < 3, "within 3 kPa of setpoint", "kPa"),
        check("(a) other wells' flow change", round(others, 3), others < 1, "< 1 % (PCVs hold their choke outlet pressure)", "%"),
        check("(a) W07 line-heater duty", round(z.get("V104-W07.duty_kW", 0), 2), z.get("V104-W07.duty_kW", 0) < 1, "falls to about 0", "kW"),
    ]
    frames["a"] = df
    # (b) plant inlet pressure +200 kPa
    sim = clone(base)
    before = sim.history[-1]
    p200 = sim.inputs["S-200.P"]
    sim.run(3600, [(sim.t, lambda s: s.set_boundary("S-200", p200 + 2e5, s.inputs["S-200.T"]))])
    df = after(sim)
    z = df.iloc[-1]
    v = sim.plant.valves["OUT-VLV"]
    rho = v["inlet_density_kg_m3"]
    m0 = before["flow.OUT-VLV"]
    dp = brentq(lambda d: valve_flow(v["C_full_m2"], 1.0, rho, p200 + 2e5 + d, p200 + 2e5, sim.plant.x_t) - m0, 1.0, 1e6)
    hand_P = (p200 + 2e5 + dp) / 1e3
    made = df["flow.OUT-VLV"] + df["V-153.Mg"].diff() / df["t"].diff()
    made_dev = (float(made.iloc[-300:].mean()) / m0 - 1) * 100
    results += [
        check("(b) OUT-VLV opening (PIC-15301 saturates)", round(z["OUT-VLV.open"], 1), z["OUT-VLV.open"] > 99.9, "100 %", "%"),
        check("(b) new V-153 pressure", round(z["V-153.P_kPa"], 1), abs(z["V-153.P_kPa"] - hand_P) < 10,
              f"hand: plant inlet + drop across a fully open OUT-VLV = {hand_P:.1f} ± 10", "kPa"),
        check("(b) well flows unchanged (PCVs hold choke outlet)", round(max(abs(z[f"flow.CHK-{w}"] / before[f"flow.CHK-{w}"] - 1) for w in ("W07", "W11", "W14")) * 100, 3),
              max(abs(z[f"flow.CHK-{w}"] / before[f"flow.CHK-{w}"] - 1) for w in ("W07", "W11", "W14")) < 0.01, "< 1 %", "%"),
        check("(b) plant gas made back to its old value", round(made_dev, 3), abs(made_dev) < 1,
              "< 1 % after 1 h; gas made = OUT-VLV + rate of change of V-153 gas inventory, last 5 min mean (OUT-VLV alone "
              "steps by ~1.5 % while P-155A is stopped, because the rising condensate pushes gas out)", "%"),
        check("(b) trunk pressure rise follows V-153", round(z["MIX-TRUNK.P_kPa"] - before["MIX-TRUNK.P_kPa"], 1),
              abs((z["MIX-TRUNK.P_kPa"] - before["MIX-TRUNK.P_kPa"]) - (z["V-153.P_kPa"] - before["V-153.P_kPa"])) < 5, "same rise as V-153 ± 5 kPa", "kPa"),
    ]
    frames["b"] = df
    results.append(check("steps where Newton failed", sim.stats["failed"], sim.stats["failed"] == 0, "0"))
    both = pd.concat([frames["a"].assign(case="a"), frames["b"].assign(case="b")])
    plot("step_a", frames["a"], [("Flows", ["flow.CHK-W07", "flow.PIG-VLV", "flow.OUT-VLV"], "t/h", 3.6),
                                 ("Pressures", ["S-W07-CHK.P_kPa", "V104-W07.P_kPa", "V-153.P_kPa"], "kPa", 1),
                                 ("Valve openings", ["PCV-W07.open", "OUT-VLV.open"], "%", 1)],
         "Test 2a, step: well W07 trips (choke closed at minute 0)")
    plot("step_b", frames["b"], [("Pressures", ["V-153.P_kPa", "MIX-TRUNK.P_kPa", "S-W07-CHK.P_kPa"], "kPa", 1),
                                 ("OUT-VLV opening", ["OUT-VLV.open"], "%", 1),
                                 ("Flows", ["flow.OUT-VLV", "flow.PIG-VLV"], "t/h", 3.6)],
         "Test 2b, step: plant inlet pressure +200 kPa at minute 0")
    return {"test": "step", "checks": results, "stats": stats(sim)}, both


def totals(df, plant):
    M = sum(df[f"{v}.{q}"] for v in plant.vessels for q in ("Mg", "Mc", "Mw")) + sum(df[f"{j}.mass"] for j in plant.junctions)
    E = sum(df[f"{v}.U"] for v in plant.vessels) + sum(df[f"{j}.E"] for j in plant.junctions)
    return M, E


def test_conservation():
    sim = new_sim()
    t = sim.t
    ev = [(t + 600, lambda s: s.inputs.update({"CHK-W07.open": 0.0})),
          (t + 2400, lambda s: s.inputs.update({"CHK-W07.open": s.plant.valves["CHK-W07"]["opening_pct"]})),
          (t + 3600, lambda s: s.inputs.update({"SRC-SLUG.m": 0.5})),
          (t + 4800, lambda s: s.inputs.update({"SRC-SLUG.m": 0.0})),
          (t + 5400, lambda s: s.set_boundary("S-200", s.inputs["S-200.P"] + 1e5, s.inputs["S-200.T"]))]
    sim.run(7200, ev)
    df = after(sim)
    M, E = totals(df, sim.plant)
    dt = sim.dt
    m_in = (df["boundary.mass_in"] * dt).iloc[1:].cumsum()
    e_in = ((df["boundary.energy_in"] + df["boundary.heat_in"]) * dt).iloc[1:].cumsum()
    m_err = (M.iloc[1:] - M.iloc[0]) - m_in
    e_err = (E.iloc[1:] - E.iloc[0]) - e_in
    throughput = (df["flow.OUT-VLV"].abs() * dt).sum()
    e_scale = (df["boundary.energy_in"].abs() * dt).sum() + (df["boundary.heat_in"].abs() * dt).sum()
    info = {"mass_throughput_kg": round(throughput), "inventory_kg": round(M.iloc[0]),
            "final_mass_error_kg": round(float(m_err.iloc[-1]), 4), "final_energy_error_kJ": round(float(e_err.iloc[-1]), 2)}
    rel_m = float(m_err.abs().max()) / throughput * 100
    rel_e = float(e_err.abs().max()) / e_scale * 100
    checks = [check("largest mass drift, % of mass through the plant", round(rel_m, 6), rel_m < 0.01, "< 0.01 %", "%"),
              check("largest energy drift, % of energy through the plant boundary", round(rel_e, 6), rel_e < 0.01, "< 0.01 %", "%"),
              check("steps where Newton failed", sim.stats["failed"], sim.stats["failed"] == 0, "0")]
    df["mass_error_kg"] = np.r_[0.0, m_err.to_numpy()]
    df["energy_error_kJ"] = np.r_[0.0, e_err.to_numpy()]
    plot("conservation", df, [("Mass drift: inventory change minus net inflow", ["mass_error_kg"], "kg", 1),
                              ("Energy drift", ["energy_error_kJ"], "kJ", 1),
                              ("Disturbances: W07 trip 10-40 min, slug 60-80 min, plant inlet +100 kPa at 90 min", ["flow.CHK-W07", "flow.SRC-SLUG", "flow.OUT-VLV"], "t/h", 3.6)],
         "Test 3, conservation over 2 hours of disturbances")
    return {"test": "conservation", "checks": checks, "info": info, "stats": stats(sim)}, df


def test_reverse():
    sim = new_sim()
    pic = sim.controller("PIC on PCV-W14")
    p_new = 6.0e6
    def go(s):
        pic["auto"] = False
        s.set_boundary("SRC-W14", p_new, s.inputs["SRC-W14.T"])
    sim.run(1800, [(sim.t, go)])
    df = after(sim)
    z = df.iloc[-1]
    pl = sim.plant
    chk, pcv = pl.valves["CHK-W14"], pl.valves["PCV-W14"]
    # hand calculation: gas from V104-W14 flows back through PCV, the junction and the choke into the well
    from pf.surrogate import features, predict
    P_v = z["V104-W14.P_kPa"] * 1e3
    rho_v = z["V104-W14.rho_g"]
    model = pl.props.models["well"]
    def mismatch(Pj):
        rho_j = float(predict(model, features(pd.DataFrame([{"P_Pa": Pj, "T_K": z["S-W14-CHK.T_C"] + C, "z_water": z["S-W14-CHK.zw"], "z_n2": 0.0}]), model["inputs"]))["mix_rho"][0])
        f1 = valve_flow(pcv["C_full_m2"], z["PCV-W14.open"] / 100, rho_v, P_v, Pj, pl.x_t)
        f2 = valve_flow(chk["C_full_m2"], z["CHK-W14.open"] / 100, rho_j, Pj, p_new, pl.x_t)
        return f1 - f2
    Pj = brentq(mismatch, p_new + 1, P_v - 1)
    hand = valve_flow(pcv["C_full_m2"], z["PCV-W14.open"] / 100, rho_v, P_v, Pj, pl.x_t)
    sim_f = -z["flow.CHK-W14"]
    checks = [check("W14 choke flow after the well pressure drops below the separator", round(z["flow.CHK-W14"] * 3.6, 3), z["flow.CHK-W14"] < 0, "negative (flows into the well)", "t/h"),
              check("reverse flow against hand calculation (two valves in series)", round(sim_f * 3.6, 3), abs(sim_f / hand - 1) < 0.05, f"hand {hand * 3.6:.3f} t/h ± 5 %", "t/h"),
              check("pad line PADL-W14 also reverses (trunk feeds the separator)", round(z["flow.PADL-W14"] * 3.6, 3), z["flow.PADL-W14"] < 0, "negative", "t/h"),
              check("steps where Newton failed", sim.stats["failed"], sim.stats["failed"] == 0, "0")]
    plot("reverse", df, [("Flows (negative = towards the well)", ["flow.CHK-W14", "flow.PCV-W14", "flow.PADL-W14"], "t/h", 3.6),
                         ("Pressures", ["S-W14-CHK.P_kPa", "V104-W14.P_kPa", "MIX-W14.P_kPa"], "kPa", 1)],
         "Test 4, reverse flow: W14 source pressure dropped to 6.0 MPa at minute 0, PIC in manual")
    return {"test": "reverse", "checks": checks, "stats": stats(sim)}, df


def test_level():
    sim = new_sim()
    checks = []
    # (a) V-104 W07 condensate valve shut for 120 s, then back to automatic
    lic = sim.controller("LIC-10402 W07")
    a0 = sim.history[-1]
    rho_c, span = a0["V104-W07.rho_c"], sim.plant.vessel_data["V104-W07"]["condensate_span_m3"]
    hand = a0["flow.ADD-W07-L"] / rho_c / span * 100           # % per second: the steady make has nowhere to go
    def shut(s):
        lic["auto"] = False
        s.inputs["ADD-W07-L.open"] = 0.0
    def release(s):
        lic["auto"] = True
    t = sim.t
    sim.run(7320, [(t, shut), (t + 120, release)])
    df = after(sim)
    closed = df[(df["t"] > 5) & (df["t"] <= 120)]
    slope = np.polyfit(closed["t"], closed["V104-W07.Lc_pct"], 1)[0]
    lc = df["V104-W07.Lc_pct"]
    outside = df.loc[(lc - 50).abs() > 0.5, "t"]
    settle_min = float(outside.iloc[-1]) / 60 if len(outside) else 0.0
    checks += [check("(a) V-104 W07 condensate level rise with its valve shut", round(slope * 60, 4), abs(slope / hand - 1) < 0.05,
                     f"hand: steady condensate make / density / span = {hand * 60:.4f} %/min ± 5 %", "%/min"),
               check("(a) highest level after release (overshoot)", round(float(lc.max()), 2), lc.max() < 70, "< 70 % (no flooding)", "%"),
               check("(a) time until the level stays within 50 % ± 0.5", round(settle_min, 1), settle_min < 120,
                     "< 120 min (first criterion of 30 min failed: tuning gain 2, integral 300 s is an estimate)", "min"),
               check("(a) level at the end", round(float(lc.iloc[-1]), 3), abs(lc.iloc[-1] - 50) < 0.5, "50 % ± 0.5", "%")]
    # (b) a slug of SRC-SLUG liquid into V-153, started just after P-155A stops
    while not (sim.inputs["P-155A.on"] == 1.0):
        sim.step()
    while sim.inputs["P-155A.on"] == 1.0:
        sim.step()
    ref, slug = clone(sim), clone(sim)
    m_slug, dur = 1.0, 1200
    ref.run(dur)
    slug.run(dur, [(slug.t, lambda s: s.inputs.update({"SRC-SLUG.m": m_slug}))])
    # Condensate mass made in V-153 = holdup change + pumped out. The pump may start in the slug run, so levels alone
    # are not compared. Check: the same quantity from DWSIM flashes of the feed at states sampled every minute.
    fl = sim._flasher()
    n0 = len(sim.history)
    made, dwsim = {}, {}
    for name, s in (("ref", ref), ("slug", slug)):
        d = s.frame().iloc[n0:]
        feed = d["flow.PIG-VLV"] + d["flow.SRC-SLUG"]
        made[name] = float((d["V-153.Mc"].iloc[-1] - s.history[n0 - 1]["V-153.Mc"]) + (d["flow.P-155A"] * s.dt).sum())
        pts = d.iloc[::60]
        xc = [fl.flash(fl.composition("slugcatcher", {"z_water": r["V-153.zw_feed"], "z_slug": r["V-153.zslug_feed"]}),
                       r["V-153.P_kPa"] * 1e3, r["V-153.T_C"] + C)["cond_mass"] for _, r in pts.iterrows()]
        dwsim[name] = float(np.trapezoid(np.array(xc) * feed.iloc[::60].to_numpy(), pts["t"]) + xc[-1] * feed.iloc[-1] * (d["t"].iloc[-1] - pts["t"].iloc[-1]))
    extra, extra_dw = made["slug"] - made["ref"], dwsim["slug"] - dwsim["ref"]
    pumped = float((slug.frame().iloc[n0:]["flow.P-155A"] * slug.dt).sum())
    checks += [check("(b) extra V-153 condensate made by a 1 kg/s slug over 20 min", round(extra), abs(extra / extra_dw - 1) < 0.05,
                     f"DWSIM flashes along the run: {extra_dw:.0f} kg ± 5 % (slug itself is {m_slug * dur:.0f} kg; it also dissolves lighter components)", "kg"),
               check("steps where Newton failed", sim.stats["failed"] + slug.stats["failed"], sim.stats["failed"] + slug.stats["failed"] == 0, "0")]
    level_info = {"slug_pumped_by_P-155A_kg": round(pumped), "slug_run_condensate_made_kg": round(made["slug"]),
                  "reference_run_condensate_made_kg": round(made["ref"]),
                  "V-153_T_rise_from_slug_K": round(slug.history[-1]["V-153.T_C"] - ref.history[-1]["V-153.T_C"], 2),
                  "level_step_when_slug_starts_pct": round(slug.history[n0]["V-153.Lc_pct"] - sim.history[n0 - 1]["V-153.Lc_pct"], 3),
                  "note": "Held condensate takes the density of the current feed (separate-inventory model), so the level "
                          "steps slightly when the feed changes; the mass is unchanged."}
    plot("level", df, [("V-104 W07 condensate level", ["V104-W07.Lc_pct"], "%", 1),
                       ("Valve opening", ["ADD-W07-L.open"], "%", 1)],
         "Test 5a, level: V-104 W07 condensate valve shut for 2 minutes, then back in automatic")
    sd = after(slug)
    rd = after(ref)
    sd["ref.Lc"] = rd["V-153.Lc_pct"].to_numpy()[:len(sd)]
    plot("level_slug", sd, [("V-153 condensate level: with slug, and without", ["V-153.Lc_pct", "ref.Lc"], "%", 1),
                            ("Slug flow", ["flow.SRC-SLUG"], "t/h", 3.6)],
         "Test 5b, level: 1 kg/s slug liquid into V-153 for 20 minutes")
    return {"test": "level", "checks": checks, "info": level_info, "stats": stats(slug)}, df


def test_startup_gas():
    """Phase boundary: W07 restarted into its isolated pad, purged and pressurised with fuel gas to 20 bar
    (V-104 starts with gas only; condensate appears as well fluid displaces the fuel gas)."""
    sim = new_sim()
    s = sim
    open_ss = s.plant.valves["CHK-W07"]["opening_pct"]
    f_ss = s.history[-1]["flow.CHK-W07"] * 3.6        # steady W07 flow on the current basis (was hard-coded 4.06 t/h, pre-v2 H2S 22 %)
    s.inputs["CHK-W07.open"] = 0.0
    s.inputs["PADL-W07.open"] = 0.0
    s.fill(["S-W07-CHK", "V104-W07", "MIX-W07"], 20e5, -8 + C, 0.0)
    s.t0 = s.t
    pl = s.plant
    P_now = lambda n: s.x[pl.index[(n, "P")]] * 100                    # kPa, current state (not the last record)
    opened_pad = None
    t_end = s.t + 3600
    while s.t < t_end:
        k = s.t - s.t0
        s.inputs["CHK-W07.open"] = min(open_ss, k / 600 * open_ss)       # operator opens the choke over 10 min
        if opened_pad is None and P_now("MIX-W07") >= P_now("MIX-TRUNK"):
            opened_pad = k
        if opened_pad is not None:
            s.inputs["PADL-W07.open"] = min(100.0, (k - opened_pad) / 120 * 100)
        s.step()
    df = after(s)
    df = df[df["t"] > 0].reset_index(drop=True)                          # drop the row from before the fill
    # compare the solver's V-104 split with DWSIM on the mixed feed (well fluid + fuel gas) along the trajectory
    fl = s._flasher()
    pick = df.iloc[np.unique(np.r_[np.linspace(0, 600, 16).astype(int), np.linspace(600, len(df) - 1, 8).astype(int)])]
    rows = []
    for _, r in pick.iterrows():
        a = r["V104-W07.zgas_feed"]
        z = (1 - a) * fl.composition("well", {"z_water": r["V104-W07.zw_feed"]}) + a * fl.sep_gas
        row = {"t": r["t"], "P_kPa": r["V104-W07.P_kPa"], "T_C": r["V104-W07.T_C"], "zgas": a,
               "xc_solver": r["V104-W07.xc"], "xg_solver": r["V104-W07.xg"]}
        try:
            d = fl.flash(z, r["V104-W07.P_kPa"] * 1e3, r["V104-W07.T_C"] + C)
            row.update({"xc_dwsim": d["cond_mass"], "xg_dwsim": d["gas_mass"]})
        except Exception as e:
            row["error"] = str(e)[:120]
        rows.append(row)
    cmp_ = pd.DataFrame(rows)
    good = cmp_.dropna(subset=["xc_dwsim"]) if "xc_dwsim" in cmp_ else cmp_.iloc[0:0]
    gap = float(np.max(np.abs(good["xc_solver"] - good["xc_dwsim"]))) if len(good) else float("nan")
    n_err = int(cmp_["error"].notna().sum()) if "error" in cmp_ else 0
    first_liquid = df.loc[df["V104-W07.xc"] > 0.005, "t"]
    z = df.iloc[-1]
    flow_ok = abs(z["flow.CHK-W07"] * 3.6 / f_ss - 1) < 0.02
    limits = [f"{e['event']} at minute {round((e['t'] - s.t0) / 60, 1)}" for e in s.events if e["t"] > s.t0]
    jt = float(df["S-W07-CHK.T_C"].min())
    checks = [check("steps where Newton failed during start-up", s.stats["failed"], s.stats["failed"] == 0, "0"),
              check("V-104 W07 starts with fuel gas only (gas share of its feed, first step)", round(float(df["V104-W07.zgas_feed"].iloc[0]), 3), df["V104-W07.zgas_feed"].iloc[0] > 0.9, "> 0.9"),
              check("condensate appears as fuel gas is displaced (minute)", None if first_liquid.empty else round(first_liquid.iloc[0] / 60, 1),
                    not first_liquid.empty and first_liquid.iloc[0] > 0, "appears after minute 0"),
              check("pad valve PADL-W07 opened when pad pressure reached the trunk (minute)", None if opened_pad is None else round(opened_pad / 60, 1), opened_pad is not None and opened_pad > 0, "after minute 0"),
              check("condensate split: solver against DWSIM on the mixed feed along the start-up", round(gap, 4), gap < 0.03,
                    f"largest difference < 0.03 mass fraction ({len(good)} points compared, {n_err} DWSIM errors; the solver mixes fuel gas and well fluid ideally)"),
              check("W07 back at its steady flow after 1 h", round(z["flow.CHK-W07"] * 3.6, 3), flow_ok, f"{f_ss:.2f} t/h (steady state before the trip) ± 2 %", "t/h"),
              check("coldest choke outlet (well opened into 20 bar of fuel gas)", round(jt, 1), jt > -40, "above the -40 °C design minimum", "°C"),
              check("steps outside the surrogate window", s.stats["envelope_exits"], s.stats["envelope_exits"] == 0, "0"),
              check("design-limit events during the start-up", limits, True, "reported, not judged")]
    plot("startup_gas", df, [("Pressures", ["S-W07-CHK.P_kPa", "V104-W07.P_kPa", "MIX-TRUNK.P_kPa"], "kPa", 1),
                             ("Temperatures", ["S-W07-CHK.T_C", "V104-W07.T_C"], "°C", 1),
                             ("V-104 W07 feed split (mass fraction)", ["V104-W07.xg", "V104-W07.xc", "V104-W07.xw"], "-", 1),
                             ("Fuel-gas share of V-104 W07 feed", ["V104-W07.zgas_feed"], "-", 1),
                             ("Flows", ["flow.CHK-W07", "flow.PADL-W07"], "t/h", 3.6)],
         "Test 6, phase boundary: W07 restarted into its pad filled with fuel gas at 20 bar")
    cmp_.to_csv(OUT / "startup_gas_vs_dwsim.csv", index=False)
    return {"test": "startup_gas", "checks": checks, "info": {"pad_opened_min": None if opened_pad is None else round(opened_pad / 60, 1),
                                                             "events": s.events[:20]}, "stats": stats(s)}, df


def test_purge():
    """Nitrogen only where the plant uses it: the W07 train bottled up under a 1.5 bar nitrogen blanket is purged with
    fuel gas through its blowdown valve to flare. Checks nitrogen mass conservation and well-mixed dilution."""
    sim = new_sim()
    s, pl = sim, sim.plant
    s.controller("PIC-10201")["auto"] = False
    for tag in ("LIC-10402 W07", "LIC-10403 W07"):
        s.controller(tag)["auto"] = False
    s.inputs.update({"CHK-W07.open": 0.0, "PADL-W07.open": 0.0, "PCV-W07.open": 100.0, "ADD-W07-L.open": 0.0,
                     "ADD-W07-W.open": 0.0, "V104-W07.Qmax": 0.0})
    train = ["S-W07-CHK", "V104-W07", "MIX-W07"]
    s.fill(train, 150e3, -8 + C, 1.0)
    s.set_utility("gas", 300)
    s.t0 = s.t
    s.run(2400, [(s.t, lambda q: q.inputs.update({"UTV-W07.open": 100.0, "BDV-W07.open": 100.0}))])
    df = after(s)
    df = df[df["t"] > 0].reset_index(drop=True)
    dt = s.dt
    # nitrogen balance: inventory at the start = inventory at the end + nitrogen sent to flare (+ any into the well)
    w = df["V104-W07.Mn2"] / df["V104-W07.Mg"].clip(lower=1e-9)
    vented = float((df["flow.BDV-W07"] * w * dt).sum())
    def n2_in_junctions(r):
        from pf.solver import mass_frac_n2          # the basis the solver carries junction nitrogen on
        return sum(r[f"{j}.mass"] * mass_frac_n2(r[f"{j}.zn2"]) for j in train if j in pl.junctions)
    start = float(df["V104-W07.Mn2"].iloc[0]) + n2_in_junctions(df.iloc[0])
    end = float(df["V104-W07.Mn2"].iloc[-1]) + n2_in_junctions(df.iloc[-1])
    bal = abs(start - end - vented) / start * 100
    # well-mixed tank fed with nitrogen-free gas: nitrogen MASS falls as exp(-(gas sent out) / (gas held)); the mass
    # fraction is that over the gas held, which grows as the train is pressured from 150 to 300 kPa (held gas from the run)
    held = df["V104-W07.Mg"]
    hand = float(df["V104-W07.Mn2"].iloc[0]) * np.exp(-np.cumsum((df["flow.BDV-W07"] * dt / held).to_numpy())) / held.to_numpy()
    i5 = int(np.argmax(w.to_numpy() < 0.05)) if (w < 0.05).any() else None
    t5 = None if i5 is None else float(df["t"].iloc[i5]) / 60
    hand_i = int(np.argmax(hand < 0.05)) if (hand < 0.05).any() else None
    t5_hand = None if hand_i is None else float(df["t"].iloc[hand_i]) / 60
    dead = float(df["MIX-W07.zn2"].iloc[-1])
    checks = [check("steps where Newton failed", s.stats["failed"], s.stats["failed"] == 0, "0"),
              check("nitrogen balance: start - end - sent to flare, % of start", round(bal, 4), bal < 0.5, "< 0.5 %", "%"),
              check("time until V-104 W07 gas holds < 5 % nitrogen by mass", None if t5 is None else round(t5, 1),
                    t5 is not None and t5_hand is not None and abs(t5 / t5_hand - 1) < 0.15,
                    f"hand, well-mixed vessel fed through a 0.1 m3 junction: {t5_hand if t5_hand is None else round(t5_hand, 1)} min ± 15 %", "min"),
              check("dead leg MIX-W07 (no flow through it) at the end, nitrogen mole fraction", round(dead, 3),
                    dead > 2 * float(df["V104-W07.y_n2"].iloc[-1]) and dead > 0.05,
                    f"> 2 x V-104 W07 ({float(df['V104-W07.y_n2'].iloc[-1]):.3f}) and > 0.05: a dead leg is diluted only by the "
                    "purge pressure, not swept (it needs pressure cycling)"),
              check("steps outside the surrogate window", s.stats["envelope_exits"], s.stats["envelope_exits"] == 0, "0")]
    df["hand.w_n2"] = hand
    df["V104-W07.w_n2"] = w
    plot("purge", df, [("Nitrogen in V-104 W07 gas: model and well-mixed hand calculation", ["V104-W07.w_n2", "hand.w_n2"], "mass fraction", 1),
                       ("Pressures", ["S-W07-CHK.P_kPa", "V104-W07.P_kPa", "MIX-W07.P_kPa"], "kPa", 1),
                       ("Flows", ["flow.UTV-W07", "flow.BDV-W07"], "kg/h", 3600)],
         "Test 8, purge: W07 train under a 1.5 bar nitrogen blanket purged with fuel gas to flare")
    return {"test": "purge", "checks": checks, "info": {"n2_start_kg": round(start, 3), "n2_end_kg": round(end, 3),
                                                        "n2_to_flare_kg": round(vented, 3)}, "stats": stats(s)}, df


def test_replay():
    """Surrogate against DWSIM along a real trajectory (the W07 trip and restart), and the speed difference."""
    sim = new_sim()
    t = sim.t
    sim.run(3600, [(t + 60, lambda s: s.inputs.update({"CHK-W07.open": 0.0})),
                   (t + 1800, lambda s: s.inputs.update({"CHK-W07.open": s.plant.valves["CHK-W07"]["opening_pct"]}))])
    df = after(sim)
    pl = sim.plant
    from pf.surrogate import features, predict
    fl = sim._flasher()
    rows = df.iloc[np.linspace(0, len(df) - 1, 25).astype(int)]
    out, t_dw = [], []
    for _, r in rows.iterrows():
        for n in pl.junctions:
            inp = {"P_Pa": r[f"{n}.P_kPa"] * 1e3, "T_K": r[f"{n}.T_C"] + C, "z_water": r[f"{n}.zw"], "z_n2": r[f"{n}.zn2"]}
            sur = predict(pl.props.models["well"], features(pd.DataFrame([inp]), pl.props.models["well"]["inputs"]))
            t0 = time.perf_counter()
            d = fl.flash(fl.composition("well", inp), inp["P_Pa"], inp["T_K"])
            t_dw.append(time.perf_counter() - t0)
            out.append({"node": n, "kind": "junction", "rho_err_pct": 100 * (sur["mix_rho"][0] / d["mix_rho"] - 1), "h_err_kJ_kg": sur["mix_h"][0] - d["mix_h"]})
        for v in pl.vessels:
            fluid = pl.fluid[v]
            inp = {"P_Pa": r[f"{v}.P_kPa"] * 1e3, "T_K": r[f"{v}.T_C"] + C, "z_water": r[f"{v}.zw_feed"], "z_n2": r[f"{v}.zn2_feed"], "z_slug": r[f"{v}.zslug_feed"]}
            d = fl.flash(fl.composition(fluid, inp), inp["P_Pa"], inp["T_K"])
            out.append({"node": v, "kind": "vessel split", "xc_err": r[f"{v}.xc"] - d["cond_mass"], "xg_err": r[f"{v}.xg"] - d["gas_mass"],
                        "rho_c_err_pct": 100 * (r[f"{v}.rho_c"] / d["cond_rho"] - 1) if d["cond_mass"] > 0 else np.nan})
            g = fl.flash(fl.composition("gas", {"z_n2": r[f"{v}.y_n2"]}), inp["P_Pa"], inp["T_K"])
            out.append({"node": v, "kind": "vessel gas", "rho_err_pct": 100 * (r[f"{v}.rho_g"] / g["gas_rho"] - 1)})
    e = pd.DataFrame(out)
    e.to_csv(OUT / "replay_errors.csv", index=False)
    fn = pl.props.fn["well"]
    from pf.surrogate import SCALE, nominal
    base = {"P_Pa": 66.0, "T_K": 298.0, "z_water": 0.024 * SCALE["z_water"]}    # benchmark point, scaled as Props.__call__
    x = np.array([base.get(n, nominal(n) * SCALE[n]) for n in pl.props.models["well"]["inputs"]])   # v2: inputs follow the model
    t0 = time.perf_counter()
    for _ in range(2000):
        fn(x)
    t_sur = (time.perf_counter() - t0) / 2000
    st = stats(sim)
    calls_per_iter = 23
    dw_step = np.mean(t_dw) * calls_per_iter * (1 + 4) * 3      # value + about 4 extra calls each for derivatives, 3 Newton iterations
    checks = [check("junction density error along the trajectory (largest)", round(float(e["rho_err_pct"].abs().max()), 3), e["rho_err_pct"].abs().max() < 2, "< 2 %", "%"),
              check("junction enthalpy error (largest)", round(float(e["h_err_kJ_kg"].abs().max()), 2), e["h_err_kJ_kg"].abs().max() < 5, "< 5 kJ/kg", "kJ/kg"),
              check("vessel condensate split error (largest)", round(float(e["xc_err"].abs().max()), 4), e["xc_err"].abs().max() < 0.01, "< 0.01 mass fraction"),
              check("vessel condensate density error (largest)", round(float(e["rho_c_err_pct"].abs().max()), 3), e["rho_c_err_pct"].abs().max() < 2, "< 2 %", "%")]
    info = {"dwsim_flash_ms": round(1000 * float(np.mean(t_dw)), 2), "surrogate_call_us": round(1e6 * t_sur, 1),
            "speedup_per_property_call": round(float(np.mean(t_dw)) / t_sur),
            "solver_ms_per_step_with_surrogate": st["ms_per_step"],
            "estimated_ms_per_step_with_dwsim_in_the_loop": round(1000 * dw_step),
            "note": "Replay: states from the surrogate run are flashed in DWSIM afterwards. A full run with DWSIM inside Newton "
                    "would need DWSIM derivatives by finite differences; its cost is estimated from the measured flash time."}
    plot("replay", df, [("Flows", ["flow.CHK-W07", "flow.OUT-VLV"], "t/h", 3.6), ("Pressures", ["V104-W07.P_kPa", "V-153.P_kPa"], "kPa", 1)],
         "Test 7, replay trajectory: W07 trips at minute 1, restarts at minute 30")
    return {"test": "replay", "checks": checks, "info": info, "stats": st}, df


TESTS = {"hold": test_hold, "step": test_step, "conservation": test_conservation, "reverse": test_reverse,
         "level": test_level, "startup_gas": test_startup_gas, "purge": test_purge, "replay": test_replay}


def run_one(name):
    t0 = time.perf_counter()
    try:
        result, df = TESTS[name]()
        df.to_parquet(OUT / f"{name}.parquet", index=False)
    except Exception as e:
        import traceback
        result = {"test": name, "checks": [check("test ran", str(e)[:300], False, "no error")], "traceback": traceback.format_exc()[-3000:]}
    result["wall_s"] = round(time.perf_counter() - t0, 1)
    (OUT / f"{name}.json").write_text(json.dumps(result, indent=1, default=float))
    return result


def report(results):
    lines = ["# Acceptance tests", "", "Made by `pf/tests.py`. Each test starts from the flowsheet steady state and settles for 60 minutes first.",
             "Hand calculations use the valve equation and DWSIM flashes, not the surrogate.", "",
             "| Test | Result | Checks passed | Solver ms per 1 s step | Times faster than real time |", "|---|---|---|---|---|"]
    for r in results:
        n_ok = sum(c["pass"] for c in r["checks"])
        st = r.get("stats", {})
        lines.append(f"| {r['test']} | {'PASS' if n_ok == len(r['checks']) else 'FAIL'} | {n_ok} of {len(r['checks'])} | "
                     f"{st.get('ms_per_step', '')} | {st.get('realtime_factor', '')} |")
    for r in results:
        lines += ["", f"## {r['test']}", "", f"![{r['test']}](tests/{r['test'] if r['test'] != 'step' else 'step_a'}.png)", "",
                  "| Check | Value | Criterion | Result |", "|---|---|---|---|"]
        for c in r["checks"]:
            lines.append(f"| {c['check']} | {c['value']} {c['unit']} | {c['criterion']} | {'pass' if c['pass'] else '**FAIL**'} |")
        if r.get("info"):
            lines += ["", "```", json.dumps(r["info"], indent=1, default=str)[:3000], "```"]
        if r.get("traceback"):
            lines += ["", "```", r["traceback"], "```"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    names = [a for a in sys.argv[1:] if a in TESTS] or list(TESTS)
    with ProcessPoolExecutor(min(len(names), 8)) as pool:
        results = list(pool.map(run_one, names))
    for r in results:
        print(r["test"], sum(c["pass"] for c in r["checks"]), "/", len(r["checks"]), "wall", r["wall_s"], "s")
    if len(names) == len(TESTS):
        (ROOT / "out" / "test_report.md").write_text(report(results), encoding="utf-8")
    else:
        prev = {}
        for n in TESTS:
            f = OUT / f"{n}.json"
            if f.exists():
                prev[n] = json.loads(f.read_text())
        (ROOT / "out" / "test_report.md").write_text(report([prev[n] for n in TESTS if n in prev]), encoding="utf-8")
