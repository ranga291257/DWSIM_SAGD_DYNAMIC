"""The historian run is cut into pieces only at loads of IC-NORMAL, never inside a placement (D-70)."""
from pf.run_historian import IC_LEAD_S, cuts

H = 3600.0
DAY = 86400.0


def placement(pid, start, hours):
    return dict(pid=pid, sid="SCN-101", t_start=start, t_end=start + hours * H)


def test_one_cut_at_each_load_on_a_whole_second():
    pls = [placement("A", 5 * DAY + 0.4, 4), placement("B", 9 * DAY, 8)]
    assert cuts(pls, 20 * DAY) == [5 * DAY - IC_LEAD_S + 1, 9 * DAY - IC_LEAD_S]


def test_no_cut_while_a_placement_is_running():
    pls = [placement("A", 5 * DAY, 8), placement("B", 5 * DAY + 5 * H, 4)]          # load of B falls inside A
    assert cuts(pls, 20 * DAY) == [5 * DAY - IC_LEAD_S]


def test_no_cut_outside_the_run():
    assert cuts([placement("A", 1 * H, 4), placement("B", 21 * DAY, 4)], 20 * DAY) == []
