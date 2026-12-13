"""Operator-training video for any scenario placement, physics model only (generic layout).

  python tools/make_scenario_video.py [PL-001 PL-003 ...]   default: every placement except PL-002 (own video)

Layout: up to four trends of the physics model (tags of the scenario's expected alarms) with their alarm limits,
the expected alarms with the time the physics model raises each, the operator log, caption and voice.
Story: the events the model run recorded (alarms, trips, operator and equipment events), each spoken while the trends
move from its time to the next event. Workbook steps with no recorded event are not narrated; --dry-run lists them.
Every number comes from the simulation historian or its event journal. Output: out/video/<placement>_<scenario>.mp4
(+ .srt and _narration.txt). --dry-run writes the text only, to out/exercise_scn101/narration/.
Voice: Kokoro af_heart through tools/kokoro_tts.py (KOKORO_HOME holds its venv and model).
"""
import argparse
import bisect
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "out" / "video"
NARRATION = ROOT / "out" / "exercise_scn101" / "narration"      # --dry-run text
KOKORO = Path(os.environ.get("KOKORO_HOME", r"D:\Packages\kokoro_tts"))
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
W, H, DPI, FPS = 1920, 1080, 100, 30
C = dict(bg="#F6F7F9", ink="#1F2A36", mute="#6B7785", p="#1f77b4", hl="#E8710A", ok="#2E9E5B", warn="#C0392B",
         grey="#8A8F96", card="#FFFFFF", edge="#D5DAE0")
LEAD, GAP, CARD_TAIL, CARD_MIN = 0.8, 0.45, 1.0, 4.0
SAY = [(r"\bSAGD\b", "Saag-Dee"), (r"\bOTSG-?\s?", "O T S G "), (r"\bBMS\b", "B M S"), (r"\bHP\b", "H P"),
       (r"\bkPag\b", "kilopascals gauge"), (r"\bkPa\b", "kilopascals"), (r"\bSm³/h\b", "standard cubic metres per hour"),
       (r"\bt/h\b", "tonnes per hour"), (r"\bm³/d\b", "cubic metres per day"), (r"\bmg/L\b", "milligrams per litre"),
       (r"\s?%", " percent"), (r"\bT\+(\d+) min\b", r"T plus \1 minutes"), (r"\bT-(\d+) min\b", r"T minus \1 minutes"),
       (r"\b(\d+) min\b", r"\1 minutes"), (r"\b(\d+) s\b", r"\1 seconds"), (r"\bdeg C\b|°C", "degrees Celsius"),
       (r"\bC\b(?=[ ,.]|$)", "Celsius")]


def spoken(text):
    for pat, rep in SAY:
        text = re.sub(pat, rep, text)
    return text


def say_t(t):
    n = round(t)
    return f"T {'plus' if n >= 0 else 'minus'} {abs(n)} minute{'' if abs(n) == 1 else 's'}"


def tag_of(e):
    """'TIC-6503 L' -> ('TIC-6503', 'L')."""
    tag, kind = e.rsplit(" ", 1)
    return tag, kind


def parse_steps(text):
    return [p.strip(" .;") for p in re.split(r"\(\d+\)\s*", str(text)) if p.strip(" .;")]


def sentence(s):
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


