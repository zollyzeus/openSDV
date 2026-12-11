"""Round 46: Prometheus metrics endpoint — GET /api/v1/can/metrics."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 46.1 response shape ───────────────────────────────────────────────────────

def test_metrics_returns_200(client):
    r = client.get("/api/v1/can/metrics")
    assert r.status_code == 200


def test_metrics_content_type(client):
    r = client.get("/api/v1/can/metrics")
    assert r.content_type.startswith("text/plain")


def test_metrics_not_json(client):
    r = client.get("/api/v1/can/metrics")
    assert r.get_json() is None


# ── 46.2 required metric names ────────────────────────────────────────────────

def _lines(client):
    return client.get("/api/v1/can/metrics").data.decode()


def test_metrics_has_help_lines(client):
    body = _lines(client)
    assert "# HELP " in body


def test_metrics_has_type_lines(client):
    body = _lines(client)
    assert "# TYPE " in body


def test_metrics_signals_tracked(client):
    body = _lines(client)
    assert "opensdv_signals_tracked" in body


def test_metrics_active_alerts(client):
    body = _lines(client)
    assert "opensdv_active_alerts" in body


def test_metrics_recording_active(client):
    body = _lines(client)
    assert "opensdv_recording_active" in body


def test_metrics_recording_rows(client):
    body = _lines(client)
    assert "opensdv_recording_rows" in body


def test_metrics_nodes_total(client):
    body = _lines(client)
    assert "opensdv_nodes_total" in body


def test_metrics_jobs_active(client):
    body = _lines(client)
    assert "opensdv_jobs_active" in body


def test_metrics_jobs_total(client):
    body = _lines(client)
    assert "opensdv_jobs_total" in body


# ── 46.3 values reflect runtime state ─────────────────────────────────────────

def test_metrics_signals_tracked_count(client):
    import opensdv.runtime as rt
    import time
    with rt.signals._lock:
        rt.signals.latest["METRICS_TEST_SIG"] = {
            "value": 1.0, "unit": "", "message": "M", "time": time.time()}
    body = _lines(client)
    # find the line
    lines = [l for l in body.splitlines() if "opensdv_signals_tracked" in l and not l.startswith("#")]
    assert lines
    count = int(float(lines[0].split()[-1]))
    assert count >= 1


def test_metrics_active_alerts_reflects_store(client):
    import opensdv.runtime as rt
    import time
    rt.alerts._active["metrics_test_rule"] = {
        "rule_id": "metrics_test_rule", "signal": "X", "kind": "high",
        "value": 999, "threshold": 100, "time": time.time()}
    body = _lines(client)
    lines = [l for l in body.splitlines() if "opensdv_active_alerts" in l and not l.startswith("#")]
    assert lines
    count = int(float(lines[0].split()[-1]))
    assert count >= 1
    rt.alerts._active.pop("metrics_test_rule", None)


def test_metrics_recording_active_while_recording(client):
    import opensdv.runtime as rt
    rt.recording.start()
    body = _lines(client)
    rt.recording.stop()
    lines = [l for l in body.splitlines()
             if "opensdv_recording_active" in l and not l.startswith("#")]
    assert any(l.endswith(" 1") for l in lines)


def test_metrics_nodes_total_counts_nodes(client):
    import opensdv.runtime as rt
    initial = len(rt.registry.nodes)
    body = _lines(client)
    lines = [l for l in body.splitlines()
             if "opensdv_nodes_total" in l and not l.startswith("#")]
    assert lines
    count = int(float(lines[0].split()[-1]))
    assert count == initial


# ── 46.4 Prometheus format validity ──────────────────────────────────────────

def test_metrics_each_help_followed_by_type(client):
    """Every # HELP line must be immediately followed by a # TYPE line."""
    lines = [l for l in _lines(client).splitlines()
             if l.startswith("# HELP") or l.startswith("# TYPE")]
    for i in range(0, len(lines) - 1, 2):
        assert lines[i].startswith("# HELP")
        assert lines[i + 1].startswith("# TYPE")


def test_metrics_no_empty_metric_lines(client):
    data_lines = [l for l in _lines(client).splitlines()
                  if l and not l.startswith("#")]
    for l in data_lines:
        parts = l.split()
        assert len(parts) >= 2, f"malformed metric line: {l!r}"
        float(parts[-1])  # value must be a number
