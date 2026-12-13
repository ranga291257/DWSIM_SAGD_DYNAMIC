"""The stories told by tools/make_live_video.py, one per scenario of the operator station.

A story is a list of beats and a narration. A beat: (key, gestures, plant time at its end in minutes from the event, or
None when the plant stands still). Gestures:
  ("move", id)        pointer to an element of the page        ("click", id)      a ring where it clicks
  ("type", id, text)  the operator types into a field          ("cmd", {...})     the command the button sends
  ("zoom", id|None)   zoom on an element, or back out          ("box", id|None)   outline an element
  ("hold", s)         keep still                               ("rects",)         read again where the buttons are
  ("card",)           the debrief picture
The narration is a function of the facts F, which the renderer collects by playing the story once without pictures, so no
figure is typed here. F raises an error when a story claims an alarm the run did not raise.
"""
EVENT = 300                                              # the event comes 5 min after the start of the session, s


COLOUR = ((("TRIP", "CLOSED", "DIVERT", "STOPPED"), "red"), (("PURGE", "REGEN", "SHORT CIRCUIT", "FROZEN"), "orange"), (("FIRING", "STANDBY", "OFF", "BYPASSED"), "amber"), (("",), "grey"))      # STATE in pf/exercise_live.html


class F:
    """What the run without pictures found."""

    def __init__(self, session):
        self.s, self.at, self.first, self.df, self.idle = session, {}, None, None, None      # first: the first attempt; idle: the same, continued to the end

    def row(self, key, col, d=0):
        return f"{self.at[key]['row'][col]:,.{d}f}"

    def active(self, key):
        return self.at[key]["active"]

    def alarm(self, key, tag, kind, what="t_on"):
        """Time of an alarm as known at the end of beat `key`, as 'T+12 min'."""
        hit = [a for a in self.at[key]["alarms"] if a["tag"] == tag and a["kind"] == kind]
        if not hit:
            raise ValueError(f"the story names {tag} {kind}, which the run did not raise by the end of '{key}'")
        return f"T+{round((hit[-1][what] - EVENT) / 60)} min"

    def none(self, key, text="no alarm has been raised"):
        if self.at[key]["alarms"]:
            raise ValueError(f"the story says no alarm by '{key}', the run raised {self.at[key]['alarms']}")
        return text

    def ext(self, col, how, d=0, frame=None):
        """(value, minute) of the lowest or highest value after the event, in the final run or in `frame` (self.first: no action)."""
        df = self.df if frame is None else frame
        df = df[df["t_s"] >= EVENT]
        k = df[col].idxmin() if how == "min" else df[col].idxmax()
        return f"{df[col][k]:,.{d}f}", f"T+{(df['t_s'][k] - EVENT) / 60:.0f} min"

    def event(self, key, words):
        hit = [t for t, _u, x in self.at[key]["events"] if words in x]
        if not hit:
            raise ValueError(f"the story names the event '{words}', which the run did not have by '{key}'")
        return f"T+{round((hit[-1] - EVENT) / 60)} min"

    def look(self, key, text, **want):
        """`text`, if the 3D picture at the end of beat `key` is as told. want: item tag with _ for - -> "red", "orange", "amber" or "grey"."""
        for tag, colour in want.items():
            it = self.at[key]["scene"][tag.replace("_", "-")]
            rule = "red" if it["alarm"] else next(c for words, c in COLOUR if any(w in it["state"] for w in words))
            if rule != colour:
                raise ValueError(f"the story says {tag} is {colour} at '{key}', the picture has it {rule} ({it['state']}, alarm {it['alarm']})")
        return text

    def lim(self, tag, kind):
        return f"{self.s.spec.lim(self.s, tag, kind):g}"


