"""Rebuild every git-ignored output and rerun every check, in dependency order.
Usage: python tools/regenerate_all.py           (about 2-3 minutes)
Writes out/*.csv (scenario series, historian) and refreshes the reports in out/. Exit code 0 only if every step succeeds;
test scripts that report FAIL for a known finding (decision log F-7, F-10, F-13) are listed, not hidden.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEPS = [
    ("steam properties gate", ["pf/test_steam_props.py"]),
    ("steam section gate", ["pf/test_steam_section.py"]),
    ("SCN-101 series", ["pf/run_scn101.py"]),
    ("SCN-102 series", ["pf/run_scn102.py"]),
    ("SCN-103/104 series", ["pf/run_scn103_104.py"]),
    ("SCN-105/106 series", ["pf/run_scn105_106.py"]),
    ("well pair gate", ["pf/test_well_pair.py"]),
    ("oil treating gate", ["pf/test_oil_treating.py"]),
    ("water and utilities gate", ["pf/test_water_utilities.py"]),
    ("hand checks", ["pf/run_handchecks.py"]),
    ("historian export", ["pf/export_historian.py"]),
]


def main():
    results = []
    for name, args in STEPS:
        t0 = time.time()
        p = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True)
        tail = (p.stdout.strip().splitlines() or [""])[-1][:110]
        results.append((name, p.returncode, time.time() - t0, tail))
        print(f"{'ok  ' if p.returncode == 0 else 'FAIL'} {name:28s} {time.time() - t0:6.0f} s  {tail}", flush=True)
        if p.returncode != 0 and p.stderr.strip():
            print("     " + p.stderr.strip().splitlines()[-1][:150])
    bad = [r for r in results if r[1] != 0]
    print(f"\n{len(results) - len(bad)} of {len(results)} steps returned 0")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
