"""Rebuild every git-ignored output and rerun every check, in dependency order.
Usage: python tools/regenerate_all.py [--serial] [--historian] [--scene3d] [--snapshot TAG]
       (about 2 minutes; --historian adds Phase 7: the 120-day run, historian build, gate and comparison, about 8 minutes)
       --scene3d adds the 3D model of the operator page (tools/build_scene3d.py, needs Blender; a few seconds)
       --snapshot TAG copies the reports (REPORTS) to evidence/TAG/ after the rebuild, with SNAPSHOT.md (commit, date,
       step results). The reports in out/ are not tracked (audit C2: every rebuild changes their timings); the
       evidence of a phase or audit step is its snapshot folder, committed with the tag.
Writes out/*.csv (scenario series, historian) and refreshes the reports in out/. Exit code 0 only if every step succeeds.
A gate exits 0 when it passes or when every failure is a known finding in pf/known_findings.py (decision log F-7, F-10,
F-13): its report then says "PASS with known findings" and lists each one as FAIL (known). Any other failure exits 1.

Stage 1 steps are independent of each other and run at the same time, one process per step (Phase 6 itself spreads its
six runs over a process pool). Stage 2 reads the scenario CSVs written in stage 1.
Each child is held to one BLAS/OpenMP thread so the processes do not compete for cores.
"""
import os
import shutil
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
        ("source change list", ["tools/change_list.py"]),
        ("master formulas stored", ["pf/master.py", "--check"]),
        ("master parameters match code", ["pf/master.py", "--sync"]),
        ("known findings in decision log", ["pf/known_findings.py"]),
    ],
]
HISTORIAN = [                                  # Phase 7, with --historian: about 8 min (120-day run in nine parallel pieces, 5 s step on quiet days, D-70, D-71)
    [("120-day historian run", ["pf/run_historian.py"])],
    [("historian build", ["pf/build_historian.py"])],
    [("Phase 7 gate", ["pf/test_phase7.py"]), ("scripted against computed", ["pf/compare_scripted.py"])],
]
REPORTS = ["out/HANDCHECK.md", "out/HANDCHECK.xlsx", "out/SOURCE_CHANGE_LIST.md", "out/SOURCE_CHANGE_LIST.xlsx",
           "out/COMPARISON.md", "out/ic_normal.md", "out/comparison/*.png", "out/test_*.md",
           "out/SENSITIVITY.md", "out/sensitivity_*.png", "out/THETA_TAU.md"]
ENV = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")


def run_step(step):
    name, args = step
    t0 = time.time()
    p = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True, env=ENV)
    tail = (p.stdout.strip().splitlines() or [""])[-1][:110]
    err = p.stderr.strip().splitlines()[-1][:150] if p.returncode != 0 and p.stderr.strip() else ""
    print(f"{'ok  ' if p.returncode == 0 else 'FAIL'} {name:28s} {time.time() - t0:6.0f} s  {tail}" + (f"\n     {err}" if err else ""), flush=True)
    return name, p.returncode


def snapshot(tag, results):
    dest = ROOT / "evidence" / tag
    dest.mkdir(parents=True, exist_ok=True)
    files = sorted(f for pat in REPORTS for f in ROOT.glob(pat))
    for f in files:
        rel = f.relative_to(ROOT / "out")
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest / rel)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    lines = [f"# Evidence snapshot {tag}", "", f"Copied {time.strftime('%Y-%m-%d %H:%M')} after a rebuild on commit {commit} "
             f"(plus uncommitted changes, if any). {len(files)} reports from out/.", "", "| Step | Exit code |", "|---|---|"]
    lines += [f"| {n} | {c} |" for n, c in results]
    (dest / "SNAPSHOT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"snapshot: {len(files)} reports -> {dest.relative_to(ROOT)}")


SCENE3D = [[("3D model for the operator page", ["tools/build_scene3d.py"])]]      # with --scene3d: needs Blender; skipped with a message without it


def main(serial=False, historian=False, tag=None, scene3d=False):
    t0 = time.time()
    workers = 1 if serial else max(1, (os.cpu_count() or 2) // 2)       # physical cores; Phase 6 adds its own pool
    results = []
    for stage in STAGES + (HISTORIAN if historian else []) + (SCENE3D if scene3d else []):
        with ThreadPoolExecutor(max_workers=workers) as ex:
            results += list(ex.map(run_step, stage))
    bad = [r for r in results if r[1] != 0]
    print(f"\n{len(results) - len(bad)} of {len(results)} steps returned 0 ({time.time() - t0:.0f} s wall, {'serial' if serial else f'{workers} workers'})")
    if tag:
        snapshot(tag, results)
    return 0 if not bad else 1


if __name__ == "__main__":
    tag = sys.argv[sys.argv.index("--snapshot") + 1] if "--snapshot" in sys.argv else None
    sys.exit(main("--serial" in sys.argv, "--historian" in sys.argv, tag, "--scene3d" in sys.argv))
