"""Phase 6: the pressure-flow dynamic solver.

Use from Python (see pf/tests.py):  sim = Sim(); sim.run(600, events)
Fixed-step Implicit Euler with Newton iteration. CasADi gives exact Jacobians through the surrogate networks.

Unknowns at every step
  junction (small line volume):  pressure, temperature
  vessel:  pressure, temperature, gas mass, condensate mass, water mass, added-nitrogen mass (in the gas)
Equations
  junction:  mass balance, energy balance (with the line volume's hold-up)
  vessel:    gas, condensate, water and nitrogen balances, energy balance, volume balance (the phases fill the vessel)
Flows are not unknowns: every resistance flow is an explicit, smooth function of the pressures on both sides.

Between steps (sampled, like a control system): controllers, the pump's on/off switch, compositions carried by flows.

Vessel model (owner decision 3.2): feed is flashed at vessel pressure and temperature and split into gas,
condensate and water inventories, which then stay separate and share one temperature. Held gas properties come
from the 'gas' surrogate (separator gas plus added nitrogen); held liquid properties from the feed fluid's surrogate.
"""
import json
import time
from pathlib import Path

import casadi as ca
import numpy as np

from pf.data_gap import size_valves
from pf.network import DYNAMIC, ROOT, _clean, load as load_network
from pf.surrogate import MODELS, SCALE, casadi_function, nominal

C = 273.15
MW = {"n2": 28.0134, "process": 23.45, "gas": 22.88, "slug": 100.2}   # kg/kmol, from the flowsheet streams
MW_WATER = 18.015                                                      # kg/kmol
JUNCTION_VOLUME_M3 = {"MIX-TRUNK": 1.0}                                   # numerical line volume, estimate
JUNCTION_VOLUME_DEFAULT_M3 = 0.1
DESIGN_AMBIENT_C = -8.0    # register INP_Design_Basis: design_ambient_C
N2_PURITY = 0.999          # nitrogen supply purity (vaporiser / membrane), estimate
DP_SMOOTH = 200.0          # Pa: below this pressure difference the valve law is smoothed
FLOW_SMOOTH = 1e-4         # kg/s: smoothing width for the direction of flow
FEED_HOLD_KG = 1.0         # kg: mixing hold-up for vessel feed composition and pad liquid share (numerical, see carry)
OUT = ROOT / "out"


JUMPER_CP = 2.6   # kJ/kg/K, register INP_Design_Basis wellstream_cp (jumper heat loss, D-20)


def pos(x, e):
    # smooth positive part for upwinding: exactly 0 at no flow (the sqrt form gave e/2 there, a phantom
    # enthalpy flow through shut valves that held a dead-leg junction 9 K below ambient), and
    # pos(x) - pos(-x) = x exactly, so mass and energy stay conserved
    return x * sig(x, e)


def sig(x, w):
    return 0.5 * (1 + ca.tanh(x / w))


def smin(a, b, e):
    return 0.5 * (a + b - ca.sqrt((a - b) ** 2 + e * e))


def smax(a, b, e):
    return 0.5 * (a + b + ca.sqrt((a - b) ** 2 + e * e))


def mass_frac_n2(z):
    """Mole fraction of added nitrogen -> mass fraction (rest taken as process fluid)."""
    return z * MW["n2"] / (z * MW["n2"] + (1 - z) * MW["process"])


def z_of_mass_frac_n2(w):
    """Inverse of mass_frac_n2: added-nitrogen mass fraction -> mole fraction (process-fluid basis)."""
    return (w / MW["n2"]) / (w / MW["n2"] + (1 - w) / MW["process"])


def w_of_y(y):
    """Added-nitrogen mole fraction in separator gas -> mass fraction."""
    return y * MW["n2"] / (y * MW["n2"] + (1 - y) * MW["gas"])


class Props:
    """Surrogate networks as CasADi SX functions."""

    def __init__(self):
        self.models, self.fn = {}, {}
        for fluid in ("well", "slugcatcher", "gas"):
            model = json.loads((MODELS / f"surrogate_{fluid}.json").read_text())
            self.models[fluid] = model
            self.fn[fluid] = casadi_function(model).expand()

    def __call__(self, fluid, P_Pa, T_K, **z):
        args = []
        for name in self.models[fluid]["inputs"]:
            args.append(P_Pa * 1e-5 if name == "P_Pa" else T_K if name == "T_K" else z.get(name, nominal(name)) * SCALE[name])
        out = self.fn[fluid](ca.vertcat(*args))
        return dict(zip(self.fn[fluid].name_out(), out))


class Params:
    """Named numeric inputs of one step, packed into one CasADi parameter vector."""

    def __init__(self):
        self.names, self.syms = [], []

    def __call__(self, name):
        self.names.append(name)
        self.syms.append(ca.SX.sym(name))
        return self.syms[-1]

    def vector(self, values):
        return np.array([values[n] for n in self.names], float)


