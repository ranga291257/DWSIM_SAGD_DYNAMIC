"""Chalk-board lecture (chemical engineering, graduate level): how the DWSIM steady state and the pf dynamic model
work together in the SAGD steam plant (FDS section 3.0).

  python tools/make_chalk_lecture.py        writes out/video/lecture_dwsim_pf.mp4 (+ _narration.txt)

Every item is drawn as chalk on a board, one stroke at a time, when the lecturer's sentence reaches it. The voice is
Kokoro af_heart through tools/kokoro_tts.py (KOKORO_HOME). Facts: FDS-SAGD-001 section 3.0 and decisions D-46, D-53.
"""
import json
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "video"
TMP = OUT / "_tmp_lecture"
KOKORO = Path(os.environ.get("KOKORO_HOME", r"D:\Packages\kokoro_tts"))
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
W, H, DPI, FPS = 1280, 720, 100, 24
BOARD, CHALK, CHALK2, YEL, RED = "#2E3B33", "#F2F2EE", "#B9CBC0", "#F4D35E", "#F08080"
FONT = "Segoe Print" if "Segoe Print" in {f.name for f in font_manager.fontManager.ttflist} else "DejaVu Sans"
LEAD, GAP, TAIL = 0.8, 0.5, 2.0
REVEAL = 0.7    # s a stroke or word group takes to be written
SCENES = ["title", "handover", "balance", "store", "summary"]

