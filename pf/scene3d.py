"""3D picture of the plant for the operator station (pf/exercise_live.py): what is drawn, where, and what it shows.

A display only. Nothing here goes back into the model. The layout is SCHEMATIC: the workbook has no plot plan, so the
positions are assumed.

Pictures  steam   SCN-101: one row of OTSGs, the separator behind each, header and flash drum at the back
          well    SCN-102: one well pair, cut open below grade; length and depth are NOT to scale
          oil     SCN-103 and 104: the two treating trains, the LACT and the off-spec tank
          soft    SCN-105: the four WAC beds and the regeneration package
          glycol  SCN-106: the six bays of the air cooler, trim heater, pumps and expansion drum
Sizes     HP separators and flash drum: diameter, height and level range of the model (pf/steam_section.py, P).
          Header: NPS 28, 50 m; pad lines: NPS 10, the first 6 m drawn; both as in the model.
          Well pair: pool depth and chamber head of the model. FWKO, treater, softener bed: the volume is the model's, its
          diameter is assumed. Off-spec tank and expansion drum: volume of the workbook (SIZE below).
          OTSG and stack: assumed, for the picture only (ASSUMED below; docs/ASSUMPTIONS_REVIEW.md).
Axes      x along the row of equipment, y across it, z up from grade; metres.
Items     one per thing that has a state on the page; its tag is the node name in the model file.
          A vessel has a second node <tag>_level: the liquid at 100 %, with its origin at 0 %, scaled in z by the page.
          A lying vessel or the steam chamber has <tag>_fill instead: full, cut by the page at the level.

layout(model)                  the items with their parts, for tools/build_scene3d.py (Blender) and the tests
<model>_scene(..., alarms)     what the page shows now, from the same values as the tiles
"""
import math

from pf.steam_section import N_OTSG, N_PAD, P

ASSUMED = dict(                                          # picture only; none of these is in the workbook or the model
    pitch=10.0,                                          # m between OTSG centre lines
    radiant_d=4.3, radiant_l=16.0,                       # horizontal radiant section
    conv=(3.5, 5.0, 9.0),                                # convection section: width, length, height
    stack_d=1.6, stack_h=15.0,                          # stack on the convection section
    burner=(2.0, 2.0, 2.0),
    skirt=1.0,                                           # vessels stand this far above grade
    takeoff_l=6.0,                                       # length of pad line drawn (the lines are 3 km)
    valve=0.8,
)
HEADER_OD, LINE_OD = 0.7112, 0.2731                      # m: NPS 28 header and NPS 10 pad lines of the model (header_id, line_id plus wall)
RANGE = dict(sep=1.2, fd=3.0)                            # m of level per 100 %: the spans of the model (span_sep, span_fd; hand checks C-222, C-223)
LIQUID = 0.98                                            # liquid drawn at this share of the vessel diameter, so that it shows inside the shell

SIZE = dict(                                             # m; the volumes are checked against the model or the workbook by tools/build_scene3d.py and the tests
    fwko=(3.66, 13.5),                                   # FWKO, lying: 142 m3 (20 min residence); 100 % of LIC-2202 is 140 m3, so the whole height
    treater=(3.0, 7.6),                                  # treater, lying: 54 m3 (25 min residence)
    bed=(3.0, 2.1, 4.5),                                 # softener: diameter, resin height (14.8 m3 of resin), shell height
    slop=(13.0, 11.3),                                   # T-2701: 1,500 m3
    expansion=(2.8, 6.5),                                # V-6501: 40 m3
    chamber=(32.0, 16.0, 10.5),                          # steam chamber: length and width drawn (900 m and 100 m spacing in the workbook), head 3.0 + 7.5 m of the model
)
PRODUCER_Z, PAIR_GAP, PIPE = -20.0, 5.0, 0.5             # well picture: depth drawn, injector above producer, pipe diameter drawn (thicker than life)
VIEW = dict(steam=(0.3, 1.0, 0.42), well=(-0.35, -1.0, 0.24), oil=(-0.3, -1.0, 0.5), soft=(-0.3, -1.0, 0.35), glycol=(-0.3, -1.0, 0.5))      # first look: from here towards the middle

