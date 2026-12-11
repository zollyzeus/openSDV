"""Rounds 481-490: node signals summary, FIBEX frames/ECUs summary, LDF nodes summary,
SOME/IP service summary and status, OBD session summary, job progress,
DBC signals summary, node TX summary."""
import pytest


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def node_id(client):
    r = client.post("/api/v1/can/nodes",
                    json={"name": "ECU_481", "role": "ECU", "channel": "can0"})
    if r.status_code not in (200, 201):
        pytest.skip(f"Node creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def dbc_id(client):
    r = client.post("/api/v1/dbc", json={"name": "test481.dbc"})
    if r.status_code not in (200, 201):
        pytest.skip(f"DBC creation failed: {r.get_data(as_text=True)}")
    return r.get_json().get("id")


@pytest.fixture
def someip_sid(client):
    r = client.post("/api/v1/someip/services",
                    json={"service_id": "0x1234", "instance_id": "0x0001",
                          "host": "127.0.0.1", "port": 30490})
    if r.status_code != 201:
        pytest.skip(f"SOME/IP service creation failed: {r.get_data(as_text=True)}")
    return r.get_json()["id"]


# ── Round 481: CAN node signals summary ──────────────────────────────────────

def test_can_node_signals_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_481/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_signals_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/signals/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "tx_message_count" in data
    assert "rx_message_count" in data


def test_can_node_signals_summary_types(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/signals/summary")
    data = r.get_json()
    assert isinstance(data["tx_message_count"], int)
    assert isinstance(data["rx_message_count"], int)


# ── Round 482: FIBEX frames condensed summary ─────────────────────────────────

def test_fibex_frames_summary_unknown(client):
    r = client.get("/api/v1/fibex/no_such_482/frames/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_frames_summary_shape(client):
    r = client.get("/api/v1/fibex")
    if r.status_code != 200:
        pytest.skip("FIBEX listing unavailable")
    fibexes = r.get_json().get("fibexes", [])
    if not fibexes:
        pytest.skip("no FIBEX files loaded")
    fid = fibexes[0]["id"]
    r2 = client.get(f"/api/v1/fibex/{fid}/frames/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "frame_count" in data
    assert isinstance(data["frame_count"], int)


# ── Round 483: LDF nodes condensed summary ───────────────────────────────────

def test_lin_ldf_nodes_summary_unknown(client):
    r = client.get("/api/v1/lin/ldf/no_such_483/nodes/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_lin_ldf_nodes_summary_shape(client):
    r = client.get("/api/v1/lin/ldf")
    if r.status_code != 200:
        pytest.skip("LDF listing unavailable")
    ldfs = r.get_json().get("ldfs", r.get_json().get("ldf_files", []))
    if not ldfs:
        pytest.skip("no LDF files loaded")
    lid = ldfs[0]["id"]
    r2 = client.get(f"/api/v1/lin/ldf/{lid}/nodes/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "slave_count" in data
    assert "master" in data


# ── Round 484: SOME/IP service condensed summary ─────────────────────────────

def test_someip_service_summary_unknown(client):
    r = client.get("/api/v1/someip/services/no_such_484/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_someip_service_summary_shape(client, someip_sid):
    r = client.get(f"/api/v1/someip/services/{someip_sid}/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "method_count" in data
    assert "running" in data


def test_someip_service_summary_types(client, someip_sid):
    r = client.get(f"/api/v1/someip/services/{someip_sid}/summary")
    data = r.get_json()
    assert isinstance(data["method_count"], int)
    assert isinstance(data["running"], bool)


# ── Round 485: OBD session condensed summary ──────────────────────────────────

def test_obd_session_summary_unknown(client):
    r = client.get("/api/v1/obd/sessions/no_such_485/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_obd_session_summary_shape(client):
    r = client.post("/api/v1/obd/simulate",
                    json={"channel": "can0", "pids": []})
    if r.status_code not in (200, 201):
        pytest.skip("OBD simulate unavailable")
    data = r.get_json()
    sid = data.get("session_id") or data.get("id")
    r2 = client.get(f"/api/v1/obd/sessions/{sid}/summary")
    assert r2.status_code == 200
    d = r2.get_json()
    assert "session_id" in d
    assert "pid_count" in d
    assert "running" in d


# ── Round 486: FIBEX ECUs condensed summary ───────────────────────────────────

def test_fibex_ecus_summary_unknown(client):
    r = client.get("/api/v1/fibex/no_such_486/ecus/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_fibex_ecus_summary_shape(client):
    r = client.get("/api/v1/fibex")
    if r.status_code != 200:
        pytest.skip("FIBEX listing unavailable")
    fibexes = r.get_json().get("fibexes", [])
    if not fibexes:
        pytest.skip("no FIBEX files loaded")
    fid = fibexes[0]["id"]
    r2 = client.get(f"/api/v1/fibex/{fid}/ecus/summary")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "id" in data
    assert "ecu_count" in data
    assert isinstance(data["ecu_count"], int)


# ── Round 487: Job progress condensed summary ────────────────────────────────

def test_job_progress_summary_unknown(client):
    r = client.get("/api/v1/jobs/no_such_487/progress/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


# ── Round 488: DBC signals condensed summary ─────────────────────────────────

def test_dbc_signals_summary_unknown(client):
    r = client.get("/api/v1/dbc/no_such_488/signals/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_dbc_signals_summary_shape(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signals/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "dbc_id" in data
    assert "signal_count" in data


def test_dbc_signals_summary_types(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/signals/summary")
    data = r.get_json()
    assert isinstance(data["signal_count"], int)


# ── Round 489: SOME/IP service status condensed summary ──────────────────────

def test_someip_service_status_summary_unknown(client):
    r = client.get("/api/v1/someip/services/no_such_489/status/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_someip_service_status_summary_shape(client, someip_sid):
    r = client.get(f"/api/v1/someip/services/{someip_sid}/status/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "id" in data
    assert "running" in data
    assert isinstance(data["running"], bool)


# ── Round 490: CAN node TX messages condensed summary ────────────────────────

def test_can_node_tx_summary_unknown(client):
    r = client.get("/api/v1/can/nodes/no_such_490/tx/summary")
    assert r.status_code == 404
    assert "error" in r.get_json()


def test_can_node_tx_summary_shape(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/tx/summary")
    assert r.status_code == 200
    data = r.get_json()
    assert "node_id" in data
    assert "tx_message_count" in data
    assert "sent" in data


def test_can_node_tx_summary_types(client, node_id):
    r = client.get(f"/api/v1/can/nodes/{node_id}/tx/summary")
    data = r.get_json()
    assert isinstance(data["tx_message_count"], int)
    assert isinstance(data["sent"], int)
