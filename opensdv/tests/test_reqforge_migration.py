"""Phase 1 items 4-5: migrating cruise_control's requirements into reqforge, and generating
RTM rows from the live reqforge store."""
import importlib.util
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[2]
MIGRATE_PATH = REPO_ROOT / "use_cases" / "cruise_control" / "01_requirements" / "migrate_to_reqforge.py"


def _load_migrate_module(runtime_dir, monkeypatch):
    monkeypatch.setenv("OPENSDV_RUNTIME", str(runtime_dir))
    # opensdv.core.reqforge.RUNTIME_DIR is read at import time; force a fresh import so the
    # module (and the RequirementStore it builds) picks up the patched env var.
    for name in list(sys.modules):
        if name == "opensdv.config" or name.startswith("opensdv.core.reqforge"):
            del sys.modules[name]
    spec = importlib.util.spec_from_file_location("migrate_to_reqforge", MIGRATE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def migrate_module(tmp_path, monkeypatch):
    return _load_migrate_module(tmp_path, monkeypatch)


def test_migrate_system_requirements(migrate_module):
    store = migrate_module.RequirementStore()
    added, skipped = migrate_module.migrate_system_requirements(store)
    assert len(added) == 10
    assert skipped == []
    rec = store.get("SYS-REQ-001")
    assert rec["type"] == "functional"
    assert "30 km/h and 200 km/h" in rec["text"]


def test_migrate_system_requirements_idempotent(migrate_module):
    store = migrate_module.RequirementStore()
    migrate_module.migrate_system_requirements(store)
    added, skipped = migrate_module.migrate_system_requirements(store)
    assert added == []
    assert len(skipped) == 10


def test_migrate_software_requirements_links_each_ecu(migrate_module):
    store = migrate_module.RequirementStore()
    added, skipped = migrate_module.migrate_software_requirements(store)
    assert len(added) == 27
    rec = store.get("SW-CC-002")
    ecu_links = [l["ref"] for l in rec["links"] if l["type"] == "ecu"]
    assert ecu_links == ["CruiseControl"]
    impl_links = [l["ref"] for l in rec["links"] if l["type"] == "impl_file"]
    assert impl_links == ["use_cases/cruise_control/06_src/Application/CruiseControl/CruiseControl.c"]


def test_migrate_instrument_cluster_has_no_test_file_link(migrate_module):
    """InstrumentCluster has no unit-test file today — the migration must not fabricate one."""
    store = migrate_module.RequirementStore()
    migrate_module.migrate_software_requirements(store)
    rec = store.get("SW-IC-001")
    test_links = [l["ref"] for l in rec["links"] if l["type"] == "test_file"]
    assert test_links == []


def test_main_creates_baseline(migrate_module):
    migrate_module.main()
    store = migrate_module.RequirementStore()
    baseline = store.get_baseline("cruise_control_v1")
    assert baseline is not None
    assert len(baseline["requirements"]) == 37


def test_main_is_idempotent(migrate_module, capsys):
    migrate_module.main()
    migrate_module.main()
    out = capsys.readouterr().out
    assert "already exists — not overwritten" in out


def test_rtm_rows_generated_after_migration(migrate_module):
    migrate_module.main()
    store = migrate_module.RequirementStore()
    rows = store.generate_rtm_rows()
    assert len(rows) == 37
    ids = {r["Item ID"] for r in rows}
    assert "SYS-REQ-001" in ids
    assert "SW-CC-002" in ids