# alarm tag -> the item that shows it
ALARM_ITEM = {"PIC-5601": "PIC-5601", "LIC-5702": "V-5701", **{f"LIC-5{i}41": f"V-5{i}04" for i in range(1, N_OTSG + 1)},
              "TDIC-1364": "PRD-1304", "TT-1394": "PRD-1304", "TI-1354": "P-1304", "SIC-1374": "P-1304", "II-1374": "P-1304",
              **{f"{t}{k}": f"V-2201{k}" for t in ("LIC-2202", "AI-2207") for k in "AB"}, **{f"{t}{k}": f"V-2301{k}" for t in ("EI-2306", "AI-2308") for k in "AB"},
              "AT-2603": "PK-2602", "AT-4410C": "V-4401C", "AT-4410D": "V-4401D",
              "TIC-6503": "TIC-6503", "TI-6504": "TI-6504", "FI-6505": "P-6502A"}


def box(x, y, z, dx, dy, dz):
    """A box by its centre on the floor (x, y), its base z and its size."""
    return dict(kind="box", at=(x, y, z + dz / 2), size=(dx, dy, dz))


def cyl(x, y, z, d, length, axis="z"):
    """A cylinder by the centre of its lower end (axis z) or of its length (axis x, y) and its centre height z."""
    return dict(kind="cyl", at=(x, y, z + length / 2) if axis == "z" else (x, y, z), size=(d, length), axis=axis)


def prism(x, y, z, dx, dy, dz):
    """A trough along x: an upside-down triangle, its lower edge at (x, y, z), dy wide at the top. The shape of a steam chamber."""
    return dict(kind="prism", at=(x, y, z + dz / 2), size=(dx, dy, dz))


def extent(part):
    """Lowest and highest corner of a part."""
    (x, y, z), s = part["at"], part["size"]
    if part["kind"] != "cyl":
        h = (s[0] / 2, s[1] / 2, s[2] / 2)
    else:
        r, half = s[0] / 2, s[1] / 2
        h = {"x": (half, r, r), "y": (r, half, r), "z": (r, r, half)}[part["axis"]]
    return (x - h[0], y - h[1], z - h[2]), (x + h[0], y + h[1], z + h[2])


def vessel(tag, label, tile, x, y, d, h, span):
    """A standing vessel with its liquid: the level range sits in the middle of the height."""
    z0 = ASSUMED["skirt"] + (h - span) / 2
    return dict(tag=tag, label=label, tile=tile, parts=[cyl(x, y, ASSUMED["skirt"], d, h)],
                level=dict(at=(x, y, z0), d=LIQUID * d, h=span))


def steam():
    a, out = ASSUMED, []
    y_conv = a["radiant_l"] + a["conv"][1] / 2
    y_sep = a["radiant_l"] + a["conv"][1] + 2.0
    y_hdr = y_sep + 4.0
    x_end = (N_OTSG - 1) * a["pitch"]
    for i in range(N_OTSG):                              # x falls with the number: seen from the steam side, OTSG-1 and pad 1 are on the left
        x, n = x_end - i * a["pitch"], i + 1
        out.append(dict(tag=f"H-5{n}01", label=f"OTSG-{n}", tile=f"OTSG-{n}", name=True, parts=[
            box(x, -a["burner"][1] / 2, a["radiant_d"] / 2 + 0.5 - a["burner"][2] / 2, *a["burner"]),
            cyl(x, a["radiant_l"] / 2, a["radiant_d"] / 2 + 0.5, a["radiant_d"], a["radiant_l"], "y"),
            box(x, y_conv, 0.0, *a["conv"]),
            cyl(x, y_conv, a["conv"][2], a["stack_d"], a["stack_h"])]))
        out.append(vessel(f"V-5{n}04", f"OTSG-{n} HP steam separator", f"OTSG-{n}", x + 4.0, y_sep, P["sep_diameter"], P["sep_height"], RANGE["sep"]))
    x0, x1 = x_end / 2 - P["header_length"] / 2, x_end / 2 + P["header_length"] / 2
    out.append(dict(tag="PIC-5601", label="HP steam header", tile=None, name=True,
                    parts=[cyl((x0 + x1) / 2, y_hdr, 5.0, HEADER_OD, x1 - x0, "x")]))
    for k in range(N_PAD):
        x = x1 - (k + 0.5) * (x1 - x0) / N_PAD
        y = y_hdr + HEADER_OD / 2 + 0.1 + a["takeoff_l"] / 2
        out.append(dict(tag=f"FI-56{k + 11}", label=f"Pad {k + 1} steam", tile=None, parts=[
            cyl(x, y, 5.0, LINE_OD, a["takeoff_l"], "y"), box(x, y, 5.0 + LINE_OD / 2, a["valve"], a["valve"], a["valve"])]))
    x_fd = -a["pitch"] / 2 - 3.0
    out.append(dict(vessel("V-5701", "Blowdown flash drum", None, x_fd, y_sep, P["fd_diameter"], P["fd_height"], RANGE["fd"]), name=True))
    out.append(dict(tag="XV-5783", label="Blowdown inlet valve", tile=None, parts=[box(x_fd + 2.0, y_sep, 2.0, a["valve"], a["valve"], a["valve"])]))
    return out


