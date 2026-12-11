"""Export the steam-section SCN-101 series in the source project's normalised historian form:
Time | Asset | Signal | Value | Unit | Quality | Source tag      (long format, one row per sample and signal)

Asset, unit and signal name are read from INP_Instruments / INP_Alarm_Rules. The absolute start time is an
argument: the workbook anchors T0 on the first alarm (BS-5388 LL), which this series reaches at t = 5 s, so
T0 is placed so that the first alarm falls on --t0 (default 2026-01-15T06:00:00Z, an arbitrary label).
Usage: python pf/export_historian.py [--t0 ISO]
"""
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pf.run_scn101 import signals  # noqa: E402

t0 = "2026-01-15T06:00:00+00:00"
if "--t0" in sys.argv:
    t0 = sys.argv[sys.argv.index("--t0") + 1]
base = datetime.fromisoformat(t0)

wb = openpyxl.load_workbook(ROOT / "register" / "SAGD_DYN_Master.xlsx", read_only=True, data_only=True)
inst = {r[0]: r for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:] if r[0]}
sig_name = {r[1]: r[3] for r in list(wb["INP_Alarm_Rules"].iter_rows(values_only=True))[1:] if r[1]}

df = pd.read_csv(ROOT / "out" / "scn101_series.csv")
first_alarm_s = float(df.loc[df["flame3"] < 0.5, "t_s"].iloc[0])        # BS-5388 LL
rows = []
for tag, col in signals().items():
    r = inst.get(tag)
    if r is None:
        continue
    asset, unit = r[3], r[8]
    name = sig_name.get(tag) or re.sub(r"\W+", "_", str(r[4]).lower()).strip("_")
    for t, v in zip(df["t_s"], df[col]):
        ts = base + timedelta(seconds=float(t) - first_alarm_s)
        rows.append((ts.strftime("%Y-%m-%dT%H:%M:%SZ"), asset, name, round(float(v), 4), unit, "Good", f"BS.{tag}.PV"))
out = pd.DataFrame(rows, columns=["Time", "Asset", "Signal", "Value", "Unit", "Quality", "Source tag"])
path = ROOT / "out" / "historian_scn101_steam.csv"
out.to_csv(path, index=False)
print(f"{len(out)} rows, {out['Source tag'].nunique()} tags -> {path}")
print(out.head(3).to_string(index=False))
