"""Normal steady state (initial condition IC-NORMAL): stored once, loaded before every scenario (decision D-53).

  python pf/ic_normal.py        builds the coupled plant at the DWSIM design point (D-46), settles it 24 h with no
                                drift and design ambient (the model's own steady state is within 0.5 % of the design
                                point; blowdown, LP flash and makeup move most), stores that state in
                                out/work/ic_normal.pkl, then holds the stored state 6 h and checks every recorded signal
                                stays flat; writes out/ic_normal.md. Exit 1 if the hold is not flat.

load(p, ic) puts the stored state into a running plant. Kept from the running plant: the clock, the ambient
function and the field-rate drift function (boundary conditions, not plant state), the recorder, the WAC beds (SCN-105
sets them itself), the field random generator and whether the field's own random walk is on (D-72: a load used to
switch it off). Everything else (inventories, controller integrals, OTSG and well states, the value of the random
walk, lags and delay buffers) returns to normal.

settle_weather(p) then settles the glycol loop at the weather of that moment (decision D-68). The stored state belongs to
the design ambient (0 C, fans at 50 %); on a -30 C day those fans overcool the glycol by up to 5 C for about an hour. Only
the glycol loop sees the ambient and nothing depends on the glycol loop, so settling it alone equals settling the plant.
"""
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
from pf.plant import CoupledPlant  # noqa: E402

IC_FILE = ROOT / "out" / "work" / "ic_normal.pkl"
REPORT = ROOT / "out" / "ic_normal.md"
SETTLE_S = 24 * 3600.0
HOLD_S = 6 * 3600.0
FLAT_REL = 0.001                     # 0.1 % of the design value (or of 1 unit for signals near zero)


def snapshot(p):
    """Pickled plant state without the static steam equation model (it holds local functions)."""
    m, p.steam.m = p.steam.m, None
    try:
        return pickle.dumps(p, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        p.steam.m = m


def load(p, ic):
    q = pickle.loads(ic)
    keep = dict(t=p.t, ambient=p.ambient, rows=p.rows, drift=getattr(p, "drift", None))
    drift_on = p.field.drift_on                                               # the stored state was made with no drift
    extra = {k: v for k, v in p.__dict__.items() if k not in q.__dict__}      # e.g. p.wac, added by the run
    rng, m = p.field.rng, p.steam.m
    p.__dict__.clear()
    p.__dict__.update(q.__dict__)
    p.__dict__.update(keep)
    p.__dict__.update(extra)
    p.steam.m, p.field.rng = m, rng
    p.field.drift_on = drift_on
    p.steam.t = p.t                  # one clock: the stored steam section carried its own 24 h settling time


def settle_weather(p, tol=1e-6, max_s=48 * 3600):
    """Settle the glycol loop at the ambient of this moment, plant clock stopped. Returns the seconds needed."""
    if p.ambient is None:
        return 0
    g = p.glycol
    t, g.Tamb = g.t, p.ambient(p.t)
    for n in range(1, max_s + 1):
        before = (g.Ts, g.Tr, g.I, g.phi)
        g.step(1.0)
        if max(abs(a - b) for a, b in zip(before, (g.Ts, g.Tr, g.I, g.phi), strict=True)) < tol:
            break
    else:
        raise RuntimeError(f"glycol loop not steady after {max_s} s at {g.Tamb:.1f} C")
    g.t = t
    return n


def main():
    p = CoupledPlant(ambient=None, drift=False)
    p.record(); design = p.rows.pop()
    p.run(SETTLE_S, every=SETTLE_S)
    p.rows.clear()
    p.t = 0.0
    ic = snapshot(p)
    h = CoupledPlant(ambient=None, drift=False)
    load(h, ic)
    h.run(HOLD_S, every=600.0)
    first, last = h.rows[0], h.rows[-1]
    worst = []
    for k, v0 in first.items():
        if k == "t_s" or not isinstance(v0, (int, float)):
            continue
        dev = max(abs(r[k] - v0) for r in h.rows) / max(abs(v0), 1.0)
        worst.append((dev, k, v0, last[k], design.get(k, float("nan"))))
    worst.sort(reverse=True)
    bad = [w for w in worst if w[0] > FLAT_REL]
    IC_FILE.parent.mkdir(parents=True, exist_ok=True)
    IC_FILE.write_bytes(ic)
    lines = ["# IC-NORMAL: stored normal steady state", "",
             f"Coupled plant started at the DWSIM design point (D-46) and settled {SETTLE_S/3600:.0f} h with no drift and "
             f"design ambient; that state is stored (`out/work/ic_normal.pkl`) and loaded before every scenario. The stored "
             f"state was then held {HOLD_S/3600:.0f} h: {len(worst)} recorded signals, flat means every value within "
             f"{FLAT_REL*100:.1f} % of its stored value (of 1 unit for signals near zero).", "",
             f"**{'PASS' if not bad else 'FAIL'}**: {len(bad)} signals move more than {FLAT_REL*100:.1f} %.", "",
             "| Signal | DWSIM design | Stored steady state | After 6 h hold | Largest move in hold, % |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {vd:.6g} | {v0:.6g} | {v1:.6g} | {d*100:.4f} |" for d, k, v0, v1, vd in worst[:10]]
    shift = sorted(((abs(v0 - vd) / max(abs(vd), 1.0), k, vd, v0) for d, k, v0, v1, vd in worst if vd == vd), reverse=True)
    lines += ["", "Largest differences between the DWSIM design point and the stored steady state:", "",
              "| Signal | DWSIM design | Stored | Difference, % |", "|---|---|---|---|"]
    lines += [f"| {k} | {vd:.6g} | {v0:.6g} | {s*100:.3f} |" for s, k, vd, v0 in shift[:10]]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"IC-NORMAL: {len(worst)} signals, largest move {worst[0][0]*100:.4f} % ({worst[0][1]}); "
          f"{'PASS' if not bad else 'FAIL'}; saved {IC_FILE.relative_to(ROOT)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
