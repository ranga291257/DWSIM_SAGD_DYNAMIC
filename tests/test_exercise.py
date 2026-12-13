"""The SCN-101 exercise (pf/exercise.py). The fault cases at the end show that the checks do fail when they should."""

import numpy as np
import pandas as pd
import pytest

from pf import exercise as ex
from pf import ic_normal as icn
from tools.handcheck import HandSheet

pytestmark = pytest.mark.skipif(not icn.IC_FILE.exists() or not (ex.bh.SCRIPTED / "points.csv").exists(),
                                reason="needs out/work/ic_normal.pkl and the delivered point list")
TRIPS = ("cut_6", "cut_12", "no_cut")
T6 = ex.LEAD + 6 * 60


@pytest.fixture(scope="module")
def runs():
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as pool:
        res = list(pool.map(ex.work, [*((n, False) for n in TRIPS), ("cut_12", True)]))
    return {(n, ck): r for n, ck, r in res}


@pytest.fixture(scope="module")
def ctx():
    return ex.context()


@pytest.fixture(scope="module")
def built(runs, ctx, tmp_path_factory):
    out, d = {}, tmp_path_factory.mktemp("exercise")
    for n in TRIPS:
        df, applied, log = runs[n, False]
        f = d / f"{n}.parquet"
        df.to_parquet(f, index=False)
        lines, loops = ex.build_sample(n, df, ctx, f)
        out[n] = (lines, loops, ex.journal(n, df, applied, log, loops, ctx))
    return out


def test_cases_are_identical_before_the_first_different_action(runs):
    a, b, c = (runs[n, False][0] for n in TRIPS)
    num = a.select_dtypes("number").columns
    for x, until in ((b, T6), (c, T6)):
        k = a.t_s <= until
        assert np.array_equal(a.loc[k, num].to_numpy(), x.loc[k, num].to_numpy())
    k = b.t_s <= ex.LEAD + 12 * 60
    assert np.array_equal(b.loc[k, num].to_numpy(), c.loc[k, num].to_numpy())


def test_operator_acts_once_once_and_never(runs):
    assert [sum(a["kind"] == "pad_steam" for a in runs[n, False][1]) for n in TRIPS] == [1, 1, 0]


def test_restart_from_checkpoint_changes_nothing_and_repeats_nothing(runs):
    diff, same = ex.same_run(runs["cut_12", False], runs["cut_12", True])
    assert diff == 0 and same
    assert [a["id"] for a in runs["cut_12", True][1]] == ["TRIP", "CUT", "COOL"]


def test_journal_order_and_links(built):
    for n in TRIPS:
        j = built[n][2]
        assert list(j.columns) == ex.FIELDS
        assert j.event_id.is_unique and j.sim_time_s.is_monotonic_increasing
        when = dict(zip(j.event_id, j.sim_time_s, strict=True))
        linked = j[j.cause_id != ""]
        assert len(linked) and all(when[c] <= t for c, t in zip(linked.cause_id, linked.sim_time_s, strict=True))
        # the scheduled cut is never shown as a reaction to an alarm
        assert (j[j.record_type == "action start"].cause_id == "").all()
        assert (j[j.record_type == "acknowledgement"].cause_id != "").all()


def test_alarm_rows_lie_on_the_alarm_side_of_the_limit(built):
    j = built["cut_6"][2]
    for r in j[(j.record_type == "measured alarm") & (j.tag != "BS-5388")].itertuples():
        kind, lim = r.trigger.split()
        assert float(r.value) < float(lim) if kind.startswith("L") else float(r.value) > float(lim), r.text


def test_only_never_raises_the_pad_header_alarms(built):
    def alarms(n):
        j = built[n][2]
        return set(j[j.record_type == "measured alarm"].tag)
    assert alarms("cut_6") == alarms("cut_12")
    assert alarms("no_cut") - alarms("cut_6") == {f"PIC-1{j}10" for j in range(1, 7)}


def test_commands_move_the_right_way(runs):
    """In the trip the header falls, so demand rises; the drum fills, so its valve opens; the cut closes the pad valves."""
    d = runs["cut_6", False][0].set_index("t_s")
    before, t5, end = d.loc[ex.LEAD], d.loc[ex.LEAD + 300], d.loc[ex.LEAD + 1000]
    assert t5.P_hdr_kPag < before.P_hdr_kPag and t5.x_dem_pct > before.x_dem_pct
    assert t5.lvl_fd_pct > before.lvl_fd_pct and t5.x_fdl_cmd > before.x_fdl_cmd
    assert t5.x_fuel_sp3 == 0 and t5.x_fuel_sp1 > before.x_fuel_sp1
    assert end.x_pad_sp1 == pytest.approx(0.88 * before.x_pad_sp1, rel=1e-3)


def test_drum_rides_through_the_trip(runs):
    assert max(runs[n, False][0].lvl_fd_pct.max() for n in TRIPS) < 75


