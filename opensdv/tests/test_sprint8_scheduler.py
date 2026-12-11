"""Sprint 8a — Scheduler hardening: load test with 50+ tasks, jitter histogram."""
import sys
import time
import threading

import pytest

REPO_ROOT = __import__("pathlib").Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# 8a-1: jitter histogram fields present in stats()
# ---------------------------------------------------------------------------

def test_rtsched_stats_has_jitter_histogram():
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)
    sched.start()
    time.sleep(0.05)
    stats = sched.stats()
    sched.stop()
    assert "jitter_hist" in stats
    assert isinstance(stats["jitter_hist"], list)
    assert len(stats["jitter_hist"]) == 101
    assert "jitter_p50_us" in stats
    assert "jitter_p95_us" in stats
    assert "jitter_p99_us" in stats


def test_rtsched_jitter_percentiles_ordered():
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)
    counter = {"n": 0}

    def fast_task():
        counter["n"] += 1

    sched.register("fast", 1, fast_task)
    time.sleep(0.1)
    stats = sched.stats()
    sched.stop()
    p50 = stats["jitter_p50_us"]
    p95 = stats["jitter_p95_us"]
    p99 = stats["jitter_p99_us"]
    # Percentiles must be non-decreasing
    assert p50 <= p95 <= p99


def test_rtsched_jitter_hist_sums_to_tick_count():
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)
    sched.start()
    time.sleep(0.1)
    stats = sched.stats()
    sched.stop()
    total_hist = sum(stats["jitter_hist"])
    # Histogram entries should be close to tick_count (may differ by 1-2 due to race)
    assert abs(total_hist - stats["tick_count"]) <= 5


# ---------------------------------------------------------------------------
# 8a-2: load test — 50 tasks simultaneously (simulating CC multi-node environment)
# ---------------------------------------------------------------------------

def test_rtsched_load_50_tasks_no_crash():
    """Register 50 tasks at various periods; run 200 ms; no errors, no crashes."""
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)
    counters = {}

    def make_task(name):
        def _task():
            counters[name] = counters.get(name, 0) + 1
        return _task

    for i in range(50):
        period = 1 + (i % 10) * 2  # 1, 3, 5, … ms
        name = f"node_{i:02d}"
        sched.register(name, period, make_task(name))

    time.sleep(0.2)
    stats = sched.stats()
    sched.stop()

    assert len(stats["tasks"]) == 50
    total_errors = sum(t["errors"] for t in stats["tasks"])
    assert total_errors == 0
    # Every task should have run at least once
    assert all(t["runs"] >= 1 for t in stats["tasks"])


def test_rtsched_load_50_tasks_timing_within_3x():
    """Under 50-task load, each task's actual inter-run period should not exceed 3× the requested period."""
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)

    run_times = {}
    lock = threading.Lock()

    def make_task(name, period_ms):
        def _task():
            now = time.perf_counter()
            with lock:
                if name in run_times:
                    gap = (now - run_times[name]) * 1000
                    if f"{name}_max_gap" not in run_times:
                        run_times[f"{name}_max_gap"] = gap
                    else:
                        run_times[f"{name}_max_gap"] = max(run_times[f"{name}_max_gap"], gap)
                run_times[name] = now
        return _task

    # 50 tasks: 10 ms period each (100 Hz, manageable under load)
    for i in range(50):
        sched.register(f"cc_node_{i}", 10, make_task(f"cc_node_{i}", 10))

    time.sleep(0.5)
    sched.stop()

    # Check that no task's max inter-run gap exceeded 3× requested period (30 ms)
    violated = {
        name: gap for name, gap in run_times.items()
        if name.endswith("_max_gap") and gap > 30.0
    }
    assert not violated, f"Tasks exceeded 3× timing: {violated}"


# ---------------------------------------------------------------------------
# 8a-3: Cruise-control workload fixture (SIL integration)
# ---------------------------------------------------------------------------

def test_rtsched_cc_workload_channels_plus_capl():
    """Simulate the CC multi-node scheduler: speed logger + CAN node + CAPL handler tasks."""
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)

    results = {
        "speed_log": 0,
        "can_node_tx": 0,
        "capl_handler": 0,
        "lin_tick": 0,
    }

    def speed_logger():
        results["speed_log"] += 1  # 10 Hz

    def can_node_tx():
        results["can_node_tx"] += 1  # 100 Hz

    def capl_handler():
        results["capl_handler"] += 1  # 10 Hz

    def lin_tick():
        results["lin_tick"] += 1  # 5 Hz

    sched.register("speed_log",    100, speed_logger)   # every 100 ms
    sched.register("can_node_tx",   10, can_node_tx)    # every 10 ms
    sched.register("capl_handler", 100, capl_handler)   # every 100 ms
    sched.register("lin_tick",     200, lin_tick)        # every 200 ms

    time.sleep(0.5)
    sched.stop()

    # 500 ms run: speed_log ~5, can_node_tx ~50, capl_handler ~5, lin_tick ~2
    assert results["speed_log"] >= 3
    assert results["can_node_tx"] >= 30
    assert results["capl_handler"] >= 3
    assert results["lin_tick"] >= 1


# ---------------------------------------------------------------------------
# 8a-4: stats() uptime and tick_count sanity
# ---------------------------------------------------------------------------

def test_rtsched_uptime_increases():
    from opensdv.core.rtsched import RtScheduler
    sched = RtScheduler(tick_hz=1000)
    sched.start()
    time.sleep(0.05)
    s1 = sched.stats()
    time.sleep(0.05)
    s2 = sched.stats()
    sched.stop()
    assert s2["uptime_s"] > s1["uptime_s"]
    assert s2["tick_count"] > s1["tick_count"]
