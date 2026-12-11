"""Alarm evaluation on computed series, using limits from INP_Instruments and deadband / delays from
INP_Alarm_Rules (workbook copy in register/). Limits are read, never typed here.

    from pf.alarms import Alarms
    A = Alarms(); events = A.evaluate(df, SIGNALS)      # SIGNALS: {loop tag: column}
"""
from pathlib import Path

import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
WB = ROOT / "register" / "SAGD_DYN_Master.xlsx"
KIND = {"LL": 12, "L": 13, "H": 14, "HH": 15}      # columns of INP_Instruments


class Alarms:
    def __init__(self, path=WB):
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        self.inst = {}
        for r in list(wb["INP_Instruments"].iter_rows(values_only=True))[1:]:
            if r[0]:
                self.inst[r[0]] = {k: r[c] for k, c in KIND.items() if r[c] is not None}
                self.inst[r[0]]["priority"] = r[16]
        self.rules = {}
        for r in list(wb["INP_Alarm_Rules"].iter_rows(values_only=True))[1:]:
            if r[1]:
                self.rules[(r[1], r[4])] = dict(db=r[5] or 0.0, on=r[6] or 0.0, off=r[7] or 0.0, prio=r[8], rid=r[0])

    def evaluate(self, df, signals, t0=0.0):
        """Returns list of (time_s, loop tag, kind, limit, value_at_activation, priority) for every activation."""
        out = []
        t = df["t_s"].to_numpy()
        for tag, col in signals.items():
            lim = self.inst.get(tag, {})
            v = df[col].to_numpy()
            for kind in ("LL", "L", "H", "HH"):
                if kind not in lim:
                    continue
                L = float(lim[kind])
                rule = self.rules.get((tag, kind), dict(db=0.0, on=0.0, off=0.0, prio=lim.get("priority")))
                low = kind in ("LL", "L")
                active, pend_since, clear_since = False, None, None
                for k in range(len(t)):
                    breach = (v[k] <= L) if (low and kind == "LL") else ((v[k] < L) if low else (v[k] > L))
                    if kind == "LL" and tag.startswith("BS-"):
                        breach = v[k] < 0.5                                # on/off flame signal: 0 = lost
                    cleared = (v[k] > L + rule["db"]) if low else (v[k] < L - rule["db"])
                    if kind == "LL" and tag.startswith("BS-"):
                        cleared = v[k] >= 0.5
                    if not active:
                        if breach:
                            pend_since = t[k] if pend_since is None else pend_since
                            if t[k] - pend_since >= rule["on"]:
                                active = True
                                out.append((float(pend_since), tag, kind, L, float(v[k]), rule["prio"]))
                                clear_since = None
                        else:
                            pend_since = None
                    else:
                        if cleared:
                            clear_since = t[k] if clear_since is None else clear_since
                            if t[k] - clear_since >= rule["off"]:
                                active, pend_since = False, None
                        else:
                            clear_since = None
        return sorted(out)
