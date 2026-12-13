"""SCN-102 to SCN-106 on the operator station (pf/exercise_live.py).

Each class takes its initiating event from the scripted scenario (pf/run_phase6.py, pf/run_historian.py) and leaves out
that scenario's operator hook: here the trainee does those actions, or does not. What belongs to the event itself and not
to the operator stays in tick(): the end of the fines (SCN-103), the fouling and the bed model (SCN-105), the weather
(SCN-106), the time a regeneration takes.

`note` says, on the page and in the debrief, where the model does not do what the workbook expects (findings F-7, F-10,
F-13) or has no consequence for an action. Those scenarios are for learning the controls, not for scoring.
"""
from pf import ic_normal as icn
from pf import run_scn102 as s102
from pf import run_scn103_104 as s34
from pf import run_scn105_106 as s56
from pf import scene3d
from pf.exercise_live import Refused, Spec, field, number
from pf.plant import scn000_ambient
from pf.water_utilities import WacBed


class Scn102(Spec):
    sid, title, event = "SCN-102", "Steam short circuit at well pair WP-1304", "Steam short circuit begins at WP-1304"
    note = "The model does not reach the TI-1354 H alarm the workbook expects (finding F-7)."
    W = "wp1304_"
    cols = (W + "subcool_C", W + "motor_temp_C", W + "wellhead_temp_C", W + "esp_speed_Hz", W + "esp_sp_Hz")
    ref_file = "phase6_scn102.csv"
    key = (("Subcool TDIC-1364", W + "subcool_C", "min", "°C"), ("Motor temperature TI-1354", W + "motor_temp_C", "max", "°C"),
           ("Wellhead temperature TT-1394", W + "wellhead_temp_C", "max", "°C"))

    def well(self, s):
        return s.p.field.wells[3]

    def start(self, s):
        self.well(s).start_short_circuit(s102.F_MAX, s102.RAMP_MIN)

    def tick(self, s):
        w = self.well(s)
        if w.tripped != s.sc.get("tripped", False):
            s.sc["tripped"] = w.tripped
            s.note("P-1304", "ESP tripped by SIF-1384 (wellhead temperature)" if w.tripped else "ESP running again")

    def charts(self, s):
        W = self.W
        return [dict(title="Subcool TDIC-1364, °C", col=W + "subcool_C", d=1, refs=self.refs(s, "TDIC-1364", "L")),
                dict(title="ESP motor temperature TI-1354, °C", col=W + "motor_temp_C", d=1, refs=self.refs(s, "TI-1354", "H")),
                dict(title="Wellhead temperature TT-1394, °C", col=W + "wellhead_temp_C", d=1, refs=self.refs(s, "TT-1394", "H", "HH")),
                dict(title="ESP speed SIC-1374, Hz", col=W + "esp_speed_Hz", d=1, sp=W + "esp_sp_Hz", refs=self.refs(s, "SIC-1374", "L"))]

    def tiles(self, s, row):
        w, W = self.well(s), self.W
        return [dict(name="Well pair WP-1304", state="ESP TRIPPED" if w.tripped else "RUNNING", note="",
                     buttons=[dict(label="Subcool control to auto", cmd="auto", args={}, off=bool(w.tdic_auto))],
                     rows=[["Subcool", f"{row[W + 'subcool_C']:.1f} °C"], ["ESP speed", f"{row[W + 'esp_speed_Hz']:.1f} Hz"],
                           ["ESP current", f"{row[W + 'esp_current_A']:.0f} A"], ["Motor temp.", f"{row[W + 'motor_temp_C']:.1f} °C"],
                           ["Wellhead temp.", f"{row[W + 'wellhead_temp_C']:.1f} °C"], ["Injection steam", f"{100 * w.inj_factor:.0f} %"],
                           ["Subcool control", "auto" if w.tdic_auto else "manual"]])]

    def forms(self, s, row):
        w = self.well(s)
        return [dict(id="esp", title="ESP speed SIC-1374 (takes subcool control to manual)", button="Set speed", off=bool(w.tripped),
                     status=f"Set point {w.N_sp:.1f} Hz, subcool control {'auto' if w.tdic_auto else 'manual'}", fields=[field("hz", "Speed", "Hz", 30, 60, 47)]),
                dict(id="steam", title="Injection steam to WP-1304", button="Apply", status=f"Now {100 * w.inj_factor:.0f} % of normal",
                     fields=[field("pct", "Target", "%", 0, 100, 100, 5)]),
                dict(id="esp_restart", title="ESP restart after a trip", button="Restart", off=not w.tripped, status="tripped" if w.tripped else "not tripped",
                     fields=[field("hz", "Speed", "Hz", 30, 50, 36)])]

    def scene(self, s, row):
        return scene3d.well_scene(self.well(s), row, s.alarm_list, self.W)

    def command(self, s, cmd, c):
        w = self.well(s)
        if cmd == "esp":
            if w.tripped:
                raise Refused("the ESP is tripped; restart it first")
            hz = number(c, "hz", 30, 60, "ESP speed, Hz,")
            w.esp_speed(hz)
            return s.did("P-1304", f"ESP speed set to {hz:g} Hz, subcool control in manual")
        if cmd == "steam":
            pct = number(c, "pct", 0, 100, "injection steam, %,")
            w.steam_factor(pct / 100)
            return s.did("INJ-1304", f"Injection steam to {pct:g} % of normal")
        if cmd == "esp_restart":
            if not w.tripped:
                raise Refused("the ESP is not tripped")
            hz = number(c, "hz", 30, 50, "restart speed, Hz,")
            w.esp_stop_restart(hz)
            return s.did("P-1304", f"ESP restarted at {hz:g} Hz")
        if cmd == "auto":
            if w.tdic_auto:
                raise Refused("subcool control is already in auto")
            if w.tripped:
                raise Refused("the ESP is tripped; restart it first")
            w.tdic_auto = True
            return s.did("PRD-1304", "Subcool control TDIC-1364 back to auto")
        return None