def test_mapping_covers_every_point_once(runs, ctx, built):
    m = ex.mapping(ctx, runs["cut_6", False][0].columns)
    assert m["Source tag"].is_unique
    assert set(ctx["pts"]["Source tag"]) <= set(m["Source tag"])
    sample = {ln.rsplit(",", 1)[1] for ln in built["cut_6"][0]}
    assert sample == set(m[m["In sample"] == "yes"]["Source tag"])
    assert not set(m[m["Class"] == "scripted"]["Source tag"]) & sample
    assert (m[m["In sample"] == "no"]["Note"] != "").all()


def test_fabricated_outputs_are_gone(built):
    """PIC-5601 OP must rise when the header falls (the 120-day historian lets it fall)."""
    op = [ln.split(",") for ln in built["cut_6"][0] if ln.endswith("BS.PIC-5601.OP")]
    v = np.array([float(r[3]) for r in op])
    assert v[0] == pytest.approx(100, abs=0.5) and v.max() == pytest.approx(112, abs=0.1) and v.min() > 99


# ------------------------------------------------------------------ fault cases: each check must fail on a bad input
def test_fault_two_owners_is_refused():
    with pytest.raises(ValueError, match="belongs to"):
        ex.check_actions([dict(ex.cut(6), actor="PIC-5601")])


def test_fault_repeated_action_is_refused():
    with pytest.raises(ValueError, match="twice"):
        ex.check_actions([ex.cut(6), ex.cut(12)])


def test_fault_overlapping_ramps_are_refused():
    with pytest.raises(ValueError, match="starts before"):
        ex.check_actions([ex.cut(6), dict(ex.cut(12), id="CUT2")])


def test_fault_changed_run_is_seen(runs):
    df, acts, log = runs["cut_12", False]
    bad = df.copy()
    bad.loc[100, "P_hdr_kPag"] += 0.001
    assert ex.same_run((df, acts, log), (bad, acts, log))[0] > 0
    assert not ex.same_run((df, acts, log), (df, acts + acts[-1:], log))[1]


def test_fault_wrong_time_step_is_refused():
    from pf.oil_treating import Plant
    with pytest.raises(ValueError, match="whole seconds"):
        Plant().step(0.5)
    a, b = Plant(), Plant()                                  # a 5 s step moves the LACT delay line as five 1 s steps do (D-71)
    a.step(5.0)
    for _ in range(5):
        b.step(1.0)
    assert list(a.buf) == list(b.buf) and a.t == b.t


def test_fault_slow_drum_reaches_the_trip_limit(runs, ctx):
    df = runs["cut_6", False][0]
    assert not [t for t in ex.trip_limits(df, ctx) if t[1] == "LT-5781"]
    high = df.assign(lvl_fd_pct=np.where(df.t_s > 2400, 95.0, 50.0))
    assert [t[1:3] for t in ex.trip_limits(high, ctx) if t[1] == "LT-5781"] == [("LT-5781", "HH")]


def test_settled_needs_ten_minutes_in_band():
    v = np.r_[np.full(10, 50.0), np.full(20, 80.0), np.full(200, 50.0)]
    assert ex.settled(v, 50, 2, 10) == ("settled", 30)
    assert ex.settled(v[:100], 50, 2, 10)[0] == "not settled"
    assert ex.settled(np.full(50, 50.0), 50, 2, 0)[0] == "in band"


def test_skipped_hand_checks_are_reported(tmp_path):
    h = HandSheet()
    h.not_run("P6", "C-605", "input missing")
    h.write(tmp_path / "h.xlsx", tmp_path / "h.md")
    assert "Not run: 1" in (tmp_path / "h.md").read_text(encoding="utf-8")


def test_steam_clock_follows_the_plant_clock(runs):
    assert [round(t) for t, _, _ in runs["cut_12", False][2]] == [ex.LEAD, ex.LEAD + 720, ex.LEAD + 85 * 60]


def test_series_is_on_a_five_second_grid(runs):
    t = runs["cut_6", False][0].t_s.to_numpy()
    assert isinstance(runs["cut_6", False][0], pd.DataFrame) and np.array_equal(np.diff(t), np.full(len(t) - 1, 5.0))


def test_narration_tells_only_recorded_events():
    """A workbook step without a recorded event is listed for review, never narrated."""
    from tools.make_scenario_video import not_shown, story
    tm = np.arange(0, 60, 5 / 60)
    D = dict(title="Case", cause="", steps=["Tank level LIC-1 rises above H", "Cooler freezes, FI-2 falls below L"], exp=["LIC-1 H", "FI-2 L"],
             tags=["LIC-1"], info={"LIC-1": dict(desc="Tank level", unit="%", lims={"H": 70.0})}, grid={"LIC-1": np.linspace(50, 80, len(tm))}, tm=tm,
             first={"LIC-1 H": 40.0}, ops=[(45.0, "Valve opened", "OPERATOR_CHANGE")])
    lines, intro, outro, n = story(D)
    text = " ".join([intro, outro, *(ln["text"] for ln in lines)])
    assert n == 1 and "Valve opened" in text and "limit 70 %" in text and "freezes" not in text
    assert any("FI-2 L not raised" in m for m in not_shown(D))
    assert [ln["t0"] for ln in lines] == [0.0, 40.0, 45.0]
