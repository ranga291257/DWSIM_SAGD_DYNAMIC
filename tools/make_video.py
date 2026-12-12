"""Narrated demo video of one scenario: the physics model against the scripted historian (BS_SAGD_WIN11), same placement.

  python tools/make_video.py [PL-002]        writes out/video/<placement>_<scenario>.mp4 (1280 x 720, 20 fps, ffmpeg)

Cards: title, how the physics run is made, animated trends, summary.
In the trends the animation stops at each key moment of the scenario (trip, alarms, operator actions, pressure low,
restart), highlights the trends concerned, shows a caption and a female voice explains what the plant is doing.
Every number shown or spoken is read from the historians, events and reports (nothing typed in).

Voice: Kokoro (kokoro-onnx) in its own venv. KOKORO_HOME (default D:/Packages/kokoro_tts) holds venv/,
kokoro-v1.0.onnx and voices-v1.0.bin; KOKORO_VOICE (default af_heart), KOKORO_SPEED (default 1.0).
"""
import json
import os
import re
import subprocess
import sys
import textwrap
import wave
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pf import master  # noqa: E402
from pf.compare_scripted import COMP, SCRIPTED, first_alarms, on_grid, read_window  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "video"
W, H, FPS, DPI = 1280, 720, 20, 100
ANIM_S = 42.0      # s of moving trend (holds at the key moments come on top)
C_SCR, C_COMP, BG, INK = "#4472c4", "#e8710a", "#ffffff", "#1a1a1a"
LOOPS = {"SCN-101": ["BS-5388", "PIC-5601", "FIC-5321", "LIC-5341", "PI-5337", "FI-5602"]}
NARR_GAP = 0.5     # s of silence after each spoken line
CARD_TAIL = 1.0    # s a card stays up after its speech ends
KOKORO = Path(os.environ.get("KOKORO_HOME", r"D:\Packages\kokoro_tts"))
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
SPEED = os.environ.get("KOKORO_SPEED", "1.0")

SAY = [(r"\bSAGD\b", "Saag-Dee"), (r"\bOTSGs\b", "O T S Gs"), (r"\bOTSG-?\s?", "O T S G "), (r"\bBMS\b", "B M S"),
       (r"\bkPag\b", "kilopascal gauge"), (r"\bt/h\b", "tonnes per hour"), (r"\s?%", " percent"),
       (r"\bT\+(\d+) min\b", r"T plus \1 minutes"), (r"\bT-(\d+) min\b", r"T minus \1 minutes"),
       (r"\b(\d+) min\b", r"\1 minutes")]


def spoken(text):
    """Screen text -> what the voice should say (acronyms, units, SAGD said as Saag-Dee)."""
    for pat, rep in SAY:
        text = re.sub(pat, rep, text)
    return text


class Video:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                                   "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(path)],
                                  stdin=subprocess.PIPE)
        self.n = 0

    @property
    def t(self):
        return self.n / FPS

    def frame(self, fig, repeat=1):
        fig.canvas.draw()
        buf = bytes(fig.canvas.buffer_rgba())
        for _ in range(repeat):
            self.p.stdin.write(buf)
        self.n += repeat

    def close(self):
        self.p.stdin.close()
        if self.p.wait():
            raise RuntimeError("ffmpeg failed")


def card(title, lines, foot=""):
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BG)
    fig.text(0.06, 0.84, title, fontsize=24, weight="bold", color=INK, va="top")
    y = 0.70
    for ln in lines:
        big = not ln.startswith("  ")
        fig.text(0.08 if big else 0.11, y, ln.strip(), fontsize=16 if big else 13, color=INK if big else "#444444", va="top")
        y -= 0.075 if big else 0.06
    if foot:
        fig.text(0.06, 0.05, foot, fontsize=10, color="#777777")
    return fig