class Oil(Spec):
    """Shared by SCN-103 and SCN-104: the two treating trains and the LACT."""

    def scene(self, s, row):
        return scene3d.oil_scene(s.p.oil, row, s.alarm_list)

    def train_tile(self, s, row, t):
        tr = getattr(s.p.oil, t)
        return dict(name=f"Train {t}", state="IN SERVICE", note="", buttons=[],
                    rows=[["Interface level", f"{row[f'oil_lic_pct_{t}']:.1f} %"], ["FWKO water cut", f"{row[f'oil_wc_pct_{t}']:.1f} %"],
                          ["Treater BS&W", f"{row[f'oil_bsw_pct_{t}']:.2f} %"], ["Grid", f"{row[f'oil_grid_kV_{t}']:.1f} kV"],
                          ["Demulsifier", f"{100 * tr.dose:.0f} %"], ["Temperature", f"{tr.T:.0f} °C"]])

    def lact_tile(self, s, row, buttons=()):
        return dict(name="LACT", state="DIVERTED" if s.p.oil.diverted else "TO SALES", note="", buttons=list(buttons),
                    rows=[["BS&W AT-2603", f"{row['oil_lact_bsw_pct']:.2f} %"], ["Blend BS&W", f"{row['oil_bsw_mix_pct']:.2f} %"]])