# (scene, narration, items). item = (frac of this line's audio, kind, payload)
LINES = [
    ("title",
     "Good morning. Today: how a steady state design and a dynamic model work together in the SAGD steam plant.",
     [(0.05, "text", dict(x=0.5, y=0.84, s="How a steady state and a dynamic model work together", size=32, ha="center")),
      (0.45, "text", dict(x=0.5, y=0.73, s="SAGD steam plant: DWSIM 10.3 and the pf model", size=20, ha="center", c=CHALK2))]),
    ("title",
     "We have two tools. DWSIM gives the steady state. The pf model gives the dynamics. DWSIM is not in the time loop.",
     [(0.05, "box", dict(x=0.20, y=0.40, w=0.30, h=0.22)),
      (0.30, "text", dict(x=0.35, y=0.52, s="DWSIM 10.3", size=24, ha="center")),
      (0.38, "text", dict(x=0.35, y=0.45, s="steady state", size=20, ha="center", c=CHALK2)),
      (0.15, "box", dict(x=0.58, y=0.40, w=0.30, h=0.22)),
      (0.45, "text", dict(x=0.73, y=0.52, s="pf model", size=24, ha="center")),
      (0.55, "text", dict(x=0.73, y=0.45, s="dynamics", size=20, ha="center", c=CHALK2)),
      (0.80, "text", dict(x=0.5, y=0.27, s="DWSIM is not in the time loop", size=20, ha="center", c=RED))]),
    ("handover",
     "The handover has four steps. Step one: DWSIM exports the design point to a JSON file.",
     [(0.02, "text", dict(x=0.05, y=0.90, s="The handover: four steps", size=28)),
      (0.05, "box", dict(x=0.04, y=0.50, w=0.20, h=0.24)),
      (0.30, "text", dict(x=0.14, y=0.62, s="1 DWSIM", size=20, ha="center")),
      (0.38, "text", dict(x=0.14, y=0.55, s="design point", size=18, ha="center", c=CHALK2)),
      (0.60, "arrow", dict(x0=0.24, y0=0.62, x1=0.28, y1=0.62)),
      (0.70, "text", dict(x=0.26, y=0.70, s="JSON", size=16, ha="center", c=YEL))]),
    ("handover",
     "Step two: each section starts from its design state. The steam section reads the JSON. The other sections use the workbook.",
     [(0.05, "box", dict(x=0.28, y=0.50, w=0.20, h=0.24)),
      (0.25, "text", dict(x=0.38, y=0.62, s="2 sections", size=20, ha="center")),
      (0.32, "text", dict(x=0.38, y=0.55, s="design states", size=18, ha="center", c=CHALK2)),
      (0.60, "text", dict(x=0.38, y=0.42, s="steam: JSON", size=17, ha="center", c=YEL)),
      (0.75, "text", dict(x=0.38, y=0.36, s="others: workbook", size=17, ha="center", c=CHALK2))]),
    ("handover",
     "Step three: the sections are joined by ratios to design, flow divided by design flow, which is one at design. "
     "Step four stores a settled steady state.",
     [(0.05, "box", dict(x=0.52, y=0.50, w=0.20, h=0.24)),
      (0.25, "text", dict(x=0.62, y=0.62, s="3 ratios", size=20, ha="center")),
      (0.32, "text", dict(x=0.62, y=0.55, s="flow / design", size=18, ha="center", c=CHALK2)),
      (0.45, "text", dict(x=0.62, y=0.42, s="u = 1 at design", size=20, ha="center", c=YEL)),
      (0.62, "box", dict(x=0.76, y=0.50, w=0.20, h=0.24)),
      (0.80, "text", dict(x=0.86, y=0.62, s="4 stored", size=20, ha="center")),
      (0.86, "text", dict(x=0.86, y=0.55, s="steady state", size=18, ha="center", c=CHALK2))]),
    ("balance",
     "Why this matters. For a separator level, the mass balance is d M by d t equals F in minus F out.",
     [(0.02, "text", dict(x=0.05, y=0.90, s="Why the start is steady", size=28)),
      (0.05, "box", dict(x=0.14, y=0.30, w=0.28, h=0.40)),
      (0.20, "arrow", dict(x0=0.14, y0=0.52, x1=0.02, y1=0.52)),
      (0.30, "text", dict(x=0.03, y=0.56, s="F in", size=18)),
      (0.35, "arrow", dict(x0=0.42, y0=0.42, x1=0.56, y1=0.42)),
      (0.45, "text", dict(x=0.50, y=0.46, s="F out", size=18)),
      (0.50, "text", dict(x=0.28, y=0.24, s="separator level M", size=17, ha="center", c=CHALK2)),
      (0.70, "text", dict(x=0.62, y=0.60, s="dM/dt = F in - F out", size=28, c=YEL))]),
    ("balance",
     "At design, inflow equals outflow, so the derivative is zero. The plant starts exactly steady.",
     [(0.10, "text", dict(x=0.62, y=0.48, s="at design: F in = F out", size=22)),
      (0.45, "text", dict(x=0.62, y=0.38, s="so dM/dt = 0", size=24)),
      (0.75, "text", dict(x=0.62, y=0.26, s="the plant starts exactly steady", size=22, c=YEL))]),
    ("balance",
     "The model solves this with implicit Euler and Newton, one step per second.",
     [(0.10, "text", dict(x=0.5, y=0.58, s="implicit Euler, solved by Newton", size=24, ha="center")),
      (0.40, "text", dict(x=0.5, y=0.44, s="M(n+1) - M(n) = dt (F in - F out)(n+1)", size=22, ha="center", c=YEL)),
      (0.75, "text", dict(x=0.5, y=0.28, s="dt = 1 s", size=24, ha="center"))]),
    ("store",
     "Step four: the plant is settled for twenty four hours at design. A six hour hold must stay flat. The state is then stored.",
     [(0.02, "text", dict(x=0.05, y=0.90, s="Step four: settle, hold, store", size=28)),
      (0.05, "arrow", dict(x0=0.06, y0=0.50, x1=0.94, y1=0.50)),
      (0.20, "text", dict(x=0.25, y=0.58, s="24 h at design", size=22, ha="center")),
      (0.45, "text", dict(x=0.60, y=0.58, s="6 h hold: flat", size=22, ha="center")),
      (0.70, "text", dict(x=0.84, y=0.58, s="store", size=22, ha="center")),
      (0.80, "text", dict(x=0.84, y=0.40, s="IC-NORMAL", size=22, ha="center", c=YEL))]),
    ("store",
     "Each scenario loads that state two hours before its initiating event. No scenario inherits another's state.",
     [(0.05, "mark", dict(x=0.16, y0=0.44, y1=0.56)),
      (0.10, "text", dict(x=0.16, y=0.36, s="t = -2 h: load", size=20, ha="center")),
      (0.35, "mark", dict(x=0.50, y0=0.44, y1=0.56)),
      (0.40, "text", dict(x=0.50, y=0.36, s="t = 0: event", size=20, ha="center", c=YEL)),
      (0.65, "text", dict(x=0.5, y=0.18, s="no scenario inherits another's state", size=20, ha="center", c=CHALK2))]),
    ("store",
     "DWSIM is not called during the run. Steam and water properties come from IAPWS IF97, computed directly.",
     [(0.05, "text", dict(x=0.5, y=0.66, s="DWSIM in the run loop", size=26, ha="center")),
      (0.25, "cross", dict(x=0.5, y=0.66, w=0.36, h=0.10)),
      (0.45, "text", dict(x=0.5, y=0.48, s="steam and water: IAPWS IF97", size=22, ha="center", c=YEL)),
      (0.70, "text", dict(x=0.5, y=0.34, s="computed directly, no surrogate", size=20, ha="center", c=CHALK2))]),
    ("summary",
     "So DWSIM sets the starting point, and pf moves it in time. Thank you.",
     [(0.05, "text", dict(x=0.5, y=0.80, s="Summary", size=34, ha="center")),
      (0.25, "text", dict(x=0.5, y=0.62, s="DWSIM: design point, offline", size=24, ha="center")),
      (0.50, "text", dict(x=0.5, y=0.48, s="pf: dynamics, at run time", size=24, ha="center", c=YEL)),
      (0.75, "text", dict(x=0.5, y=0.32, s="one run = stored IC-NORMAL + event", size=22, ha="center", c=CHALK2))]),
]


