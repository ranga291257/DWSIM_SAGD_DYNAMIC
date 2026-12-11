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
"""
import hashlib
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
    sys.exit(main() if "--check" in sys.argv else (print(__doc__) or 0))