# ---------------------------------------------------------------- data
def load(pid):
    from pf import master
    from pf.compare_scripted import COMP, SCRIPTED, first_alarms, on_grid, read_window
    pl = pd.read_csv(COMP / "answer_key" / "placements.csv", dtype=str).set_index("Placement ID").loc[pid]
    sid = pl["Scenario ID"]
    T0 = datetime.fromisoformat(pl["T0"][:19])
    ta, tb = datetime.fromisoformat(pl["Window start"][:19]), datetime.fromisoformat(pl["Window end"][:19])
    wb = master.wb()
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}[sid]
    exp = [x.strip() for x in str(pl["Expected alarms"]).split(";") if x.strip()]
    pts = pd.read_csv(SCRIPTED / "points.csv", dtype=str, keep_default_na=False).set_index("Source tag")

    def pinfo(tag):
        key = f"BS.{tag}.PV"
        if key not in pts.index:
            return dict(desc=tag, unit="", lims={})
        r = pts.loc[key]
        lims = {k: float(r[k]) for k in ("LL", "L", "H", "HH") if str(r[k]).strip()}
        desc = re.split(r"\s*\(", str(r["Description"]))[0].strip()[:48]
        return dict(desc=desc, unit=str(r["Unit"]), lims=lims)

    cand = list(dict.fromkeys(tag_of(e)[0] for e in exp))[:4]
    series = read_window(COMP, cand, ta, tb)
    tags = [t for t in cand if series[t][0]]
    if not tags:
        raise RuntimeError(f"{pid}: no historian data for {cand}")
    grid = {t: on_grid(series[t], ta, tb) for t in tags}
    tm = (np.arange(len(grid[tags[0]])) * 5 + (ta - T0).total_seconds()) / 60.0
    fc = first_alarms(COMP, ta, tb)
    first = {e: float((fc[e] - T0).total_seconds() / 60) for e in exp if e in fc}
    ev = pd.read_csv(COMP / "events.csv", dtype=str, keep_default_na=False)
    ev["t"] = [(datetime.fromisoformat(x[:19]) - T0).total_seconds() / 60 for x in ev["Time"]]
    ops = ev[(ev.t >= tm[0]) & (ev.t <= tm[-1]) & ev["Event type"].isin(["TRIP", "OPERATOR_CHANGE", "OPERATOR_ENTRY", "EQUIPMENT_STATE"])]
    # the event journal also holds scripted events of other plant areas: keep what the model run itself recorded
    own = set(pd.read_csv(ROOT / "out" / "work" / "hist_raw" / "events_model.csv", dtype=str)["State/Action"])
    ops = ops[ops["State/Action"].isin(own)]
    ops = [(float(t), f"{asset} {a}" if typ == "EQUIPMENT_STATE" else a, typ)
           for t, asset, a, typ in zip(ops.t, ops["Asset"], ops["State/Action"], ops["Event type"], strict=True)]
    return dict(pid=pid, sid=sid, T0=T0.strftime("%Y-%m-%d %H:%M"), title=str(scen[1]), cause=str(scen[6]),
                first_tag=str(scen[5]), steps=parse_steps(scen[7]), exp=exp, tags=tags,
                info={t: pinfo(t) for t in tags}, grid=grid, tm=tm, first=first, ops=ops)


# ---------------------------------------------------------------- story
def reading(D, tag, t):
    """Value of a trend at the time the caption shows it."""
    inf = D["info"][tag]
    return f"{float(np.interp(t, D['tm'], D['grid'][tag])):,.4g} {inf['unit']}".strip()


def not_shown(D):
    """Workbook steps the model run does not show. Returned as text for the review; never narrated."""
    out = []
    for n, s in enumerate(D["steps"], 1):
        miss = [e for e in D["exp"] if tag_of(e)[0] in s and e not in D["first"]]
        named = any(tag_of(e)[0] in s for e in D["exp"])
        if miss:
            out.append(f"Step {n}, {', '.join(miss)} not raised: {sentence(s)}")
        elif not named and not D["ops"]:
            out.append(f"Step {n}, no recorded event: {sentence(s)}")
        elif not named:
            out.append(f"Step {n}, no instrument named, compare by hand with the recorded events: {sentence(s)}")
    steps = " ".join(D["steps"])
    quiet = [e for e in D["exp"] if e not in D["first"] and tag_of(e)[0] not in steps]
    if quiet:
        out.append(f"Expected alarms not raised and not named in a step: {', '.join(quiet)}")
    return out


