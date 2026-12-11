"""Phase 1 gate test: CasADi steam properties against iapws (values, derivatives, saturation bands).
Run:  python pf/test_steam_props.py      Writes out/test_steam_props.md
"""
import sys
import time
from pathlib import Path

import casadi as ca
import numpy as np
from iapws import IAPWS97

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from models.steam_props import BAND_KJ, make_function, tsat_P, region1, region2  # noqa: E402

f = make_function()
rng = np.random.default_rng(7)


def ref(P_MPa, h):
    s = IAPWS97(P=P_MPa, h=h)
    return s.rho, s.T, s.x


def sat_h(P):
    return IAPWS97(P=P, x=0).h, IAPWS97(P=P, x=1).h


def sample(n_rand, n_band):
    pts = []
    for _ in range(n_rand):
        P = rng.uniform(0.1, 13.0)
        hf, hg = sat_h(P)
        h = rng.uniform(300, hg + 0.0) if rng.random() < 0.8 else hg + rng.uniform(1, 400)
        h = min(h, IAPWS97(P=P, T=673.15).h)
        pts.append((P, h))
    for _ in range(n_band):
        P = rng.uniform(0.3, 12.6)
        hf, hg = sat_h(P)
        edge = hf if rng.random() < 0.5 else hg
        pts.append((P, edge + rng.uniform(-3 * BAND_KJ, 3 * BAND_KJ)))
    return pts


def run(pts):
    out = []
    for P, h in pts:
        rho, T, x = (float(v) for v in f(P * 1e6, h * 1e3))
        r = ref(P, h)
        out.append((P, h, rho, T, x, *r))
    return np.array(out)


def main():
    lines = ["# Steam property test (CasADi IF97 vs iapws)", ""]
    ok = True

    # 0. saturation temperature
    Ps = np.linspace(0.1, 13, 200)
    e = max(abs(float(tsat_P(p)) - IAPWS97(P=p, x=0).T) for p in Ps)
    lines.append(f"- Tsat error, 200 points: max {e:.2e} K")
    ok &= e < 1e-4

    # 1. values, 5000 random + 5000 band points
    t0 = time.time()
    a = run(sample(5000, 5000))
    dt = time.time() - t0
    rel_rho = abs(a[:, 2] / a[:, 5] - 1)
    dT = abs(a[:, 3] - a[:, 6])
    band = np.arange(len(a)) >= 5000
    lines.append(f"- 10,000 points ({dt:.0f} s): 5,000 random, 5,000 within +-{3*BAND_KJ:.0f} kJ/kg of a saturation line")
    for name, m in (("random", ~band), ("band", band)):
        lines.append(f"  - {name}: density rel. error max {rel_rho[m].max():.2e}, 99th pct {np.percentile(rel_rho[m],99):.2e};"
                     f" T error max {dT[m].max():.3f} K")
    # outside the blend band the error must be tiny; inside the band a small blending error is accepted
    inside = np.zeros(len(a), bool)
    for i, (P, h, *_r) in enumerate(a):
        hf, hg = sat_h(P)
        inside[i] = min(abs(h - hf), abs(h - hg)) < BAND_KJ
    out_rho = rel_rho[~inside].max()
    in_rho = rel_rho[inside].max() if inside.any() else 0
    lines.append(f"  - outside bands: density rel. error max {out_rho:.2e}; inside bands: max {in_rho:.2e}")
    ok &= out_rho < 2e-4 and in_rho < 1e-2 and dT[~inside].max() < 0.05

    # 2. derivatives: analytic vs central finite difference of iapws, away from saturation; and smoothness in bands
    bad = 0
    worst = 0
    Psym, hsym = ca.SX.sym("P"), ca.SX.sym("h")
    rho, T, x = f(Psym, hsym)
    Jr = ca.Function("Jr", [Psym, hsym], [ca.jacobian(rho, ca.vertcat(Psym, hsym)), ca.jacobian(T, ca.vertcat(Psym, hsym))])
    n = 0
    for P, h in sample(400, 0):
        hf, hg = sat_h(P)
        if min(abs(h - hf), abs(h - hg)) < 20:
            continue
        n += 1
        jr, jt = (np.array(m).ravel() for m in Jr(P * 1e6, h * 1e3))
        dP, dh = 1e-4 * P, 0.5
        drho_dh = (ref(P, h + dh)[0] - ref(P, h - dh)[0]) / (2 * dh * 1e3)
        drho_dP = (ref(P + dP, h)[0] - ref(P - dP, h)[0]) / (2 * dP * 1e6)
        dT_dh = (ref(P, h + dh)[1] - ref(P, h - dh)[1]) / (2 * dh * 1e3)
        for a_, b_ in ((jr[1], drho_dh), (jr[0], drho_dP), (jt[1], dT_dh)):
            sc = max(abs(b_), 1e-12)
            err = abs(a_ - b_) / sc
            worst = max(worst, err if abs(b_) > 1e-9 else 0)
            bad += err > 0.02 and abs(b_) > 1e-9
    lines.append(f"- Derivatives vs iapws finite difference, {n} points away from saturation (>20 kJ/kg): "
                 f"worst relative error {worst:.2e}; {bad} of {3*n} above 2 %")
    ok &= bad == 0

    # 3. smoothness across the bands: derivative of drho/dh must not jump (finite diff of the analytic derivative)
    jump = 0
    for P in np.linspace(0.5, 12.5, 25):
        hf, hg = sat_h(P)
        for edge in (hf, hg):
            hs = edge + np.linspace(-3 * BAND_KJ, 3 * BAND_KJ, 601)
            d = np.array([float(Jr(P * 1e6, h * 1e3)[0][1]) for h in hs])
            dd = np.abs(np.diff(d)) / (abs(d).max() + 1e-30)
            jump = max(jump, dd.max())
    lines.append(f"- Smoothness across both bands, 25 pressures: largest step in d(rho)/dh between {6*BAND_KJ/600:.3f} kJ/kg samples "
                 f"{jump:.2e} of its range (a kink would show as order 1e-1)")
    ok &= jump < 0.05

    # 4. speed
    t0 = time.time()
    for _ in range(2000):
        f(10e6, 2000e3)
    lines.append(f"- Speed: {(time.time()-t0)/2000*1e6:.0f} us per property call (python overhead included)")

    lines.append("")
    lines.append(f"**{'PASS' if ok else 'FAIL'}**")
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out" / "test_steam_props.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
