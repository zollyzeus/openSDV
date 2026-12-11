"""GET /metrics: Prometheus exposition of live platform state. Each test drives real activity (CAN frames
on vcan0, a real vECU boot, real real-time ticks, real job-queue runs) and checks the numbers moved."""
import time
from pathlib import Path

import pytest
from prometheus_client.parser import text_string_to_metric_families

from opensdv.config import find_renode
from opensdv.core.rtsched import rt
from opensdv.runtime import channels, jobs
from opensdv.web.api_platform import manager as vecu_manager

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
requires_renode = pytest.mark.skipif(find_renode() is None, reason="Renode not installed")


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _scrape(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.mimetype == "text/plain"
    text = r.get_data(as_text=True)
    families = {f.name: f for f in text_string_to_metric_families(text)}  # raises on invalid exposition
    return text, families


def _value(families, metric, **labels):
    """Sample value for `metric` with exactly these labels (the counter's _total suffix is handled)."""
    for fam in families.values():
        for s in fam.samples:
            if s.name in (metric, metric + "_total") and all(s.labels.get(k) == v for k, v in labels.items()):
                return s.value
    raise AssertionError(f"no sample {metric} {labels}")


def _wait_for(predicate, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_exposition_is_valid_and_lists_platform_families(client):
    text, families = _scrape(client)
    for name in ("opensdv_can_frames", "opensdv_can_frames_per_second", "opensdv_vecu_state",
                 "opensdv_rt_ticks", "opensdv_rt_jitter_ms", "opensdv_rt_task_overruns",
                 "opensdv_pipeline_verdicts"):
        assert name in families, name
        assert f"# HELP {name}" in text and f"# TYPE {name}" in text


def test_can_frame_counter_moves_with_real_traffic(client):
    channels.start_all()  # the bus monitor must run for frames to be counted
    base = _frames(client)
    n = 7
    for i in range(n):
        r = client.post("/api/v1/can/send", json={"id": 0x7E0 + i, "data": "01020304", "channel": "vcan0"})
        assert r.status_code in (200, 201, 202), r.get_json()
    assert _wait_for(lambda: _frames(client) >= base + n)
    _, after = _scrape(client)
    assert _value(after, "opensdv_can_frames", channel="vcan0") - base >= n
    assert _value(after, "opensdv_can_frames_per_second", channel="vcan0") > 0


def _has(families, name, channel):
    return any(s.labels.get("channel") == channel for f in [families[name]] for s in f.samples)


def _frames(client):
    _, fam = _scrape(client)
    return _value(fam, "opensdv_can_frames", channel="vcan0") if _has(fam, "opensdv_can_frames", "vcan0") else 0


def test_rt_scheduler_ticks_and_task_runs_move(client):
    rt.start()
    seen = {"runs": 0}
    rt.register("metrics_test_probe", 10, lambda: seen.__setitem__("runs", seen["runs"] + 1))
    try:
        _, before = _scrape(client)
        ticks0 = _value(before, "opensdv_rt_ticks")
        assert _wait_for(lambda: seen["runs"] >= 5)
        _, after = _scrape(client)
        assert _value(after, "opensdv_rt_ticks") > ticks0
        assert _value(after, "opensdv_rt_running") == 1
        assert _value(after, "opensdv_rt_task_runs", task="metrics_test_probe") >= 5
    finally:
        rt.unregister("metrics_test_probe")


def test_pipeline_verdicts_count_real_job_outcomes(client):
    def passing(ctx):
        return {"verdict": "pass"}

    def failing(ctx):
        return {"verdict": "fail"}

    def erroring(ctx):
        raise RuntimeError("boom")

    jobs_run = [jobs.submit("pipeline", f) for f in (passing, failing, erroring)]
    assert _wait_for(lambda: all(j.finished_at for j in jobs_run))
    _, fam = _scrape(client)
    # The verdict gauge counts the retained job history, so compare against what the queue holds now.
    expected = {"pass": 0, "fail": 0, "error": 0, "cancelled": 0}
    for j in jobs.list("pipeline"):
        if j.status == "done":
            expected["pass" if j.result.get("verdict") == "pass" else "fail"] += 1
        elif j.status == "failed":
            expected["error"] += 1
        elif j.status == "cancelled":
            expected["cancelled"] += 1
    for verdict, n in expected.items():
        assert _value(fam, "opensdv_pipeline_verdicts", verdict=verdict) == n
    assert expected["pass"] >= 1 and expected["fail"] >= 1 and expected["error"] >= 1


def test_vecu_state_gauge_tracks_lifecycle(client):
    sample = SAMPLES / "stm32f4_hello" / "stm32f4_hello.elf"
    with open(sample, "rb") as f:
        r = client.post("/api/v1/binaries", data={"file": (f, sample.name)}, content_type="multipart/form-data")
    assert r.status_code == 201
    binary_id = r.get_json()["id"]
    ecu = client.post("/api/v1/vecu", json={"name": "Metrics_MCU", "platform": "MCU",
                                            "binary_id": binary_id}).get_json()
    try:
        _, fam = _scrape(client)
        assert _value(fam, "opensdv_vecu_state", ecu_id=ecu["id"], name="Metrics_MCU", platform="MCU") == 0
        if find_renode() is None:
            pytest.skip("Renode not installed: stopped state checked, running state needs Renode")
        assert client.post(f"/api/v1/vecu/{ecu['id']}/start").status_code == 200
        _, fam = _scrape(client)
        assert _value(fam, "opensdv_vecu_state", ecu_id=ecu["id"], name="Metrics_MCU", platform="MCU") == 1
    finally:
        client.post(f"/api/v1/vecu/{ecu['id']}/stop")
        vecu_manager.ecus.pop(ecu["id"], None)