class Scn103(Oil):
    sid, title, event = "SCN-103", "Interface upset in FWKO train A", "Fines arrive at train A"
    note = "The model does not reach the LIC-2202A H alarm the workbook expects, and raises AI-2308A H instead (finding F-10)."
    cols = ("oil_lic_pct_A", "oil_wc_pct_A", "oil_bsw_pct_A", "oil_lact_bsw_pct")
    ref_file = "phase6_scn103.csv"
    key = (("Interface level LIC-2202A", "oil_lic_pct_A", "max", "%"), ("FWKO water cut AI-2207A", "oil_wc_pct_A", "max", "%"),
           ("Treater BS&W AI-2308A", "oil_bsw_pct_A", "max", "%"))
    WASH_S = 2400                                        # the fines source ends this long after the upset shows (pf/run_phase6.py)

    def start(self, s):
        s.p.oil.A.set_fines(s34.FINES_103, s34.RAMP_103)
        s.sc.update(over=0, t_a=None, off=False)

    def tick(self, s):
        if s.t0 is None:
            return
        A, sc, t = s.p.oil.A, s.sc, s.p.t
        sc["over"] = sc["over"] + 1 if (A.out["lic_pct"] > 60 or A.out["wc_pct"] > 20) else 0
        if sc["t_a"] is None and (sc["over"] >= 5 or t - s.t0 >= 3600):   # the upset shows (about 60 min with no action), or an hour has passed
            sc["t_a"] = t
        if sc["t_a"] is not None and not sc["off"] and t - sc["t_a"] >= self.WASH_S:
            A.fines_rate, A.fines_target, sc["off"] = 0.0, 0.0, True
            s.note("V-2201A", "Fines source ends; the fines wash out over an hour")
        if sc["off"] and A.fines > 0:
            A.fines = max(0.0, A.fines - s34.FINES_103 / 3600.0)

    def charts(self, s):
        return [dict(title="FWKO A interface level LIC-2202A, %", col="oil_lic_pct_A", d=1, refs=self.refs(s, "LIC-2202A", "H")),
                dict(title="FWKO A oil water cut AI-2207A, %", col="oil_wc_pct_A", d=1, refs=self.refs(s, "AI-2207A", "H")),
                dict(title="Treater A BS&W AI-2308A, %", col="oil_bsw_pct_A", d=2, refs=self.refs(s, "AI-2308A", "H")),
                dict(title="LACT BS&W AT-2603, %", col="oil_lact_bsw_pct", d=2, refs=self.refs(s, "AT-2603", "H", "HH"))]

    def tiles(self, s, row):
        return [self.train_tile(s, row, "A"), self.train_tile(s, row, "B"), self.lact_tile(s, row)]

    def forms(self, s, row):
        A = s.p.oil.A
        return [dict(id="dose", title="Demulsifier dose, train A", button="Apply", status=f"Now {100 * A.dose:.0f} % of normal",
                     fields=[field("pct", "Dose", "% of normal", 50, 200, 100, 5)]),
                dict(id="temp", title="Treating temperature, train A", button="Apply", status=f"Now {A.T:.0f} °C",
                     fields=[field("degc", "Temperature", "°C", 120, 140, 130)])]

    def command(self, s, cmd, c):
        A = s.p.oil.A
        if cmd == "dose":
            pct = number(c, "pct", 50, 200, "dose, % of normal,")
            A.dose = pct / 100
            return s.did("V-2201A", f"Demulsifier dose of train A to {pct:g} % of normal")
        if cmd == "temp":
            v = number(c, "degc", 120, 140, "treating temperature, °C,")
            A.T = v
            return s.did("V-2201A", f"Treating temperature of train A to {v:g} °C")
        return None