def speak(texts, folder):
    """Kokoro: {key: text} -> folder/<key>.wav. Returns seconds per key."""
    py = KOKORO / "venv" / "Scripts" / "python.exe"
    for f in (py, KOKORO / "kokoro-v1.0.onnx", KOKORO / "voices-v1.0.bin"):
        if not f.exists():
            raise FileNotFoundError(f"Kokoro TTS not found: {f} (set KOKORO_HOME)")
    folder.mkdir(parents=True, exist_ok=True)
    spec = folder / "speak.json"
    spec.write_text(json.dumps([{"text": t, "path": str(folder / f"{k}.wav")} for k, t in texts.items()]), encoding="utf-8")
    r = subprocess.run([str(py), str(Path(__file__).with_name("kokoro_tts.py")), str(spec), str(KOKORO / "kokoro-v1.0.onnx"),
                        str(KOKORO / "voices-v1.0.bin"), VOICE, SPEED], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"Kokoro failed: {r.stderr.strip()[-2000:]}")
    print(r.stdout.strip())
    durs = {}
    for k in texts:
        with wave.open(str(folder / f"{k}.wav")) as w:
            durs[k] = w.getnframes() / w.getframerate()
    return durs


def mux(silent, clips, total, final):
    """Mix the spoken clips at their start times (s) into the silent video. clips: [(wav path, start s)]."""
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(silent)]
    for p, _ in clips:
        args += ["-i", str(p)]
    fc = []
    for i, (_, t) in enumerate(clips, start=1):
        ms = int(round(t * 1000))
        fc.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono,adelay={ms}|{ms}[a{i}]")
    fc.append("".join(f"[a{i}]" for i in range(1, len(clips) + 1))
              + f"amix=inputs={len(clips)}:normalize=0:duration=longest[aout]")
    args += ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", str(final)]
    subprocess.run(args, check=True)


