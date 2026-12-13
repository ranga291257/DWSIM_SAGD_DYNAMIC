"""Reports of the SCN-101 exercise, from the files pf/exercise.py writes: comparison.md, responses.png, HANDCHECK.md/.xlsx,
placements.md and SUMMARY.md in out/exercise_scn101/. Exit 1 if a check fails.

  python pf/exercise_report.py        reports only (the runs must exist)
"""
import json
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pf import exercise as ex  # noqa: E402
from pf.gates import Gate  # noqa: E402
from tools.handcheck import HandSheet  # noqa: E402

OUT = ex.OUT
TRIPS = ("cut_6", "cut_12", "no_cut")
LABEL = {"cut_6": "cut at T+6", "cut_12": "cut at T+12", "no_cut": "never"}
COLOR = {"cut_6": "tab:blue", "cut_12": "tab:orange", "no_cut": "tab:green"}
ALARM, NORMAL = 9000.0, 9500.0


def series(name):
    d = pd.read_parquet(OUT / name / "series.parquet")
    d["m"] = (d["t_s"] - ex.CASES[name]["t0"]) / 60
    return d


def at(d, col, minute):
    return float(d[col].iloc[int(np.abs(d["m"].to_numpy() - minute).argmin())])


def metrics(name):
    d = series(name)
    a = d[d.m >= 0]
    e = a[a.m <= 40]
    below = np.clip(ALARM - e.P_hdr_kPag.to_numpy(), 0, None)
    k = a.P_hdr_kPag.idxmin()
    m = dict(p_min=float(a.P_hdr_kPag.min()), t_min=float(a.m[k]), p40=at(a, "P_hdr_kPag", 40), p90=at(a, "P_hdr_kPag", 90),
             below40=float((below > 0).sum() * ex.DT / 60), depth40=float(below.sum() * ex.DT / 60),
             back=None, pad_min=float(a.w_pad_total_th.min()), padhdr_min=float(a.P_padhdr1_kPag.min()), drum=float(a.lvl_fd_pct.max()),
             drum_min=float(a.lvl_fd_pct.min()), sep3=float(a.lvl_sep3_pct.max()))
    low = np.flatnonzero(a.P_hdr_kPag.to_numpy() < ALARM + 120)               # alarm resets 120 kPa above its limit
    if low.size and low[-1] + 1 < len(a):
        m["back"] = float(a.m.iloc[low[-1] + 1])
    f = OUT / name / "journal.csv"
    if f.exists():
        j = pd.read_csv(f, keep_default_na=False)
        on = j[j.record_type == "measured alarm"]
        m["alarms"] = {f"{t} {g.split()[0]}": float(x) for t, g, x in zip(on.tag, on.trigger, on.t_from_T0_min, strict=True)}
        m["trips"] = [f"{t} {g.split()[0]} T+{x:.1f}" for t, g, x in
                      zip(*(j[j.record_type == "trip limit reached"][c] for c in ("tag", "trigger", "t_from_T0_min")), strict=True)]
    return m


