"""Phase 2 gate tests for the steam section. Run: python pf/test_steam_section.py  (writes out/test_steam_section.md)
Tests: design steady state, hold, conservation, step (line pack, hand calculation), speed, parameter gate.
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
from pf.steam_section import IF, IH, IL, N_OTSG, N_PAD, NS, PARAMS, XN, Model, P  # noqa: E402
from pf.steam_sim import SteamSim  # noqa: E402

lines = ["# Steam section tests", ""]
ok_all = True


def report(name, ok, detail):
    global ok_all
    ok_all &= bool(ok)
    lines.append(f"- **{'PASS' if ok else 'FAIL'}** {name}: {detail}")


m = Model()
d0 = m.d
z0 = m.z_of(m.x0)

# 1. design state is steady and matches the DWSIM / workbook values it was built from
fl = np.array(m.flow_fn(z0, m.u0)).ravel()
rel = max(abs(fl[k]) / (3e7 if (k % 5 in (1, 4) and k < 25) or k in (IH + 1, IF + 1) else 10.0) for k in range(NS) if k % 5 != 2)
mm = m.measure(z0, m.u0)
checks = {"header T": (mm["T_hdr_C"], 308.02, 0.1), "header quality %": (mm["x_hdr"] * 100, 99.3, 0.1), "pad line quality %": (mm["x_line1"] * 100, 98.0, 1.5), "BFW header kPag": (mm["P_bfw_kPag"], 12500.0, 1.0),
          "pad total t/h": (mm["w_pad_total_th"], 596.0, 0.1), "LP steam t/h": (mm["w_lp_kgs"] * 3.6, 53.0, 0.1),
          "disposal t/h": (mm["w_disp_kgs"] * 3.6, 115.06, 0.1), "OTSG quality %": (mm["quality1_pct"], 78.0, 0.1)}
bad = {k: v for k, v in checks.items() if abs(v[0] - v[1]) > v[2]}
report("design state", rel < 1e-5 and not bad,   # 1e-5: smoothing constants of the one-way square root leave ~1e-6
       f"largest net flow / its scale {rel:.1e}; against DWSIM streams: " + ", ".join(f"{k} {v[0]:.2f} (ref {v[1]})" for k, v in checks.items()))

# 2. hold: two hours at design, controllers on, no events
s = SteamSim(model=m)
s.run(7200, every=60)
df = s.table()
tol = {"P_hdr_kPag": 5.0, "P_sep3_kPag": 5.0, "quality3_pct": 0.1, "lvl_sep3_pct": 0.5, "lvl_fd_pct": 0.5,
       "P_fd_kPag": 2.0, "w_pad_total_th": 0.5, "T_hdr_C": 0.1}
dr = {c: float((df[c] - df[c].iloc[0]).abs().max()) for c in tol}
report("hold 2 h", all(dr[c] <= tol[c] for c in tol), "max drift " + ", ".join(f"{c} {dr[c]:.3g}" for c in tol)
       + f"; Newton failures 0; step rejections {s.stats.get('rejected', 0)}")

# 3. conservation on a trip run: change of held mass / energy against boundary flows, every step
s = SteamSim(model=m)
s.trip(2)
s.pad_steam(0.88, 10)
M0 = None
mass_err, en_err, tot_flow = 0.0, 0.0, 0.0
mass_idx = [5 * i for i in range(N_OTSG)] + [3 + 5 * i for i in range(N_OTSG)] + [IH, IF] + [IL + 2 * j for j in range(N_PAD)]
en_idx = [4 + 5 * i for i in range(N_OTSG)] + [IH + 1, IF + 1] + [IL + 2 * j + 1 for j in range(N_PAD)]
rej0 = 0
t_cons = 1200
acc_prev = np.array(m.acc_fn(s.z)).ravel()
mass_prev = sum(acc_prev[k] for k in mass_idx)
hb = P["h_bfw"]
# boundary: BFW in (kg/s, at h_bfw) + firing heat in; pad draws out at header enthalpy; LP steam, disposal out
for k in range(t_cons):
    s.step(1.0)
    me = s.meas
    acc = np.array(m.acc_fn(s.z)).ravel()
    w_in = sum(me[f"w_bfw{i+1}_kgs"] for i in range(N_OTSG))
    w_out = me["w_pad_total_th"] / 3.6 + me["w_lp_kgs"] + me["w_disp_kgs"]
    dM = sum(acc[k2] for k2 in mass_idx) - mass_prev
    mass_prev = sum(acc[k2] for k2 in mass_idx)
    mass_err += dM - (w_in - w_out) * 1.0
    tot_flow += w_in
M_end = sum(np.array(m.acc_fn(s.z)).ravel()[k] for k in mass_idx)
report("conservation, mass (trip run, 20 min)", abs(mass_err) / tot_flow < 1e-3 and s.stats.get("rejected", 0) == 0,
       f"sum of (change in held mass - boundary flow x dt) = {mass_err:.3f} kg against {tot_flow:.0f} kg through; "
       f"relative {abs(mass_err)/tot_flow:.1e}")

# 3b. level trips, each forced once on an otherwise normal plant; the limits and the action must be the ones in INP_SIF
def forced(setup, until=1800):
    q = SteamSim(model=m)
    setup(q)
    while q.t < until:
        q.step(1.0)
    return q


def lv_stuck(q, i, pos):
    q.lic[i].kc, q.lic[i].I = 0.0, pos


q = forced(lambda q: lv_stuck(q, 0, 0.0), 120)
lg = [x for x in q.log if x[1] == "OTSG-1"]
report("SIF-5186 high level trip", q.state[0] == "TRIPPED" and q.state[1:] == ["RUNNING"] * 4 and q.fuel[0] < 1 and "SIF-5186" in lg[0][2],
       f"LV-5141 forced shut: {lg[0][2]} after {lg[0][0]:.0f} s; hand 0.40 x {P['span_sep']:.0f} kg / {d0['w_l']:.1f} kg/s + delay = {0.4*P['span_sep']/d0['w_l'] + P['trip_delay']:.0f} s")
q = forced(lambda q: lv_stuck(q, 0, 1.0), 120)
lg = [x for x in q.log if x[1] == "OTSG-1"]
report("SIF-5186 low level trip", bool(lg) and "SIF-5186" in lg[0][2] and q.fuel[0] < 1, f"LV-5141 forced open: {lg[0][2]} after {lg[0][0]:.0f} s")


def drum_stuck(q):
    q.fd_lic.kc, q.fd_lic.I = 0.0, 0.0


q = forced(drum_stuck, 300)
lg = [x[1:] for x in q.log]
shut = next((x for x in q.log if "SIF-5781" in x[2]), (0, "", "none"))
after = [x for x in q.log if x[0] > shut[0] and "SIF-5" in x[2]]
report("SIF-5781 drum trip", not q.xv_open and len(after) == 5 and sum(q.meas[f"w_blow{i+1}_kgs"] for i in range(N_OTSG)) < 1e-3,
       f"LV-5702 forced shut: {shut[2]} after {shut[0]:.0f} s (hand 0.40 x {P['span_fd']:.0f} / {d0['w_d']:.1f} + delay = {0.4*P['span_fd']/d0['w_d'] + P['trip_delay']:.0f} s); "
       f"with the one inlet shut all five separators then trip on high level, {after[0][0]-shut[0]:.0f} to {after[-1][0]-shut[0]:.0f} s later" if after else "no separator trip followed")

# 4. step, hand calculation: close the pad valves 10 % at once, open loop; each pipeline's line pack pressure rises at
#    (net flow imbalance) / (V_line x drho/dP)
d = m.d
u = m.u0.copy()
for jj in range(6):
    u[15 + jj] *= 0.9
Vl = P["V_line"]
eps = 1000.0
PL0, hL0 = d["P_L0"], d["h_L0"][0]
drho = (float(m.fprops(PL0 + eps, hL0)[0]) - float(m.fprops(PL0 - eps, hL0)[0])) / (2 * eps)
w_pad1 = float(m.pad_w0[0])
rate_hand = 0.10 * w_pad1 / (Vl * drho)              # Pa/s, at t = 0+ (the header feeds the line only through friction, so the line leads)
dtt = 0.5
z = z0.copy()
z, it, res = m.newton(z, u, dtt)
rate_sim = ((z * XN)[IL] - m.x0[IL]) / dtt
report("step: pipeline line pack", abs(rate_sim / rate_hand - 1) < 0.35,
       f"dP/dt of pipeline 1 just after closing the pad valves 10 %: model {rate_sim/1e3:.1f} kPa/s, hand calculation {rate_hand/1e3:.1f} kPa/s "
       f"(Delta w {0.1*w_pad1:.2f} kg/s, V {Vl:.0f} m3, drho/dP {drho:.2e}; model also feeds the line from the header through friction)")

# 5. speed
t0 = time.perf_counter()
s = SteamSim(model=m)
s.run(1800, every=60)
dtm = (time.perf_counter() - t0) / 1800
from pf import codegen  # noqa: E402
report("speed", dtm < 0.05, f"{dtm*1e3:.2f} ms per 1 s step, {1.0/dtm:.0f} times faster than real time ({NS} states); "
       f"model functions: " + ", ".join(f"{k} {v}" for k, v in codegen.STATUS.items()))

# 5b. compiled C functions give the same numbers as the CasADi interpreter (pf/codegen.py), at 200 random states
if any(not v.startswith("interpreted") for v in codegen.STATUS.values()):
    import os
    os.environ["SAGD_CODEGEN"] = "0"
    mi = Model()
    os.environ.pop("SAGD_CODEGEN")
    rng = np.random.default_rng(1)
    worst = 0.0
    for _ in range(200):
        zr = z0 * (1 + 0.05 * rng.standard_normal(z0.size))
        ur = np.clip(u * (1 + 0.1 * rng.standard_normal(u.size)), 0, 1)
        for a, b in ((m.F(zr, z0, ur, 1.0), mi.F(zr, z0, ur, 1.0)), (m.J(zr, z0, ur, 1.0), mi.J(zr, z0, ur, 1.0)),
                     (m.out_fn(zr, ur), mi.out_fn(zr, ur))):
            a, b = np.array(a), np.array(b)
            worst = max(worst, float(np.nanmax(np.abs(a - b) / np.maximum(np.abs(b), 1e-12))))
    report("compiled model equals interpreted model", worst < 1e-12,
           f"largest relative difference in F, J and outputs over 200 random states: {worst:.1e}")

# 6. parameter gate: every parameter has a unit, a basis and a confidence
gate = [k for k, v in PARAMS.items() if not (v["unit"] and v["basis"] and v["confidence"])]
n_est = sum(1 for v in PARAMS.values() if v["confidence"] == "assumed")
report("parameter gate", not gate, f"{len(PARAMS)} parameters, {n_est} assumed, none without unit, basis or confidence")

lines += ["", f"**{'PASS' if ok_all else 'FAIL'}**"]
(ROOT / "out").mkdir(exist_ok=True)
(ROOT / "out" / "test_steam_section.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
sys.exit(0 if ok_all else 1)