class Plant:
    """Builds the equations once from the network, the sizing and the surrogate."""

    def __init__(self, dt=1.0):
        self.dt = dt
        self.model, self.g, _ = load_network()
        self.dyn = json.loads(DYNAMIC.read_text(encoding="utf-8"))
        self.valves = size_valves(self.model, self.g, self.dyn)
        self.x_t = self.dyn["valve_equation"]["xT"]
        self.props = Props()
        g = self.g
        self.junctions = sorted(n for n, d in g.nodes(data=True) if d["kind"] == "junction")
        self.vessels = sorted(n for n, d in g.nodes(data=True) if d["kind"] == "holdup")
        self.p_bounds = sorted(n for n, d in g.nodes(data=True) if d.get("spec") == "pressure")
        self.edges = [(u, v, k, d) for u, v, k, d in g.edges(keys=True, data=True)]
        self.vessel_data = _clean(self.dyn["vessels"])
        self.fluid = {v: ("slugcatcher" if v == "V-153" else "well") for v in self.vessels}
        units = self.model["units"]
        self.phase_of = {}                      # (vessel, edge tag) -> phase leaving the vessel through that edge
        for u, v, k, d in self.edges:
            if u in self.vessels:
                outs = units[u]["out"]
                s = d.get("inlet_stream")
                if d.get("turnaround"):            # blowdown valve: vessel gas, before any heater
                    self.phase_of[(u, k)] = "gas"
                else:
                    self.phase_of[(u, k)] = ("gas", "cond", "water")[outs.index(s)] if s in outs else "gas_heated"
        self._layout()
        self._build()

    # ---- unknowns -------------------------------------------------------------------------------
    def _layout(self):
        self.index, names = {}, []
        for j in self.junctions:
            for q in ("P", "T"):
                self.index[(j, q)] = len(names)
                names.append(f"{j}.{q}")
        for v in self.vessels:
            for q in ("P", "T", "Mg", "Mc", "Mw", "Mn2"):
                self.index[(v, q)] = len(names)
                names.append(f"{v}.{q}")
        self.state_names = names

    # ---- equations ------------------------------------------------------------------------------
    def _build(self):
        x = ca.SX.sym("x", len(self.state_names))
        par = Params()
        X = lambda n, q: x[self.index[(n, q)]]
        props, dt = self.props, self.dt
        T_amb = par("T_amb")
        # D-19: insulated, heat-traced vessels and piping lose heat toward max(ambient, tracing maintain temperature)
        T_sink = ca.fmax(T_amb, par("T_maint"))

        # node properties
        node = {}
        pad_mixes = {f"MIX-{w}" for w in ("W07", "W11", "W14")}
        for j in self.junctions:
            P, T = X(j, "P") * 1e5, X(j, "T")
            zw, zn = par(f"{j}.zw"), par(f"{j}.zn2")
            pr = props("well", P, T, z_water=zw, z_n2=zn)
            if j not in pad_mixes:
                # line contents: well fluid, or gas-type fluid (vessel gas, fuel gas, purge gas), mixed by mass
                # fraction zgas (carried between steps). Ideal mixing of the two: volumes and enthalpies add.
                zg = par(f"{j}.zgas")
                gq = props("gas", P, T, z_n2=zn)
                rho = 1.0 / (zg / gq["mix_rho"] + (1 - zg) / pr["mix_rho"])
                node[j] = {"P": P, "T": T, "rho": rho, "h": zg * gq["mix_h"] + (1 - zg) * pr["mix_h"], "zn2": zn}
                continue
            if j in pad_mixes:
                # While V-104 is holding liquid, the pad sees mostly lean separator gas — not recombined
                # well fluid. pad_liq_frac (carried from the previous step) is the liquid share of the
                # ADD-* inflows; once liquid also reaches the mixer, recombination ≈ well feed again.
                g = props("gas", P, T, z_n2=zn)
                liq = par(f"{j}.pad_liq_frac")
                use_well = sig(liq - 0.01, 0.005)
                rho = use_well * pr["mix_rho"] + (1 - use_well) * g["gas_rho"]
                h = use_well * pr["mix_h"] + (1 - use_well) * g["gas_h"]
                node[j] = {"P": P, "T": T, "rho": rho, "h": h, "zn2": zn}
        for b in self.p_bounds:
            node[b] = {"P": par(f"{b}.P"), "rho": par(f"{b}.rho"), "h": par(f"{b}.h"), "zn2": par(f"{b}.zn2"),
                       "T": par(f"{b}.T")}
        for v in self.vessels:
            P, T = X(v, "P") * 1e5, X(v, "T")
            Mg, Mc, Mw, Mn = X(v, "Mg"), X(v, "Mc"), X(v, "Mw"), X(v, "Mn2")
            zw, zs, zn, zgf = par(f"{v}.zw"), par(f"{v}.zslug"), par(f"{v}.zn2_feed"), par(f"{v}.zgas_feed")
            fl = self.fluid[v]
            extra = {"z_slug": zs} if fl == "slugcatcher" else {}
            split = props(fl, P, T, z_water=zw, z_n2=zn, **extra)
            liq = props(fl, P, T, z_water=zw, z_n2=0.0, **extra)
            w_n2 = Mn / (Mg + 1e-6)
            y_n2 = (w_n2 / MW["n2"]) / (w_n2 / MW["n2"] + (1 - w_n2) / MW["gas"])
            gas = props("gas", P, T, z_n2=y_n2)
            vd = self.vessel_data[v]
            info = {"P": P, "T": T, "Mg": Mg, "Mc": Mc, "Mw": Mw, "Mn2": Mn, "w_n2": w_n2, "y_n2": y_n2,
                    # feed split: gas-type feed (fuel or purge gas, back-fed vessel gas) is all gas
                    "xg": zgf + (1 - zgf) * split["gas_mass"], "xc": (1 - zgf) * split["cond_mass"],
                    "xw": (1 - zgf) * split["water_mass"],
                    "rho_g": gas["gas_rho"], "h_g": gas["gas_h"], "rho_c": liq["cond_rho"], "h_c": liq["cond_h"],
                    "rho_w": liq["water_rho"], "h_w": liq["water_h"], "V": vd["total_volume_m3"]}
            info["Vc"], info["Vw"] = Mc / info["rho_c"], Mw / info["rho_w"]
            # liquid can only leave while there is some: flow fades out over the last 0.3 % of the level span and is
            # below 1e-5 of full flow at an empty vessel
            info["phi_c"] = sig(info["Vc"] - 0.003 * vd["condensate_span_m3"], 0.0005 * vd["condensate_span_m3"])
            info["phi_w"] = sig(info["Vw"] - 0.003 * vd["water_span_m3"], 0.0005 * vd["water_span_m3"])
            if v == "V-153":
                T_e = smax(T, par("E-154.Tsp"), 0.1)       # E-154 heats the gas before OUT-VLV (it cannot cool)
                hot = props("gas", P, T_e, z_n2=y_n2)
                info["rho_g_heated"] = hot["gas_rho"]
            else:
                h_well = props("well", P, par(f"{v}.Tsp"), z_water=zw, z_n2=zn)["mix_h"]
                info["h_sp"] = zgf * props("gas", P, par(f"{v}.Tsp"), z_n2=zn)["mix_h"] + (1 - zgf) * h_well
            node[v] = info

        def leaving(n, tag, forward):
            """(rho for the valve law, h carried) of fluid leaving node n into edge tag."""
            d = node[n]
            if n in self.vessels:
                ph = self.phase_of.get((n, tag), "gas") if forward else "gas"
                if ph == "cond":
                    return d["rho_c"], d["h_c"]
                if ph == "water":
                    return d["rho_w"], d["h_w"]
                if ph == "gas_heated":
                    return d["rho_g_heated"], d["h_g"]
                return d["rho_g"], d["h_g"]
            return d["rho"], d["h"]

        flows, res = {}, []
        inflow = {n: [] for n in self.junctions + self.vessels}     # (signed flow into n, h from other side, w_n2 from other side, tag)
        for u, v, tag, d in self.edges:
            if d["kind"] == "valve":
                Pu, Pv = node[u]["P"], node[v]["P"]
                rho_u, h_u = leaving(u, tag, True)
                rho_v, h_v = leaving(v, tag, False)
                dp = Pu - Pv
                s = sig(dp, DP_SMOOTH)
                rho = s * rho_u + (1 - s) * rho_v
                p_up = s * Pu + (1 - s) * Pv
                a = ca.sqrt(dp * dp + DP_SMOOTH ** 2)
                dpc = self.x_t * p_up
                dd = smin(a, dpc, DP_SMOOTH)
                y = 1 - dd / (3 * dpc)
                opening = par(f"{tag}.open") / 100.0
                f = self.valves[tag]["C_full_m2"] * opening * y * ca.sqrt(rho * dd) * dp / a
                ph = self.phase_of.get((u, tag)) if u in self.vessels else None
                if ph in ("cond", "water"):            # a liquid outlet passes nothing forward once its phase is gone
                    phi = node[u]["phi_c" if ph == "cond" else "phi_w"]
                    f = f * (s * phi + (1 - s))
            elif tag in ("SRC-FIELD", "SRC-SLUG"):
                f = par(f"{tag}.m")
                h_u = par(f"{tag}.h")
            elif tag == "P-155A":
                f = par("P-155A.on") * self.dyn["fixed_flows"]["P-155A"]["capacity_m3_h"] / 3600 * node[u]["rho_c"] * node[u]["phi_c"]
                h_u = node[u]["h_c"]
            elif tag == "LCV-15303":
                f = par("LCV-15303.open") / 100 * self.dyn["fixed_flows"]["LCV-15303"]["capacity_m3_h"] / 3600 * node[u]["rho_w"] * node[u]["phi_w"]
                h_u = node[u]["h_w"]
            else:
                raise ValueError(tag)
            flows[tag] = f
            wn_u = (mass_frac_n2(node[u]["zn2"]) if (u in self.junctions or u in self.p_bounds)
                    else (node[u]["w_n2"] if u in self.vessels else 0.0))
            if v in inflow:
                inflow[v].append((f, h_u, wn_u, tag))
            if u in inflow and d["kind"] == "valve":
                wn_v = (mass_frac_n2(node[v]["zn2"]) if (v in self.junctions or v in self.p_bounds)
                        else (node[v]["w_n2"] if v in self.vessels else 0.0))
                inflow[u].append((-f, h_v, wn_v, tag))
            elif u in inflow:
                inflow[u].append((-f, h_u, 0.0, tag))

        # what crosses the plant boundary, for the conservation test
        bounds = {n for n, d in self.g.nodes(data=True) if d["kind"] == "boundary"}
        at_boundary = {tag for u, v, tag, d in self.edges if u in bounds or v in bounds}
        b_m = b_E = heat = 0

        # junction balances
        hold = {}
        walls = self.dyn["walls"]
        c_st = walls["c_steel_kJ_kgK"]
        for j in self.junctions:
            Vj = JUNCTION_VOLUME_M3.get(j, JUNCTION_VOLUME_DEFAULT_M3)
            dj = node[j]
            mass = Vj * dj["rho"]
            # fluid energy plus the pipe wall, lumped at the fluid temperature
            energy = Vj * (dj["rho"] * dj["h"] - dj["P"] / 1e3) + Vj * walls["junction_kg_per_m3"] * c_st * (dj["T"] - C)
            q_j = Vj * walls["junction_UA_kW_K_per_m3"] * (T_sink - dj["T"])
            heat = heat + q_j
            hold[j] = (mass, energy)
            m_in = sum(fi for fi, *_ in inflow[j])
            e_in = sum(pos(fi, FLOW_SMOOTH) * hi - pos(-fi, FLOW_SMOOTH) * dj["h"] for fi, hi, _, _ in inflow[j])
            for fi, hi, _, tag in inflow[j]:
                if tag in at_boundary:
                    b_m = b_m + fi
                    b_E = b_E + pos(fi, FLOW_SMOOTH) * hi - pos(-fi, FLOW_SMOOTH) * dj["h"]
            res += [(mass - par(f"{j}.mass_old")) / dt - m_in,
                    (energy - par(f"{j}.E_old")) / dt - e_in - q_j]

        # vessel balances
        duties = {}
        for v in self.vessels:
            dv = node[v]
            gin = cin = win = nin = ein = 0
            gout = cout = wout = eout = 0
            for fi, hi, wn, tag in inflow[v]:
                fin, fout = pos(fi, FLOW_SMOOTH), pos(-fi, FLOW_SMOOTH)
                gin, cin, win = gin + fin * dv["xg"], cin + fin * dv["xc"], win + fin * dv["xw"]
                nin = nin + fin * wn
                e_feed = fin * hi
                ph = self.phase_of.get((v, tag), "gas")      # an edge entering v carries gas back out if its flow reverses
                h_out = dv["h_c"] if ph == "cond" else dv["h_w"] if ph == "water" else dv["h_g"]
                if tag in at_boundary:
                    b_m = b_m + fi
                    b_E = b_E + e_feed - fout * h_out
                if tag.startswith("PCV-"):                       # jumper heat loss, then the line heater (TIC, burner limit)
                    jn = tag.replace("PCV-", "S-") + "-CHK"
                    # D-20: exchanger effectiveness form. The loss can never exceed what the flowing fluid gives up
                    # cooling to ambient (fin cp dT); the old fin/(fin+1e-3) fade charged a shut-in trickle the full UA dT
                    # and chilled V-104 W14 (jumper UA 2.5 kW/K) to -70 C at no flow.
                    mcp = ca.fmax(fin * JUMPER_CP, 1e-9)        # pos() dips slightly below 0 on reverse flow: exp would overflow
                    q_loss = mcp * (node[jn]["T"] - T_amb) * (1 - ca.exp(-par(f"{v}.UA_jmp") / mcp))
                    want = fin * dv["h_sp"] - (e_feed - q_loss)
                    # D-20: pos() is exactly 0 at no demand; smax(0, ., 0.1) left a phantom 0.05 kW heater at zero flow,
                    # a third of an insulated V-104's heat loss (UA 0.01 kW/K), which slowed shut-in cooling by ~45 %
                    duty = pos(smin(want, par(f"{v}.Qmax"), 0.1), 0.01)
                    duties[v] = duty
                    e_feed = e_feed - q_loss + duty
                    heat = heat + duty - q_loss
                ein = ein + e_feed
                if ph == "cond":
                    cout, eout = cout + fout, eout + fout * dv["h_c"]
                elif ph == "water":
                    wout, eout = wout + fout, eout + fout * dv["h_w"]
                else:
                    gout, eout = gout + fout, eout + fout * dv["h_g"]
            # Fuel-gas regulator: full draw above ~3.2 bar, essentially off below ~2.8 bar.
            # Width 0.1 bar (was 0.5 bar): the soft 0.5 bar fade kept bleeding inventory for many hours
            # and drove isolation end pressure to ~1.2 bar (L5).
            draw = par(f"{v}.gas_draw") * sig(dv["P"] - 3e5, 0.1e5)
            gout, eout = gout + draw, eout + draw * dv["h_g"]
            U = (dv["Mg"] * dv["h_g"] + dv["Mc"] * dv["h_c"] + dv["Mw"] * dv["h_w"] - dv["P"] / 1e3 * dv["V"]
                 + walls[v]["mass_kg"] * c_st * (dv["T"] - C))                     # vessel wall, lumped at the fluid temperature
            hold[v] = (None, U)
            q_amb = par(f"{v}.UA") * (T_sink - dv["T"])
            b_m, b_E, heat = b_m - draw, b_E - draw * dv["h_g"], heat + q_amb
            res += [(dv["Mg"] - par(f"{v}.Mg_old")) / dt - gin + gout,
                    (dv["Mc"] - par(f"{v}.Mc_old")) / dt - cin + cout,
                    (dv["Mw"] - par(f"{v}.Mw_old")) / dt - win + wout,
                    (dv["Mn2"] - par(f"{v}.Mn2_old")) / dt - nin + gout * dv["w_n2"],
                    (U - par(f"{v}.U_old")) / dt - ein + eout - q_amb,
                    dv["Mg"] / dv["rho_g"] + dv["Vc"] + dv["Vw"] - dv["V"]]
        r = ca.vertcat(*res)
        p = ca.vertcat(*par.syms)
        self.par = par
        self.FJ = ca.Function("FJ", [x, p], [r, ca.jacobian(r, x)])
        report = {f"flow.{k}": f for k, f in flows.items()}
        report.update({"boundary.mass_in": b_m, "boundary.energy_in": b_E, "boundary.heat_in": heat})
        for v in self.vessels:
            dv = node[v]
            report[f"{v}.Vc"], report[f"{v}.Vw"] = dv["Vc"], dv["Vw"]
            report[f"{v}.rho_g"], report[f"{v}.y_n2"] = dv["rho_g"], dv["y_n2"]
            report[f"{v}.xg"], report[f"{v}.xc"], report[f"{v}.xw"] = dv["xg"], dv["xc"], dv["xw"]
            report[f"{v}.rho_c"], report[f"{v}.rho_w"] = dv["rho_c"], dv["rho_w"]
            if v in duties:
                report[f"{v}.duty_kW"] = duties[v]
        for n, (mass, energy) in hold.items():
            if mass is not None:
                report[f"{n}.mass_hold"] = mass
            report[f"{n}.E_hold"] = energy
        self.report_names = list(report)
        self.report = ca.Function("report", [x, p], [ca.vertcat(*report.values())])


