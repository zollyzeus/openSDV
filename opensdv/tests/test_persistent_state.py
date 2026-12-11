"""Persistent running state: running vECUs and CAN nodes with auto_start come back after a service restart.

A "restart" builds a new process state: a fresh VEcuManager and NodeRegistry, and a fresh RunState reading the
same snapshot file. The binary store and the snapshot persist on disk, as they do across a real restart.
Starting a vECU is faked (no Renode) except in the final test, which needs Renode and is skipped without it.
"""
import json
import os
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import opensdv.core.can_io as can_io
from opensdv.config import find_renode
from opensdv.core.logs import EventLog
from opensdv.core.nodes import NodeRegistry
from opensdv.runstate import RunState
from opensdv.targets.binaries import BinaryStore
from opensdv.targets.vecu import VEcuManager
from opensdv.web import api_canoe, api_platform, api_project

SAMPLE_ELF = Path(__file__).resolve().parent.parent / "samples" / "stm32f4_hello" / "stm32f4_hello.elf"
CHANNEL = "vcan0"
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


class FakeTarget:
    kind = "Renode"

    def __init__(self):
        self._up = True

    def running(self):
        return self._up

    def stop(self):
        self._up = False


class FakeSocket:
    def send(self, _frame):
        pass

    def close(self):
        pass


@pytest.fixture
def fake_engine(monkeypatch):
    """vECU start succeeds (or fails, when fake_engine.fail is set, as when Renode is missing)."""
    state = SimpleNamespace(fail=None)

    def fake_start(self, ecu_id):
        ecu = self._get(ecu_id)
        if state.fail:
            raise RuntimeError(state.fail)
        ecu.target = FakeTarget()
        ecu.state, ecu.error = "running", None
        return ecu

    monkeypatch.setattr(VEcuManager, "start", fake_start)
    monkeypatch.setattr(can_io, "open_socket", lambda *a, **k: FakeSocket())
    return state


@pytest.fixture(scope="module")
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def store(tmp_path):
    return BinaryStore(root=tmp_path / "firmware")


@pytest.fixture
def snapshot(tmp_path):
    return tmp_path / "state" / "running.json"


def _process(monkeypatch, store, snapshot_path):
    """One service process: its own manager, registry and run state, wired into the REST modules."""
    proc = SimpleNamespace(manager=VEcuManager(store=store), registry=NodeRegistry(CHANNEL),
                           state=RunState(snapshot_path))
    monkeypatch.setattr(api_platform, "manager", proc.manager)
    monkeypatch.setattr(api_platform, "registry", proc.registry)
    monkeypatch.setattr(api_platform, "run_state", proc.state)
    monkeypatch.setattr(api_canoe, "vecu_manager", proc.manager)
    monkeypatch.setattr(api_canoe, "registry", proc.registry)
    monkeypatch.setattr(api_canoe, "run_state", proc.state)
    monkeypatch.setattr(api_project, "vecu_manager", proc.manager)
    monkeypatch.setattr(api_project, "registry", proc.registry)
    monkeypatch.setattr(api_project, "run_state", proc.state)
    return proc


def _restart(monkeypatch, store, snapshot_path):
    """Start a new process and run the startup restore exactly as app.run() does."""
    proc = _process(monkeypatch, store, snapshot_path)
    plan = proc.state.prepare()
    proc.state.execute(plan, proc.manager, proc.registry)
    return proc


def _binary(store):
    return store.add("stm32f4_hello.elf", SAMPLE_ELF.read_bytes())["id"]


def _snap(path):
    return json.loads(Path(path).read_text())


def _ecu(doc, ecu_id):
    return next((v for v in doc["vecus"] if v["id"] == ecu_id), None)


def _node(doc, node_id):
    return next((n for n in doc["nodes"] if n["id"] == node_id), None)


def test_auto_start_vecu_running_is_written_to_snapshot(monkeypatch, client, store, snapshot, fake_engine):
    proc = _process(monkeypatch, store, snapshot)
    binary_id = _binary(store)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU", "binary_id": binary_id,
                                             "auto_start": True}).get_json()
    assert ecu["auto_start"] is True
    assert client.post(f"/api/v1/vecu/{ecu['id']}/start").status_code == 200

    doc = _snap(snapshot)
    rec = _ecu(doc, ecu["id"])
    assert rec["running"] is True and rec["auto_start"] is True
    assert rec["binary_id"] == binary_id and rec["platform"] == "MCU"
    assert proc.manager.ecus[ecu["id"]].auto_start is True


