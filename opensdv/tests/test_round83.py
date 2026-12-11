"""Round 83: DBC message filter + DBC diff + named recording sessions."""
import io
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


_DBC_A = (
    'VERSION ""\nNS_ :\nBS_:\nBU_:\n\n'
    'BO_ 100 Engine: 8 ECU\n'
    ' SG_ RPM : 0|16@1+ (0.1,0) [0|6553] "rpm" ECU\n\n'
    'BO_ 200 Brakes: 8 ECU\n'
    ' SG_ BRAKE_PRESS : 0|16@1+ (0.01,0) [0|100] "bar" ECU\n\n'
)

_DBC_B = (
    'VERSION ""\nNS_ :\nBS_:\nBU_:\n\n'
    'BO_ 100 Engine: 8 ECU\n'
    ' SG_ RPM : 0|16@1+ (0.2,0) [0|6553] "rpm" ECU\n\n'  # factor changed
    'BO_ 300 Climate: 8 ECU\n'
    ' SG_ TEMP : 0|8@1+ (1,0) [0|100] "C" ECU\n\n'
)


def _upload(client, text):
    r = client.post("/api/v1/dbc", data={"file": (io.BytesIO(text.encode()), "test.dbc")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    return r.get_json()["id"]


# ── 83.1 DBC message filter ───────────────────────────────────────────────────

def test_dbc_filter_set_200(client):
    dbc_id = _upload(client, _DBC_A)
    r = client.post(f"/api/v1/can/dbc/{dbc_id}/filter", json={"ids": [100]})
    assert r.status_code == 200


def test_dbc_filter_returns_ids(client):
    dbc_id = _upload(client, _DBC_A)
    data = client.post(f"/api/v1/can/dbc/{dbc_id}/filter", json={"ids": [100, 200]}).get_json()
    assert sorted(data["filter"]) == [100, 200]


def test_dbc_filter_get_200(client):
    dbc_id = _upload(client, _DBC_A)
    client.post(f"/api/v1/can/dbc/{dbc_id}/filter", json={"ids": [100]})
    r = client.get(f"/api/v1/can/dbc/{dbc_id}/filter")
    assert r.status_code == 200
    assert r.get_json()["filter"] == [100]


def test_dbc_filter_clear_204(client):
    dbc_id = _upload(client, _DBC_A)
    client.post(f"/api/v1/can/dbc/{dbc_id}/filter", json={"ids": [100]})
    r = client.delete(f"/api/v1/can/dbc/{dbc_id}/filter")
    assert r.status_code == 204


def test_dbc_filter_cleared_returns_null(client):
    dbc_id = _upload(client, _DBC_A)
    client.post(f"/api/v1/can/dbc/{dbc_id}/filter", json={"ids": [100]})
    client.delete(f"/api/v1/can/dbc/{dbc_id}/filter")
    data = client.get(f"/api/v1/can/dbc/{dbc_id}/filter").get_json()
    assert data["filter"] is None


def test_dbc_filter_unknown_404(client):
    r = client.post("/api/v1/can/dbc/no_such/filter", json={"ids": [100]})
    assert r.status_code == 404


def test_dbc_filter_restricts_message_maps(client):
    """After filtering DBC to only ID=100, that DBC's message map should not contain 200."""
    from opensdv.core.dbc_store import DbcStore
    from opensdv.config import RUNTIME_DIR
    import tempfile, pathlib
    store = DbcStore(pathlib.Path(tempfile.mkdtemp()))
    store.add("test.dbc", _DBC_A)  # adds IDs 100 and 200
    dbc_id = list(store.databases)[0]
    # Before filter: both IDs present
    maps_before = store.message_maps()
    assert any(200 in m for m in maps_before)
    # After filter to only ID 100: 200 should not appear
    store.set_filter(dbc_id, [100])
    maps_after = store.message_maps()
    assert not any(200 in m for m in maps_after)
    assert any(100 in m for m in maps_after)


# ── 83.2 DBC diff ─────────────────────────────────────────────────────────────

def test_dbc_diff_200(client):
    a = _upload(client, _DBC_A)
    b = _upload(client, _DBC_B)
    r = client.get(f"/api/v1/can/dbc/diff?a={a}&b={b}")
    assert r.status_code == 200


def test_dbc_diff_sections(client):
    a = _upload(client, _DBC_A)
    b = _upload(client, _DBC_B)
    data = client.get(f"/api/v1/can/dbc/diff?a={a}&b={b}").get_json()
    for key in ("added", "removed", "changed", "added_count", "removed_count", "changed_count"):
        assert key in data, f"missing: {key}"


def test_dbc_diff_added_signal(client):
    a = _upload(client, _DBC_A)
    b = _upload(client, _DBC_B)
    data = client.get(f"/api/v1/can/dbc/diff?a={a}&b={b}").get_json()
    added_names = [s["name"] for s in data["added"]]
    assert "TEMP" in added_names


def test_dbc_diff_removed_signal(client):
    a = _upload(client, _DBC_A)
    b = _upload(client, _DBC_B)
    data = client.get(f"/api/v1/can/dbc/diff?a={a}&b={b}").get_json()
    removed_names = [s["name"] for s in data["removed"]]
    assert "BRAKE_PRESS" in removed_names


def test_dbc_diff_changed_signal(client):
    a = _upload(client, _DBC_A)
    b = _upload(client, _DBC_B)
    data = client.get(f"/api/v1/can/dbc/diff?a={a}&b={b}").get_json()
    changed_names = [s["name"] for s in data["changed"]]
    assert "RPM" in changed_names


def test_dbc_diff_missing_params_400(client):
    r = client.get("/api/v1/can/dbc/diff?a=abc")
    assert r.status_code == 400


def test_dbc_diff_unknown_id_404(client):
    a = _upload(client, _DBC_A)
    r = client.get(f"/api/v1/can/dbc/diff?a={a}&b=no_such_dbc")
    assert r.status_code == 404


# ── 83.3 Named recording sessions ─────────────────────────────────────────────

def test_create_session_201(client):
    r = client.post("/api/v1/can/recording/sessions", json={"name": "test_session_83"})
    assert r.status_code == 201


def test_create_session_has_id(client):
    data = client.post("/api/v1/can/recording/sessions",
                       json={"name": "sess_id_83"}).get_json()
    assert "id" in data
    assert data["id"].startswith("sess_")


def test_create_session_missing_name_400(client):
    r = client.post("/api/v1/can/recording/sessions", json={})
    assert r.status_code == 400


def test_list_sessions_200(client):
    r = client.get("/api/v1/can/recording/sessions")
    assert r.status_code == 200
    assert "sessions" in r.get_json()


def test_stop_session_200(client):
    data = client.post("/api/v1/can/recording/sessions", json={"name": "stop_83"}).get_json()
    r = client.post(f"/api/v1/can/recording/sessions/{data['id']}/stop")
    assert r.status_code == 200


def test_session_export_csv_200(client):
    data = client.post("/api/v1/can/recording/sessions", json={"name": "csv_83"}).get_json()
    r = client.get(f"/api/v1/can/recording/sessions/{data['id']}/export.csv")
    assert r.status_code == 200


def test_session_export_json_200(client):
    data = client.post("/api/v1/can/recording/sessions", json={"name": "json_83"}).get_json()
    r = client.get(f"/api/v1/can/recording/sessions/{data['id']}/export.json")
    assert r.status_code == 200


def test_delete_session_204(client):
    data = client.post("/api/v1/can/recording/sessions", json={"name": "del_83"}).get_json()
    r = client.delete(f"/api/v1/can/recording/sessions/{data['id']}")
    assert r.status_code == 204


def test_get_session_unknown_404(client):
    r = client.get("/api/v1/can/recording/sessions/no_such_session")
    assert r.status_code == 404