# ---------------------------------------------------------------------- gestures used by every story
def form(fid, values, **cmd):
    """Zoom on a form, type the values that change, press its button. values: {field: text}."""
    out = [("zoom", f"f_{fid}"), ("box", f"f_{fid}")]
    for name, text in values.items():
        out += [("move", f"i_{fid}_{name}"), ("hold", 0.6), ("click", f"i_{fid}_{name}"), ("type", f"i_{fid}_{name}", str(text)), ("hold", 0.9)]
    return out + [("move", f"b_{fid}"), ("hold", 0.8), ("click", f"b_{fid}"), ("cmd", dict(cmd=fid, **cmd)), ("hold", 2.5)]


def button(tile, cmd, **args):
    """Press a button on an equipment tile. tile: its number on the page, from 1."""
    bid = f"t{tile}_{cmd}"
    return [("rects",), ("zoom", "tiles"), ("box", "tiles"), ("move", bid), ("hold", 0.8), ("click", bid), ("cmd", dict(cmd=cmd, **args)), ("hold", 2.5)]


SEE3D = [("rects",), ("zoom", "scenecard"), ("box", "scenecard"), ("move", "scenecard"), ("hold", 3.0)]      # the 3D picture of the plant (python tools/build_scene3d.py)
TOUR3 = ("tour3", [("move", "scenecard"), ("box", "scenecard"), ("hold", 3.0), ("box", None)], -0.1)
BACK = [("box", None), ("zoom", None), ("move", "c0")]
TOUR1 = ("tour1", [("move", "c0"), ("hold", 2.5), ("move", "tiles"), ("hold", 2.0)], -0.7)


def tour2(panel):
    return ("tour2", [("move", panel), ("box", panel), ("hold", 3.0), ("box", "alarmcard"), ("move", "alarmcard"), ("hold", 2.5), ("box", None)], -0.3)


def again(minute):
    return [("replay", [*BACK[:2], ("move", "replay"), ("hold", 0.6), ("click", "replay"), ("cmd", dict(cmd="replay")), ("hold", 2.5)], None),
            ("again", [("move", "c0")], minute)]


DEBRIEF = [("debrief", [*BACK[:2], ("move", "debrief"), ("hold", 0.6), ("click", "debrief"), ("cmd", dict(cmd="debrief")), ("hold", 2.5)], None),
           ("compare", [("card",)], None), ("result", [], None)]
REPLAY_TEXT = "The instructor now clicks Replay from event. The plant goes back to the moment of the event."
COMPARE_TEXT = ("This plot compares the two runs you have just seen. The grey dashed line is the first run, where nobody acts, continued to the same end time. "
                "The blue line is the run after the replay, where the operator acts. The red dotted lines are the limits.")
DEBRIEF_TEXT = "The instructor clicks Debrief. The session is written to file with its journal."
MODEL = "All values are from the plant model, not from a real plant."


# ---------------------------------------------------------------------- SCN-101
B101 = [TOUR1, tour2("f_pad"), TOUR3, ("normal", [], 0),
        ("trip", [("move", "tiles")], 3), ("trip2", [("move", "alarmcard")], 6), ("see3d", SEE3D, None), ("wait", BACK, 25), *again(6),
        ("act", [("zoom", "f_pad"), ("box", "f_pad"), ("move", "i_pad_pct"), ("hold", 0.8), ("click", "i_pad_pct"), ("type", "i_pad_pct", "88"), ("hold", 1.5),
                 ("move", "i_pad_minutes"), ("hold", 2.0), ("move", "b_pad"), ("hold", 0.8), ("click", "b_pad"), ("cmd", dict(cmd="pad", pct=88, minutes=10)), ("hold", 3.0)], None),
        ("ramp", [("hold", 1.0)], 10), ("effect", BACK, 20), ("recover", [], 85),
        ("cool", button(3, "cooling", unit=3), 90), ("purge", button(3, "purge", unit=3), 100), ("light", button(3, "light", unit=3), 108),
        ("see3d2", SEE3D, None), ("firing", BACK, 131),
        ("padback", [*form("pad", dict(pct=100, minutes=30), pct=100, minutes=30), *BACK[:2]], None),
        ("end", [("move", "c0")], 170), *DEBRIEF]


