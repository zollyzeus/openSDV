"""Round 53: signal annotations — AnnotationStore, REST CRUD, enrich."""
import pytest
from opensdv.core.annotations import AnnotationStore


# ── 53.1 AnnotationStore ─────────────────────────────────────────────────────

def test_set_returns_annotation():
    store = AnnotationStore()
    ann = store.set("RPM", {"description": "Engine speed", "unit": "rpm"})
    assert ann["signal"] == "RPM"
    assert ann["description"] == "Engine speed"
    assert ann["unit"] == "rpm"


def test_set_description_only():
    store = AnnotationStore()
    ann = store.set("X", {"description": "test"})
    assert ann["description"] == "test"


def test_set_unit_only():
    store = AnnotationStore()
    ann = store.set("X", {"unit": "km/h"})
    assert ann["unit"] == "km/h"


def test_set_nominal_range():
    store = AnnotationStore()
    ann = store.set("TEMP", {"min_nominal": -40.0, "max_nominal": 125.0})
    assert ann["min_nominal"] == pytest.approx(-40.0)
    assert ann["max_nominal"] == pytest.approx(125.0)


def test_set_empty_spec_raises():
    with pytest.raises(ValueError):
        AnnotationStore().set("X", {})


def test_set_empty_name_raises():
    with pytest.raises(ValueError):
        AnnotationStore().set("", {"description": "x"})


def test_set_invalid_nominal_raises():
    with pytest.raises(ValueError):
        AnnotationStore().set("X", {"min_nominal": "bad"})


def test_set_merges_with_existing():
    store = AnnotationStore()
    store.set("X", {"description": "first"})
    store.set("X", {"unit": "V"})
    ann = store.get("X")
    assert ann["description"] == "first"
    assert ann["unit"] == "V"


def test_get_existing():
    store = AnnotationStore()
    store.set("RPM", {"description": "Engine speed"})
    assert store.get("RPM")["description"] == "Engine speed"


def test_get_missing_returns_none():
    assert AnnotationStore().get("NOPE") is None


def test_remove_existing():
    store = AnnotationStore()
    store.set("X", {"description": "x"})
    assert store.remove("X") is True
    assert store.get("X") is None


def test_remove_missing():
    assert AnnotationStore().remove("NOPE") is False


def test_list_all_empty():
    assert AnnotationStore().list_all() == []


def test_list_all_returns_all():
    store = AnnotationStore()
    store.set("A", {"description": "a"})
    store.set("B", {"description": "b"})
    names = {a["signal"] for a in store.list_all()}
    assert names == {"A", "B"}


# ── 53.2 enrich ──────────────────────────────────────────────────────────────

def test_enrich_adds_description():
    store = AnnotationStore()
    store.set("RPM", {"description": "Engine speed"})
    snap = {"RPM": {"value": 3000.0, "unit": "rpm", "time": 0}}
    result = store.enrich(snap)
    assert result["RPM"]["description"] == "Engine speed"


def test_enrich_does_not_override_existing_unit():
    store = AnnotationStore()
    store.set("RPM", {"unit": "rev/min"})
    snap = {"RPM": {"value": 1.0, "unit": "rpm", "time": 0}}
    result = store.enrich(snap)
    assert result["RPM"]["unit"] == "rpm"  # DBC unit kept


def test_enrich_adds_unit_when_blank():
    store = AnnotationStore()
    store.set("RPM", {"unit": "rev/min"})
    snap = {"RPM": {"value": 1.0, "unit": "", "time": 0}}
    result = store.enrich(snap)
    assert result["RPM"]["unit"] == "rev/min"


def test_enrich_adds_nominal_range():
    store = AnnotationStore()
    store.set("TEMP", {"min_nominal": -40.0, "max_nominal": 125.0})
    snap = {"TEMP": {"value": 20.0, "unit": "°C", "time": 0}}
    result = store.enrich(snap)
    assert result["TEMP"]["min_nominal"] == pytest.approx(-40.0)
    assert result["TEMP"]["max_nominal"] == pytest.approx(125.0)


def test_enrich_unannotated_signal_unchanged():
    store = AnnotationStore()
    snap = {"SPEED": {"value": 60.0, "unit": "km/h", "time": 0}}
    result = store.enrich(snap)
    assert result["SPEED"] == snap["SPEED"]


def test_enrich_does_not_mutate_original():
    store = AnnotationStore()
    store.set("X", {"description": "d"})
    original = {"value": 1.0, "unit": "V", "time": 0}
    snap = {"X": original}
    store.enrich(snap)
    assert "description" not in original


# ── 53.3 REST endpoints ───────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _clear(rt):
    rt.annotations._store.clear()


def test_get_annotation_404(client):
    import opensdv.runtime as rt; _clear(rt)
    r = client.get("/api/v1/can/signals/MISSING/annotation")
    assert r.status_code == 404


def test_put_annotation_200(client):
    import opensdv.runtime as rt; _clear(rt)
    r = client.put("/api/v1/can/signals/RPM/annotation",
                   json={"description": "Engine speed"})
    assert r.status_code == 200


def test_put_annotation_stores_it(client):
    import opensdv.runtime as rt; _clear(rt)
    client.put("/api/v1/can/signals/RPM/annotation",
               json={"description": "Engine speed", "unit": "rpm"})
    r = client.get("/api/v1/can/signals/RPM/annotation")
    assert r.status_code == 200
    body = r.get_json()
    assert body["description"] == "Engine speed"


def test_put_annotation_bad_spec(client):
    r = client.put("/api/v1/can/signals/X/annotation", json={})
    assert r.status_code == 400


def test_delete_annotation_204(client):
    import opensdv.runtime as rt; _clear(rt)
    client.put("/api/v1/can/signals/X/annotation", json={"description": "x"})
    r = client.delete("/api/v1/can/signals/X/annotation")
    assert r.status_code == 204


def test_delete_annotation_not_found(client):
    r = client.delete("/api/v1/can/signals/NO_ANN/annotation")
    assert r.status_code == 404


def test_list_annotations(client):
    import opensdv.runtime as rt; _clear(rt)
    client.put("/api/v1/can/signals/A/annotation", json={"description": "a"})
    client.put("/api/v1/can/signals/B/annotation", json={"description": "b"})
    r = client.get("/api/v1/can/signals/annotations")
    assert r.status_code == 200
    names = {a["signal"] for a in r.get_json()["annotations"]}
    assert {"A", "B"}.issubset(names)
