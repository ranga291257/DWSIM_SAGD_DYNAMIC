"""Phase 5: WAC softener beds (SCN-105) and the glycol cooling loop (SCN-106). Lumped, hand-sized, explicit Euler 1 s.

WAC bed C/D: loading fraction x = (hardness load since regeneration) / (capacity); outlet hardness follows a
sigmoid breakthrough curve of x. Bed volume and resin capacity are not in the workbook: hand-sized, assumed.

Glycol loop: C_g = F cp; air cooler by epsilon-NTU, epsilon = 1 - exp(-UA/Cmin); process users lose duty as the
glycol flow falls; bundle freezing reduces flow as F = F0 (1 - phi)^n. Freeze kinetics are ASSUMED (no data).
Process outlet temperatures are carried as deviations from the workbook's normal values (the workbook's lumped
duties do not close exactly, see decision log).
"""
import math
from pathlib import Path

from pf.params import Registry

ROOT = Path(__file__).resolve().parent.parent
PARAMS = Registry("water_utilities")                 # one registry per module (pf/params.py, audit D1)
param = PARAMS.param


class WacBed:
    @property
    def x(self):
        return self.L / self.cap_factor

    def __init__(self, hardness_in=8.0, x0=0.5):
        self.flow_m3d = param("wac_flow", 5700.0, "m3/d", "FIC-4411C/D step value in SCN-105", "stated")
        self.hard_in = param("hardness_in", hardness_in, "mg/L as CaCO3", "WLS effluent hardness, typical", "assumed")
        self.leak0 = param("hardness_leak0", 0.1, "mg/L", "AT-4410C normal", "stated")
        self.bed_m3 = param("bed_volume", self.flow_m3d / 24 / 16.0, "m3 resin", "service flow 16 bed volumes per hour (typical 10 to 20)", "assumed")
        self.cap_eq = param("resin_capacity", 3.5, "eq/L", "weak acid cation resin working capacity, typical", "assumed")
        self.L = x0                                       # load as a fraction of the clean-resin capacity
        self.cap_factor = 1.0                             # fouling reduces the usable capacity
        self.in_service = True
        self.reading = self.leak0
        self.regen_step = None
        self.t = 0.0
        self.hardness = self.leak0
        self.width = param("breakthrough_width", 0.04, "-", "sigmoid width of the mass-transfer zone, fraction of capacity", "assumed")

    def rate_x(self):                                   # fraction of capacity used per second at full flow
        load_g_per_s = self.flow_m3d / 86400.0 * self.hard_in                       # g CaCO3 / s (mg/L = g/m3)
        cap_g = self.bed_m3 * 1000 * self.cap_eq * 50.0                             # L x eq/L x 50 g/eq (clean resin)
        return load_g_per_s / cap_g

    def step(self, dt=1.0):
        if self.in_service:
            self.L += self.rate_x() * dt
        s = 1.0 / (1.0 + math.exp(-(self.x - 1.0) / self.width))
        self.hardness = self.leak0 + (self.hard_in - self.leak0) * s
        if self.in_service:
            self.reading = self.hardness                                           # analyser follows the outlet only while in service
        self.t += dt

    def regenerate(self):
        self.L = 0.0
        self.cap_factor = 1.0
        self.reading = self.leak0