def test_running_auto_start_vecu_comes_back_after_restart(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    binary_id = _binary(store)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU", "binary_id": binary_id,
                                             "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{ecu['id']}/start")

    restarted = _restart(monkeypatch, store, snapshot)  # the service process is replaced
    back = restarted.manager.ecus.get(ecu["id"])  # same ID as before the restart
    assert back is not None and back.state == "running"
    assert back.target is not None and back.target.running()
    assert back.auto_start is True
    assert restarted.state.last_restore == [
        {"id": ecu["id"], "name": "Engine", "kind": "vecu", "ok": True, "error": None}]


def test_only_running_and_auto_start_items_are_restored(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    binary_id = _binary(store)
    running_no_flag = client.post("/api/v1/vecu", json={"name": "A", "platform": "MCU", "binary_id": binary_id}).get_json()
    flag_stopped = client.post("/api/v1/vecu", json={"name": "B", "platform": "MCU", "binary_id": binary_id,
                                                      "auto_start": True}).get_json()
    flagged = client.post("/api/v1/vecu", json={"name": "C", "platform": "MCU", "binary_id": binary_id,
                                                 "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{running_no_flag['id']}/start")
    client.post(f"/api/v1/vecu/{flagged['id']}/start")

    restarted = _restart(monkeypatch, store, snapshot)
    assert set(restarted.manager.ecus) == {flagged["id"]}
    assert flag_stopped["id"] not in restarted.manager.ecus


def test_auto_start_endpoint_sets_flag_and_validates(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU",
                                             "binary_id": _binary(store)}).get_json()
    assert ecu["auto_start"] is False
    r = client.put(f"/api/v1/vecu/{ecu['id']}/auto-start", json={"auto_start": True})
    assert r.status_code == 200 and r.get_json()["auto_start"] is True
    assert client.put(f"/api/v1/vecu/{ecu['id']}/auto-start", json={"auto_start": "yes"}).status_code == 400
    assert client.put("/api/v1/vecu/nope/auto-start", json={"auto_start": True}).status_code == 404

    view = client.get("/api/v1/platform/running-state").get_json()
    assert _ecu(view, ecu["id"])["auto_start"] is True


def test_failed_restore_is_logged_and_does_not_stop_the_service(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    binary_id = _binary(store)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU", "binary_id": binary_id,
                                             "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{ecu['id']}/start")
    shutil.rmtree(store.root / binary_id)  # the binary is gone before the restart

    from opensdv.runtime import log
    first_seq = log._seq
    restarted = _restart(monkeypatch, store, snapshot)  # must not raise
    assert ecu["id"] not in restarted.manager.ecus
    [failure] = restarted.state.last_restore
    assert failure["ok"] is False and "unknown binary" in failure["error"]
    errors = [e["message"] for e in log.entries if e["seq"] >= first_seq and e["level"] == "ERROR"]
    assert any("could not restore vecu Engine" in m for m in errors)

    # the item stays wanted: a save during this process still records it, so a later restart can retry it
    restarted.state.save(restarted.manager, restarted.registry)
    assert _ecu(_snap(snapshot), ecu["id"])["running"] is True


def test_vecu_start_failure_at_restart_is_retried_on_next_restart(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU",
                                             "binary_id": _binary(store), "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{ecu['id']}/start")

    fake_engine.fail = "Renode not installed"  # Renode is missing when the service comes back
    restarted = _restart(monkeypatch, store, snapshot)
    assert restarted.state.last_restore[0]["ok"] is False
    assert "Renode not installed" in restarted.state.last_restore[0]["error"]
    restarted.state.save(restarted.manager, restarted.registry)
    assert _ecu(_snap(snapshot), ecu["id"])["running"] is True

    fake_engine.fail = None  # the next restart finds Renode
    again = _restart(monkeypatch, store, snapshot)
    assert again.manager.ecus[ecu["id"]].state == "running"


def test_stopping_a_wanted_vecu_clears_the_intent(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU",
                                             "binary_id": _binary(store), "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{ecu['id']}/start")
    fake_engine.fail = "Renode not installed"
    _restart(monkeypatch, store, snapshot)  # restore fails, so the item is still wanted

    fake_engine.fail = None
    client.post(f"/api/v1/vecu/{ecu['id']}/stop")  # the user stops it: the intent is cleared
    assert _ecu(_snap(snapshot), ecu["id"])["running"] is False


@requires_vcan
def test_auto_start_node_comes_back_with_its_id(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    node = client.post("/api/v1/can/nodes", json={"name": "Brake_ECU", "auto_start": True, "tx_messages": [
        {"id": 0x456, "data": "0102", "period_ms": 50}]}).get_json()
    assert node["auto_start"] is True
    client.post(f"/api/v1/can/nodes/{node['id']}/start")
    assert _node(_snap(snapshot), node["id"])["running"] is True

    restarted = _restart(monkeypatch, store, snapshot)
    back = restarted.registry.get(node["id"])
    assert back is not None and back.status == "running" and back.auto_start is True
    back.stop()


@requires_vcan
def test_node_auto_start_endpoint_and_stop(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    node = client.post("/api/v1/can/nodes", json={"name": "Brake_ECU", "tx_messages": [
        {"id": 0x456, "data": "0102", "period_ms": 50}]}).get_json()
    r = client.put(f"/api/v1/can/nodes/{node['id']}/auto-start", json={"auto_start": True})
    assert r.status_code == 200 and r.get_json()["auto_start"] is True
    assert client.put(f"/api/v1/can/nodes/{node['id']}/auto-start", json={"auto_start": 1}).status_code == 400
    assert client.put("/api/v1/can/nodes/nope/auto-start", json={"auto_start": True}).status_code == 404

    client.post(f"/api/v1/can/nodes/{node['id']}/start")
    client.post(f"/api/v1/can/nodes/{node['id']}/stop")
    assert _node(_snap(snapshot), node["id"])["running"] is False
    restarted = _restart(monkeypatch, store, snapshot)
    assert restarted.registry.get(node["id"]) is None  # stopped, so not brought back


def test_project_import_carries_auto_start_and_records_project(monkeypatch, client, store, snapshot, fake_engine):
    _process(monkeypatch, store, snapshot)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU",
                                             "binary_id": _binary(store), "auto_start": True}).get_json()
    client.post(f"/api/v1/vecu/{ecu['id']}/start")
    doc = client.get("/api/v1/project?name=Bench").get_json()
    assert doc["vecus"][0]["auto_start"] is True

    restarted = _restart(monkeypatch, store, snapshot)
    assert restarted.manager.ecus  # restored from the snapshot
    r = client.post("/api/v1/project/import", json=doc)
    assert r.status_code == 200
    assert restarted.manager.ecus and all(e.auto_start for e in restarted.manager.ecus.values())
    assert _snap(snapshot)["project"] == "Bench"


def test_missing_or_corrupt_snapshot_is_ignored(monkeypatch, store, snapshot, fake_engine):
    proc = _process(monkeypatch, store, snapshot)
    assert proc.state.prepare() == []  # no file yet

    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_text("{not json")
    assert proc.state.prepare() == []  # corrupt: logged, not fatal
    snapshot.write_text(json.dumps({"format": "something-else"}))
    assert proc.state.prepare() == []


def test_snapshot_write_failure_is_not_fatal(monkeypatch, client, store, tmp_path, fake_engine):
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("")  # a file where the state directory should be
    _process(monkeypatch, store, blocker / "running.json")
    r = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU", "binary_id": _binary(store)})
    assert r.status_code == 201


@pytest.mark.skipif(find_renode() is None, reason="Renode not installed")
@pytest.mark.timeout(60)
def test_real_renode_vecu_boots_again_after_restart(monkeypatch, client, store, snapshot):
    live = _process(monkeypatch, store, snapshot)
    ecu = client.post("/api/v1/vecu", json={"name": "Engine", "platform": "MCU",
                                             "binary_id": _binary(store), "auto_start": True}).get_json()
    assert client.post(f"/api/v1/vecu/{ecu['id']}/start").status_code == 200
    # the old process dies: its Renode is stopped directly, so the snapshot still says "running"
    live.manager.ecus[ecu["id"]].target.stop()
    restarted = _restart(monkeypatch, store, snapshot)
    try:
        back = restarted.manager.ecus[ecu["id"]]
        end = time.time() + 60
        text = ""
        while time.time() < end and "OPENSDV_VECU_BOOT_OK" not in text:
            text = "\n".join(line["text"] for line in (back.uart.tail(200) if back.uart else []))
            time.sleep(0.5)
        assert "OPENSDV_VECU_BOOT_OK" in text
    finally:
        restarted.manager.stop(ecu["id"])
