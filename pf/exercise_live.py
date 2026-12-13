"""Operator station for the scenarios SCN-101 to SCN-106: the trainee decides what to do and when.

  python pf/exercise_live.py                       serves http://127.0.0.1:8101 ; SCN-101, the event 5 min after the start
  python pf/exercise_live.py --scenario SCN-104    another scenario (the instructor can also change it on the page)
  python pf/exercise_live.py --event-at 0          no scheduled event: the instructor starts it from the page
  http://127.0.0.1:8101/?role=trainee              the same page without the instructor controls

The plant, the stored start (IC-NORMAL) and the recorder are those of pf/exercise.py. A scenario (class Spec; SCN-101 is
here, SCN-102 to 106 in pf/exercise_live_scenarios.py) says what the initiating event is, what the operator can do, and
what the page shows. Only the initiating event is imposed; every operator action comes from the page.

Trainee actions      the controls of the scenario (pad steam, ESP speed, grid voltage, bed switch-over, trim heater ...)
Instructor actions   run, pause, speed, start the event, save and restore a state, replay from just before the event,
                     change scenario, debrief

Shown on the page: model values without instrument noise, and alarms as true limit crossings (the historian's alarm
rules: limit, deadband, on and off delay). Debrief writes out/exercise_live/<session>/: series.parquet, historian.csv
(model points only), journal.csv, debrief.md, debrief.png. Acknowledgements are not written: nobody acknowledges alarms here.
A session of SCN-101 whose actions match a scripted case gives the same numbers (tests/test_exercise_live.py).
"""
import argparse
import json
import pickle
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import build_historian as bh  # noqa: E402
from pf import exercise as ex  # noqa: E402
from pf import ic_normal as icn  # noqa: E402
from pf import scene3d  # noqa: E402
from pf.steam_section import N_OTSG, N_PAD, P  # noqa: E402

OUT = ROOT / "out" / "exercise_live"
SCENE3D = ROOT / "out" / "scene3d"                       # 3D model and three.js, written by tools/build_scene3d.py; the page does without them
SCENE3D_TYPES = {".glb": "model/gltf-binary", ".js": "text/javascript; charset=utf-8"}
PAGE = Path(__file__).with_name("exercise_live.html")
DT = ex.DT
MAX_S = 12 * 3600                                        # a session pauses itself here
SPEEDS = (1, 10, 60, 300)
TRAINEE, INSTRUCTOR = "operator (trainee)", "instructor"
P_SP = P["P_hdr_design"] / 1e3 - 101.325
REFERENCE = {"cut_6": "scripted: cut at T+6", "cut_12": "scripted: cut at T+12", "no_cut": "scripted: no cut"}
SESSION_COMMANDS = ("run", "pause", "speed", "event", "save", "restore", "replay", "restart", "debrief", "scenario")     # a scenario may not use these
SCENARIOS = ("SCN-101", "SCN-102", "SCN-103", "SCN-104", "SCN-105", "SCN-106")


class Refused(Exception):
    """An action the plant state does not allow; the text goes to the page."""


def field(name, label, unit, lo, hi, value, step=1):
    return dict(name=name, label=label, unit=unit, min=lo, max=hi, value=value, step=step)


def number(c, name, lo, hi, what):
    v = float(c[name])
    if not lo <= v <= hi:
        raise Refused(f"{what} must be {lo:g} to {hi:g}")
    return v


class Spec:
    """One scenario on the station. Subclasses say what happens and what the operator can do; the Session does the rest."""
    sid = title = event = ""                             # event: the words for the initiating event, e.g. "OTSG-3 burner trip"
    note = ""                                            # shown on the page: what the model does not do in this scenario
    cols = ()                                            # recorded columns sent to the page, after t_s
    ref_file = None                                      # scripted run for the debrief, its event at t = 0; columns as recorded
    ref_why = "No scripted run found for comparison (python tools/regenerate_all.py writes it)."
    ref_cols = {}                                        # recorded column -> column of ref_file, where they differ
    key = ()                                             # debrief figures: (label, column, "min" or "max", unit)

    def setup(self, s):                                  # once, before the first record: plant additions (beds, weather)
        pass

    def record(self, s, row):                            # extra recorded columns
        pass

    def start(self, s):                                  # the initiating event
        raise NotImplementedError

    def tick(self, s):                                   # every plant second: what belongs to the event, never an operator action
        pass

    def charts(self, s):                                 # [{title, col, d, sp, refs: [{y, label, status}]}]
        return []

    def tiles(self, s, row):                             # [{name, state, rows: [[label, text]], buttons: [{label, cmd, args, off}], note}]
        return []

    def forms(self, s, row):                             # [{id, title, fields: [field()], button, status, off}]
        return []

    def scene(self, s, row):                             # 3D picture: {model, items: [{tag, label, tile, state, level, alarm, text}]}; None: no picture
        return None

    def command(self, s, cmd, c):                        # an operator command: do it and return its text; None if not one of ours
        return None

    def event_text(self, s):
        return self.event

    def lim(self, s, tag, kind):
        v = s.ctx["inst"].get(tag, {}).get(kind)
        return None if v is None else float(v)

    def refs(self, s, tag, *kinds, extra=()):
        out = [dict(y=self.lim(s, tag, k), label=f"{k} alarm" if k in ("L", "H") else f"{k} limit", status=True) for k in kinds if self.lim(s, tag, k) is not None]
        return out + [dict(y=y, label=lab) for y, lab in extra]


