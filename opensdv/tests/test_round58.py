"""Round 58: DBC hot reload — DbcStore.reload, POST /api/v1/can/dbc/<id>/reload."""
import pytest
import tempfile
from pathlib import Path
from opensdv.core.dbc_store import DbcStore


# ── test DBC content ─────────────────────────────────────────────────────────

_DBC_V1 = '''\
VERSION ""
NS_ :
BS_:
BU_:

BO_ 256 ENGINE: 8 Vector__XXX
 SG_ RPM : 0|16@1+ (0.25,0) [0|16383.75] "rpm" Vector__XXX

'''

_DBC_V2 = '''\
VERSION ""
NS_ :
BS_:
BU_:

BO_ 256 ENGINE: 8 Vector__XXX
 SG_ RPM : 0|16@1+ (0.25,0) [0|16383.75] "rpm" Vector__XXX
 SG_ TEMP : 16|8@1+ (1,-40) [-40|215] "degC" Vector__XXX

'''

_DBC_EMPTY = '''\
VERSION ""
NS_ :
BS_:
BU_:

'''


# ── 58.1 DbcStore.reload ─────────────────────────────────────────────────────

def _store_with_dbc(text=_DBC_V1):
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", text)
        yield store, rec["id"]


def test_reload_returns_record():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        result = store.reload(dbc_id)
        assert result is not None
        assert result["id"] == dbc_id


def test_reload_updates_message_count():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        assert rec["signal_count"] == 1
        # overwrite with V2 (2 signals)
        (Path(tmpdir) / dbc_id / "test.dbc").write_text(_DBC_V2)
        updated = store.reload(dbc_id)
        assert updated["signal_count"] == 2


def test_reload_swaps_in_memory_messages():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        (Path(tmpdir) / dbc_id / "test.dbc").write_text(_DBC_V2)
        store.reload(dbc_id)
        # V2 has TEMP signal in message 256
        msgs = store.databases[dbc_id]["messages"]
        assert "TEMP" in msgs[256].signals


def test_reload_unknown_id_returns_none():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        assert store.reload("bad_id") is None


def test_reload_missing_file_raises():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        (Path(tmpdir) / dbc_id / "test.dbc").unlink()
        with pytest.raises(ValueError, match="not found"):
            store.reload(dbc_id)


def test_reload_empty_dbc_raises():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        (Path(tmpdir) / dbc_id / "test.dbc").write_text(_DBC_EMPTY)
        with pytest.raises(ValueError, match="no BO_"):
            store.reload(dbc_id)


def test_reload_adds_reloaded_timestamp():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        updated = store.reload(dbc_id)
        assert "reloaded" in updated


def test_reload_persists_to_meta_json():
    with tempfile.TemporaryDirectory() as tmpdir:
        store = DbcStore(root=Path(tmpdir))
        rec = store.add("test.dbc", _DBC_V1)
        dbc_id = rec["id"]
        (Path(tmpdir) / dbc_id / "test.dbc").write_text(_DBC_V2)
        store.reload(dbc_id)
        import json
        meta = json.loads((Path(tmpdir) / dbc_id / "meta.json").read_text())
        assert meta["signal_count"] == 2


# ── 58.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload_dbc(client, text=_DBC_V1, filename="test.dbc"):
    import io
    data = {"file": (io.BytesIO(text.encode()), filename)}
    r = client.post("/api/v1/dbc", data=data, content_type="multipart/form-data")
    body = r.get_json()
    assert body is not None and "id" in body, f"DBC upload failed: {r.status_code} {body}"
    return body["id"]


def test_reload_endpoint_200(client):
    dbc_id = _upload_dbc(client)
    r = client.post(f"/api/v1/can/dbc/{dbc_id}/reload")
    assert r.status_code == 200


def test_reload_endpoint_shape(client):
    dbc_id = _upload_dbc(client)
    r = client.post(f"/api/v1/can/dbc/{dbc_id}/reload")
    body = r.get_json()
    assert body["reloaded"] is True
    assert "record" in body


def test_reload_endpoint_not_found(client):
    r = client.post("/api/v1/can/dbc/bad_id/reload")
    assert r.status_code == 404


def test_reload_endpoint_record_has_id(client):
    dbc_id = _upload_dbc(client)
    r = client.post(f"/api/v1/can/dbc/{dbc_id}/reload")
    assert r.get_json()["record"]["id"] == dbc_id


def test_reload_endpoint_updates_signal_count(client):
    import opensdv.runtime as rt
    dbc_id = _upload_dbc(client, _DBC_V1)
    # Overwrite the on-disk file with V2
    dbc_path = rt.dbcs.root / dbc_id / "test.dbc"
    dbc_path.write_text(_DBC_V2)
    r = client.post(f"/api/v1/can/dbc/{dbc_id}/reload")
    assert r.get_json()["record"]["signal_count"] == 2