def story_scn101(tm, gs, gc, fs, fc, rel, ops):
    """Key moments of SCN-101 (physics run), each {t: min from T0, focus: loops, text: caption}. Numbers from the data."""
    at = lambda y, t: y[min(np.searchsorted(tm, t), len(tm) - 1)]  # noqa: E731
    first = lambda cond: float(tm[np.argmax(cond)]) if cond.any() else None  # noqa: E731
    mn = lambda t: f"T{'+' if t >= 0 else '-'}{abs(round(t))} min"  # noqa: E731
    op = {}
    for _, r in ops.iterrows():
        a = r["State/Action"]
        for key, pat in (("cut", "set points to"), ("purge", "purge"), ("light", "Light-off"), ("back", "back to")):
            if pat in a and key not in op:
                op[key] = (float(r.t), a)
    fl, p, fg, lv, po, fi = (gc[k] for k in LOOPS["SCN-101"])
    b = [{"t": tm[0], "focus": [], "text":
          "Six trends. Left column: OTSG-3 flame, OTSG-3 fuel gas, OTSG-3 steam outlet pressure. "
          "Right column: steam header pressure, OTSG-3 separator level, total steam to the field. "
          "Orange is the physics model, blue the scripted historian. The plant starts at normal steady state."}]
    t_trip = first(fl < 0.5)
    t_f0 = first((tm > t_trip) & (fg < 0.01 * fg[0]))
    b.append({"t": t_trip, "focus": ["BS-5388", "FIC-5321"], "text":
              f"T+0 min. The flame scanner loses the main flame and the BMS trips OTSG-3. "
              f"Fuel gas goes from {fg[0]:,.0f} to zero in {(t_f0 - t_trip) * 60:.0f} seconds."})
    lh_c, lh_s = rel(fc, "LIC-5341 H"), rel(fs, "LIC-5341 H")
    if lh_c is not None:
        tail = f" The scripted historian only gets there at {mn(lh_s)}." if lh_s is not None else ""
        b.append({"t": lh_c, "focus": ["LIC-5341", "PI-5337"], "text":
                  f"With no firing, the feedwater is no longer boiled: the OTSG-3 outlet pressure falls and the water "
                  f"goes to the separator. Its level rises and hits the high alarm at {mn(lh_c)}.{tail}"})
    pl_c, pl_s = rel(fc, "PIC-5601 L"), rel(fs, "PIC-5601 L")
    if pl_c is not None:
        tail = f", the scripted one at {mn(pl_s)}" if pl_s is not None else ""
        b.append({"t": pl_c, "focus": ["PIC-5601"], "text":
                  f"With one steam generator lost, the header pressure falls through its low alarm. "
                  f"The physics model gets there at {mn(pl_c)}{tail}: the header line pack holds the pressure up for a while."})
    t_min = float(tm[np.nanargmin(p)])
    if "cut" in op:
        t, a = op["cut"]
        b.append({"t": t, "focus": ["FI-5602"], "text":
                  f"The operator answers the alarm: {a.rstrip('.')}. Total steam to the field goes from "
                  f"{fi[0]:,.0f} to {at(fi, t_min + 10):,.0f} t/h."})
    b.append({"t": t_min, "focus": ["PIC-5601"], "text":
              f"The header pressure bottoms out at {np.nanmin(p):,.0f} kPag at {mn(t_min)}, then recovers as the other four "
              f"OTSGs fire harder. The scripted low is {np.nanmin(gs['PIC-5601']):,.0f} kPag."})
    if "purge" in op:
        t, a = op["purge"]
        b.append({"t": t, "focus": ["BS-5388"], "text": f"{mn(t)}. {a.rstrip('.')}. OTSG-3 is still dark."})
    if "light" in op:
        t, a = op["light"]
        b.append({"t": t, "focus": ["BS-5388", "FIC-5321", "PI-5337"], "text":
                  f"{mn(t)}. {a.rstrip('.')}. The flame is back; fuel gas and the OTSG-3 outlet pressure climb."})
    ll_c = rel(fc, "LIC-5341 L")
    if ll_c is not None:
        b.append({"t": ll_c, "focus": ["LIC-5341"], "text":
                  f"As OTSG-3 makes steam again, the separator drains, down to {round(np.nanmin(lv[tm > t_trip])) + 0:d} %, "
                  f"and the low alarm comes in at {mn(ll_c)}. The scripted historian does not show this."})
    if "back" in op:
        t, a = op["back"]
        b.append({"t": t, "focus": ["PIC-5601", "FI-5602"], "text":
                  f"{mn(t)}. {a.rstrip('.')}. The header pressure peaks at {np.nanmax(p):,.0f} kPag and settles back "
                  f"at {p[-1]:,.0f} kPag. The plant is back to normal."})
    b.sort(key=lambda x: x["t"])
    for i, x in enumerate(b):
        x["key"] = f"beat{i:02d}"
    return b


