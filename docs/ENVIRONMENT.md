# Environment

What a rebuild needs (audit R3, R4). Versions are those of the machine the golden hashes were made on (11 Dec 2026).

| Item | Version | Needed for |
|---|---|---|
| Windows 11 | 10.0.26300 | Everything (paths, DWSIM, keep-awake script) |
| Python | 3.14.2 | Everything; packages in `requirements.txt` (`python -m pip install -r requirements.txt`) |
| gcc (MSYS2 mingw64) | 14.2.0 | Compiling the CasADi steam model (`pf/codegen.py`); without it the model runs interpreted, slower |
| DWSIM | 10.3, through dwsim-mcp, on .NET 10 | Only the steady-state DWSIM runs (`pf/dwsim_boot.py`, `rt.json`) |
| Microsoft Excel | any current | Saving the master once after `tools/update_master.py`, so formula cells have stored values |

## Machine paths

All in `pf/config.py`. Set the environment variable to move one; the default is this machine's layout.

| Variable | Default | What |
|---|---|---|
| `BS_SAGD_SOURCE` | `D:\mfactor\IntelX-onboarding\BS_SAGD_WIN11` | Source project, read only (Phase 0 baseline) |
| `BS_SAGD_SCRIPTED` | `D:\data\BS_SAGD_WIN11\databricks` | Delivered scripted historian, read only (Phase 7) |
| `DWSIM_MCP_DIR` | `D:\Packages\dwsim-mcp` | DWSIM binaries |
| `SAGD_CC` | gcc on PATH | C compiler |
| `SAGD_MSYS2_GCC` | `C:/msys64/mingw64/bin/gcc.exe` | Fallback C compiler |

## Install

    python -m pip install -r requirements.txt
    python -m pip install -e . --no-build-isolation      # pf, models, tools importable from any folder (pyproject.toml)

## Check a rebuild

    python tools/regenerate_all.py
    sha256sum -c out/golden.sha256        # all 12 must say OK
    python -m pytest                      # unit tests (tests/test_alarms.py) and every gate (tests/test_gates.py)
