"""Round 67: bulk annotation import — POST /can/signals/annotations/bulk."""
import pytest
from opensdv.core.annotations import AnnotationStore


# ── 67.1 AnnotationStore.bulk_set unit tests ─────────────────────────────────

def test_bulk_set_returns_imported_count():
    store = AnnotationStore()
    result = store.bulk_set([
        {"name": "RPM", "description": "Engine speed", "unit": "rpm"},
        {"name": "SPEED", "description": "Vehicle speed", "unit": "km/h"},
    ])
    assert result["imported"] == 2
    assert result["errors"] == []


def test_bulk_set_annotations_stored():
    store = AnnotationStore()
    store.bulk_set([{"name": "TEMP", "description": "Coolant temp", "unit": "°C"}])
    ann = store.get("TEMP")
    assert ann["description"] == "Coolant temp"
    assert ann["unit"] == "°C"


def test_bulk_set_bad_item_recorded_in_errors():
    store = AnnotationStore()
    result = store.bulk_set([
        {"name": "GOOD", "unit": "V"},
        {"name": "BAD", "min_nominal": "not_a_number"},
    ])
    assert result["imported"] == 1
    assert len(result["errors"]) == 1
    assert result["errors"][0]["name"] == "BAD"


def test_bulk_set_missing_name_error():
    store = AnnotationStore()
    result = store.bulk_set([{"description": "no name here"}])
    assert result["imported"] == 0
    assert len(result["errors"]) == 1


def test_bulk_set_empty_list():
    store = AnnotationStore()
    result = store.bulk_set([])
    assert result["imported"] == 0
    assert result["errors"] == []


def test_bulk_set_continues_after_error():
    """Items after a bad entry must still be processed."""
    store = AnnotationStore()
    result = store.bulk_set([
        {"name": "A", "min_nominal": "bad"},
        {"name": "B", "unit": "V"},
        {"name": "C", "unit": "A"},
    ])
    assert result["imported"] == 2
    assert len(result["errors"]) == 1


def test_bulk_set_merges_with_existing():
    store = AnnotationStore()
    store.set("RPM", {"unit": "rpm"})
    store.bulk_set([{"name": "RPM", "description": "Engine speed"}])
    ann = store.get("RPM")
    assert ann["unit"] == "rpm"
    assert ann["description"] == "Engine speed"


# ── 67.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_bulk_annotations_200(client):
    r = client.post("/api/v1/can/signals/annotations/bulk",
                    json=[{"name": "BULK_A", "unit": "V"}, {"name": "BULK_B", "unit": "A"}])
    assert r.status_code == 200


def test_bulk_annotations_returns_counts(client):
    r = client.post("/api/v1/can/signals/annotations/bulk",
                    json=[{"name": "BK_X", "unit": "V"}, {"name": "BK_Y", "unit": "A"}])
    data = r.get_json()
    assert data["imported"] == 2
    assert data["errors"] == []


def test_bulk_annotations_partial_errors(client):
    r = client.post("/api/v1/can/signals/annotations/bulk",
                    json=[
                        {"name": "BK_GOOD", "unit": "V"},
                        {"name": "BK_BAD", "min_nominal": "not_a_number"},
                    ])
    data = r.get_json()
    assert data["imported"] == 1
    assert len(data["errors"]) == 1


def test_bulk_annotations_not_array_400(client):
    r = client.post("/api/v1/can/signals/annotations/bulk",
                    json={"name": "SINGLE", "unit": "V"})
    assert r.status_code == 400


def test_bulk_annotations_stored(client):
    import opensdv.runtime as rt
    client.post("/api/v1/can/signals/annotations/bulk",
                json=[{"name": "BK_STORED", "description": "bulk test", "unit": "Hz"}])
    ann = rt.annotations.get("BK_STORED")
    assert ann is not None
    assert ann["unit"] == "Hz"


def test_bulk_annotations_empty_array_ok(client):
    r = client.post("/api/v1/can/signals/annotations/bulk", json=[])
    assert r.status_code == 200
    assert r.get_json()["imported"] == 0


def test_bulk_annotations_requires_tester(client):
    import opensdv.runtime as rt
    import secrets
    uname = "viewer_67_" + secrets.token_hex(3)
    client.post("/api/v1/auth/users",
                json={"username": uname, "password": "a-long-enough-pw", "role": "viewer"})
    lr = client.post("/api/v1/auth/login",
                     json={"username": uname, "password": "a-long-enough-pw"})
    token = lr.get_json()["token"]
    r = client.post("/api/v1/can/signals/annotations/bulk",
                    json=[{"name": "X", "unit": "V"}],
                    headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403