class Scn101(Spec):
    sid, title, event = "SCN-101", "OTSG trip", "OTSG-3 burner trip"
    note = "No low-pressure protection is modelled: a header far below its alarm limit is a trend only."
    cols = ("P_hdr_kPag", "w_pad_total_th", "pad_sp_th", "x_dem_pct", "lvl_fd_pct")
    unit = 2

    def record(self, s, row):
        row["pad_sp_th"] = float(sum(row[f"x_pad_sp{j+1}"] for j in range(N_PAD)))

    def start(self, s, unit=None, trigger="main flame failure (scheduled)"):
        unit = self.unit if unit is None else unit
        s.sc["unit"] = unit
        s.run.apply(s.action("trip", f"OTSG-{unit + 1} burner", "initiating event", trigger, unit=unit))

    def event_text(self, s):
        return f"OTSG-{s.tripped + 1} burner trip"

    def charts(self, s):
        return [dict(title="Steam header pressure PIC-5601, kPag", col="P_hdr_kPag", d=0, refs=self.refs(s, "PIC-5601", "L", extra=[(P_SP, "set point")])),
                dict(title="Pad steam flow FI-5602, t/h", col="w_pad_total_th", d=0, sp="pad_sp_th", refs=[]),
                dict(title="Firing demand of the running OTSGs, % of design", col="x_dem_pct", d=1, refs=[dict(y=100 * s.case["turnup"], label="turn-up limit")]),
                dict(title="Flash drum level LIC-5702, %", col="lvl_fd_pct", d=1, refs=[dict(y=P["fd_trip_hi"], label="trip", status=True), *self.refs(s, "LIC-5702", "H")])]

    def tiles(self, s, row):
        st, out = s.p.steam, []
        for i in range(N_OTSG):
            state, b = st.state[i], []
            if state == "TRIPPED":
                b = [dict(label="Full cooling flow", cmd="cooling", args=dict(unit=i + 1), off=st.t_trip[i] is None), dict(label="Purge", cmd="purge", args=dict(unit=i + 1))]
            elif state == "PURGE":
                b = [dict(label="Light off", cmd="light", args=dict(unit=i + 1), off=st.light_req[i] is not None)]
            elif s.t0 is None:
                b = [dict(label="Trip (instructor)", cmd="trip", args=dict(unit=i + 1), instr=True)]
            wait = st.not_permitted(i) if st.light_req[i] is not None else ""
            out.append(dict(name=f"OTSG-{i + 1}", state=state, buttons=b,
                            note=f"Light-off waits: {wait}" if wait else f"SIF-5{i + 1}86 start-up override on" if st.ovr[i] is not None else "",
                            rows=[["Steam", f"{3.6 * row[f'w_steam{i+1}_kgs']:,.0f} t/h"], ["Pass flow", f"{0.9 * row[f'w_bfw{i+1}_kgs']:.1f} t/h"],
                                  ["Quality", f"{row[f'quality{i+1}_pct']:.1f} %"], ["Sep. level", f"{row[f'lvl_sep{i+1}_pct']:.0f} %"],
                                  ["Fuel", f"{row[f'fuel{i+1}_Sm3h']:,.0f} Sm³/h"]]))
        return out

    def forms(self, s, row):
        st = s.p.steam
        moving = f", moving to {100 * st.pad_target:.0f} %" if abs(st.pad_factor - st.pad_target) > 1e-4 else ""
        return [dict(id="pad", title="Pad steam set points (all six pads)", button="Apply", status=f"Now {100 * st.pad_factor:.1f} % of normal{moving}",
                     fields=[field("pct", "Target", "%", 50, 100, 100), field("minutes", "Ramp", "min", 0, 60, 10)]),
                dict(id="xv_reset", title="Blowdown inlet XV-5783", button="Reset XV-5783", off=bool(st.xv_open), fields=[],
                     status="open" if st.xv_open else "CLOSED by SIF-5781")]

    def scene(self, s, row):
        return scene3d.steam_scene(s.p.steam, row, s.alarm_list)

    def _unit(self, s, c, *states):
        i = int(c["unit"]) - 1
        if not 0 <= i < N_OTSG:
            raise Refused(f"there is no OTSG-{i + 1}")
        state = s.p.steam.state[i]
        if state not in states:
            raise Refused(f"OTSG-{i + 1} is {state}; needs {' or '.join(states)}")
        return i

    def command(self, s, cmd, c):
        st = s.p.steam
        if cmd == "pad":
            pct, minutes = number(c, "pct", 50, 100, "pad steam target, %,"), number(c, "minutes", 0, 60, "ramp, min,")
            if abs(pct / 100 - st.pad_target) < 1e-9:
                raise Refused(f"pad steam target is already {pct:g} %")
            a = s.action("pad_steam", "pad steam set-point factor", TRAINEE, "trainee", factor=pct / 100, minutes=minutes)
        elif cmd == "cooling":
            i = self._unit(s, c, "TRIPPED")
            if st.t_trip[i] is None:
                raise Refused(f"OTSG-{i + 1} is already on full cooling flow")
            a = s.action("cooling_back", f"OTSG-{i + 1} pass flow", TRAINEE, "trainee", unit=i)
        elif cmd == "purge":
            a = s.action("purge", f"OTSG-{self._unit(s, c, 'TRIPPED') + 1} burner", TRAINEE, "trainee", unit=int(c["unit"]) - 1)
        elif cmd == "light":
            i, minutes = self._unit(s, c, "PURGE"), float(c.get("minutes", 30))
            if not 10 <= minutes <= 120:
                raise Refused("light-off ramp 10 to 120 min")
            if st.light_req[i] is not None:
                raise Refused(f"OTSG-{i + 1} light-off is already requested: {st.not_permitted(i)}")
            a = s.action("light_off", f"OTSG-{i + 1} burner", TRAINEE, "trainee", unit=i, minutes=minutes)
            s.run.apply(a)
            wait = st.not_permitted(i) if st.state[i] == "PURGE" else ""
            return ex.action_text(a) + (f". Waiting: {wait}" if wait else "")
        elif cmd == "xv_reset":
            if st.xv_open:
                raise Refused("XV-5783 is open")
            if st.meas["lvl_fd_pct"] >= P["fd_trip_hi"]:
                raise Refused(f"flash drum level {st.meas['lvl_fd_pct']:.0f} % is still at or above the trip limit {P['fd_trip_hi']:g} %")
            a = s.action("xv_reset", "XV-5783", TRAINEE, "trainee")
        elif cmd == "trip":
            i = self._unit(s, c, "RUNNING", "FIRING")
            if s.t0 is not None:
                raise Refused("the event has already started")
            s.begin(unit=i, trigger="main flame failure (instructor)")
            return f"OTSG-{i + 1} tripped"
        else:
            return None
        s.run.apply(a)
        return ex.action_text(a)


