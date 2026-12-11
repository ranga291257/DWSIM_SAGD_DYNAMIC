"""Known findings: gate failures already explained in out/decision_log.md.

This is the only list. Every gate that compares scenario alarms with the
workbook reads it, so a failure counts as "known" only when its scenario and
alarm are listed here. Each entry is copied from the decision log row of the
same id; change both together.

  missed  expected alarms that do not occur, by the finding
  extra   alarms that occur but are not expected (documented, not gated)

Run: python pf/known_findings.py   (checks every id exists in the decision log)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FINDINGS = {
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
}


def explain(scenario, missed):
    """Split the missed alarms of one scenario run into (finding ids that explain some, unexplained alarms)."""
    ids, rest = [], []
    for a in missed:
        fid = next((f for f, v in FINDINGS.items() if v["scenario"] == scenario and a in v["missed"]), None)
        if fid is None:
            rest.append(a)
        elif fid not in ids:
            ids.append(fid)
    return ids, rest


def for_scenario(scenario):
    """Finding ids recorded for a scenario."""
    return [f for f, v in FINDINGS.items() if v["scenario"] == scenario]


def main():
    log = (ROOT / "out" / "decision_log.md").read_text(encoding="utf-8")
    bad = [f for f in FINDINGS if not re.search(rf"^\| {re.escape(f)} \|", log, re.M)]
    for f, v in FINDINGS.items():
        print(f"{f:5} {v['scenario']}  missed {', '.join(v['missed'])}" + (f"; extra {', '.join(v['extra'])}" if v["extra"] else ""))
    print(f"{len(FINDINGS)} known findings; " + (f"not in the decision log: {bad}" if bad else "all in out/decision_log.md"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
