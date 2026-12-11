"""reqforge: Requirement data model, CRUD, baselines, CSV/ReqIF import-export, RTM generation."""
import tempfile
from pathlib import Path

import pytest

from opensdv.core.reqforge import RequirementStore


@pytest.fixture
def store():
    with tempfile.TemporaryDirectory() as d:
        yield RequirementStore(root=Path(d))


# ── Core CRUD ────────────────────────────────────────────────────────────────

def test_add_generates_id(store):
    rec = store.add(text="The system shall do X", type="functional", verification_method="test")
    assert rec["id"].startswith("REQ-")
    assert rec["version"] == 1
    assert rec["status"] == "draft"


def test_add_explicit_id(store):
    rec = store.add(text="t", type="functional", verification_method="test", id="SYS-REQ-001")
    assert rec["id"] == "SYS-REQ-001"


def test_add_duplicate_id_rejected(store):
    store.add(text="t", type="functional", verification_method="test", id="SYS-REQ-001")
    with pytest.raises(ValueError):
        store.add(text="t2", type="functional", verification_method="test", id="SYS-REQ-001")


def test_add_invalid_type_rejected(store):
    with pytest.raises(ValueError):
        store.add(text="t", type="bogus", verification_method="test")


def test_add_invalid_verification_method_rejected(store):
    with pytest.raises(ValueError):
        store.add(text="t", type="functional", verification_method="bogus")


def test_add_requires_text(store):
    with pytest.raises(ValueError):
        store.add(text="  ", type="functional", verification_method="test")


def test_get_missing_returns_none(store):
    assert store.get("NOPE") is None


def test_update_bumps_version_and_keeps_history(store):
    rec = store.add(text="t", type="functional", verification_method="test", id="REQ-X")
    updated = store.update("REQ-X", status="approved")
    assert updated["version"] == 2
    assert updated["status"] == "approved"
    assert len(updated["history"]) == 1
    assert updated["history"][0]["status"] == "draft"


def test_update_unknown_field_rejected(store):
    store.add(text="t", type="functional", verification_method="test", id="REQ-X")
    with pytest.raises(ValueError):
        store.update("REQ-X", bogus_field=1)


def test_update_missing_id_returns_none(store):
    assert store.update("NOPE", status="approved") is None


def test_delete(store):
    store.add(text="t", type="functional", verification_method="test", id="REQ-X")
    assert store.delete("REQ-X") is True
    assert store.get("REQ-X") is None
    assert store.delete("REQ-X") is False


def test_list_filters_by_type_status_ecu_q(store):
    store.add(text="speed control", type="functional", verification_method="test",
              id="A1", status="approved", links=[{"type": "ecu", "ref": "CruiseControl"}])
    store.add(text="display rendering", type="hmi", verification_method="inspect",
              id="A2", status="draft", links=[{"type": "ecu", "ref": "InstrumentCluster"}])
    assert [r["id"] for r in store.list(type="hmi")] == ["A2"]
    assert [r["id"] for r in store.list(status="approved")] == ["A1"]
    assert [r["id"] for r in store.list(ecu="InstrumentCluster")] == ["A2"]
    assert [r["id"] for r in store.list(q="speed")] == ["A1"]


def test_links_add_and_remove(store):
    store.add(text="t", type="functional", verification_method="test", id="REQ-X")
    rec = store.add_link("REQ-X", "impl_file", "opensdv/x.py")
    assert {"type": "impl_file", "ref": "opensdv/x.py"} in rec["links"]
    rec = store.remove_link("REQ-X", "impl_file", "opensdv/x.py")
    assert rec["links"] == []


def test_add_link_unknown_requirement_returns_none(store):
    assert store.add_link("NOPE", "impl_file", "x.py") is None


def test_link_unknown_type_rejected(store):
    store.add(text="t", type="functional", verification_method="test", id="REQ-X")
    with pytest.raises(ValueError):
        store.add_link("REQ-X", "bogus", "x.py")


# ── Persistence across instances ────────────────────────────────────────────

