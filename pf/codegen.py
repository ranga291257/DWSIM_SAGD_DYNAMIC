"""Compile CasADi functions to C, once, and load the compiled library in their place.

The model's equations are unchanged: CasADi writes the same expression graph out as C source, gcc compiles it, and
`casadi.external` calls the machine code instead of the CasADi interpreter. Results agree to round-off.

Cache: build/casadi/<name>_<hash>.dll. The hash is taken over the serialised function (structure and every constant), so
any change to the model or a parameter compiles a fresh library; a stale one is never used. Parallel processes may compile
the same function at once: each writes its own temporary file and the first to finish is kept.

Switches: SAGD_CODEGEN=0 keeps the interpreter (also the fallback when gcc is not found or compiling fails);
SAGD_CC names the compiler (default: gcc on PATH, then C:/msys64/mingw64/bin/gcc.exe).
"""
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import casadi as ca

try:
    from pf import config
except ImportError:                                                            # run from inside pf/
    import config

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "build" / "casadi"
LIB_EXT = ".dll" if sys.platform == "win32" else ".so"
CFLAGS = ["-O2", "-shared", "-fPIC", "-static-libgcc"]
STATUS = {}                                   # function name -> "compiled", "cached", "interpreted (reason)"


def compiler():
    cc = config.CC or shutil.which("gcc")
    if not cc and Path(config.MSYS2_GCC).exists():
        cc = config.MSYS2_GCC
    return cc


def enabled():
    return os.environ.get("SAGD_CODEGEN", "1") != "0"


def compiled(f):
    """Return a compiled equivalent of CasADi Function f, or f itself if compiling is switched off or fails."""
    name = f.name()
    if not enabled():
        STATUS[name] = "interpreted (SAGD_CODEGEN=0)"
        return f
    cc = compiler()
    if not cc:
        STATUS[name] = "interpreted (no C compiler)"
        return f
    key = hashlib.sha1(f.serialize().encode()).hexdigest()[:12]
    lib = CACHE / f"{name}_{key}{LIB_EXT}"
    try:
        if lib.exists():
            STATUS[name] = "cached"
        else:
            CACHE.mkdir(parents=True, exist_ok=True)
            tag = f"{name}_{key}_{os.getpid()}"
            cg = ca.CodeGenerator(f"{tag}.c", {"with_header": False})
            cg.add(f)
            cg.generate(str(CACHE) + os.sep)
            src, tmp = CACHE / f"{tag}.c", CACHE / f"{tag}{LIB_EXT}"
            t0 = time.time()
            subprocess.run([cc, *CFLAGS, "-o", str(tmp), str(src)], check=True, capture_output=True, text=True)
            try:
                os.replace(tmp, lib)                     # another process may have finished first and holds it open
            except OSError:
                tmp.unlink(missing_ok=True)
            src.unlink(missing_ok=True)
            STATUS[name] = f"compiled ({time.time() - t0:.0f} s)"
        return ca.external(name, str(lib))
    except (subprocess.CalledProcessError, OSError, RuntimeError) as e:
        msg = getattr(e, "stderr", "") or str(e)
        STATUS[name] = f"interpreted (compile failed: {msg.strip().splitlines()[-1][:100] if msg.strip() else type(e).__name__})"
        return f