def metrics101(ctx, df, t0, applied=None):
    """SCN-101 figures of one run from its trip onward. df: recorded series; t0: trip time, s."""
    d = df[df["t_s"] >= t0]
    p, t = d["P_hdr_kPag"].to_numpy(float), (d["t_s"].to_numpy(float) - t0) / 60
    low = float(ctx["inst"]["PIC-5601"]["L"])
    k = int(np.argmin(p))
    m = dict(minutes=float(t[-1]), p_min=float(p[k]), t_min=float(t[k]), p_end=float(p[-1]), below_L_min=float((p < low).sum() * DT / 60),
             drum_peak=float(d["lvl_fd_pct"].max()),
             steam_short_t=float(((d["w_pad_total_th"].iloc[0] - d["w_pad_total_th"]).clip(lower=0)).sum() * DT / 3600))
    if applied is not None:
        first = next((a for a in applied if a["kind"] == "pad_steam" and a["t_applied"] >= t0), None)
        m["first_action"] = f"T+{(first['t_applied'] - t0) / 60:.1f} min, to {first['factor'] * 100:.0f} % over {first['minutes']:g} min" if first else "none"
    return m


class LiveRun(ex.Run):
    def apply(self, a):
        st = self.p.steam
        if a["kind"] == "purge":
            st.purge(a["unit"])
        elif a["kind"] == "light_off":
            st.light_off(a["unit"], a["minutes"])
        elif a["kind"] == "xv_reset":
            st.xv_reset()
        elif a["kind"] == "other":                       # SCN-102 to 106: the scenario has already done it
            pass
        else:
            return super().apply(a)
        self.applied.append(dict(a, t_applied=self.p.t))


def spec_of(sid):
    if sid == "SCN-101":
        return Scn101()
    from pf import exercise_live_scenarios as sc
    if sid not in sc.SPECS:
        raise Refused(f"no scenario '{sid}'; there are {', '.join(SCENARIOS)}")
    return sc.SPECS[sid]()


