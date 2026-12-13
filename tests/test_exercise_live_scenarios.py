"""SCN-102 to SCN-106 on the operator station (pf/exercise_live_scenarios.py)."""
import json

import numpy as np
import pandas as pd
import pytest
from pf import exercise_live as live
from pf import ic_normal as icn

pytestmark = pytest.mark.skipif(not icn.IC_FILE.exists(), reason="no stored normal state: python pf/ic_normal.py")
EVENT = 300


def run(sid, actions=(), hours=3.0):
    """A session with the event at 5 min and the given (seconds after the event, command) list."""
    s = live.Session(scenario=sid, trip_at=EVENT, thread=False)
    s.advance(EVENT)
    for at, c in actions:
        s.advance(EVENT + at - s.p.t)
        assert not s.command(c).startswith("Refused"), c
    s.advance(EVENT + hours * 3600 - s.p.t)
    s.alarms()
    return s


def after(s, col):
    df = s.table()
    return df[df["t_s"] >= EVENT][col].to_numpy(float)


@pytest.fixture(scope="module")
def idle():
    """Every scenario with no operator action."""
    return {sid: run(sid) for sid in live.SCENARIOS[1:]}


@pytest.mark.parametrize("sid,cols,seconds", [("SCN-102", ["wp1304_subcool_C", "wp1304_wellhead_temp_C", "wp1304_esp_speed_Hz"], 240),
                                              ("SCN-103", ["oil_lic_pct_A", "oil_wc_pct_A", "oil_bsw_pct_A"], 3600),
                                              ("SCN-104", ["oil_grid_kV_B", "oil_bsw_pct_B", "oil_lact_bsw_pct"], 3600)])
def test_no_action_is_the_scripted_run_until_its_first_operator_action(idle, sid, cols, seconds):
    f = live.ROOT / "out" / f"phase6_{sid.lower().replace('-', '')}.csv"
    if not f.exists():
        pytest.skip(f"{f.name} not built")
    ref = pd.read_csv(f)
    ref = ref[ref["t_s"] <= seconds]
    for c in cols:
        assert np.abs(after(idle[sid], c)[:len(ref)] - ref[c].to_numpy(float)).max() < 1e-4, c              # the scripted runs start from the design point, not from IC-NORMAL: differences of 1e-5


def test_every_scenario_shows_its_own_page_and_refuses_the_others_commands(idle):
    for sid, s in idle.items():
        st = json.loads(json.dumps(s.state(), default=float))
        assert st["scenario"] == sid and st["note"] and 3 <= len(st["charts"]) <= 4 and st["tiles"]
        assert all(ch["col"] in st["cols"] and (not ch.get("sp") or ch["sp"] in st["cols"]) for ch in st["charts"])
        own = {f["id"] for f in st["forms"]} | {b["cmd"] for u in st["tiles"] for b in u["buttons"]}
        assert own and not own & set(live.SESSION_COMMANDS)                                      # else a trainee's button would act on the session
        n = len(s.run.applied)
        for c in (dict(cmd="pad", pct=88, minutes=10), dict(cmd="purge", unit=3), dict(cmd="nonsense")):
            assert s.command(c).startswith("Refused: unknown command")
        assert len(s.run.applied) == n == 1 and s.run.applied[0]["actor"] == "initiating event"


def test_scn102_speed_cut_and_steam_cut_change_the_well(idle):
    s = run("SCN-102", [(600, dict(cmd="esp", hz=38)), (900, dict(cmd="steam", pct=65))])
    w = s.spec.well(s)
    assert not w.tdic_auto and w.inj_factor == 0.65
    assert after(s, "wp1304_esp_speed_Hz")[-1] != after(idle["SCN-102"], "wp1304_esp_speed_Hz")[-1]
    assert s.command(dict(cmd="esp", hz=80)).startswith("Refused") and s.command(dict(cmd="steam", pct=120)).startswith("Refused")
    assert not w.tripped and s.command(dict(cmd="esp_restart", hz=36)).startswith("Refused")
    assert "auto" in s.command(dict(cmd="auto")) and s.command(dict(cmd="auto")).startswith("Refused")


