"""Unit tests of pf.alarms.Alarms.evaluate on synthetic series (audit V8): limit, deadband, on-delay, off-delay, flame.

Every scenario verdict in the project passes through this function. The limits and rules here are made up for the test;
the workbook is not read.
"""
import numpy as np
import pandas as pd

from pf.alarms import Alarms


def make(inst, rules=None):
    a = Alarms.__new__(Alarms)                     # skip the workbook
    a.inst = inst
    a.rules = rules or {}
    return a


def series(values, dt=5.0):
    return pd.DataFrame({"t_s": np.arange(len(values)) * dt, "x": values})


def test_high_limit_fires_once_at_first_sample_above():
    a = make({"TI-1": {"H": 50.0, "priority": "Low"}})
    ev = a.evaluate(series([40, 45, 50, 51, 55, 52]), {"TI-1": "x"})
    assert ev == [(15.0, "TI-1", "H", 50.0, 51.0, "Low")]          # 50 is not above 50; 51 at t = 15 s is


def test_low_limit_and_low_low_both_fire():
    a = make({"PI-1": {"LL": 10.0, "L": 20.0, "priority": "High"}})
    ev = a.evaluate(series([30, 19, 15, 10, 12]), {"PI-1": "x"})
    assert [(t, k) for t, _, k, *_ in ev] == [(5.0, "L"), (15.0, "LL")]   # LL is at or below the limit


def test_deadband_prevents_chatter():
    rules = {("TI-1", "H"): dict(db=2.0, on=0.0, off=0.0, prio="Low", rid="R1")}
    a = make({"TI-1": {"H": 50.0}}, rules)
    # 51 fires; 49 is inside the deadband (not below 48), so 51 again is the same alarm; 47 clears; 51 fires again
    ev = a.evaluate(series([45, 51, 49, 51, 47, 51]), {"TI-1": "x"})
    assert [t for t, *_ in ev] == [5.0, 25.0]


def test_on_delay_ignores_short_spike_and_reports_onset():
    rules = {("TI-1", "H"): dict(db=0.0, on=10.0, off=0.0, prio="Low", rid="R1")}
    a = make({"TI-1": {"H": 50.0}}, rules)
    short = a.evaluate(series([45, 51, 45, 45]), {"TI-1": "x"})     # 5 s above: shorter than the 10 s delay
    assert short == []
    held = a.evaluate(series([45, 51, 52, 53, 45]), {"TI-1": "x"})  # above from 5 s to 15 s: fires, time = onset
    assert [(t, v) for t, _, _, _, v, _ in held] == [(5.0, 53.0)]


def test_off_delay_holds_the_alarm():
    rules = {("TI-1", "H"): dict(db=0.0, on=0.0, off=15.0, prio="Low", rid="R1")}
    a = make({"TI-1": {"H": 50.0}}, rules)
    # clears at 10 s but returns at 20 s, before the 15 s off-delay ends: still one alarm
    ev = a.evaluate(series([45, 51, 45, 45, 51, 45, 45, 45, 45, 51]), {"TI-1": "x"})
    assert [t for t, *_ in ev] == [5.0, 45.0]                       # cleared from 25 s, held to 40 s; fires again at 45 s


def test_flame_signal_low_low_is_on_off():
    a = make({"BS-5388": {"LL": 0.0, "priority": "High"}})
    ev = a.evaluate(series([1, 1, 0, 0, 1, 0]), {"BS-5388": "x"})
    assert [t for t, *_ in ev] == [10.0, 25.0]


def test_loop_without_limits_gives_nothing():
    a = make({})
    assert a.evaluate(series([0, 1e9, -1e9]), {"XX-1": "x"}) == []
