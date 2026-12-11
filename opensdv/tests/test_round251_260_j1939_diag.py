"""Rounds 251-260: J1939 extensions, DiagLib and security extensions."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── Round 251: J1939 PGN table summary ────────────────────────────────────────

def test_j1939_pgn_summary_returns_200(client):
    r = client.get("/api/v1/j1939/pgns/summary")
    assert r.status_code == 200


def test_j1939_pgn_summary_shape(client):
    r = client.get("/api/v1/j1939/pgns/summary")
    data = r.get_json()
    assert "pgn_count" in data
    assert "total_spns" in data


def test_j1939_pgn_summary_nonzero(client):
    r = client.get("/api/v1/j1939/pgns/summary")
    data = r.get_json()
    assert data["pgn_count"] > 0


# ── Round 252: J1939 get single PGN ───────────────────────────────────────────

def test_j1939_pgn_get_unknown(client):
    r = client.get("/api/v1/j1939/pgns/0xDEAD")
    assert r.status_code == 404


def test_j1939_pgn_get_invalid(client):
    r = client.get("/api/v1/j1939/pgns/not_a_number")
    assert r.status_code == 400


def test_j1939_pgn_get_eec1(client):
    # EEC1 = 0xF004
    r = client.get("/api/v1/j1939/pgns/0xF004")
    assert r.status_code == 200


def test_j1939_pgn_get_shape(client):
    r = client.get("/api/v1/j1939/pgns/0xF004")
    data = r.get_json()
    assert "pgn" in data
    assert "pgn_hex" in data
    assert "name" in data
    assert "spns" in data


def test_j1939_pgn_get_has_spns(client):
    r = client.get("/api/v1/j1939/pgns/0xF004")
    assert len(r.get_json()["spns"]) > 0


# ── Round 253: J1939 encode SPN values ────────────────────────────────────────

def test_j1939_encode_missing_pgn(client):
    r = client.post("/api/v1/j1939/encode", json={})
    assert r.status_code == 400


def test_j1939_encode_unknown_pgn(client):
    r = client.post("/api/v1/j1939/encode", json={"pgn": 0xDEAD})
    assert r.status_code == 404


def test_j1939_encode_returns_200(client):
    r = client.post("/api/v1/j1939/encode",
                    json={"pgn": 0xF004, "spns": {"EngineSpeed": 1000.0}})
    assert r.status_code == 200


def test_j1939_encode_shape(client):
    r = client.post("/api/v1/j1939/encode",
                    json={"pgn": 0xF004, "spns": {"EngineSpeed": 1000.0}})
    data = r.get_json()
    assert "data" in data
    assert "pgn_hex" in data
    assert "length" in data


def test_j1939_encode_data_length(client):
    r = client.post("/api/v1/j1939/encode",
                    json={"pgn": 0xF004, "spns": {}, "length": 8})
    assert len(r.get_json()["data"]) == 16  # 8 bytes → 16 hex chars


# ── Round 254: J1939 list all SPNs ────────────────────────────────────────────

def test_j1939_spn_list_returns_200(client):
    r = client.get("/api/v1/j1939/spns")
    assert r.status_code == 200


def test_j1939_spn_list_shape(client):
    r = client.get("/api/v1/j1939/spns")
    data = r.get_json()
    assert "spns" in data
    assert "count" in data


def test_j1939_spn_list_nonzero(client):
    r = client.get("/api/v1/j1939/spns")
    assert r.get_json()["count"] > 0


def test_j1939_spn_list_has_pgn_info(client):
    r = client.get("/api/v1/j1939/spns")
    spns = r.get_json()["spns"]
    assert all("pgn" in s and "pgn_name" in s for s in spns)


# ── Round 255: J1939 get single SPN ───────────────────────────────────────────

def test_j1939_spn_get_unknown(client):
    r = client.get("/api/v1/j1939/spns/99999")
    assert r.status_code == 404


def test_j1939_spn_get_engine_speed(client):
    # SPN 190 = EngineSpeed in EEC1
    r = client.get("/api/v1/j1939/spns/190")
    assert r.status_code == 200


def test_j1939_spn_get_shape(client):
    r = client.get("/api/v1/j1939/spns/190")
    data = r.get_json()
    for key in ("spn", "name", "pgn", "unit", "factor", "offset"):
        assert key in data, f"missing key: {key}"


# ── Round 256: DiagLib summary ────────────────────────────────────────────────

def test_diaglib_summary_returns_200(client):
    r = client.get("/api/v1/diaglib/summary")
    assert r.status_code == 200


def test_diaglib_summary_shape(client):
    r = client.get("/api/v1/diaglib/summary")
    data = r.get_json()
    assert "count" in data
    assert "suites" in data


def test_diaglib_summary_is_list(client):
    r = client.get("/api/v1/diaglib/summary")
    assert isinstance(r.get_json()["suites"], list)


# ── Round 257: DiagLib suite info ────────────────────────────────────────────

def test_diaglib_info_unknown(client):
    r = client.get("/api/v1/diaglib/no_such_suite/info")
    assert r.status_code == 404


def test_diaglib_info_first_suite(client):
    r = client.get("/api/v1/diaglib/summary")
    suites = r.get_json()["suites"]
    if not suites:
        pytest.skip("no diaglib suites present")
    first = suites[0]
    r2 = client.get(f"/api/v1/diaglib/{first}/info")
    assert r2.status_code == 200


def test_diaglib_info_shape(client):
    r = client.get("/api/v1/diaglib/summary")
    suites = r.get_json()["suites"]
    if not suites:
        pytest.skip("no diaglib suites present")
    r2 = client.get(f"/api/v1/diaglib/{suites[0]}/info")
    data = r2.get_json()
    assert "name" in data
    assert "size_bytes" in data
    assert "description" in data


# ── Round 258: Protocols extended summary ─────────────────────────────────────

def test_protocols_summary_returns_200(client):
    r = client.get("/api/v1/protocols/summary")
    assert r.status_code == 200


def test_protocols_summary_shape(client):
    r = client.get("/api/v1/protocols/summary")
    data = r.get_json()
    for key in ("uds_servers", "obd_servers", "doip", "someip_services",
                "isotp_sessions", "lin_schedules", "lin_ldf_loaded",
                "flexray", "xcp_sessions", "nm_sessions"):
        assert key in data, f"missing key: {key}"


# ── Round 259: Security algorithm detail ─────────────────────────────────────

def test_security_algorithm_unknown(client):
    r = client.get("/api/v1/can/security/algorithms/no_such_algo")
    assert r.status_code == 404


def test_security_algorithm_xor_demo(client):
    r = client.get("/api/v1/can/security/algorithms/xor-demo")
    assert r.status_code == 200


def test_security_algorithm_shape(client):
    r = client.get("/api/v1/can/security/algorithms/xor-demo")
    data = r.get_json()
    assert "name" in data
    assert "available" in data
    assert data["available"] is True


# ── Round 260: Security compute key ──────────────────────────────────────────

def test_security_compute_missing_seed(client):
    r = client.post("/api/v1/can/security/compute", json={"algorithm": "xor-demo"})
    assert r.status_code == 400


def test_security_compute_unknown_algo(client):
    r = client.post("/api/v1/can/security/compute",
                    json={"algorithm": "no_such", "seed": 0x1234})
    assert r.status_code == 404


def test_security_compute_returns_200(client):
    r = client.post("/api/v1/can/security/compute",
                    json={"algorithm": "xor-demo", "seed": 0x1234})
    assert r.status_code == 200


def test_security_compute_shape(client):
    r = client.post("/api/v1/can/security/compute",
                    json={"algorithm": "xor-demo", "seed": 0x1234})
    data = r.get_json()
    for key in ("algorithm", "seed", "key", "key_hex"):
        assert key in data, f"missing key: {key}"


def test_security_compute_hex_seed(client):
    r = client.post("/api/v1/can/security/compute",
                    json={"algorithm": "xor-demo", "seed": "0x5678"})
    assert r.status_code == 200
    assert r.get_json()["seed"] == 0x5678