class Scn104(Oil):
    sid, title, event = "SCN-104", "Treater B grid fault", "Treater B grid falls to 6 kV"
    note = "Diverting the LACT has no further effect in the model: tank levels and sales volume do not change."
    cols = ("oil_grid_kV_B", "oil_bsw_pct_B", "oil_lact_bsw_pct", "oil_bsw_mix_pct")
    ref_file = "phase6_scn104.csv"
    key = (("Grid voltage EI-2306B", "oil_grid_kV_B", "min", "kV"), ("Treater B BS&W AI-2308B", "oil_bsw_pct_B", "max", "%"),
           ("LACT BS&W AT-2603", "oil_lact_bsw_pct", "max", "%"))

    def start(self, s):
        s.p.oil.B.E = 6.0

    def charts(self, s):
        return [dict(title="Treater B grid voltage EI-2306B, kV", col="oil_grid_kV_B", d=1, refs=self.refs(s, "EI-2306B", "L")),
                dict(title="Treater B BS&W AI-2308B, %", col="oil_bsw_pct_B", d=2, refs=self.refs(s, "AI-2308B", "H")),
                dict(title="LACT BS&W AT-2603, %", col="oil_lact_bsw_pct", d=2, refs=self.refs(s, "AT-2603", "H", "HH")),
                dict(title="Blend BS&W before the LACT delay, %", col="oil_bsw_mix_pct", d=2, refs=[])]

    def tiles(self, s, row):
        div = bool(s.p.oil.diverted)
        return [self.train_tile(s, row, "A"), self.train_tile(s, row, "B"),
                self.lact_tile(s, row, [dict(label="Divert to off-spec tank", cmd="divert", args={}, off=div),
                                        dict(label="Back to sales", cmd="sales", args={}, off=not div)])]

    def forms(self, s, row):
        return [dict(id="grid", title="Treater B grid EI-2306B", button="Set", status=f"Now {s.p.oil.B.E:.1f} kV",
                     fields=[field("kv", "Voltage", "kV", 0, 20, 18)])]

    def command(self, s, cmd, c):
        oil = s.p.oil
        if cmd == "grid":
            v = number(c, "kv", 0, 20, "grid voltage, kV,")
            oil.B.E = v
            return s.did("V-2301B", f"Grid B set to {v:g} kV")
        if cmd == "divert":
            if oil.diverted:
                raise Refused("the LACT is already diverted")
            oil.diverted = True
            return s.did("PK-2602", "LACT diverted to the off-spec tank")
        if cmd == "sales":
            if not oil.diverted:
                raise Refused("the LACT is already to sales")
            hh = self.lim(s, "AT-2603", "HH") or 0.5
            if oil.lact > hh:
                raise Refused(f"LACT BS&W {oil.lact:.2f} % is above its HH limit {hh:g} %")
            oil.diverted = False
            return s.did("PK-2602", "LACT back to sales")
        return None


