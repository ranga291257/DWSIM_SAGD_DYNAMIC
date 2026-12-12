"""Water and steam properties for the dynamic solver: density, temperature and quality from
pressure and specific enthalpy, as smooth CasADi functions (IAPWS-IF97, regions 1, 2 and 4).

    from models.steam_props import props_ph
    rho, T, x = props_ph(P_Pa_abs, h_J_per_kg)        # numeric or CasADi SX/MX arguments

Valid range: 100 kPa to 13 MPa absolute, liquid up to saturation, steam up to 400 C. Region 3
(above 350 C liquid, near critical) is out of scope: the plant stays far from it (plan 3.1).

Method
  Coefficients are read from the installed `iapws` package, not retyped.
  Liquid branch (region 1) and steam branch (region 2) each find T from h by Newton iteration
  on the IF97 forward equation, unrolled to a fixed number of steps so CasADi can differentiate it.
  Two-phase branch: x from h between saturated liquid and vapour enthalpy; 1/rho linear in x.
  The three branches are joined by a quintic smoothstep over +-BAND_KJ either side of each
  saturation enthalpy, so density and temperature have continuous first and second derivatives.
"""
import casadi as ca
from iapws import _iapws97Constants as Const

R = 0.461526            # kJ/(kg K), IF97
BAND_KJ = 0.5           # kJ/kg half-width of the blending band at each saturation line
NEWTON_STEPS = 4

_n1, _I1, _J1 = Const.Region1_n, Const.Region1_Li, Const.Region1_Lj
_n2, _I2, _J2 = Const.Region2_n, Const.Region2_Li, Const.Region2_Lj
_no, _Jo = Const.Region2_cp0_no, Const.Region2_cp0_Jo

_SAT = (0, 0.11670521452767E+04, -0.72421316703206E+06, -0.17073846940092E+02,
        0.12020824702470E+05, -0.32325550322333E+07, 0.14915108613530E+02,
        -0.48232657361591E+04, 0.40511340542057E+06, -0.23855557567849E+00,
        0.65017534844798E+03)


def _psum(coef, pe, te, x, y):
    """sum_k coef_k * x**pe_k * y**te_k, written term by term so CasADi keeps the graph small."""
    s = 0
    for c, i, j in zip(coef, pe, te, strict=True):
        s = s + float(c) * x ** int(i) * y ** int(j)
    return s


def tsat_P(P_MPa):
    """Saturation temperature, K (IF97 eq 31)."""
    n = _SAT
    b = P_MPa ** 0.25
    E = b ** 2 + n[3] * b + n[6]
    F = n[1] * b ** 2 + n[4] * b + n[7]
    G = n[2] * b ** 2 + n[5] * b + n[8]
    D = 2 * G / (-F - ca.sqrt(F ** 2 - 4 * E * G))
    return (n[10] + D - ca.sqrt((n[10] + D) ** 2 - 4 * (n[9] + n[10] * D))) / 2


def region1(T, P):
    """Returns v (m3/kg), h (kJ/kg), cp (kJ/kg/K); T in K, P in MPa."""
    tr, pr = 1386.0 / T, P / 16.53
    a, b = 7.1 - pr, tr - 1.222
    gp = -sum(float(c) * i * a ** (int(i) - 1) * b ** int(j) for c, i, j in zip(_n1, _I1, _J1, strict=True) if i != 0)
    gt = sum(float(c) * j * a ** int(i) * b ** (int(j) - 1) for c, i, j in zip(_n1, _I1, _J1, strict=True) if j != 0)
    gtt = sum(float(c) * j * (j - 1) * a ** int(i) * b ** (int(j) - 2) for c, i, j in zip(_n1, _I1, _J1, strict=True) if j > 1 or j < 0)
    return pr * gp * R * T / P / 1000, tr * gt * R * T, -R * tr ** 2 * gtt


