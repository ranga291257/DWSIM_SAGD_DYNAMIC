"""Phase 4: oil treating trains (FWKO A/B, electrostatic treaters A/B, dilbit blend to the LACT).

Lumped separation models anchored to the workbook's own design rules (INP_Rules): FWKO oil carries 10 vol %
water, treated dilbit 0.3 vol % BS&W. Separation follows settling: the fraction of feed water left in the oil is
exp(-xi), where xi = residence time / settling time. Stokes' law sets how xi moves:

    xi = xi0 * (mu0/mu(T)) * (d/d0)^2 * (drho/drho0)          mu(T): Andrade, ln mu = A + B/T

d/d0 falls with fines (tight emulsion) and rises with demulsifier dose. Treater: xi rises with grid field
(coalescence): xi = xi0 (1 + c (E/E0)^2) / (1 + c). All lags are residence times of the vessel volumes.
Vessel volumes come from "typical residence time for that class" (plan section 4), flagged assumed.
Explicit Euler, dt = 1 s.
"""
import math
from collections import deque
from pathlib import Path

from pf.params import Registry


ROOT = Path(__file__).resolve().parent.parent
PARAMS = Registry("oil_treating")                 # one registry per module (pf/params.py, audit D1)
param = PARAMS.param


class Train:
    """One FWKO plus its treater and the oil leaving to the dilbit blend."""

    def __init__(self, name="A", pr=None):
        PARAMS.clear() if name == "A" and pr is None else None
        self.name = name
        pr = pr or {}
        # ---- stated or derived from the workbook / DWSIM steady state
        rho_w, rho_o = 937.0, 856.0                                     # kg/m3 at 130 C, S04 phases
        self.Q_f = 793713.4 / 2 / 930.0                                 # m3/h per train, S04 / 2 / mixture density
        param("Q_feed_train", self.Q_f, "m3/h", "S04 793,713 kg/h split over two trains, mixture density ~930 kg/m3 (S04 phases 925 / 935)", "derived")
        wt_w = 0.74613
        self.phi_w = (wt_w / rho_w) / (wt_w / rho_w + (1 - wt_w) / rho_o)
        param("water_vol_frac", self.phi_w, "-", "S04 water 74.6 wt % converted with 937 / 856 kg/m3", "derived")
        self.Q_w = self.Q_f * self.phi_w
        self.Q_o = self.Q_f - self.Q_w
        self.Q_f0 = self.Q_f                                             # design feed; residence time scales as Q_f0 / Q_f
        self.wc0 = param("fwko_wc0", 0.10, "vol/vol", "INP_Rules R-FWKO-WC", "stated")
        self.bsw0 = param("treater_bsw0", 0.003, "vol/vol", "INP_Rules R-TRT-BSW", "stated")
        q_wc0 = self.Q_o * self.wc0 / (1 - self.wc0)
        self.carry0 = q_wc0 / self.Q_w
        self.xi0 = -math.log(self.carry0)
        param("xi0_fwko", self.xi0, "-", "t_res / t_settle from the 10 vol % water-in-oil rule: -ln(carried water / feed water)", "derived")
        self.xit0 = math.log(self.wc0 / self.bsw0)
        param("xi0_treater", self.xit0, "-", "ln(10 % / 0.3 %) from the two design rules", "derived")
        # ---- assumed (class typical)
        self.res_fwko = param("fwko_residence", 20.0, "min", "typical FWKO residence on emulsion feed; gives 142 m3, cf. INP_Inventory interface hold-up 140", "assumed")
        self.V_f = self.Q_f * self.res_fwko / 60.0
        self.oil_zone_frac = param("oil_zone_frac", 0.4, "-", "oil zone share of the FWKO volume", "assumed")
        self.q_oil_out = self.Q_o + q_wc0
        self.tau_oz = self.V_f * self.oil_zone_frac / self.q_oil_out * 3600.0          # s
        param("tau_oil_zone", self.tau_oz, "s", "oil-zone volume / oil outlet flow", "derived")
        self.res_trt = param("treater_residence", 25.0, "min", "typical electrostatic treater residence", "assumed")
        self.tau_t = self.res_trt * 60.0
        self.B = param("andrade_B", 4500.0, "K", "ln mu = A + B/T for diluted bitumen; gives -13 % viscosity for +5 C at 130 C", "assumed")
        self.T0 = 130.0
        self.a_f = param("fines_effect", 0.25, "-", "droplet size loss per unit fines factor: d/d0 = 1 - a_f f", "assumed")
        self.c_d = param("demulsifier_effect", 0.25, "-", "droplet size gain per unit relative dose increase: d/d0 = 1 + c_d (D - 1)", "assumed")
        self.c_E = param("electrostatic_c", 0.63, "-", "xi rises with (E/E0)^2: chosen so a 6 kV grid gives 1.0 % BS&W, the workbook's own SCN-104 end value", "assumed")
        self.E0 = param("grid_kV", 18.0, "kV", "EI-2306B normal", "stated")
        self.k_rag = param("rag_formation", 0.125, "m3 rag / m3 feed / fines", "rag layer growth from the unseparated emulsion", "assumed")
        self.tau_rag0 = param("rag_decay", 3600.0, "s", "rag layer breakdown time at design dose and temperature", "assumed")
        self.V_span = param("interface_span", 140.0, "m3 per 100 %", "INP_Inventory LIC-2202A hold-up (t, taken as m3)", "stated")
        self.V_w0 = param("interface_water0", 70.0, "m3", "free water in the interface zone at 45 % (half the span)", "assumed")
        self.V_wmin = param("interface_water_min", self.V_w0 - 0.3 * self.V_span, "m3", "free water can be drawn down by 30 % of span before the drain cuts off", "assumed")
        self.lam = param("lic_lambda", 20.0, "min", "INP_Inventory LIC-2202A lambda", "stated")
        # ---- state
        self.fines = 0.0
        self.fines_target, self.fines_rate = 0.0, 0.0
        self.dose = 1.0
        self.T = self.T0
        self.V_w = self.V_w0
        self.V_rag = 0.0
        self.wc = self.wc0
        self.bsw = self.bsw0
        self.E = self.E0
        self.q_wout_d = self.Q_w * (1 - self.carry0)
        u0 = 0.5
        self.u = u0
        K = 100 * (self.q_wout_d / 3600 / u0) / self.V_span                      # %/s per unit valve
        self.Kc, self.Ti = 2 / (K * self.lam * 60), 2 * self.lam * 60
        self.I = u0
        self.u0 = u0
        self.t = 0.0
        self._out()

    def mu_ratio(self):                       # mu0 / mu(T)
        return math.exp(self.B * (1 / (self.T0 + 273.15) - 1 / (self.T + 273.15)))   # hotter -> thinner -> faster settling

    def set_feed(self, Q_f):
        """Phase 6 coupling: emulsion feed from the field (m3/h per train); water fraction kept at design."""
        self.Q_f = Q_f
        self.Q_w = Q_f * self.phi_w
        self.Q_o = Q_f - self.Q_w

    def xi(self):
        d = (1 - self.a_f * self.fines) * (1 + self.c_d * (self.dose - 1))
        return self.xi0 * self.mu_ratio() * d * d * (self.Q_f0 / self.Q_f)            # settling time fixed, residence time falls as the feed rises

    def _out(self):
        level = 45 + 100 * (self.V_w + self.V_rag - self.V_w0) / self.V_span
        F_oil = self.Q_o / (1 - self.wc)                                          # FWKO oil outlet incl. its water, m3/h
        trt_water = self.wc * F_oil - self.bsw * self.Q_o / (1 - self.bsw)
        self.out = {"water_out_m3h": getattr(self, "q_wout_m3h", self.q_wout_d) + trt_water, "oil_out_m3h": self.Q_o, "feed_m3h": self.Q_f,
                    "lic_pct": level, "wc_pct": self.wc * 100, "bsw_pct": self.bsw * 100, "grid_kV": self.E,
                    "rag_m3": self.V_rag, "xi": self.xi(), "T_C": self.T, "dose": self.dose, "fines": self.fines,
                    "u_water": self.u}

    def step(self, dt=1.0):
        if self.fines_rate and self.fines < self.fines_target:
            self.fines = min(self.fines_target, self.fines + self.fines_rate * dt)
        xi = self.xi()
        carry = math.exp(-xi)
        q_wc = self.Q_w * carry                                                # m3/h water carried with the oil
        wc_ss = q_wc / (q_wc + self.Q_o)
        self.wc += (wc_ss - self.wc) / self.tau_oz * dt
        # rag layer: forms from fines, breaks down faster with more separation power
        boost = xi / self.xi0
        self.V_rag += (self.k_rag * self.fines * self.Q_f / 3600.0 - self.V_rag * max(boost, 0.2) / self.tau_rag0) * dt
        self.V_rag = max(self.V_rag, 0.0)
        # interface level control (PI on the water outlet valve, direct acting)
        level = 45 + 100 * (self.V_w + self.V_rag - self.V_w0) / self.V_span
        e = level - 45.0
        out = self.I + self.Kc * e
        sat = min(max(out, 0.0), 1.0)
        if out == sat or (out > 1 and e < 0) or (out < 0 and e > 0):
            self.I += self.Kc / self.Ti * e * dt
        self.u = min(max(self.I + self.Kc * e, 0.0), 1.0)
        avail = 0.5 * (1 + math.tanh((self.V_w - self.V_wmin) / 2.0))
        q_wout = self.q_wout_d * (self.u / self.u0) * avail / 3600.0           # m3/s
        self.q_wout_m3h = q_wout * 3600.0
        self.V_w += (self.Q_w * (1 - carry) / 3600.0 - q_wout) * dt
        # treater: grid field raises xi; BS&W follows the water cut leaving the FWKO
        xit = self.xit0 * (1 + self.c_E * (self.E / self.E0) ** 2) / (1 + self.c_E)
        bsw_ss = self.wc * math.exp(-xit)
        self.bsw += (bsw_ss - self.bsw) / self.tau_t * dt
        self.t += dt
        self._out()

    # operator and event actions
    def set_fines(self, f, minutes):
        self.fines_target = f
        self.fines_rate = f / (minutes * 60.0)

    def clear_fines(self):
        self.fines = 0.0
        self.fines_target = 0.0
        self.fines_rate = 0.0