def story(D):
    """Narration lines built from the recorded events (model alarms, trips, operator and equipment events), each shown from
    its own time to the next event, plus intro and outro. Workbook steps without an event are listed by not_shown()."""
    tm0, tm1 = float(D["tm"][0]), float(D["tm"][-1])
    events = []
    for e, t in D["first"].items():
        tag, kind = tag_of(e)
        desc = D["info"][tag]["desc"] if tag in D["info"] else tag
        lim = D["info"].get(tag, {}).get("lims", {}).get(kind)
        now = f", limit {lim:,.4g} {D['info'][tag]['unit']}" if lim is not None and D["info"][tag]["unit"] != "on/off" else ""
        events.append((t, f"{desc} {kind} alarm{now}", [tag] if tag in D["tags"] else []))
    verb = {"TRIP": "Trip", "OPERATOR_CHANGE": "Operator", "OPERATOR_ENTRY": "Operator", "EQUIPMENT_STATE": "Equipment"}
    events += [(t, f"{verb[typ]}: {a}", []) for t, a, typ in D["ops"]]
    events.sort(key=lambda e: (e[0], e[1]))
    groups = []
    for e in events:
        if groups and e[0] - groups[-1][0][0] < 1.0:              # events within a minute share a line
            groups[-1].append(e)
        else:
            groups.append([e])
    start = f"Before the event: {', '.join(f'{D["info"][t]["desc"]} {reading(D, t, tm0)}' for t in D['tags'])}."
    lines = [dict(t0=tm0, t1=groups[0][0][0] if groups else tm1, text=start, focus=list(D["tags"]))]
    for n, g in enumerate(groups):
        end = groups[n + 1][0][0] if n + 1 < len(groups) else tm1
        txt = " ".join(sentence(f"At {say_t(t)}, {a}") for t, a, _ in g)
        lines.append(dict(t0=g[0][0], t1=end, text=txt, focus=list(dict.fromkeys(f for _, _, fs in g for f in fs))))
    if not groups:
        lines[0]["text"] += " The run records no alarm and no operator action."
    for k, ln in enumerate(lines):
        ln["k"] = k
    n_r = sum(1 for e in D["exp"] if e in D["first"])
    miss = [e for e in D["exp"] if e not in D["first"]]
    intro = f"{D['title']}. This is the physics model only, for operator training."
    outro = f"Summary. The physics model raises {n_r} of the {len(D['exp'])} expected alarms." if n_r else \
        (f"Summary. The physics model raises none of the {len(D['exp'])} expected alarms in this window. "
         "This scenario is not yet usable for training.")
    if miss and n_r:
        outro += f" Not raised: {', '.join(miss)}."
    return lines, intro, outro, n_r


def silent_seconds(text):
    """Estimated speech length when no voice is made."""
    return max(2.5, len(text) / 15.0)


def dry_run(pid, folder):
    """Timeline, captions and spoken text of one placement as a text file. No voice, no render, no change under out/video."""
    D = load(pid)
    lines, intro, outro, n_r = story(D)
    t, body = LEAD, []
    for span, txt in [("card", intro), *[(f"{ln['t0']:+.1f} to {ln['t1']:+.1f} min", ln["text"]) for ln in lines], ("card", outro)]:
        body += [f"{t:6.1f} s  plant {span}", f"          caption: {txt}", f"          voice:   {spoken(txt)}"]
        t += silent_seconds(txt) + GAP
    folder.mkdir(parents=True, exist_ok=True)
    miss = not_shown(D)
    f = folder / f"{pid}_{D['sid']}.txt"
    f.write_text("\n".join([f"Dry run of {pid} {D['sid']}. Times are estimates from caption length; lines come from recorded events.", "", *body, "",
                            "Workbook steps not shown by the model, or to compare by hand (not narrated):", *(f"- {m}" for m in miss or ["none"]), ""]),
                 encoding="utf-8", newline="\n")
    return f


def card_image(title, lines, foot=""):
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=C["bg"])
    fig.text(0.06, 0.88, title, fontsize=26, weight="bold", color=C["ink"], va="top")
    y = 0.76
    for ln in lines:
        for sub in textwrap.wrap(ln, 105) or [""]:
            fig.text(0.08, y, sub, fontsize=17, color=C["ink"], va="top")
            y -= 0.055
        y -= 0.02
    if foot:
        fig.text(0.06, 0.05, foot, fontsize=11, color=C["mute"])
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba()).copy()
    plt.close(fig)
    return img