class Scn105(Spec):
    sid, title, event = "SCN-105", "Softener bed C breaks through early", "Resin of bed C begins to foul"
    note = "The softener beds are not coupled to the plant: hardness leaving a bed does not reach the boiler feed water in the model."
    cols = ("wac_C_hardness", "wac_D_hardness", "wac_C_load_pct")
    ref_file, ref_cols = "scn105_series.csv", {"wac_C_hardness": "hardness_C", "wac_D_hardness": "hardness_D"}
    key = (("Hardness after bed C AT-4410C", "wac_C_hardness", "max", "mg/L"), ("Hardness after bed D AT-4410D", "wac_D_hardness", "max", "mg/L"))
    REGEN_S = 4920                                       # acid, caustic and rinse: 82 min (pf/run_historian.py, 480 s to 5,400 s)

    def setup(self, s):
        C, D = WacBed(x0=0.0), WacBed(x0=0.0)
        C.L, D.in_service = 0.80, False                  # bed C late in its run, bed D regenerated and on standby
        C.step(0.0)                                      # the analyser reading that belongs to that load
        s.p.wac = {"C": C, "D": D}
        s.sc["regen"] = {}

    def record(self, s, row):
        for k, b in s.p.wac.items():
            row[f"wac_{k}_hardness"] = b.reading
        row["wac_C_load_pct"] = 100 * s.p.wac["C"].x

    def start(self, s):
        s.sc["rate"] = (1 - s56.FOUL_END) / (s56.FOUL_MIN * 60)

    def tick(self, s):
        beds = s.p.wac
        if s.t0 is not None and beds["C"].cap_factor > s56.FOUL_END and "C" not in s.sc["regen"]:
            beds["C"].cap_factor = max(s56.FOUL_END, beds["C"].cap_factor - s.sc["rate"])
        for k, b in beds.items():
            b.step()
            if k in s.sc["regen"] and s.p.t >= s.sc["regen"][k]:
                b.regenerate()
                del s.sc["regen"][k]
                s.note(f"V-4401{k}", "Regeneration complete; bed on standby")

    def charts(self, s):
        return [dict(title="Hardness after bed C AT-4410C, mg/L", col="wac_C_hardness", d=2, refs=self.refs(s, "AT-4410C", "H")),
                dict(title="Hardness after bed D AT-4410D, mg/L", col="wac_D_hardness", d=2, refs=self.refs(s, "AT-4410D", "H")),
                dict(title="Bed C load, % of its usable capacity", col="wac_C_load_pct", d=0, refs=[dict(y=100.0, label="exhausted")])]

    def state_of(self, s, k):
        return "REGENERATION" if k in s.sc["regen"] else "IN SERVICE" if s.p.wac[k].in_service else "STANDBY"

    def tiles(self, s, row):
        out = []
        for k, b in s.p.wac.items():
            st = self.state_of(s, k)
            left = f"Regeneration ends in {(s.sc['regen'][k] - s.p.t) / 60:.0f} min" if st == "REGENERATION" else ""
            out.append(dict(name=f"Bed {k}  V-4401{k}", state=st, note=left,
                            rows=[["Outlet hardness", f"{b.reading:.2f} mg/L"], ["Load", f"{100 * b.x:.0f} % of capacity"]],
                            buttons=[dict(label="Put in service", cmd="bed_in", args=dict(bed=k), off=st != "STANDBY"),
                                     dict(label="Take out of service", cmd="bed_out", args=dict(bed=k), off=st != "IN SERVICE"),
                                     dict(label="Regenerate", cmd="bed_regen", args=dict(bed=k), off=st != "STANDBY")]))
        return out

    def scene(self, s, row):
        return scene3d.soft_scene(s.p.wac, lambda k: self.state_of(s, k), sorted(s.sc["regen"]), s.alarm_list)

    def command(self, s, cmd, c):
        if cmd not in ("bed_in", "bed_out", "bed_regen"):
            return None
        k = str(c["bed"])
        if k not in s.p.wac:
            raise Refused(f"there is no bed {k}")
        b, st, other = s.p.wac[k], self.state_of(s, k), next(o for o in s.p.wac if o != k)
        if cmd == "bed_in":
            if st != "STANDBY":
                raise Refused(f"bed {k} is {st}")
            b.in_service = True
            return s.did(f"V-4401{k}", f"Bed {k} put in service")
        if cmd == "bed_out":
            if st != "IN SERVICE":
                raise Refused(f"bed {k} is {st}")
            if not s.p.wac[other].in_service:
                raise Refused(f"bed {other} is not in service: no bed would be left")
            b.in_service = False
            return s.did(f"V-4401{k}", f"Bed {k} taken out of service")
        if st != "STANDBY":
            raise Refused(f"bed {k} is {st}; take it out of service first" if st == "IN SERVICE" else f"bed {k} is already in regeneration")
        s.sc["regen"][k] = s.p.t + self.REGEN_S
        return s.did(f"V-4401{k}", f"Regeneration of bed {k} started ({self.REGEN_S // 60} min)")


class Weather:
    """Ambient temperature for SCN-106: a January night (04:00 at the start) and, from the event, the cold snap of the workbook
    (12 C colder within 30 min, back to the night's own temperature 2 h after it began). A class, so a saved state can hold it."""
    t_event = None

    def __call__(self, t):
        dev = 0.0
        if self.t_event is not None and 0 <= t - self.t_event <= 7200:
            r = t - self.t_event
            dev = -12.0 * r / 1800 if r < 1800 else -12.0 * (1 - (r - 1800) / 5400)
        return scn000_ambient(t + 4 * 3600.0) + dev


