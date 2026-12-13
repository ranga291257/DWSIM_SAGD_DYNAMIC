"""Phase 7: change list for the source workbook (plan section 4 item 4, question 6).

This project never writes to the source project. It produces a list the owner can apply there by hand:
  1. every change already applied to the project's master (DYN_Change_Log), with the exact old and new values;
  2. the dynamic-data sheets (INP_Dyn_*, five since audit step 3) as new sheets to copy across, if wanted;
  3. proposals from the findings that need the owner's decision (nothing applied);
  4. drafted REF_Change_Log rows in the source workbook's own format (Rev | Date | Sheet | Change | By).

Usage: python tools/change_list.py      -> out/SOURCE_CHANGE_LIST.md, out/SOURCE_CHANGE_LIST.xlsx
"""
import datetime as dt
from collections import OrderedDict
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "register" / "SAGD_DYN_Master.xlsx"

# proposals from the decision log findings: the owner decides; nothing here is applied to the master
PROPOSALS = [
    ("P-1", "INP_Scenarios", "SCN-101 Expected alarms", "add PI-5137 L; PI-5237 L; PI-5437 L; PI-5537 L",
     "F-2: the other four OTSG outlets share HDR-5601 and fall with it after the OTSG-3 trip"),
    ("P-2", "INP_Scenarios", "SCN-103 Expected alarms", "add AI-2308A H",
     "F-10: treater A BS&W rises to 0.55 % with the FWKO A carry-over (physical knock-on)"),
    ("P-3", "INP_Instruments / OUT_Tag_Normals", "TI-1354 normal and H limit", "review 227 C normal (2 C above the fluid)",
     "F-7: the model peaks at 238 C against the 250 C limit; the normal looks like a placeholder"),
    ("P-4", "INP_Scenarios", "SCN-103 Expected alarms", "review LIC-2202A H",
     "F-10: the interface controller drains free water and holds the level; the alarm needs probe type and water valve capacity"),
    ("P-5", "INP_Scenarios", "SCN-106 causal sequence", "review the freeze chain",
     "F-13: a flowing glycol bank cannot freeze at -42 C; the chain needs a low-flow bundle (cooler flow split)"),
    ("P-6", "INP_Response_Paths", "theta and tau per tag", "add the 28 tag rows of out/THETA_TAU.md (fitted on the dynamic model) above the type defaults",
     "D-55, D-67: event-only runs of the coupled model; most workbook tau are 2 to 400 times shorter than the model (header PIC-5601 120 s against 793 s)"),
]


def read(ws):
    rows = list(ws.iter_rows(values_only=True))
    return rows[0], [r for r in rows[1:] if any(c is not None for c in r)]


def main():
    wb = openpyxl.load_workbook(MASTER, read_only=True, data_only=True)
    head, log = read(wb["DYN_Change_Log"])
    rev = next((r[0] for r in reversed(read(wb["REF_Change_Log"])[1]) if r[0]), "Rev2.4")
    dyn = {n: read(wb[n]) for n in wb.sheetnames if n.startswith("INP_Dyn_")}
    groups = OrderedDict()
    for r in log:
        groups.setdefault(r[0], []).append(r)
    today = dt.date.today().isoformat()
    new_rev = "Rev2.5 (proposed)"

    draft = []
    for gid, rs in groups.items():
        sheets = sorted({r[3] for r in rs})
        reason = rs[0][8]
        draft.append((new_rev, today, "; ".join(sheets), f"{gid} ({rs[0][2].lower()}, {len(rs)} rows): {reason}", "Claude for R. Seshadri (dynamic project)"))
    draft.append((new_rev, today, "; ".join(dyn), f"New sheets {', '.join(dyn)}: dynamic model parameters with unit, basis and confidence "
                  f"({sum(len(v[1]) for v in dyn.values())} rows)", "Claude for R. Seshadri (dynamic project)"))

    # ---- markdown
    L = ["# Change list for the source workbook", "",
         f"Generated {today} from `register/SAGD_DYN_Master.xlsx` (sheet DYN_Change_Log). The source workbook is at {rev}; "
         "this project never writes to it. Apply by hand, or not at all: every item is independent.", "",
         f"- {len(log)} row-level changes in {len(groups)} groups, already applied to this project's master (section 1)",
         f"- {len(dyn)} new sheets of dynamic data (section 2)",
         f"- {len(PROPOSALS)} proposals from the findings, for the owner to decide (section 3)",
         f"- {len(draft)} drafted REF_Change_Log rows (section 4)", "",
         "## 1. Changes applied in the project master", "",
         "| ID | Kind | Sheet | Row key | Field | Old | New | Confidence |", "|---|---|---|---|---|---|---|---|"]
    for r in log:
        cell = lambda v: "" if v is None else str(v).replace("|", "/").replace("\n", " ")[:90]  # noqa: E731
        L.append(f"| {r[0]} | {r[2]} | {r[3]} | {cell(r[4])} | {cell(r[5])} | {cell(r[6])} | {cell(r[7])} | {r[10]} |")
    L += ["", "Reason and basis of each group:", ""]
    for gid, rs in groups.items():
        L.append(f"- **{gid}**: {rs[0][8]} *Basis:* {rs[0][9]}")
    L += ["", "## 2. New sheets", "", "| Sheet | Rows | Assumed |", "|---|---|---|"]
    for n, (h, rows) in dyn.items():
        ci = h.index("Confidence") if "Confidence" in h else None
        L.append(f"| {n} | {len(rows)} | {sum(1 for r in rows if ci is not None and r[ci] == 'assumed')} |")
    L += ["", "## 3. Proposals (not applied; owner decides)", "", "| ID | Sheet | Item | Proposal | Evidence |", "|---|---|---|---|---|"]
    L += [f"| {' | '.join(p)} |" for p in PROPOSALS]
    L += ["", "## 4. Drafted REF_Change_Log rows", "", "| Rev | Date | Sheet | Change | By |", "|---|---|---|---|---|"]
    L += [f"| {' | '.join(str(c).replace('|', '/') for c in d)} |" for d in draft]
    (ROOT / "out" / "SOURCE_CHANGE_LIST.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # ---- workbook
    out = openpyxl.Workbook()
    ws = out.active
    ws.title = "Changes"
    ws.append(list(head))
    for r in log:
        ws.append(list(r))
    ws2 = out.create_sheet("Proposals")
    ws2.append(["ID", "Sheet", "Item", "Proposal", "Evidence"])
    for p in PROPOSALS:
        ws2.append(list(p))
    ws3 = out.create_sheet("Draft_REF_Change_Log")
    ws3.append(["Rev", "Date", "Sheet", "Change", "By"])
    for d in draft:
        ws3.append(list(d))
    for n, (h, rows) in dyn.items():
        w = out.create_sheet(n)
        w.append(list(h))
        for r in rows:
            w.append(list(r))
    for w in out.worksheets:
        for c in w[1]:
            c.font = Font(bold=True)
        for col in w.columns:
            w.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col[:50]) + 2))
            for c in col[1:]:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    out.save(ROOT / "out" / "SOURCE_CHANGE_LIST.xlsx")
    print(f"change list: {len(log)} changes in {len(groups)} groups, {len(dyn)} new sheets, {len(PROPOSALS)} proposals, {len(draft)} draft log rows")


if __name__ == "__main__":
    main()