def n101(f):
    p = "P_hdr_kPag"
    low, t_low = f.ext(p, "min")
    if abs(f.idle[p].iloc[-1] - f.idle[p].min()) > 20:
        raise ValueError("the story says the header stays at its lowest value with no action; it does not")
    after = f.df[f.df["t_s"] >= EVENT + 100 * 60][p]
    if sum("-> TRIPPED" in x for _t, _u, x in f.at["end"]["events"]) != 1:
        raise ValueError("a second trip: the restart did not go as told")
    back = f.df[(f.df["t_s"] > EVENT + 20 * 60) & (f.df[p] >= 9500 - 120)]["t_s"].iloc[0]      # within 1 % of span of the set point

    def header_low(key):                                 # what makes the header red in the 3D picture
        return any(a["tag"] == "PIC-5601" and a["kind"] == "L" and a["active"] for a in f.at[key]["alarms"])
    if not header_low("see3d"):
        raise ValueError("the story shows a red header at 'see3d', but PIC-5601 L is not active there")
    if "-> FIRING" not in [x for _t, u, x in f.at["see3d2"]["events"] if u == "OTSG-3"][-1]:
        raise ValueError("the story shows OTSG-3 firing up at 'see3d2', the run has it in another state")
    return {
        "tour3": "At the bottom right is a 3D picture of the steam plant. It is schematic. It is not the site layout.",
        "see3d": "The 3D picture shows the same. OTSG-3 is red: it has tripped. The steam header is red too. "
                 f"Its pressure has been below the low alarm limit since {f.alarm('see3d', 'PIC-5601', 'L')}.",
        "see3d2": "In the 3D picture, OTSG-3 is now amber: it is firing up. "
                  + ("The header is still red: its pressure is below the low alarm limit." if header_low("see3d2") else "The header is grey again: its low pressure alarm has cleared."),
        "tour1": "This is the operator station for a steam generator trip. On the left are four trends, and below them the five steam generators.",
        "tour2": "On the right is the operator's panel for the pad steam set points. Below it are the alarms and the events.",
        "normal": f"The plant model starts in normal operation. The header is at {f.row('start', p)} kPag, with {f.row('start', 'w_pad_total_th')} t/h of steam going to six pads.",
        "trip": "OTSG-3 loses its flame. The other four units raise their firing towards their limit of 112 %.",
        "trip2": f"It is not enough. At T+6 min the header is at {f.row('trip2', p)} kPag, and {f.active('trip2')} alarms are active.",
        "wait": f"In this first attempt, the operator does nothing. The header keeps falling. At T+25 min it is at {f.row('wait', p)} kPag.",
        "replay": REPLAY_TEXT, "again": "The same upset develops again.",
        "act": "At T+6 min, the operator acts. The pad steam target is typed in: 88 %. The ramp stays at 10 min. Then the operator clicks Apply.",
        "ramp": "The page confirms the action. The set point is now moving down to 88 %.",
        "effect": f"The pad steam flow follows its set point down. The header reaches its lowest value, {low} kPag, at {t_low}, and turns.",
        "recover": f"The header climbs back. It is back within 1 % of its set point at T+{(back - EVENT) / 60:.0f} min.",
        "cool": "Now the restart of OTSG-3. At T+85 min the operator clicks Full cooling flow. "
                f"The pass flow goes back to {f.at['cool']['row']['w_bfw3_kgs'] * 0.9:.0f} t/h per pass.",
        "purge": "At T+90 min the operator clicks Purge.",
        "light": "At T+100 min the operator clicks Light off. The burner lights. The separator level trip of this unit is on start-up override.",
        "firing": f"The firing ramps up over 30 min. OTSG-3 is back at load at {f.event('firing', 'FIRING -> RUNNING')}.",
        "padback": "With five units running, the operator sets the pad steam back to 100 %, over 30 min.",
        "end": f"After the light-off the header stays between {after.min():,.0f} and {after.max():,.0f} kPag. "
               f"At T+170 min the pads take {f.row('end', 'w_pad_total_th')} t/h, and there was no second trip.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With the pad steam cut at T+6 min, the lowest header pressure was {low} kPag. With no action it fell to {f.ext(p, 'min', frame=f.idle)[0]} kPag and stayed there. {MODEL}",
    }


