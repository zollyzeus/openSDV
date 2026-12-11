"""Round 75: DBC annotation sync — POST /can/signals/annotations/sync-from-dbc/<id>."""
import io
import pytest


_DBC_WITH_UNITS = (
    'VERSION ""\nNS_ :\nBS_:\nBU_:\n\n'
    'BO_ 300 Motor: 8 ECU\n'
    ' SG_ TORQUE : 0|16@1+ (0.1,0) [0|6553] "Nm" ECU\n'
    ' SG_ SPEED : 16|16@1+ (0.01,0) [0|655] "km/h" ECU\n'
    ' SG_ FLAGS : 32|8@1+ (1,0) [0|255] "" ECU\n\n'  # FLAGS has no unit
)


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload_dbc(client, text=_DBC_WITH_UNITS):
    data = {"file": (io.BytesIO(text.encode()), "sync_test.dbc")}
    r = client.post("/api/v1/dbc", data=data, content_type="multipart/form-data")
    assert r.status_code in (200, 201), r.get_data(as_text=True)
    return r.get_json()["id"]


# ── 75.1 REST endpoint ────────────────────────────────────────────────────────

def test_sync_from_dbc_200(client):
    dbc_id = _upload_dbc(client)
    r = client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}")
    assert r.status_code == 200


def test_sync_from_dbc_returns_counts(client):
    dbc_id = _upload_dbc(client)
    data = client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}").get_json()
    assert "synced" in data
    assert "skipped" in data
    assert data["dbc_id"] == dbc_id


def test_sync_sets_unit_for_signals_with_unit(client):
    import opensdv.runtime as rt
    dbc_id = _upload_dbc(client)
    client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}")
    ann_torque = rt.annotations.get("TORQUE")
    ann_speed = rt.annotations.get("SPEED")
    assert ann_torque is not None and ann_torque["unit"] == "Nm"
    assert ann_speed is not None and ann_speed["unit"] == "km/h"


def test_sync_skips_signals_without_unit(client):
    import opensdv.runtime as rt
    dbc_id = _upload_dbc(client)
    data = client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}").get_json()
    assert data["skipped"] >= 1  # FLAGS has no unit


def test_sync_synced_count_matches_signals_with_unit(client):
    dbc_id = _upload_dbc(client)
    data = client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}").get_json()
    assert data["synced"] == 2  # TORQUE and SPEED
    assert data["skipped"] == 1  # FLAGS


def test_sync_does_not_overwrite_existing_description(client):
    import opensdv.runtime as rt
    rt.annotations.set("TORQUE", {"description": "Engine torque", "unit": "old_unit"})
    dbc_id = _upload_dbc(client)
    client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}")
    ann = rt.annotations.get("TORQUE")
    assert ann["description"] == "Engine torque"
    assert ann["unit"] == "Nm"


def test_sync_unknown_dbc_404(client):
    r = client.post("/api/v1/can/signals/annotations/sync-from-dbc/no_such_dbc")
    assert r.status_code == 404


def test_sync_idempotent(client):
    """Running sync twice produces the same annotations."""
    import opensdv.runtime as rt
    dbc_id = _upload_dbc(client)
    client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}")
    client.post(f"/api/v1/can/signals/annotations/sync-from-dbc/{dbc_id}")
    ann = rt.annotations.get("TORQUE")
    assert ann["unit"] == "Nm"