class Glycol:
    def __init__(self):
        self.F0 = param("glycol_flow", 900.0, "m3/h", "FI-6505 normal", "stated")
        self.rho = param("glycol_density", 1050.0, "kg/m3", "30 wt % glycol-water, typical", "assumed")
        self.cp = param("glycol_cp", 3.6, "kJ/kg/K", "30 wt % glycol-water, typical", "assumed")
        self.Cg0 = self.F0 / 3600 * self.rho * self.cp                              # kW/K
        self.Ts0 = param("T_supply", 40.0, "C", "TIC-6503 normal", "stated")
        self.Tr0 = param("T_return", 75.0, "C", "TI-6504 normal", "stated")
        self.Q0 = self.Cg0 * (self.Tr0 - self.Ts0)
        param("glycol_duty", self.Q0 / 1000, "MW", "flow x cp x (75-40); compare 8 MW x 5 coolers running", "derived")
        self.Tamb0 = param("T_ambient0", 0.0, "C", "winter day before the cold snap", "assumed")
        self.Ca0 = 0.8 * self.Cg0                                                   # air side capacity rate at design fans
        param("air_capacity_ratio", 0.8, "-", "C_air / C_glycol at design fan speed", "assumed")
        # glycol temperature drop = eps (Cmin/Cg) (Tr - Tamb); calibrate eps at design from 35 K of 75 K
        self.eps0 = (self.Tr0 - self.Ts0) / (self.Tr0 - self.Tamb0) / (min(self.Cg0, self.Ca0) / self.Cg0)
        self.UA = -math.log(1 - self.eps0) * min(self.Cg0, self.Ca0)                # kW/K
        param("air_cooler_UA", self.UA, "kW/K", "from design effectiveness 35/75", "derived")
        self.u_fan0, self.u_fan_min = 0.5, param("fan_min", 0.25, "-", "minimum airflow with louvres frozen open (natural draft)", "assumed")
        param("heater_slipstream", 0.10, "-", "trim heater E-6504 heats 10 % of the glycol flow to its outlet set point (TIC-6506)", "assumed")
        self.tau_loop = param("loop_residence", 300.0 / self.F0 * 3600, "s", "loop inventory 300 m3 / flow", "assumed")
        self.T_freeze = param("glycol_freeze_T", -14.0, "C", "30 wt % ethylene glycol, low concentration", "assumed")
        self.k_f = param("freeze_rate", 1.0 / 900.0, "1/s per 10 K below freezing", "bundle blocking rate", "assumed")
        self.k_t = param("thaw_rate", 1.0 / 1800.0, "1/s per 10 K above freezing", "thawing rate", "assumed")
        self.n_block = param("blockage_exponent", 3.0, "-", "F = F0 (1 - phi)^n", "assumed")
        self.film = param("wall_film_ratio", 0.7, "-", "tube wall temperature weight on glycol vs air", "assumed")
        self.n_flow = param("duty_flow_exponent", 0.6, "-", "user duty ~ glycol flow^0.6", "assumed")
        # users: dilbit (TIC-2402 / TI-2606) and produced water (TIC-3102, skim tanks)
        self.dil_in, self.dil_out0, self.dil_C = 114.45, 40.0, 272569.4 / 3600 * 2.1
        self.pw_in, self.pw_out0, self.pw_C = 126.3, 85.0, 595272.1 / 3600 * 4.2
        self.Q_dil0 = self.dil_C * (self.dil_in - self.dil_out0)
        self.Q_pw0 = self.Q0 - self.Q_dil0 - 500.0                                  # remainder closes the glycol balance; 0.5 MW fuel gas heater
        param("Q_dilbit", self.Q_dil0 / 1000, "MW", "S07 114.45 C to 40 C, m cp", "derived")
        param("Q_water", self.Q_pw0 / 1000, "MW", "closes the glycol heat balance", "derived")
        # state
        self.Ts, self.Tr, self.phi, self.Tamb = self.Ts0, self.Tr0, 0.0, self.Tamb0
        self.u_fan, self.I = self.u_fan0, self.u_fan0
        self.heater_sp, self.fans_off, self.bypass, self.heater_on = 60.0, False, False, False
        self.heater_kW = 0.0
        self.load_f = [1.0, 1.0]          # Phase 6: dilbit and produced-water flow relative to design
        self.t = 0.0
        self.ramp = None
        self._out()

    def flow(self):
        return self.F0 * (1 - (0.0 if self.bypass else self.phi)) ** self.n_block

    def _out(self):
        F = self.flow()
        Cg = F / 3600 * self.rho * self.cp
        ratio = F / self.F0
        Q = []
        for (_Cp, Tin, _Tout0, Q0), lf in zip(((self.dil_C, self.dil_in, self.dil_out0, self.Q_dil0), (self.pw_C, self.pw_in, self.pw_out0, self.Q_pw0)), self.load_f, strict=True):
            q = Q0 * lf * ratio ** self.n_flow * (Tin - self.Ts) / (Tin - self.Ts0)
            Q.append(q)
        self.Q_users = Q
        dil_out = self.dil_in - Q[0] / (self.dil_C * self.load_f[0])
        pw_out = self.pw_out0 + (self.Q_pw0 * self.load_f[1] - Q[1]) / (self.pw_C * self.load_f[1])   # deviation form: normal 85 C
        self.out = {"T_supply_C": self.Ts, "T_return_C": self.Tr, "glycol_flow_m3h": F, "frozen_frac": self.phi,
                    "T_dilbit_tanks_C": dil_out, "T_lact_C": dil_out, "T_water_skim_C": pw_out, "T_skim_tank_A_C": pw_out + 2.0,
                    "T_skim_tank_B_C": pw_out + 2.0, "T_ambient_C": self.Tamb, "fan_u": self.u_fan, "heater_kW": self.heater_kW}

    def step(self, dt=1.0):
        if self.ramp:
            T_end, rate = self.ramp
            self.Tamb = max(T_end, self.Tamb - rate * dt) if T_end < self.Tamb else self.Tamb
        F = self.flow()
        Cg = max(F / 3600 * self.rho * self.cp, 1e-3)
        # supply temperature controller on the fans (reverse acting) - bounded by the louvre minimum
        e = self.Ts - self.Ts0                                   # positive: too warm -> more fan
        out = self.I + 0.02 * e
        sat = min(max(out, self.u_fan_min), 1.0)
        if out == sat or (out > 1 and e < 0) or (out < self.u_fan_min and e > 0):
            self.I += 0.02 / 600.0 * e * dt
        self.u_fan = 0.0 if self.fans_off else min(max(self.I + 0.02 * e, self.u_fan_min), 1.0)
        C_air = self.Ca0 * (max(self.u_fan, 0.05) / self.u_fan0)
        Cmin = min(Cg, C_air)
        UA_eff = self.UA * (0.8 if self.bypass else 1.0)       # bypass isolates the frozen bank section; the other coolers keep working
        eps = 1 - math.exp(-UA_eff / Cmin)
        Ts_cooler = self.Tr - eps * (Cmin / Cg) * (self.Tr - self.Tamb)
        # trim heater (E-6504, 6 MW, LP steam): lifts the supply to its set point
        Q_h = min(max(0.10 * Cg * (self.heater_sp - Ts_cooler), 0.0), 6000.0) if self.heater_on else 0.0    # slipstream heater, 10 % of the flow
        self.heater_kW = Q_h
        Ts_ss = Ts_cooler + Q_h / Cg
        # the heater is off at the design state (summer/mild winter); the operator switches it on in SCN-106
        self.Ts += (Ts_ss - self.Ts) / self.tau_loop * dt
        Qusers = sum(self.Q_users) + 500.0
        Tr_ss = self.Ts + Qusers / Cg
        self.Tr += (min(Tr_ss, 120.0) - self.Tr) / self.tau_loop * dt
        # freezing: wall temperature between the glycol and the air
        Tg = 0.5 * (self.Tr + self.Ts) if F > 1 else self.Ts
        Twall = self.Tamb + self.film * (Tg - self.Tamb)
        if self.bypass:
            self.phi -= self.phi / 600.0 * dt                     # frozen section isolated and steamed
        elif Twall < self.T_freeze:
            self.phi += self.k_f * (self.T_freeze - Twall) / 10.0 * (1 - self.phi) * dt
        else:
            self.phi -= self.k_t * (Twall - self.T_freeze) / 10.0 * self.phi * dt
        self.phi = min(max(self.phi, 0.0), 0.95)
        self.t += dt
        self._out()
