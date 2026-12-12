"""Phase 7, step 3: scripted against computed, per scenario placement (plan section 6, Phase 7 item 2).

For the first placement of each scenario, every loop in its expected alarm list (plus the scenario's response tag) is
read from both archives as the delivery reader does (archived PV, linear interpolation on the 5 s grid):
  scripted: the delivered historian (D:\\data\\BS_SAGD_WIN11\\databricks, read only); computed: out/historian.
Reported per loop: extreme value and its time, first alarm time in each, RMS difference in % of span.
Writes out/COMPARISON.md and out/comparison/<placement>.png.
Usage: python pf/compare_scripted.py
"""
import gzip
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf import master  # noqa: E402
from pf.build_historian import MAP, SCRIPTED  # noqa: E402

COMP = ROOT / "out" / "historian"
FIG = ROOT / "out" / "comparison"
C_SCR, C_COMP = "tab:blue", "tab:orange"


def read_window(base, tags, t_a, t_b):
    """Archived PV rows of the given loops between two datetimes (plus the last row before, for interpolation)."""
    want = {f"BS.{t}.PV": t for t in tags}
    out = {t: ([], []) for t in tags}
    d = (t_a - timedelta(hours=8)).date()
    while d <= t_b.date():
        f = base / "historian" / f"{d.isoformat()}.csv.gz"
        if f.exists():
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                fh.readline()
                for ln in fh:
                    tag = ln.rstrip("\n").rsplit(",", 1)[1]
                    if tag in want:
                        p = ln.split(",")
                        out[want[tag]][0].append(datetime.fromisoformat(p[0][:19]))
                        out[want[tag]][1].append(float(p[3]))
        d += timedelta(days=1)
    return out


def on_grid(series, t_a, t_b, dt=5):
    t, v = series
    if not t:
        return None
    s = np.array([(x - t_a).total_seconds() for x in t])
    g = np.arange(0, (t_b - t_a).total_seconds() + 1, dt)
    return np.interp(g, s, np.array(v))


def first_alarms(base, t_a, t_b):
    ev = pd.read_csv(base / "events.csv", dtype=str, keep_default_na=False)
    ev = ev[(ev["Event type"] == "ALARM") & (ev["State/Action"] == "ON")]
    out = {}
    for t, s in zip(ev["Time"], ev["Source"], strict=True):
        tt = datetime.fromisoformat(t[:19])
        if t_a <= tt <= t_b:
            out.setdefault(re.match(r"^(\S+ \S+)", s).group(1), tt)
    return out