# ---------------------------------------------------------------------- SCN-102
B102 = [TOUR1, tour2("f_esp"), TOUR3, ("normal", [], 0), ("develop", [("move", "c0")], 11), ("wait", [("move", "c2")], 31), ("wait2", [("move", "tiles")], 45), ("see3d", SEE3D, None), *again(11),
        ("act", form("esp", dict(hz=38), hz=38), 15), ("act2", form("steam", dict(pct=65), pct=65), 18),
        ("effect", BACK, 40), ("recover", [], 75),
        ("steam", form("steam", dict(pct=100), pct=100), 90), ("speed", form("esp", dict(hz=47), hz=47), 120),
        ("auto", button(1, "auto"), 123), ("end", BACK, 200), ("see3d2", SEE3D, None), *DEBRIEF]


def n102(f):
    s, wh = "wp1304_subcool_C", "wp1304_wellhead_temp_C"
    hi, t_hi = f.ext(wh, "max")
    if any("tripped" in x for _t, _u, x in f.at["end"]["events"]):
        raise ValueError("the pump tripped in the run with action")
    pool = [f.at[k]["row"]["wp1304_pool_depth_m"] for k in ("start", "see3d", "see3d2")]
    if pool[1] < pool[0] + 1 or abs(pool[2] - pool[0]) > 0.5:
        raise ValueError(f"the story says the pool rises after the trip and ends near normal; it went from {pool[0]:.1f} to {pool[1]:.1f}, and to {pool[2]:.1f} m")
    return {
        "tour3": "At the bottom right is a 3D picture of the well pair, cut open below ground. It is schematic and not to scale. The blue part is the liquid above the producer.",
        "see3d": f.look("see3d", "The 3D picture shows the same. The producer and the pump are red: the pump has tripped, and the well is shut in. "
                        "Nothing is pumped out, so the liquid fills the steam chamber. In the model this takes minutes; in a real well it is slower.", PRD_1304="red", P_1304="red", XV_1384="red", INJ_1304="grey"),
        "see3d2": f.look("see3d2", "In the 3D picture the wells and the chamber are grey again, and the liquid is back near its normal depth.", PRD_1304="grey", P_1304="grey", XV_1384="grey", WP_1304="grey"),
        "tour1": "This is the operator station for a steam short circuit at one well pair. On the left are four trends of the well. Below them is the well pair itself.",
        "tour2": "On the right are the operator's controls: the pump speed, the injection steam, and the pump restart. Below them are the alarms.",
        "normal": f"The well starts in normal operation. The subcool is {f.row('start', s, 1)} °C, and the pump runs at {f.row('start', 'wp1304_esp_speed_Hz')} Hz.",
        "develop": f"Steam now finds a short path from the injector to the producer. The subcool falls. Its low alarm comes at {f.alarm('develop', 'TDIC-1364', 'L')}.",
        "wait": f"In this first attempt, the operator does nothing. The subcool control slows the pump, but the wellhead heats up to {f.ext(wh, 'max', frame=f.first)[0]} °C.",
        "wait2": f"At {f.event('wait2', 'tripped')} the high temperature trip stops the pump. The well no longer produces.",
        "replay": REPLAY_TEXT, "again": "The same upset develops again, up to the low subcool alarm.",
        "act": "At T+11 min, the operator acts. A pump speed of 38 Hz is typed in. Then the operator clicks Set speed. The subcool control goes to manual.",
        "act2": "At T+15 min, the operator cuts the injection steam of this well to 65 %, and clicks Apply.",
        "effect": f"The wellhead temperature reaches {hi} °C at {t_hi}, below the trip limit of {f.lim('TT-1394', 'HH')}, and turns. The subcool comes back.",
        "recover": f"The pump keeps running. At T+75 min the subcool is {f.row('recover', s)} °C.",
        "steam": "The short circuit has almost closed. The operator puts the injection steam back to 100 %.",
        "speed": "At T+90 min, the operator sets the pump speed back to 47 Hz.",
        "auto": "At T+120 min, the operator clicks Subcool control to auto.",
        "end": f"The well is back in normal operation. At T+200 min the subcool is {f.row('end', s, 1)} °C, with {'no alarm' if not f.active('end') else str(f.active('end')) + ' alarms'} active.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With action, the highest wellhead temperature was {hi} °C and the pump kept running. With no action, the pump tripped. {MODEL}",
    }


