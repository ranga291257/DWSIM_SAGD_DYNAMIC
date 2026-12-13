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


def test_step_is_1s_in_a_placement_and_lands_on_the_5s_grid_outside():
    from pf.run_historian import FINE_S, IC_LEAD_S, fine_windows, step_s
    pls = [dict(t_start=100000.4, t_end=100000.4 + 4 * 3600)]
    wins = fine_windows(pls)
    a, b = wins[0]
    assert a == 100001 - IC_LEAD_S and b == 100001 + 4 * 3600 + FINE_S
    t, seen = 0.0, []
    while t < 400000:
        dt = step_s(t, wins, 400000.0)
        assert dt == 1.0 if a <= t < b else (t + dt) % 5 == 0 or t + dt == a
        seen.append(t)
        t += dt
    assert a in seen and t == 400000.0                      # the load second is reached exactly; the piece ends on time
    assert all(u % 5 == 0 for u in seen if u < a - 5 or u >= b + 5)


def test_drift_is_zero_in_a_placement_and_depends_only_on_the_clock():
    from pf.run_historian import Drift, fine_windows
    pls = [dict(t_start=300000.0, t_end=300000.0 + 4 * 3600)]
    d = Drift(pls, 20 * 86400.0, 0.01, 720 * 60.0)
    a, b = fine_windows(pls)[0]
    assert d(a) == 0.0 and d(b - 1) == 0.0 and d(b) == 0.0          # held through the placement and its recovery day
    assert d(a - 5) != 0.0 and abs(d(b + 60)) < abs(d(b + Drift.RAMP_S)) + 1e-3
    free = Drift([], 40 * 86400.0, 0.01, 720 * 60.0)                # another run length, no placement: same calendar path
    assert d(100000.0) == free(100000.0) and d(b + Drift.RAMP_S + 5) == free(b + Drift.RAMP_S + 5)
    x = [free(t) for t in range(0, 20 * 86400, 600)]
    assert 0.005 < (sum(v * v for v in x) / len(x)) ** 0.5 < 0.015  # about the stated 1 %