def lying(tag, label, tile, x, y, d, length, z0=1.5, level=False, more=()):
    """A lying vessel on two saddles, its 0 to 100 % over the whole height."""
    it = dict(tag=tag, label=label, tile=tile, name=True, parts=[
        cyl(x, y, z0 + d / 2, d, length, "x"), *(box(x + k * 0.3 * length, y, 0.0, 0.5, 0.7 * d, z0 + 0.1 * d) for k in (-1, 1)), *more])
    if level:
        it["level"] = dict(at=(x, y, z0 + (1 - LIQUID) * d / 2), h=LIQUID * d, parts=[cyl(0.0, 0.0, LIQUID * d / 2, LIQUID * d, length - 0.1, "x")])
    return it


def well():
    tile, zp, p = "Well pair WP-1304", PRODUCER_Z, PIPE
    zi, (length, width, head) = zp + PAIR_GAP, SIZE["chamber"]
    x_pr, x_in, x0, x1 = -8.0, 4.0, 8.0, 8.0 + length    # producer and injector come down here; the chamber from x0 to x1
    tree = [(1.2, 0.8, 0.0), (0.7, 1.4, 0.8)]            # wellhead: width, height, base
    return [
        dict(tag="INJ-1304", label="Injector", tile=tile, name=True, name_at=(x_in, 0.0, 2.2), parts=[
            *(box(x_in, 0.0, b, w, w, h) for w, h, b in tree), cyl(x_in, 0.0, zi, p, -zi), cyl((x_in + x1) / 2, 0.0, zi, p, x1 - x_in, "x"),
            cyl(x_in, 3.5, 1.5, 0.3, 6.3, "y")]),                                    # steam line from the pad
        dict(tag="PRD-1304", label="Producer", tile=tile, name=True, name_at=(x_pr, 0.0, 2.2), parts=[
            *(box(x_pr, 0.0, b, w, w, h) for w, h, b in tree), cyl(x_pr, 0.0, zp - p / 2, p, p / 2 - zp), cyl((x_pr + 5.5 + x1) / 2, 0.0, zp, p, x1 - x_pr - 5.5, "x")]),
        dict(tag="P-1304", label="Pump (ESP)", tile=tile, name=True, parts=[cyl(x_pr + (p / 2 + 5.5) / 2, 0.0, zp, 1.0, 5.5 - p / 2, "x")]),
        dict(tag="XV-1384", label="Producer shutdown valve", tile=tile, parts=[cyl(x_pr - 3.35, 0.0, 1.5, 0.3, 6.0, "x"), box(x_pr - 3.0, 0.0, 1.1, 0.8, 0.8, 0.8)]),
        dict(tag="WP-1304", label="Steam chamber and liquid pool", name="Steam chamber", tile=tile, through=True, parts=[prism((x0 + x1) / 2, 0.0, zp, length, width, head)],
             level=dict(at=((x0 + x1) / 2, 0.0, zp), h=head, parts=[prism(0.0, 0.0, 0.0, length - 0.2, LIQUID * width, head)])),
    ]