def test_scn102_esp_restart_after_the_trip(idle):
    s = run("SCN-102", hours=1.0)
    w = s.spec.well(s)
    assert w.tripped and any("SIF-1384" in x for _t, _u, x in s.events())                        # no action: the wellhead temperature trips the ESP
    assert s.command(dict(cmd="esp", hz=40)).startswith("Refused") and s.command(dict(cmd="auto")).startswith("Refused")
    t = s.p.t
    assert "restarted" in s.command(dict(cmd="esp_restart", hz=36)) and not w.tripped and s.p.t == t
    s.advance(300)
    assert after(s, "wp1304_esp_speed_Hz")[-1] > 30


def test_scn103_more_demulsifier_keeps_the_treater_on_spec(idle):
    s = run("SCN-103", [(1800, dict(cmd="dose", pct=142)), (1860, dict(cmd="temp", degc=135))])
    assert after(s, "oil_bsw_pct_A").max() < after(idle["SCN-103"], "oil_bsw_pct_A").max() - 0.05
    assert not [a for a in s.alarms() if a["tag"] == "AI-2308A"] and [a for a in idle["SCN-103"].alarms() if a["tag"] == "AI-2308A"]
    assert s.command(dict(cmd="dose", pct=400)).startswith("Refused") and s.command(dict(cmd="temp", degc=200)).startswith("Refused")


def test_scn104_grid_back_ends_the_upset_and_sales_wait_for_the_analyser(idle):
    s = run("SCN-104", [(1800, dict(cmd="grid", kv=18))])
    hh = s.spec.lim(s, "AT-2603", "HH")
    assert after(s, "oil_lact_bsw_pct").max() < hh < after(idle["SCN-104"], "oil_lact_bsw_pct").max()      # the divert limit is reached only with no action
    bad = idle["SCN-104"]
    assert bad.p.oil.lact > 0.5 and bad.command(dict(cmd="sales")).startswith("Refused: the LACT is already to sales")
    assert "diverted" in bad.command(dict(cmd="divert")) and bad.command(dict(cmd="divert")).startswith("Refused")
    assert bad.command(dict(cmd="sales")).startswith("Refused: LACT BS&W")                       # still off spec
    assert "back to sales" in (s.command(dict(cmd="divert")), s.command(dict(cmd="sales")))[1]


def test_scn105_switching_beds_in_time_keeps_the_water_soft(idle):
    assert abs(idle["SCN-105"].table()["wac_C_hardness"].diff().iloc[1]) < 1e-3                  # no jump at the start
    assert [a for a in idle["SCN-105"].alarms() if a["tag"] == "AT-4410C"]                       # no action: bed C breaks through
    s = live.Session(scenario="SCN-105", trip_at=EVENT, thread=False)
    s.advance(EVENT + 300)
    assert s.command(dict(cmd="bed_out", bed="C")).startswith("Refused: bed D is not in service")
    assert s.command(dict(cmd="bed_regen", bed="C")).startswith("Refused: bed C is IN SERVICE")
    for c in (dict(cmd="bed_in", bed="D"), dict(cmd="bed_out", bed="C"), dict(cmd="bed_regen", bed="C")):
        assert not s.command(c).startswith("Refused"), c
    assert s.spec.state_of(s, "C") == "REGENERATION" and s.command(dict(cmd="bed_in", bed="C")).startswith("Refused")
    s.advance(s.spec.REGEN_S + 60)
    s.alarms()
    assert s.spec.state_of(s, "C") == "STANDBY" and s.p.wac["C"].L == 0.0 and not s.alarms()
    assert after(s, "wac_C_hardness").max() < 0.5 and after(s, "wac_D_hardness").max() < 0.5


def test_scn106_weather_and_heater(idle):
    cold = after(idle["SCN-106"], "gly_T_ambient_C")
    assert cold.min() < cold[0] - 10 and abs(cold[-1] - cold[0]) < 5                             # the cold snap comes and goes
    s = run("SCN-106", [(600, dict(cmd="heater", sp=75))], hours=1.0)
    assert after(s, "gly_heater_kW").max() > 100 and after(idle["SCN-106"], "gly_heater_kW").max() == 0
    assert s.command(dict(cmd="heater", sp=75)).startswith("Refused") and s.command(dict(cmd="fans_start")).startswith("Refused")
    assert "stopped" in s.command(dict(cmd="fans_stop")) and "Bypass" in s.command(dict(cmd="bypass_off") if s.p.glycol.bypass else dict(cmd="bypass_on")).replace("bypass", "Bypass")