# ---------------------------------------------------------------------- SCN-103
B103 = [TOUR1, tour2("f_dose"), TOUR3, ("normal", [], 0), ("develop", [("move", "c1")], 40), ("wait", [("move", "c2")], 75), ("wait2", [("move", "alarmcard")], 130), ("see3d", SEE3D, None), *again(40),
        ("act", form("dose", dict(pct=142), pct=142), None), ("act2", form("temp", dict(degc=135), degc=135), 45),
        ("effect", [("box", None), ("zoom", None), ("move", "c2")], 100), ("see3d2", SEE3D, None), ("recover", BACK, 170),
        ("back", form("dose", dict(pct=100), pct=100), None), ("back2", form("temp", dict(degc=130), degc=130), 175), ("end", BACK, 260), *DEBRIEF]


def n103(f):
    wc, b = "oil_wc_pct_A", "oil_bsw_pct_A"
    hi, t_hi = f.ext(b, "max", 2)
    return {
        "tour3": "At the bottom right is a 3D picture of the two treating trains. It is schematic. The blue part in the first separators is the water, up to the interface.",
        "see3d": f.look("see3d", "The 3D picture shows how far the upset has come. The separator and the treater of train A are red, and so is the sales meter. Train B is grey: it is not affected.",
                        V_2201A="red", V_2301A="red", PK_2602="red", V_2201B="grey", V_2301B="grey"),
        "see3d2": f.look("see3d2", "In the 3D picture nothing is red this time. The upset has stayed in train A.", V_2201A="grey", V_2301A="grey", PK_2602="grey", V_2201B="grey", V_2301B="grey"),
        "tour1": "This is the operator station for an interface upset in oil treating. On the left are four trends. Below them are the two treating trains and the sales meter.",
        "tour2": "On the right are the operator's controls for train A: the demulsifier dose and the treating temperature. Below them are the alarms.",
        "normal": f"The plant starts in normal operation. The oil leaving the first separator holds {f.row('start', wc)} % water, and the treated oil {f.row('start', b, 2)} % water and solids.",
        "develop": f"Fines arrive at train A and stabilise the emulsion. The water in the oil climbs slowly. At T+40 min it is {f.row('develop', wc)} %, and {f.none('develop')}.",
        "wait": f"In this first attempt, the operator does nothing. The water cut alarm comes at {f.alarm('wait', 'AI-2207A', 'H')}, and the treater alarm at {f.alarm('wait', 'AI-2308A', 'H')}.",
        "wait2": f"At {f.alarm('wait2', 'AT-2603', 'H')} the oil at the sales meter is also in alarm.",
        "replay": REPLAY_TEXT, "again": "The same upset develops again. This time the operator watches the trend and does not wait for an alarm.",
        "act": "At T+40 min, the operator raises the demulsifier dose to 142 % of normal, and clicks Apply.",
        "act2": "Then the treating temperature goes from 130 to 135 °C.",
        "effect": f"The water in the oil comes down. The treated oil reaches {hi} % at {t_hi}, below its alarm limit of {f.lim('AI-2308A', 'H')} %.",
        "recover": "The fines stop arriving and wash out of the vessel.",
        "back": "At T+170 min, the operator puts the demulsifier dose back to 100 %.",
        "back2": "And the temperature back to 130 °C.",
        "end": f"At T+260 min the treated oil is at {f.row('end', b, 2)} %. In this run, {f.none('end', 'no alarm was raised at all')}.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With early action the treated oil peaked at {hi} %. With no action it reached {f.ext(b, 'max', 2, f.idle)[0]} %. "
                  f"The model does not give the high interface level alarm that the scenario description expects. {MODEL}",
    }


