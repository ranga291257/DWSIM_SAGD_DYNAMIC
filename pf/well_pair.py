"""Phase 3: lumped SAGD well pair (injector, steam chamber short circuit, liquid pool, ESP, producer wellhead).

This is a transparent lumped model, not a reservoir model. Its time lags are the workbook's own response
pattern (INP_Response_Paths); its steady state is the workbook's design values for the pair; the physics
that drives SCN-102 is an energy balance at the producer inlet:

    subcool capacity   S = a_h * h_pool - w_sc * hfg / (m_liq * cp)        [C]
    steam breakthrough w_vap = max(0, -S) * m_liq * cp / hfg                [kg/s]

h_pool (pool depth above the producer) integrates drainage inflow minus ESP withdrawal; drainage falls as the
pool deepens (Butler-type sqrt law), which gives the self-regulation. A steam short circuit (fraction f_sc of
injected steam) is the initiating event for SCN-102. Everything else follows.
Explicit Euler, dt = 1 s (all time constants are >= 5 s).
"""
import math
from collections import deque
from pathlib import Path

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
WB = ROOT / "register" / "SAGD_DYN_Master.xlsx"
PARAMS = {}


def param(name, value, unit, basis, conf):
    PARAMS[name] = dict(value=value, unit=unit, basis=basis, confidence=conf)
    return value


def tsat_C(P_kPag):
    from iapws import IAPWS97
    return IAPWS97(P=(P_kPag + 101.325) / 1000.0, x=0).T - 273.15


def hfg_kJ(P_kPag):
    from iapws import IAPWS97
    P = (P_kPag + 101.325) / 1000.0
    return IAPWS97(P=P, x=1).h - IAPWS97(P=P, x=0).h


def rho_g(P_kPag):
    from iapws import IAPWS97
    return IAPWS97(P=(P_kPag + 101.325) / 1000.0, x=1).rho


def load_pair(pair="WP-1304"):
    """Design values of one pair from the workbook copy: stated numbers only."""
    wb = openpyxl.load_workbook(WB, read_only=True, data_only=True)
    wells = list(wb["INP_Wells"].iter_rows(values_only=True))
    hd = wells[0]
    w = dict(zip(hd, next(r for r in wells[1:] if r[0] == pair)))
    inst = {r[0]: r for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:] if r[0]}
    return w, inst


