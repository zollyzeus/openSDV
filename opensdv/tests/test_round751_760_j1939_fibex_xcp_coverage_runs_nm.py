"""Rounds 751-760: J1939 SPN single entry, FIBEX ECU count, XCP session stats,
coverage requirements/failed/unknown/trends counts, script runs count, single run,
NM instance config."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 751: J1939 SPN single entry condensed summary ──────────────────────

def test_j1939_spn_summary_unknown(client):
    r = client.get("/api/v1/j1939/spns/99999999/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_j1939_spn_summary_valid(client):
    r = client.get("/api/v1/j1939/spns/count/summary")
    count = r.get_json().get("spn_count", 0)
    if count == 0:
        pytest.skip("No SPNs loaded")
    # get a known SPN from the list endpoint
    r2 = client.get("/api/v1/j1939/spns")
    if r2.status_code != 200:
        pytest.skip("SPN list unavailable")
    spns = r2.get_json().get("spns", [])
    if not spns:
        pytest.skip("Empty SPN list")
    spn_num = spns[0]["spn"]
    r3 = client.get(f"/api/v1/j1939/spns/{spn_num}/summary")
    assert r3.status_code == 200
    data = r3.get_json()
    assert "spn" in data
    assert "name" in data
    assert "pgn" in data


# ── Round 752: FIBEX ECU count condensed summary ─────────────────────────────

def test_fibex_ecus_count_unknown(client):
    r = client.get("/api/v1/fibex/no_such_752/ecus/count/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 753: XCP session stats condensed summary ───────────────────────────

def test_xcp_session_stats_unknown(client):
    r = client.get("/api/v1/xcp/sessions/no_such_753/stats/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 754: Coverage requirements count condensed summary ─────────────────

def test_coverage_requirements_count_returns_200(client):
    r = client.get("/api/v1/coverage/requirements/count/summary")
    assert r.status_code == 200


def test_coverage_requirements_count_shape(client):
    r = client.get("/api/v1/coverage/requirements/count/summary")
    data = r.get_json()
    assert "requirement_count" in data
    assert isinstance(data["requirement_count"], int)
    assert data["requirement_count"] >= 0


# ── Round 755: Coverage failed count condensed summary ───────────────────────

def test_coverage_failed_count_returns_200(client):
    r = client.get("/api/v1/coverage/failed/count/summary")
    assert r.status_code == 200


def test_coverage_failed_count_shape(client):
    r = client.get("/api/v1/coverage/failed/count/summary")
    data = r.get_json()
    assert "failed_count" in data
    assert isinstance(data["failed_count"], int)
    assert data["failed_count"] >= 0


# ── Round 756: Coverage unknown count condensed summary ──────────────────────

def test_coverage_unknown_count_returns_200(client):
    r = client.get("/api/v1/coverage/unknown/count/summary")
    assert r.status_code == 200


def test_coverage_unknown_count_shape(client):
    r = client.get("/api/v1/coverage/unknown/count/summary")
    data = r.get_json()
    assert "unknown_count" in data
    assert isinstance(data["unknown_count"], int)


# ── Round 757: Coverage trends condensed summary ─────────────────────────────

def test_coverage_trends_returns_200(client):
    r = client.get("/api/v1/coverage/trends/summary")
    assert r.status_code == 200


def test_coverage_trends_shape(client):
    r = client.get("/api/v1/coverage/trends/summary")
    data = r.get_json()
    assert "entry_count" in data
    assert "latest_pass_pct" in data
    assert isinstance(data["entry_count"], int)


# ── Round 758: Script runs count condensed summary ───────────────────────────

def test_runs_count_returns_200(client):
    r = client.get("/api/v1/runs/count/summary")
    assert r.status_code == 200


def test_runs_count_shape(client):
    r = client.get("/api/v1/runs/count/summary")
    data = r.get_json()
    assert "run_count" in data
    assert isinstance(data["run_count"], int)
    assert data["run_count"] >= 0


# ── Round 759: Single run condensed summary ──────────────────────────────────

def test_run_summary_unknown(client):
    r = client.get("/api/v1/runs/no_such_759/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 760: NM session config condensed summary ───────────────────────────

def test_nm_instance_config_unknown(client):
    r = client.get("/api/v1/can/nm/instances/no_such_760/config/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()