# ---------------------------------------------------------------------- SCN-104
B104 = [TOUR1, tour2("f_grid"), TOUR3, ("normal", [], 0), ("develop", [("move", "alarmcard")], 10), ("wait", [("move", "c2")], 58), ("wait2", [("move", "c2")], 80), ("see3d", SEE3D, None), *again(20),
        ("act", form("grid", dict(kv=18), kv=18), 25), ("effect", [("box", None), ("zoom", None), ("move", "c1")], 56),
        ("divert", button(3, "divert"), 65), ("see3d2", SEE3D, None), ("peak", [("box", None), ("zoom", None), ("move", "c2")], 90),
        ("sales", button(3, "sales"), 95), ("end", BACK, 150), *DEBRIEF]


def n104(f):
    b, la = "oil_bsw_pct_B", "oil_lact_bsw_pct"
    hi, t_hi = f.ext(la, "max", 2)
    if f.idle[la].max() <= float(f.lim("AT-2603", "HH")):
        raise ValueError("the story says the sales oil passes its high-high limit with no action; it does not")
    return {
        "tour3": "At the bottom right is a 3D picture of the two treating trains, the sales meter, and the off-spec tank. It is schematic. It is not the site layout.",
        "see3d": f.look("see3d", "The 3D picture shows the same. Treater B is red, and so is the sales meter. Treater A is grey: its oil is good.", V_2301B="red", PK_2602="red", V_2301A="grey", XV_2604="grey"),
        "see3d2": f.look("see3d2", "In the 3D picture, the divert valve is now red: the oil goes to the off-spec tank. Treater B is grey again.", XV_2604="red", PK_2602="red", V_2301B="grey"),
        "tour1": "This is the operator station for a treater grid fault. On the left are four trends. Below them are the two treating trains and the sales meter.",
        "tour2": "On the right is the operator's control for the grid voltage of treater B. Below it are the alarms.",
        "normal": f"The plant starts in normal operation. The grid is at {f.row('start', 'oil_grid_kV_B')} kV, and the treated oil holds {f.row('start', b, 2)} % water and solids.",
        "develop": f"The grid voltage of treater B falls to 6 kV, and the low voltage alarm comes at once. At {f.alarm('develop', 'AI-2308B', 'H')} the oil from treater B is in alarm.",
        "wait": f"In this first attempt, the operator does nothing. The sales meter sees the bad oil only after a delay. Its high alarm comes at {f.alarm('wait', 'AT-2603', 'H')}.",
        "wait2": f"At {f.alarm('wait2', 'AT-2603', 'HH')} it passes the high-high limit of {f.lim('AT-2603', 'HH')} %. This oil must not go to sales.",
        "replay": REPLAY_TEXT, "again": "The same fault comes again.",
        "act": "At T+20 min, the operator resets the grid. 18 kV is typed in. Then the operator clicks Set.",
        "effect": f"Treater B recovers. But the bad oil already made is still on its way to the sales meter. The high alarm comes at {f.alarm('effect', 'AT-2603', 'H')}.",
        "divert": "The operator clicks Divert to off-spec tank. This is a precaution.",
        "peak": f"The oil at the meter peaks at {hi} % at {t_hi}, below the high-high limit, and comes down. The alarm clears at {f.alarm('peak', 'AT-2603', 'H', 't_rtn')}.",
        "sales": "At T+90 min, the operator clicks Back to sales.",
        "end": f"At T+150 min the oil at the meter is at {f.row('end', la, 2)} %.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With the grid reset at T+20 min, the sales oil peaked at {hi} %. With no action it reached {f.ext(la, 'max', 2, f.idle)[0]} %, above the high-high limit. "
                  f"In the model, the diversion changes no tank level. {MODEL}",
    }


