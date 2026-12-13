"""Known findings: gate failures already explained in out/decision_log.md.

This is the only list. Every gate that compares scenario alarms with the
workbook reads it, so a failure counts as "known" only when its scenario and
alarm are listed here. Each entry is copied from the decision log row of the
same id; change both together.

  missed  expected alarms that do not occur, by the finding
  extra   alarms that occur but are not expected (documented, not gated)
  gate    set only for Phase 7 historian findings (H4, H5); "items" are the alarms (H4) or loops (H5) it explains.
          The Phase 7 gate also proves each one from the data before it counts it as known (pf/test_phase7.py).

Run: python pf/known_findings.py   (checks every id exists in the decision log)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FINDINGS = {
    "F-23": {"scenario": "SCN-101",
             "missed": ["LIC-5702 H"], "extra": [],
             "why": "LIC-5702 at lambda 2 min (DYN-016, owner accepted): the drum peaks at 65 % against 75 %, by design"},
    "F-7": {"scenario": "SCN-102",
            "missed": ["TI-1354 H"], "extra": [],
            "why": "winding peaks 238 C against 250 C (3.8 % of scale); the SIF trips the ESP first"},
    "F-10": {"scenario": "SCN-103",
             "missed": ["LIC-2202A H"], "extra": ["AI-2308A H"],
             "why": "the level controller drains free water and holds the interface (peak 45.7 against 60)"},
    "F-13": {"scenario": "SCN-106",
             "missed": ["TIC-6503 L", "FI-6505 L", "TIC-2402 H", "TIC-3102 H",
                        "TI-2606 H", "TI-3204A H", "TI-3204B H"], "extra": [],
             "why": "flowing aerial cooler banks cannot freeze at -42 C; none of the 7 alarms occur"},
    "F-18": {"scenario": "SCN-103", "gate": "H4", "items": ["AI-2308A H"],
             "why": "both copies start from IC-NORMAL and give identical truth; AI-2308A peaks 0.516 against 0.5 % "
                    "(0.8 % of span), so instrument noise decides the crossing minute"},
    "F-19": {"scenario": None, "gate": "H5",
             "items": ["FIC-4102", "FQI-1820", "FI-9601", "FI-1801", "FI-1802", "FI-1803", "FI-1804"],       # one flow, seven meters (D-69)
             "why": "make-up water follows LIC-4501 (T-4501 3,500 m3, lambda 180 min, INP_Inventory) and, after SCN-101, the "
                    "field's one-day production lag (tau_pad_response 24 h); it is back within 1 % of span within 24 h of "
                    "the window end (4 h after SCN-102 and SCN-103), later than the window covers"},
}


def explain(scenario, missed):
    """Split the missed alarms of one scenario run into (finding ids that explain some, unexplained alarms)."""
    ids, rest = [], []
    for a in missed:
        fid = next((f for f, v in FINDINGS.items() if v["scenario"] == scenario and a in v.get("missed", ())), None)
        if fid is None:
            rest.append(a)
        elif fid not in ids:
            ids.append(fid)
    return ids, rest


def for_scenario(scenario):
    """Alarm findings recorded for a scenario (the scenario gates expect each of them; historian findings excluded)."""
    return [f for f, v in FINDINGS.items() if v["scenario"] == scenario and "gate" not in v]


def for_gate(gate, item, scenario=None):
    """Historian finding id that explains one H4 alarm or H5 loop, or None."""
    return next((f for f, v in FINDINGS.items() if v.get("gate") == gate and item in v["items"]
                 and v["scenario"] in (None, scenario)), None)


def main():
    log = (ROOT / "out" / "decision_log.md").read_text(encoding="utf-8")
    bad = [f for f in FINDINGS if not re.search(rf"^\| {re.escape(f)} \|", log, re.M)]
    for f, v in FINDINGS.items():
        if "gate" in v:
            print(f"{f:5} {v['scenario'] or 'any':7}  {v['gate']} {', '.join(v['items'])}")
        else:
            print(f"{f:5} {v['scenario']}  missed {', '.join(v['missed'])}" + (f"; extra {', '.join(v['extra'])}" if v["extra"] else ""))
    print(f"{len(FINDINGS)} known findings; " + (f"not in the decision log: {bad}" if bad else "all in out/decision_log.md"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
