"""Narrated, animated video of SCN-101 (OTSG-3 trip on main flame failure and restart), placement PL-002.

    python tools/make_video.py [--workers 6] [--fps 30] [--silent] [--preview T_SECONDS ...]

Operator training video. A schematic of the steam plant (five OTSGs, their HP separators, the HP steam header,
six well pads and the blowdown flash drum) is animated from the dynamic simulation (computed historian,
out/historian), with the header pressure and the OTSG-3 separator level trended underneath. A female voice
(Kokoro af_heart) explains what the plant does, which alarms come in, what the operator does and what to watch.
Every number shown or spoken comes from the simulation historian and its event journal; physics only.

Synchronisation: each narration line owns a span of plant time. Its audio is made first; the video then spends
exactly that line's audio length moving through that span, so what is said and what is shown cannot drift apart.

Writes out/video/PL-002_SCN-101.mp4, .srt and _narration.txt (all under out/video/, which git ignores).
Kokoro: KOKORO_HOME (default D:/Packages/kokoro_tts) holds venv/, kokoro-v1.0.onnx and voices-v1.0.bin.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import textwrap
import wave
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "out" / "video"
PID, SID = "PL-002", "SCN-101"
TMP = OUT / f"_tmp_{PID}"
KOKORO = Path(os.environ.get("KOKORO_HOME", r"D:\Packages\kokoro_tts"))
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
W, H = 1920, 1080
PHASES = ["1  Normal", "2  Trip", "3  Header sags", "4  Restart", "5  Summary"]
LEAD, GAP, PHASE_GAP, TAIL = 0.8, 0.45, 0.9, 2.5

OTSG = [1, 2, 3, 4, 5]
TAGS = ([f"{p}-5{k}{s}" for k in OTSG for p, s in (("BS", "88"), ("FIC", "21"), ("LIC", "41"), ("PI", "37"), ("FI", "42"))]
        + ["PIC-5601", "FI-5602", "LIC-5702"] + [f"FI-561{i}" for i in range(1, 7)])

SAY = [(r"\bSAGD\b", "Saag-Dee"), (r"\bOTSGs\b", "O T S Gs"), (r"\bOTSG-?\s?", "O T S G "), (r"\bBMS\b", "B M S"),
       (r"\bkPag\b", "kilopascals"), (r"\bSm³/h\b", "standard cubic metres per hour"), (r"\bt/h\b", "tonnes per hour"),
       (r"\s?%", " percent"), (r"\bT\+(\d+) min\b", r"T plus \1 minutes"), (r"\b(\d+) min\b", r"\1 minutes"),
       (r"\b(\d+) s\b", r"\1 seconds"), (r"\bT0\b", "T zero")]


def spoken(text):
    """Caption -> what the voice says (acronyms, units, SAGD said as Saag-Dee)."""
    for pat, rep in SAY:
        text = re.sub(pat, rep, text)
    return text


# ---------------------------------------------------------------- data and narration script
def load():
    """Simulation historian on a 5 s grid (minutes from T0), alarm limits, first alarm times and operator actions."""
    from pf.compare_scripted import COMP, SCRIPTED, first_alarms, on_grid, read_window
    pl = pd.read_csv(COMP / "answer_key" / "placements.csv", dtype=str).set_index("Placement ID").loc[PID]
    T0 = datetime.fromisoformat(pl["T0"][:19])
    t_a, t_b = datetime.fromisoformat(pl["Window start"][:19]), datetime.fromisoformat(pl["Window end"][:19])
    c = read_window(COMP, TAGS, t_a, t_b)
    d = {k: on_grid(c[k], t_a, t_b) for k in TAGS}
    d["tm"] = (np.arange(len(d["PIC-5601"])) * 5 + (t_a - T0).total_seconds()) / 60.0
    pts = pd.read_csv(SCRIPTED / "points.csv", dtype=str, keep_default_na=False).set_index("Source tag")  # tag list: alarm limits only
    lim = {k: {a: float(pts.loc[f"BS.{k}.PV", a]) for a in ("L", "H") if pts.loc[f"BS.{k}.PV", a]}
           for k in ("PIC-5601", "LIC-5341", "PI-5337", "LIC-5702")}
    fc = first_alarms(COMP, t_a, t_b)
    rel = lambda k: (fc[k] - T0).total_seconds() / 60 if k in fc else None  # noqa: E731
    ev = pd.read_csv(COMP / "events.csv", dtype=str, keep_default_na=False)
    ev["t"] = [(datetime.fromisoformat(x[:19]) - T0).total_seconds() / 60 for x in ev["Time"]]
    ops = ev[(ev.t >= d["tm"][0]) & (ev.t <= d["tm"][-1]) & ev["Event type"].isin(["OPERATOR_CHANGE", "OPERATOR_ENTRY"])]
    op = {}
    for t, a in zip(ops.t, ops["State/Action"], strict=True):
        for key, pat in (("cut", "set points to"), ("purge", "purge"), ("light", "Light-off"), ("back", "back to")):
            if pat in a and key not in op:
                op[key] = (float(t), a)
    n = dict(lh=rel("LIC-5341 H"), pl=rel("PIC-5601 L"), ll=rel("LIC-5341 L"), op=op)
    return d, lim, n


def script(d, lim, n):
    """Narration lines: dict(phase, t0, t1 [min from T0], cap, focus [targets], call [(target, text, colour)])."""
    tm = d["tm"]
    at = lambda k, t: float(np.interp(t, tm, d[k]))  # noqa: E731
    first = lambda cond: float(tm[np.argmax(cond)])  # noqa: E731
    p, fg3, lv3, fi = d["PIC-5601"], d["FIC-5321"], d["LIC-5341"], d["FI-5602"]
    t_trip = first(d["BS-5388"] < 0.5)
    t_f0 = first((tm > t_trip) & (fg3 < 0.01 * fg3[0]))
    t_min = float(tm[np.nanargmin(p)])
    pL = lim["PIC-5601"]["L"]
    op, L = n["op"], []

    def line(phase, t0, t1, cap, focus=(), call=()):
        L.append(dict(phase=phase, t0=float(t0), t1=float(t1), cap=cap, focus=list(focus), call=list(call)))

    t0 = float(tm[0])
    line(0, t0, t0 + 1, "Five once-through steam generators, the OTSGs, make the high-pressure steam for the SAGD field.", ["otsgs"])
    line(0, t0 + 1, t0 + 3, "Each OTSG feeds a separator. Steam goes up to the header; the water goes to blowdown.", ["drums", "flash"])
    line(0, t0 + 3, t_trip - 0.4, f"The header holds {p[0]:,.0f} kPag and sends {fi[0]:.0f} t/h of steam to six well pads.", ["card", "field"])
    line(1, t_trip - 0.4, t_trip + 0.2, "At T0, the flame scanner on OTSG-3 loses the main flame, and the burner management system trips it.",
         ["otsg3"], [("otsg3", "BMS trip", "warn")])
    line(1, t_trip + 0.2, 1.5, f"Fuel gas falls from {fg3[0]:,.0f} Sm³/h to zero in {(t_f0 - t_trip) * 60:.0f} s. "
         "With no firing, the water in the tubes stops boiling.", ["otsg3"])
    if n["lh"] is not None:
        line(1, 1.5, 4.8, f"The water carries over into the OTSG-3 separator. The level hits its high alarm at T+{n['lh']:.0f} min, "
             f"and reaches {at('LIC-5341', 4.8):.0f} % by T+5 min.", ["drum3", "chart_l"], [("drum3", f"High alarm T+{n['lh']:.0f} min", "warn")])
    pl_t = n["pl"] if n["pl"] is not None else 5.0
    line(2, 4.8, pl_t + 0.4, f"OTSG-3 was making {d['FI-5342'][0]:.0f} t/h, a fifth of the steam. "
         f"Header pressure falls through its {pL:,.0f} kPag low alarm at T+{pl_t:.0f} min.",
         ["card", "chart_p"], [("card", f"Low alarm {pL:,.0f} kPag", "warn")])
    pct, fi_cut = "88", at("FI-5602", t_min + 10)
    if "cut" in op:
        tc, act = op["cut"]
        m = re.search(r"(\d+)\s*%", act)
        pct = m.group(1) if m else pct
        line(2, pl_t + 0.4, tc + 2, f"The operator starts to cut the pad steam set points to {pct} %. Steam to the field is {at('FI-5602', tc + 2):.0f} t/h "
             f"at T+{tc + 2:.0f} min and still falling.", ["field"], [("field", f"Pad steam to {pct} %", "warn")])
    t_o = tc + 2 if "cut" in op else pl_t + 0.4
    span = (tm >= t_o) & (tm <= t_min)
    fuel_max = max(np.nanmax(d[f"FIC-5{k}21"][span]) for k in OTSG if k != 3)
    line(2, t_o, t_min, f"The other four OTSGs fire harder, up to {fuel_max:,.0f} Sm³/h of fuel gas.", ["others"])
    line(2, t_min, 40, f"The header bottoms out at {np.nanmin(p):,.0f} kPag at T+{t_min:.0f} min. At T+40 min it reads {at('PIC-5601', 40):,.0f} kPag.", ["card", "chart_p"],
         [("card", f"Low point {np.nanmin(p):,.0f} kPag", "p")])
    t_purge = op["purge"][0] if "purge" in op else 90.0
    line(2, 40, t_purge - 0.5, "OTSG-3 stays down for an hour and a half. Here, that passes in a few seconds.", ["otsg3"])
    t_light = op["light"][0] if "light" in op else 100.0
    line(3, t_purge - 0.5, t_light - 0.5, f"At T+{t_purge:.0f} min, the operator resets the burner management system, and the furnace is purged.",
         ["otsg3"], [("otsg3", "Purge", "p")])
    line(3, t_light - 0.5, 118, f"At T+{t_light:.0f} min, light-off. Firing ramps up over 30 min, and the OTSG-3 outlet pressure builds back.",
         ["otsg3"], [("otsg3", "Light-off", "on")])
    t_back = op["back"][0] if "back" in op else 130.0
    lmin = round(float(np.nanmin(lv3[tm > t_trip]))) + 0
    if n["ll"] is not None:
        line(3, 118, t_back - 0.5, f"As OTSG-3 makes steam again, its separator drains to {lmin} %, and the low alarm comes in at "
             f"T+{n['ll']:.0f} min. Watch this level at every restart.", ["drum3", "chart_l"],
             [("drum3", f"Low alarm T+{n['ll']:.0f} min", "warn")])
    line(3, t_back - 0.5, 168, f"Pad steam goes back to 100 %. The header peaks at {np.nanmax(p):,.0f} kPag, and reads {at('PIC-5601', 168):,.0f} kPag at T+168 min.",
         ["field", "card"])
    t_rec = first((tm > t_min) & (p >= pL))
    line(4, 168, 178, f"The header fell to {np.nanmin(p):,.0f} kPag, and was back above {pL:,.0f} kPag at T+{t_rec:.0f} min.")
    line(4, 178, 188, f"Watch the OTSG-3 separator: it fills to {np.nanmax(lv3):.0f} % after the trip, and drains to {lmin} % at restart.")
    line(4, 188, float(tm[-1]), f"One OTSG tripped and restarted. Pad steam was cut to {pct} %. "
         f"At the end the header reads {p[-1]:,.0f} kPag, against {p[0]:,.0f} before the trip.")
    cards = [("Header pressure", f"Low {np.nanmin(p):,.0f} kPag at T+{t_min:.0f} min, back above L alarm at T+{t_rec:.0f} min"),
             ("OTSG-3 separator level", f"Fills to {np.nanmax(lv3):.0f} % after the trip, drains to {lmin} % at restart"),
             ("Steam to well pads", f"{fi[0]:.0f} to {fi_cut:.0f} t/h with set points at {pct} %, back to {fi[-1]:.0f} t/h")]
    return L, cards


# ---------------------------------------------------------------- narration audio and timeline
def narrate(lines, silent):
    """Per-line audio (Kokoro); joined track to TMP/track.wav. Returns slots and total seconds."""
    TMP.mkdir(parents=True, exist_ok=True)
    sr = 24000
    if silent:
        clips = [np.zeros(int(max(2.5, len(x["cap"]) / 15.0) * sr), np.int16) for x in lines]
    else:
        py = KOKORO / "venv" / "Scripts" / "python.exe"
        for f in (py, KOKORO / "kokoro-v1.0.onnx", KOKORO / "voices-v1.0.bin"):
            if not f.exists():
                raise FileNotFoundError(f"Kokoro TTS not found: {f} (set KOKORO_HOME)")
        spec = TMP / "lines.json"
        spec.write_text(json.dumps([{"text": spoken(x["cap"]), "path": str(TMP / f"line_{i:02d}.wav")}
                                    for i, x in enumerate(lines)]), encoding="utf-8")
        subprocess.run([str(py), str(Path(__file__).with_name("kokoro_tts.py")), str(spec), str(KOKORO / "kokoro-v1.0.onnx"),
                        str(KOKORO / "voices-v1.0.bin"), VOICE, "1.0"], check=True)
        clips = []
        for i in range(len(lines)):
            with wave.open(str(TMP / f"line_{i:02d}.wav")) as w:
                sr = w.getframerate()
                clips.append(np.frombuffer(w.readframes(w.getnframes()), np.int16))
    sil = lambda s: np.zeros(int(round(s * sr)), np.int16)  # noqa: E731
    track, slots, t = [sil(LEAD)], [], LEAD
    for i, c in enumerate(clips):
        gap = PHASE_GAP if i + 1 < len(lines) and lines[i + 1]["phase"] != lines[i]["phase"] else GAP
        dur = len(c) / sr
        slots.append({"start": t, "speech": dur, "end": t + dur + gap})
        track += [c, sil(gap)]
        t += dur + gap
    track.append(sil(TAIL))
    audio = np.concatenate(track)
    with wave.open(str(TMP / "track.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(audio.tobytes())
    return slots, len(audio) / sr


def where(tv, slots, lines):
    """Video time -> (line index, plant time in min from T0, seconds since the line started)."""
    if tv < slots[0]["start"]:
        return 0, lines[0]["t0"], 0.0
    for i, s in enumerate(slots):
        if tv < s["end"]:
            f = (tv - s["start"]) / (s["end"] - s["start"])
            return i, lines[i]["t0"] + f * (lines[i]["t1"] - lines[i]["t0"]), tv - s["start"]
    return len(slots) - 1, lines[-1]["t1"], tv - slots[-1]["start"]


# ---------------------------------------------------------------- scene geometry (pixels, origin bottom left)
HDR_Y, MAN_X = 860, 1560
XC = {k: 170 + 270 * (k - 1) for k in OTSG}                 # furnace centre x
FUR_Y, FUR_H, FUR_W = 560, 200, 120                          # furnace bottom, height, width
DRUM = (40, 776, 110, 48)                                    # separator: x offset from XC, y, w, h
BD_Y = 500                                                   # blowdown header
FLASH = (1400, 470, 120, 60)                                 # blowdown flash drum x, y, w, h
PADS_Y = [820 - 56 * i for i in range(6)]
C = dict(bg="#F6F7F9", edge="#3B4652", pipe="#E6EAEF", steam="#8793A0", water="#7DB3E3", water_d="#4F8FC9", txt="#1F2A36",
         mute="#6B7785", p="#1f77b4", lvl="#ff7f0e", on="#2E9E5B", off="#9AA4AF", warn="#C0392B", card="#FFFFFF", focus="#1f77b4",
         flame="#F28C28", flame_in="#FFD23F", fire_bg="#FFF4E8", dark_bg="#E4E8EC", scr="#8C9AAB")
TARGETS = {                                                  # focus box centre x, y, w, h
    "otsgs": (710, 660, 1260, 270), "drums": (830, 800, 1220, 90), "flash": (1460, 500, 190, 110),
    "card": (400, 940, 600, 112), "field": (1720, 720, 360, 420), "otsg3": (XC[3], 660, 170, 250),
    "drum3": (XC[3] + 95, 800, 170, 84), "others": (710, 660, 1260, 270),
    "chart_p": (508, 203, 860, 250), "chart_l": (1470, 203, 860, 250)}
CALL_AT = {"otsg3": (XC[3], 655), "drum3": (XC[3] + 95, 925), "card": (400, 862), "field": (1720, 490)}


def along(path, s):
    dd = np.hypot(*np.diff(path, axis=0).T)
    cum = np.r_[0, np.cumsum(dd)]
    s = np.mod(s, cum[-1])
    return np.interp(s, cum, path[:, 0]), np.interp(s, cum, path[:, 1])


# ---------------------------------------------------------------- drawing
class Scene:
    def __init__(self, tl):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import patches
        self.plt, self.pa = plt, patches
        plt.rcParams.update({"font.family": "Segoe UI", "font.size": 12})
        self.slots, self.lines, self.cards, self.lim = tl["slots"], tl["lines"], tl["cards"], tl["lim"]
        z = np.load(TMP / "data.npz")
        self.d = {k: z[k] for k in z.files}
        self.tm = self.d["tm"]
        self.fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=C["bg"])
        self.ax = self.fig.add_axes([0, 0, 1, 1]); self.ax.set_xlim(0, W); self.ax.set_ylim(0, H); self.ax.axis("off")
        self.off = np.random.default_rng(7).uniform(-1, 1, 80)
        self.static()
        self.charts()
        self.dyn = []

    px = staticmethod(lambda p: p * 0.72)                                # pixels -> points at dpi 100

    def pipe(self, pts, width=16, z=2):
        x, y = np.array(pts, float).T
        self.ax.plot(x, y, color=C["edge"], lw=self.px(width + 6), solid_capstyle="round", solid_joinstyle="round", zorder=z)
        self.ax.plot(x, y, color=C["pipe"], lw=self.px(width), solid_capstyle="round", solid_joinstyle="round", zorder=z + 0.5)

    def drum(self, k):
        dx, y, w, h = DRUM
        return (XC[k] + dx, y, w, h)

    def static(self):
        ax, pa = self.ax, self.pa
        ax.text(40, 1042, "OTSG-3 trip and restart", fontsize=27, weight="bold", color=C["txt"], va="center")
        ax.text(42, 1006, "SAGD central plant steam system: dynamic simulation of scenario SCN-101, for operator training",
                fontsize=13, color=C["mute"], va="center")
        # header, manifold to the pads, pad lines
        self.pipe([(90, HDR_Y), (MAN_X, HDR_Y), (MAN_X, PADS_Y[-1])], 22)
        for i, y in enumerate(PADS_Y):
            self.pipe([(MAN_X, y), (1690, y)], 10)
            ax.add_patch(pa.FancyBboxPatch((1690, y - 17), 74, 34, boxstyle="round,pad=0,rounding_size=7", fc=C["edge"], ec="none", zorder=5))
            ax.text(1727, y, f"Pad {i + 1}", fontsize=12, weight="bold", color="white", ha="center", va="center", zorder=6)
        ax.text(MAN_X + 40, HDR_Y + 72, "Steam to well pads, FI-5602", fontsize=13, color=C["mute"], va="center")
        ax.text(1250, HDR_Y + 28, "HP steam header", fontsize=13, color=C["mute"])
        # blowdown header and flash drum
        self.pipe([(XC[1] + 130, BD_Y), (FLASH[0], BD_Y)], 10)
        fx, fy, fw, fh = FLASH
        self.flash = pa.FancyBboxPatch((fx, fy), fw, fh, boxstyle="round,pad=0,rounding_size=26", fc=C["pipe"], ec=C["edge"], lw=self.px(4), zorder=4)
        ax.add_patch(self.flash)
        ax.add_patch(pa.FancyBboxPatch((fx, fy), fw, fh, boxstyle="round,pad=0,rounding_size=26", fc="none", ec=C["edge"], lw=self.px(4), zorder=9))
        ax.text(fx + fw / 2, fy - 20, "Blowdown flash drum V-5701", fontsize=11.5, color=C["mute"], ha="center", va="center")
        ax.text(XC[1] + 140, BD_Y - 22, "blowdown", fontsize=11, color=C["mute"], style="italic")
        # OTSGs and separators
        self.drums = {}
        for k in OTSG:
            x = XC[k]
            self.pipe([(x, FUR_Y + FUR_H), (x, 800), (x + DRUM[0], 800)], 12)
            dx, dy, dw, dh = self.drum(k)
            self.pipe([(dx + dw / 2, dy + dh), (dx + dw / 2, HDR_Y)], 12)
            self.pipe([(dx + 90, dy), (dx + 90, BD_Y)], 8)
            shell = pa.FancyBboxPatch((dx, dy), dw, dh, boxstyle="round,pad=0,rounding_size=22", fc=C["pipe"], ec=C["edge"], lw=self.px(4), zorder=4)
            ax.add_patch(shell); self.drums[k] = shell
            ax.add_patch(pa.FancyBboxPatch((dx, dy), dw, dh, boxstyle="round,pad=0,rounding_size=22", fc="none", ec=C["edge"], lw=self.px(4), zorder=9))
            ax.text(x, FUR_Y + FUR_H - 24, f"OTSG-{k}", fontsize=14, weight="bold", color=C["txt"], ha="center", va="center", zorder=8)
        ax.text(W - 20, 12, "Schematic. All numbers come from the dynamic simulation of the plant.",
                fontsize=10, color=C["mute"], ha="right")
        # header pressure card
        ax.add_patch(pa.FancyBboxPatch((110, 892), 580, 96, boxstyle="round,pad=0,rounding_size=12", fc=C["card"], ec="#D5DAE0", lw=self.px(1.5), zorder=5))
        ax.text(130, 970, "HP steam header pressure, PIC-5601", fontsize=12.5, color=C["mute"], va="center", zorder=6)
        self.bar = (130, 902, 540, 10, 8000.0, 10000.0)
        bx, by, bw, bh, lo, hi = self.bar
        ax.add_patch(pa.Rectangle((bx, by), bw, bh, fc="#EEF1F4", ec="none", zorder=6))
        for kind in ("L", "H"):
            v = self.lim["PIC-5601"].get(kind)
            if v:
                xa = bx + bw * (v - lo) / (hi - lo)
                ax.plot([xa, xa], [by - 5, by + bh + 5], color="#8A8F96", lw=self.px(1.8), ls=(0, (4, 3)), zorder=8)
                ax.text(xa + (4 if kind == "L" else -4), by + bh + 10, f"{kind} {v:,.0f}", fontsize=10, color=C["mute"], ha="left" if kind == "L" else "right", zorder=8)
        # phase stepper
        self.chips = []
        x = 1010
        for name in PHASES:
            wch = 60 + 9.3 * len(name)
            pch = pa.FancyBboxPatch((x, 1026), wch, 34, boxstyle="round,pad=0,rounding_size=17", fc="#E3E7EC", ec="none", zorder=5)
            t = ax.text(x + wch / 2, 1043, name, fontsize=12.5, color=C["mute"], ha="center", va="center", zorder=6)
            ax.add_patch(pch); self.chips.append((pch, t)); x += wch + 10

    def charts(self):
        tm = self.tm
        self.cax = []
        for rect, col, colr, ylab, ylim, key in (
                ([0.052, 0.085, 0.425, 0.205], "PIC-5601", C["p"], "Header pressure (kPag)", (8000, 10000), "PIC-5601"),
                ([0.553, 0.085, 0.425, 0.205], "LIC-5341", C["lvl"], "OTSG-3 separator level (%)", (-5, 108), "LIC-5341")):
            a = self.fig.add_axes(rect, facecolor="white")
            a.set_xlim(tm[0], tm[-1]); a.set_ylim(*ylim)
            a.set_xlabel("Minutes from T0", fontsize=11, color=C["mute"]); a.set_ylabel(ylab, fontsize=11.5, color=C["txt"])
            a.tick_params(labelsize=10, colors=C["mute"]); a.set_xticks(range(0, int(tm[-1]) + 1, 30))
            for s in ("top", "right"):
                a.spines[s].set_visible(False)
            for s in ("left", "bottom"):
                a.spines[s].set_color("#C5CBD2")
            a.grid(axis="y", color="#EEF0F3", lw=1)
            for kind, v in self.lim[key].items():
                a.axhline(v, color="#8A8F96", lw=1, ls="--")
                a.text(tm[0] + 2, v + (ylim[1] - ylim[0]) * 0.02, f"{kind} alarm {v:,.0f}", fontsize=10, color=C["mute"])
            for xv, lab in ((0, "trip"), (100, "light-off")):
                a.axvline(xv, color="#C5CBD2", lw=1, ls=":")
                a.text(xv + 2, ylim[0] + (ylim[1] - ylim[0]) * 0.88, lab, fontsize=10, color=C["mute"])
            lc, = a.plot([], [], color=colr, lw=2.4)
            cur = a.axvline(tm[0], color=C["txt"], lw=1.2)
            dot, = a.plot([], [], "o", color=colr, ms=7)
            self.cax.append((lc, cur, dot, self.d[col]))

    def val(self, k, t):
        return float(np.interp(t, self.tm, self.d[k]))

    def add(self, artist):
        self.dyn.append(artist); return artist

    def text(self, x, y, s, **kw):
        kw.setdefault("zorder", 12); kw.setdefault("color", C["txt"])
        return self.add(self.ax.text(x, y, s, **kw))

    def callout(self, x, y, s, age, colour, size=15):
        a = float(np.clip(age / 0.45, 0, 1)); e = 1 - (1 - a) ** 3
        self.text(x, y - 14 * (1 - e), s, fontsize=size, weight="bold", color=colour, ha="center", va="center", alpha=e, zorder=15,
                  bbox=dict(boxstyle="round,pad=0.45,rounding_size=0.6", fc="white", ec=colour, lw=1.6, alpha=0.96 * e))

    def focus(self, name, tv, age):
        x, y, wd, ht = TARGETS[name]
        a = float(np.clip(age / 0.4, 0, 1)) * (0.55 + 0.35 * math.sin(tv * 4.2))
        self.add(self.ax.add_patch(self.pa.FancyBboxPatch((x - wd / 2, y - ht / 2), wd, ht, boxstyle="round,pad=0,rounding_size=22", fc="none",
                                                          ec=C["focus"], lw=self.px(4), alpha=max(a, 0), zorder=14)))

    def flame(self, x, s, tv, k):
        if s < 0.03:
            return
        y0, hgt, wid = FUR_Y + 14, 92 * s, 64 * min(1.0, 0.5 + s / 2)
        fl = 1 + 0.07 * math.sin(tv * 11 + k) + 0.05 * math.sin(tv * 17.3 + 2 * k)
        for f, fc in ((1.0, C["flame"]), (0.55, C["flame_in"])):
            hh, ww = hgt * f * fl, wid * f
            pts = [(x - ww / 2, y0), (x - ww / 3, y0 + hh * 0.45), (x - ww * 0.14, y0 + hh * 0.82), (x, y0 + hh),
                   (x + ww * 0.14, y0 + hh * 0.82), (x + ww / 3, y0 + hh * 0.45), (x + ww / 2, y0)]
            self.add(self.ax.add_patch(self.pa.Polygon(pts, closed=True, fc=fc, ec="none", zorder=7)))

    def frame(self, tv):
        for a in self.dyn:
            a.remove()
        self.dyn = []
        ax, pa, lim = self.ax, self.pa, self.lim
        i, t, age = where(tv, self.slots, self.lines)
        ln = self.lines[i]
        phase = ln["phase"]

        # --- phase stepper and clock
        for k, (pch, tx) in enumerate(self.chips):
            pch.set_facecolor(C["p"] if k == phase else "#E3E7EC"); tx.set_color("white" if k == phase else C["mute"]); tx.set_weight("bold" if k == phase else "normal")
        self.text(1890, 992, f"T{'+' if t >= 0 else '-'}{abs(t):.0f} min", fontsize=19, weight="bold", ha="right", va="center")
        on3 = self.val("BS-5388", t) > 0.5
        sub = ("normal operation" if t < 0 else f"OTSG-3 down for {t:.0f} min" if not on3 else "OTSG-3 back on line")
        self.text(1890, 962, sub, fontsize=12, color=C["mute"], ha="right", va="center")

        # --- OTSGs: furnace, flame, fuel, outlet pressure, separator level, steam to the header
        o = self.off
        xs, ys = [], []
        for k in OTSG:
            x = XC[k]
            on = self.val(f"BS-5{k}88", t) > 0.5
            fuel = self.val(f"FIC-5{k}21", t)
            self.add(ax.add_patch(pa.FancyBboxPatch((x - FUR_W / 2, FUR_Y), FUR_W, FUR_H, boxstyle="round,pad=0,rounding_size=10",
                                                    fc=C["fire_bg"] if on else C["dark_bg"], ec=C["edge"], lw=self.px(4), zorder=5)))
            self.flame(x, max(fuel, 0) / 8600 if on else 0, tv, k)
            if not on:
                self.text(x, FUR_Y + 50, "TRIPPED", fontsize=13, weight="bold", color=C["warn"], ha="center", va="center")
            self.text(x, FUR_Y - 22, f"fuel {max(fuel, 0):,.0f} Sm³/h", fontsize=11, color=C["mute"] if on else C["warn"], ha="center", va="center")
            pv = self.val(f"PI-5{k}37", t)
            low = pv < lim["PI-5337"]["L"]
            self.text(x, FUR_Y + FUR_H - 52, f"{pv:,.0f} kPag", fontsize=11.5,
                      weight="bold" if low else "normal", color=C["warn"] if low else C["txt"], ha="center", va="center")
            dx, dy, dw, dh = self.drum(k)
            lv = float(np.clip(self.val(f"LIC-5{k}41", t), 0, 100))
            alarm = lv >= lim["LIC-5341"]["H"] or lv <= lim["LIC-5341"]["L"]
            surf = dy + dh * lv / 100 + 1.2 * np.sin((np.linspace(dx, dx + dw, 30) - 70 * tv) / 18)
            wat = pa.Polygon(np.r_[np.c_[np.linspace(dx, dx + dw, 30), surf], [(dx + dw, dy), (dx, dy)]], fc=C["water"], ec=C["water_d"], lw=self.px(1), zorder=6)
            wat.set_clip_path(self.drums[k]); self.add(ax.add_patch(wat))
            self.text(dx + dw + 8, dy + dh / 2, f"{lv:.0f} %", fontsize=12, weight="bold", color=C["warn"] if alarm else C["water_d"], va="center")
            st = max(self.val(f"FI-5{k}42", t), 0)
            self.text(dx + dw / 2 + 10, HDR_Y - 22, f"{st:.0f} t/h", fontsize=10.5, color=C["mute"], va="center")
            if st > 2:                                                    # steam dots: furnace -> drum -> header
                path = np.array([(x, FUR_Y + FUR_H), (x, 800), (dx + dw / 2, 800), (dx + dw / 2, HDR_Y)], float)
                a_, b_ = along(path, (np.arange(6) / 6) * 210 + 60 * tv * st / 119)
                xs.append(a_); ys.append(b_)
        # header and pads
        fi = self.val("FI-5602", t)
        a_, b_ = along(np.array([(90, HDR_Y), (MAN_X, HDR_Y), (MAN_X, PADS_Y[-1])], float), (np.arange(40) / 40) * 1790 + 120 * tv * fi / 596)
        xs.append(a_); ys.append(b_ + o[:40] * 6 * (a_ < MAN_X - 4))
        for j, y in enumerate(PADS_Y):
            q = self.val(f"FI-561{j + 1}", t)
            q0 = self.d[f"FI-561{j + 1}"][0]
            a_, _ = along(np.array([(MAN_X, y), (1690, y)], float), (np.arange(4) / 4) * 130 + 70 * tv * q / q0 + 17 * j)
            xs.append(a_); ys.append(np.full(4, y) + o[40 + 4 * j:44 + 4 * j] * 2)
            chg = 100 * (q / q0 - 1)
            self.text(1774, y, f"{q:.0f} t/h" + (f"  ({chg:+.0f} %)" if chg < -2 else ""), fontsize=11.5,
                      color=C["warn"] if chg < -2 else C["mute"], va="center")
        self.add(ax.scatter(np.concatenate(xs), np.concatenate(ys), s=16, color=C["steam"], zorder=5, linewidths=0))
        self.text(MAN_X + 40, HDR_Y + 36, f"{fi:.0f} t/h", fontsize=22, weight="bold", color=C["p"], va="center")
        # flash drum
        fx, fy, fw, fh = FLASH
        lv7 = float(np.clip(self.val("LIC-5702", t), 0, 100))
        wat = pa.Rectangle((fx, fy), fw, fh * lv7 / 100, fc=C["water"], ec="none", zorder=5); wat.set_clip_path(self.flash)
        self.add(ax.add_patch(wat))
        al7 = lv7 >= lim["LIC-5702"]["H"] or lv7 <= lim["LIC-5702"]["L"]
        self.text(fx + fw / 2, fy + fh / 2, f"{lv7:.0f} %", fontsize=12, weight="bold", color=C["warn"] if al7 else C["water_d"], ha="center", va="center")

        # --- header pressure card
        bx, by, bw, bh, lo, hi = self.bar
        P = self.val("PIC-5601", t)
        lowP = P < lim["PIC-5601"]["L"]
        self.text(130, 935, f"{P:,.0f} kPag", fontsize=27, weight="bold", color=C["warn"] if lowP else C["p"], va="center", zorder=7)
        dP = P - self.d["PIC-5601"][0]
        if abs(dP) > 15:
            self.text(670, 970, f"{dP:+,.0f} kPa", fontsize=15, weight="bold", color=C["warn"] if dP < -300 else C["mute"], ha="right", va="center", zorder=7)
        self.add(ax.add_patch(pa.Rectangle((bx, by), bw * float(np.clip((P - lo) / (hi - lo), 0, 1)), bh, fc=C["warn"] if lowP else C["p"], ec="none", zorder=7)))

        # --- what this line points at
        for name in ln["focus"]:
            if name == "others":
                for k in OTSG:
                    if k != 3:
                        self.add(ax.add_patch(pa.FancyBboxPatch((XC[k] - 85, 535), 170, 250, boxstyle="round,pad=0,rounding_size=22", fc="none", ec=C["focus"],
                                                                lw=self.px(4), alpha=float(np.clip(age / 0.4, 0, 1)) * (0.55 + 0.35 * math.sin(tv * 4.2)), zorder=14)))
            else:
                self.focus(name, tv, age)
        for name, s, col in ln["call"]:
            self.callout(*CALL_AT[name], s, age, C[col])

        # --- result cards, one per line of the last phase
        if phase == 4:
            first = next(j for j, x in enumerate(self.lines) if x["phase"] == 4)
            e0 = 1 - (1 - float(np.clip((age if i == first else 9.0) / 0.5, 0, 1))) ** 3
            self.add(ax.add_patch(pa.FancyBboxPatch((480, 520), 900, 340, boxstyle="round,pad=0,rounding_size=16", fc=C["bg"], ec="none", alpha=0.97 * e0, zorder=15.5)))
            for k, (a_, b_) in enumerate(self.cards):
                if i < first + k:
                    continue
                ag = age if i == first + k else 9.0
                e = 1 - (1 - float(np.clip(ag / 0.5, 0, 1))) ** 3
                y0 = 800 - k * 100 - 16 * (1 - e)
                self.add(ax.add_patch(pa.FancyBboxPatch((500, y0 - 40), 860, 82, boxstyle="round,pad=0,rounding_size=14", fc="white", ec=C["on"], lw=self.px(2.5), alpha=e, zorder=16)))
                self.add(ax.add_patch(pa.Circle((546, y0 + 1), 19, fc=C["on"], ec="none", alpha=e, zorder=17)))
                self.add(ax.plot([537, 544, 557], [y0 + 1, y0 - 7, y0 + 9], color="white", lw=self.px(4.5), solid_capstyle="round", alpha=e, zorder=18)[0])
                self.text(584, y0 + 17, a_, fontsize=13, color=C["mute"], va="center", alpha=e, zorder=18)
                self.text(584, y0 - 13, b_, fontsize=18, weight="bold", va="center", alpha=e, zorder=18)

        # --- caption
        if tv >= self.slots[0]["start"]:
            a = float(np.clip(age / 0.3, 0, 1))
            self.text(W / 2, 395, textwrap.fill(ln["cap"].replace(" %", "\u00a0%"), 118), fontsize=17, ha="center", va="center", alpha=a, zorder=20, linespacing=1.3,
                      bbox=dict(boxstyle="round,pad=0.5,rounding_size=0.7", fc="white", ec="#D5DAE0", lw=1.2, alpha=a))

        # --- trends
        tm = self.tm
        n = int(np.searchsorted(tm, t, side="right"))
        for lc, cur, dot, y in self.cax:
            lc.set_data(tm[:n], y[:n])
            cur.set_xdata([t, t]); dot.set_data([t], [np.interp(t, tm, y)])

        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba())


# ---------------------------------------------------------------- rendering
def render_part(args):
    k, f0, f1, fps = args
    sc = Scene(json.loads((TMP / "timeline.json").read_text(encoding="utf-8")))
    seg = TMP / f"part_{k:02d}.mp4"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", str(seg)], stdin=subprocess.PIPE)
    for fr in range(f0, f1):
        p.stdin.write(sc.frame(fr / fps).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on {seg}")
    return str(seg)


def srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def dry_run():
    """Text only. Nothing under out/video is touched."""
    lines, _ = script(*load())
    t, body = LEAD, []
    for k, x in enumerate(lines):
        body += [f"{t:6.1f} s  plant {x['t0']:+.1f} to {x['t1']:+.1f} min", f"          caption: {x['cap']}", f"          voice:   {spoken(x['cap'])}"]
        t += max(2.5, len(x["cap"]) / 15.0) + (PHASE_GAP if k + 1 < len(lines) and lines[k + 1]["phase"] != x["phase"] else GAP)
    folder = ROOT / "out" / "exercise_scn101" / "narration"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{PID}_{SID}.txt"
    f.write_text(f"Dry run of {PID} {SID}. Times are estimates from caption length.\n\n" + "\n".join(body) + "\n", encoding="utf-8", newline="\n")
    print("wrote", f.relative_to(ROOT))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--silent", action="store_true", help="no voice (timing from caption length)")
    ap.add_argument("--dry-run", action="store_true", help="timeline, captions and spoken text to out/exercise_scn101/narration/: no voice, no render")
    ap.add_argument("--preview", type=float, nargs="*", help="write PNG frames at these video seconds and stop")
    a = ap.parse_args()
    if a.dry_run:
        return dry_run()
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg was not found on PATH.")
    TMP.mkdir(parents=True, exist_ok=True)
    d, lim, n = load()
    np.savez(TMP / "data.npz", **d)
    lines, cards = script(d, lim, n)
    slots, total = narrate(lines, a.silent)
    (TMP / "timeline.json").write_text(json.dumps({"slots": slots, "total": total, "lines": lines, "cards": cards, "lim": lim}), encoding="utf-8")
    print(f"narration {total:.1f} s, {len(lines)} lines")
    if a.preview is not None:
        from PIL import Image
        sc = Scene(json.loads((TMP / "timeline.json").read_text(encoding="utf-8")))
        for tv in a.preview or [s["start"] + 0.8 * (s["end"] - s["start"]) for s in slots]:
            Image.fromarray(sc.frame(tv)).convert("RGB").save(TMP / f"preview_{tv:06.1f}.png")
        print("previews in", TMP)
        return 0
    nf = int(math.ceil(total * a.fps))
    cuts = np.linspace(0, nf, a.workers + 1).astype(int)
    with ProcessPoolExecutor(a.workers) as ex:
        parts = list(ex.map(render_part, [(k, int(cuts[k]), int(cuts[k + 1]), a.fps) for k in range(a.workers)]))
    lst = TMP / "parts.txt"
    lst.write_text("".join(f"file '{Path(p).as_posix()}'\n" for p in parts), encoding="utf-8")
    out = OUT / f"{PID}_{SID}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(TMP / "track.wav"),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(out)], check=True)
    (OUT / f"{PID}_{SID}.srt").write_text("".join(f"{i + 1}\n{srt_time(s['start'])} --> {srt_time(s['start'] + s['speech'])}\n{lines[i]['cap']}\n\n"
                                                  for i, s in enumerate(slots)), encoding="utf-8")
    (OUT / f"{PID}_{SID}_narration.txt").write_text(
        f"Narration of {PID}_{SID}.mp4 (voice: Kokoro {VOICE}). Times are video seconds; 'plant' is the time from T0 each line covers.\n\n"
        + "".join(f"{s['start']:6.1f} s  plant {lines[i]['t0']:+7.1f} to {lines[i]['t1']:+7.1f} min  {lines[i]['cap']}\n"
                  for i, s in enumerate(slots)), encoding="utf-8")
    print("wrote", out.relative_to(ROOT), f"({total:.1f} s, {nf} frames)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
