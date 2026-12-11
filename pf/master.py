"""One reader for the master workbook (register/SAGD_DYN_Master.xlsx).

    from pf import master
    wb = master.wb()                              # drop-in for openpyxl.load_workbook(..., read_only=True, data_only=True)
    rows = list(wb["INP_Wells"].iter_rows(values_only=True))
    master.fingerprint()                          # file hash, to stamp a run with the master version it used

Each sheet is read from the file once per process and kept in memory; a changed file (modification time or size)
is picked up automatically. Callers must not modify the returned rows (they are shared tuples).
The master stays an Excel file that people edit; this module only reads it.

Formula cells: openpyxl writes formulas without their calculated values, so a master saved by tools/update_master.py
holds no values in those cells until Excel opens and saves it. Reading such a cell here would give None without any
error. `python pf/master.py --check` lists every formula cell with no stored value; exit code 1 if there are any.
Fix: open the workbook in Excel and save it.

Parameter sheets: INP_Dyn_Steam, _Well, _Oil, _Water and _Plant are written by tools/update_master.py from each
module's PARAMS (the code is the source of truth). `python pf/master.py --sync` compares every sheet with the code
(names, values, units, basis, confidence); exit code 1 on any difference. Fix: python tools/update_master.py.
"""
import hashlib
import importlib
import json
import math
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "register" / "SAGD_DYN_Master.xlsx"

_cache = {}          # (resolved path, mtime_ns, size) -> {sheet name: [row tuples]}


def _key(path):
    p = Path(path).resolve()
    s = p.stat()
    return (str(p), s.st_mtime_ns, s.st_size)


class _Sheet:
    def __init__(self, rows):
        self._rows = rows

    def iter_rows(self, values_only=True, **_):
        if not values_only:
            raise NotImplementedError("master.wb() sheets return values only")
        return iter(self._rows)

    @property
    def max_row(self):
        return len(self._rows)


class _Book:
    def __init__(self, path):
        self._path = Path(path)
        k = _key(path)
        for old in [o for o in _cache if o[0] == k[0] and o != k]:
            del _cache[old]                                  # file changed: drop the stale copy
        self._k = k
        self._sheets = _cache.setdefault(k, {})
        self._names = None

    @property
    def sheetnames(self):
        if self._names is None:
            ro = openpyxl.load_workbook(self._path, read_only=True, data_only=True)
            self._names = list(ro.sheetnames)
            ro.close()
        return self._names

    def __getitem__(self, name):
        if name not in self._sheets:
            ro = openpyxl.load_workbook(self._path, read_only=True, data_only=True)
            try:
                self._sheets[name] = [tuple(r) for r in ro[name].iter_rows(values_only=True)]
            finally:
                ro.close()
        return _Sheet(self._sheets[name])


def wb(path=MASTER):
    return _Book(path)


def rows(sheet, path=MASTER, skip_header=True):
    r = list(wb(path)[sheet].iter_rows(values_only=True))
    return r[1:] if skip_header else r


def fingerprint(path=MASTER):
    """First 12 hex digits of the SHA-256 of the file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def formula_cells_without_value(path=MASTER):
    """[(sheet, cell, formula)] for every formula cell whose calculated value is not stored in the file."""
    f = openpyxl.load_workbook(path, read_only=True, data_only=False)
    v = openpyxl.load_workbook(path, read_only=True, data_only=True)
    bad = []
    for ws in f.worksheets:
        vals = {}
        for row in v[ws.title].iter_rows():
            for c in row:
                if getattr(c, "coordinate", None) and c.value is not None:
                    vals[c.coordinate] = c.value
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("=") and c.coordinate not in vals:
                    bad.append((ws.title, c.coordinate, c.value))
    f.close(); v.close()
    return bad


PARAM_SHEETS = {                                   # sheet -> module whose PARAMS it holds
    "INP_Dyn_Steam": "pf.steam_section",
    "INP_Dyn_Well": "pf.well_pair",
    "INP_Dyn_Oil": "pf.oil_treating",
    "INP_Dyn_Water": "pf.water_utilities",
    "INP_Dyn_Plant": "pf.plant",
}
PARAM_HEADER = ["Parameter", "Value", "Unit", "Basis", "Confidence", "Dyn change"]


def collect_params(modname):
    """A module's PARAMS, after building the objects whose constructors fill it."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    mod = importlib.import_module(modname)
    if modname.endswith("well_pair"):
        mod.WellPair()
    elif modname.endswith("oil_treating"):
        mod.Plant()
    elif modname.endswith("water_utilities"):
        mod.Glycol()
        mod.WacBed()
    elif modname.endswith(".plant"):
        mod.CoupledPlant()
    return mod.PARAMS


def param_cell(value):
    """How a parameter value is stored in its sheet (lists as JSON text)."""
    return json.dumps(value) if isinstance(value, (list, tuple)) else value


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=0.0)
    return (a if a is not None else "") == (b if b is not None else "")


def param_differences(path=MASTER):
    """[(sheet, text)] for every place where a parameter sheet and the code disagree."""
    book, out = wb(path), []
    for sheet, modname in PARAM_SHEETS.items():
        code = collect_params(modname)
        if sheet not in book.sheetnames:
            out.append((sheet, f"sheet missing ({len(code)} parameters in {modname})"))
            continue
        rows = list(book[sheet].iter_rows(values_only=True))
        if list(rows[0][:6]) != PARAM_HEADER:
            out.append((sheet, f"header {rows[0][:6]} is not {PARAM_HEADER}"))
            continue
        sh = {r[0]: r for r in rows[1:] if r and r[0] is not None}
        for k in [k for k in code if k not in sh]:
            out.append((sheet, f"{k}: in the code, not in the sheet"))
        for k in [k for k in sh if k not in code]:
            out.append((sheet, f"{k}: in the sheet, not in the code"))
        for k, v in code.items():
            if k not in sh:
                continue
            r = sh[k]
            for field, want, got in (("value", param_cell(v["value"]), r[1]), ("unit", v["unit"], r[2]),
                                     ("basis", v["basis"], r[3]), ("confidence", v["confidence"], r[4])):
                if not _same(want, got):
                    out.append((sheet, f"{k} {field}: code {want!r}, sheet {got!r}"))
    return out


def sync_main():
    diff = param_differences()
    n = {s: len(collect_params(m)) for s, m in PARAM_SHEETS.items()}
    if not diff:
        print(f"master {fingerprint()}: parameter sheets match the code ({', '.join(f'{s} {k}' for s, k in n.items())})")
        return 0
    print(f"master {fingerprint()}: {len(diff)} difference(s) between parameter sheets and code:")
    for s, t in diff[:40]:
        print(f"  {s}: {t}")
    print("Fix: python tools/update_master.py (writes the sheets from the code), then open the master in Excel and save it.")
    return 1


def main():
    bad = formula_cells_without_value()
    if not bad:
        print(f"master {fingerprint()}: every formula cell has a stored value")
        return 0
    by = {}
    for s, c, _ in bad:
        by.setdefault(s, []).append(c)
    print(f"master {fingerprint()}: {len(bad)} formula cell(s) have no stored value (Python would read None):")
    for s, cs in by.items():
        print(f"  {s}: {', '.join(cs[:8])}{' ...' if len(cs) > 8 else ''}")
    print("Fix: open register/SAGD_DYN_Master.xlsx in Excel and save it (Ctrl+S), then rerun this check.")
    return 1


if __name__ == "__main__":
    sys.exit(main() if "--check" in sys.argv else sync_main() if "--sync" in sys.argv else (print(__doc__) or 0))
