"""Hand-check sheet: simulation outputs go in one sheet (INPUT); the hand calculation sits beside them as
live Excel formulas (HAND) using only arithmetic, round constants and remembered steam-table values, the way
a plant engineer would do it with a slide rule, a nomogram or a desk calculator.

    from tools.handcheck import HandSheet
    h = HandSheet()
    h.deposit("P2", "w_ots", 42.5, "kg/s", "design state")          # simulation output
    h.check("P2", "C-201", "OTSG duty", "{w_ots}*(4.5*(312-175)+0.78*1284)/1000", "Q_sim", 71.6, "MW",
            tol="normal", method="m x (sensible heat + quality x latent heat)")
    h.write()                                                          # out/HANDCHECK.xlsx and out/HANDCHECK.md

Formula syntax: Excel, with {id} replaced by the cell holding that deposited input. Allowed: + - * / ^ ( ),
SQRT, LN, EXP, ABS. Tolerance: tight +-10 %, normal +-25 %, order a factor of 2. Beyond that but within a
factor of 3 the verdict is CHECK (order of magnitude only); beyond that FAIL.
"""
import math
import re
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parent.parent
BANDS = {"tight": (0.90, 1.10), "normal": (0.75, 1.33), "order": (0.5, 2.0)}


class HandSheet:
    def __init__(self):
        self.inputs = {}      # id -> (stage, quantity, value, unit, source)
        self.checks = []
        self.skipped = []     # (stage, checks, reason): not run, so never counted as OK

    def not_run(self, stage, checks, reason):
        self.skipped.append((stage, checks, reason))

    def deposit(self, stage, ident, value, unit, source, quantity=None):
        self.inputs[ident] = (stage, quantity or ident, float(value), unit, source)

    def check(self, stage, cid, what, formula, sim_id, sim_value, unit, tol="normal", method=""):
        """sim_value is deposited under sim_id automatically; formula uses only {deposited ids} and constants."""
        self.deposit(stage, sim_id, sim_value, unit, f"simulation, check {cid}", quantity=what)
        self.checks.append(dict(stage=stage, id=cid, what=what, formula=formula, sim=sim_id, unit=unit, tol=tol, method=method))

    @staticmethod
    def _py(expr):
        e = expr.replace("^", "**")
        for a, b in (("SQRT(", "math.sqrt("), ("LN(", "math.log("), ("EXP(", "math.exp("), ("ABS(", "abs(")):
            e = e.replace(a, b)
        return e

    def evaluate(self, c):
        env = {k: v[2] for k, v in self.inputs.items()}
        expr = re.sub(r"\{(\w+)\}", lambda m: repr(env[m.group(1)]), c["formula"])
        hand = eval(self._py(expr), {"math": math, "abs": abs})
        sim = env[c["sim"]]
        ratio = sim / hand if hand else float("inf")
        lo, hi = BANDS[c["tol"]]
        if lo <= ratio <= hi:
            verdict = "OK"
        elif 1 / 3 <= ratio <= 3:
            verdict = "CHECK (order of magnitude only)"
        else:
            verdict = "FAIL"
        return hand, sim, ratio, verdict

    def write(self, xlsx=None, md=None):
        xlsx = Path(xlsx or ROOT / "out" / "HANDCHECK.xlsx")
        md = Path(md or ROOT / "out" / "HANDCHECK.md")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "INPUT"
        ws.append(["Stage", "Id", "Quantity", "Value", "Unit", "Source"])
        row_of = {}
        for k, (stage, q, v, u, src) in self.inputs.items():
            ws.append([stage, k, q, v, u, src])
            row_of[k] = ws.max_row
        hs = wb.create_sheet("HAND")
        hs.append(["Stage", "Check", "What", "Hand method", "Hand formula", "Hand result", "Simulation", "Unit",
                   "Sim / hand", "Tolerance", "Verdict"])
        lines = ["# Hand checks", "",
                 f"Generated {datetime.now():%Y-%m-%d %H:%M}. Simulation outputs are in `HANDCHECK.xlsx` sheet INPUT; the hand "
                 "calculation is a live formula in sheet HAND (arithmetic and remembered steam-table values only). "
                 "Tolerance: tight +-10 %, normal +-25 %, order a factor 2.", "",
                 "| Stage | Check | What | Hand | Simulation | Unit | Sim/hand | Verdict |", "|---|---|---|---|---|---|---|---|"]
        n_ok = n_chk = n_fail = 0
        for c in self.checks:
            hand, sim, ratio, verdict = self.evaluate(c)
            xl = re.sub(r"\{(\w+)\}", lambda m: f"INPUT!$D${row_of[m.group(1)]}", c["formula"])
            r = hs.max_row + 1
            hs.append([c["stage"], c["id"], c["what"], c["method"], "=" + xl, None, f"=INPUT!$D${row_of[c['sim']]}", c["unit"],
                       None, c["tol"], None])
            hs.cell(r, 6).value = "=" + xl
            hs.cell(r, 9).value = f"=G{r}/F{r}"
            lo, hi = BANDS[c["tol"]]
            hs.cell(r, 11).value = (f'=IF(AND(I{r}>={lo},I{r}<={hi}),"OK",IF(AND(I{r}>=1/3,I{r}<=3),"CHECK (order of magnitude only)","FAIL"))')
            lines.append(f"| {c['stage']} | {c['id']} | {c['what']} | {hand:.4g} | {sim:.4g} | {c['unit']} | {ratio:.2f} | {verdict} |")
            lines.append(f"|  |  | *{c['method']}*: `{c['formula']}` |  |  |  |  |  |")
            n_ok += verdict == "OK"
            n_chk += verdict.startswith("CHECK")
            n_fail += verdict == "FAIL"
        for sh in (ws, hs):
            for cell in sh[1]:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="DDDDDD")
            for col, w in zip("ABCDEFGHIJK", (7, 14, 38, 44, 60, 14, 14, 10, 10, 10, 30), strict=True):
                sh.column_dimensions[col].width = w
        wb.save(xlsx)
        lines += ["", f"**{n_ok} OK, {n_chk} CHECK, {n_fail} FAIL** of {len(self.checks)}"]
        if self.skipped:
            lines += ["", f"**Not run: {len(self.skipped)}**", "", *(f"- {st} {ids}: {why}" for st, ids, why in self.skipped)]
        md.write_text("\n".join(lines), encoding="utf-8")
        return n_ok, n_chk, n_fail
