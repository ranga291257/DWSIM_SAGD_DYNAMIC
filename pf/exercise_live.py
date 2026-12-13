"""SCN-101 exercise, interactive: the trainee decides what to do and when.

  python pf/exercise_live.py                 serves http://127.0.0.1:8101 ; OTSG-3 trips 5 min after the start
  python pf/exercise_live.py --trip-at 0     no scheduled trip: the instructor trips a unit from the page
  http://127.0.0.1:8101/?role=trainee        the same page without the instructor controls

The plant, the stored start (IC-NORMAL), the recorder and the journal are those of pf/exercise.py. The only difference is
where the action list comes from: here each action is applied when the page sends it. A session whose actions match a
scripted case gives the same numbers (tests/test_exercise_live.py).

Trainee actions      pad steam set points (target and ramp), OTSG cooling flow back to full, purge, light-off, XV-5783 reset
Instructor actions   run, pause, speed, trip a unit, save and restore a state, replay from just before the trip, debrief

Shown on the page: model values without instrument noise, and alarms as true limit crossings (the historian's alarm
rules: limit, deadband, on and off delay). Debrief writes out/exercise_live/<session>/: series.parquet, historian.csv
(model points only, simulated SP and OP), journal.csv, debrief.md, debrief.png. Acknowledgements are not written:
nobody acknowledges alarms here.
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
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
from pf import build_historian as bh  # noqa: E402
from pf import exercise as ex  # noqa: E402
from pf import ic_normal as icn  # noqa: E402
from pf.steam_section import N_OTSG, N_PAD, P  # noqa: E402

OUT = ROOT / "out" / "exercise_live"
PAGE = Path(__file__).with_name("exercise_live.html")
DT = ex.DT
MAX_S = 8 * 3600                                         # a session pauses itself here
SPEEDS = (1, 10, 60, 300)
TRAINEE, INSTRUCTOR = "operator (trainee)", "instructor"
P_SP = P["P_hdr_design"] / 1e3 - 101.325
TREND = ["t_s", "P_hdr_kPag", "w_pad_total_th", "pad_sp_th", "x_dem_pct", "lvl_fd_pct"]   # columns sent to the page
REFERENCE = {"cut_6": "scripted: cut at T+6", "cut_12": "scripted: cut at T+12", "no_cut": "scripted: no cut"}


class Refused(Exception):
    """An action the plant state does not allow; the text goes to the page."""


class LiveRun(ex.Run):
    def apply(self, a):
        st = self.p.steam
        if a["kind"] == "purge":
            st.purge(a["unit"])
        elif a["kind"] == "light_off":
            st.light_off(a["unit"], a["minutes"])
        elif a["kind"] == "xv_reset":
            st.xv_reset()
        else:
            return super().apply(a)
        self.applied.append(dict(a, t_applied=self.p.t))


class Session:
    """One trainee session. Every method that touches the plant holds self.lock."""

    def __init__(self, turnup=ex.TURNUP, drum_lambda=ex.DRUM_LAMBDA, trip_at=300, trip_unit=2, speed=1, thread=True):
        self.case = dict(name="live", actions=[], turnup=turnup, drum_lambda=drum_lambda, sample=True)
        self.trip_at, self.trip_unit = (trip_at if trip_at and trip_at > 0 else None), trip_unit
        self.lock = threading.RLock()
        self.run = LiveRun(self.case)
        self.model = self.run.p.steam.m                  # static equations: one copy, shared by every restored state
        self.tripped = trip_unit
        self.t0, self.n_act, self.epoch = None, 0, 0     # trip time, actions so far, state generation (changes on restore)
        self.running, self.speed, self.msg, self.stop = False, speed, "Ready. Press Run.", False
        self.stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.ctx = ex.context()
        self.loops = [(loop, spec) for loop, _pids, spec in self.ctx["jobs"] if ex.have_columns(loop, self.run.p.rows[0])]
        self.cols = sorted({c for loop, _ in self.loops for c in bh.cols_of(bh.MAP[loop][0])} | set(TREND) - {"pad_sp_th"})
        self.series = {c: [] for c in self.cols}
        self.series["pad_sp_th"] = []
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

    def _sync(self):
        rows, n = self.p.rows, len(self.series["t_s"])
        for r in rows[n:]:
            for c in self.cols:
                self.series[c].append(float(r[c]))
            self.series["pad_sp_th"].append(float(sum(r[f"x_pad_sp{j+1}"] for j in range(N_PAD))))

    def advance(self, seconds):
        """Step the plant; the scheduled trip is applied on the way. Returns the seconds actually stepped."""
        with self.lock:
            p, done = self.p, 0
            while done < seconds and p.t < MAX_S:
                if self.trip_at is not None and self.t0 is None and p.t >= self.trip_at - 1e-9:
                    self._trip(self.trip_unit, "main flame failure (scheduled)")
                p.step(1.0)
                done += 1
                if round(p.t) % DT == 0:
                    self.run.record()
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
    def _act(self, kind, target, actor, trigger, **kw):
        self.n_act += 1
        a = dict(id=f"A{self.n_act:02d}", t=self.p.t, kind=kind, target=target, actor=actor, trigger=trigger, **kw)
        self.run.apply(a)
        return a

    def _trip(self, unit, trigger):
        if self.p.steam.state[unit] not in ("RUNNING", "FIRING"):
            raise Refused(f"OTSG-{unit + 1} is {self.p.steam.state[unit]}; nothing to trip")
        if self.t0 is None:
            self.save("before trip")
            self.t0, self.tripped = self.p.t, unit
        self._act("trip", f"OTSG-{unit + 1} burner", "initiating event", trigger, unit=unit)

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

    def _unit(self, c, *states):
        i = int(c["unit"]) - 1
        if not 0 <= i < N_OTSG:
            raise Refused(f"there is no OTSG-{i + 1}")
        s = self.p.steam.state[i]
        if s not in states:
            raise Refused(f"OTSG-{i + 1} is {s}; needs {' or '.join(states)}")
        return i

    def _command(self, c):
        cmd, st = c.pop("cmd"), self.p.steam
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
        if cmd == "pad":
            pct, minutes = float(c["pct"]), float(c["minutes"])
            if not 50 <= pct <= 100 or not 0 <= minutes <= 60:
                raise Refused("pad steam target 50 to 100 %, ramp 0 to 60 min")
            if abs(pct / 100 - st.pad_target) < 1e-9:
                raise Refused(f"pad steam target is already {pct:g} %")
            a = self._act("pad_steam", "pad steam set-point factor", TRAINEE, "trainee", factor=pct / 100, minutes=minutes)
            return f"{self.clock()}  {ex.action_text(a)}."
        if cmd == "cooling":
            i = self._unit(c, "TRIPPED")
            if st.t_trip[i] is None:
                raise Refused(f"OTSG-{i + 1} is already on full cooling flow")
            a = self._act("cooling_back", f"OTSG-{i + 1} pass flow", TRAINEE, "trainee", unit=i)
        elif cmd == "purge":
            a = self._act("purge", f"OTSG-{self._unit(c, 'TRIPPED') + 1} burner", TRAINEE, "trainee", unit=int(c["unit"]) - 1)
        elif cmd == "light":
            i, minutes = self._unit(c, "PURGE"), float(c.get("minutes", 30))
            if not 10 <= minutes <= 120:
                raise Refused("light-off ramp 10 to 120 min")
            if st.light_req[i] is not None:
                raise Refused(f"OTSG-{i + 1} light-off is already requested: {st.not_permitted(i)}")
            a = self._act("light_off", f"OTSG-{i + 1} burner", TRAINEE, "trainee", unit=i, minutes=minutes)
            wait = st.not_permitted(i) if st.state[i] == "PURGE" else ""
            return f"{self.clock()}  {ex.action_text(a)}." + (f" Waiting: {wait}." if wait else "")
        elif cmd == "xv_reset":
            if st.xv_open:
                raise Refused("XV-5783 is open")
            if st.meas["lvl_fd_pct"] >= P["fd_trip_hi"]:
                raise Refused(f"flash drum level {st.meas['lvl_fd_pct']:.0f} % is still at or above the trip limit {P['fd_trip_hi']:g} %")
            a = self._act("xv_reset", "XV-5783", TRAINEE, "trainee")
        elif cmd == "trip":
            self._trip(self._unit(c, "RUNNING", "FIRING"), "main flame failure (instructor)")
            return f"{self.clock()}  OTSG-{int(c['unit'])} tripped."
        elif cmd == "save":
            name = str(c.get("name") or self.clock())[:40]
            self.save(name)
            return f"State saved as '{name}'."
        elif cmd in ("restore", "replay", "restart"):
            name = {"replay": "before trip", "restart": "start"}.get(cmd) or str(c["name"])
            if name not in self.snaps:
                raise Refused(f"no saved state '{name}'")
            self.restore(name)
            if cmd == "replay":                                    # the same trip again, so the trainee starts from the same moment
                self._trip(self.tripped, "main flame failure (replay)")
                return f"Back at the trip of OTSG-{self.tripped + 1}, paused. Press Run."
            return f"Restored '{name}', paused at {self.clock()}."
        elif cmd == "debrief":
            return self.debrief()
        else:
            raise Refused(f"unknown command '{cmd}'")
        return f"{self.clock()}  {ex.action_text(a)}."

    # ------------------------------------------------------------------ saved states
    def save(self, name):
        with self.lock:
            self.snaps[name] = pickle.dumps(dict(k=self.run.k, applied=self.run.applied, plant=icn.snapshot(self.p), t0=self.t0, n_act=self.n_act))

    def restore(self, name):
        with self.lock:
            s = pickle.loads(self.snaps[name])
            r = LiveRun.__new__(LiveRun)
            r.case, r.k, r.applied = self.case, s["k"], s["applied"]
            r.p = pickle.loads(s["plant"])
            r.p.steam.m = self.model
            self.run, self.t0, self.n_act = r, s["t0"], s["n_act"]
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
                    last[kind].update(active=False, rtn=self.clock(i * DT))
        out.sort(key=lambda a: (not a["active"], -a["t_on"], a["tag"]))
        self.alarm_list, self.alarm_n = out, n
        return out

    def state(self, since=0, epoch=None):
        with self.lock:
            st, row, n = self.p.steam, self.p.rows[-1], len(self.series["t_s"])
            since = since if epoch == self.epoch else 0
            units = [dict(n=i + 1, state=st.state[i], steam_th=3.6 * row[f"w_steam{i+1}_kgs"], pass_th=0.9 * row[f"w_bfw{i+1}_kgs"],
                          quality=row[f"quality{i+1}_pct"], level=row[f"lvl_sep{i+1}_pct"], fuel=row[f"fuel{i+1}_Sm3h"],
                          full_cooling=st.state[i] == "TRIPPED" and st.t_trip[i] is None,
                          waiting=st.not_permitted(i) if st.light_req[i] is not None else "",
                          override=st.ovr[i] is not None) for i in range(N_OTSG)]
            lim = self.ctx["inst"]
            return dict(epoch=self.epoch, n=n, since=since, t=self.p.t, t0=self.t0, clock=self.clock(), running=self.running, speed=self.speed,
                        msg=self.msg, cols=TREND, rows=[[round(self.series[c][k], 3) for c in TREND] for k in range(since, n)],
                        units=units, pad_pct=100 * st.pad_factor, pad_target=100 * st.pad_target, xv_open=bool(st.xv_open),
                        now=dict(P_hdr=row["P_hdr_kPag"], pad_th=row["w_pad_total_th"], dem=row["x_dem_pct"], lvl_fd=row["lvl_fd_pct"],
                                 P_fd=row["P_fd_kPag"]),
                        ref=dict(P_sp=P_SP, P_L=lim["PIC-5601"]["L"], turnup=100 * self.case["turnup"], fd_H=lim["LIC-5702"]["H"],
                                 fd_trip=P["fd_trip_hi"]),
                        alarms=self.alarm_list[:60], n_active=sum(a["active"] for a in self.alarm_list),
                        events=[dict(t=self.clock(t), unit=u, text=x) for t, u, x in st.log[-40:]][::-1],
                        snaps=list(self.snaps), speeds=SPEEDS, scheduled=self.trip_at is not None and self.t0 is None)

    # ------------------------------------------------------------------ debrief
    def table(self):
        return pd.DataFrame(self.p.rows)

    def metrics(self, df, t0, applied=None):
        """Figures of one run from its trip onward. df: recorded series; t0: trip time, s."""
        d = df[df["t_s"] >= t0]
        p, t = d["P_hdr_kPag"].to_numpy(float), (d["t_s"].to_numpy(float) - t0) / 60
        low = float(self.ctx["inst"]["PIC-5601"]["L"])
        k = int(np.argmin(p))
        m = dict(minutes=float(t[-1]), p_min=float(p[k]), t_min=float(t[k]), p_end=float(p[-1]), below_L_min=float((p < low).sum() * DT / 60),
                 drum_peak=float(d["lvl_fd_pct"].max()),
                 steam_short_t=float(((d["w_pad_total_th"].iloc[0] - d["w_pad_total_th"]).clip(lower=0)).sum() * DT / 3600))
        if applied is not None:
            first = next((a for a in applied if a["kind"] == "pad_steam" and a["t_applied"] >= t0), None)
            m["first_action"] = f"T+{(first['t_applied'] - t0) / 60:.1f} min, to {first['factor'] * 100:.0f} % over {first['minutes']:g} min" if first else "none"
        return m

    def debrief(self):
        """Write the session to out/exercise_live/<session>/ and return where it went."""
        with self.lock:
            if self.t0 is None:
                raise Refused("no trip yet: nothing to debrief")
            df, name = self.table(), f"live_{self.stamp}"
            if df["t_s"].iloc[-1] - self.t0 < 600:
                raise Refused("run at least 10 min past the trip before the debrief")
            d = OUT / name
            d.mkdir(parents=True, exist_ok=True)
            raw = d / "series.parquet"
            df.to_parquet(raw, index=False)
            case = dict(self.case, name=name, t0=self.t0, t_end=float(self.p.t), actions=[dict(a) for a in self.run.applied])
            ex.CASES[name] = case                                  # the sample and journal builders read the case by name
            try:
                lines, loops = ex.build_sample(name, df, self.ctx, raw)
                j = ex.journal(name, df, self.run.applied, list(self.p.steam.log), loops, self.ctx)
            finally:
                del ex.CASES[name]
            j = j[j["record_type"] != "acknowledgement"]
            (d / "historian.csv").write_text("Time,Asset,Signal,Value,Unit,Quality,Source tag\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            j.to_csv(d / "journal.csv", index=False, lineterminator="\n")
            me = self.metrics(df, self.t0, self.run.applied)
            refs = {}
            for ref, label in REFERENCE.items():
                f = ex.OUT / ref / "series.parquet"
                if f.exists():
                    r = pd.read_parquet(f)
                    r = r[r["t_s"] <= ex.LEAD + me["minutes"] * 60 + 1e-9]
                    refs[label] = (r, self.metrics(r, ex.LEAD))
            (d / "debrief.md").write_text(self._report(name, me, refs, j), encoding="utf-8", newline="\n")
            self._plot(d / "debrief.png", df, refs)
            return f"Debrief written to {d.relative_to(ROOT).as_posix()}/ (debrief.md, debrief.png, journal.csv, historian.csv)."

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


# ---------------------------------------------------------------------- web server
def handler(session):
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
                s = session.state(int(q.get("since", ["0"])[0]), int(q.get("epoch", ["-1"])[0]))
                return self._send(json.dumps(s, default=float))
            self._send("not found", "text/plain", 404)

        def do_POST(self):
            if urlparse(self.path).path != "/cmd":
                return self._send("not found", "text/plain", 404)
            try:
                c = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except ValueError:
                return self._send(json.dumps(dict(msg="Refused: not JSON")), code=400)
            self._send(json.dumps(dict(msg=session.command(c))))

        def log_message(self, *a):
            pass
    return H


def serve(session, port=8101):
    """The server, bound to this machine only. Call serve_forever() on it."""
    return ThreadingHTTPServer(("127.0.0.1", port), handler(session))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8101)
    ap.add_argument("--trip-at", type=float, default=300, help="OTSG-3 trips this many seconds after the start; 0 = instructor only")
    ap.add_argument("--turnup", type=float, default=ex.TURNUP, help="largest steam rate of one OTSG, x design")
    ap.add_argument("--drum-lambda", type=float, default=ex.DRUM_LAMBDA, help="closed-loop time of LIC-5702, s")
    ap.add_argument("--speed", type=int, default=1, choices=SPEEDS)
    a = ap.parse_args()
    if not icn.IC_FILE.exists():
        print("no stored normal state: python pf/ic_normal.py")
        return 1
    print("loading the stored normal state ...", flush=True)
    s = Session(a.turnup, a.drum_lambda, a.trip_at, speed=a.speed)
    srv = serve(s, a.port)
    print(f"instructor  http://127.0.0.1:{a.port}/\ntrainee     http://127.0.0.1:{a.port}/?role=trainee\nCtrl+C stops it.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    s.stop = True
    return 0


if __name__ == "__main__":
    sys.exit(main())
