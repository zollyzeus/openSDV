"""Round 72: DBC signal listing — GET /dbc/<id>/signals."""
import pytest
from opensdv.core.dbc_store import DbcStore
from opensdv.core.dbc import Message, Signal


# ── 72.1 DbcStore.list_signals unit tests ────────────────────────────────────

_MINIMAL_DBC = '''\
VERSION ""
NS_ :
BS_:
BU_:

BO_ 100 EngineData: 8 Vector__XXX
 SG_ RPM : 0|16@1+ (0.25,0) [0|16383] "rpm" Vector__XXX
 SG_ TEMP : 16|8@1+ (1,-40) [-40|215] "degC" Vector__XXX

'''


def _store_with_dbc():
    store = DbcStore()
    rec = store.add("test.dbc", _MINIMAL_DBC)
    return store, rec["id"]


def test_list_signals_returns_list():
    store, dbc_id = _store_with_dbc()
    sigs = store.list_signals(dbc_id)
    assert isinstance(sigs, list)
    assert len(sigs) == 2


def test_list_signals_has_required_fields():
    store, dbc_id = _store_with_dbc()
    sig = store.list_signals(dbc_id)[0]
    for field in ("name", "message", "message_id", "unit", "minimum", "maximum",
                  "factor", "offset", "start", "length", "big_endian", "signed"):
        assert field in sig, f"missing field: {field}"


def test_list_signals_message_id_correct():
    store, dbc_id = _store_with_dbc()
    for sig in store.list_signals(dbc_id):
        assert sig["message_id"] == 100
        assert sig["message"] == "EngineData"


def test_list_signals_names_present():
    store, dbc_id = _store_with_dbc()
    names = {s["name"] for s in store.list_signals(dbc_id)}
    assert "RPM" in names
    assert "TEMP" in names


def test_list_signals_unknown_id_returns_none():
    store = DbcStore()
    assert store.list_signals("does_not_exist") is None


# ── 72.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


_REST_DBC = (
    'VERSION ""\nNS_ :\nBS_:\nBU_:\n\n'
    'BO_ 200 Powertrain: 8 ECU\n'
    ' SG_ SPEED : 0|16@1+ (0.01,0) [0|655] "km/h" ECU\n'
    ' SG_ GEAR : 16|4@1+ (1,0) [0|8] "" ECU\n\n'
)


def _upload_dbc(client):
    import io
    data = {"file": (io.BytesIO(_REST_DBC.encode()), "signals_test.dbc")}
    r = client.post("/api/v1/dbc", data=data, content_type="multipart/form-data")
    assert r.status_code in (200, 201), r.get_data(as_text=True)
    return r.get_json()["id"]


def test_dbc_signals_200(client):
    dbc_id = _upload_dbc(client)
    r = client.get(f"/api/v1/dbc/{dbc_id}/signals")
    assert r.status_code == 200


def test_dbc_signals_returns_count(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals").get_json()
    assert data["count"] == 2
    assert len(data["signals"]) == 2


def test_dbc_signals_includes_dbc_id(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals").get_json()
    assert data["dbc_id"] == dbc_id


def test_dbc_signals_signal_names(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals").get_json()
    names = {s["name"] for s in data["signals"]}
    assert "SPEED" in names
    assert "GEAR" in names


def test_dbc_signals_has_message_context(client):
    dbc_id = _upload_dbc(client)
    data = client.get(f"/api/v1/dbc/{dbc_id}/signals").get_json()
    sig = next(s for s in data["signals"] if s["name"] == "SPEED")
    assert sig["message"] == "Powertrain"
    assert sig["message_id"] == 200
    assert sig["unit"] == "km/h"


def test_dbc_signals_unknown_id_404(client):
    r = client.get("/api/v1/dbc/no_such_dbc/signals")
    assert r.status_code == 404