# ---------------------------------------------------------------------- SCN-105
B105 = [TOUR1, ("tour2", [("rects",), ("move", "tiles"), ("box", "tiles"), ("hold", 3.0), ("box", "alarmcard"), ("move", "alarmcard"), ("hold", 2.5), ("box", None)], -0.3),
        TOUR3, ("normal", [], 0), ("develop", [("move", "c2")], 10), ("wait", [("move", "c0")], 30), ("wait2", [], 60), ("see3d", SEE3D, None), *again(10),
        ("act", button(2, "bed_in", bed="D"), None), ("act2", button(1, "bed_out", bed="C"), None), ("act3", button(1, "bed_regen", bed="C"), 14), ("see3d2", SEE3D, None),
        ("effect", BACK, 60), ("recover", [], 95), ("end", [("rects",), ("move", "tiles"), ("box", "tiles"), ("hold", 2.0)], 100), *DEBRIEF]


def n105(f):
    c, d = "wac_C_hardness", "wac_D_hardness"
    if f.at["see3d"]["scene"]["V-4401C"]["level"] < 100:
        raise ValueError("the story says bed C is used up at 'see3d'; it is not")
    return {
        "tour3": "The 3D picture shows four beds. It is schematic. Beds C and D are in the model. The blue part is the share of the resin that is used up, from the top down.",
        "see3d": f.look("see3d", "In the 3D picture, bed C is red, and it is blue all the way down: its resin is used up. Bed D is amber: it is on standby.", V_4401C="red", V_4401D="amber", PK_4402="grey"),
        "see3d2": f.look("see3d2", "In the 3D picture, bed C is orange, with the regeneration package: the resin is being regenerated. Bed D is grey: it is in service.", V_4401C="orange", PK_4402="orange", V_4401D="grey"),
        "tour1": "This is the operator station for the water softeners. On the left are three trends. Below them are two softener beds.",
        "tour2": "The operator works with the buttons on each bed: put in service, take out of service, and regenerate. On the right are the alarms.",
        "normal": f"Bed C is in service, late in its run, at {f.row('start', 'wac_C_load_pct')} % of its capacity. Bed D is fresh, and on standby.",
        "develop": f"The resin of bed C begins to foul and loses capacity. At T+10 min the hardness after bed C is {f.row('develop', c, 2)} mg/L, up from {f.row('start', c, 2)}.",
        "wait": f"In this first attempt, the operator does nothing. The hardness alarm comes at {f.alarm('wait', 'AT-4410C', 'H')}.",
        "wait2": f"The bed breaks through. At T+60 min the hardness is {f.row('wait2', c, 1)} mg/L. The bed removes nothing any more.",
        "replay": REPLAY_TEXT, "again": "The same fouling begins again. The operator sees the hardness rise, before the alarm.",
        "act": "First, the operator puts the fresh bed D in service.",
        "act2": "Then bed C is taken out of service. The station refuses this step while no other bed is in service.",
        "act3": "Last, the operator clicks Regenerate on bed C.",
        "effect": f"Bed D now makes the soft water, at {f.row('effect', d, 2)} mg/L. The reading of bed C stands still, because no water flows through it.",
        "recover": f"The regeneration takes 82 min. It is complete at {f.event('recover', 'Regeneration complete')}.",
        "end": f"Bed C is ready on standby. In this run, {f.none('end', 'no alarm was raised')}.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With action, the hardness never passed {f.ext(c, 'max', 2)[0]} mg/L. With no action it reached {f.ext(c, 'max', 1, f.idle)[0]}. "
                  f"In the model, hard water has no effect on the steam generators. {MODEL}",
    }