class Plant:
    """Trains A and B, blend, and the lagged LACT measurement."""

    def __init__(self):
        self.A, self.B = Train("A"), Train("B", pr={})
        self.theta, self.tau = 1800, 1200                   # INP_Response_Paths ^AT-2603: dilbit tank residence
        param("lact_delay", self.theta, "s", "INP_Response_Paths AT-2603 dead time", "stated")
        param("lact_lag", self.tau, "s", "INP_Response_Paths AT-2603 lag", "stated")
        self.buf = deque([self.A.bsw0 * 100] * self.theta)
        self.lact = self.A.bsw0 * 100
        self.diverted = False
        self.t = 0.0
        self.out = {}
        self._out()

    def _out(self):
        self.out = {f"{k}_{n}": v for n, tr in (("A", self.A), ("B", self.B)) for k, v in tr.out.items()}
        self.out["bsw_mix_pct"] = (self.A.bsw + self.B.bsw) / 2 * 100
        self.out["lact_bsw_pct"] = self.lact
        self.out["diverted"] = 1.0 if self.diverted else 0.0

    def step(self, dt=1.0):
        n = int(dt)                                         # the LACT delay buffer holds one value per second
        if n != dt or n < 1:
            raise ValueError(f"oil treating runs at whole seconds only (LACT delay of {self.theta} samples), got {dt}")
        self.A.step(dt)
        self.B.step(dt)
        mix = (self.A.bsw + self.B.bsw) / 2 * 100
        for _ in range(n):
            self.buf.append(mix)
            d = self.buf.popleft()
        self.lact += (d - self.lact) / self.tau * dt
        self.t += dt
        self._out()