def oil():
    out, (df, lf), (dt, lt) = [], SIZE["fwko"], SIZE["treater"]
    x_t, x_m, y_m, p = 17.0, 27.0, 6.0, 0.4              # treater, common line and LACT; pipe diameter drawn
    for k, y, to in (("A", 0.0, 1), ("B", 12.0, -1)):
        z, a, b = 1.5 + df / 2 + 0.5, lf / 2, x_t - lt / 2
        out.append(lying(f"V-2201{k}", f"FWKO {k}", f"Train {k}", 0.0, y, df, lf, level=True, more=[cyl((a + b) / 2, y, z, p, b - a, "x")]))
        a, zt, span = x_t + lt / 2, 1.5 + dt / 2, y_m - p / 2
        out.append(lying(f"V-2301{k}", f"Treater {k}", f"Train {k}", x_t, y, dt, lt, more=[
            cyl((a + x_m) / 2, y, zt, p, x_m - a, "x"), cyl(x_m, y + to * span / 2, zt, p, span, "y"), *(cyl(x_t + i * 2.0, y, 1.5 + dt, 0.7, 0.9) for i in (-1, 0, 1))]))
    z = 1.5 + dt / 2
    out.append(dict(tag="PK-2602", label="LACT, sales meter", name="LACT", tile="LACT", parts=[
        cyl((x_m - p / 2 + 30.0) / 2, y_m, z, p, 30.0 - x_m + p / 2, "x"), box(33.0, y_m, 0.0, 6.0, 7.0, 0.5), box(30.4, y_m, 0.5, 0.8, 6.0, 3.2),
        *(cyl(33.4, y_m + i * 1.4, 1.6, 0.5, 5.2, "x") for i in (-1, 0, 1)), cyl(45.5, 8.5, 1.6, p, 19.0, "x")]))          # the last one: to sales
    d, h = SIZE["slop"]
    out.append(dict(tag="XV-2604", label="LACT divert valve", tile="LACT", parts=[cyl(39.0, 3.0, 1.6, p, 6.0, "x"), box(39.0, 3.0, 1.0, 1.2, 1.2, 1.2)]))
    out.append(dict(tag="T-2701", label="Off-spec (slop) tank", name="Off-spec tank", tile=None, parts=[cyl(42.0 + d / 2, 0.0, 0.0, d, h)]))
    return out


def soft():
    out, (d, bed, h), p, pitch, z0 = [], SIZE["bed"], 0.3, 6.0, ASSUMED["skirt"]
    top, z_in, y_h = z0 + h, z0 + h + 0.8, 3.0           # vessel top, inlet line, headers behind the beds
    for i, k in enumerate("ABCD"):
        x, tile, zb = i * pitch, f"Bed {k}  V-4401{k}" if k in "CD" else None, z0 + 0.6      # the station has beds C and D only; zb: underside of the resin
        out.append(dict(tag=f"V-4401{k}", label=f"WAC bed {k}", name=f"Bed {k}", tile=tile, parts=[
            cyl(x, 0.0, z0, d, h), cyl(x, 0.0, zb - 0.12, d + 0.3, 0.12), cyl(x, 0.0, 0.5, p, z0 - 0.5), cyl(x, (y_h - p / 2) / 2, 0.5, p, y_h - p / 2, "y"), cyl(x, y_h, 0.5, p, pitch, "x")],
            level=dict(at=(x, 0.0, zb + bed), d=LIQUID * d, h=-bed)))                           # grows downwards: the used part of the resin, from the inlet side
        out.append(dict(tag=f"FIC-4411{k}", label=f"Service flow of bed {k}", tile=tile, parts=[
            cyl(x, 0.0, top, p, z_in - top), cyl(x, (y_h - p / 2) / 2, z_in, p, y_h - p / 2, "y"), cyl(x, y_h, z_in, p, pitch, "x"), box(x, 1.4, z_in - 0.4, 0.8, 0.8, 0.8)]))
    x = 4 * pitch + 1.5
    out.append(dict(tag="PK-4402", label="Acid and caustic regeneration package", name="Regeneration", tile=None, parts=[
        box(x, 0.0, 0.0, 5.4, 3.0, 0.4), *(cyl(x + i * 1.3, 0.0, 0.4, 2.0, 3.0) for i in (-1, 1))]))
    return out


