"""SCN-101: OTSG-3 flame failure. Applies only the initiating event and the operator actions of INP_Scenario_Steps."""
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
from pf.steam_sim import SteamSim

EVENTS = [
    (0, lambda s: s.trip(2)),                      # step 1-2: flame lost, BMS trips H-5301 (index 2 = OTSG-3)
    (6 * 60, lambda s: s.pad_steam(0.88, 10)),     # step 8: operator cuts pad steam to 88 % (ramp 10 min)
    (85 * 60, lambda s: s.cooling_back(2)),        # operator: pass flow from 10 back to 26 t/h before the purge
    (90 * 60, lambda s: s.purge(2)),               # step 9-10: BMS reset, purge
    (100 * 60, lambda s: s.light_off(2, 30)),      # step 11-13: light-off, ramp 30 min
    (130 * 60, lambda s: s.pad_steam_at_load(2, 1.0, 30)),    # step 14: pad steam restored once OTSG-3 is at load (ramp 30 min)
]

def run(t_end=240 * 60, tune=None):
    s = SteamSim(tune=tune)
    s.run(t_end, EVENTS, every=5.0)
    return s

if __name__ == "__main__":
    s = run()
    df = s.table()
    (ROOT / "out").mkdir(exist_ok=True)
    df.to_csv(ROOT / "out" / "scn101_series.csv", index=False)
    print(s.stats)


# loop tag -> recorded column, for the steam-area signals the model produces
def signals():
    sig = {"PIC-5601": "P_hdr_kPag", "PIC-5701": "P_fd_kPag", "LIC-5702": "lvl_fd_pct"}
    for i in range(1, 6):
        sig[f"PI-5{i}37"] = f"P_sep{i}_kPag"
        sig[f"AIC-5{i}20"] = f"quality{i}_pct"
        sig[f"LIC-5{i}41"] = f"lvl_sep{i}_pct"
        sig[f"FIC-5{i}21"] = f"fuel{i}_Sm3h"
        sig[f"AIC-5{i}32"] = f"o2_{i}_pct"
        sig[f"BS-5{i}88"] = f"flame{i}"
    return sig


EXPECTED = ["BS-5388 LL", "PIC-5601 L", "FIC-5321 L", "AIC-5320 L", "AIC-5332 H", "PI-5337 L", "LIC-5341 H", "LIC-5702 H"]


def check(df):
    from pf.alarms import Alarms
    ev = Alarms().evaluate(df, signals())
    got = {}
    for t, tag, kind, _lim, _val, _prio in ev:
        got.setdefault(f"{tag} {kind}", []).append(t)
    missing = [e for e in EXPECTED if e not in got]
    unexpected = [k for k in got if k not in EXPECTED]
    order = sorted(((v[0], k) for k, v in got.items() if k in EXPECTED))
    return dict(events=ev, first=got, missing=missing, unexpected=unexpected, order=order)
