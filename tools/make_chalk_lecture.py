"""Chalk-board lecture: how the plant simulator works, for a viewer who has never met Euler's or Newton's method.

  python tools/make_chalk_lecture.py             writes out/video/lecture_dwsim_pf.mp4 (+ .srt, _narration.txt)
  python tools/make_chalk_lecture.py --dry-run   the narration and the checks only, no voice, no pictures

Each board is one idea. An item is drawn when the voice reaches its cue (a phrase of the sentence); text is written at
CHARS_PER_S, curves take seconds, and a line never ends before its drawing is finished. Boards are drawn in parallel, one
process each. Voice: Kokoro through tools/kokoro_tts.py at the speed of the scenario videos.

Numbers: the worked examples are calculated in examples(); the plant numbers are read from the model in plant(), which
stops the build if the narration would no longer be true. Facts: FDS-SAGD-001 sections 3.0 and 5.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "out" / "video"
NAME = "lecture_dwsim_pf"
TMP = OUT / "_tmp_lecture"
W, H, DPI, FPS = 1920, 1080, 100, 24
BOARD, CHALK, DIM, YEL, RED, BLUE = "#26352d", "#f4f4ef", "#a9bdb1", "#f7d774", "#ff9a8f", "#8cc8ff"
FONT = ["Segoe Print", "DejaVu Sans"]
CHARS_PER_S = 22                                         # writing speed of text on the board
LEAD, GAP, BOARD_PAUSE = 0.8, 1.0, 1.0                   # s: before the first line, after a line, extra at the end of a board


# ---------------------------------------------------------------- numbers
def examples():
    """The worked examples, calculated here and checked against what the narration says."""
    e = dict(small=[100.0], half=[100.0], big=[100.0], imp=[100.0], newton=[100.0])
    for _ in range(3):
        e["small"].append(e["small"][-1] - 2 * e["small"][-1] / 10)
        e["big"].append(e["big"][-1] - 25 * e["big"][-1] / 10)
        e["imp"].append(e["imp"][-1] / (1 + 25 / 10))
    for _ in range(12):
        e["half"].append(e["half"][-1] - 0.5 * e["half"][-1] / 10)
    for _ in range(2):
        x = e["newton"][-1]
        e["newton"].append(x - (x + 2 * math.sqrt(x) - 100) / (1 + 1 / math.sqrt(x)))
    said = [(e["small"][1:], (80, 64, 51.2)), (e["big"][1:3], (-150, 225)), (e["imp"][1:], (28.6, 8.2, 2.3)),
            (e["newton"][1:], (81.8, 81.9)), ([e["half"][-1], 100 * math.exp(-0.6)], (54.0, 54.9))]
    for got, want in said:
        assert all(abs(a - b) <= 0.05 for a, b in zip(got, want, strict=True)), (got, want)
    x = e["newton"][1]
    assert abs(x + 2 * math.sqrt(x) - 100) < 0.1 and abs(math.sqrt(101) - 1 - math.sqrt(e["newton"][2])) < 1e-3
    return e


def plant():
    """Plant figures from the model: the two runs of SCN-101 and how fast the steam section reacts."""
    import scipy.linalg as sl

    from pf.steam_sim import SteamSim
    from tools.live_video_stories import EVENT
    from tools.make_live_video import facts
    s = SteamSim()
    s.run(600)
    z, m = s.z, s.m                                      # Jacobian = A/dt - B; the time constants are -1/eig(B, A)
    j1, j2 = np.array(m.J(z, z, s.u, 1.0)), np.array(m.J(z, z, s.u, 0.5))
    a = j2 - j1
    w = sl.eig(a - j1, a, right=False)
    w = w[np.isfinite(w) & (abs(w) < 1e9)].real
    fastest, growth = -1 / w.min(), abs(1 + w.min())     # growth of an error per explicit step of 1 s
    f = facts("SCN-101")
    d = dict(n=len(z), fastest=float(fastest), growth=float(growth))
    for key, t in (("acts", f.df), ("idle", f.idle)):
        t = t[t["t_s"] >= EVENT - 300]
        d[key] = [((t["t_s"] - EVENT) / 60).tolist(), t["P_hdr_kPag"].tolist()]
    d["steam"], d["p0"] = float(f.df["w_pad_total_th"].iloc[0]), float(f.df["P_hdr_kPag"].iloc[0])
    d["steps"] = round(d["acts"][0][-1] * 60)
    print({k: v for k, v in d.items() if k not in ("acts", "idle")}, "acts end", d["acts"][1][-1], "min", min(d["acts"][1]), "idle end", d["idle"][1][-1])
    assert d["n"] == 42 and 0.15 < fastest < 0.25 and growth > 1.5
    assert abs(d["steam"] - 596) < 1 and abs(d["p0"] - 9500) < 5 and d["steps"] == 10200
    assert abs(d["idle"][1][-1] - 5400) < 50 and abs(d["acts"][1][-1] - 9500) < 50
    return d


# ---------------------------------------------------------------- items
def T(cue, x, y, s, size=38, c=CHALK, ha="left"):
    return cue, "text", dict(x=x, y=y, s=s, size=size, c=c, ha=ha, dur=max(0.8, len(s) / CHARS_PER_S))


def L(cue, pts, c=CHALK, lw=4.0, dur=1.6, dash=False):
    return cue, "line", dict(pts=pts, c=c, lw=lw, dur=dur, dash=dash)


def B(cue, x, y, w, h, c=CHALK, dur=1.6):
    return L(cue, [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], c, dur=dur)


def A(cue, x0, y0, x1, y1, c=CHALK, dur=1.0):
    return cue, "arrow", dict(x0=x0, y0=y0, x1=x1, y1=y1, c=c, dur=dur)


def R(cue, x, y, w, h):
    """A yellow ring round the thing being spoken about; gone when the next line starts."""
    return cue, "ring", dict(x=x, y=y, w=w, h=h, dur=0.8)


def DOT(cue, x, y, c=YEL):
    return cue, "dot", dict(x=x, y=y, c=c, dur=0.4)


def FILL(cue, x, y, w, h, c=BLUE):
    return cue, "fill", dict(x=x, y=y, w=w, h=h, c=c, dur=1.6)


class Axes:
    """Chalk axes on the board: box (x, y, w, h) in board units, data limits xl and yl."""

    def __init__(self, x, y, w, h, xl, yl):
        self.box, self.xl, self.yl = (x, y, w, h), xl, yl

    def p(self, x, y):
        bx, by, bw, bh = self.box
        return bx + bw * (x - self.xl[0]) / (self.xl[1] - self.xl[0]), by + bh * (y - self.yl[0]) / (self.yl[1] - self.yl[0])

    def draw(self, cue, xlabel, ylabel, xt=(), yt=()):
        x, y, w, h = self.box
        out = [L(cue, [(x, y + h), (x, y), (x + w, y)], DIM, 3, 2.0), T(cue, x + w, y - (0.085 if xt else 0.04), xlabel, 30, DIM, "right"), T(cue, x, y + h + 0.045, ylabel, 30, DIM)]
        out += [T(cue, self.p(v, 0)[0], y - 0.038, f"{v:,}", 28, DIM, "center") for v in xt]
        return out + [T(cue, x - 0.01, self.p(self.xl[0], v)[1], f"{v:,}", 28, DIM, "right") for v in yt]

    def curve(self, cue, xs, ys, c, dur, dash=False, lw=5.0):
        return L(cue, [self.p(a, b) for a, b in zip(xs, ys, strict=True)], c, lw, dur, dash)

    def dot(self, cue, x, y, c):
        return DOT(cue, *self.p(x, y), c)


# ---------------------------------------------------------------- the lecture
def boards(d):
    """[(title, [(caption, voice or None, items)])]. A cue is a phrase of the caption; 0 is the start of the line."""
    e = examples()
    exact = np.linspace(0, 6, 60)
    acts, idle = ([np.array(v)[::4] for v in d[k]] for k in ("acts", "idle"))

    film = Axes(0.57, 0.40, 0.36, 0.32, (-5, 170), (4500, 10500))
    photo = Axes(0.07, 0.40, 0.36, 0.32, (-5, 170), (4500, 10500))
    tank = Axes(0.58, 0.31, 0.37, 0.45, (0, 6), (40, 100))
    big = Axes(0.55, 0.31, 0.40, 0.45, (0, 60), (-200, 250))
    drive = Axes(0.68, 0.36, 0.26, 0.38, (0, 0.58), (95, 135))
    swing = Axes(0.70, 0.30, 0.24, 0.42, (0, 3), (-45, 45))
    cure = Axes(0.55, 0.31, 0.40, 0.45, (0, 75), (-200, 250))
    run = Axes(0.12, 0.30, 0.80, 0.46, (-5, 170), (5000, 10500))

    def water(x, y, w, h, level):
        return [L(0, [(x, y + h), (x, y), (x + w, y), (x + w, y + h)], dur=1.8), FILL(0, x + 0.004, y + 0.006, w - 0.008, h * level)]

    return [
        ("How the plant simulator works", [
            ("This lecture explains how our plant simulator works. You only need simple arithmetic.", None,
             [T("simulator", 0.5, 0.70, "From a photograph to a film", 60, YEL, "center"), T("arithmetic", 0.5, 0.60, "SAGD steam plant: DWSIM and the pf model", 36, DIM, "center")]),
            ("We answer three questions. Where does the simulator start? How does it move forward in time? And what can go wrong?", None,
             [T("Where", 0.30, 0.46, "1   Where does it start?", 44), T("How", 0.30, 0.36, "2   How does it move in time?", 44), T("And what", 0.30, 0.26, "3   What can go wrong?", 44)]),
        ]),
        ("Two kinds of model", [
            ("A steady state model is like a photograph. It shows the plant at one moment, when nothing changes.", None,
             [T("steady state", 0.07, 0.82, "Steady state = photograph", 42), *photo.draw("photograph", "time", "pressure"), photo.curve("nothing changes", [-5, 170], [9500, 9500], YEL, 3.0)]),
            ("A dynamic model is like a film. It shows how the plant moves after something happens.", None,
             [T("dynamic", 0.57, 0.82, "Dynamic = film", 42), *film.draw("film", "time", "pressure"), film.curve("how the plant moves", *acts, YEL, 6.0)]),
            ("The photograph comes from DWSIM, a process simulator. The film comes from our own model. We call it the pf model, for pressure and flow.",
             "The photograph comes from D W sim, a process simulator. The film comes from our own model. We call it the P F model, for pressure and flow.",
             [T("DWSIM", 0.07, 0.23, "made by DWSIM", 40, BLUE), T("our own", 0.57, 0.23, "made by the pf model", 40, BLUE)]),
        ]),
        ("The photograph: where we start", [
            ("Here is the steam plant, much simplified. Five steam generators make the steam.", None,
             [i for k in range(5) for i in (B(0.30 + 0.07 * k, 0.07, 0.70 - 0.115 * k, 0.15, 0.085, dur=1.0), T(0.34 + 0.07 * k, 0.145, 0.742 - 0.115 * k, f"OTSG-{k + 1}", 30, CHALK, "center"))]),
            ("The steam goes into one header, which is a large pipe. From there, six pipelines take it to the well pads.", None,
             [A("steam goes", 0.22, 0.742 - 0.115 * k, 0.35, 0.742 - 0.115 * k, BLUE) for k in range(5)]
             + [B("header", 0.35, 0.22, 0.05, 0.59), T("header", 0.375, 0.85, "header", 34, CHALK, "center")]
             + [A("six pipelines", 0.40, 0.77 - 0.10 * k, 0.53, 0.77 - 0.10 * k, BLUE) for k in range(6)] + [T("well pads", 0.465, 0.85, "6 pads", 34, CHALK)]),
            ("DWSIM gives the normal numbers. The header is at 9,500 kilopascals. The pads receive 596 tonnes of steam per hour.",
             "D W sim gives the normal numbers. The header is at 9,500 kilopascals. The pads receive 596 tonnes of steam per hour.",
             [T("normal", 0.60, 0.76, "Normal numbers (DWSIM)", 38, BLUE), T("header is", 0.60, 0.66, "header    9,500 kPag", 42, YEL), T("pads receive", 0.60, 0.57, "to pads   596 t/h", 42, YEL)]),
            ("This is the starting point. After that, DWSIM has done its job. It is not used while the film runs.",
             "This is the starting point. After that, D W sim has done its job. It is not used while the film runs.",
             [T("starting point", 0.60, 0.43, "= the starting point", 38), T("not used", 0.60, 0.33, "DWSIM is not used", 34, DIM), T("not used", 0.60, 0.27, "while the film runs", 34, DIM)]),
        ]),
        ("The film needs one rule", [
            ("Now the film. It needs only one rule. Think of a tank of water.", None, water(0.17, 0.34, 0.20, 0.36, 0.55)),
            ("Water flows in at 5 kilograms per second. Water flows out at 3 kilograms per second.", None,
             [A("flows in", 0.04, 0.66, 0.168, 0.66, BLUE), T("5 kilograms", 0.04, 0.71, "in 5 kg/s", 32, BLUE), A("flows out", 0.372, 0.37, 0.49, 0.37, BLUE), T("3 kilograms", 0.385, 0.42, "out 3 kg/s", 32, BLUE)]),
            ("So the tank gains 2 kilograms every second. The change is what comes in, minus what goes out.", None,
             [T("gains 2", 0.56, 0.72, "5 - 3 = 2 kg more every second", 38), T("The change is", 0.56, 0.61, "change = in - out", 50, YEL)]),
            ("Engineers write it like this: dM by dt equals F in, minus F out. M is the mass in the tank. dM by dt only means: how fast M is changing.",
             "Engineers write it like this: D M by D T, equals F in, minus F out. M is the mass in the tank. D M by D T only means: how fast M is changing.",
             [T("dM by", 0.56, 0.47, "dM/dt = F in - F out", 50, YEL), R("dM by dt only", 0.55, 0.43, 0.115, 0.09), T("how fast", 0.56, 0.37, "how fast M is changing, kg/s", 34, DIM)]),
            ("If in and out are equal, the change is zero. Nothing moves. That is the steady state. That is the photograph.", None,
             [T("equal", 0.56, 0.27, "in = out:  change = 0,  steady state", 38)]),
        ]),
        ("Euler's method: many small steps", [
            ("The rule tells us how fast the tank changes now. It does not tell us how much water there is one minute from now.", None,
             [T("how fast", 0.08, 0.76, "We know: how fast it changes now", 42), T("how much", 0.08, 0.67, "We want: how much there is later", 42)]),
            ("The simplest method comes from Leonhard Euler, a mathematician of the eighteenth century. His idea: go forward in small steps.",
             "The simplest method comes from Leonhard Oiler, a mathematician of the eighteenth century. His idea: go forward in small steps.",
             [T("Leonhard", 0.08, 0.55, 'Leonhard Euler (say "oiler"), 1707 - 1783', 34, DIM)]),
            ("The new value is the old value, plus the rate of change, times the length of the step. That is the whole Euler equation.",
             "The new value is the old value, plus the rate of change, times the length of the step. That is the whole Oiler equation.",
             [T("new value", 0.08, 0.43, "new = old + rate x step", 62, YEL), R("whole", 0.065, 0.375, 0.42, 0.125)]),
            ("You already use it when you drive. You are at kilometre 100. You drive at 60 kilometres per hour, for half an hour.", None,
             [*drive.draw("kilometre 100", "time, h", "place, km", (0, 0.5), (100, 130)), drive.dot("kilometre 100", 0, 100, YEL), T("kilometre 100", 0.08, 0.27, "100", 46, BLUE), T("60", 0.155, 0.27, "+ 60 x 0.5", 46, BLUE), T("60", 0.155, 0.205, "km/h    h", 30, DIM)]),
            ("60 times one half is 30. So now you are at kilometre 130. That was one Euler step.",
             "60 times one half is 30. So now you are at kilometre 130. That was one Oiler step.",
             [T("130", 0.37, 0.27, "= 130 km", 46, YEL), drive.curve("60 times", (0, 0.5), (100, 130), YEL, 3.0), drive.dot("130", 0.5, 130, YEL),
              drive.curve("30.", (0, 0.5), (100, 100), DIM, 1.2, dash=True, lw=3), drive.curve("30.", (0.5, 0.5), (100, 130), BLUE, 1.5, dash=True, lw=3), T("30.", 0.915, 0.53, "+30", 32, BLUE),
              T("one Euler step", 0.71, 0.66, "one step", 34, YEL)]),
        ]),
        ("One example by hand: a tank that empties", [
            ("Let us do one by hand. A tank holds 100 kilograms. Nothing flows in. Every second, one tenth of the water that is left flows out.", None,
             [T("100 kilograms", 0.05, 0.80, "start: 100 kg,  in = 0", 36), T("one tenth", 0.05, 0.73, "out = (water left) / 10  each second", 36), *tank.draw("Every second", "time, s", "water left, kg", (0, 2, 4, 6), (40, 60, 80, 100))]),
            ("We take a step of 2 seconds. At the start, 10 kilograms per second flow out. Times 2 seconds is 20. So 80 kilograms are left.", None,
             [T("step of 2", 0.05, 0.62, "step = 2 s", 36, DIM), tank.dot("At the start", 0, 100, YEL), T("10 kilograms", 0.05, 0.53, "100 - 10 x 2", 42), T("So 80", 0.29, 0.53, "= 80 kg", 42, YEL), tank.curve("So 80", (0, 2), (100, 80), YEL, 2.5), tank.dot(0.97, 2, 80, YEL)]),
            ("Second step. Now 80 are left, so the outflow is 8. Times 2 is 16. So 64 are left.", None,
             [T("outflow", 0.05, 0.44, "80 - 8 x 2", 42), T("So 64", 0.29, 0.44, "= 64 kg", 42, YEL), tank.curve("So 64", (2, 4), (80, 64), YEL, 2.5), tank.dot(0.97, 4, 64, YEL)]),
            ("Third step. The outflow is 6.4. Times 2 is 12.8. So 51.2 are left.", None,
             [T("outflow", 0.05, 0.35, "64 - 6.4 x 2", 42), T("So 51.2", 0.29, 0.35, "= 51.2 kg", 42, YEL), tank.curve("So 51.2", (4, 6), (64, 51.2), YEL, 2.5), tank.dot(0.97, 6, 51.2, YEL)]),
            ("The dashed line is the exact answer, 54.9. Euler is a little too low, because the outflow really gets smaller during each step.",
             "The dashed line is the exact answer, 54.9. Oiler is a little too low, because the outflow really gets smaller during each step.",
             [tank.curve("dashed", exact, 100 * np.exp(-exact / 10), BLUE, 4.0, dash=True), T("exact answer", 0.79, 0.68, "exact: 54.9", 34, BLUE)]),
            ("Smaller steps give a smaller error. With steps of half a second, the answer is 54.0.", None,
             [T("half a second", 0.05, 0.24, "step = 0.5 s:  54.0 kg", 38, YEL)]),
        ]),
        ("What can go wrong: a step that is too big", [
            ("Now the same tank, but with one big step of 25 seconds.", None,
             [T("same tank", 0.05, 0.80, "same tank,  step = 25 s", 38), *big.draw("25 seconds", "time, s", "water left, kg", (0, 25, 50), (-200, -100, 0, 100, 200)), big.curve("25 seconds", (0, 60), (0, 0), DIM, 1.5, lw=2.0), big.dot("25 seconds", 0, 100, RED)]),
            ("10 kilograms per second, times 25 seconds, is 250. But the tank holds only 100. Euler says minus 150 kilograms. That is impossible.",
             "10 kilograms per second, times 25 seconds, is 250. But the tank holds only 100. Oiler says minus 150 kilograms. That is impossible.",
             [T("10 kilograms", 0.05, 0.69, "100 - 10 x 25", 42), T("minus 150", 0.29, 0.69, "= -150 kg ?", 42, RED), big.curve("minus 150", (0, 25), (100, -150), RED, 3.0), big.dot(0.97, 25, -150, RED)]),
            ("The next step is worse. Now the outflow is negative, so water comes back: plus 225. The answer swings up and down, and each swing is bigger. Engineers call this unstable.", None,
             [T("plus 225", 0.05, 0.59, "-150 + 15 x 25", 42), T("plus 225", 0.29, 0.59, "= +225 kg ?", 42, RED), big.curve("plus 225", (25, 50), (-150, 225), RED, 3.0), big.dot("swings", 50, 225, RED), T("unstable", 0.05, 0.48, "unstable", 46, RED)]),
            ("The reason is simple. We took the outflow at the start of the step, and kept it for the full 25 seconds.", None,
             [T("outflow at the start", 0.05, 0.36, "reason: the rate at the START", 36), T("kept it", 0.05, 0.29, "was kept for the whole step", 36)]),
        ]),
        ("The cure: use the rate at the end", [
            ("There is a cure. Use the outflow at the end of the step, not at the start. The first way is called explicit Euler. The new way is called implicit Euler.",
             "There is a cure. Use the outflow at the end of the step, not at the start. The first way is called explicit Oiler. The new way is called implicit Oiler.",
             [T("explicit", 0.05, 0.80, "explicit:  new = old + (rate at start) x step", 32, RED), T("implicit", 0.05, 0.72, "implicit:  new = old + (rate at end) x step", 32, YEL)]),
            ("Same tank, same step of 25 seconds. The new value is now on both sides. We collect it on the left: 3.5 times new equals 100.", None,
             [T("new value", 0.05, 0.61, "new = 100 - (new / 10) x 25", 38), T("3.5", 0.05, 0.53, "3.5 x new = 100", 38)]),
            ("So the new value is 28.6 kilograms. The next steps give 8.2, and then 2.3.", None,
             [T("28.6", 0.05, 0.44, "new = 28.6 kg,", 38, YEL), T("8.2", 0.27, 0.44, "8.2,", 38, YEL), T("2.3", 0.33, 0.44, "2.3", 38, YEL), *cure.draw(0, "time, s", "water left, kg", (0, 25, 50, 75), (-200, -100, 0, 100, 200)),
              cure.curve(0, (0, 75), (0, 0), DIM, 1.5, lw=2.0), cure.curve("28.6", (0, 25, 50, 75), e["imp"], YEL, 5.0)] + [cure.dot("28.6", 25 * k, v, YEL) for k, v in enumerate(e["imp"])]),
            ("Compare with the red line, the explicit way. The yellow line never goes below zero, and it never swings. It is stable.", None,
             [cure.curve("red line", (0, 25, 50), e["big"][:3], RED, 4.0), T("red line", 0.835, 0.73, "explicit", 34, RED), T("yellow line", 0.80, 0.56, "implicit", 34, YEL), T("stable", 0.05, 0.33, "stable", 46, YEL)]),
            ("With such a big step it is not exact. But it stays sensible. With small steps it is accurate too.", None,
             [T("not exact", 0.05, 0.24, "big step: not exact, but sensible", 34, DIM)]),
        ]),
        ("Newton's method: guess, check, correct", [
            ("Implicit Euler has a price. The new value is on both sides of the equation. We need the answer to find the answer.",
             "Implicit Oiler has a price. The new value is on both sides of the equation. We need the answer to find the answer.",
             [T("both sides", 0.06, 0.79, "new = old + (rate that depends on new) x step", 42), R("both sides", 0.053, 0.75, 0.059, 0.085), R("both sides", 0.448, 0.75, 0.059, 0.085)]),
            ("In our tank, that was easy. With real valves it is not. There the flow follows a square root. An example: x, plus 2 times the square root of x, must be 100.", None,
             [T("An example", 0.06, 0.66, "x + 2√x = 100", 52, YEL), T("An example", 0.42, 0.66, "what is x?", 38, DIM)]),
            ("So we guess, we check, and we correct. This is Newton's method. The first guess is 100. The check gives 120. That is 20 too much.", None,
             [T("guess", 0.08, 0.54, "guess x", 36, DIM), T("check", 0.30, 0.54, "x + 2√x", 36, DIM), T("too much", 0.52, 0.54, "error", 36, DIM), T("first guess", 0.08, 0.46, "100", 44), T("120", 0.30, 0.46, "120", 44), T("20 too much", 0.52, 0.46, "20", 44, RED)]),
            ("Now the correction. Near 100, the check changes by 1.1 when x changes by 1. So we go down by 20 divided by 1.1. That is 18.2.", None,
             [T("1.1 when", 0.67, 0.46, "20 / 1.1 = 18.2 down", 38, BLUE)]),
            ("The second guess is 81.8. The check gives 99.9. The error is already less than 0.1.", None,
             [T("81.8", 0.08, 0.37, "81.8", 44), T("99.9", 0.30, 0.37, "99.9", 44), T("less than", 0.52, 0.37, "less than 0.1", 44, RED)]),
            ("One more correction, and we have the answer: 81.9. Three lines, and the error is gone.", None,
             [T("81.9", 0.08, 0.28, "81.9", 44, YEL), T("81.9", 0.30, 0.28, "100.0", 44, YEL), T("error is gone", 0.52, 0.28, "0.0", 44, YEL)]),
        ]),
        ("Now the real plant", [
            ("The steam plant model has 42 unknowns, not one: pressures, flows, heat and water in the vessels. Newton corrects all 42 together, in every step.", None,
             [T("42 unknowns", 0.06, 0.78, "Steam plant: 42 unknowns at once", 44), T("pressures", 0.06, 0.70, "pressures, flows, heat, water in the vessels", 34, DIM)]),
            ("One step is one second of plant time. But the fastest part of the steam plant reacts in about 0.2 seconds.", None,
             [T("One step", 0.06, 0.58, "step = 1 s", 42), T("fastest part", 0.30, 0.58, "fastest part: about 0.2 s", 42, RED)]),
            ("So for this plant, one second is a big step. Explicit Euler would swing, like the red line. That is why the steam plant uses implicit Euler, with Newton.",
             "So for this plant, one second is a big step. Explicit Oiler would swing, like the red line. That is why the steam plant uses implicit Oiler, with Newton.",
             [swing.curve("would swing", (0, 1, 2, 3), [(-d["growth"]) ** k for k in range(4)], RED, 4.0), T("would swing", 0.70, 0.66, "explicit: error grows", 32, RED),
              swing.curve("implicit", (0, 3), (0, 0), YEL, 2.0), T("implicit", 0.72, 0.555, "implicit", 32, YEL), T("implicit", 0.06, 0.49, "so: implicit Euler, with Newton", 44, YEL)]),
            ("The wells, the oil plant and the water plant react more slowly: 5 seconds or longer. For them, one second is a small step, and explicit Euler is enough.",
             "The wells, the oil plant and the water plant react more slowly: 5 seconds or longer. For them, one second is a small step, and explicit Oiler is enough.",
             [T("wells", 0.06, 0.36, "Wells, oil plant, water plant: 5 s or slower", 44), T("is enough", 0.06, 0.27, "so: explicit Euler is enough", 44, YEL)]),
        ]),
        ("Before the film: a plant at rest", [
            ("Before an exercise, the plant must be at rest. We begin with the DWSIM numbers, and let the model run for 24 hours while nothing happens.",
             "Before an exercise, the plant must be at rest. We begin with the D W sim numbers, and let the model run for 24 hours while nothing happens.",
             [A("We begin", 0.08, 0.52, 0.92, 0.52, dur=3.0), T("DWSIM", 0.08, 0.60, "DWSIM", 38, BLUE), T("24 hours", 0.30, 0.60, "24 h settling", 38)]),
            ("It moves a little, by less than half a percent, because the two models are not exactly the same.", None, [T("half a percent", 0.30, 0.44, "moves less than 0.5 %", 34, DIM)]),
            ("Then we watch it for 6 more hours. Every signal must stay flat. This state is saved.", None,
             [L("Then", [(0.55, 0.49), (0.55, 0.55)], dur=0.5), T("6 more", 0.58, 0.60, "6 h check: flat", 38), L("saved", [(0.82, 0.49), (0.82, 0.55)], dur=0.5), T("saved", 0.83, 0.60, "saved", 38, YEL)]),
            ("Every exercise starts from this saved state. So every trainee begins with the same plant.", None, [T("Every exercise", 0.5, 0.29, "every exercise = saved state + one event", 46, YEL, "center")]),
        ]),
        ("All together: a steam generator trips", [
            ("Now we see it all at work. One of the five steam generators stops. This is the pressure in the steam header, from our model.", None,
             [*run.draw("pressure", "minutes after the trip", "header pressure, kPag", (0, 30, 60, 90, 120, 150), (6000, 7000, 8000, 9000, 10000))]),
            ("First, nobody acts. Less steam comes in than goes out. So the pressure falls, to about 5,400 kilopascals, and it stays there.", None,
             [run.curve("nobody acts", *idle, CHALK, 9.0, dash=True), T("5,400", 0.62, 0.375, "nobody acts", 36)]),
            ("Now the operator acts, and sends less steam to the pads. In and out are in balance again, and the pressure comes back to 9,500.", None,
             [run.curve("sends less", *acts, YEL, 9.0), T("comes back", 0.40, 0.76, "the operator acts", 36, YEL)]),
            ("The yellow line is 10,200 small steps, one for each second. Every step is the same: in minus out, then one Euler step.",
             "The yellow line is 10,200 small steps, one for each second. Every step is the same: in minus out, then one Oiler step.",
             [T("10,200", 0.52, 0.56, "10,200 steps of 1 s", 40, YEL)]),
        ]),
        ("What to remember", [
            ("Let us repeat. One: DWSIM gives the starting point.", "Let us repeat. One: D W sim gives the starting point.", [T("One", 0.10, 0.74, "1   DWSIM gives the starting point", 46)]),
            ("Two: the change is what comes in, minus what goes out.", None, [T("Two", 0.10, 0.62, "2   change = in - out", 46)]),
            ("Three: Euler moves the plant forward, one small step at a time.", "Three: Oiler moves the plant forward, one small step at a time.", [T("Three", 0.10, 0.50, "3   new = old + rate x step", 46, YEL)]),
            ("Four: where the plant is fast, we use the rate at the end of the step, and Newton finds it by guess, check and correct.", None,
             [T("Four", 0.10, 0.38, "4   fast plant: rate at the end, found by Newton", 46)]),
            ("That is how a photograph becomes a film. Thank you.", None, [T("photograph", 0.5, 0.23, "photograph + small steps = film", 44, BLUE, "center")]),
        ]),
    ]


# ---------------------------------------------------------------- drawing
def prefix(pts, p):
    pts = np.asarray(pts, float)
    seg = np.hypot(*(np.diff(pts, axis=0) * (16 / 9, 1)).T)
    cum = np.r_[0, np.cumsum(seg)]
    k = int(np.searchsorted(cum, cum[-1] * p))
    if k <= 0 or p >= 1:
        return pts if p >= 1 else pts[:1]
    f = (cum[-1] * p - cum[k - 1]) / (seg[k - 1] or 1)
    return np.vstack([pts[:k], pts[k - 1] + f * (pts[k] - pts[k - 1])])


def draw(ax, kind, o, p, renderer):
    from matplotlib.patches import Ellipse, FancyBboxPatch, Rectangle
    from matplotlib.transforms import Bbox
    if kind == "text":                                   # written from left to right; the place of the text never moves
        t = ax.text(o["x"], o["y"], o["s"], fontsize=o["size"] * 72 / DPI, family=FONT, color=o["c"], ha=o["ha"], va="center")
        if p < 1:
            b = t.get_window_extent(renderer)
            t.set_clip_box(Bbox.from_extents(b.x0 - 4, b.y0 - 20, b.x0 + (b.width + 8) * p, b.y1 + 20))
            t.set_clip_on(True)
    elif kind == "line":
        q = prefix(o["pts"], p)
        ax.plot(q[:, 0], q[:, 1], color=o["c"], lw=o["lw"], ls=(0, (3.5, 2.5)) if o["dash"] else "-", solid_capstyle="round", solid_joinstyle="round")
    elif kind == "arrow":
        x0, y0, x1, y1 = o["x0"], o["y0"], o["x1"], o["y1"]
        ax.plot([x0, x0 + (x1 - x0) * p], [y0, y0 + (y1 - y0) * p], color=o["c"], lw=4, solid_capstyle="round")
        if p >= 1:
            ax.plot([x1 - 0.012, x1, x1 - 0.012], [y1 + 0.014, y1, y1 - 0.014], color=o["c"], lw=4, solid_capstyle="round")
    elif kind == "ring":
        ax.add_patch(FancyBboxPatch((o["x"], o["y"]), o["w"], o["h"], boxstyle="round,pad=0,rounding_size=0.015", fill=False, ec=BLUE, lw=4, alpha=p))
    elif kind == "dot":
        ax.add_patch(Ellipse((o["x"], o["y"]), 0.0125 * p, 0.0222 * p, color=o["c"], zorder=5))
    elif kind == "fill":
        ax.add_patch(Rectangle((o["x"], o["y"]), o["w"], o["h"] * p, color=o["c"], alpha=0.35, lw=0))


def wrap(text, n=112):
    out, cur = [], ""
    for wd in text.split():
        if len(cur) + len(wd) + 1 > n:
            out.append(cur)
            cur = wd
        else:
            cur = (cur + " " + wd).strip()
    return [*out, cur]


def render(job):
    """One board to one silent clip. job: number, count, title, lines [(caption, length s, [(start s, kind, item)])]."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    k, n_boards, title, lines = job
    out = TMP / f"board{k:02d}.mp4"
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BOARD)
    ax = fig.add_axes([0, 0, 1, 1])
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-threads", "2", str(out)], stdin=subprocess.PIPE)
    key, pic, f0 = None, None, 0
    for i, (cap, length, _items) in enumerate(lines):
        for fr in range(round(length * FPS)):
            t = fr / FPS
            now = []
            for j in range(i + 1):
                for t0, kind, o in lines[j][2]:
                    p = 1.0 if j < i else min(1.0, (t - t0) / o["dur"])
                    if p > 0 and (kind != "ring" or j == i):
                        now.append((kind, o, p))
            new = (i, tuple(p for *_x, p in now))
            if new != key:                               # a still picture is drawn once
                key = new
                ax.clear()
                ax.set_xlim(0, 1)
                ax.set_ylim(0, 1)
                ax.axis("off")
                ax.text(0.05, 0.93, title, fontsize=50 * 72 / DPI, family=FONT, color=CHALK, va="center")
                ax.text(0.97, 0.93, f"{k + 1} / {n_boards}", fontsize=28 * 72 / DPI, family=FONT, color=DIM, va="center", ha="right")
                ax.axhspan(0, 0.145, color="#18231d", lw=0)
                rows = wrap(cap)
                for r, s in enumerate(rows):
                    ax.text(0.5, 0.073 + 0.043 * ((len(rows) - 1) / 2 - r), s, fontsize=31 * 72 / DPI, family="Segoe UI", color="#ffffff", va="center", ha="center")
                for kind, o, p in now:
                    draw(ax, kind, o, p, fig.canvas.get_renderer())
                fig.canvas.draw()
                pic = np.asarray(fig.canvas.buffer_rgba()).tobytes()
            ff.stdin.write(pic)
            f0 += 1
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError(f"ffmpeg failed on board {k + 1}")
    return k, f0