class Session:
    """One trainee session of one scenario. Every method that touches the plant holds self.lock."""

    def __init__(self, turnup=ex.TURNUP, drum_lambda=ex.DRUM_LAMBDA, trip_at=300, trip_unit=2, speed=1, thread=True, scenario="SCN-101"):
        self.spec = spec_of(scenario)
        if isinstance(self.spec, Scn101):
            self.spec.unit = trip_unit
        self.case = dict(name="live", actions=[], turnup=turnup, drum_lambda=drum_lambda, sample=True)
        self.trip_at = trip_at if trip_at and trip_at > 0 else None
        self.lock = threading.RLock()
        self.run = LiveRun(self.case)
        self.model = self.run.p.steam.m                  # static equations: one copy, shared by every restored state
        self.t0, self.n_act, self.epoch = None, 0, 0     # event time, actions so far, state generation (changes on restore)
        self.sc, self.log = {}, []                       # the scenario's own state, and its events (time, where, what)
        self.running, self.speed, self.msg, self.stop = False, speed, "Ready. Press Run.", False
        self.stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.ctx = ex.context()
        self.spec.setup(self)
        self.p.rows.clear()
        self._record()
        self.trend = ["t_s", *self.spec.cols]
        self.loops = [(loop, spec) for loop, _pids, spec in self.ctx["jobs"] if ex.have_columns(loop, self.p.rows[0])]
        self.cols = sorted({c for loop, _ in self.loops for c in bh.cols_of(bh.MAP[loop][0])} | set(self.trend))
        self.series = {c: [] for c in self.cols}
        self.alarm_list, self.alarm_n = [], -1
        self.snaps = {}
        self._sync()
        self.save("start")
        if thread:
            threading.Thread(target=self._loop, daemon=True).start()

    # ------------------------------------------------------------------ time
    @property
    def p(self):
        return self.run.p

    @property
    def tripped(self):                                   # SCN-101: the unit that tripped
        return self.sc.get("unit", getattr(self.spec, "unit", None))

    def _record(self):
        self.run.record()
        self.spec.record(self, self.p.rows[-1])

    def _sync(self):
        rows, n = self.p.rows, len(self.series["t_s"])
        for r in rows[n:]:
            for c in self.cols:
                self.series[c].append(float(r[c]))

    def advance(self, seconds):
        """Step the plant; the scheduled event is applied on the way. Returns the seconds actually stepped."""
        with self.lock:
            p, done = self.p, 0
            while done < seconds and p.t < MAX_S:
                if self.trip_at is not None and self.t0 is None and p.t >= self.trip_at - 1e-9:
                    self.begin()
                self.spec.tick(self)
                p.step(1.0)
                done += 1
                if round(p.t) % DT == 0:
                    self._record()
            self._sync()
            if p.t >= MAX_S and self.running:
                self.running, self.msg = False, f"Paused: session limit of {MAX_S // 3600} h reached."
            return done

    def _loop(self):
        last, debt, t_alarm = time.perf_counter(), 0.0, 0.0
        while not self.stop:
            now = time.perf_counter()
            debt = min(debt + (now - last) * self.speed, 2.0 * self.speed) if self.running else 0.0   # never more than 2 s behind
            last = now
            n = min(int(debt), 100)
            if n:
                debt -= self.advance(n) or n
            else:
                time.sleep(0.02)
            if now - t_alarm > 0.5:
                t_alarm = now
                with self.lock:
                    self.alarms()

    # ------------------------------------------------------------------ actions
    def action(self, kind, target, actor, trigger, **kw):
        self.n_act += 1
        return dict(id=f"A{self.n_act:02d}", t=self.p.t, kind=kind, target=target, actor=actor, trigger=trigger, **kw)

    def did(self, where, text):
        """An operator action of SCN-102 to 106, already carried out by the scenario: into the action list and the event list."""
        self.run.apply(self.action("other", where, TRAINEE, "trainee", text=text))
        self.note(where, text)
        return text

    def note(self, where, text):
        self.log.append((self.p.t, where, text))

    def begin(self, **kw):
        """The initiating event, once. The state just before it is kept for the replay."""
        if self.t0 is not None:
            raise Refused("the event has already started")
        self.save("before trip")
        self.t0, self.sc["begin"] = self.p.t, kw
        self.spec.start(self, **kw)
        if not isinstance(self.spec, Scn101):
            self.run.apply(self.action("other", self.spec.sid, "initiating event", "scheduled" if not kw else "instructor", text=self.spec.event))
            self.note(self.spec.sid, self.spec.event)

    def command(self, c):
        """One request from the page. Returns the message shown to the user; a refused action changes nothing."""
        with self.lock:
            try:
                self.msg = self._command(dict(c)) or ""
            except Refused as e:
                self.msg = f"Refused: {e}"
            except (KeyError, TypeError, ValueError) as e:
                self.msg = f"Refused: bad request ({e})"
            return self.msg

    def _command(self, c):
        cmd = c.pop("cmd")
        if cmd == "run":
            self.running = True
            return "Running."
        if cmd == "pause":
            self.running = False
            return "Paused."
        if cmd == "speed":
            if int(c["speed"]) not in SPEEDS:
                raise Refused(f"speed must be one of {SPEEDS}")
            self.speed = int(c["speed"])
            return f"Speed x{self.speed}."
        if cmd == "event":
            self.begin()
            return f"{self.clock()}  {self.spec.event}."
        if cmd == "save":
            name = str(c.get("name") or self.clock())[:40]
            self.save(name)
            return f"State saved as '{name}'."
        if cmd in ("restore", "replay", "restart"):
            name = {"replay": "before trip", "restart": "start"}.get(cmd) or str(c["name"])
            if name not in self.snaps:
                raise Refused(f"no saved state '{name}'")
            kw = self.sc.get("begin", {})
            self.restore(name)
            if cmd == "replay":                          # the same event again, so the trainee starts from the same moment
                self.begin(**kw)
                return f"Back at the event ({self.spec.event_text(self)}), paused. Press Run."
            return f"Restored '{name}', paused at {self.clock()}."
        if cmd == "debrief":
            return self.debrief()
        text = self.spec.command(self, cmd, c)
        if text is None:
            raise Refused(f"unknown command '{cmd}'")
        return f"{self.clock()}  {text}."

    # ------------------------------------------------------------------ saved states
    def save(self, name):
        with self.lock:
            self.snaps[name] = pickle.dumps(dict(k=self.run.k, applied=self.run.applied, plant=icn.snapshot(self.p), t0=self.t0, n_act=self.n_act,
                                                 sc=self.sc, log=self.log))

    def restore(self, name):
        with self.lock:
            s = pickle.loads(self.snaps[name])
            r = LiveRun.__new__(LiveRun)
            r.case, r.k, r.applied = self.case, s["k"], s["applied"]
            r.p = pickle.loads(s["plant"])
            r.p.steam.m = self.model
            self.run, self.t0, self.n_act, self.sc, self.log = r, s["t0"], s["n_act"], s["sc"], s["log"]
            self.running, self.epoch, self.alarm_n = False, self.epoch + 1, -1
            for v in self.series.values():
                v.clear()
            self._sync()

    # ------------------------------------------------------------------ what the page shows
    def clock(self, t=None):
        t = self.p.t if t is None else t
        if self.t0 is None:
            return f"{int(t // 60):d}:{int(t % 60):02d}"
        d = t - self.t0
        return f"T{'+' if d >= 0 else '-'}{int(abs(d) // 60):d}:{int(abs(d) % 60):02d}"

    def truth(self, loop, spec):
        expr, mode = bh.MAP[loop]
        x = 0.0
        for c in expr.split("+"):
            name, _, k = c.partition("*")
            x = x + np.asarray(self.series[name]) * (float(k) if k else 1.0)
        return spec["normal"] * x / x[0] if mode == "ratio" and x[0] else spec["normal"] + (x - x[0]) if mode == "dev" else x

    def alarms(self):
        """True limit crossings so far, newest first; active ones before returned ones."""
        n = len(self.series["t_s"])
        if n == self.alarm_n:
            return self.alarm_list
        out = []
        for loop, spec in self.loops:
            if not spec["rules"] or not spec["lims"]:
                continue
            v, last = self.truth(loop, spec), {}
            for i, _d, kind, lim, s in ex.crossings(v, spec, self.ctx["st"]):
                if s == "ON":
                    last[kind] = dict(tag=loop, kind=kind, limit=lim, unit=spec["unit"], t_on=i * DT, on=self.clock(i * DT), active=True, value=float(v[-1]))
                    out.append(last[kind])
                elif kind in last:
                    last[kind].update(active=False, rtn=self.clock(i * DT), t_rtn=i * DT)
        out.sort(key=lambda a: (not a["active"], -a["t_on"], a["tag"]))
        self.alarm_list, self.alarm_n = out, n
        return out

    def events(self):
        """Model and operator events, oldest first: (time s, where, what)."""
        return sorted([*self.p.steam.log, *self.log], key=lambda e: e[0])

    def state(self, since=0, epoch=None):
        with self.lock:
            row, n = self.p.rows[-1], len(self.series["t_s"])
            since = since if epoch == self.epoch else 0
            return dict(epoch=self.epoch, n=n, since=since, t=self.p.t, t0=self.t0, clock=self.clock(), running=self.running, speed=self.speed,
                        msg=self.msg, cols=self.trend, rows=[[round(self.series[c][k], 4) for c in self.trend] for k in range(since, n)],
                        scenario=self.spec.sid, title=self.spec.title, event=self.spec.event_text(self), note=self.spec.note, scenarios=SCENARIOS,
                        charts=self.spec.charts(self), tiles=self.spec.tiles(self, row), forms=self.spec.forms(self, row), scene=self.spec.scene(self, row),
                        alarms=self.alarm_list[:60], n_active=sum(a["active"] for a in self.alarm_list),
                        events=[dict(t=self.clock(t), unit=u, text=x) for t, u, x in self.events()[-40:]][::-1],
                        snaps=list(self.snaps), speeds=SPEEDS, scheduled=self.trip_at is not None and self.t0 is None, session=id(self))

    # ------------------------------------------------------------------ debrief
    def table(self):
        return pd.DataFrame(self.p.rows)

    def metrics(self, df, t0, applied=None):
        return metrics101(self.ctx, df, t0, applied)

    def debrief(self):
        """Write the session to out/exercise_live/<session>/ and return where it went."""
        with self.lock:
            if self.t0 is None:
                raise Refused("the event has not started: nothing to debrief")
            df, name = self.table(), f"live_{self.spec.sid}_{self.stamp}"
            if df["t_s"].iloc[-1] - self.t0 < 600:
                raise Refused("run at least 10 min past the event before the debrief")
            d = OUT / name
            d.mkdir(parents=True, exist_ok=True)
            raw = d / "series.parquet"
            df.to_parquet(raw, index=False)
            case = dict(self.case, name=name, t0=self.t0, t_end=float(self.p.t), actions=[dict(a) for a in self.run.applied])
            ex.CASES[name] = case                                  # the sample and journal builders read the case by name
            try:
                lines, loops = ex.build_sample(name, df, self.ctx, raw)
                if isinstance(self.spec, Scn101):
                    j = ex.journal(name, df, self.run.applied, list(self.p.steam.log), loops, self.ctx)
                    j = j[j["record_type"] != "acknowledgement"]
            finally:
                del ex.CASES[name]
            (d / "historian.csv").write_text("Time,Asset,Signal,Value,Unit,Quality,Source tag\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            if isinstance(self.spec, Scn101):
                me = self.metrics(df, self.t0, self.run.applied)
                refs = {}
                for ref, label in REFERENCE.items():
                    f = ex.OUT / ref / "series.parquet"
                    if f.exists():
                        r = pd.read_parquet(f)
                        r = r[r["t_s"] <= ex.LEAD + me["minutes"] * 60 + 1e-9]
                        refs[label] = (r, self.metrics(r, ex.LEAD))
                text = self._report(name, me, refs, j)
                self._plot(d / "debrief.png", df, refs)
            else:
                j, text = self._journal(), self._report_generic(name, d, df)
            j.to_csv(d / "journal.csv", index=False, lineterminator="\n")
            (d / "debrief.md").write_text(text, encoding="utf-8", newline="\n")
            shown = d.relative_to(ROOT) if d.is_relative_to(ROOT) else d
            return f"Debrief written to {shown.as_posix()}/ (debrief.md, debrief.png, journal.csv, historian.csv)."

    def _journal(self):
        """SCN-102 to 106: actions, model events and true alarm crossings, in time order."""
        rows = [(a["t_applied"], "disturbance" if a["actor"] == "initiating event" else "action", a["target"], a["actor"], a["text"]) for a in self.run.applied]
        rows += [(t, "model event", u, "model", x) for t, u, x in self.p.steam.log]
        rows += [(t, "model event", u, "model", x) for t, u, x in self.log if not any(a["t_applied"] == t and a["text"] == x for a in self.run.applied)]
        for a in self.alarms():
            rows.append((a["t_on"], "true crossing", a["tag"], "model", f"{a['tag']} past {a['kind']} limit {a['limit']:g} {a['unit']}"))
        rows.sort(key=lambda r: (r[0], r[1]))
        return pd.DataFrame([(round(t), round((t - self.t0) / 60, 2), k, tag, who, text) for t, k, tag, who, text in rows],
                            columns=["sim_time_s", "t_from_T0_min", "record_type", "tag", "actor", "text"])

    def _report_generic(self, name, d, df):
        sp, mine = self.spec, df[df["t_s"] >= self.t0]
        minutes = float(mine["t_s"].iloc[-1] - self.t0) / 60
        ref = None
        if sp.ref_file and (ROOT / "out" / sp.ref_file).exists():
            ref = pd.read_csv(ROOT / "out" / sp.ref_file)
            ref = ref[ref["t_s"] <= minutes * 60 + 1e-9]

        def fig(frame, col, how, t_zero):
            v = frame[col].to_numpy(float)
            k = int(np.argmin(v) if how == "min" else np.argmax(v))
            return f"{v[k]:,.4g} at T+{(float(frame['t_s'].iloc[k]) - t_zero) / 60:.0f}"
        out = [f"# {sp.sid} interactive session {name}", "", f"{sp.title}. Event ({sp.event}) at {self.t0:.0f} s after the start; {minutes:.0f} min recorded after it.", ""]
        if sp.note:
            out += [f"**Model limit:** {sp.note}", ""]
        out += ["| Figure | This session | Scripted run |", "|---|---|---|"]
        for label, col, how, unit in sp.key:
            rc = sp.ref_cols.get(col, col)
            out.append(f"| {label} ({how}), {unit} | {fig(mine, col, how, self.t0)} | {fig(ref, rc, how, 0.0) if ref is not None and rc in ref.columns else 'not available'} |")
        acts = [a for a in self.run.applied if a["actor"] != "initiating event"]
        out += ["", f"The scripted run is cut to the same {minutes:.0f} min after the event; its operator actions follow the alarms by fixed delays."
                if ref is not None else sp.ref_why,
                f"Alarms (true limit crossings) after the event: {sum(a['t_on'] >= self.t0 for a in self.alarms())}. Operator actions: {len(acts)}.",
                "", "## Actions and events", "", "| Time from event, min | Who | What |", "|---|---|---|"]
        out += [f"| {r.t_from_T0_min:.1f} | {r.actor} | {r.text} |" for r in self._journal().itertuples() if r.record_type != "true crossing"]
        self._plot_generic(d / "debrief.png", mine, ref)
        return "\n".join(out) + "\n"

    def _plot_generic(self, path, mine, ref):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        charts = self.spec.charts(self)[:4]
        fig, ax = plt.subplots((len(charts) + 1) // 2, 2, figsize=(12.5, 7), sharex=True, squeeze=False)
        for a in ax.flat[len(charts):]:
            a.axis("off")
        for a, ch in zip(ax.flat, charts, strict=False):
            rc = self.spec.ref_cols.get(ch["col"], ch["col"])
            if ref is not None and rc in ref.columns:
                a.plot(ref["t_s"] / 60, ref[rc], color="#8a8a8a", lw=1.2, ls="--", label="scripted run")
            a.plot((mine["t_s"] - self.t0) / 60, mine[ch["col"]], color="#257de0", lw=2, label="this session")
            for r in ch["refs"]:
                a.axhline(r["y"], color="#dc3c3d" if r.get("status") else "#8a8a8a", lw=0.8, ls=":")
            a.set_title(ch["title"], loc="left", fontsize=10)
            a.grid(color="#e7e7e7", lw=0.6)
        ax[0, 0].legend(fontsize=8, frameon=False)
        for a in ax[-1]:
            a.set_xlabel("minutes from the event")
        fig.tight_layout()
        fig.savefig(path, dpi=120)
        plt.close(fig)

    def _report(self, name, me, refs, j):
        def row(label, m, act):
            return (f"| {label} | {act} | {m['p_min']:,.0f} at T+{m['t_min']:.0f} | {m['p_end']:,.0f} | {m['below_L_min']:.0f} | "
                    f"{m['drum_peak']:.0f} | {m['steam_short_t']:,.0f} |")
        acts = j[j["record_type"].isin(["disturbance", "action start", "equipment state"])]
        n_alarm = int((j["record_type"] == "true crossing").sum())
        out = [f"# SCN-101 interactive session {name}", "",
               f"Trip of OTSG-{self.tripped + 1} at {self.t0:.0f} s after the start; {me['minutes']:.0f} min recorded after it. "
               f"OTSG turn-up {self.case['turnup'] * 100:.0f} %, LIC-5702 lambda {self.case['drum_lambda']:g} s.", "",
               "| Run | First pad steam action | Lowest header, kPag | Header at end, kPag | Minutes below L (9,000) | Drum peak, % | Pad steam not delivered, t |",
               "|---|---|---|---|---|---|---|", row("**This session**", me, me["first_action"])]
        out += [row(label, m, label.split(": ")[1]) for label, (_r, m) in refs.items()]
        out += ["", f"The scripted runs are cut to the same {me['minutes']:.0f} min after the trip." if refs else
                "No scripted runs found for comparison: python pf/exercise.py writes them.",
                "" if abs(self.case["turnup"] - ex.TURNUP) < 1e-9 and abs(self.case["drum_lambda"] - ex.DRUM_LAMBDA) < 1e-9 else
                f"**Note:** this session did not use the scripted settings (turn-up {ex.TURNUP * 100:.0f} %, lambda {ex.DRUM_LAMBDA:g} s).",
                f"Alarms (true limit crossings) after the trip: {n_alarm}. No low-pressure protection is modelled, so a header far below "
                "its alarm limit is a trend only.", "", "## Actions and equipment states", "", "| Time from trip, min | Who | What |", "|---|---|---|"]
        out += [f"| {r.t_from_T0_min:.1f} | {r.actor} | {r.text} |" for r in acts.itertuples()]
        return "\n".join(out) + "\n"

    def _plot(self, path, df, refs):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(8.5, 7), sharex=True)
        grey = ["#8a8a8a", "#b0b0b0", "#5c5c5c"]
        for (label, (r, _m)), c in zip(refs.items(), grey, strict=False):
            t = (r["t_s"] - ex.LEAD) / 60
            for a, col in zip(ax, ("P_hdr_kPag", "w_pad_total_th"), strict=True):
                a.plot(t, r[col], color=c, lw=1.2, ls="--", label=label)
        t = (df["t_s"] - self.t0) / 60
        for a, col, title in zip(ax, ("P_hdr_kPag", "w_pad_total_th"), ("Steam header pressure PIC-5601, kPag", "Pad steam flow FI-5602, t/h"), strict=True):
            a.plot(t, df[col], color="#257de0", lw=2, label="this session")
            a.set_title(title, loc="left", fontsize=10)
            a.grid(color="#e7e7e7", lw=0.6)
            a.set_xlim(left=max(-5, float(t.iloc[0])))
        ax[0].axhline(float(self.ctx["inst"]["PIC-5601"]["L"]), color="#dc3c3d", lw=0.8, ls=":")
        ax[0].annotate("L 9,000", (ax[0].get_xlim()[1], float(self.ctx["inst"]["PIC-5601"]["L"])), ha="right", va="bottom", fontsize=8, color="#dc3c3d")
        ax[0].legend(fontsize=8, frameon=False)
        ax[1].set_xlabel("minutes from the trip")
        fig.tight_layout()
        fig.savefig(path, dpi=120)
        plt.close(fig)


class Station:
    """What the web server talks to: the present session, replaced when the instructor changes scenario."""

    def __init__(self, session, **kw):
        self.session, self.kw, self.lock = session, kw, threading.Lock()

    def command(self, c):
        if c.get("cmd") != "scenario":
            return self.session.command(c)
        with self.lock:
            try:
                new = Session(scenario=str(c.get("scenario")), speed=self.session.speed, **self.kw)
            except Refused as e:
                return f"Refused: {e}"
            self.session.stop, self.session = True, new
            new.msg = f"{new.spec.sid} {new.spec.title}: ready. Press Run."
            return new.msg


# ---------------------------------------------------------------------- web server
def handler(station):
    class H(BaseHTTPRequestHandler):
        def _send(self, body, ctype="application/json", code=200):
            body = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                return self._send(PAGE.read_bytes(), "text/html")
            if u.path == "/state":
                q = parse_qs(u.query)
                s = station.session
                st = s.state(int(q.get("since", ["0"])[0]), int(q.get("epoch", ["-1"])[0]) if q.get("session", [""])[0] == str(id(s)) else None)
                return self._send(json.dumps(st, default=float))
            if u.path.startswith("/scene3d/"):
                return self._scene3d(unquote(u.path[len("/scene3d/"):]))
            self._send("not found", "text/plain", 404)

        def _scene3d(self, rel):                             # a file of out/scene3d/ and nothing else
            base = SCENE3D.resolve()
            f = (base / rel).resolve()
            if not f.is_relative_to(base) or f.suffix not in SCENE3D_TYPES or not f.is_file():
                return self._send("not found", "text/plain", 404)
            body = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", SCENE3D_TYPES[f.suffix])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if urlparse(self.path).path != "/cmd":
                return self._send("not found", "text/plain", 404)
            try:
                c = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except ValueError:
                return self._send(json.dumps(dict(msg="Refused: not JSON")), code=400)
            self._send(json.dumps(dict(msg=station.command(c))))

        def log_message(self, *a):
            pass
    return H


def serve(session, port=8101, **kw):
    """The server, bound to this machine only. Call serve_forever() on it. kw: how a new scenario's session is made."""
    station = session if isinstance(session, Station) else Station(session, **kw)
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler(station))
    srv.station = station
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8101)
    ap.add_argument("--scenario", default="SCN-101", choices=SCENARIOS)
    ap.add_argument("--event-at", "--trip-at", dest="trip_at", type=float, default=300, help="the event starts this many seconds after the start; 0 = instructor only")
    ap.add_argument("--turnup", type=float, default=ex.TURNUP, help="largest steam rate of one OTSG, x design")
    ap.add_argument("--drum-lambda", type=float, default=ex.DRUM_LAMBDA, help="closed-loop time of LIC-5702, s")
    ap.add_argument("--speed", type=int, default=1, choices=SPEEDS)
    a = ap.parse_args()
    if not icn.IC_FILE.exists():
        print("no stored normal state: python pf/ic_normal.py")
        return 1
    print("loading the stored normal state ...", flush=True)
    kw = dict(turnup=a.turnup, drum_lambda=a.drum_lambda, trip_at=a.trip_at)
    srv = serve(Session(speed=a.speed, scenario=a.scenario, **kw), a.port, **kw)
    print(f"instructor  http://127.0.0.1:{a.port}/\ntrainee     http://127.0.0.1:{a.port}/?role=trainee\nCtrl+C stops it.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    srv.station.session.stop = True
    return 0


if __name__ == "__main__":
    sys.exit(main())
