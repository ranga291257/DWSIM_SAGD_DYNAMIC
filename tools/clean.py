"""List or remove regenerable files (audit C3). Dry run by default: nothing is deleted without --yes.

  python tools/clean.py                 list what would be removed, with sizes
  python tools/clean.py --yes           remove it
  python tools/clean.py --run --yes     also remove the 120-day run (out/work/hist_raw, hist_truth.npz):
                                        about 13 min to redo (python pf/run_historian.py, then pf/build_historian.py)

Always listed: out/work logs, the 2-day trial run (out/work/hist_raw_trial), older compiled CasADi libraries in
build/casadi (the newest per function is kept; pf/codegen.py recompiles on first use), __pycache__ folders.
Never touched: tracked files, the master workbook and its backups, out/work/ic_normal.pkl (the stored steady state).
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "out" / "work"


def size(p):
    return p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def targets(run=False):
    out = [(p, "log") for p in sorted(WORK.glob("*.log"))]
    out += [(p, "trial run") for p in [WORK / "hist_raw_trial"] if p.exists()]
    if run:
        out += [(p, "120-day run") for p in (WORK / "hist_raw", WORK / "hist_truth.npz") if p.exists()]
    newest = {}
    for lib in sorted((ROOT / "build" / "casadi").glob("*_*.*"), key=lambda f: f.stat().st_mtime):
        name = lib.stem.rsplit("_", 1)[0]
        if name in newest:
            out.append((newest[name], f"older compiled {name}"))
        newest[name] = lib
    out += [(p, "__pycache__") for p in sorted(ROOT.rglob("__pycache__")) if ".git" not in p.parts]
    return out


def main(argv):
    yes, run = "--yes" in argv, "--run" in argv
    items = targets(run)
    total = 0
    for p, why in items:
        s = size(p)
        total += s
        print(f"{'remove' if yes else 'would remove'}  {s / 1e6:8.1f} MB  {why:24} {p.relative_to(ROOT)}")
        if yes:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    print(f"{len(items)} items, {total / 1e6:.1f} MB" + ("" if yes else "; dry run, add --yes to remove")
          + ("" if run else "; the 120-day run is kept (add --run to include it)"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
