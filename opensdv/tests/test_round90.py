"""Round 90: Signal export improvements."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 90.1 GET /can/signals/<name>/export ──────────────────────────────────────

def test_signal_export_unknown_404(client):
    r = client.get("/api/v1/can/signals/NO_SUCH_SIGNAL_90/export")
    assert r.status_code == 404


def test_signal_export_json_known(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["SPEED_90"] = {"value": 55.0, "unit": "km/h", "message": "M", "time": 1.0}
    r = client.get("/api/v1/can/signals/SPEED_90/export?format=json")
    assert r.status_code == 200
    assert b"SPEED_90" in r.data


def test_signal_export_csv_content_type(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["SPEED_CSV_90"] = {"value": 55.0, "unit": "km/h", "message": "M", "time": 1.0}
    r = client.get("/api/v1/can/signals/SPEED_CSV_90/export?format=csv")
    assert r.status_code == 200
    assert "text/csv" in r.content_type


def test_signal_export_json_has_rows(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["TEMP_EXP_90"] = {"value": 100.0, "unit": "C", "message": "M", "time": 1.0}
    data = client.get("/api/v1/can/signals/TEMP_EXP_90/export?format=json").get_json()
    assert "count" in data
    assert "rows" in data


# ── 90.2 POST /can/signals/bulk-export ───────────────────────────────────────

def test_bulk_export_200(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["A_90"] = {"value": 1.0, "unit": "", "message": "M", "time": 1.0}
    sig_store.latest["B_90"] = {"value": 2.0, "unit": "", "message": "M", "time": 1.0}
    r = client.post("/api/v1/can/signals/bulk-export", json={"signals": ["A_90", "B_90"]})
    assert r.status_code == 200


def test_bulk_export_content_type(client):
    r = client.post("/api/v1/can/signals/bulk-export", json={"signals": []})
    assert r.status_code == 400


def test_bulk_export_missing_signals_400(client):
    r = client.post("/api/v1/can/signals/bulk-export", json={})
    assert r.status_code == 400


def test_bulk_export_csv_rows(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["C_90"] = {"value": 3.0, "unit": "", "message": "M", "time": 1.0}
    r = client.post("/api/v1/can/signals/bulk-export", json={"signals": ["C_90"]})
    assert r.status_code == 200
    assert b"signal" in r.data  # CSV header


# ── 90.3 POST /can/signals/snapshot/save ─────────────────────────────────────

def test_snapshot_save_201(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["RPM_90"] = {"value": 1000.0, "unit": "rpm", "message": "M", "time": 1.0}
    r = client.post("/api/v1/can/signals/snapshot/save", json={"name": "snap_test_90"})
    assert r.status_code == 201


def test_snapshot_save_has_id(client):
    from opensdv.runtime import signals as sig_store
    sig_store.latest["VOLTAGE_90"] = {"value": 12.0, "unit": "V", "message": "M", "time": 1.0}
    data = client.post("/api/v1/can/signals/snapshot/save",
                       json={"name": "snap_id_90"}).get_json()
    assert "id" in data


def test_snapshot_save_missing_name_400(client):
    r = client.post("/api/v1/can/signals/snapshot/save", json={})
    assert r.status_code == 400
