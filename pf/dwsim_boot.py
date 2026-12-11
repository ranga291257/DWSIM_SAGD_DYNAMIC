"""Load DWSIM's Automation library into Python (pythonnet + .NET 10) as a property server.

Usage:  from pf.dwsim_boot import open_flowsheet
"""
import os
import sys
from pathlib import Path

from clr_loader import get_coreclr
from pythonnet import set_runtime

ROOT = Path(__file__).resolve().parent.parent
try:
    from pf import config
except ImportError:                                                            # run from inside pf/
    import config
DWSIM_BIN = config.DWSIM_MCP_DIR

set_runtime(get_coreclr(runtime_config=str(ROOT / "rt.json")))
import clr  # noqa: E402  (must come after set_runtime)

sys.path.append(str(DWSIM_BIN))
os.environ["PATH"] = str(DWSIM_BIN) + os.pathsep + os.environ["PATH"]
from System import AppDomain  # noqa: E402
from System.Reflection import Assembly  # noqa: E402


def _resolve(sender, args):
    """Find DWSIM's dependent libraries in its own folder."""
    path = DWSIM_BIN / (args.Name.split(",")[0] + ".dll")
    return Assembly.LoadFrom(str(path)) if path.exists() else None


AppDomain.CurrentDomain.AssemblyResolve += _resolve
clr.AddReference(str(DWSIM_BIN / "DWSIM.Automation.dll"))
from DWSIM.Automation import Automation3  # noqa: E402

_automation = None


def open_flowsheet(path):
    """Open a DWSIM file and return the flowsheet object."""
    global _automation
    if _automation is None:
        _automation = Automation3()
    return _automation.LoadFlowsheet(str(path))
