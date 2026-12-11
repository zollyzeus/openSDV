"""Round 104: LIN LDF REST — list, get, signals, frames, delete."""
import io
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


_MINIMAL_LDF = b"""
LIN_description_file;
LIN_protocol_version = "2.1";
LIN_language_version = "2.1";
LIN_speed = 19.2 kbps;
Nodes {
  Master: MasterNode, 5 ms, 0.1 ms;
  Slaves: Slave1;
}
Signals {
  EngineSpeed: 8, 0, MasterNode, Slave1;
}
Frames {
  Frame1: 0x01, MasterNode, 2 {
    EngineSpeed, 0;
  }
}
Schedule_tables {
  MainTable {
    Frame1 delay 10 ms;
  }
}
"""


def _upload_ldf(client):
    r = client.post("/api/v1/lin/ldf", data={"file": (io.BytesIO(_MINIMAL_LDF), "test.ldf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 104.1 GET /lin/ldf (list) ─────────────────────────────────────────────────

def test_list_ldfs_200(client):
    r = client.get("/api/v1/lin/ldf")
    assert r.status_code == 200


def test_list_ldfs_empty(client):
    data = client.get("/api/v1/lin/ldf").get_json()
    assert "ldfs" in data


def test_list_ldfs_after_upload(client):
    lid = _upload_ldf(client)
    data = client.get("/api/v1/lin/ldf").get_json()
    ids = [e["id"] for e in data["ldfs"]]
    assert lid in ids


# ── 104.2 GET /lin/ldf/<id> ──────────────────────────────────────────────────

def test_get_ldf_200(client):
    lid = _upload_ldf(client)
    r = client.get(f"/api/v1/lin/ldf/{lid}")
    assert r.status_code == 200


def test_get_ldf_has_summary(client):
    lid = _upload_ldf(client)
    data = client.get(f"/api/v1/lin/ldf/{lid}").get_json()
    assert "speed_kbps" in data
    assert "signals" in data
    assert "frames" in data


def test_get_ldf_404(client):
    r = client.get("/api/v1/lin/ldf/no_such")
    assert r.status_code == 404


# ── 104.3 GET /lin/ldf/<id>/signals ──────────────────────────────────────────

def test_ldf_signals_200(client):
    lid = _upload_ldf(client)
    r = client.get(f"/api/v1/lin/ldf/{lid}/signals")
    assert r.status_code == 200


def test_ldf_signals_has_list(client):
    lid = _upload_ldf(client)
    data = client.get(f"/api/v1/lin/ldf/{lid}/signals").get_json()
    assert "signals" in data
    assert data["count"] >= 1


def test_ldf_signals_404(client):
    r = client.get("/api/v1/lin/ldf/no_such/signals")
    assert r.status_code == 404


# ── 104.4 GET /lin/ldf/<id>/frames ───────────────────────────────────────────

def test_ldf_frames_200(client):
    lid = _upload_ldf(client)
    r = client.get(f"/api/v1/lin/ldf/{lid}/frames")
    assert r.status_code == 200


def test_ldf_frames_has_list(client):
    lid = _upload_ldf(client)
    data = client.get(f"/api/v1/lin/ldf/{lid}/frames").get_json()
    assert "frames" in data
    assert data["count"] >= 1


def test_ldf_frames_404(client):
    r = client.get("/api/v1/lin/ldf/no_such/frames")
    assert r.status_code == 404


# ── 104.5 DELETE /lin/ldf/<id> ───────────────────────────────────────────────

def test_delete_ldf_200(client):
    lid = _upload_ldf(client)
    r = client.delete(f"/api/v1/lin/ldf/{lid}")
    assert r.status_code == 200


def test_delete_ldf_removes_from_list(client):
    lid = _upload_ldf(client)
    client.delete(f"/api/v1/lin/ldf/{lid}")
    data = client.get("/api/v1/lin/ldf").get_json()
    ids = [e["id"] for e in data["ldfs"]]
    assert lid not in ids


def test_delete_ldf_404(client):
    r = client.delete("/api/v1/lin/ldf/no_such")
    assert r.status_code == 404