def main():
    wb = master.wb()
    scen = {r[0]: r for r in list(wb["INP_Scenarios"].iter_rows(values_only=True))[1:] if r[0]}
    inst = {r[0]: r for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:] if r[0]}
    pts = pd.read_csv(SCRIPTED / "points.csv", dtype=str, keep_default_na=False).set_index("Source tag")
    pl = pd.read_csv(COMP / "answer_key" / "placements.csv", dtype=str)
    FIG.mkdir(parents=True, exist_ok=True)
    L = ["# Scripted against computed historian", "",
         "Scripted: the delivered historian (alarms placed by scripted steps). Computed: this project's physics model "
         "(only the initiating event and the operator actions are applied). Times in minutes from T0 (the placement's anchor). "
         "First placement of each scenario; the copies are compared in the Phase 7 gate (H4).", ""]
    done = set()
    for _, r in pl.iterrows():
        sid, pid = r["Scenario ID"], r["Placement ID"]
        if sid in done:
            continue
        done.add(sid)
        T0 = datetime.fromisoformat(r["T0"][:19])
        t_a, t_b = datetime.fromisoformat(r["Window start"][:19]), datetime.fromisoformat(r["Window end"][:19])
        exp = [s.strip() for s in str(scen[sid][9]).split(";") if s.strip() and s.strip() != "None"]
        loops = list(dict.fromkeys([e.split()[0] for e in exp] + [scen[sid][8]]))
        loops = [t for t in loops if t in MAP and f"BS.{t}.PV" in pts.index]
        sa, ca = read_window(SCRIPTED, loops, t_a, t_b), read_window(COMP, loops, t_a, t_b)
        fs, fc = first_alarms(SCRIPTED, t_a, t_b), first_alarms(COMP, t_a, t_b)
        L += [f"## {pid} {sid}: {scen[sid][1]}", "", f"T0 {T0.isoformat()}, window {(t_a - T0).total_seconds() / 60:+.0f} to "
              f"{(t_b - T0).total_seconds() / 60:+.0f} min. Figure: `out/comparison/{pid}_{sid}.png`", "",
              "| Expected alarm | Scripted first alarm (min) | Computed first alarm (min) |", "|---|---|---|"]
        for e in exp:
            ts = f"{(fs[e] - T0).total_seconds() / 60:+.1f}" if e in fs else "not raised"
            tc = f"{(fc[e] - T0).total_seconds() / 60:+.1f}" if e in fc else "not raised"
            L.append(f"| {e} | {ts} | {tc} |")
        extra = sorted(k for k in fc if k not in exp and k.split()[0] in MAP)
        L += ["", f"Computed alarms not in the expected list: {', '.join(extra) or 'none'}.", "",
              "| Loop | Unit | Normal | Scripted extreme (min) | Computed extreme (min) | RMS difference, % of span |", "|---|---|---|---|---|---|"]
        n = len(loops)
        ncol = 2 if n > 3 else 1
        nrow = int(np.ceil(n / ncol))
        fig, axs = plt.subplots(nrow, ncol, figsize=(6.2 * ncol, 2.3 * nrow), sharex=True, squeeze=False)
        for k, loop in enumerate(loops):
            p = pts.loc[f"BS.{loop}.PV"]
            lo, hi, nm = float(p["Range low"]), float(p["Range high"]), float(p["Normal"])
            span = hi - lo or 1.0
            gs, gc = on_grid(sa[loop], t_a, t_b), on_grid(ca[loop], t_a, t_b)
            tm = (np.arange(len(gs if gs is not None else gc)) * 5 + (t_a - T0).total_seconds()) / 60.0
            low = any(e.startswith(loop + " L") for e in exp)
            ext = np.argmin if low else np.argmax

            def xt(g):
                if g is None:
                    return "n/a"
                i = int(ext(g))
                return f"{g[i]:.4g} ({tm[i]:+.0f})"
            rms = f"{np.sqrt(np.mean((gs - gc) ** 2)) / span * 100:.1f}" if gs is not None and gc is not None else "n/a"
            L.append(f"| {loop} | {p['Unit']} | {nm:g} | {xt(gs)} | {xt(gc)} | {rms} |")
            ax = axs[k // ncol][k % ncol]
            if gs is not None:
                ax.plot(tm, gs, color=C_SCR, lw=1.1, label="scripted")
            if gc is not None:
                ax.plot(tm, gc, color=C_COMP, lw=1.1, label="computed")
            ir = inst.get(loop)
            for kind, c in (("LL", 12), ("L", 13), ("H", 14), ("HH", 15)):
                if ir is not None and ir[c] is not None and lo <= float(ir[c]) <= hi:
                    ax.axhline(float(ir[c]), color="0.55", ls="--", lw=0.7)
                    ax.annotate(kind, (tm[-1], float(ir[c])), fontsize=7, color="0.4", ha="right", va="bottom")
            ax.set_ylabel(f"{loop} ({p['Unit']})", fontsize=8)
            ax.tick_params(labelsize=7)
            ax.grid(alpha=0.25)
            if k == 0:
                ax.legend(fontsize=7, loc="best")
        for k in range(n, nrow * ncol):
            axs[k // ncol][k % ncol].axis("off")
        for c in range(ncol):
            axs[-1][c].set_xlabel("time from T0 (min)", fontsize=8)
        fig.suptitle(f"{pid} {sid}: scripted against computed", fontsize=10)
        fig.tight_layout()
        fig.savefig(FIG / f"{pid}_{sid}.png", dpi=120)
        plt.close(fig)
        L.append("")
    (ROOT / "out" / "COMPARISON.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"comparison: {len(done)} scenarios -> out/COMPARISON.md, out/comparison/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
