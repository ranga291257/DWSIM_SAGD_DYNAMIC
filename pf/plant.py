"""Phase 6: the coupled plant. Sections keep their own validated design states; flows between them are passed as
ratios to the DWSIM design point, so the coupled plant starts exactly steady (plan section 3.3, battery limits).

    steam section (steam_sim.SteamSim)  --pad steam-->  field: Pad 3 nine WellPair objects + five lumped pads
    field  --emulsion, after pipeline transport delay-->  oil treating trains A and B (oil_treating.Plant)
    oil treating  --produced water, de-oiling lag-->  T-3501 de-oiled water tank  --FIC-3502-->  WLS, filters, WAC (lag)
    make-up (FIC-4102, reset by LIC-4501)  -->  WLS ;  WLS product + LP condensate  -->  T-4501 BFW tank  --BFW-->  OTSGs
    blowdown recycle FIC-5710  -->  T-3501 ;  glycol loop loads follow dilbit and produced-water flows; ambient from SCN-000

Units: water loop in m3/d of cold water equivalent (1000 kg/m3, as OUT_Water_Balance). All coupling numbers are parameters.
"""
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np
from pf import master
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.oil_treating import Plant as OilPlant  # noqa: E402
from pf.steam_section import N_PAD  # noqa: E402
from pf.steam_sim import SteamSim  # noqa: E402
from pf.water_utilities import Glycol  # noqa: E402
from pf.well_pair import WellPair  # noqa: E402

PARAMS = {}


def param(name, value, unit, basis, conf):
    PARAMS[name] = dict(value=value, unit=unit, basis=basis, confidence=conf)
    return value


class PI:
    def __init__(self, kc, ti, u0, lo, hi):
        self.kc, self.ti, self.I, self.lo, self.hi, self.u = kc, ti, u0, lo, hi, u0

    def __call__(self, e, dt):
        out = self.I + self.kc * e
        sat = min(max(out, self.lo), self.hi)
        if out == sat or (out > self.hi and e < 0) or (out < self.lo and e > 0):
            self.I += self.kc / self.ti * e * dt
        self.u = min(max(self.I + self.kc * e, self.lo), self.hi)
        return self.u