# ---------------------------------------------------------------------- SCN-106
B106 = [TOUR1, tour2("f_heater"), TOUR3, ("normal", [], 0), ("develop", [("move", "c2")], 30), ("wait", [("move", "c0")], 70), ("see3d", SEE3D, None), ("limit", [("box", None), ("zoom", None), ("move", "c3"), ("hold", 1.5)], None), *again(20),
        ("act", form("heater", dict(sp=75), sp=75), 25), ("effect", BACK, 70), ("see3d2", SEE3D, None), ("recover", BACK, 130),
        ("off", button(2, "heater_off"), 135), ("end", BACK, 200), *DEBRIEF]


def n106(f):
    t, a = "gly_T_supply_C", "gly_T_ambient_C"
    if f.ext("gly_frozen_frac", "max", 3, f.first)[0] != "0.000":
        raise ValueError("the cooler froze: the story says it does not")
    return {
        "tour3": "At the bottom right is a 3D picture of the glycol loop: the six bays of the air cooler, the trim heater, and the pumps. It is schematic.",
        "see3d": f.look("see3d", "In the 3D picture, the air cooler is grey: it is running, and it is not frozen. The trim heater is amber: it is off.", EA_6503A="grey", TIC_6503="grey", E_6504="amber"),
        "see3d2": f.look("see3d2", "In the 3D picture, the trim heater is now grey: it is on.", E_6504="grey", EA_6503A="grey"),
        "tour1": "This is the operator station for the glycol loop in a cold snap. On the left are four trends. Below them are the air cooler and the trim heater.",
        "tour2": "On the right is the operator's control for the trim heater. The fans and the bypass have buttons on the cooler. Below are the alarms.",
        "normal": f"It is a January night, {f.row('start', a)} °C outside. The glycol supply is at {f.row('start', t, 1)} °C.",
        "develop": f"The cold snap begins. Within 30 min the air falls to {f.row('develop', a)} °C.",
        "wait": f"In this first attempt, the operator does nothing. The fans are already at their lowest speed, and the glycol supply cools to {f.ext(t, 'min', 1, f.first)[0]} °C.",
        "limit": f"Please note. The scenario description expects the cooler to freeze and seven alarms. The model does not freeze, and {f.none('limit', 'raises no alarm')}. Use this one to learn the controls.",
        "replay": REPLAY_TEXT, "again": "The cold snap begins again.",
        "act": "At T+20 min, the operator starts the trim heater. The set point of 75 °C is typed in. Then the operator clicks Heater on.",
        "effect": f"The heater adds {f.at['effect']['row']['gly_heater_kW'] / 1000:.1f} megawatts. The glycol supply comes back to {f.row('effect', t, 1)} °C.",
        "recover": "The cold snap passes. The supply stays at its set point.",
        "off": "At T+130 min, the operator clicks Heater off.",
        "end": f"At T+200 min the glycol supply is at {f.row('end', t, 1)} °C, with the heater off.",
        "debrief": DEBRIEF_TEXT, "compare": COMPARE_TEXT,
        "result": f"With the heater, the lowest glycol supply was {f.ext(t, 'min', 1)[0]} °C. With no action it was {f.ext(t, 'min', 1, f.idle)[0]}. {MODEL}",
    }


STORIES = {"SCN-101": (B101, n101), "SCN-102": (B102, n102), "SCN-103": (B103, n103), "SCN-104": (B104, n104), "SCN-105": (B105, n105), "SCN-106": (B106, n106)}