def start_of(cue, caption, length):
    if not isinstance(cue, str):
        return cue * length
    if cue not in caption:
        raise ValueError(f"cue {cue!r} is not in {caption!r}")
    return caption.index(cue) / len(caption) * length


def main(dry_run=False):
    from tools.make_live_video import SPEED, speak
    from tools.make_scenario_video import VOICE, silent_seconds, srt_time
    show = boards(plant())
    text = {f"b{k:02d}_{i:02d}": (cap, say or cap) for k, (_t, lines) in enumerate(show) for i, (cap, say, _i) in enumerate(lines)}
    if not dry_run:
        if not shutil.which("ffmpeg"):
            raise SystemExit("ffmpeg was not found on PATH.")
        shutil.rmtree(TMP, ignore_errors=True)
        durs = speak({k: say for k, (_c, say) in text.items()}, TMP)
    else:
        durs = {k: silent_seconds(say) / SPEED for k, (_c, say) in text.items()}
    jobs, clips, t = [], [], 0.0
    for k, (title, lines) in enumerate(show):
        out = []
        for i, (cap, _say, items) in enumerate(lines):
            key = f"b{k:02d}_{i:02d}"
            lead = LEAD if i == 0 else 0.2
            timed = [(lead + start_of(c, cap, durs[key]), kind, o) for c, kind, o in items]
            end = max([lead + durs[key]] + [t0 + o["dur"] for t0, _k, o in timed])
            length = round((end + GAP + (BOARD_PAUSE if i == len(lines) - 1 else 0)) * FPS) / FPS
            clips.append((key, t + lead))
            out.append((cap, length, timed))
            t += length
        jobs.append((k, len(show), title, out))
        print(f"board {k + 1:2d}  ends {t:6.1f} s  {title}")
    lines_txt = "".join(f"{st:7.1f} s  {text[k][0]}\n" for k, st in clips)
    if dry_run:
        print(lines_txt)
        return 0

    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as ex:
        frames = sum(n for _k, n in ex.map(render, jobs))
    (TMP / "list.txt").write_text("".join(f"file 'board{k:02d}.mp4'\n" for k in range(len(jobs))), encoding="utf-8")
    with wave.open(str(TMP / f"{clips[0][0]}.wav")) as w:
        rate = w.getframerate()
    sound = np.zeros(int((frames / FPS + 1) * rate), dtype=np.int16)
    for key, st in clips:
        with wave.open(str(TMP / f"{key}.wav")) as w:
            assert w.getframerate() == rate and w.getsampwidth() == 2 and w.getnchannels() == 1
            s = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        sound[int(st * rate):int(st * rate) + len(s)] = s
    with wave.open(str(TMP / "voice.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(sound.tobytes())
    out = OUT / f"{NAME}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(TMP / "list.txt"), "-i", str(TMP / "voice.wav"), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{frames / FPS:.2f}", "-movflags", "+faststart", str(out)], check=True)
    (OUT / f"{NAME}.srt").write_text("".join(f"{i + 1}\n{srt_time(st)} --> {srt_time(st + durs[k])}\n{text[k][0]}\n\n" for i, (k, st) in enumerate(clips)), encoding="utf-8")
    (OUT / f"{NAME}_narration.txt").write_text(f"Narration of {NAME}.mp4 (voice: Kokoro {VOICE}, speed {SPEED}).\n\n{lines_txt}", encoding="utf-8")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"wrote {out.relative_to(ROOT)} ({frames / FPS:.0f} s)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    sys.exit(main(ap.parse_args().dry_run))