class WaterLoop:
    """T-3501 de-oiled water tank, WLS / filters / WAC (lumped lag), T-4501 BFW tank, make-up on the BFW tank level."""

    def __init__(self):
        wb = param  # shorthand
        self.PW0 = wb("pw_returned", 14281.0, "m3/d", "OUT_Water_Balance: produced water returned (CPF S09)", "stated")
        self.MU0 = wb("makeup", 1782.0, "m3/d", "OUT_Water_Balance: make-up saline groundwater (CPF S11)", "stated")
        self.BDR0 = wb("blowdown_recycle", 1379.0, "m3/d", "OUT_Water_Balance: blowdown recycled to T-3501 (STEAM S12)", "stated")
        self.LPC0 = wb("lp_condensate", 1272.0, "m3/d", "OUT_Water_Balance: LP flash condensate to T-4501 (STEAM S17C)", "stated")
        self.BFW0 = wb("bfw", 18337.0, "m3/d", "OUT_Water_Balance: BFW to OTSGs (STEAM S13)", "stated")
        self.loss_frac = wb("wls_loss_fraction", 0.005 + 0.015, "-", "INP_Rules R-SLUDGE 0.5 % + R-REGEN 1.5 % of WLS feed", "stated")
        feed0 = self.PW0 + self.BDR0 + self.MU0
        self.other_loss = wb("other_losses", feed0 * (1 - self.loss_frac) + self.LPC0 - self.BFW0, "m3/d",
                             "closes the design balance (workbook closure line: 33 m3/d, water in oil, vents, skim)", "derived")
        self.H3501 = wb("holdup_T3501", 2600.0, "m3 per 100 %", "INP_Inventory LIC-3501", "stated")
        self.H4501 = wb("holdup_T4501", 3500.0, "m3 per 100 %", "INP_Inventory LIC-4501", "stated")
        lam3501 = wb("lambda_LIC3501", 120.0, "min", "INP_Inventory LIC-3501", "stated")
        lam4501 = wb("lambda_LIC4501", 180.0, "min", "INP_Inventory LIC-4501", "stated")
        self.tau_deoil = wb("tau_deoil", 3600.0, "s", "skim tanks, IGF and ORF lumped as one lag (skim tanks are on operator level control)", "assumed")
        self.tau_wls = wb("tau_wls", 800.0 / ((feed0) / 24.0) * 3600.0, "s", "WLS clearwell T-4207 800 m3 / WLS feed", "derived")
        self.L3501, self.L4501 = 50.0, 60.0                         # % (LIC-4501 normal 60)
        F3502 = self.PW0 + self.BDR0
        # integrating level loops, lambda rule: Kc = 2/(K lam), Ti = 2 lam; K = 100 / holdup  (% per s per m3/s)
        # in m3/d per %: Kc = 2 / (K lam) with K = 100 / holdup (% per m3), lam in s, times 86400 s/d
        self.lic3501 = PI(2 * self.H3501 / 100.0 / (lam3501 * 60) * 86400, 2 * lam3501 * 60, F3502, 0.0, 2 * F3502)
        self.lic4501 = PI(2 * self.H4501 / 100.0 / (lam4501 * 60) * 86400, 2 * lam4501 * 60, self.MU0, 0.0, 3 * self.MU0)
        self.pw = self.PW0
        self.wls_out = feed0 * (1 - self.loss_frac)
        self.F3502, self.MU = F3502, self.MU0
        self.out = {}
        self.step(0.0, self.PW0, self.BDR0, self.LPC0, self.BFW0)             # fills the outputs at the design point

    def step(self, dt, pw_in, bdr, lpc, bfw):
        """pw_in, bdr, lpc, bfw in m3/d."""
        self.pw += (pw_in - self.pw) * dt / self.tau_deoil
        self.F3502 = self.lic3501(self.L3501 - 50.0, dt)                       # level up -> more to WLS
        self.MU = self.lic4501(60.0 - self.L4501, dt)                          # level down -> more make-up
        feed = self.F3502 + self.MU
        self.wls_out += (feed * (1 - self.loss_frac) - self.wls_out) * dt / self.tau_wls
        self.L3501 += (self.pw + bdr - self.F3502) / 86400.0 * dt / self.H3501 * 100.0
        self.L4501 += (self.wls_out + lpc - bfw - self.other_loss) / 86400.0 * dt / self.H4501 * 100.0
        self.out = {"T3501_lvl_pct": self.L3501, "T4501_lvl_pct": self.L4501, "pw_m3d": self.pw, "wls_feed_m3d": feed, "F3502_m3d": self.F3502,
                    "makeup_m3d": self.MU, "wls_out_m3d": self.wls_out, "bfw_m3d": bfw, "lpc_m3d": lpc, "bdr_m3d": bdr,
                    "regen_waste_m3d": feed * 0.015, "sludge_water_m3d": feed * 0.005}


