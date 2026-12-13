"""Steam section simulation: controllers, burner management, operator actions and a recorder.

Only an initiating event and operator actions are applied from outside (events list). Everything else
(pressure fall, separator level, quality, alarms) must come from the model in steam_section.py.

    sim = SteamSim(); sim.run(7200, events=[(0, trip(2))]); df = sim.table()
"""
import numpy as np

from pf.steam_section import ATM, IXV, N_OTSG, N_PAD, NU, P, Model
from pf.control import PI  # shared, audit D2

RUN, TRIP, PURGE, FIRING = "RUNNING", "TRIPPED", "PURGE", "FIRING"


class SteamSim:
    def __init__(self, model=None, tune=None):
        self.m = model or Model()
        m, d = self.m, self.m.d
        self.t = 0.0
        self.z = m.z_of(m.x0)
        self.u = m.u0.copy()                 # actual valve positions / heat command
        self.state = [RUN] * N_OTSG
        self.ramp = [1.0] * N_OTSG           # restart ramp factor (operator), 1 = normal
        self.ramp_rate = [0.0] * N_OTSG
        self.t_trip = [None] * N_OTSG        # time of the last burner trip, for the cooling flow step-down
        self.light_req = [None] * N_OTSG     # light-off asked for, waiting for its permissives: ramp minutes
        self.xv_open = True                  # blowdown inlet XV-5783
        self.ovr = [None] * N_OTSG           # start-up override of the separator level trip: light-off time, None = off
        self.ovr_ok = [0.0] * N_OTSG         # seconds at load with the level in its normal band, override on
        self.pad_wait = None                 # pad steam restore waiting for an OTSG to be at load: (unit, factor, minutes)
        self.past = {}                       # seconds each level has been past its trip limit
        self.pad_factor = 1.0                # operator pad steam set-point factor
        self.pad_sp = np.ones(N_PAD)         # Phase 6: per-pad demand from the injector set points (1 = design)
        self.pad_target, self.pad_rate = 1.0, 0.0
        self.hdr_sp = P["P_hdr_design"]
        self.w0 = d["w_in"]
        tn = dict(pad_kc=0.5, pad_ti=20.0, fic_kc=0.5, fic_ti=20.0, q_kc=0.009, q_ti=380.0,
                  lic_lambda=180.0, hdr_kc=2.0e-7, hdr_ti=240.0, fd_p_kc=6e-6, fd_p_ti=120.0, fd_l_lambda=120.0)   # LIC-5702 2 min, INP_Inventory (DYN-016)
        tn.update(tune or {})
        self.tn = tn
        u0 = P["u_design"]
        # level loops, lambda tuning for an integrating process (Kc = 2/(K lambda), Ti = 2 lambda)
        K_lv = 100 * (d["w_l"] / m.u_lv0) / P["span_sep"]              # % per s per unit valve opening
        K_ld = 100 * (d["w_d"] / P["u_fd_lv"]) / P["span_fd"]
        self.pic_hdr = PI(tn["hdr_kc"], tn["hdr_ti"], 1.0, P["bfw_min"], P["bfw_max"])
        self.fic = [PI(tn["fic_kc"] / self.w0, tn["fic_ti"], u0) for _ in range(N_OTSG)]
        self.qtrim = [PI(tn["q_kc"], tn["q_ti"], 0.0, -0.2, 0.2) for _ in range(N_OTSG)]
        self.lic = [PI(2 / (K_lv * tn["lic_lambda"]), 2 * tn["lic_lambda"], m.u_lv0) for _ in range(N_OTSG)]
        self.pad_fic = [PI(tn["pad_kc"] / w, tn["pad_ti"], u0) for w in m.pad_w0]
        self.fd_pic = PI(tn["fd_p_kc"], tn["fd_p_ti"], u0)
        self.fd_lic = PI(2 / (K_ld * tn["fd_l_lambda"]), 2 * tn["fd_l_lambda"], P["u_fd_lv"])
        self.fuel = [P["fuel_design"]] * N_OTSG      # actual fuel flow, Sm3/h
        self.rows, self.meas = [], None
        self.o2 = [2.5] * N_OTSG
        self.log = []
        self.meas = m.measure(self.z, self.u)
        self.stats = dict(steps=0, newton=0, maxres=0.0, cpu=0.0)

    # ------------------------------------------------------------------ operator / BMS actions
    def trip(self, i, cause=None):
        """Burner trip. cause: the level trip that did it; None for an outside event (flame failure)."""
        if cause:
            self.log.append((self.t, f"OTSG-{i+1}", cause))
        self.log.append((self.t, f"OTSG-{i+1}", f"{self.state[i]} -> TRIPPED"))
        self.state[i], self.t_trip[i], self.light_req[i], self.ovr[i] = TRIP, self.t, None, None

    def cooling_back(self, i):
        """Operator: pass flow back to full cooling flow, before the purge."""
        self.t_trip[i] = None
        self.log.append((self.t, f"OTSG-{i+1}", "pass flow back to full cooling flow"))

    def purge(self, i):
        self.state[i], self.t_trip[i] = PURGE, None
        self.log.append((self.t, f"OTSG-{i+1}", "TRIPPED -> PURGE"))

    def light_off(self, i, ramp_minutes=30):
        """Operator asks for light-off; the fuel opens once the pass flow allows it (at once when it does).
        The separator level trip of this unit goes on start-up override: after a trip the separator is full and colder than
        the flash drum, so it cannot drain until the burner has warmed it (F-24)."""
        self.light_req[i] = ramp_minutes
        if self.not_permitted(i):
            self.log.append((self.t, f"OTSG-{i+1}", f"light-off waits: {self.not_permitted(i)}"))
        else:
            self._fire(i)

    def not_permitted(self, i):
        """Why the fuel may not open, or '' when it may."""
        f = self.meas[f"w_bfw{i+1}_kgs"] / self.w0
        return "" if f > P["pass_flow_trip"] else f"pass flow {f * 38.2:.0f} t/h, below its trip limit"

    def _fire(self, i):
        self.state[i] = FIRING
        self.ramp[i] = 0.0
        self.ramp_rate[i] = 1.0 / (self.light_req[i] * 60)
        self.light_req[i] = None
        self.ovr[i], self.ovr_ok[i] = self.t, 0.0
        self.log.append((self.t, f"OTSG-{i+1}", f"SIF-5{i+1}86 start-up override on"))
        self.log.append((self.t, f"OTSG-{i+1}", "PURGE -> FIRING"))

    def xv_reset(self):
        """Operator: reopen XV-5783 after SIF-5781. Refused while the drum is still past the limit."""
        if not self.xv_open and self.meas["lvl_fd_pct"] < P["fd_trip_hi"]:
            self.xv_open = True
            self.log.append((self.t, "V-5701", "XV-5783 reset, open"))

    def level_trips(self, dt):
        """SIF-5x86 (separator level, closes that OTSG's fuel) and SIF-5781 (drum level, closes XV-5783)."""
        mm = self.meas

        def past(key, hit):
            self.past[key] = self.past.get(key, 0.0) + dt if hit else 0.0
            return self.past[key] >= P["trip_delay"]
        for i in range(N_OTSG):
            lv = mm[f"lvl_sep{i+1}_pct"]
            if self.ovr[i] is not None:
                self.ovr_ok[i] = self.ovr_ok[i] + dt if self.state[i] == RUN and 30.0 < lv < 70.0 else 0.0
                if self.ovr_ok[i] >= P["startup_override_steady"] or self.t - self.ovr[i] >= P["startup_override_max"]:
                    self.ovr[i] = None
                    self.log.append((self.t, f"OTSG-{i+1}", f"SIF-5{i+1}86 start-up override off, level {lv:.0f} %"))
            hit = past(i, self.ovr[i] is None and self.state[i] in (RUN, FIRING) and not P["sep_trip_lo"] < lv < P["sep_trip_hi"])
            if hit:
                self.trip(i, f"SIF-5{i+1}86: LT-5{i+1}86 at {lv:.0f} %")
                self.past[i] = 0.0
        if past("fd", self.xv_open and mm["lvl_fd_pct"] >= P["fd_trip_hi"]):
            self.xv_open = False
            self.log.append((self.t, "V-5701", f"SIF-5781: LT-5781 at {mm['lvl_fd_pct']:.0f} %, XV-5783 closed"))

    def pad_steam(self, factor, minutes):
        self.pad_target = factor
        self.pad_rate = abs(factor - self.pad_factor) / (minutes * 60) if minutes > 0 else 1e9
        self.log.append((self.t, "HDR-5601", f"pad steam set points to {factor*100:.0f} %"))

    def pad_steam_at_load(self, i, factor, minutes):
        """Operator: move the pad set points once OTSG i is at load, not before."""
        self.pad_wait = (i, factor, minutes)

    # ------------------------------------------------------------------ one step
    def step(self, dt=1.0):
        import time as _t
        t0 = _t.perf_counter()
        m, mm, p = self.m, self.meas, P
        kv = 1.0 - np.exp(-dt / p["tau_valve"])
        self.level_trips(dt)
        for i in range(N_OTSG):
            if self.light_req[i] is not None and self.state[i] == PURGE and not self.not_permitted(i):
                self._fire(i)
        if self.pad_wait and self.state[self.pad_wait[0]] == RUN:
            self.pad_steam(*self.pad_wait[1:])
            self.pad_wait = None
        # operator ramps
        if self.pad_factor != self.pad_target:
            s = np.sign(self.pad_target - self.pad_factor)
            self.pad_factor += s * min(self.pad_rate * dt, abs(self.pad_target - self.pad_factor))
        for i in range(N_OTSG):
            if self.state[i] == FIRING:
                self.ramp[i] = min(1.0, self.ramp[i] + self.ramp_rate[i] * dt)
                if self.ramp[i] >= 1.0:
                    self.state[i] = RUN
                    self.log.append((self.t, f"OTSG-{i+1}", "FIRING -> RUNNING"))
        # firing master: header pressure -> BFW demand fraction (all running OTSGs)
        dem = self.pic_hdr((self.hdr_sp - (mm["P_hdr_kPag"] * 1e3 + ATM)), dt)
        cmd = np.zeros(NU)
        cool = p["bfw_cooling"]
        f_sp = [0.0] * N_OTSG                                 # fuel set point, Sm3/h (BFW ratio x trim x restart ramp)
        for i in range(N_OTSG):
            st, r = self.state[i], self.ramp[i]
            if st in (RUN, FIRING):
                sp = cool + r * (dem - cool)
            else:
                late = self.t_trip[i] is not None and self.t - self.t_trip[i] >= p["cooling_full_time"]
                sp = p["bfw_cooling_low"] if late else cool
            uf = self.fic[i](sp * self.w0 - mm[f"w_bfw{i+1}_kgs"], dt)
            # fuel: ratio to measured BFW flow, trimmed on quality; none unless burning
            if st in (RUN, FIRING):
                trim = self.qtrim[i](p["quality_design"] * 100 - mm[f"quality{i+1}_pct"], dt) if r >= 1.0 else self.qtrim[i].u
                f_cmd = p["fuel_design"] * mm[f"w_bfw{i+1}_kgs"] / self.w0 * (1 + trim) * r
            else:
                f_cmd = 0.0
            f_sp[i] = f_cmd
            self.fuel[i] += (f_cmd - self.fuel[i]) * kv
            if self.fuel[i] < 1e-6:
                self.fuel[i] = 0.0
            ulv = self.lic[i](mm[f"lvl_sep{i+1}_pct"] - 50.0, dt)
            cmd[i * 3:i * 3 + 3] = [uf, self.fuel[i] * m.kQ, ulv]
        for j in range(N_PAD):
            sp = m.pad_w0[j] * self.pad_factor * self.pad_sp[j]
            cmd[N_OTSG * 3 + j] = self.pad_fic[j](sp - mm[f"w_pad{j+1}_kgs"], dt)
        cmd[IXV] = 1.0 if self.xv_open else 0.0
        cmd[-2] = self.fd_pic((mm["P_fd_kPag"] * 1e3 + ATM) - P["P_fd"], dt)
        cmd[-1] = self.fd_lic(mm["lvl_fd_pct"] - 50.0, dt)
        self.cmd, self.dem, self.f_sp = cmd, dem, f_sp        # controller outputs before the valve lag (pf/exercise.py records them)
        # valve lags (the heat command already carries its own lag through fuel and tau_Q)
        for k in range(NU):
            if k < N_OTSG * 3 and k % 3 == 1:
                self.u[k] = cmd[k]
            else:
                self.u[k] += (cmd[k] - self.u[k]) * kv
        z, it, res = self._advance(self.z, dt)
        self.z = z
        self.t += dt
        self.meas = m.measure(self.z, self.u)
        # combustion algebra: air held at purge flow unless firing; O2 from the air/fuel ratio
        for i in range(N_OTSG):
            fr = self.fuel[i] / p["fuel_design"]
            air = 1.0 if self.state[i] in (TRIP, PURGE) else max(0.25, fr)
            self.o2[i] = 20.9 * (1 - 0.8804 * fr / air) if air > 0 else 20.9
        self.stats["steps"] += 1
        self.stats["newton"] += it
        self.stats["maxres"] = max(self.stats["maxres"], res)
        self.stats["cpu"] += _t.perf_counter() - t0

    def _advance(self, z0, dt, depth=0):
        """Newton step with step rejection: on failure halve the step (controller outputs held), up to 1/256."""
        z, it, res = self.m.newton(z0, self.u, dt)
        if np.isfinite(res) and res < 1e-6:
            return z, it, res
        if depth >= 8:
            raise RuntimeError(f"Newton failed at t={self.t}: residual {res} even at dt={dt}")
        self.stats["rejected"] = self.stats.get("rejected", 0) + 1
        z1, i1, r1 = self._advance(z0, dt / 2, depth + 1)
        z2, i2, r2 = self._advance(z1, dt / 2, depth + 1)
        return z2, i1 + i2, max(r1, r2)

    def record(self):
        row = dict(self.meas)
        row["t_s"] = self.t
        for i in range(N_OTSG):
            row[f"fuel{i+1}_Sm3h"] = self.fuel[i]
            row[f"flame{i+1}"] = 1.0 if (self.state[i] in (RUN, FIRING) and self.fuel[i] > 1.0) else 0.0
            row[f"o2_{i+1}_pct"] = self.o2[i]
        row["bfw_demand"] = self.pic_hdr.u
        row["pad_factor"] = self.pad_factor
        self.rows.append(row)

    def run(self, t_end, events=(), dt=1.0, every=5.0):
        ev = sorted(events, key=lambda e: e[0])
        k = 0
        self.record()
        nxt = self.t + every
        while self.t < t_end - 1e-9:
            while k < len(ev) and ev[k][0] <= self.t + 1e-9:
                ev[k][1](self)
                k += 1
            self.step(dt)
            if self.t >= nxt - 1e-9:
                self.record()
                nxt += every
        return self

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.rows)

    # ------------------------------------------------------------------ balances
    def balances(self, z0, z1, dt_total, u_hist=None):
        """Not used; conservation is tested in test_steam_section.py from recorded flows."""
        raise NotImplementedError
