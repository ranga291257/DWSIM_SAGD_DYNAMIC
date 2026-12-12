"""Every gate script as a pytest test (audit C7): the test passes when the script exits 0 (PASS, or PASS with known
findings only). The scripts read the scenario series that `python tools/regenerate_all.py` writes, so run that first;
the Phase 7 gate also needs the built historian (`--historian`) and is skipped without it.

    python -m pytest              # unit tests and gates, about 2 minutes
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATES = [
    ("steam properties", ["pf/test_steam_props.py"]),
    ("steam section", ["pf/test_steam_section.py"]),
    ("well pair", ["pf/test_well_pair.py"]),
    ("oil treating", ["pf/test_oil_treating.py"]),
    ("water and utilities", ["pf/test_water_utilities.py"]),
    ("hand checks", ["pf/run_handchecks.py"]),
    ("known findings in decision log", ["pf/known_findings.py"]),
    ("master parameters match code", ["pf/master.py", "--sync"]),
    ("Phase 7 historian", ["pf/test_phase7.py"]),
]


@pytest.mark.parametrize("name,args", GATES, ids=[g[0] for g in GATES])
def test_gate(name, args):
    if args[0] == "pf/test_phase7.py" and not (ROOT / "out" / "historian" / "build.json").exists():
        pytest.skip("no built historian: python tools/regenerate_all.py --historian")
    p = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-5:])
    assert p.returncode == 0, f"{name} gate exit {p.returncode}:\n{tail}"