class Field:
    """Pad 3 in well-pair detail, Pads 1, 2, 4, 5, 6 lumped; emulsion pipeline transport delay per pad."""

    def __init__(self, ou_seed=11):
        wb = master.wb()
        rows = [r for r in list(wb["INP_Wells"].iter_rows(values_only=True))[1:] if isinstance(r[1], int)]
        self.pad_ids = [1, 2, 3, 4, 5, 6]
        self.wells = [WellPair(r[0]) for r in rows if r[1] == 3]
        rho_b, rho_w, wc = 1000.0, 850.0, 0.74
        self.L0, self.B0 = {}, {}                                          # liquid kg/s, bitumen m3/d per pad
        for p in self.pad_ids:
            bit = sum(r[11] for r in rows if r[1] == p)
            self.B0[p] = bit
            self.L0[p] = (bit * rho_b + bit * wc / (1 - wc) * rho_w) / 86400.0
        param("lumped_pad_water_cut", wc, "-", "AI-1304 Pad 3 test separator normal, applied to every pad", "assumed")
        self.tau_res = param("tau_pad_response", 24 * 3600.0, "s", "lumped pad production follows its steam injection ratio with a one-day lag", "assumed")
        line_id = param("emulsion_line_id", 0.3366, "m", "NPS 14 Std, middle of the workbook's 'NPS 12 to 16' for PL-9201..9206", "assumed")
        line_L = param("emulsion_line_length", 3000.0, "m", "same 3 km as the steam lines (D-31)", "assumed")
        Vline = math.pi / 4 * line_id ** 2 * line_L
        self.delay = {}
        for p in self.pad_ids:
            q = self.L0[p] / 930.0                                          # m3/s at the mixture density
            self.delay[p] = Vline / q
        param("emulsion_transport_delay", float(np.mean(list(self.delay.values()))), "s", "line volume / design liquid flow, mean of six pads", "derived")
        self.dt_buf = 10.0
        self.buf = {p: deque([self.L0[p]] * max(1, int(self.delay[p] / self.dt_buf))) for p in self.pad_ids}
        self.buf_t = 0.0
        self.r = {p: 1.0 for p in self.pad_ids}                              # lumped pad production ratio
        self.L = dict(self.L0)                                               # produced at the pad, kg/s
        self.L_cpf = dict(self.L0)                                           # arriving at the CPF, kg/s
        self.ou = 0.0
        self.ou_sd = param("field_rate_ou_sd", 0.01, "-", "SCN-000 step 2: FI-2105 OU 0.01", "stated")
        self.ou_tau = param("field_rate_ou_tau", 720 * 60.0, "s", "SCN-000 step 2: 720 min", "stated")
        self.rng = np.random.default_rng(ou_seed)
        self.drift_on = False
        self.L03 = sum(w.m0 for w in self.wells)

    def step(self, dt, pad_steam_ratio):
        if self.drift_on:                                                    # Ornstein-Uhlenbeck, exact discretisation
            a = math.exp(-dt / self.ou_tau)
            self.ou = a * self.ou + self.ou_sd * math.sqrt(1 - a * a) * self.rng.standard_normal()
        for w in self.wells:
            w.supply = min(1.0, pad_steam_ratio[3])
            w.step(dt)
        for p in self.pad_ids:
            if p == 3:
                self.L[p] = sum(w.out["m_liq_kgs"] for w in self.wells) * (1 + self.ou)
            else:
                self.r[p] += (pad_steam_ratio[p] - self.r[p]) * dt / self.tau_res
                self.L[p] = self.L0[p] * self.r[p] * (1 + self.ou)
        self.buf_t += dt
        if self.buf_t >= self.dt_buf - 1e-9:
            self.buf_t = 0.0
            for p in self.pad_ids:
                self.buf[p].append(self.L[p])
                self.L_cpf[p] = self.buf[p].popleft()

    def bitumen_m3d(self):
        b = sum(w.out["bitumen_m3d"] for w in self.wells) * (1 + self.ou)
        return b + sum(self.B0[p] * self.r[p] * (1 + self.ou) for p in self.pad_ids if p != 3)


def scn000_ambient(t, mean=-24.0, amp=7.0):
    """SCN-000 step 1, TI-6001: January ambient, mean -24 C, daily swing +-7 C, minimum at 06:00. t in s from midnight."""
    return mean - amp * math.cos(2 * math.pi * (t - 6 * 3600.0) / 86400.0)


