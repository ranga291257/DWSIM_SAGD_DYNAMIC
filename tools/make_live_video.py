"""Videos of the operator station (pf/exercise_live.py): the real page, driven through one session of a scenario.

  python tools/make_live_video.py                    all six scenarios: out/video/live_SCN-10x.mp4 (+ .srt, _narration.txt),
                                                     one process per scenario, as many at once as there are physical cores
  python tools/make_live_video.py SCN-104            one of them
  python tools/make_live_video.py --dry-run          the narration text only, no voice, no pictures

Stories (tools/live_video_stories.py): a tour of the page; the event comes and nobody acts; the instructor replays from the
event; the operator acts; debrief. The session is run twice: once without pictures, to take every number in the narration
from the run itself, then again while Edge photographs the page (?layout=video, one picture per second while the plant
moves; the plant is paused for each picture).

Drawn on top of the photographs, and nothing else: the mouse pointer, a ring where it clicks, the outline and the zoom,
and the caption bar. Each click shown is followed by the same command the button sends; the fields show what the operator
typed. Voice: Kokoro through tools/kokoro_tts.py at SPEED. Needs ffmpeg and Microsoft Edge.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf import exercise_live as live  # noqa: E402
from tools.live_video_stories import EVENT, STORIES, F  # noqa: E402
from tools.make_scenario_video import KOKORO, VOICE, silent_seconds, spoken, srt_time  # noqa: E402

OUT = ROOT / "out" / "video"
FPS = 15
SPEED = 0.82                                             # voice speed; 1.0 was found too fast
GAP = 1.2                                                # silence after each line, s
SHOT = (1760, 990)                                       # page size photographed, CSS pixels (16:9)
W, H = 1920, 1080
PLANT_MIN_PER_S = 5                                      # the plant never moves faster than this on screen
ZOOM = 1.7                                               # on the controls while the operator uses them
ACCENT = "#f47230"
EDGE = [Path(os.environ.get("EDGE", "")), Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]


def session(sid):
    s = live.Session(scenario=sid, trip_at=EVENT, thread=False)
    s.running, s.speed, s.msg = True, 300, "Running."     # as the page would say; the renderer itself moves the plant
    s.advance(EVENT - 60)                                # the video starts one minute before the event
    s.alarms()
    return s


def facts(sid):
    """The story without pictures: what the narration may say."""
    s = session(sid)
    f = F(s)

    def now(key):
        s.alarms()
        f.at[key] = dict(row=dict(s.p.rows[-1]), active=sum(a["active"] for a in s.alarm_list), alarms=[dict(a) for a in s.alarm_list], events=s.events(),
                         scene={i["tag"]: i for i in (s.spec.scene(s, s.p.rows[-1]) or {"items": []})["items"]})
    now("start")
    for key, gestures, t_end in STORIES[sid][0]:
        for g in gestures:
            if g[0] == "cmd" and g[1]["cmd"] != "debrief":
                if g[1]["cmd"] == "replay":
                    f.first = s.table()                  # the attempt with no action
                msg = s.command(g[1])
                if msg.startswith("Refused"):
                    raise ValueError(f"{sid} {key}: {msg}")
        if t_end is not None:
            s.advance(round(EVENT + t_end * 60 - s.p.t))
        now(key)
    f.df, f.idle = s.table(), s.no_action()
    return f


def voice(text):
    """What the voice reads: units and signs in words."""
    text = re.sub(r"(?<![\w\d])-(\d)", r"minus \1", text)
    return spoken(re.sub(r"\bkV\b", "kilovolts", re.sub(r"\bHz\b", "hertz", text)))


def speak(texts, tmp):
    """Voice clips at SPEED; returns their lengths in seconds."""
    py = KOKORO / "venv" / "Scripts" / "python.exe"
    for file in (py, KOKORO / "kokoro-v1.0.onnx", KOKORO / "voices-v1.0.bin"):
        if not file.exists():
            raise FileNotFoundError(f"Kokoro TTS not found: {file} (set KOKORO_HOME)")
    tmp.mkdir(parents=True, exist_ok=True)
    spec = tmp / "speak.json"
    spec.write_text(json.dumps([{"text": voice(t), "path": str(tmp / f"{k}.wav")} for k, t in texts.items()]), encoding="utf-8")
    subprocess.run([str(py), str(Path(__file__).with_name("kokoro_tts.py")), str(spec), str(KOKORO / "kokoro-v1.0.onnx"),
                    str(KOKORO / "voices-v1.0.bin"), VOICE, str(SPEED)], check=True)
    durs = {}
    for k in texts:
        with wave.open(str(tmp / f"{k}.wav")) as w:
            durs[k] = w.getnframes() / w.getframerate()
    return durs


# ---------------------------------------------------------------------- pictures
class Camera:
    """Photographs the page and keeps what is drawn on top: pointer, click ring, box, zoom, caption."""

    def __init__(self, url, tmp):
        self.url, self.tmp, self.n_shot = url, tmp, 0
        self.exe = next((e for e in EDGE if e.is_file()), None)
        if self.exe is None:
            raise SystemExit("Microsoft Edge was not found (set EDGE to msedge.exe).")
        self.base = [str(self.exe), "--headless=new", "--disable-gpu", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",      # WebGL in software, for the 3D picture
                     "--hide-scrollbars", "--force-device-scale-factor=1",
                     f"--window-size={SHOT[0]},{SHOT[1]}", "--virtual-time-budget=3000", f"--user-data-dir={tmp / 'edge'}"]
        self.read_rects()
        self.fields = {}                                 # what the operator has typed
        self.xy, self.zoom, self.box, self.ring, self.img = (880.0, 480.0), 0.0, None, None, None
        self.focus = (SHOT[0], 0.0)                      # centre of the zoom, page pixels
        self.frames, self.cache = [], (None, None)

    def read_rects(self):
        dom = subprocess.run([*self.base, "--dump-dom", self.url + "?layout=video&rects=1"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        self.rects = json.loads(re.search(r'id="rects">(.*?)</script>', dom).group(1))

    def centre(self, name):
        x0, y0, x1, y1 = self.rects[name]
        return ((x0 + x1) / 2, (y0 + y1) / 2) if name[:2] in ("i_", "b_") or re.match(r"t\d_", name) or name in ("replay", "debrief") else (x0 + 0.62 * (x1 - x0), y0 + 0.55 * (y1 - y0))

    def shoot(self):
        from PIL import Image
        q = "".join(f"&{k}={v}" for k, v in self.fields.items())
        png = self.tmp / "shot.png"
        subprocess.run([*self.base, f"--screenshot={png}", self.url + "?layout=video" + q], check=True, capture_output=True, timeout=120)
        im = Image.open(png).convert("RGB")
        self.img, self.n_shot = im if im.size == SHOT else im.resize(SHOT), self.n_shot + 1

    def card(self, folder):
        from PIL import Image
        im, pic = Image.new("RGB", SHOT, "#ffffff"), Image.open(folder / "debrief.png").convert("RGB")
        k = min((SHOT[0] - 160) / pic.width, (SHOT[1] - 130) / pic.height)
        pic = pic.resize((int(pic.width * k), int(pic.height * k)), Image.LANCZOS)
        im.paste(pic, ((SHOT[0] - pic.width) // 2, 14))
        self.img, self.n_shot, self.xy = im, self.n_shot + 1, (SHOT[0] - 60.0, 60.0)

    def frame(self, text):
        """One video frame of the present state, as bytes."""
        from PIL import Image, ImageDraw, ImageFont
        key = (self.n_shot, self.xy, self.zoom, self.focus, self.box, self.ring, text)
        if key == self.cache[0]:
            return self.cache[1]
        im = self.img.copy()
        d = ImageDraw.Draw(im)
        if self.box:
            x0, y0, x1, y1 = self.rects[self.box]
            d.rounded_rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], radius=10, outline=ACCENT, width=4)
        x, y = self.xy
        if self.ring is not None:                        # 0..1 through the click
            r = 10 + 26 * self.ring
            d.ellipse([x - r, y - r, x + r, y + r], outline=ACCENT, width=5)
        k = 1.5                                          # pointer, larger than life so it can be followed
        d.polygon([(x + k * a, y + k * b) for a, b in ((0, 0), (0, 17), (4.5, 13), (7.5, 20), (10, 19), (7, 12), (12.5, 12))], fill="#ffffff", outline="#191919")
        z = 1 + (ZOOM - 1) * self.zoom
        if z > 1:
            w, h = SHOT[0] / z, SHOT[1] / z
            x0, y0 = min(max(self.focus[0] - w / 2, 0), SHOT[0] - w), min(max(self.focus[1] - h / 2, 0), SHOT[1] - h)
            im = im.crop((int(x0), int(y0), int(x0 + w), int(y0 + h)))
        im = im.resize((W, H), Image.BILINEAR if z == 1 else Image.LANCZOS)
        d, font = ImageDraw.Draw(im), ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 30)
        lines, cur = [], ""
        for wd in text.split():
            if d.textlength(cur + " " + wd, font=font) > W - 150:
                lines.append(cur)
                cur = wd
            else:
                cur = (cur + " " + wd).strip()
        lines.append(cur)
        h = 40 * len(lines) + 22
        d.rectangle([40, H - h - 14, W - 40, H - 14], fill="#ffffff", outline="#c2c2c2", width=2)
        for i, ln in enumerate(lines):
            d.text((66, H - h - 6 + 40 * i), ln, font=font, fill="#191919")
        self.cache = (key, im.tobytes())
        return self.cache[1]

    def roll(self, seconds, text, pipe):
        n = max(1, round(seconds * FPS))
        for _ in range(n):
            pipe.write(self.frame(text))
        return n

    def glide(self, attr, target, seconds, text, pipe):
        """Move the pointer or the zoom smoothly."""
        start, n = getattr(self, attr), max(2, round(seconds * FPS))
        for i in range(1, n + 1):
            e = i / n
            e = e * e * (3 - 2 * e)
            setattr(self, attr, tuple(a + (b - a) * e for a, b in zip(start, target, strict=True)) if isinstance(start, tuple) else start + (target - start) * e)
            pipe.write(self.frame(text))
        return n


def make(sid, dry_run=False):
    beats, tell = STORIES[sid]
    name, text = f"live_{sid}", tell(facts(sid))
    if set(text) != {b[0] for b in beats}:
        raise ValueError(f"{sid}: beats and narration differ: {set(text) ^ {b[0] for b in beats}}")
    OUT.mkdir(parents=True, exist_ok=True)
    if dry_run:
        t = 0.0
        print(f"===== {sid}")
        for key, _g, t_end in beats:
            print(f"{t:6.1f} s  {key}" + (f", plant to T{t_end:+.1f} min" if t_end is not None else "") + f"\n          caption: {text[key]}\n          voice:   {voice(text[key])}")
            t += silent_seconds(text[key]) / SPEED + GAP
        return
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg was not found on PATH.")
    tmp = OUT / f"_tmp_{name}"
    shutil.rmtree(tmp, ignore_errors=True)
    durs = speak(text, tmp)

    s = session(sid)
    srv = live.serve(s, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    silent, n, clips = tmp / "silent.mp4", 0, []
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    try:
        cam = Camera(f"http://127.0.0.1:{srv.server_address[1]}/", tmp)
        cam.shoot()
        for key, gestures, t_end in beats:
            cap, n0 = text[key], n
            clips.append((key, n / FPS + 0.3))
            for g in gestures:
                if g[0] == "move":
                    n += cam.glide("xy", cam.centre(g[1]), 1.1, cap, ff.stdin)
                elif g[0] == "zoom":
                    if g[1]:
                        x0, y0, x1, y1 = cam.rects[g[1]]
                        w, h = SHOT[0] / ZOOM / 2, SHOT[1] / ZOOM / 2
                        to = (min(max((x0 + x1) / 2, w), SHOT[0] - w), min(max((y0 + y1) / 2, h), SHOT[1] - h))
                        if cam.zoom == 1.0 and to != cam.focus:
                            n += cam.glide("focus", to, 1.2, cap, ff.stdin)          # from one control to the next, without zooming out
                        cam.focus = to
                    if cam.zoom != float(bool(g[1])):
                        n += cam.glide("zoom", float(bool(g[1])), 1.2, cap, ff.stdin)
                elif g[0] == "rects":
                    cam.read_rects()
                elif g[0] == "hold":
                    n += cam.roll(g[1], cap, ff.stdin)
                elif g[0] == "box":
                    cam.box = g[1]
                elif g[0] == "click":
                    for i in range(8):
                        cam.ring = i / 7
                        n += cam.roll(1 / FPS, cap, ff.stdin)
                    cam.ring = None
                elif g[0] == "type":
                    for i in range(1, len(g[2]) + 1):
                        cam.fields[g[1]] = g[2][:i]
                        cam.shoot()
                        n += cam.roll(0.6, cap, ff.stdin)
                elif g[0] == "cmd":
                    msg = s.command(g[1])
                    assert not msg.startswith("Refused"), msg
                    s.alarms()
                    cam.shoot()
                elif g[0] == "card":
                    cam.card(live.OUT / f"live_{sid}_{s.stamp}")
            left = durs[key] + GAP - (n - n0) / FPS         # the line is still being spoken: the plant moves meanwhile, or the picture holds
            if t_end is None:
                n += cam.roll(max(left, 0.5), cap, ff.stdin)
            else:
                s.running, s.msg = True, "Running." if s.msg.endswith("Press Run.") else s.msg
                t_start, t_stop = s.p.t, EVENT + t_end * 60
                secs = max(2, round(max(left, 2.0)), round((t_stop - t_start) / 60 / PLANT_MIN_PER_S))
                for k in range(secs):                    # one photograph per second of video
                    s.advance(round(t_start + (t_stop - t_start) * (k + 1) / secs) - s.p.t)
                    s.alarms()
                    cam.shoot()
                    n += cam.roll(1.0, cap, ff.stdin)
            print(f"{key}: to {n / FPS:.0f} s, plant at {s.clock()}", flush=True)
    finally:
        ff.stdin.close()
        ff.wait()
        srv.shutdown()
    total, out = n / FPS, OUT / f"{name}.mp4"
    args, fc = ["ffmpeg", "-v", "error", "-y", "-i", str(silent)], []
    for i, (key, st) in enumerate(clips, start=1):
        args += ["-i", str(tmp / f"{key}.wav")]
        ms = int(round(st * 1000))
        fc.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono,adelay={ms}|{ms}[a{i}]")
    fc.append("".join(f"[a{i}]" for i in range(1, len(clips) + 1)) + f"amix=inputs={len(clips)}:normalize=0:duration=longest[aout]")
    subprocess.run(args + ["-filter_complex", ";".join(fc), "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                           "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)], check=True)
    (OUT / f"{name}.srt").write_text("".join(f"{i + 1}\n{srt_time(st)} --> {srt_time(st + durs[k])}\n{text[k]}\n\n" for i, (k, st) in enumerate(clips)), encoding="utf-8")
    (OUT / f"{name}_narration.txt").write_text(f"Narration of {name}.mp4 (voice: Kokoro {VOICE}, speed {SPEED}). The page of pf/exercise_live.py, plant model only.\n\n"
                                               + "".join(f"{st:7.1f} s  {text[k]}\n" for k, st in clips), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(live.OUT / f"live_{sid}_{s.stamp}", ignore_errors=True)       # the debrief of the video's own session
    print(f"wrote {out.relative_to(ROOT)} ({total:.0f} s)", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scenario", nargs="*", default=list(STORIES), help="SCN-101 ... SCN-106; default: all")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if set(a.scenario) - set(STORIES):
        ap.error(f"scenarios: {', '.join(STORIES)}")
    if len(a.scenario) == 1:
        make(a.scenario[0], a.dry_run)
        sys.exit(0)

    def child(sid):                                      # its output is printed in one piece when it ends
        p = subprocess.run([sys.executable, __file__, sid, *(["--dry-run"] if a.dry_run else [])], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        print(f"===== {sid}: {'ok' if p.returncode == 0 else 'FAILED'}\n{p.stdout}{p.stderr if p.returncode else ''}", flush=True)
        return p.returncode
    with ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) // 2)) as ex:
        sys.exit(1 if any(list(ex.map(child, a.scenario))) else 0)