class WellPair:
    def __init__(self, pair="WP-1304", loops=None, tune=None, quiet=False):
        PARAMS.clear()
        w, inst = load_pair(pair)
        if loops is None:      # loop tag pattern of every pair: <type>-<unit><index><pair>, e.g. FIC-1314 = unit 13, index 1, pair 4
            u, k = w["Unit"], int(w["Pair"])
            loops = (f"FIC-{u}1{k}", f"FIC-{u}2{k}", f"PI-{u}3{k}", f"PI-{u}4{k}", f"TI-{u}5{k}", f"TDIC-{u}6{k}",
                     f"SIC-{u}7{k}", f"II-{u}7{k}", f"PT-{u}8{k}", f"TT-{u}9{k}")
        n = {t: inst[t][11] for t in loops}                       # normal values
        self.tags = dict(zip(("FIC_h", "FIC_t", "PI_inj", "PI_esp", "TI_motor", "TDIC", "SIC", "II", "PT_wh", "TT_wh"), loops))
        self.inst = inst
        # ---- stated (workbook)
        self.bit_m3d = param("bitumen_m3d", w["Design bitumen (m³/d)"], "m3/d", "INP_Wells", "stated")
        self.w_inj0 = (n[loops[0]] + n[loops[1]]) / 3.6                # kg/s
        param("w_inj0", self.w_inj0, "kg/s", "FIC-1314 + FIC-1324 normal", "stated")
        self.P_inj = param("P_inj_kPag", n[loops[2]], "kPag", "PI-1334 normal", "stated")
        self.S0 = param("subcool0", n[loops[5]], "C", "TDIC-1364 normal", "stated")
        self.N0 = param("N0", n[loops[6]], "Hz", "SIC-1374 normal", "stated")
        self.I0 = param("I0", n[loops[7]], "A", "II-1374 normal", "stated")
        self.Tm0 = param("Tmotor0", n[loops[4]], "C", "TI-1354 normal", "stated")
        self.Twh0 = param("Twh0", n[loops[9]], "C", "TT-1394 normal", "stated")
        self.wc = param("water_cut", 0.74, "-", "AI-1304 normal, Pad 3 test separator", "stated")
        self.theta = param("theta_subcool", 300.0, "s", "INP_Response_Paths ^TDIC-1: producer subcool dead time", "stated")
        self.tau_total = param("tau_subcool", 900.0, "s", "INP_Response_Paths ^TDIC-1: producer subcool lag", "stated")
        self.theta_T = param("theta_field_T", 120.0, "s", "INP_Response_Paths ^(TI|TT)-1: field temperature dead time", "stated")
        self.tau_T = param("tau_field_T", 600.0, "s", "INP_Response_Paths ^(TI|TT)-1: field temperature lag", "stated")
        # ---- derived
        self.Tsat = tsat_C(self.P_inj)
        self.hfg = hfg_kJ(self.P_inj)                                   # kJ/kg
        self.rho_g = rho_g(self.P_inj)
        rho_b, rho_w, cp_b, cp_w = 1000.0, 850.0, 2.3, 4.6              # round hand values (assumed)
        m_b = self.bit_m3d * rho_b / 86400.0
        m_w = self.bit_m3d * self.wc / (1 - self.wc) * rho_w / 86400.0
        self.m0 = m_b + m_w
        self.cp = (m_b * cp_b + m_w * cp_w) / self.m0
        self.q0 = m_b / rho_b + m_w / rho_w                              # m3/s
        self.rho_l = self.m0 / self.q0
        param("m_liq0", self.m0, "kg/s", "bitumen and water from INP_Wells and water cut, rho 1000 / 850", "derived")
        param("cp_mix", self.cp, "kJ/kg/K", "mass-weighted 2.3 bitumen / 4.6 water", "assumed")
        # ---- assumed lumped geometry (tuned to the small-signal pattern, see decision log)
        self.h0 = param("h_pool0", 3.0, "m", "pool depth above the producer at design", "assumed")
        self.Hh = param("H_minus_h0", 7.5, "m", "chamber head above the design pool surface; sets subcool gain ~1.4 C/Hz, consistent with 9 Hz giving 11.5 C in SCN-102", "assumed")
        self.a_h = self.S0 / self.h0
        param("a_h", self.a_h, "C/m", "subcool per metre of pool = subcool0 / h_pool0", "derived")
        tune = tune or {}
        self.tau_h = tune.get("tau_h", 600.0)
        self.tau_S = tune.get("tau_S", 450.0)
        param("tau_pool", self.tau_h, "s", "pool self-regulation lag; with tau_S sums to the stated 900 s", "assumed")
        param("tau_subcool_lag", self.tau_S, "s", "thermal lag of producer fluid temperature", "assumed")
        self.A_eff = self.tau_h * self.q0 / (2 * self.Hh)                # m2, from tau_h = A 2 (H-h0) / q0
        param("A_eff", self.A_eff, "m2", "effective pool area from tau_pool = A 2 (H-h0) / q0", "derived")
        self.eps_g = param("steam_cooling_eff", 0.1, "-", "motor cooling by steam relative to liquid (heat transfer ratio)", "assumed")
        self.dT_ref = param("dT_ref", 10.0, "C", "temperature scale over which latent heat is credited to the wellbore stream (condensing steam rejects heat at nearly constant T, so the effective heat capacity rate is large). At 20 the SIF-1384 trip is not reached even with a 50 % short circuit: sensitivity, REVIEW", "assumed")
        self.T_ground = param("T_ground", 15.0, "C", "ground temperature for wellbore heat loss", "assumed")
        self.tau_heal = param("tau_channel_heal", 7200.0, "s", "short circuit heals slowly once the ramp is over (cools and plugs with emulsion)", "assumed")
        self.tau_close = param("tau_channel_close", 1200.0, "s", "short circuit seals when injection is cut", "assumed")
        # ---- state
        self.h = self.h0
        self.S = self.S0
        self.Twh = self.Twh0
        self.Tm = self.Tm0
        self.N = self.N0
        self.N_sp = self.N0
        self.w_inj = self.w_inj0
        self.inj_factor = 1.0
        self.supply = 1.0                       # Phase 6: fraction of the injector set point the pad can deliver
        self.f_sc = 0.0
        self.f_sc_target = 0.0
        self.f_sc_rate = 0.0
        self.tripped = False
        self.t = 0.0
        self.theta_d = int(tune.get("theta_d", 50))
        param("theta_d", self.theta_d, "s", "pure transport delay in the lumped model; with the two lags it reproduces the stated apparent 300 s / 900 s (tuned to the small-signal step)", "assumed")
        self.buf_S = deque([self.S0] * self.theta_d)                 # dead time on the subcool signal
        self.buf_T = deque([0.0] * int(self.theta_T))                # dead time on the wellhead steam effect
        self.Eret0 = (self.Twh0 - self.T_ground) / (self.Tsat - self.S0 - self.T_ground)
        self.UA = -math.log(self.Eret0) * self.m0 * self.cp                    # kW/K, from the design wellhead temperature
        param("UA_wellbore", self.UA, "kW/K", "wellbore heat loss from exp(-UA/(m cp)) = (Twh0 - Tground)/(Tbottom - Tground) at design", "derived")
        self.dTm0 = self.Tm0 - (self.Tsat - self.S0)
        param("motor_rise0", self.dTm0, "C", "TI-1354 normal minus producer fluid temperature", "derived")
        self.I_tdic = 0.0
        self.tdic_auto = True
        self.tdic_kc, self.tdic_ti = tune.get("kc", 0.3), tune.get("ti", 1800.0)
        self.tdic_I = self.N0
        self.sif_timer = 0.0
        self.out = {}
        self._outputs(0.0, 0.0)

    # ------------------------------------------------------------------ physics
    def _flows(self):
        avail = 1.0 / (1.0 + math.exp(-(self.h - 0.3) / 0.1))        # ESP starves as the pool empties
        q_esp = 0.0 if self.tripped else self.q0 * (self.N / self.N0) * avail
        q_in = self.q0 * math.sqrt(max((self.Hh + self.h0 - self.h) / self.Hh, 0.0))
        return q_in, q_esp

    def _outputs(self, S_ss, w_vap):
        self.w_vap = w_vap
        q_in, q_esp = self._flows()
        m_liq = q_esp * self.rho_l
        vv = w_vap / self.rho_g
        alpha = vv / (vv + m_liq / self.rho_l) if (vv + m_liq) > 0 else 0.0
        T_prod = self.Tsat - max(self.S, 0.0)
        rho_mix = (m_liq + w_vap) / (m_liq / self.rho_l + vv) if (m_liq + w_vap) > 0 else self.rho_l
        speed_term = (self.N / self.N0) if not self.tripped else 0.0
        I = self.I0 * speed_term * (rho_mix / self.rho_l) ** 0.3
        self.out = {
            "subcool_C": max(self.S, 0.0), "esp_speed_Hz": self.N, "esp_current_A": I, "motor_temp_C": self.Tm,
            "wellhead_temp_C": self.Twh, "pool_depth_m": self.h, "w_steam_breakthrough_kgs": w_vap,
            "steam_vol_frac": alpha, "T_prod_C": T_prod, "w_inj_kgs": self.w_inj, "f_sc": self.f_sc,
            "q_esp_m3s": q_esp, "bitumen_m3d": 0.0 if self.tripped else self.bit_m3d * (q_esp / self.q0) * (1 - alpha),
            "tripped": 1.0 if self.tripped else 0.0, "m_liq_kgs": m_liq,
        }

    def step(self, dt=1.0):
        q_in, q_esp = self._flows()
        m_liq = max(q_esp * self.rho_l, 1e-6)
        # steam short circuit from injected steam
        self.w_inj += (self.w_inj0 * self.inj_factor * self.supply - self.w_inj) * (1 - math.exp(-dt / 5.0))
        if self.f_sc_rate and self.f_sc < self.f_sc_target:
            self.f_sc = min(self.f_sc_target, self.f_sc + self.f_sc_rate * dt)
        if self.inj_factor < 0.8:
            self.f_sc -= self.f_sc / self.tau_close * dt
            self.f_sc_target = min(self.f_sc_target, self.f_sc)
        elif self.f_sc >= self.f_sc_target:                       # ramp finished: the channel heals slowly
            self.f_sc -= self.f_sc / self.tau_heal * dt
            self.f_sc_target = min(self.f_sc_target, self.f_sc)
        w_sc = self.f_sc * self.w_inj
        # pool depth
        self.h = max(self.h + (q_in - q_esp) / self.A_eff * dt, 0.0)
        # subcool capacity at the producer inlet and steam that passes through uncondensed
        S_raw = self.a_h * self.h - w_sc * self.hfg / (m_liq * self.cp)
        w_vap_raw = max(-S_raw, 0.0) * m_liq * self.cp / self.hfg
        self.buf_S.append(max(S_raw, -50.0))
        S_ss = self.buf_S.popleft()                                   # dead time theta
        self.S += (max(S_ss, 0.0) - self.S) / self.tau_S * dt
        w_vap = max(-S_ss, 0.0) * m_liq * self.cp / self.hfg
        # wellhead temperature: heat retention rises with latent heat carried by the steam
        self.buf_T.append(w_vap)
        w_v_d = self.buf_T.popleft()
        C = max(m_liq, 1e-3) * self.cp + w_v_d * self.hfg / self.dT_ref        # flowing heat capacity rate, kW/K
        E = math.exp(-self.UA / C)                                            # fraction of the (bottomhole - ground) difference kept
        T_bottom = self.Tsat - max(self.S, 0.0)
        Twh_ss = self.T_ground + E * (T_bottom - self.T_ground)
        self.Twh += (Twh_ss - self.Twh) / self.tau_T * dt
        # motor winding: rise over the fluid, worse when steam displaces liquid around the motor
        vv = w_v_d / self.rho_g
        alpha = vv / (vv + m_liq / self.rho_l)
        I_rel = (self.out["esp_current_A"] / self.I0) if self.out else 1.0
        Tm_ss = T_bottom + self.dTm0 * I_rel ** 2 / ((1 - alpha) + alpha * self.eps_g)
        self.Tm += (Tm_ss - self.Tm) / self.tau_T * dt
        # TDIC cascade to ESP speed (reverse acting on subcool), then speed loop lag 5 s
        if self.tdic_auto and not self.tripped:
            e = max(self.S, 0.0) - self.S0
            self.tdic_I += self.tdic_kc / self.tdic_ti * e * dt
            self.tdic_I = min(max(self.tdic_I, 35.0), 62.0)
            self.N_sp = min(max(self.tdic_I + self.tdic_kc * e, 35.0), 62.0)
        self.N += ((0.0 if self.tripped else self.N_sp) - self.N) * (1 - math.exp(-dt / 5.0))
        # SIF-1384: TT-1394 high-high (5 s on-delay from the alarm rule)
        hh = float(self.inst[self.tags["TT_wh"]][15])
        self.sif_timer = self.sif_timer + dt if self.Twh > hh else 0.0
        if self.sif_timer >= 5.0 and not self.tripped:
            self.tripped = True
        self.t += dt
        self._outputs(S_ss, w_vap)

    # ------------------------------------------------------------------ operator actions
    def esp_speed(self, Hz, auto=False):
        self.tdic_auto = auto
        self.N_sp = Hz
        self.tdic_I = Hz

    def esp_stop_restart(self, Hz):
        self.tripped = False
        self.sif_timer = 0.0
        self.esp_speed(Hz, auto=False)

    def start_short_circuit(self, f_max, minutes):
        self.f_sc_target = f_max
        self.f_sc_rate = f_max / (minutes * 60.0)

    def steam_factor(self, f):
        self.inj_factor = f