class CoupledPlant:
    def __init__(self, ambient=None, drift=False):
        PARAMS.clear()
        self.steam = SteamSim()
        self.field = Field()
        self.field.drift_on = drift
        self.oil = OilPlant()
        self.water = WaterLoop()
        self.glycol = Glycol()
        self.ambient = ambient                               # callable t -> C, or None (glycol keeps its own)
        self.t = 0.0
        m = self.steam.m
        self.pad_w0 = m.pad_w0
        self.Lcpf0 = sum(self.field.L0.values())
        self.Qf0 = self.oil.A.Q_f0
        self.oilwater0 = self.oil.A.out["water_out_m3h"] + self.oil.B.out["water_out_m3h"]
        self.dil0 = self.oil.A.Q_o + self.oil.B.Q_o
        self.wdisp0 = self.steam.meas["w_disp_kgs"]
        # close the water balance on the steam model's own design flows (they differ from the rounded workbook values by ~1 m3/d)
        mm0 = self.steam.meas
        bfw0 = sum(mm0[f"w_bfw{i}_kgs"] for i in range(1, 6)) * 86.4
        lpc0 = mm0["w_lp_kgs"] * 86.4
        wl = self.water
        wl.other_loss = (wl.PW0 + wl.BDR0 + wl.MU0) * (1 - wl.loss_frac) + lpc0 - bfw0
        PARAMS["other_losses"]["value"] = wl.other_loss
        self.rows = []

    def step(self, dt=1.0):
        st, mm = self.steam, self.steam.meas
        # steam -> field: delivered pad steam / design; Pad 3 demand = its injector set points
        ratio = {j + 1: mm[f"w_pad{j+1}_kgs"] / self.pad_w0[j] for j in range(N_PAD)}
        w3 = self.field.wells
        sp3 = sum(w.w_inj0 * w.inj_factor for w in w3) / sum(w.w_inj0 for w in w3)
        st.pad_sp[2] = sp3
        sup = dict(ratio)
        sup[3] = ratio[3] / max(sp3, 1e-6)                                  # fraction of the injector set points delivered
        self.field.step(dt, sup)
        # field -> oil: emulsion arriving at the CPF, split equally between trains
        Lc = sum(self.field.L_cpf.values())
        Qf = self.Qf0 * Lc / self.Lcpf0
        self.oil.A.set_feed(Qf)
        self.oil.B.set_feed(Qf)
        self.oil.step(dt)
        # oil -> water loop; steam section boundary flows
        ow = self.oil.A.out["water_out_m3h"] + self.oil.B.out["water_out_m3h"]
        pw_in = self.water.PW0 * ow / self.oilwater0
        bfw = sum(mm[f"w_bfw{i}_kgs"] for i in range(1, 6)) * 86.4
        lpc = mm["w_lp_kgs"] * 86.4
        bdr = min(self.water.BDR0, mm["w_disp_kgs"] * 86.4)
        self.water.step(dt, pw_in, bdr, lpc, bfw)
        # glycol loads follow dilbit and produced-water flows; ambient from SCN-000 if given
        self.glycol.load_f = [(self.oil.A.Q_o + self.oil.B.Q_o) / self.dil0, ow / self.oilwater0]
        if self.ambient is not None:
            self.glycol.Tamb = self.ambient(self.t)
        self.glycol.step(dt)
        st.step(dt)
        self.t += dt

    def kpis(self):
        mm, wl = self.steam.meas, self.water.out
        steam_cwe = mm["w_pad_total_th"] * 24.0                             # t/h -> m3/d CWE
        bit = self.field.bitumen_m3d()
        disp = max(mm["w_disp_kgs"] * 86.4 - wl["bdr_m3d"], 0.0) + wl["regen_waste_m3d"]
        water_in = wl["pw_m3d"] + wl["makeup_m3d"]
        return {"bitumen_bbld": bit * 6.2898, "steam_cwe_m3d": steam_cwe, "SOR": steam_cwe / bit,
                "pw_recycle_frac": 1 - disp / water_in, "makeup_per_steam": wl["makeup_m3d"] / steam_cwe}

    def record(self):
        r = {"t_s": self.t}
        r.update(self.steam.meas)
        st = self.steam
        for i in range(5):                                                  # same derived signals as SteamSim.record
            r[f"fuel{i+1}_Sm3h"] = st.fuel[i]
            r[f"flame{i+1}"] = 1.0 if (st.state[i] in ("RUNNING", "FIRING") and st.fuel[i] > 1.0) else 0.0
            r[f"o2_{i+1}_pct"] = st.o2[i]
        r["bfw_demand"] = st.pic_hdr.u
        r["pad_factor"] = st.pad_factor
        r.update({f"oil_{k}": v for k, v in self.oil.out.items()})
        r.update({f"water_{k}": v for k, v in self.water.out.items()})
        r.update({f"gly_{k}": v for k, v in self.glycol.out.items()})
        r["w_bfw_total_th"] = sum(self.steam.meas[f"w_bfw{i}_kgs"] for i in range(1, 6)) * 3.6
        for k, w in enumerate(self.field.wells):                             # WP-1301 .. WP-1309 (INP_Wells order)
            r.update({f"wp130{k+1}_{n}": v for n, v in w.out.items()})
            r[f"wp130{k+1}_esp_sp_Hz"] = w.N_sp
        r.update({f"field_L{p}_kgs": v for p, v in self.field.L.items()})
        r["field_L_cpf_kgs"] = sum(self.field.L_cpf.values())
        r.update(self.kpis())
        self.rows.append(r)

    def run(self, t_end, events=(), every=60.0, dt=1.0):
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
        return pd.DataFrame(self.rows)
