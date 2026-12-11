"""Rebuild every git-ignored output and rerun every check, in dependency order.
Usage: python tools/regenerate_all.py [--serial]   (about 5 minutes in parallel, set by the 3-day coupled SCN-000)
Writes out/*.csv (scenario series, historian) and refreshes the reports in out/. Exit code 0 only if every step succeeds;
test scripts that report FAIL for a known finding (decision log F-7, F-10, F-13) are listed, not hidden.

Stage 1 steps are independent of each other and run at the same time, one process per step (Phase 6 itself spreads its
six runs over a process pool). Stage 2 reads the scenario CSVs written in stage 1.
Each child is held to one BLAS/OpenMP thread so the processes do not compete for cores.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGES = [
    [   # longest first, so it starts at once
        ("Phase 6 coupled plant", ["pf/run_phase6.py", "--days", "3"]),
        ("SCN-102 series", ["pf/run_scn102.py"]),
        ("SCN-103/104 series", ["pf/run_scn103_104.py"]),
        ("SCN-105/106 series", ["pf/run_scn105_106.py"]),
        ("SCN-101 series", ["pf/run_scn101.py"]),
        ("steam section gate", ["pf/test_steam_section.py"]),
        ("steam properties gate", ["pf/test_steam_props.py"]),
        ("well pair gate", ["pf/test_well_pair.py"]),
        ("oil treating gate", ["pf/test_oil_treating.py"]),
        ("water and utilities gate", ["pf/test_water_utilities.py"]),
    ],
    [
        ("hand checks", ["pf/run_handchecks.py"]),
        ("historian export", ["pf/export_historian.py"]),
    ],
]
ENV = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")


def run_step(step):
    name, args = step
    t0 = time.time()
    p = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True, env=ENV)
    tail = (p.stdout.strip().splitlines() or [""])[-1][:110]
    err = p.stderr.strip().splitlines()[-1][:150] if p.returncode != 0 and p.stderr.strip() else ""
    print(f"{'ok  ' if p.returncode == 0 else 'FAIL'} {name:28s} {time.time() - t0:6.0f} s  {tail}" + (f"\n     {err}" if err else ""), flush=True)
    return name, p.returncode


def main(serial=False):
    t0 = time.time()
    workers = 1 if serial else max(1, (os.cpu_count() or 2) // 2)       # physical cores; Phase 6 adds its own pool
    results = []
    for stage in STAGES:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results += list(ex.map(run_step, stage))
    bad = [r for r in results if r[1] != 0]
    print(f"\n{len(results) - len(bad)} of {len(results)} steps returned 0 ({time.time() - t0:.0f} s wall, {'serial' if serial else f'{workers} workers'})")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main("--serial" in sys.argv))