def main(pid="PL-002"):
    pl = pd.read_csv(COMP / "answer_key" / "placements.csv", dtype=str).set_index("Placement ID").loc[pid]
    sid = pl["Scenario ID"]
    T0 = datetime.fromisoformat(pl["T0"][:19])
    t_a, t_b = datetime.fromisoformat(pl["Window start"][:19]), datetime.fromisoformat(pl["Window end"][:19])
    wb = master.wb()
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}[sid]
    inst = {r[0]: r for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:] if r[0]}
    pts = pd.read_csv(SCRIPTED / "points.csv", dtype=str, keep_default_na=False).set_index("Source tag")
    loops = LOOPS[sid]
    sa, ca = read_window(SCRIPTED, loops, t_a, t_b), read_window(COMP, loops, t_a, t_b)
    gs = {k: on_grid(sa[k], t_a, t_b) for k in loops}
    gc = {k: on_grid(ca[k], t_a, t_b) for k in loops}
    tm = (np.arange(len(next(iter(gc.values())))) * 5 + (t_a - T0).total_seconds()) / 60.0
    exp = [s.strip() for s in str(scen[9]).split(";") if s.strip()]
    fs, fc = first_alarms(SCRIPTED, t_a, t_b), first_alarms(COMP, t_a, t_b)
    rel = lambda d, k: (d[k] - T0).total_seconds() / 60 if k in d else None  # noqa: E731
    ev = pd.read_csv(COMP / "events.csv", dtype=str, keep_default_na=False)
    ev["t"] = [(datetime.fromisoformat(x[:19]) - T0).total_seconds() / 60 for x in ev["Time"]]
    ops = ev[(ev.t >= tm[0]) & (ev.t <= tm[-1]) & ev["Event type"].isin(["TRIP", "OPERATOR_CHANGE", "OPERATOR_ENTRY"])]

    # ---- summary numbers (read before rendering: the narration is made first)
    n_s = sum(1 for e in exp if e in fs)
    n_c = sum(1 for e in exp if e in fc)
    pmin_s, pmin_c = np.nanmin(gs["PIC-5601"]), np.nanmin(gc["PIC-5601"])
    lv_s, lv_c = np.nanmax(gs["LIC-5341"]), np.nanmax(gc["LIC-5341"])
    lv_c_min = np.nanmin(gc["LIC-5341"][int(np.nanargmax(gc["LIC-5341"])):])
    extra = sorted(k for k in fc if k not in exp and t_a <= fc[k] <= t_b)
    sum_lines = [f"Expected alarms raised: scripted {n_s} of {len(exp)}, physics {n_c} of {len(exp)}",
                 f"Header PIC-5601 low point: scripted {pmin_s:,.0f} kPag, physics {pmin_c:,.0f} kPag",
                 f"OTSG-3 separator LIC-5341: scripted peak {lv_s:.0f} %; physics fills to {lv_c:.0f} %, then drains to {round(lv_c_min) + 0:d} % at restart",
                 f"Alarms the physics adds (not in the workbook list): {len(extra)}"]
    sum_say = [f"Of the {len(exp)} expected alarms, the scripted historian raises {n_s} and the physics model {n_c}.",
               f"The header pressure low point is {pmin_s:,.0f} kPag scripted, {pmin_c:,.0f} kPag physics.",
               f"The OTSG-3 separator fills to {lv_c:.0f} % in the physics model and drains to {round(lv_c_min) + 0:d} % at restart; "
               f"the scripted one peaks at {lv_s:.0f} %.",
               f"The physics model also raises {len(extra)} alarms that are not in the workbook list."]
    tt = ROOT / "out" / "theta_tau.csv"
    if tt.exists():
        d = pd.read_csv(tt)
        r = d[(d.scenario == sid) & (d.tag == "PIC-5601")]
        if len(r):
            r = r.iloc[0]
            sum_lines.append(f"Header time constant: workbook {r.wb_tau_s:.0f} s, physics {r.tau_s:.0f} s (change list P-6)")
            sum_say.append(f"The header time constant is {r.wb_tau_s:.0f} seconds in the workbook and {r.tau_s:.0f} seconds in the physics model.")

    beats = story_scn101(tm, gs, gc, fs, fc, rel, ops)
    texts = {
        "title": f"{scen[1]}. Blue Star SAGD, a fictional plant with synthetic data. "
                 f"We run the physics model against the scripted historian, on the same placement.",
        "method": "How the physics run is made. Start from the stored normal steady state, two hours before the event. "
                  "Apply only the initiating event: OTSG-3 flame failure and BMS trip. From there the plant answers by physics: "
                  "the steam network, the controllers, burner management and the separators. Operators act when their alarms fire.",
        "summary": "What the physics adds. " + " ".join(sum_say),
    }
    texts.update({b["key"]: b["text"] for b in beats})
    durs = speak({k: spoken(t) for k, t in texts.items()}, OUT / "narration" / f"{pid}_{sid}")

    def hold(key, nominal):
        return max(nominal, durs[key] + CARD_TAIL)

    path = OUT / f"{pid}_{sid}.mp4"
    silent = path.with_name(path.stem + "_silent.mp4")
    v = Video(silent)
    cues = {}  # narration key -> video time (s) it starts

    # ---- card 1: title
    cues["title"] = v.t
    f = card(f"{sid}: {scen[1]}",
             ["Blue Star SAGD (fictional facility, synthetic data)",
              "Physics model (DWSIM_SAGD_DYNAMIC) against the scripted historian (BS_SAGD_WIN11)",
              f"  Same placement {pid}, T0 = {T0:%Y-%m-%d %H:%M} MST, first alarm {scen[5]}",
              f"  Orange: physics model     Blue: scripted"],
             "Data: out/historian (computed) and the delivered scripted historian (read only)")
    v.frame(f, int(hold("title", 4.5) * FPS)); plt.close(f)

    # ---- card 2: how the physics run is made
    cues["method"] = v.t
    lines = ["1. Load the stored normal steady state (IC-NORMAL) 2 h before the event",
             "2. Apply only the initiating event: OTSG-3 flame failure, BMS trip",
             "3. The plant answers by physics: 42-unknown steam network (IAPWS-IF97),",
             "  PI controllers, burner management, separators, header line pack",
             "4. Operators act when their alarms fire:"]
    lines += [f"  T{round(r.t) + 0:+d} min   {r['State/Action']}" for _, r in ops.iterrows() if r["Event type"] != "TRIP"]
    f = card("How the physics run is made", lines, "The scripted historian instead moves each tag by a steady-state difference through a dead time and a lag")
    v.frame(f, int(hold("method", 7) * FPS)); plt.close(f)

    # ---- animation, stopping at each key moment while it is explained
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BG)
    fig.text(0.02, 0.965, f"{sid}: {scen[1]}", fontsize=14, weight="bold", color=INK)
    fig.text(0.02, 0.93, "orange: physics model    blue: scripted    dashed: alarm limits", fontsize=10, color="#555555")
    clock = fig.text(0.985, 0.955, "", fontsize=20, weight="bold", ha="right", color=INK)
    axes, lines_s, lines_c, cursors = {}, {}, {}, []
    for k, loop in enumerate(loops):
        ax = fig.add_axes([0.05 + (k % 2) * 0.33, 0.66 - (k // 2) * 0.29, 0.29, 0.22])
        p = pts.loc[f"BS.{loop}.PV"]
        lo, hi = float(p["Range low"]), float(p["Range high"])
        allv = np.concatenate([x for x in (gs[loop], gc[loop]) if x is not None])
        pad = 0.08 * (allv.max() - allv.min() or 1.0)
        ax.set_xlim(tm[0], tm[-1])
        ax.set_ylim(max(lo, allv.min() - pad) if loop != "BS-5388" else -0.1, min(hi, allv.max() + pad) if loop != "BS-5388" else 1.15)
        ir = inst.get(loop)
        for kind, c in (("LL", 12), ("L", 13), ("H", 14), ("HH", 15)):
            if ir is not None and ir[c] is not None and ax.get_ylim()[0] <= float(ir[c]) <= ax.get_ylim()[1]:
                ax.axhline(float(ir[c]), color="0.6", ls="--", lw=0.8)
                ax.text(tm[-1], float(ir[c]), kind, fontsize=7, color="0.45", ha="right", va="bottom")
        ax.set_title(f"{loop}  {p['Description'][:44]} ({p['Unit']})", fontsize=7.8, loc="left")
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.25)
        if k >= len(loops) - 2:
            ax.set_xlabel("minutes from T0", fontsize=8)
        lines_s[loop], = ax.plot([], [], color=C_SCR, lw=1.4)
        lines_c[loop], = ax.plot([], [], color=C_COMP, lw=1.6)
        cursors.append(ax.axvline(tm[0], color="#999999", lw=0.8))
        axes[loop] = ax
    fig.text(0.70, 0.86, "Expected alarms (first time, min)", fontsize=10.5, weight="bold")
    fig.text(0.70, 0.83, "alarm               scripted   physics", fontsize=8.5, family="monospace", color="#555555")
    al_txt = [fig.text(0.70, 0.80 - 0.032 * i, "", fontsize=8.5, family="monospace") for i in range(len(exp))]
    fig.text(0.70, 0.50, "Operator log (physics run)", fontsize=10.5, weight="bold")
    op_txt = [fig.text(0.70, 0.47 - 0.034 * i, "", fontsize=8.5, family="monospace") for i in range(len(ops))]
    caption = fig.text(0.70, 0.26, "", fontsize=10, va="top", color=INK, linespacing=1.35,
                       bbox=dict(boxstyle="round,pad=0.5", fc="#fff4e8", ec=C_COMP, lw=1.0), visible=False)

    def focus(loops_on):
        for loop, ax in axes.items():
            on = loop in loops_on
            for sp in ax.spines.values():
                sp.set_color(C_COMP if on else "black")
                sp.set_linewidth(2.4 if on else 0.8)

    n_fr, bi = int(ANIM_S * FPS), 0
    for fr in range(n_fr):
        tnow = tm[0] + (tm[-1] - tm[0]) * (fr + 1) / n_fr
        m = tm <= tnow
        for loop in loops:
            if gs[loop] is not None:
                lines_s[loop].set_data(tm[m], gs[loop][m])
            lines_c[loop].set_data(tm[m], gc[loop][m])
        for c in cursors:
            c.set_xdata([tnow, tnow])
        clock.set_text(f"T{tnow:+.0f} min")
        for i, e in enumerate(exp):
            s, c = rel(fs, e), rel(fc, e)
            ss = f"{s:+6.1f}" if s is not None and s <= tnow else "   -  "
            cs = f"{c:+6.1f}" if c is not None and c <= tnow else "   -  "
            hit = (c is not None and c <= tnow)
            al_txt[i].set_text(f"{e:18s}  {ss}    {cs}")
            al_txt[i].set_color(C_COMP if hit else INK)
            al_txt[i].set_weight("bold" if hit else "normal")
        for i, (_, r) in enumerate(ops.iterrows()):
            op_txt[i].set_text(f"T{round(r.t) + 0:+4d} min  {r['State/Action'][:34]}" if r.t <= tnow else "")
        while bi < len(beats) and beats[bi]["t"] <= tnow:   # key moment: stop, highlight, caption, speak
            b = beats[bi]
            focus(b["focus"])
            caption.set_text(textwrap.fill(b["text"], 46))
            caption.set_visible(True)
            cues[b["key"]] = v.t
            v.frame(fig, int((durs[b["key"]] + NARR_GAP) * FPS))
            focus([])
            caption.set_visible(False)
            bi += 1
        v.frame(fig)
    v.frame(fig, int(2.0 * FPS))
    plt.close(fig)

    # ---- card 3: summary (numbers from the data)
    cues["summary"] = v.t
    f = card("What the physics adds", sum_lines, "Details: out/COMPARISON.md, out/THETA_TAU.md, docs/METHOD_COMPARISON_BS_SAGD_WIN11.md")
    v.frame(f, int(hold("summary", 9) * FPS)); plt.close(f)
    v.close()
    total = v.t

    folder = OUT / "narration" / f"{pid}_{sid}"
    plan = [(folder / f"{k}.wav", t) for k, t in sorted(cues.items(), key=lambda kv: kv[1])]
    mux(silent, plan, total, path)
    silent.unlink()
    print(f"video: {path.relative_to(ROOT)}, {v.n} frames, {total:.0f} s, {len(plan)} spoken lines "
          f"({len(beats)} key moments in the trends)")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
