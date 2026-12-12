"""Demo video of one scenario: the physics model against the scripted historian (BS_SAGD_WIN11), same placement.

  python tools/make_video.py [PL-002]        writes out/video/<placement>_<scenario>.mp4 (1280 x 720, 20 fps, ffmpeg)

Cards: title, how the physics run is made, animated trends with alarms and operator actions as they happen, summary.
Every number on the cards is read from the historians, events and reports (nothing typed in).
"""
import subprocess
import sys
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
ANIM_S = 42.0
C_SCR, C_COMP, BG, INK = "#4472c4", "#e8710a", "#ffffff", "#1a1a1a"
LOOPS = {"SCN-101": ["BS-5388", "PIC-5601", "FIC-5321", "LIC-5341", "PI-5337", "FI-5602"]}


class Video:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                                   "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(path)],
                                  stdin=subprocess.PIPE)
        self.n = 0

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
    path = OUT / f"{pid}_{sid}.mp4"
    v = Video(path)

    # ---- card 1: title
    f = card(f"{sid}: {scen[1]}",
             ["Blue Star SAGD (fictional facility, synthetic data)",
              "Physics model (DWSIM_SAGD_DYNAMIC) against the scripted historian (BS_SAGD_WIN11)",
              f"  Same placement {pid}, T0 = {T0:%Y-%m-%d %H:%M} MST, first alarm {scen[5]}",
              f"  Orange: physics model     Blue: scripted"],
             "Data: out/historian (computed) and the delivered scripted historian (read only)")
    v.frame(f, int(4.5 * FPS)); plt.close(f)

    # ---- card 2: how the physics run is made
    lines = ["1. Load the stored normal steady state (IC-NORMAL) 2 h before the event",
             "2. Apply only the initiating event: OTSG-3 flame failure, BMS trip",
             "3. The plant answers by physics: 42-unknown steam network (IAPWS-IF97),",
             "  PI controllers, burner management, separators, header line pack",
             "4. Operators act when their alarms fire:"]
    lines += [f"  T{round(r.t) + 0:+d} min   {r['State/Action']}" for _, r in ops.iterrows() if r["Event type"] != "TRIP"]
    f = card("How the physics run is made", lines, "The scripted historian instead moves each tag by a steady-state difference through a dead time and a lag")
    v.frame(f, int(7 * FPS)); plt.close(f)

    # ---- animation
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BG)
    fig.text(0.02, 0.965, f"{sid}: {scen[1]}", fontsize=14, weight="bold", color=INK)
    fig.text(0.02, 0.93, "orange: physics model    blue: scripted    dashed: alarm limits", fontsize=10, color="#555555")
    clock = fig.text(0.985, 0.955, "", fontsize=20, weight="bold", ha="right", color=INK)
    axes, lines_s, lines_c, cursors = [], {}, {}, []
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
        axes.append(ax)
    fig.text(0.70, 0.86, "Expected alarms (first time, min)", fontsize=10.5, weight="bold")
    fig.text(0.70, 0.83, "alarm               scripted   physics", fontsize=8.5, family="monospace", color="#555555")
    al_txt = [fig.text(0.70, 0.80 - 0.032 * i, "", fontsize=8.5, family="monospace") for i in range(len(exp))]
    fig.text(0.70, 0.50, "Operator log (physics run)", fontsize=10.5, weight="bold")
    op_txt = [fig.text(0.70, 0.47 - 0.034 * i, "", fontsize=8.5, family="monospace") for i in range(len(ops))]
    n_fr = int(ANIM_S * FPS)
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
        v.frame(fig)
    v.frame(fig, int(2.5 * FPS))
    plt.close(fig)

    # ---- card 3: summary (numbers from the data)
    n_s = sum(1 for e in exp if e in fs)
    n_c = sum(1 for e in exp if e in fc)
    pmin_s, pmin_c = np.nanmin(gs["PIC-5601"]), np.nanmin(gc["PIC-5601"])
    lv_s, lv_c = np.nanmax(gs["LIC-5341"]), np.nanmax(gc["LIC-5341"])
    lv_c_min = np.nanmin(gc["LIC-5341"][int(np.nanargmax(gc["LIC-5341"])):])
    extra = sorted(k for k in fc if k not in exp and t_a <= fc[k] <= t_b)
    lines = [f"Expected alarms raised: scripted {n_s} of {len(exp)}, physics {n_c} of {len(exp)}",
             f"Header PIC-5601 low point: scripted {pmin_s:,.0f} kPag, physics {pmin_c:,.0f} kPag",
             f"OTSG-3 separator LIC-5341: scripted peak {lv_s:.0f} %; physics fills to {lv_c:.0f} %, then drains to {round(lv_c_min) + 0:d} % at restart",
             f"Alarms the physics adds (not in the workbook list): {len(extra)}"]
    lines += [f"  {', '.join(extra[i:i + 4])}" for i in range(0, len(extra), 4)]
    tt = ROOT / "out" / "theta_tau.csv"
    if tt.exists():
        d = pd.read_csv(tt)
        r = d[(d.scenario == sid) & (d.tag == "PIC-5601")]
        if len(r):
            r = r.iloc[0]
            lines.append(f"Header time constant: workbook {r.wb_tau_s:.0f} s, physics {r.tau_s:.0f} s (change list P-6)")
    f = card("What the physics adds", lines, "Details: out/COMPARISON.md, out/THETA_TAU.md, docs/METHOD_COMPARISON_BS_SAGD_WIN11.md")
    v.frame(f, int(9 * FPS)); plt.close(f)
    v.close()
    print(f"video: {path.relative_to(ROOT)}, {v.n} frames, {v.n / FPS:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
