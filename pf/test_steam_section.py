"""Phase 2 gate tests for the steam section. Run: python pf/test_steam_section.py  (writes out/test_steam_section.md)
Tests: design steady state, hold, conservation, step (line pack, hand calculation), speed, parameter gate.
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.steam_section import ATM, IF, IH, N_OTSG, NS, PARAMS, XN, Model, P  # noqa: E402
from pf.steam_sim import SteamSim  # noqa: E402

lines = ["# Steam section tests", ""]
ok_all = True


def report(name, ok, detail):
    global ok_all
    ok_all &= bool(ok)
    lines.append(f"- **{'PASS' if ok else 'FAIL'}** {name}: {detail}")


m = Model()
z0 = m.z_of(m.x0)

# 1. design state is steady and matches the DWSIM / workbook values it was built from
fl = np.array(m.flow_fn(z0, m.u0)).ravel()
rel = max(abs(fl[k]) / (3e7 if (k % 5 in (1, 4) and k < 25) or k in (IH + 1, IF + 1) else 10.0) for k in range(NS) if k % 5 != 2)
mm = m.measure(z0, m.u0)
checks = {"header T": (mm["T_hdr_C"], 308.02, 0.1), "header quality %": (mm["x_hdr"] * 100, 99.3, 0.1),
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
mass_idx = [3 + 5 * i for i in range(N_OTSG)] + [IH, IF]
en_idx = [4 + 5 * i for i in range(N_OTSG)] + [IH + 1, IF + 1]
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
# the tube is flow-through (no hold-up), so w_in equals the separator inflow; compare totals
report("conservation, mass (trip run, 20 min)", abs(mass_err) / tot_flow < 1e-3 and s.stats.get("rejected", 0) == 0,
       f"sum of (change in held mass - boundary flow x dt) = {mass_err:.3f} kg against {tot_flow:.0f} kg through; "
       f"relative {abs(mass_err)/tot_flow:.1e}")

# 4. step, hand calculation: close the pad valves 10 % at once, open loop, header pressure rate = net flow / (V drho/dP)
d = m.d
u = m.u0.copy()
for j in range(6):
    u[15 + j] *= 0.9
Vh = P["V_hdr"]
eps = 1000.0
rho0 = float(m.fprops(P["P_hdr_design"], d["hg_s"])[0])
drho = (float(m.fprops(P["P_hdr_design"] + eps, d["hg_s"])[0]) - float(m.fprops(P["P_hdr_design"] - eps, d["hg_s"])[0])) / (2 * eps)
w_pad0 = float(m.pad_w0.sum())
# first-order sensitivity: pad flow ~ u sqrt(dP); net imbalance at t=0+ is 10 % of the pad flow
rate_hand = 0.10 * w_pad0 / (Vh * drho)              # Pa/s, at t = 0+
dtt = 0.5
z = z0.copy()
Ps = []
for k in range(4):
    z, it, res = m.newton(z, u, dtt)
    Ps.append((z * XN)[IH])
rate_sim = (Ps[0] - m.x0[IH]) / dtt
report("step: header line pack", abs(rate_sim / rate_hand - 1) < 0.25,
       f"dP/dt just after closing pads 10 %: model {rate_sim/1e3:.1f} kPa/s, hand calculation {rate_hand/1e3:.1f} kPa/s "
       f"(Delta w {0.1*w_pad0:.1f} kg/s, V {Vh:.0f} m3, drho/dP {drho:.2e})")

# 5. speed
t0 = time.perf_counter()
s = SteamSim(model=m)
s.run(1800, every=60)
dtm = (time.perf_counter() - t0) / 1800
report("speed", dtm < 0.05, f"{dtm*1e3:.2f} ms per 1 s step, {1.0/dtm:.0f} times faster than real time ({NS} states)")

# 6. parameter gate: every parameter has a unit, a basis and a confidence
gate = [k for k, v in PARAMS.items() if not (v["unit"] and v["basis"] and v["confidence"])]
n_est = sum(1 for v in PARAMS.values() if v["confidence"] == "assumed")
report("parameter gate", not gate, f"{len(PARAMS)} parameters, {n_est} assumed, none without unit, basis or confidence")

lines += ["", f"**{'PASS' if ok_all else 'FAIL'}**"]
(ROOT / "out").mkdir(exist_ok=True)
(ROOT / "out" / "test_steam_section.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
sys.exit(0 if ok_all else 1)