# ---------------------------------------------------------------- scene
class Scene:
    def __init__(self, P):
        self.P = P
        z = np.load(Path(P["tmp"]) / "data.npz")
        self.tm = z["tm"]
        self.g = {t: z[f"g_{t}"] for t in P["tags"]}
        self.fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=C["bg"])
        f = self.fig
        f.text(0.03, 0.955, f"{P['sid']}   {P['title']}", fontsize=20, weight="bold", color=C["ink"])
        f.text(0.03, 0.925, f"placement {P['pid']}   physics model only, for operator training", fontsize=12, color=C["mute"])
        self.clock = f.text(0.97, 0.955, "", fontsize=20, weight="bold", ha="right", color=C["ink"])
        self.stepc = f.text(0.97, 0.925, "", fontsize=12, ha="right", color=C["mute"])
        n_t = len(P["tags"][:4])
        rects = {1: [(0.04, 0.26, 0.60, 0.61)],
                 2: [(0.04, 0.26, 0.29, 0.61), (0.36, 0.26, 0.29, 0.61)]}.get(n_t,
                 [(0.04, 0.56, 0.29, 0.31), (0.36, 0.56, 0.29, 0.31), (0.04, 0.20, 0.29, 0.31), (0.36, 0.20, 0.29, 0.31)])
        self.axes, self.ln, self.cur = {}, {}, {}
        for k, t in enumerate(P["tags"][:4]):
            a = f.add_axes(rects[k])
            y = self.g[t]
            lo, hi = float(np.nanmin(y)), float(np.nanmax(y))
            pad = 0.10 * ((hi - lo) or max(abs(hi), 1.0))
            a.set_xlim(self.tm[0], self.tm[-1]); a.set_ylim(lo - pad, hi + pad)
            inf = P["info"][t]
            a.set_title(f"{t}  {inf['desc']} ({inf['unit']})", fontsize=10, loc="left")
            a.tick_params(labelsize=8); a.grid(alpha=0.25)
            for kind, v in inf["lims"].items():
                if lo - pad <= v <= hi + pad:
                    a.axhline(v, color=C["grey"], ls="--", lw=0.9)
                    a.text(self.tm[-1], v, kind, fontsize=8, color=C["mute"], ha="right", va="bottom")
            a.set_xlabel("minutes from T0", fontsize=8)
            self.ln[t], = a.plot([], [], color=C["p"], lw=2.0)
            self.cur[t] = a.axvline(self.tm[0], color=C["ink"], lw=0.9)
            self.axes[t] = a
        f.text(0.70, 0.88, "Expected alarms (physics first time)", fontsize=12, weight="bold", color=C["ink"])
        self.arows = [f.text(0.70, 0.84 - 0.032 * i, "", fontsize=10.5, family="monospace") for i in range(len(P["exp"]))]
        f.text(0.70, 0.50, "Operator log", fontsize=12, weight="bold", color=C["ink"])
        self.orows = [f.text(0.70, 0.46 - 0.032 * i, "", fontsize=10, family="monospace") for i in range(12)]
        self.cap = f.text(0.04, 0.11, "", fontsize=15, color=C["ink"], va="center",
                          bbox=dict(boxstyle="round,pad=0.5", fc="white", ec=C["edge"], lw=1.2))
        f.text(W / DPI - 0.2, 0.01, "Schematic-free layout. All numbers come from the simulation of this scenario.",
               fontsize=9, color=C["mute"], ha="right")

    def frame(self, t, seg):
        P = self.P
        self.clock.set_text(f"T{'+' if t >= 0 else '-'}{abs(t):.0f} min")
        self.stepc.set_text(seg["label"])
        n = int(np.searchsorted(self.tm, t, side="right"))
        for tag in P["tags"][:4]:
            self.ln[tag].set_data(self.tm[:n], self.g[tag][:n])
            self.cur[tag].set_xdata([t, t])
            on = tag in seg["focus"]
            for sp in self.axes[tag].spines.values():
                sp.set_color(C["hl"] if on else "black"); sp.set_linewidth(2.6 if on else 0.8)
        for row, e in zip(self.arows, P["exp"]):
            ft = P["first"].get(e)
            if ft is not None and ft <= t:
                row.set_text(f"{e:<18s} +{ft:6.1f} min"); row.set_color(C["warn"]); row.set_weight("bold")
            else:
                row.set_text(f"{e:<18s}   -  "); row.set_color(C["ink"]); row.set_weight("normal")
        shown = [(tt, a) for tt, a, _ in P["ops"] if tt <= t][-12:]
        for i, row in enumerate(self.orows):
            row.set_text(f"{say_t(shown[i][0]).replace(' minutes', ''):>16s}  {shown[i][1][:38]}" if i < len(shown) else "")
        self.cap.set_text("\n".join(textwrap.wrap(seg["cap"], 110)))
        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba())