class Sim:
    """Runs the plant: inputs, controllers, Newton steps, recording."""

    def __init__(self, dt=1.0, plant=None):
        self.plant = plant or Plant(dt)
        self.dt = self.plant.dt
        pl, dyn, m = self.plant, self.plant.dyn, self.plant.model
        s = m["streams"]
        self.t = 0.0
        self.inputs = {"T_amb": DESIGN_AMBIENT_C + C, "E-154.Tsp": m["units"]["E-154"]["outlet_T_K"]}
        self.inputs["T_maint"] = dyn["winterization"]["maintain_C"] + C
        # valve openings (controllers move some of them)
        for u, v, tag, d in pl.edges:
            if d["kind"] == "valve":
                self.inputs[f"{tag}.open"] = pl.valves[tag]["opening_pct"]
        self.inputs["SRC-FIELD.m"], self.inputs["SRC-SLUG.m"] = s["SRC-FIELD"]["mass_kg_s"], 0.0
        self.inputs["P-155A.on"] = 0.0
        fl = dyn["fixed_flows"]["LCV-15303"]
        self.inputs["LCV-15303.open"] = 100 * s["S-153W"]["mass_kg_s"] / s["S-153W"]["density_kg_m3"] * 3600 / fl["capacity_m3_h"]
        self.zw_source = {b: self._zw(s[b]) for b in ("SRC-W07", "SRC-W11", "SRC-W14", "SRC-FIELD")}
        self.zw_base = dict(self.zw_source)            # flowsheet water, the reference for pad_zw (D-16)
        for v in pl.vessels:
            self.inputs[f"{v}.UA"] = dyn["heat_loss"][v]["UA_kW_K"]
            self.inputs[f"{v}.gas_draw"] = 0.0
            if v != "V-153":
                well = v.split("-")[1]
                hp = dyn["line_heaters"][well]
                self.inputs[f"{v}.Tsp"], self.inputs[f"{v}.Qmax"] = hp["T_sp_K"], hp["Qmax_kW"]
                self.inputs[f"{v}.UA_jmp"] = hp["UA_jumper_kW_K"]
        self._boundaries = {}
        ta = _clean(dyn.get("turnaround", {}).get("boundaries"))
        for b in pl.p_bounds:
            if b in ta:
                self.set_boundary(b, ta[b]["P_kPa"] * 1e3, ta[b]["T_C"] + C, kind="n2" if b == "UTIL" else "gas")
            else:
                self.set_boundary(b, s[b]["P_Pa"], s[b]["T_K"])
        self.pump_auto = True          # False: P-155A.on is set by the procedure, not by the level switch
        self.inputs["SRC-FIELD.h"] = self.boundary_flash("field", s["SRC-FIELD"]["P_Pa"], s["SRC-FIELD"]["T_K"])["mix_h"]
        self.inputs["SRC-SLUG.h"] = self.boundary_flash("slug", s["SRC-SLUG"]["P_Pa"], s["SRC-SLUG"]["T_K"])["mix_h"]
        self.comp = {}
        self.controllers = self._controllers()
        self.x = self.initial_state()
        self.history, self.events, self.stats = [], [], {
            "steps": 0, "newton": 0, "wall_s": 0.0, "step_wall_s": 0.0, "failed": 0, "rejected": 0,
            "envelope_exits": 0, "zw_clipped": 0}
        self._clip_now = {}            # junction -> unclipped water fraction, for the step being solved
        self.record_every = 1          # keep every Nth step in history (limits and extremes are still checked every step)
        self.extremes = {}             # column -> (lowest, highest) over every step, for node pressures and temperatures
        self.watchers = []             # functions(sim, row) called at every step
        # "fail" aborts the step accounting; "log" only counts (scenarios). Never extrapolate silently.
        self.envelope_policy = "log"

    # ---- composition and boundaries --------------------------------------------------------------
    @staticmethod
    def _zw(stream):
        return stream["mole_fractions"].get("Water", 0.0)

    def _flasher(self):
        if not hasattr(self, "_fl"):
            from pf.doe import Flasher
            self._fl = Flasher()
        return self._fl

    def boundary_flash(self, kind, P, T, zw=None):
        """Properties at a boundary state from a real DWSIM flash (cached)."""
        key = (kind, round(P), round(T, 3), None if zw is None else round(zw, 6))
        if key not in self._boundaries:
            fl = self._flasher()
            if kind == "gas":
                z = fl.composition("gas", {})
            elif kind == "n2":
                # 99.9 % nitrogen (supply purity); DWSIM does not hold P and T when flashing a single component
                z = fl.composition("gas", {"z_n2": N2_PURITY})
            elif kind == "slug":
                z = fl.composition("slugcatcher", {"z_water": 0.0, "z_slug": 1.0})
            else:
                z = fl.composition("well", {"z_water": zw if zw is not None else self.zw_source["SRC-FIELD"]})
            self._boundaries[key] = fl.flash(z, P, T)
        return self._boundaries[key]

    def set_boundary(self, b, P, T, kind=None):
        """Fixed-pressure boundary state. kind: 'well' (well sources), 'gas' (separator / fuel gas), 'n2'."""
        kind = kind or ("gas" if b in ("S-200", "FLARE") else "well")
        r = self.boundary_flash(kind, P, T, self.zw_source[b] if kind == "well" else None)
        self.inputs.update({f"{b}.P": P, f"{b}.T": T, f"{b}.rho": r["mix_rho"], f"{b}.h": r["mix_h"],
                            f"{b}.zn2": N2_PURITY if kind == "n2" else 0.0, f"{b}.zgas": 0.0 if kind == "well" else 1.0})
        self._bkind = getattr(self, "_bkind", {})
        self._bkind[b] = kind

    def set_utility(self, kind, P_kPa, T_C=None):
        """The purge tie-in: kind 'n2' (nitrogen) or 'gas' (fuel gas, modelled as separator gas), at P_kPa."""
        T = (T_C + C) if T_C is not None else self.inputs["UTIL.T"]
        self.set_boundary("UTIL", P_kPa * 1e3, T, kind=kind)

    def node_zw(self, n):
        if n.startswith("S-W") or n.startswith("MIX-W") or n.startswith("V104-W"):
            return self.zw_source["SRC-W" + n.split("-W")[1][:2]]
        return self.comp.get((n, "zw"), self.zw_source["SRC-FIELD"])

    # ---- initial state ----------------------------------------------------------------------------
    def initial_state(self, nitrogen=None, fill=None):
        """Steady state from the flowsheet. Or every node filled with gas at one state, vessels empty of liquid:
        fill=(P_Pa, T_K, z_n2) with z_n2 the added-nitrogen mole fraction (1 = nitrogen blanket, 0 = fuel gas).
        nitrogen=(P_Pa, T_K) is the same as fill=(P_Pa, T_K, 1.0)."""
        if nitrogen and not fill:
            fill = (nitrogen[0], nitrogen[1], 1.0)
        zfill = fill[2] if fill else 0.0
        nitrogen = (fill[0], fill[1]) if fill else None
        pl, s = self.plant, self.plant.model["streams"]
        x = np.zeros(len(pl.state_names))
        T_node = {"MIX-TRUNK": s["S-TRUNK"]["T_K"], "V-153": s["S-153G"]["T_K"]}
        for w in ("W07", "W11", "W14"):
            T_node[f"S-{w}-CHK"], T_node[f"MIX-{w}"], T_node[f"V104-{w}"] = s[f"S-{w}-CHK"]["T_K"], s[f"S-{w}-PAD"]["T_K"], s[f"S-{w}-HOT"]["T_K"]
        for n in pl.junctions + pl.vessels:
            P, T = pl.g.nodes[n]["P_Pa"], T_node[n]
            if nitrogen:
                P, T = nitrogen
            x[pl.index[(n, "P")]], x[pl.index[(n, "T")]] = P / 1e5, T
            self.comp[(n, "zn2")] = zfill if nitrogen else 0.0
            self.comp[(n, "zgas")] = 1.0 if nitrogen else 0.0
            self.comp[(n, "zw")] = self.node_zw(n)
            self.comp[(n, "zslug")] = 0.0
            if n.startswith("MIX-W"):
                # Steady pad liquid share is ~5–8 % of mass; empty/N2 start uses lean gas only.
                self.comp[(n, "pad_liq_frac")] = 0.0 if nitrogen else 0.06
        # vessel inventories: levels at their setpoints (or empty), gas fills the rest
        props = self.plant.props
        for v in pl.vessels:
            vd = pl.vessel_data[v]
            P, T = x[pl.index[(v, "P")]] * 1e5, x[pl.index[(v, "T")]]
            fl = pl.fluid[v]
            extra = {"z_slug": 0.0} if fl == "slugcatcher" else {}
            liq = {k: float(val) for k, val in props(fl, P, T, z_water=self.node_zw(v), z_n2=0.0, **extra).items()}
            y = zfill if nitrogen else 0.0
            gas = {k: float(val) for k, val in props("gas", P, T, z_n2=y).items()}
            Vc = 0.0 if nitrogen else vd["condensate_span_m3"] * vd["condensate_level_pct"] / 100
            Vw = 0.0 if nitrogen else vd["water_span_m3"] * vd["water_level_pct"] / 100
            Mg = (vd["total_volume_m3"] - Vc - Vw) * gas["gas_rho"]
            x[pl.index[(v, "Mg")]] = Mg
            x[pl.index[(v, "Mc")]] = Vc * liq["cond_rho"]
            x[pl.index[(v, "Mw")]] = Vw * liq["water_rho"]
            x[pl.index[(v, "Mn2")]] = Mg * w_of_y(y) if nitrogen else 0.0
            self.comp[(v, "zgas")] = 1.0 if nitrogen else 0.0
        return x

    # ---- controllers ------------------------------------------------------------------------------
    def _controllers(self):
        dyn = self.plant.dyn
        c = _clean(dyn["controllers"])
        out = []
        for w in ("W07", "W11", "W14"):
            tag = "PIC-10201" if w == "W07" else f"PIC on PCV-{w}"
            k = c[tag]
            out.append({"tag": tag, "pv": ("P", f"S-{w}-CHK"), "mv": f"PCV-{w}.open", "sp": k["setpoint_kPa"] * 1e3,
                        "span": k["span_kPa"] * 1e3, "kc": k["gain"], "ti": k["integral_s"], "auto": True})
            v = f"V104-{w}"
            vd = self.plant.vessel_data[v]
            lk = c["V-104 level controllers"]
            out.append({"tag": f"LIC-10402 {w}", "pv": ("Lc", v), "mv": f"ADD-{w}-L.open", "sp": vd["condensate_level_pct"],
                        "span": 100.0, "kc": lk["gain"], "ti": lk["integral_s"], "auto": True})
            out.append({"tag": f"LIC-10403 {w}", "pv": ("Lw", v), "mv": f"ADD-{w}-W.open", "sp": vd["water_level_pct"],
                        "span": 100.0, "kc": lk["gain"], "ti": lk["integral_s"], "auto": True})
        k = c["PIC-15301"]
        out.append({"tag": "PIC-15301", "pv": ("P", "V-153"), "mv": "OUT-VLV.open", "sp": k["setpoint_kPa"] * 1e3,
                    "span": k["span_kPa"] * 1e3, "kc": k["gain"], "ti": k["integral_s"], "auto": True})
        k = c["LIC-15303"]
        out.append({"tag": "LIC-15303", "pv": ("Lw", "V-153"), "mv": "LCV-15303.open", "sp": k["setpoint_pct"],
                    "span": 100.0, "kc": k["gain"], "ti": k["integral_s"], "auto": True})
        for ctl in out:
            ctl["e_prev"] = None
        return out

    def measure(self, kind, n, rep):
        pl = self.plant
        if kind == "P":
            return self.x[pl.index[(n, "P")]] * 1e5
        vd = pl.vessel_data[n]
        if kind == "Lc":
            return 100 * rep[f"{n}.Vc"] / vd["condensate_span_m3"]
        return 100 * rep[f"{n}.Vw"] / vd["water_span_m3"]

    def control(self, rep):
        for ctl in self.controllers:
            pv = self.measure(*ctl["pv"], rep)
            ctl["pv_now"] = pv
            if not ctl["auto"]:
                ctl["e_prev"] = None
                continue
            e = 100 * (pv - ctl["sp"]) / ctl["span"]            # % of span; positive opens the valve
            if ctl["e_prev"] is None:
                ctl["e_prev"] = e
            out = self.inputs[ctl["mv"]] + ctl["kc"] * ((e - ctl["e_prev"]) + self.dt / ctl["ti"] * e)
            self.inputs[ctl["mv"]] = min(100.0, max(0.0, out))     # clamping the velocity form is the anti-windup
            ctl["e_prev"] = e
        if not self.pump_auto:
            return
        lc = self.measure("Lc", "V-153", rep)                       # P-155A: on at 38 %, off at 22 %
        pump = self.plant.dyn["fixed_flows"]["P-155A"]
        if lc >= pump["start_level_pct"]:
            self.inputs["P-155A.on"] = 1.0
        elif lc <= pump["stop_level_pct"]:
            self.inputs["P-155A.on"] = 0.0

    # ---- compositions carried by flows (between steps) --------------------------------------------
    def leaving_comp(self, other, tag, rep):
        """(added-N2 mole fraction, gas-type mass fraction) of what leaves node `other` through edge `tag`."""
        pl = self.plant
        if other in pl.junctions:
            zg = self.comp.get((other, "zgas"), 0.0)
            if other.startswith("MIX-W"):           # pad mixer: lean gas unless liquid is also arriving
                zg = 0.0 if self.comp.get((other, "pad_liq_frac"), 0.0) > 0.01 else 1.0
            return self.comp.get((other, "zn2"), 0.0), zg
        if other in pl.vessels:
            ph = pl.phase_of.get((other, tag), "gas")
            return (rep.get(f"{other}.y_n2", 0.0), 1.0) if ph in ("gas", "gas_heated") else (0.0, 0.0)
        if other in pl.p_bounds:
            return self.inputs[f"{other}.zn2"], self.inputs[f"{other}.zgas"]
        return 0.0, 0.0                                     # fixed-flow sources: process fluid

    def inflows(self, n, rep):
        """(kmol/s, other node, tag) for every flow entering node n this step."""
        for u, v, tag, d in self.plant.edges:
            f = rep[f"flow.{tag}"]
            if v == n and f > 0:
                yield f / MW["process"], u, tag
            elif u == n and f < 0 and d["kind"] == "valve":
                yield -f / MW["process"], v, tag

    def carry(self, rep):
        pl = self.plant
        n_eps = 1e-6
        new = {}
        for n in pl.junctions:
            num = numg = den = 0.0
            for kmol, other, tag in self.inflows(n, rep):
                z, zg = self.leaving_comp(other, tag, rep)
                # nitrogen mixed by mass, on the same basis the edges carry it (vessel gas: w_n2 on a gas basis)
                wn = w_of_y(z) if other in pl.vessels else mass_frac_n2(z)
                num, numg, den = num + kmol * wn, numg + kmol * zg, den + kmol
            # well-mixed hold-up: this step's inflow mixes into what the junction already holds
            hold = max(rep[f"{n}.mass_hold"], 0.0) / MW["process"] + n_eps
            w_new = (hold * mass_frac_n2(self.comp[(n, "zn2")]) + self.dt * num) / (hold + self.dt * den)
            new[n] = (z_of_mass_frac_n2(w_new),
                      (hold * self.comp.get((n, "zgas"), 0.0) + self.dt * numg) / (hold + self.dt * den))
        for n, (z, zg) in new.items():
            self.comp[(n, "zn2")], self.comp[(n, "zgas")] = z, zg
        # vessel feed: the mix of everything entering this step (kept while nothing enters)
        # Both are relaxed through a small mixing hold-up (FEED_HOLD_KG): a real feed sets them within seconds, while
        # the smoothed trickles of a shut-in train (1e-4 kg/s and less, either way) cannot flip them from one step to
        # the next. Recomputing them from each step's instantaneous inflow made a shut-in pad chatter (limit cycle).
        h_feed = FEED_HOLD_KG / MW["process"]
        for v in pl.vessels:
            num = numg = den = 0.0
            for kmol, other, tag in self.inflows(v, rep):
                z, zg = self.leaving_comp(other, tag, rep)
                num, numg, den = num + kmol * z, numg + kmol * zg, den + kmol
            self.comp[(v, "zn2")] = (h_feed * self.comp[(v, "zn2")] + self.dt * num) / (h_feed + self.dt * den)
            self.comp[(v, "zgas")] = (h_feed * self.comp.get((v, "zgas"), 0.0) + self.dt * numg) / (h_feed + self.dt * den)
        # water content at the trunk, and the V-153 feed (water, slug, nitrogen) by molar flow
        k_field = rep["flow.SRC-FIELD"] / MW["process"]
        pads = [(max(rep[f"flow.PADL-{w}"], 0) / MW["process"], self.pad_zw(f"MIX-{w}")) for w in ("W07", "W11", "W14")]
        tot = k_field + sum(k for k, _ in pads) + n_eps
        self.comp[("MIX-TRUNK", "zw")] = (k_field * self.zw_source["SRC-FIELD"] + sum(k * z for k, z in pads)) / tot
        k_trunk = max(rep["flow.PIG-VLV"], 0) / MW["process"]
        k_slug = rep["flow.SRC-SLUG"] / MW["slug"]
        if k_trunk + k_slug > n_eps:
            self.comp[("V-153", "zslug")] = k_slug / (k_trunk + k_slug)
            self.comp[("V-153", "zw")] = self.comp[("MIX-TRUNK", "zw")]
        for w in ("W07", "W11", "W14"):
            # Liquid share of pad-mixer inflow (drives well vs lean-gas properties at MIX-Wxx).
            fG = max(rep[f"flow.ADD-{w}-G"], 0.0)
            fL = max(rep[f"flow.ADD-{w}-L"], 0.0) + max(rep[f"flow.ADD-{w}-W"], 0.0)
            old = self.comp.get((f"MIX-{w}", "pad_liq_frac"), 0.05)
            self.comp[(f"MIX-{w}", "pad_liq_frac")] = (FEED_HOLD_KG * old + self.dt * fL) / (FEED_HOLD_KG + self.dt * (fG + fL))
            # water share of what actually reaches the pad (differs from the well's when V-104 holds water back)
            fW = max(rep[f"flow.ADD-{w}-W"], 0.0)
            old = self.comp.get((f"MIX-{w}", "pad_wf"), self.pad_wf_base(w))
            self.comp[(f"MIX-{w}", "pad_wf")] = (FEED_HOLD_KG * old + self.dt * fW) / (FEED_HOLD_KG + self.dt * (fG + fL))

    def pad_wf_base(self, w):
        """Water mass share of the V-104 outlets in the flowsheet steady state (water / (gas + condensate + water))."""
        s = self.plant.model["streams"]
        m = {q: s[f"S-{w}-T{q}"]["mass_kg_s"] for q in ("G", "L", "W")}
        return m["W"] / (m["G"] + m["L"] + m["W"])

    def pad_zw(self, j):
        """Water mole fraction for the pad mixer: the well's, scaled by the water that actually arrives against the
        flowsheet share. Without this the pad was given the well-test water (15 mol %) while LCV-10403 held most of it
        back in V-104, and the energy balance put the pad at up to 111 °C (scn112)."""
        w = j.split("-")[1]
        # D-16: pad_wf is already the water mass share actually reaching the pad, so convert it to a mole fraction
        # against the flowsheet base (base water mole fraction <-> base mass share fixes the molar mass of the rest).
        # Scaling the *current* well water by pad_wf/base double-counted a wetter well (scn112: raw 0.72).
        wf0, zw0 = self.pad_wf_base(w), self.zw_base[f"SRC-{w}"]
        mw_rest = (1 - wf0) / wf0 * MW_WATER * zw0 / (1 - zw0)
        wf = self.comp.get((j, "pad_wf"), wf0)
        raw = (wf / MW_WATER) / (wf / MW_WATER + (1 - wf) / mw_rest)
        lo, hi = self.zw_range()
        if not lo <= raw <= hi:
            # held to the sampled range (mechanism 4), but never silently: enforce_envelope counts it as a window exit
            self._clip_now[j] = raw
        return float(np.clip(raw, lo, hi))

    def T_sink_C(self):
        """Heat-loss sink for vessels and pad piping, °C: max(ambient, winterization maintain temperature) (D-19)."""
        return max(self.inputs["T_amb"], self.inputs["T_maint"]) - C

    def zw_range(self):
        """Sampled water range of the well surrogate (envelope z_water; 0..17 mol % since decision D-13)."""
        return tuple(self.plant.props.models["well"]["window"].get("z_water", (0.01, 0.17)))

    # ---- one step ---------------------------------------------------------------------------------
    def param_values(self, x_old, rep_old):
        pl, vals = self.plant, dict(self.inputs)
        for j in pl.junctions:
            vals[f"{j}.zw"] = (self.comp[("MIX-TRUNK", "zw")] if j.startswith("MIX-TRUNK")
                               else self.pad_zw(j) if j.startswith("MIX-W") else self.node_zw(j))
            vals[f"{j}.zn2"] = self.comp[(j, "zn2")]
            vals[f"{j}.zgas"] = self.comp.get((j, "zgas"), 0.0)
            vals[f"{j}.mass_old"], vals[f"{j}.E_old"] = rep_old[f"{j}.mass_hold"], rep_old[f"{j}.E_hold"]
            if j.startswith("MIX-W"):
                vals[f"{j}.pad_liq_frac"] = self.comp.get((j, "pad_liq_frac"), 0.05)
        for v in pl.vessels:
            vals[f"{v}.zw"] = self.node_zw(v) if v != "V-153" else self.comp[("V-153", "zw")]
            vals[f"{v}.zslug"] = self.comp[(v, "zslug")]
            vals[f"{v}.zn2_feed"] = self.comp[(v, "zn2")]
            vals[f"{v}.zgas_feed"] = self.comp.get((v, "zgas"), 0.0)
            for q in ("Mg", "Mc", "Mw", "Mn2"):
                vals[f"{v}.{q}_old"] = x_old[pl.index[(v, q)]]
            vals[f"{v}.U_old"] = rep_old[f"{v}.E_hold"]
        return pl.par.vector(vals)

    def evaluate(self, x, p):
        out = np.array(self.plant.report(x, p)).ravel()
        return dict(zip(self.plant.report_names, out))

    def step(self):
        pl = self.plant
        t_step = time.perf_counter()
        self._clip_now = {}
        # parameters for the report at the start of the step use the same holdups as 'old', which is harmless
        p0 = self.param_values(self.x, {k: 0.0 for k in pl.report_names})
        rep = self.evaluate(self.x, p0)
        self.control(rep)
        self.carry(rep)
        p = self.param_values(self.x, rep)
        x = self.x.copy()
        t0 = time.perf_counter()
        scale = np.array([1.0 if n.endswith((".P", ".T")) else 1.0 + abs(x[i]) for i, n in enumerate(pl.state_names)])
        ok, step_norm = False, float("inf")
        for it in range(40):
            r, J = pl.FJ(x, p)
            r, J = np.array(r).ravel(), np.array(J)
            try:
                dx = -np.linalg.solve(J, r)
            except np.linalg.LinAlgError:
                break
            lam = 1.0                              # keep pressures and temperatures physical
            for i, n in enumerate(pl.state_names):
                if n.endswith(".P") and x[i] + lam * dx[i] < 0.05:
                    lam = min(lam, 0.5 * (x[i] - 0.05) / -dx[i])
                if n.endswith(".T") and abs(dx[i]) * lam > 20:
                    lam = 20 / abs(dx[i])
                # gas and nitrogen masses stay positive (they set density); liquid masses are not limited here, because
                # an empty vessel sits at 0 and the outlet fade (phi) already keeps it there; damping would stall Newton
                if n.endswith(("Mg", "Mn2")) and x[i] + lam * dx[i] < -1e-3:
                    lam = min(lam, 0.9 * (x[i] + 1e-3) / -dx[i])
            x = x + lam * dx
            self.stats["newton"] += 1
            # test the full Newton step, not the damped one: a step cut to almost nothing by the limits above is a stall
            step_norm = float(np.max(np.abs(dx) / scale))
            if step_norm < 1e-8:
                ok = True
                break
        self.stats["wall_s"] += time.perf_counter() - t0
        self.stats["steps"] += 1
        if not ok:
            # An unconverged iterate is not a state, finite or not: keep the last converged one (paper, Section 7).
            # The step still counts as failed, so every scenario check "steps where Newton failed = 0" sees it.
            self.stats["failed"] += 1
            self.stats["rejected"] += 1
            self.events.append({"t": self.t, "event": "Newton did not converge; step rejected, previous state kept",
                                "residual": float(np.max(np.abs(r))), "last_scaled_step": step_norm,
                                "iterations": it + 1})
            x = self.x.copy()
        self.x = x
        self.t += self.dt
        rep = self.evaluate(self.x, p)
        self.enforce_envelope(rep)
        self.record(rep)
        self.stats["step_wall_s"] += time.perf_counter() - t_step
        return rep

    def enforce_envelope(self, rep):
        """Guard against silent surrogate extrapolation (review L6).

        CasADi owns the Newton graph, so a DWSIM fallback cannot sit inside FJ. Instead every
        converged state is checked against the sampled window stored on each surrogate model.
        Policy "fail" records a failed step; "log" only counts (default for long scenarios).
        """
        from pf.envelope import n2_max, t_min
        pl = self.plant
        for n in pl.junctions + pl.vessels:
            fluid = "slugcatcher" if n == "V-153" else "well"
            model = pl.props.models[fluid]
            w = model["window"]
            P = self.x[pl.index[(n, "P")]] * 1e5
            T = self.x[pl.index[(n, "T")]]
            zn = self.comp.get((n, "zn2"), 0.0) if n in pl.junctions else rep.get(f"{n}.y_n2", 0.0)
            outside = (P < w["P_min_Pa"] or P > w["P_max_Pa"]
                       or T > w["T_max_K"] or T < t_min(w, P)
                       or ("n2_full_below_Pa" in w and zn > n2_max(w, P) + 1e-3))
            if not outside and "z_water_cold" in w:     # free water below 0 degC (ice / hydrate): not trained on
                from pf.doe import water_max
                outside = self.node_zw(n) > float(water_max(w, T)) + 1e-3
            if not outside:
                continue
            self.stats["envelope_exits"] += 1
            key = (n, "outside surrogate window")
            active = getattr(self, "_env_active", set())
            if key not in active:
                # which layer of the v2 envelope was left (design limit event, or only the sampled window)
                beyond = ("above design pressure" if P > w["P_design_Pa"] else
                          "below design minimum temperature" if T < w["T_design_min_K"] else
                          "above design maximum temperature" if T > w["T_design_max_K"] else None)
                self.events.append({"t": self.t, "event": f"{n} outside surrogate window",
                                    "layer": f"design ({beyond})" if beyond else "sampled window",
                                    "P_kPa": round(P / 1e3, 1), "T_C": round(T - C, 1)})
                active.add(key)
                self._env_active = active
            if self.envelope_policy == "fail":
                self.stats["failed"] += 1
        # composition inputs clipped to the sampled water range this step (mechanism 4) are window exits too
        for j, raw in self._clip_now.items():
            self.stats["zw_clipped"] += 1
            lo, hi = self.zw_range()
            side = "zw_clipped_dry" if raw < lo else "zw_clipped_wet"
            self.stats[side] = self.stats.get(side, 0) + 1
            if raw > hi:
                self.stats["zw_raw_max"] = max(self.stats.get("zw_raw_max") or 0.0, float(raw))
            self.stats["envelope_exits"] += 1
            key = (j, "water fraction clipped")
            active = getattr(self, "_env_active", set())
            if key not in active:
                self.events.append({"t": self.t, "event": f"{j} water fraction {raw:.4f} clipped to {lo:.2f}-{hi:.2f}"})
                active.add(key)
                self._env_active = active
            if self.envelope_policy == "fail":
                self.stats["failed"] += 1

    # ---- recording and checks ---------------------------------------------------------------------
    def record(self, rep):
        pl = self.plant
        row = {"t": self.t}
        for n in pl.junctions + pl.vessels:
            row[f"{n}.P_kPa"] = self.x[pl.index[(n, "P")]] * 100
            row[f"{n}.T_C"] = self.x[pl.index[(n, "T")]] - C
            row[f"{n}.zn2"] = self.comp[(n, "zn2")]
            row[f"{n}.zgas"] = self.comp.get((n, "zgas"), 0.0)
            row[f"{n}.zw"] = self.node_zw(n) if n != "MIX-TRUNK" else self.comp[("MIX-TRUNK", "zw")]
        for v in pl.vessels:
            vd = pl.vessel_data[v]
            row[f"{v}.Lc_pct"] = 100 * rep[f"{v}.Vc"] / vd["condensate_span_m3"]
            row[f"{v}.Lw_pct"] = 100 * rep[f"{v}.Vw"] / vd["water_span_m3"]
            for q in ("Mg", "Mc", "Mw", "Mn2"):
                row[f"{v}.{q}"] = self.x[pl.index[(v, q)]]
            row[f"{v}.U"] = rep[f"{v}.E_hold"]
            for q in ("xg", "xc", "xw", "rho_g", "rho_c", "rho_w", "y_n2"):
                row[f"{v}.{q}"] = rep[f"{v}.{q}"]
            row[f"{v}.zn2_feed"] = self.comp[(v, "zn2")]
            row[f"{v}.zgas_feed"] = self.comp.get((v, "zgas"), 0.0)
            row[f"{v}.zw_feed"] = self.node_zw(v) if v != "V-153" else self.comp[("V-153", "zw")]
            row[f"{v}.zslug_feed"] = self.comp[(v, "zslug")]
            if f"{v}.duty_kW" in rep:
                row[f"{v}.duty_kW"] = rep[f"{v}.duty_kW"]
        for j in pl.junctions:
            row[f"{j}.mass"] = rep[f"{j}.mass_hold"]
            row[f"{j}.E"] = rep[f"{j}.E_hold"]
        for k, val in rep.items():
            if k.startswith(("flow.", "boundary.")):
                row[k] = val
        for k, val in self.inputs.items():
            if k.endswith((".open", ".on", ".m")):
                row[k] = val
        for ctl in self.controllers:                                 # setpoints and modes, for the historian export
            row[f"sp.{ctl['tag']}"] = ctl["sp"]
            row[f"auto.{ctl['tag']}"] = float(ctl["auto"])
        self.check_limits(row)
        for k, val in row.items():
            if k.endswith((".P_kPa", ".T_C")):
                lo, hi = self.extremes.get(k, (val, val))
                self.extremes[k] = (min(lo, val), max(hi, val))
        for w in self.watchers:
            w(self, row)
        if round(self.t / self.dt) % self.record_every == 0:
            self.history.append(row)

    def check_limits(self, row):
        """Design-limit events (register REF_Equipment) and states outside the sampled window."""
        lim = self.plant.dyn["design_limits"]
        atm = self.plant.dyn["startup"]["atmospheric_kPa"]
        for n in self.plant.junctions + self.plant.vessels:
            sec = lim["slugcatcher"] if n == "V-153" else lim["well_downstream_of_choke"]
            p_kPag, T = row[f"{n}.P_kPa"] - atm, row[f"{n}.T_C"]
            for broken, text in ((p_kPag > sec["P_MPag"] * 1e3, "above design pressure"),
                                 (T < sec["T_min_C"], "below design minimum temperature"),
                                 (T > sec["T_max_C"], "above design maximum temperature")):
                key = (n, text)
                active = getattr(self, "_active", set())
                if broken and key not in active:
                    self.events.append({"t": self.t, "event": f"{n} {text}", "P_kPag": round(p_kPag), "T_C": round(T, 1)})
                    active.add(key)
                elif not broken and key in active:
                    active.discard(key)
                self._active = active

    def fill(self, nodes, P, T, z_n2):
        """Fill nodes with gas at P and T: z_n2 = 1 nitrogen, 0 fuel gas (separator gas). Vessels lose their liquid."""
        pl, props = self.plant, self.plant.props
        for n in nodes:
            self.x[pl.index[(n, "P")]], self.x[pl.index[(n, "T")]] = P / 1e5, T
            self.comp[(n, "zn2")], self.comp[(n, "zgas")] = z_n2, 1.0
            if n in pl.vessels:
                rho = float(props("gas", P, T, z_n2=z_n2)["gas_rho"])
                Mg = pl.vessel_data[n]["total_volume_m3"] * rho
                for q, val in (("Mg", Mg), ("Mc", 0.0), ("Mw", 0.0), ("Mn2", Mg * w_of_y(z_n2))):
                    self.x[pl.index[(n, q)]] = val

    def save_state(self, path):
        """Everything needed to continue a run later (state, compositions, inputs, controller modes)."""
        ctl = [{k: c[k] for k in ("tag", "sp", "auto", "e_prev")} for c in self.controllers]
        data = {"t": self.t, "x": self.x.tolist(), "comp": [[k[0], k[1], v] for k, v in self.comp.items()],
                "inputs": self.inputs, "controllers": ctl, "pump_auto": self.pump_auto,
                "bkind": getattr(self, "_bkind", {})}
        Path(path).write_text(json.dumps(data, default=float))

    def load_state(self, path):
        data = json.loads(Path(path).read_text())
        self.t, self.x = data["t"], np.array(data["x"])
        self.comp = {(a, b): v for a, b, v in data["comp"]}
        self.inputs.update(data["inputs"])
        for c in data["controllers"]:
            self.controller(c["tag"]).update(sp=c["sp"], auto=c["auto"], e_prev=c["e_prev"])
        self.pump_auto = data["pump_auto"]
        self._bkind = data.get("bkind", {})
        self.t0 = self.t

    def controller(self, tag):
        return next(c for c in self.controllers if c["tag"] == tag)

    def run(self, duration, events=()):
        """events: list of (time_s, function(sim)) applied when the clock reaches that time."""
        todo = sorted(events, key=lambda e: e[0])
        end = self.t + duration
        while self.t < end - 1e-9:
            while todo and todo[0][0] <= self.t + 1e-9:
                todo.pop(0)[1](self)
            self.step()
        return self

    def frame(self):
        import pandas as pd
        return pd.DataFrame(self.history)