class Scn106(Spec):
    sid, title, event = "SCN-106", "Glycol air cooler in a cold snap", "Cold snap begins: 12 °C colder within 30 min"
    note = ("The model does not freeze the cooler as the workbook expects: none of the 7 expected alarms occurs (finding F-13). "
            "Use this scenario to learn the controls only.")
    cols = ("gly_T_supply_C", "gly_glycol_flow_m3h", "gly_T_ambient_C", "gly_frozen_frac")
    ref_why = "No comparison: the scripted run (out/scn106_series.csv) was made with other weather, 0 to -42 \u00b0C."
    key = (("Glycol supply TIC-6503", "gly_T_supply_C", "min", "°C"), ("Glycol flow FI-6505", "gly_glycol_flow_m3h", "min", "m³/h"),
           ("Frozen fraction of the bank", "gly_frozen_frac", "max", "-"))

    def setup(self, s):
        s.p.ambient = Weather()
        s.p.glycol.Tamb = s.p.ambient(s.p.t)
        icn.settle_weather(s.p)                          # the stored state belongs to a 0 C day

    def start(self, s):
        s.p.ambient.t_event = s.p.t

    def charts(self, s):
        return [dict(title="Glycol supply temperature TIC-6503, °C", col="gly_T_supply_C", d=1, refs=self.refs(s, "TIC-6503", "L")),
                dict(title="Glycol flow FI-6505, m³/h", col="gly_glycol_flow_m3h", d=0, refs=self.refs(s, "FI-6505", "L")),
                dict(title="Ambient temperature TI-6001, °C", col="gly_T_ambient_C", d=1, refs=[]),
                dict(title="Frozen fraction of the cooler bank", col="gly_frozen_frac", d=2, refs=[])]

    def tiles(self, s, row):
        g = s.p.glycol
        return [dict(name="Air cooler EA-6503", state="FANS STOPPED" if g.fans_off else "RUNNING", note="Frozen section bypassed" if g.bypass else "",
                     rows=[["Fan speed", f"{100 * row['gly_fan_u']:.0f} %"], ["Supply", f"{row['gly_T_supply_C']:.1f} °C"],
                           ["Return", f"{row['gly_T_return_C']:.1f} °C"], ["Flow", f"{row['gly_glycol_flow_m3h']:.0f} m³/h"],
                           ["Frozen", f"{100 * row['gly_frozen_frac']:.0f} %"]],
                     buttons=[dict(label="Stop fans", cmd="fans_stop", args={}, off=bool(g.fans_off)), dict(label="Start fans", cmd="fans_start", args={}, off=not g.fans_off),
                              dict(label="Bypass frozen section", cmd="bypass_on", args={}, off=bool(g.bypass)),
                              dict(label="Bypass off", cmd="bypass_off", args={}, off=not g.bypass)]),
                dict(name="Trim heater E-6504", state="ON" if g.heater_on else "OFF", note="",
                     rows=[["Duty", f"{row['gly_heater_kW']:,.0f} kW"], ["Set point", f"{g.heater_sp:.0f} °C"]],
                     buttons=[dict(label="Heater off", cmd="heater_off", args={}, off=not g.heater_on)])]

    def forms(self, s, row):
        g = s.p.glycol
        return [dict(id="heater", title="Trim heater E-6504", button="Heater on", status=f"{'On' if g.heater_on else 'Off'}, set point {g.heater_sp:.0f} °C",
                     fields=[field("sp", "Set point", "°C", 60, 80, 75)])]

    def scene(self, s, row):
        return scene3d.glycol_scene(s.p.glycol, row, s.alarm_list)

    def command(self, s, cmd, c):
        g = s.p.glycol
        if cmd == "heater":
            sp = number(c, "sp", 60, 80, "heater set point, °C,")
            if g.heater_on and abs(g.heater_sp - sp) < 1e-9:
                raise Refused(f"the heater is already on at {sp:g} °C")
            g.heater_on, g.heater_sp = True, sp
            return s.did("E-6504", f"Trim heater on, set point {sp:g} °C")
        simple = {"heater_off": ("heater_on", False, "E-6504", "Trim heater off"), "fans_stop": ("fans_off", True, "EA-6503A", "Air cooler fans stopped"),
                  "fans_start": ("fans_off", False, "EA-6503A", "Air cooler fans started"), "bypass_on": ("bypass", True, "EA-6503A", "Frozen bank section bypassed"),
                  "bypass_off": ("bypass", False, "EA-6503A", "Bypass of the bank section closed")}
        if cmd not in simple:
            return None
        attr, value, where, text = simple[cmd]
        if bool(getattr(g, attr)) == value:
            raise Refused(f"{text.lower()}: already so")
        setattr(g, attr, value)
        return s.did(where, text)


SPECS = {c.sid: c for c in (Scn102, Scn103, Scn104, Scn105, Scn106)}