def region2(T, P):
    """Returns v (m3/kg), h (kJ/kg), cp (kJ/kg/K); T in K, P in MPa."""
    tr = 540.0 / T
    c = tr - 0.5
    gop = 1.0 / P
    got = sum(float(n) * j * tr ** (int(j) - 1) for n, j in zip(_no, _Jo, strict=True) if j != 0)
    gott = sum(float(n) * j * (j - 1) * tr ** (int(j) - 2) for n, j in zip(_no, _Jo, strict=True) if j != 0 and j != 1)
    grp = sum(float(n) * i * P ** (int(i) - 1) * c ** int(j) for n, i, j in zip(_n2, _I2, _J2, strict=True) if i != 0)
    grt = sum(float(n) * j * P ** int(i) * c ** (int(j) - 1) for n, i, j in zip(_n2, _I2, _J2, strict=True) if j != 0)
    grtt = sum(float(n) * j * (j - 1) * P ** int(i) * c ** (int(j) - 2) for n, i, j in zip(_n2, _I2, _J2, strict=True)
               if j != 0 and j != 1)
    return P * (gop + grp) * R * T / P / 1000, tr * (got + grt) * R * T, -R * tr ** 2 * (gott + grtt)


def _smooth(t):
    """Quintic smoothstep: 0 for t<=0, 1 for t>=1, continuous to the second derivative."""
    t = ca.fmin(ca.fmax(t, 0), 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def props_ph(P_Pa, h_Jkg):
    """Density (kg/m3), temperature (K) and vapour mass fraction (0 to 1, clipped) at P and h."""
    P = P_Pa / 1e6
    h = h_Jkg / 1e3
    Ts = tsat_P(P)
    vf, hf, cpf = region1(Ts, P)
    vg, hg, cpg = region2(Ts, P)
    # each branch sees h clipped to its own neighbourhood so Newton never leaves the region where
    # the IF97 equation is defined (a NaN there would survive a zero blend weight)
    hl = ca.fmin(h, hf + 2 * BAND_KJ)
    hv = ca.fmax(h, hg - 2 * BAND_KJ)
    # liquid branch
    T1 = Ts + (hl - hf) / cpf
    for _ in range(NEWTON_STEPS):
        _, h1, cp1 = region1(T1, P)
        T1 = T1 - (h1 - hl) / cp1
    v1, _, _ = region1(T1, P)
    # steam branch
    T2 = Ts + (hv - hg) / cpg
    for _ in range(NEWTON_STEPS):
        _, h2, cp2 = region2(T2, P)
        T2 = T2 - (h2 - hv) / cp2
    v2, _, _ = region2(T2, P)
    # two-phase branch (linear extrapolation outside the dome is harmless inside the blend bands)
    xq = (h - hf) / (hg - hf)
    vtp = vf + xq * (vg - vf)
    wl = _smooth((hf + BAND_KJ - h) / (2 * BAND_KJ))      # 1 in liquid
    wv = _smooth((h - (hg - BAND_KJ)) / (2 * BAND_KJ))    # 1 in steam
    mid_v = (1 - wv) * vtp + wv * v2
    mid_T = (1 - wv) * Ts + wv * T2
    v = wl * v1 + (1 - wl) * mid_v
    T = wl * T1 + (1 - wl) * mid_T
    return 1.0 / v, T, ca.fmin(ca.fmax(xq, 0), 1)


def make_function():
    """CasADi Function rho, T, x = f(P_Pa, h_Jkg); built once, reused by the solver."""
    P, h = ca.SX.sym("P"), ca.SX.sym("h")
    rho, T, x = props_ph(P, h)
    return ca.Function("steam_ph", [P, h], [rho, T, x], ["P", "h"], ["rho", "T", "x"])


def sat_props(P_Pa):
    """Saturated liquid and vapour at pressure P (Pa abs): rho_f, rho_g (kg/m3), h_f, h_g (J/kg), T (K).
    Smooth and exact (IF97 region 1 and 2 on the saturation line); used for equilibrium vessels."""
    P = P_Pa / 1e6
    Ts = tsat_P(P)
    vf, hf, _ = region1(Ts, P)
    vg, hg, _ = region2(Ts, P)
    return 1.0 / vf, 1.0 / vg, hf * 1e3, hg * 1e3, Ts