def test_persists_across_instances(tmp_path):
    s1 = RequirementStore(root=tmp_path)
    s1.add(text="t", type="functional", verification_method="test", id="REQ-X")
    s2 = RequirementStore(root=tmp_path)
    assert s2.get("REQ-X") is not None


# ── Baselines ────────────────────────────────────────────────────────────────

def test_create_and_diff_baseline(store):
    store.add(text="t1", type="functional", verification_method="test", id="REQ-A")
    store.create_baseline("v1")
    store.add(text="t2", type="functional", verification_method="test", id="REQ-B")
    store.update("REQ-A", status="approved")
    diff = store.diff_baseline("v1")
    assert diff["added"] == ["REQ-B"]
    assert diff["removed"] == []
    assert diff["changed"][0]["id"] == "REQ-A"
    assert diff["changed"][0]["changes"]["status"] == {"before": "draft", "after": "approved"}


def test_create_baseline_duplicate_rejected(store):
    store.create_baseline("v1")
    with pytest.raises(ValueError):
        store.create_baseline("v1")


def test_diff_unknown_baseline_returns_none(store):
    assert store.diff_baseline("nope") is None


def test_list_baselines(store):
    store.add(text="t", type="functional", verification_method="test", id="REQ-A")
    store.create_baseline("v1")
    baselines = store.list_baselines()
    assert len(baselines) == 1
    assert baselines[0]["name"] == "v1"
    assert baselines[0]["count"] == 1


# ── CSV import/export ────────────────────────────────────────────────────────

def test_csv_round_trip(store, tmp_path):
    store.add(text="t1", type="functional", verification_method="test", id="REQ-A",
              links=[{"type": "ecu", "ref": "CruiseControl"}])
    csv_text = store.export_csv()
    assert "REQ-A" in csv_text
    assert "ecu:CruiseControl" in csv_text

    store2 = RequirementStore(root=tmp_path / "csv_roundtrip")
    result = store2.import_csv(csv_text)
    assert result["added"] == ["REQ-A"]
    rec = store2.get("REQ-A")
    assert rec["links"] == [{"type": "ecu", "ref": "CruiseControl"}]


def test_csv_import_upserts_existing(store):
    store.add(text="original", type="functional", verification_method="test", id="REQ-A")
    csv_text = "id,type,text,rationale,verification_method,priority,status,links\n" \
               "REQ-A,functional,updated text,,test,P3,draft,\n"
    result = store.import_csv(csv_text)
    assert result["updated"] == ["REQ-A"]
    assert store.get("REQ-A")["text"] == "updated text"


# ── ReqIF import/export ──────────────────────────────────────────────────────

def test_reqif_round_trip(store, tmp_path):
    store.add(text="The system shall brake", type="functional", verification_method="test",
              id="REQ-A", rationale="safety")
    xml = store.export_reqif()
    assert "REQ-A" in xml
    assert "The system shall brake" in xml

    store2 = RequirementStore(root=tmp_path / "reqif_roundtrip")
    result = store2.import_reqif(xml)
    assert result["added"] == ["REQ-A"]
    assert store2.get("REQ-A")["text"] == "The system shall brake"
    assert store2.get("REQ-A")["rationale"] == "safety"


# ── RTM generation ───────────────────────────────────────────────────────────

def test_generate_rtm_rows_shape(store):
    store.add(text="The CC SWC shall run at 100 Hz", type="functional", verification_method="test",
              id="SW-CC-002", priority="M", status="implemented",
              links=[{"type": "ecu", "ref": "CruiseControl"},
                     {"type": "impl_file", "ref": "cc_main.c"},
                     {"type": "test_file", "ref": "test_cc.py"}])
    rows = store.generate_rtm_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row["Item ID"] == "SW-CC-002"
    assert row["Status"] == "Implemented"
    assert row["Impl File(s)"] == "cc_main.c"
    assert row["Test File"] == "test_cc.py"
    assert "CruiseControl" in row["Notes"]
