"""Interactive SCN-101 exercise (pf/exercise_live.py): same plant and same numbers as the scripted exercise, actions on request."""
import json
import threading
import urllib.request

import numpy as np
import pandas as pd
import pytest
from pf import exercise as ex
from pf import exercise_live as live
from pf import ic_normal as icn

pytestmark = pytest.mark.skipif(not icn.IC_FILE.exists(), reason="no stored normal state: python pf/ic_normal.py")


@pytest.fixture(scope="module")
def session():
    """The scripted cut_6 case, done by hand: trip at 30 min, pad steam to 88 % over 10 min at T+6, full cooling flow at T+85."""
    s = live.Session(trip_at=ex.LEAD, thread=False)
    s.advance(ex.LEAD + 360)
    assert s.command(dict(cmd="pad", pct=88, minutes=10)).startswith("T+6:00")
    s.save("after cut")
    s.advance(79 * 60)
    s.command(dict(cmd="cooling", unit=3))
    s.advance(5 * 60)
    return s


def test_same_actions_give_the_scripted_run(session):
    df, applied, log = ex.simulate("cut_6")
    mine = session.table()
    num = df.select_dtypes("number").columns
    assert len(mine) == len(df) and set(mine.columns) - set(df.columns) == {"pad_sp_th"}      # the set point total drawn on the page
    assert float(np.abs(mine[num].to_numpy(float) - df[num].to_numpy(float)).max()) == 0.0
    assert [(a["kind"], a["t_applied"]) for a in session.run.applied] == [(a["kind"], a["t_applied"]) for a in applied]
    assert list(session.p.steam.log) == log


def test_refused_actions_change_nothing(session):
    s = live.Session(trip_at=0, thread=False)
    s.advance(60)
    before = pd.DataFrame(s.p.rows)
    for c in (dict(cmd="purge", unit=3), dict(cmd="light", unit=3), dict(cmd="cooling", unit=3), dict(cmd="xv_reset"), dict(cmd="pad", pct=40, minutes=5),
              dict(cmd="pad", pct=100, minutes=5), dict(cmd="pad"), dict(cmd="trip", unit=9), dict(cmd="debrief"), dict(cmd="nonsense"),
              dict(cmd="restore", name="missing")):
        assert s.command(c).startswith("Refused"), c
    assert s.run.applied == [] and s.t0 is None
    ref = live.Session(trip_at=0, thread=False)
    ref.advance(120)
    s.advance(60)
    assert pd.DataFrame(s.p.rows).equals(pd.DataFrame(ref.p.rows)) and len(before) < len(s.p.rows)


def test_restore_then_a_different_action_gives_a_different_run(session):
    s = live.Session(trip_at=ex.LEAD, thread=False)
    s.snaps["after cut"] = session.snaps["after cut"]
    s.restore("after cut")
    assert s.clock() == "T+6:00" and not s.running and s.epoch == 1
    assert [a["kind"] for a in s.run.applied] == ["trip", "pad_steam"]
    s.advance(600)
    a = pd.DataFrame(s.p.rows)["P_hdr_kPag"].to_numpy(float)
    assert np.array_equal(a, session.table()["P_hdr_kPag"].to_numpy(float)[:len(a)])          # same state, same future
    s.restore("after cut")
    s.command(dict(cmd="pad", pct=80, minutes=5))
    s.advance(600)
    assert pd.DataFrame(s.p.rows)["P_hdr_kPag"].iloc[-1] > a[-1] + 50                          # the deeper cut recovers the header faster


def test_replay_goes_back_to_the_trip(session):
    s = live.Session(trip_at=0, thread=False)
    s.advance(100)
    assert s.command(dict(cmd="trip", unit=2)).endswith("OTSG-2 tripped.")
    s.advance(300)
    s.command(dict(cmd="pad", pct=85, minutes=5))
    assert "OTSG-2" in s.command(dict(cmd="replay"))
    assert s.p.t == 100 and s.t0 == 100 and [a["kind"] for a in s.run.applied] == ["trip"] and s.p.steam.state[1] == "TRIPPED"


def test_alarms_are_the_true_crossings_of_the_journal(session, tmp_path, monkeypatch):
    monkeypatch.setattr(live, "OUT", tmp_path)
    monkeypatch.setattr(live, "ROOT", tmp_path)
    msg = session.command(dict(cmd="debrief"))
    assert msg.startswith("Debrief written")
    d = next(tmp_path.iterdir())
    assert {f.name for f in d.iterdir()} == {"series.parquet", "historian.csv", "journal.csv", "debrief.md", "debrief.png"}
    j = pd.read_csv(d / "journal.csv", keep_default_na=False)
    assert "acknowledgement" not in set(j["record_type"])
    acts = j[j["record_type"] == "action start"]
    assert list(acts["actor"]) == [live.TRAINEE, live.TRAINEE] and list(acts["t_from_T0_min"]) == [6.0, 85.0]
    want = sorted((r.tag, r.trigger.split()[0], r.sim_time_s) for r in j[j["record_type"] == "true crossing"].itertuples())
    got = sorted((a["tag"], a["kind"], a["t_on"]) for a in session.alarms())
    assert got == want and len(got) > 10
    text = (d / "debrief.md").read_text(encoding="utf-8")
    assert "T+6.0 min, to 88 % over 10 min" in text and "8,085" in text
    row = next(x for x in text.splitlines() if x.startswith("| No action"))
    assert float(row.split("|")[3].split()[0].replace(",", "")) < 5900 and "cripted" not in text      # at T+25 min it is already at 5,812 kPag


def test_page_and_commands_over_http():
    s = live.Session(trip_at=0, thread=False)
    srv = live.serve(s, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert b"SCN-101 exercise" in urllib.request.urlopen(url + "/").read()
        s.advance(20)
        st = json.load(urllib.request.urlopen(url + "/state?since=0&epoch=-1"))
        assert st["n"] == 5 and len(st["rows"]) == 5 and st["cols"] == s.trend and [u["state"] for u in st["tiles"]] == ["RUNNING"] * 5
        assert [f["id"] for f in st["forms"]] == ["pad", "xv_reset"] and len(st["charts"]) == 4 and st["scenario"] == "SCN-101"
        assert json.load(urllib.request.urlopen(url + f"/state?since=3&epoch=0&session={st['session']}"))["rows"] == st["rows"][3:]
        assert len(json.load(urllib.request.urlopen(url + "/state?since=3&epoch=0&session=other"))["rows"]) == 5       # a page of another session starts again
        req = urllib.request.Request(url + "/cmd", data=json.dumps(dict(cmd="pad", pct=90, minutes=0)).encode(), method="POST")
        assert "90 %" in json.load(urllib.request.urlopen(req))["msg"]
        assert s.p.steam.pad_target == 0.9
    finally:
        srv.shutdown()
