"""The real-time tick scheduler: periodic dispatch at the registered rate, absolute-deadline
timing (no drift), task isolation (one task's exception or slowness doesn't take down another),
and the live stats a client can poll."""
import threading
import time

import pytest

from opensdv.core.rtsched import RtScheduler


@pytest.fixture
def sched():
    s = RtScheduler(tick_hz=1000)
    yield s
    s.stop()


def test_a_registered_task_runs_at_roughly_its_period(sched):
    count = {"n": 0}
    sched.register("t", 10, lambda: count.__setitem__("n", count["n"] + 1))
    time.sleep(0.5)
    sched.unregister("t")
    assert 35 <= count["n"] <= 65, f"expected ~50 runs in 0.5s at 10ms, got {count['n']}"


def test_two_tasks_at_different_periods_both_run_independently(sched):
    counts = {"fast": 0, "slow": 0}
    sched.register("fast", 5, lambda: counts.__setitem__("fast", counts["fast"] + 1))
    sched.register("slow", 50, lambda: counts.__setitem__("slow", counts["slow"] + 1))
    time.sleep(0.5)
    sched.unregister("fast")
    sched.unregister("slow")
    assert counts["fast"] > counts["slow"] * 5  # fast task ran meaningfully more often


def test_a_task_that_raises_does_not_stop_the_tick_or_other_tasks(sched):
    other = {"n": 0}

    def broken():
        raise RuntimeError("boom")

    sched.register("broken", 10, broken)
    sched.register("other", 10, lambda: other.__setitem__("n", other["n"] + 1))
    time.sleep(0.3)
    stats = sched.stats()
    broken_task = next(t for t in stats["tasks"] if t["name"] == "broken")
    assert broken_task["errors"] > 0 and broken_task["last_error"] == "RuntimeError: boom"
    assert other["n"] > 0  # the other task still ran despite the exception


def test_a_slow_task_is_counted_as_an_overrun_but_the_tick_keeps_going(sched):
    def slow():
        time.sleep(0.02)  # longer than its own 10ms period

    sched.register("slow", 10, slow)
    time.sleep(0.3)
    stats = sched.stats()
    slow_task = next(t for t in stats["tasks"] if t["name"] == "slow")
    assert slow_task["overruns"] > 0
    assert stats["running"]


def test_stats_report_tick_rate_and_task_period():
    sched = RtScheduler(tick_hz=500)
    try:
        sched.register("t", 20, lambda: None)
        time.sleep(0.1)
        stats = sched.stats()
        assert stats["tick_hz"] == 500
        assert stats["tick_count"] > 0
        task = next(t for t in stats["tasks"] if t["name"] == "t")
        assert task["period_ms"] == 20.0
    finally:
        sched.stop()


def test_unregister_stops_the_task_from_running_again(sched):
    count = {"n": 0}
    sched.register("t", 5, lambda: count.__setitem__("n", count["n"] + 1))
    time.sleep(0.1)
    sched.unregister("t")
    seen_after_unregister = count["n"]
    time.sleep(0.1)
    assert count["n"] == seen_after_unregister


def test_stop_clears_tasks_and_a_fresh_start_begins_tick_count_at_zero(sched):
    sched.register("t", 10, lambda: None)
    time.sleep(0.05)
    sched.stop()
    assert sched.stats()["tasks"] == []
    sched.register("t2", 10, lambda: None)
    assert sched.tick_count < 5  # restarted cleanly, not resuming the old tick count
    sched.unregister("t2")


def test_registering_auto_starts_the_tick_without_an_explicit_start_call():
    sched = RtScheduler(tick_hz=1000)
    try:
        assert not sched.running()
        sched.register("t", 10, lambda: None)
        assert sched.running()
    finally:
        sched.stop()