def test_restore_repeats_and_replay_starts_the_event_again():
    s = live.Session(scenario="SCN-103", trip_at=EVENT, thread=False)
    s.advance(EVENT + 3600)
    s.save("one hour")
    s.advance(3600)
    first = after(s, "oil_bsw_pct_A")
    s.restore("one hour")
    s.advance(3600)
    assert np.array_equal(after(s, "oil_bsw_pct_A"), first) and s.sc["t_a"] is not None        # the scenario's own state came back too
    assert "Fines arrive" in s.command(dict(cmd="replay")) and s.p.t == EVENT and s.t0 == EVENT and s.sc["t_a"] is None
    s.advance(3600)
    assert np.array_equal(after(s, "oil_bsw_pct_A"), first[:len(after(s, "oil_bsw_pct_A"))])


def test_debrief_of_every_scenario(idle, tmp_path, monkeypatch):
    monkeypatch.setattr(live, "OUT", tmp_path)
    for sid, s in idle.items():
        assert s.command(dict(cmd="debrief")).startswith("Debrief written"), sid
        d = next(x for x in tmp_path.iterdir() if sid in x.name)
        assert {f.name for f in d.iterdir()} == {"series.parquet", "historian.csv", "journal.csv", "debrief.md", "debrief.png"}
        j = pd.read_csv(d / "journal.csv", keep_default_na=False)
        assert j["record_type"].iloc[0] == "disturbance" and j["t_from_T0_min"].iloc[0] == 0 and s.spec.event in set(j["text"])
        text = (d / "debrief.md").read_text(encoding="utf-8")
        assert s.spec.note in text and all(label in text for label, *_ in s.spec.key)
        assert "| No action |" in text and "cripted" not in text
        assert s.no_action().reset_index(drop=True).equals(s.table()[s.table()["t_s"] >= EVENT].reset_index(drop=True)), sid    # nobody acted: the same run


@pytest.mark.parametrize("sid,act", [("SCN-102", dict(cmd="esp", hz=38)), ("SCN-103", dict(cmd="dose", pct=142)), ("SCN-104", dict(cmd="grid", kv=18)),
                                     ("SCN-105", dict(cmd="bed_in", bed="D")), ("SCN-106", dict(cmd="heater", sp=75))])
def test_the_debrief_compares_with_nobody_acting(idle, sid, act):
    s = run(sid, [(600, act)], hours=1.0)
    before, t, events, snaps = s.table(), s.p.t, s.events(), list(s.snaps)
    base = s.no_action()
    want = idle[sid].table()
    want = want[(want["t_s"] >= EVENT) & (want["t_s"] <= t)]
    assert base.reset_index(drop=True).equals(want.reset_index(drop=True))                       # the first run of a trainee who does nothing
    assert s.table().equals(before) and s.p.t == t and s.events() == events and list(s.snaps) == snaps                      # the session itself is untouched
    mine = before[before["t_s"] >= EVENT]
    assert base.iloc[:100].reset_index(drop=True).equals(mine.iloc[:100].reset_index(drop=True)) and not base.reset_index(drop=True).equals(mine.reset_index(drop=True))
    s.advance(600)
    assert len(s.no_action()) == len(base) + 120                                                 # a later debrief continues it


def test_the_instructor_changes_scenario():
    st = live.Station(live.Session(scenario="SCN-104", trip_at=0, thread=False), trip_at=0, thread=False)
    assert st.command(dict(cmd="scenario", scenario="SCN-999")).startswith("Refused")
    assert st.session.spec.sid == "SCN-104" and "Treater B grid falls" in st.command(dict(cmd="event"))
    assert st.command(dict(cmd="event")).startswith("Refused") and st.session.p.oil.B.E == 6.0
    assert st.command(dict(cmd="scenario", scenario="SCN-105")).startswith("SCN-105") and st.session.spec.sid == "SCN-105" and st.session.t0 is None