def glycol():
    cooler, pitch, n, p = "Air cooler EA-6503", 4.2, 6, 0.5
    out, x_end, z = [], 27.0, 4.5
    for i, k in enumerate("ABCDEF"):
        x = i * pitch
        out.append(dict(tag=f"EA-6503{k}", label=f"Glycol air cooler, bay {k}", tile=cooler, name="Air cooler" if k == "C" else False, parts=[
            box(x, 5.0, 4.0, 4.0, 10.0, 1.0), *(cyl(x, y, 5.0, 3.5, 0.7) for y in (2.6, 7.4)), *(box(x + a, y, 0.0, 0.25, 0.25, 4.0) for a in (-1.8, 1.8) for y in (0.2, 9.8))]))
    for tag, label, name, y in (("TIC-6503", "Glycol supply", "Supply", -p / 2), ("TI-6504", "Glycol return", False, 10.0 + p / 2)):
        out.append(dict(tag=tag, label=label, name=name, tile=cooler, parts=[cyl((x_end - 2.0) / 2, y, z, p, x_end + 2.0, "x")]))
    out.append(lying("E-6504", "Trim heater", "Trim heater E-6504", x_end + 2.5, -p / 2, 1.2, 5.0, z0=z - 0.6))
    d, length = SIZE["expansion"]
    out.append(dict(lying("V-6501", "Glycol expansion drum", None, x_end + 5.0, 5.0, d, length, z0=3.0), name="Drum"))
    y = 10.0 + p / 2
    for k, x, a, b in (("A", 28.5, 27.0, 30.0), ("B", 31.5, 30.0, 33.0), ("C", 34.5, 33.0, 34.75)):
        out.append(dict(tag=f"P-6502{k}", label=f"Glycol pump {k}", tile=None, name="Pumps" if k == "B" else False, parts=[
            box(x, y, 0.0, 1.4, 3.0, 0.4), cyl(x, y, 1.0, 1.2, 0.8, "y"), cyl(x, y - 1.0, 1.0, 0.8, 1.0, "y"), cyl(x, y, 1.0, 0.3, z - 1.0), cyl((a + b) / 2, y, z, p, b - a, "x")]))
    out.append(dict(tag="TI-6001", label="Ambient temperature", name="Ambient", tile=None, parts=[cyl(-7.0, 2.0, 0.0, 0.25, 8.0), box(-7.0, 2.0, 8.0, 0.8, 0.8, 0.8)]))
    return out


MODELS = {"steam": steam, "well": well, "oil": oil, "soft": soft, "glycol": glycol}


def layout(model="steam"):
    return MODELS[model]()


def nodes(model):
    """Every node name the model file must have."""
    return {n for it in layout(model) for n in (it["tag"], *([it["tag"] + ("_fill" if "parts" in it["level"] else "_level")] if it.get("level") else []))}


def volume(part):
    """m3 of a part."""
    s = part["size"]
    return math.pi / 4 * s[0] ** 2 * s[1] if part["kind"] == "cyl" else s[0] * s[1] * s[2] * (0.5 if part["kind"] == "prism" else 1.0)


def liquid_kg(item, rho):
    """Water drawn in a vessel at 100 %, kg: for the check against the model's span."""
    lv = item["level"]
    return math.pi / 4 * lv["d"] ** 2 * abs(lv["h"]) * rho


# ---------------------------------------------------------------------- what the page shows now
def scene(model, val, alarms):
    """val: tag -> (state, level % or None, text), one per item of the layout."""
    on = {ALARM_ITEM[a["tag"]] for a in alarms if a["active"] and a["tag"] in ALARM_ITEM}
    items = []
    for it in layout(model):
        state, level, text = val[it["tag"]]
        name = it.get("name")
        items.append(dict(tag=it["tag"], label=it["label"], tile=it["tile"], name=it["label"] if name is True else name or "", name_at=it.get("name_at"), through=bool(it.get("through")),
                          state=state, text=text, alarm=it["tag"] in on, level=None if level is None else round(min(100.0, max(0.0, float(level))), 1)))
    return dict(model=model, view=VIEW[model], items=items)


def steam_scene(st, row, alarms):
    """st: the steam section; row: the last record; alarms: the session's alarm list."""
    val = {}
    for i in range(N_OTSG):
        n = i + 1
        val[f"H-5{n}01"] = (st.state[i], None, f"{3.6 * row[f'w_steam{n}_kgs']:,.0f} t/h steam")
        val[f"V-5{n}04"] = ("NORMAL", row[f"lvl_sep{n}_pct"], f"level {row[f'lvl_sep{n}_pct']:.0f} %")
    val["PIC-5601"] = ("NORMAL", None, f"{row['P_hdr_kPag']:,.0f} kPag")
    for k in range(N_PAD):
        val[f"FI-56{k + 11}"] = ("NORMAL", None, f"{3.6 * row[f'w_pad{k + 1}_kgs']:,.0f} t/h")
    val["V-5701"] = ("NORMAL", row["lvl_fd_pct"], f"level {row['lvl_fd_pct']:.0f} %")
    val["XV-5783"] = ("OPEN" if st.xv_open else "CLOSED by SIF-5781", None, "")
    return scene("steam", val, alarms)


SHORT = 0.02                                             # the chamber takes a colour when more than this share of the injected steam takes the short path