# ------------------------------------------------------------------ plot
def plot(path):
    fig, ax = plt.subplots(4, 1, figsize=(8.5, 11), sharex=True)
    for n in TRIPS:
        d = series(n)
        lo, hi = series(f"{n}_110"), series(f"{n}_115")
        ax[0].fill_between(d.m, lo.P_hdr_kPag / 1e3, hi.P_hdr_kPag / 1e3, color=COLOR[n], alpha=0.15, lw=0)
        for k, c, s in ((0, "P_hdr_kPag", 1e3), (1, "w_pad_total_th", 1), (2, "P_padhdr1_kPag", 1e3)):
            ax[k].plot(d.m, d[c] / s, color=COLOR[n], lw=1.4, label=LABEL[n])
    d, old = series("cut_6"), series("cut_6_drum300")
    ax[3].plot(d.m, d.lvl_sep3_pct, color="tab:red", lw=1.2, label="LIC-5341 separator 3")
    ax[3].plot(d.m, d.lvl_fd_pct, color="tab:purple", lw=1.4, label="LIC-5702 drum, 120 s control")
    ax[3].plot(old.m, old.lvl_fd_pct, color="tab:brown", lw=1.2, label="LIC-5702 drum, 300 s control (old)")
    lines = {0: ((9.0, "alarm 9.0"), (9.5, "normal 9.5")), 2: ((4.8, "alarm 4.8"),), 3: ((75, "drum H 75"), (90, "trip 90"))}
    for k, ls in lines.items():
        for v, t in ls:
            ax[k].axhline(v, color="0.55", ls="--", lw=0.8)
            ax[k].annotate(t, (91, v), fontsize=7, color="0.35", va="center", annotation_clip=False)
    for a, t in zip(ax, ("Header pressure PIC-5601 (MPag)", "Pad steam FI-5602 (t/h)", "Pad 1 header PIC-1110 (MPag)", "Level (%)"), strict=True):
        a.set_ylabel(t, fontsize=8)
        a.axvline(40, color="0.8", lw=0.8)
        a.grid(alpha=0.25)
        a.tick_params(labelsize=8)
    ax[0].annotate("T+40", (40.5, 9.85), fontsize=7, color="0.4")
    ax[0].set_ylim(5, 10.1)
    ax[0].legend(fontsize=8, loc="center right", title="band: turn-up 110 to 115 %", title_fontsize=7)
    ax[3].legend(fontsize=8, loc="center right")
    ax[3].set_xlabel("time from OTSG-3 trip (min)")
    ax[3].set_xlim(-10, 90)
    fig.suptitle("SCN-101 exercise: three operator responses (OTSG turn-up 112 %)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ------------------------------------------------------------------ hand checks
def handchecks():
    from pf.steam_section import N_OTSG, N_PAD, P, Model
    d0 = Model().d
    h = HandSheet()
    S = "EX"
    six, never = series("cut_6"), series("no_cut")

    def steam(d):
        return sum(d[f"w_steam{i}_kgs"] for i in range(1, N_OTSG + 1))

    def lines(d):
        return sum(d[f"P_line{j}_kPag"] for j in range(1, N_PAD + 1)) / N_PAD

    def net(d, a, b):
        w = d[(d.m >= a) & (d.m <= b)]
        return float((steam(w) - w.w_pad_total_th / 3.6).mean())

    h.deposit(S, "V_pack", P["V_hdr"], "m3", "six pipelines and the header")
    h.deposit(S, "rho_pack", d0["rho_L"][0], "kg/m3", "steam density in the lines at design")
    h.deposit(S, "P_pack", d0["P_L0"] / 1e3, "kPa abs", "line pressure at design")
    cap = "({V_pack}*{rho_pack}/{P_pack})"
    tm = float(six.m[six.P_hdr_kPag.idxmin()])
    h.deposit(S, "t_fall", tm, "min", "cut at T+6: time of the pressure minimum")
    h.deposit(S, "net_fall", net(six, 0, tm), "kg/s", "mean steam made minus pad steam, T0 to the minimum")
    h.check(S, "E-01", "Steam balance with storage: line pressure fall, T0 to the minimum", f"-{{net_fall}}*{{t_fall}}*60/{cap}", "dP_line_fall",
            float(lines(six).iloc[int(np.abs(six.m).argmin())] - lines(six)[six.P_hdr_kPag.idxmin()]), "kPa", "normal",
            "steam short x time / (volume x density / pressure). Basis: steam as a gas at constant temperature, so the true storage is a little larger")
    h.deposit(S, "net_rise", net(six, 20, 40), "kg/s", "mean surplus, T+20 to T+40, cut at T+6")
    h.check(S, "E-02", "Recovery slope after the cut, T+20 to T+40", f"{{net_rise}}*60/{cap}", "slope_rise",
            (at(six, "P_hdr_kPag", 40) - at(six, "P_hdr_kPag", 20)) / 20, "kPa/min", "normal", "surplus / storage")
    h.deposit(S, "net_never", net(never, 12, 18), "kg/s", "mean shortage, T+12 to T+18, no cut")
    h.check(S, "E-03", "Fall rate with no cut, T+12 to T+18", f"-{{net_never}}*60/{cap}", "slope_never",
            (at(never, "P_hdr_kPag", 12) - at(never, "P_hdr_kPag", 18)) / 6, "kPa/min", "normal", "shortage / storage")
    h.deposit(S, "steam_one", at(six, "w_steam1_kgs", 0) * 3.6, "t/h", "one OTSG at normal load")
    h.check(S, "E-04", "Steam from four OTSGs at 112 %", "4*1.12*{steam_one}", "steam_four", float(steam(six).iloc[int(np.abs(six.m - 40).argmin())]) * 3.6, "t/h", "tight",
            "four units x turn-up x normal steam")
    h.deposit(S, "bfw_one", at(six, "w_bfw1_kgs", 40), "kg/s", "BFW to OTSG-1 at T+40")
    h.check(S, "E-05", "Heat balance of a running OTSG at T+40", "{bfw_one}*(4.5*(312-175)+0.78*1284)/1000", "Q_one", at(six, "Q1_MW", 40), "MW", "normal",
            "flow x (heat to saturation + quality x latent heat), as C-201")
    # C-204 in three steps: quality loss alone, with the BFW cutback, and the line friction that goes away
    h.deposit(S, "M_coil", d0["M_coil"], "kg", "coil hold-up")
    h.deposit(S, "w_one", d0["w_in"], "kg/s", "BFW per OTSG at design")
    h.deposit(S, "steam_0", float(steam(six).iloc[int(np.abs(six.m).argmin())]) * 3.6, "t/h", "steam made before the trip")
    h.deposit(S, "steam_60", float(steam(six).iloc[int(np.abs(six.m - 1).argmin())]) * 3.6, "t/h", "steam made 60 s after the trip")
    h.deposit(S, "net_60", net(six, 0, 1), "kg/s", "mean steam made minus pad steam in the first 60 s")
    h.check(S, "E-06", "C-204 steps 1 and 2: line pressure fall in 60 s (quality loss and BFW cutback)", f"-{{net_60}}*60/{cap}", "dP_line_60",
            float(lines(six).iloc[int(np.abs(six.m).argmin())] - lines(six).iloc[int(np.abs(six.m - 1).argmin())]), "kPa", "normal",
            "shortage over 60 s / storage. Quality loss alone gives 59 kPa (C-204); the BFW cutback adds the rest")
    h.check(S, "E-07", "C-204 step 3: header fall on top of the line fall", "500*(1-({steam_60}/{steam_0})^2)", "dP_friction_60",
            (at(six, "P_hdr_kPag", 0) - at(six, "P_hdr_kPag", 1)) - float(lines(six).iloc[int(np.abs(six.m).argmin())] - lines(six).iloc[int(np.abs(six.m - 1).argmin())]),
            "kPa", "normal", "pipeline friction is 500 kPa at design flow and goes with flow squared")
    h.check(S, "E-08", "Water the OTSG-3 coil takes up as it cools",
            "{M_coil}*(0.46*(890-180)+0.54*(890-804))/(0.54*804+0.46*180)", "coil_refill", at(six, "M_tube3_kg", 90) - at(six, "M_tube3_kg", 0), "kg", "normal",
            "the radiant 46 % of the coil goes from wet steam (180 kg/m3) to cold water (890 kg/m3); the economizer water cools from 804 to 890. About 6 min of cooling flow")
    h.deposit(S, "blow_40", sum(at(six, f"w_blow{i}_kgs", 40) + at(six, f"w_ovf{i}_kgs", 40) for i in range(1, N_OTSG + 1)), "kg/s", "liquid to the drum at T+40")
    h.deposit(S, "lp_40", at(six, "w_lp_kgs", 40), "kg/s", "LP steam off the drum at T+40")
    h.check(S, "E-09", "Flash drum balance at T+40", "{blow_40}-{lp_40}", "disp_40", at(six, "w_disp_kgs", 40), "kg/s", "tight", "in = steam off + water out at steady level")
    h.deposit(S, "disp_0", at(six, "w_disp_kgs", 0), "kg/s", "drum outflow before the trip")
    h.deposit(S, "span", P["span_fd"], "kg", "drum water per 100 % level")
    h.deposit(S, "lam", ex.DRUM_LAMBDA, "s", "LIC-5702 closed-loop time")
    h.check(S, "E-10", "Drum level peak, upper bound (all the extra water at once)", "50+100*({disp_40}-{disp_0})*{lam}/2.718/{span}", "drum_peak", float(six.lvl_fd_pct.max()), "%", "normal",
            "peak = extra flow x lambda / e for a lambda-tuned level loop. The model must be below this: its flow builds up over minutes")
    h.write(OUT / "HANDCHECK.xlsx", OUT / "HANDCHECK.md")
    md = OUT / "HANDCHECK.md"
    md.write_text(re.sub(r"Generated \d{4}-\d\d-\d\d \d\d:\d\d\. ", "", md.read_text(encoding="utf-8")), encoding="utf-8")
    return [(c["id"], c["what"], c["unit"], *h.evaluate(c)) for c in h.checks]


# ------------------------------------------------------------------ text
def back(m):
    return f"T+{m['back']:.0f}" if m["back"] is not None else "not by T+90"


def comparison(M):
    L = ["# SCN-101: three operator responses", "",
         "OTSG-3 trips at T0. The operator cuts pad steam to 88 % over 10 min, starting at T+6 min, at T+12 min, or never. Everything else is the same.", "",
         "![Responses](responses.png)", "", "## Result at 112 % turn-up", "",
         "| | Cut at T+6 | Cut at T+12 | Never |", "|---|---|---|---|"]
    rows = [("Lowest header pressure, kPag", lambda m: f"{m['p_min']:,.0f} at T+{m['t_min']:.0f}"),
            ("Header at T+40, kPag", lambda m: f"{m['p40']:,.0f}"), ("Header at T+90, kPag", lambda m: f"{m['p90']:,.0f}"),
            ("Header back above 9,120 kPag (alarm reset point)", back),
            ("Time below 9,000 kPag in the first 40 min, min", lambda m: f"{m['below40']:.0f}"),
            ("Depth x time below 9,000 kPag, first 40 min, kPa min", lambda m: f"{m['depth40']:,.0f}"),
            ("Lowest pad steam, t/h", lambda m: f"{m['pad_min']:.0f}"), ("Lowest pad 1 header pressure, kPag", lambda m: f"{m['padhdr_min']:,.0f}"),
            ("Highest drum level LIC-5702, %", lambda m: f"{m['drum']:.0f}"), ("Measured alarms", lambda m: f"{len(m['alarms'])}")]
    L += [f"| {t} | " + " | ".join(f(M[n]) for n in TRIPS) + " |" for t, f in rows]
    common = set.intersection(*(set(M[n]["alarms"]) for n in TRIPS))
    extra = {n: sorted(set(M[n]["alarms"]) - common) for n in TRIPS}
    L += ["", f"Alarms in every case: {', '.join(sorted(common, key=lambda a: (M['cut_6']['alarms'][a], a)))}.", "",
          *(f"Only in \"{LABEL[n]}\": {', '.join(f'{a} T+{M[n]["alarms"][a]:.0f}' for a in v)}." for n, v in extra.items() if v), "",
          "## What the trainee should see", "",
          "- Without a cut, pad steam stays near 590 t/h until T+22 while the header falls to about 6,200 kPag. Flow looks normal; pressure shows the problem.",
          "- The alarms do not tell a late cut from an early one. Only \"never\" adds alarms, about 20 min too late to help.",
          "- The time below 9,000 kPag in 40 min is the same in all three. Use the lowest pressure and the depth x time.",
          f"- Waiting 6 min more costs {M['cut_6']['p_min'] - M['cut_12']['p_min']:,.0f} kPa at the lowest point.", "",
          "## It depends on the OTSG turn-up", "",
          "The largest steam rate of one OTSG is an assumption (112 %, accepted by the owner). The master rule R-OTSG-MAX says 110 %.", "",
          "| Turn-up | Case | Lowest, kPag | T+40 | T+90 | Alarm reset |", "|---|---|---|---|---|---|"]
    for b, s in ((110, "_110"), (112, ""), (115, "_115")):
        L += [f"| {b} % | {LABEL[n]} | {M[n + s]['p_min']:,.0f} | {M[n + s]['p40']:,.0f} | {M[n + s]['p90']:,.0f} | {back(M[n + s])} |" for n in TRIPS]
    L += ["", "At 110 % the 88 % cut only balances supply and demand, so the header does not recover. A deeper cut would be needed.", "",
          "## Flash drum", "",
          f"With LIC-5702 tuned for 120 s the drum peaks at {M['cut_6']['drum']:.0f} %. With the old 300 s it reached "
          f"{M['cut_6_drum300']['drum']:.0f} % and passed its 90 % trip. LV-5702 is large enough; the controller was too slow. "
          "LIC-5702 H (75 %) therefore does not come in, so 7 of the 8 workbook alarms are raised.", "",
          "## Trip limits reached", "", *(f"- {LABEL[n]}: {'; '.join(M[n]['trips']) or 'none'}." for n in TRIPS),
          "- OTSG-3's fuel is already shut when LT-5386 HH is reached. Both level trips are in the model; neither acts in these runs.", "",
          "## Limits", "",
          "- \"Never\" is a trend only: near 5,400 kPag the separators would run above their sizing velocity, and no low-pressure protection is modelled.",
          "- Cooling flow is 26 t/h per pass for 30 min, then 10 t/h until T+85. The time and the 10 t/h are estimates (docs/OTSG_TRIP_COOLING_SURVEY.md).",
          "- The runs stop at T+90, before purge and relight. Restart is not ready for training.", ""]
    return "\n".join(L)


PLACEMENTS = [
    ("PL-002", "SCN-101", "LIMITS", "USE", "LIMITS", "Header lesson is good. Separator and restart: HOLD"),
    ("PL-003", "SCN-103", "LIMITS", "LIMITS", "LIMITS", "Water cut lesson. The level controller holds the interface at about 46 % (alarm 60 %), so LIC-2202A H never comes in"),
    ("PL-007", "SCN-103", "LIMITS", "LIMITS", "LIMITS", "Same event as PL-003"),
    ("PL-004", "SCN-102", "LIMITS", "LIMITS", "LIMITS", "Wellhead temperature trip is valid. Motor reaches 238 °C, alarm 250 °C, so no TI-1354 H"),
    ("PL-005", "SCN-104", "USE", "LIMITS", "LIMITS", "All 4 alarms. LACT divert is a flag only: no oil goes to the off-spec tank"),
    ("PL-006", "SCN-105", "LIMITS", "USE", "LIMITS", "Bed switch only: hardness has no effect downstream. Ends with C in service, D on standby"),
    ("PL-008", "SCN-105", "LIMITS", "USE", "LIMITS", "Same event as PL-006"),
    ("PL-001", "SCN-106", "LIMITS", "HOLD", "HOLD", "A cold-weather case. Glycol flow stays near 900 m³/h: no freeze, none of the 7 alarms"),
]
WORD = {"USE": "USE", "LIMITS": "USE WITH LIMITS", "HOLD": "HOLD"}


def placements():
    f = ex.ROOT / "out" / "historian" / "answer_key" / "placements.csv"
    seen = {r["Placement ID"]: (str(r["Expected alarms"]), str(r["Observed alarms (T min)"])) for _, r in pd.read_csv(f, dtype=str, keep_default_na=False).iterrows()} if f.exists() else {}
    L = ["# Review of the eight placements", "", "Marks are judged by hand from the model runs; the alarm counts are read from the 120-day historian.", "",
         "| Placement | Scenario | Historian | Events | Exercise | Expected alarms raised | Reason |", "|---|---|---|---|---|---|---|"]
    for pid, sid, h, e, x, why in PLACEMENTS:
        n = "UNTESTED (no historian built)"
        if pid in seen:
            exp = [a.strip() for a in seen[pid][0].split(";") if a.strip()]
            got = [" ".join(a.split()[:2]) for a in seen[pid][1].split(";") if a.strip()]
            n = f"{sum(a in got for a in exp)} of {len(exp)}"
        L.append(f"| {pid} | {sid} | {WORD[h]} | {WORD[e]} | {WORD[x]} | {n} | {why} |")
    L += ["", "\"Historian\" is limited where scripted points can contradict model points of the same equipment. In every placement, OP in the 120-day "
          "historian is calculated from PV, not simulated: do not teach from it. The four alarm points of PL-005 are model values.", ""]
    return "\n".join(L)


def summary(M, hc, meta):
    a, b, c = (M[n] for n in TRIPS)
    return "\n".join([
        "# SCN-101 exercise: summary", "", "Rebuild: `python pf/exercise.py` (about a minute).", "",
        "| Pad cut | Lowest header, kPag | T+90, kPag |", "|---|---|---|",
        *(f"| {LABEL[n]} | {M[n]['p_min']:,.0f} | {M[n]['p90']:,.0f} |" for n in TRIPS), "",
        "**What is new**", "", "- One action list drives the plant, the historian sample and the journal.",
        "- Controller outputs and set points in the sample are the simulated ones.", "- The journal separates true limit crossings from measured alarms.",
        f"- The drum rides through the trip: {a['drum']:.0f} % peak against {M['cut_6_drum300']['drum']:.0f} % before (LIC-5702 now at 2 min, accepted 12 Dec 2026).", "",
        "**Checks**", "", f"- Hand checks: {sum(r[-1] == 'OK' for r in hc)} of {len(hc)} within tolerance.",
        f"- Repeat run and checkpoint restart: largest difference {max(meta['repeat_cut_12']['max_difference'], meta['checkpoint_cut_12']['max_difference']):g}.", "",
        "**Assumptions that matter**", "",
        f"- OTSG turn-up 112 %. At 110 % the T+6 cut ends at {M['cut_6_110']['p90']:,.0f} kPag and does not recover.",
        "", "**Needed from the plant**", "",
        "1. Cooling flow and time after an OTSG trip, and the lining type (docs/OTSG_TRIP_COOLING_SURVEY.md).",
        "2. Action on low header pressure: automatic pad steam shed, or operator only.",
        "3. Flash drum and blowdown cooler capacity during a trip: about 258 t/h in, against 185 t/h rated.", "",
        "**Open:** the restart. It needs a start-up override of the separator level trip that the site procedure must confirm (F-24, D-65).", "",
        "Files: `comparison.md`, `responses.png`, `placements.md`, `HANDCHECK.md`, `mapping.csv`, and per case `historian.csv` and `journal.csv`.", ""])


def main():
    meta = json.loads((OUT / "run.json").read_text(encoding="utf-8"))
    M = {n: metrics(n) for n in ex.CASES if n != "normal_load"}
    plot(OUT / "responses.png")
    hc = handchecks()
    for f, t in (("comparison.md", comparison(M)), ("placements.md", placements()), ("SUMMARY.md", summary(M, hc, meta))):
        (OUT / f).write_text(t, encoding="utf-8", newline="\n")
    g = Gate("SCN-101 exercise", OUT / "checks.md")
    for k in ("repeat_cut_12", "checkpoint_cut_12"):
        g.check(k.replace("_", " "), meta[k]["max_difference"] == 0 and meta[k]["same_events"], f"largest difference {meta[k]['max_difference']:g}, same events {meta[k]['same_events']}")
    g.check("drum below its 90 % trip with 120 s control", max(M[n]["drum"] for n in M if n != "cut_6_drum300") < 90, f"highest {max(M[n]['drum'] for n in M if n != 'cut_6_drum300'):.0f} %")
    nl = pd.read_csv(OUT / "normal_load" / "journal.csv", keep_default_na=False)
    g.check("normal load change raises no alarm", not (nl.record_type == "measured alarm").any(), f"{(nl.record_type == 'measured alarm').sum()} alarms")
    for cid, what, unit, hand, sim, ratio, verdict in hc:
        g.check(f"{cid} {what}", verdict == "OK", f"hand {hand:.4g}, model {sim:.4g} {unit}, ratio {ratio:.2f}")
    return g.finish(trailing_newline=True)


if __name__ == "__main__":
    sys.exit(main())