# ---------------------------------------------------------------- rendering
def render_part(args):
    k, f0, f1, k_tmp = args
    P = json.loads((Path(k_tmp) / "plan.json").read_text(encoding="utf-8"))
    segs, starts = P["segs"], [s["f0"] for s in P["segs"]]
    sc, cards = None, {}
    part = Path(k_tmp) / f"part_{k:02d}.mp4"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(part)], stdin=subprocess.PIPE)
    for fr in range(f0, f1):
        j = bisect.bisect_right(starts, fr) - 1
        seg = segs[j]
        if seg["kind"] == "card":
            if j not in cards:
                cards[j] = card_image(seg["title"], seg["lines"], seg.get("foot", ""))
            img = cards[j]
        else:
            if sc is None:
                sc = Scene(P)
            tnow = seg["t0"] + (seg["t1"] - seg["t0"]) * (fr - seg["f0"] + 1) / seg["nf"]
            img = sc.frame(tnow, seg)
        p.stdin.write(np.ascontiguousarray(img).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on {part}")
    return str(part)


def srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def speak(texts, tmp):
    py = KOKORO / "venv" / "Scripts" / "python.exe"
    for f in (py, KOKORO / "kokoro-v1.0.onnx", KOKORO / "voices-v1.0.bin"):
        if not f.exists():
            raise FileNotFoundError(f"Kokoro TTS not found: {f} (set KOKORO_HOME)")
    tmp.mkdir(parents=True, exist_ok=True)
    spec = tmp / "speak.json"
    spec.write_text(json.dumps([{"text": spoken(t), "path": str(tmp / f"{k}.wav")} for k, t in texts.items()]), encoding="utf-8")
    subprocess.run([str(py), str(Path(__file__).with_name("kokoro_tts.py")), str(spec), str(KOKORO / "kokoro-v1.0.onnx"),
                    str(KOKORO / "voices-v1.0.bin"), VOICE, "1.0"], check=True)
    durs = {}
    for k in texts:
        with wave.open(str(tmp / f"{k}.wav")) as w:
            durs[k] = w.getnframes() / w.getframerate()
    return durs


def make(pid, workers):
    D = load(pid)
    TMP = OUT / f"_tmp_{pid}"
    lines, intro, outro, n_r = story(D)
    texts = {"intro": intro, "outro": outro}
    texts.update({f"s{l['k']}": l["text"] for l in lines})
    durs = speak(texts, TMP)

    # ---- timeline (seconds): intro card, one animated span per step, outro card
    segs, clips, t = [], [], 0.0
    d_intro = LEAD + durs["intro"] + CARD_TAIL
    tag_n = len(D["exp"])
    card1 = dict(kind="card", title=f"{D['sid']}: {D['title']}", lines=[
        f"Placement {pid}     T0 {D['T0']} MST",
        f"Cause: {D['cause']}",
        f"Expected alarms in the workbook: {tag_n}. Physics model only; no comparison with other data."],
        foot="Data: simulation historian and event journal for this placement; scenario from the workbook.",
        dur=max(CARD_MIN, d_intro))
    segs.append(card1); clips.append(("intro", LEAD)); t += card1["dur"]
    for l in lines:
        dur = durs[f"s{l['k']}"] + GAP
        segs.append(dict(kind="anim", t0=l["t0"], t1=l["t1"], focus=l["focus"], cap=l["text"],
                         label=f"Event {l['k'] + 1} of {len(lines)}", dur=dur))
        clips.append((f"s{l['k']}", t)); t += dur
    d_outro = LEAD + durs["outro"] + CARD_TAIL
    card2 = dict(kind="card", title="What the physics model gives", lines=[
        f"Expected alarms raised by the physics model: {n_r} of {tag_n}",
        *[f"{tg} {D['info'][tg]['desc']}: {np.nanmin(D['grid'][tg]):,.4g} to {np.nanmax(D['grid'][tg]):,.4g} {D['info'][tg]['unit']}"
          for tg in D["tags"]],
        f"Recorded trips, operator and equipment events: {len(D['ops'])}",
        *(["The physics model raises none of the expected alarms. Do not use this scenario for training yet."] if n_r == 0 else []),
    ], foot="All values are from the simulation of this placement.", dur=max(CARD_MIN, d_outro))
    segs.append(card2); clips.append(("outro", t + LEAD)); t += card2["dur"]

    f0 = 0
    for s in segs:
        s["nf"] = max(1, int(round(s["dur"] * FPS)))
        s["f0"] = f0; s["label"] = s.get("label", "")
        f0 += s["nf"]
        if s["kind"] == "anim":
            s["t0"], s["t1"] = float(s["t0"]), float(s["t1"])
    total_frames = f0
    total_s = total_frames / FPS

    # ---- data for workers
    TMP.mkdir(parents=True, exist_ok=True)
    np.savez(TMP / "data.npz", tm=D["tm"], **{f"g_{t}": D["grid"][t] for t in D["tags"]})
    plan = dict(tmp=str(TMP), pid=pid, sid=D["sid"], title=D["title"], tags=D["tags"], info=D["info"], exp=D["exp"],
                first=D["first"], ops=D["ops"], segs=segs)
    (TMP / "plan.json").write_text(json.dumps(plan, default=float), encoding="utf-8")

    # ---- render in parallel, then join and mix the clips at their times
    cuts = np.linspace(0, total_frames, workers + 1).astype(int)
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(render_part, [(k, int(cuts[k]), int(cuts[k + 1]), str(TMP)) for k in range(workers)]))
    lst = TMP / "parts.txt"
    lst.write_text("".join(f"file '{Path(p).as_posix()}'\n" for p in parts), encoding="utf-8")
    silent = TMP / "silent.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)], check=True)
    out = OUT / f"{pid}_{D['sid']}.mp4"
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(silent)]
    plan_clips = []
    for key, st in clips:
        plan_clips.append((TMP / f"{key}.wav", st))
    for p, _ in plan_clips:
        args += ["-i", str(p)]
    fc = []
    for i, (_, st) in enumerate(plan_clips, start=1):
        ms = int(round(st * 1000))
        fc.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono,adelay={ms}|{ms}[a{i}]")
    fc.append("".join(f"[a{i}]" for i in range(1, len(plan_clips) + 1)) + f"amix=inputs={len(plan_clips)}:normalize=0:duration=longest[aout]")
    args += ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
             "-t", f"{total_s:.2f}", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)

    # ---- subtitles and narration text next to the video
    spoken_lines = [("intro", intro), *[(f"s{l['k']}", l["text"]) for l in lines], ("outro", outro)]
    starts = dict(clips)
    (OUT / f"{pid}_{D['sid']}.srt").write_text("".join(
        f"{i + 1}\n{srt_time(starts[k])} --> {srt_time(starts[k] + durs[k])}\n{txt}\n\n" for i, (k, txt) in enumerate(spoken_lines)), encoding="utf-8")
    (OUT / f"{pid}_{D['sid']}_narration.txt").write_text(
        f"Narration of {pid}_{D['sid']}.mp4 (voice: Kokoro {VOICE}). Physics model only.\n\n"
        + "".join(f"{starts[k]:7.1f} s  {txt}\n" for k, txt in spoken_lines), encoding="utf-8")
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"wrote {out.relative_to(ROOT)} ({total_s:.0f} s, {len(lines)} lines, {n_r}/{tag_n} expected alarms raised)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("placements", nargs="*")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--dry-run", action="store_true", help="timeline, captions and spoken text only: no voice, no render")
    a = ap.parse_args()
    if not a.dry_run and not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg was not found on PATH.")
    from pf.compare_scripted import COMP
    allp = pd.read_csv(COMP / "answer_key" / "placements.csv", dtype=str)["Placement ID"].tolist()
    todo = a.placements or [p for p in allp if p != "PL-002"]
    for pid in todo:
        if a.dry_run:
            print("wrote", dry_run(pid, NARRATION).relative_to(ROOT))
            continue
        make(pid, a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