def well_scene(w, row, alarms, pre="wp1304_"):
    """w: the well pair. Pool depth and short circuit are model values; a real well has no instrument for them."""
    r = {k: float(row[pre + k]) for k in ("subcool_C", "wellhead_temp_C", "esp_speed_Hz", "motor_temp_C", "pool_depth_m", "w_inj_kgs", "f_sc")}
    return scene("well", {
        "INJ-1304": ("NORMAL", None, f"{3.6 * r['w_inj_kgs']:.1f} t/h steam"),
        "PRD-1304": ("NORMAL", None, f"subcool {r['subcool_C']:.1f} °C, wellhead {r['wellhead_temp_C']:.0f} °C"),
        "P-1304": ("ESP TRIPPED" if w.tripped else "RUNNING", None, f"{r['esp_speed_Hz']:.0f} Hz, motor {r['motor_temp_C']:.0f} °C"),
        "XV-1384": ("CLOSED by SIF-1384" if w.tripped else "OPEN", None, ""),
        "WP-1304": ("STEAM SHORT CIRCUIT" if r["f_sc"] > SHORT else "NORMAL", 100 * r["pool_depth_m"] / (w.h0 + w.Hh),
                    f"pool {r['pool_depth_m']:.1f} m deep, {100 * r['f_sc']:.0f} % of the steam takes the short path (model values, no instrument)"),
    }, alarms)


def oil_scene(oil, row, alarms):
    val = {}
    for k in "AB":
        val[f"V-2201{k}"] = ("IN SERVICE", row[f"oil_lic_pct_{k}"], f"interface {row[f'oil_lic_pct_{k}']:.0f} %, water in oil {row[f'oil_wc_pct_{k}']:.1f} %")
        val[f"V-2301{k}"] = ("IN SERVICE", None, f"grid {row[f'oil_grid_kV_{k}']:.1f} kV, BS&W {row[f'oil_bsw_pct_{k}']:.2f} %")
    to = "DIVERTED" if oil.diverted else "TO SALES"
    val["PK-2602"] = (to, None, f"BS&W {row['oil_lact_bsw_pct']:.2f} %")
    val["XV-2604"] = ("DIVERTED to T-2701" if oil.diverted else "TO SALES", None, "")
    val["T-2701"] = ("NORMAL", None, "its level is not in the model")
    return scene("oil", val, alarms)


def soft_scene(beds, state_of, regen, alarms):
    """beds: {"C": WacBed, "D": WacBed}; state_of(k): the state on the tile; regen: the beds in regeneration."""
    val = {"PK-4402": ("REGENERATION of bed " + ", ".join(regen) if regen else "READY", None, "")}
    for k in "ABCD":
        b = beds.get(k)
        val[f"V-4401{k}"] = (state_of(k), 100 * b.x, f"{100 * b.x:.0f} % of capacity used, outlet {b.reading:.2f} mg/L") if b else ("NOT IN THE MODEL", None, "")
        val[f"FIC-4411{k}"] = ("NORMAL", None, f"{b.flow_m3d if b.in_service else 0.0:,.0f} m³/d") if b else ("NOT IN THE MODEL", None, "")
    return scene("soft", val, alarms)


def glycol_scene(g, row, alarms):
    frozen = 100 * row["gly_frozen_frac"]
    fans = "FANS STOPPED" if g.fans_off else "PARTLY FROZEN" if frozen >= 1 else "RUNNING"
    val = {f"EA-6503{k}": (fans, None, f"fans {100 * row['gly_fan_u']:.0f} %, frozen {frozen:.0f} %") for k in "ABCDEF"}
    if g.bypass and not g.fans_off:
        val["EA-6503A"] = ("SECTION BYPASSED", None, val["EA-6503A"][2])
    val["TIC-6503"] = ("NORMAL", None, f"{row['gly_T_supply_C']:.1f} °C")
    val["TI-6504"] = ("NORMAL", None, f"{row['gly_T_return_C']:.1f} °C")
    val["E-6504"] = ("ON" if g.heater_on else "OFF", None, f"{row['gly_heater_kW']:,.0f} kW")
    val["V-6501"] = ("NORMAL", None, "its level is not in the model")
    for k in "ABC":
        val[f"P-6502{k}"] = ("NORMAL", None, f"{row['gly_glycol_flow_m3h']:,.0f} m³/h, all pumps together")
    val["TI-6001"] = ("NORMAL", None, f"{row['gly_T_ambient_C']:.1f} °C")
    return scene("glycol", val, alarms)