# ---------------------------------------------------------------- chalk strokes
def polyline_prefix(pts, p):
    pts = np.asarray(pts, float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.r_[0, np.cumsum(seg)]
    target = cum[-1] * p
    k = int(np.searchsorted(cum, target))
    if k >= len(pts) - 1:
        return pts
    f = (target - cum[k]) / (seg[k] or 1)
    last = pts[k] + f * (pts[k + 1] - pts[k])
    return np.vstack([pts[:k + 1], last])


def chalk(ax, pts, p, col=CHALK, lw=2.6):
    """A chalk line written from its start to fraction p, with a faint second stroke for the chalk grain."""
    q = polyline_prefix(pts, p)
    ax.plot(q[:, 0], q[:, 1], color=col, lw=lw, solid_capstyle="round", solid_joinstyle="round", alpha=0.97)
    ax.plot(q[:, 0] + 0.0008, q[:, 1] - 0.0008, color=col, lw=lw * 0.4, alpha=0.35)


def draw_item(ax, kind, pl, p):
    if kind == "text":
        n = int(round(len(pl["s"]) * min(1.0, p)))
        if n:
            ax.text(pl["x"], pl["y"], pl["s"][:n], fontsize=pl.get("size", 20) * 0.72 * 1.0, family=FONT,
                    color=pl.get("c", CHALK), ha=pl.get("ha", "left"), va="center", alpha=0.97)
    elif kind == "box":
        x, y, w, h = pl["x"], pl["y"], pl["w"], pl["h"]
        chalk(ax, [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], p)
    elif kind == "arrow":
        x0, y0, x1, y1 = pl["x0"], pl["y0"], pl["x1"], pl["y1"]
        chalk(ax, [(x0, y0), (x1, y1)], min(1.0, p / 0.8))
        if p > 0.8:
            d = np.array([x1 - x0, y1 - y0]); d = d / (np.hypot(*d) or 1)
            n = np.array([-d[1], d[0]])
            for s in (-1, 1):
                tip = np.array([x1, y1]) - 0.018 * d + s * 0.010 * n
                chalk(ax, [tuple(tip), (x1, y1)], 1.0)
    elif kind == "mark":
        chalk(ax, [(pl["x"], pl["y0"]), (pl["x"], pl["y1"])], p)
    elif kind == "cross":
        x, y, w, h = pl["x"], pl["y"], pl["w"], pl["h"]
        chalk(ax, [(x - w / 2, y - h / 2), (x + w / 2, y + h / 2)], p, col=RED, lw=4)
        chalk(ax, [(x + w / 2, y - h / 2), (x - w / 2, y + h / 2)], max(0.0, p - 0.4) / 0.6, col=RED, lw=4)


# ---------------------------------------------------------------- timeline
def speak(texts):
    py = KOKORO / "venv" / "Scripts" / "python.exe"
    for f in (py, KOKORO / "kokoro-v1.0.onnx", KOKORO / "voices-v1.0.bin"):
        if not f.exists():
            raise FileNotFoundError(f"Kokoro TTS not found: {f} (set KOKORO_HOME)")
    TMP.mkdir(parents=True, exist_ok=True)
    spec = TMP / "speak.json"
    spec.write_text(json.dumps([{"text": t, "path": str(TMP / f"l{i:02d}.wav")} for i, t in enumerate(texts)]), encoding="utf-8")
    subprocess.run([str(py), str(Path(__file__).with_name("kokoro_tts.py")), str(spec), str(KOKORO / "kokoro-v1.0.onnx"),
                    str(KOKORO / "voices-v1.0.bin"), VOICE, "0.95"], check=True)
    durs = []
    for i in range(len(texts)):
        with wave.open(str(TMP / f"l{i:02d}.wav")) as w:
            durs.append(w.getnframes() / w.getframerate())
    return durs


def main():
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg was not found on PATH.")
    durs = speak([l[1] for l in LINES])
    starts, t = [], LEAD
    for d in durs:
        starts.append(t); t += d + GAP
    total = t + TAIL
    nf = int(round(total * FPS))
    out = OUT / "lecture_dwsim_pf.mp4"
    OUT.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BOARD)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(TMP / "silent.mp4")],
                         stdin=subprocess.PIPE)
    for fr in range(nf):
        tv = fr / FPS
        li = max([i for i, s in enumerate(starts) if s <= tv] or [0])
        scene = LINES[li][0]
        ax.clear(); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
        ax.text(0.02, 0.02, "Lecture: steady state and dynamics, SAGD steam plant", fontsize=9, color=CHALK2, family=FONT)
        for j, (name, text, items) in enumerate(LINES):
            if name != scene or j > li:
                continue
            for frac, kind, pl in items:
                t_item = starts[j] + frac * durs[j]
                q = (tv - t_item) / REVEAL
                if q <= 0:
                    continue
                draw_item(ax, kind, pl, min(1.0, q))
        fig.canvas.draw()
        p.stdin.write(np.asarray(fig.canvas.buffer_rgba()).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg failed")
    plt.close(fig)

    # mix the voice at its start times
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(TMP / "silent.mp4")]
    for i in range(len(LINES)):
        args += ["-i", str(TMP / f"l{i:02d}.wav")]
    fc = []
    for i, st in enumerate(starts, start=1):
        ms = int(round(st * 1000))
        fc.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono,adelay={ms}|{ms}[a{i}]")
    fc.append("".join(f"[a{i}]" for i in range(1, len(LINES) + 1)) + f"amix=inputs={len(LINES)}:normalize=0:duration=longest[aout]")
    args += ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)
    (OUT / "lecture_dwsim_pf_narration.txt").write_text(
        "Narration of lecture_dwsim_pf.mp4 (voice: Kokoro af_heart).\n\n"
        + "".join(f"{s:6.1f} s  {l[1]}\n" for s, l in zip(starts, LINES)), encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} ({total:.0f} s, {nf} frames)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
