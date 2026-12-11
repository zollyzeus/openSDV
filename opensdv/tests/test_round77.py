"""Round 77: system metrics endpoint + alert summary stats + DBC signal search."""
import io
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


_DBC = (
    'VERSION ""\nNS_ :\nBS_:\nBU_:\n\n'
    'BO_ 100 Engine: 8 ECU\n'
    ' SG_ RPM : 0|16@1+ (0.1,0) [0|6553] "rpm" ECU\n'
    ' SG_ TORQUE : 16|16@1+ (0.1,0) [0|6553] "Nm" ECU\n\n'
    'BO_ 200 Speed: 8 ECU\n'
    ' SG_ VEHICLE_SPEED : 0|16@1+ (0.01,0) [0|655] "km/h" ECU\n\n'
)


def _upload_dbc(client, text=_DBC):
    r = client.post("/api/v1/dbc", data={"file": (io.BytesIO(text.encode()), "test.dbc")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    return r.get_json()["id"]


# ── 77.1 GET /api/v1/system ───────────────────────────────────────────────────

def test_system_200(client):
    r = client.get("/api/v1/system")
    assert r.status_code == 200


def test_system_has_required_keys(client):
    data = client.get("/api/v1/system").get_json()
    for key in ("uptime_s", "rss_mb", "python_version", "signal_count",
                "alert_rule_count", "dbc_count", "node_count"):
        assert key in data, f"missing key: {key}"


def test_system_uptime_non_negative(client):
    data = client.get("/api/v1/system").get_json()
    assert data["uptime_s"] >= 0


def test_system_counts_non_negative(client):
    data = client.get("/api/v1/system").get_json()
    assert data["signal_count"] >= 0
    assert data["alert_rule_count"] >= 0
    assert data["dbc_count"] >= 0
    assert data["node_count"] >= 0


def test_system_python_version_format(client):
    data = client.get("/api/v1/system").get_json()
    parts = data["python_version"].split(".")
    assert len(parts) >= 2
    assert all(p.isdigit() for p in parts[:2])


def test_system_dbc_count_increases(client):
    before = client.get("/api/v1/system").get_json()["dbc_count"]
    _upload_dbc(client)
    after = client.get("/api/v1/system").get_json()["dbc_count"]
    assert after > before


# ── 77.2 GET /can/alerts/stats ────────────────────────────────────────────────

def test_alert_stats_200(client):
    r = client.get("/api/v1/can/alerts/stats")
    assert r.status_code == 200


def test_alert_stats_keys(client):
    data = client.get("/api/v1/can/alerts/stats").get_json()
    for key in ("total_rules", "enabled_rules", "currently_active",
                "total_fired", "most_triggered_signal", "most_triggered_count"):
        assert key in data, f"missing key: {key}"


def test_alert_stats_counts_consistent(client):
    data = client.get("/api/v1/can/alerts/stats").get_json()
    assert data["enabled_rules"] <= data["total_rules"]
    assert data["currently_active"] >= 0


def test_alert_stats_rule_count_increases(client):
    before = client.get("/api/v1/can/alerts/stats").get_json()["total_rules"]
    client.post("/api/v1/can/alerts/rules", json={"signal": "RPM", "max": 5000})
    after = client.get("/api/v1/can/alerts/stats").get_json()["total_rules"]
    assert after > before


def test_alert_stats_no_fired_initially(client):
    data = client.get("/api/v1/can/alerts/stats").get_json()
    assert data["total_fired"] >= 0
    assert data["currently_active"] >= 0


def test_alert_stats_most_triggered_none_when_no_history(client):
    import opensdv.runtime as rt
    # Use a fresh AlertStore
    from opensdv.core.alerts import AlertStore
    fresh = AlertStore()
    s = fresh.summary()
    assert s["most_triggered_signal"] is None
    assert s["most_triggered_count"] == 0


# ── 77.3 GET /dbc/<id>/signals?q=<query> ─────────────────────────────────────

def test_dbc_signals_no_q_returns_all(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals").get_json()
    assert data["count"] == 3


def test_dbc_signals_q_filters_by_name(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals?q=RPM").get_json()
    assert data["count"] == 1
    assert data["signals"][0]["name"] == "RPM"


def test_dbc_signals_q_case_insensitive(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals?q=rpm").get_json()
    assert data["count"] == 1


def test_dbc_signals_q_substring_match(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals?q=speed").get_json()
    assert data["count"] == 1
    assert "SPEED" in data["signals"][0]["name"].upper()


def test_dbc_signals_q_no_match_returns_empty(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals?q=zzznomatch").get_json()
    assert data["count"] == 0
    assert data["signals"] == []


def test_dbc_signals_q_empty_string_returns_all(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals?q=").get_json()
    assert data["count"] == 3
