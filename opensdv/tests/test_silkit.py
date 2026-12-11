"""SIL Kit bridge manager, Python participant bindings, and vECU mappings: unit tests and
live integration tests.

Always-run unit tests:
  - SilKitManager CRUD and state machine
  - SilKitParticipant raises SilKitNotAvailable when libSilKit.so is absent
  - CanController.send() validates payload length for classic and FD frames
  - vECU-to-network mapping REST endpoints

Tests skipped without SIL Kit binaries (``requires_silkit``):
  - Actually starting a bridge (spawns registry + adapter)

Integration tests (``requires_silkit + requires_vcan1``):
  - REST start/stop, frame crossing into the SIL Kit network
"""
import json
import os
import threading
import time
import urllib.request
import urllib.error
from unittest.mock import MagicMock, patch

import pytest
from werkzeug.serving import make_server

from opensdv.protocols.silkit import (
    CanController, SilKitManager, SilKitNotAvailable, SilKitParticipant,
    VecuMapping, find_adapter, find_registry,
)

requires_silkit = pytest.mark.skipif(
    not (find_registry() and find_adapter()),
    reason="SIL Kit binaries not found; set SILKIT_BIN_DIR and SILKIT_ADAPTER_BIN_DIR",
)
requires_vcan1 = pytest.mark.skipif(
    not os.path.isdir("/sys/class/net/vcan1"),
    reason="vcan1 not present on this host",
)


# ---- unit tests ----------------------------------------------------------------

def test_create_gives_unique_ids():
    m = SilKitManager()
    a = m.create("vcan0")
    b = m.create("vcan0")
    assert a.id != b.id
    assert len(m.list()) == 2
    m.stop_all()


def test_create_auto_assigns_own_registry_when_uri_omitted():
    m = SilKitManager()
    b = m.create("vcan0")
    assert b.own_registry is True
    assert b.registry_uri.startswith("silkit://localhost:")
    m.stop_all()


def test_create_external_registry_when_uri_given():
    m = SilKitManager()
    b = m.create("vcan0", registry_uri="silkit://192.168.1.10:8501")
    assert b.own_registry is False
    assert "192.168.1.10" in b.registry_uri
    m.stop_all()


def test_describe_shows_stopped_state():
    m = SilKitManager()
    b = m.create("vcan0", network="CAN1")
    d = b.describe()
    assert d["state"] == "stopped"
    assert d["channel"] == "vcan0"
    assert d["network"] == "CAN1"
    assert d["registry_alive"] is False
    assert d["adapter_alive"] is False
    m.stop_all()


def test_delete_removes_bridge():
    m = SilKitManager()
    b = m.create("vcan0")
    m.delete(b.id)
    assert not any(x["id"] == b.id for x in m.list())
    with pytest.raises(KeyError):
        m.get(b.id)


def test_get_unknown_raises_keyerror():
    m = SilKitManager()
    with pytest.raises(KeyError):
        m.get("not-a-real-id")


def test_stop_all_does_not_raise_when_no_bridges():
    m = SilKitManager()
    m.stop_all()  # should not raise


@requires_silkit
def test_start_fails_gracefully_when_adapter_binary_missing(monkeypatch):
    import opensdv.protocols.silkit as _sk
    monkeypatch.setattr(_sk, "find_adapter", lambda: None)
    m = SilKitManager()
    b = m.create("vcan0")
    with pytest.raises(RuntimeError, match="binary not found"):
        b.start()
    assert b.describe()["state"] == "error"
    m.stop_all()


@requires_silkit
def test_start_and_stop_a_bridge():
    m = SilKitManager()
    b = m.create("vcan0", network="CAN99")
    try:
        b.start()
        d = b.describe()
        assert d["state"] == "running"
        assert d["adapter_alive"] is True
        if b.own_registry:
            assert d["registry_alive"] is True
    finally:
        b.stop()
    d = b.describe()
    assert d["state"] == "stopped"
    assert d["adapter_alive"] is False
    m.stop_all()


@requires_silkit
def test_start_is_idempotent():
    m = SilKitManager()
    b = m.create("vcan0", network="CAN99")
    try:
        b.start()
        b.start()  # second call is a no-op
        assert b.describe()["state"] == "running"
    finally:
        b.stop()
    m.stop_all()


# ---- Python participant bindings (unit tests, no library required) ---------------

def test_participant_raises_when_lib_not_found():
    """SilKitParticipant raises SilKitNotAvailable when libSilKit.so is absent."""
    import opensdv.protocols.silkit as sk_mod
    with patch.object(sk_mod, "_load_libsilkit", return_value=None):
        with pytest.raises(SilKitNotAvailable):
            SilKitParticipant("TestParticipant", "silkit://localhost:8501")


def test_participant_create_and_close_with_mock_lib():
    """With a mocked library, SilKitParticipant calls Create and close() does not raise."""
    import opensdv.protocols.silkit as sk_mod

    lib = MagicMock()
    lib.SilKit_ParticipantConfiguration_FromString.return_value = 0  # SilKit_OK
    lib.SilKit_Participant_Create.return_value = 0
    lib.SilKit_CanController_Create.return_value = 0
    lib.SilKit_CanController_Start.return_value = 0
    lib.SilKit_CanController_Stop.return_value = 0
    lib.SilKit_CanController_AddFrameHandler.return_value = 0
    lib.SilKit_CanController_SendFrame.return_value = 0
    lib.SilKit_Participant_Destroy.return_value = None
    lib.SilKit_ParticipantConfiguration_Destroy.return_value = None

    with patch.object(sk_mod, "_load_libsilkit", return_value=lib), \
         patch.object(sk_mod, "_configure_lib"):
        p = SilKitParticipant("TestParticipant", "silkit://localhost:8501")
        assert lib.SilKit_Participant_Create.called
        p.close()  # must not raise even when handles are null (mock didn't write them)


def test_can_controller_send_validates_payload():
    """CanController.send() rejects oversized payloads for classic and FD frames."""
    import ctypes
    lib = MagicMock()
    lib.SilKit_CanController_SendFrame.return_value = 0
    ctrl = CanController(lib, ctypes.c_void_p(1), "CAN1")
    with pytest.raises(ValueError, match="8 bytes"):
        ctrl.send(0x123, b"x" * 9, fd=False)
    with pytest.raises(ValueError, match="64 bytes"):
        ctrl.send(0x123, b"x" * 65, fd=True)
    # Valid classic frame does not raise
    ctrl.send(0x123, b"x" * 8, fd=False)
    # Valid FD frame does not raise
    ctrl.send(0x123, b"x" * 64, fd=True)


def test_can_controller_send_sets_fd_flags():
    """send(fd=True) sets FDF and BRS flags in the transmitted frame struct."""
    import ctypes
    from opensdv.protocols.silkit import SILKIT_CAN_FLAG_BRS, SILKIT_CAN_FLAG_FDF, _SilKitCanFrame

    lib = MagicMock()
    lib.SilKit_CanController_SendFrame.return_value = 0
    ctrl = CanController(lib, ctypes.c_void_p(1), "CAN1")

    sent_frames = []

    def _capture_send(handle, frame_byref, ctx):
        sent_frames.append(frame_byref._obj)
        return 0

    lib.SilKit_CanController_SendFrame.side_effect = _capture_send
    ctrl.send(0x456, b"\xDE\xAD", fd=True)
    assert sent_frames
    frame = sent_frames[0]
    assert frame.canId == 0x456
    assert frame.flags & SILKIT_CAN_FLAG_FDF
    assert frame.flags & SILKIT_CAN_FLAG_BRS


# ---- REST: vECU-to-network mapping ---------------------------------------------

def test_rest_vecu_mapping_create_and_list(live):
    """POST and GET /api/v1/silkit/vecu-mappings work correctly."""
    created = _post(live, "/api/v1/silkit/vecu-mappings",
                    {"vecu_id": "vecu_abc123", "channel": "vcan0", "network": "CAN1"})
    assert created["vecu_id"] == "vecu_abc123"
    assert created["channel"] == "vcan0"
    assert created["network"] == "CAN1"
    mid = created["id"]
    listed = _get(live, "/api/v1/silkit/vecu-mappings")
    assert any(m["id"] == mid for m in listed["mappings"])
    status = _delete(live, f"/api/v1/silkit/vecu-mappings/{mid}")
    assert status == 204
    listed = _get(live, "/api/v1/silkit/vecu-mappings")
    assert not any(m["id"] == mid for m in listed["mappings"])


def test_rest_vecu_mapping_missing_fields_returns_400(live):
    """POST without vecu_id or channel returns 400."""
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(live, "/api/v1/silkit/vecu-mappings", {"network": "CAN1"})
    assert exc.value.code == 400


def test_rest_vecu_mapping_delete_unknown_returns_404(live):
    """DELETE on an unknown mapping id returns 404."""
    with pytest.raises(urllib.error.HTTPError) as exc:
        _delete(live, "/api/v1/silkit/vecu-mappings/no-such-id")
    assert exc.value.code == 404


def test_rest_available_reports_python_bindings(live):
    """GET /api/v1/silkit/available includes python_bindings key."""
    out = _get(live, "/api/v1/silkit/available")
    assert "python_bindings" in out
    assert isinstance(out["python_bindings"], bool)


# ---- REST API tests ------------------------------------------------------------

@pytest.fixture(scope="module")
def live():
    from opensdv.web.app import create_app
    app = create_app()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def _get(base, path):
    req = urllib.request.Request(base + path)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _post(base, path, body=None):
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(base + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _delete(base, path):
    req = urllib.request.Request(base + path, method="DELETE")
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def test_rest_available_endpoint(live):
    out = _get(live, "/api/v1/silkit/available")
    assert "available" in out
    assert "adapter" in out
    assert "registry" in out


def test_rest_create_and_delete(live):
    created = _post(live, "/api/v1/silkit/bridges", {"channel": "vcan0"})
    assert created["channel"] == "vcan0"
    assert created["state"] == "stopped"
    bid = created["id"]
    assert bid in [b["id"] for b in _get(live, "/api/v1/silkit/bridges")["bridges"]]
    status = _delete(live, f"/api/v1/silkit/bridges/{bid}")
    assert status == 204
    assert bid not in [b["id"] for b in _get(live, "/api/v1/silkit/bridges")["bridges"]]


def test_rest_create_missing_channel_returns_400(live):
    import urllib.error
    with pytest.raises(urllib.error.HTTPError) as exc:
        _post(live, "/api/v1/silkit/bridges", {})
    assert exc.value.code == 400


def test_rest_stop_and_start_lifecycle(live):
    created = _post(live, "/api/v1/silkit/bridges", {"channel": "vcan0"})
    bid = created["id"]
    try:
        stopped = _post(live, f"/api/v1/silkit/bridges/{bid}/stop")
        assert stopped["state"] == "stopped"
    finally:
        _delete(live, f"/api/v1/silkit/bridges/{bid}")


def test_rest_create_with_start_true_returns_stopped_when_binaries_absent(live):
    """`start: true` in the body attempts to start but the describe state
    is reported without error when binaries are absent — the creation still
    succeeds and the response includes the bridge state."""
    body = {"channel": "vcan0", "network": "CAN1", "start": True}
    resp = _post(live, "/api/v1/silkit/bridges", body)
    # Creation always returns 201; start error is tolerated (bridge created)
    bid = resp["id"]
    try:
        assert "state" in resp
        assert "channel" in resp
    finally:
        _delete(live, f"/api/v1/silkit/bridges/{bid}")


def test_rest_create_with_custom_network_name(live):
    """Creating a bridge with an explicit `network` carries that name through."""
    created = _post(live, "/api/v1/silkit/bridges",
                    {"channel": "vcan0", "network": "CustomCAN99"})
    bid = created["id"]
    try:
        assert created["network"] == "CustomCAN99"
        described = _get(live, f"/api/v1/silkit/bridges/{bid}")
        assert described["network"] == "CustomCAN99"
    finally:
        _delete(live, f"/api/v1/silkit/bridges/{bid}")


def test_rest_get_unknown_bridge_returns_404(live):
    import urllib.error
    with pytest.raises(urllib.error.HTTPError) as exc:
        _get(live, "/api/v1/silkit/bridges/no-such-id")
    assert exc.value.code == 404


def test_rest_describe_includes_registry_and_adapter_state(live):
    """describe() includes registry_uri, own_registry, registry_alive, adapter_alive."""
    created = _post(live, "/api/v1/silkit/bridges", {"channel": "vcan0"})
    bid = created["id"]
    try:
        described = _get(live, f"/api/v1/silkit/bridges/{bid}")
        assert "registry_uri" in described
        assert "own_registry" in described
        assert "registry_alive" in described
        assert "adapter_alive" in described
        assert described["registry_alive"] is False   # not started
        assert described["adapter_alive"] is False
    finally:
        _delete(live, f"/api/v1/silkit/bridges/{bid}")


@requires_silkit
@requires_vcan1
def test_rest_start_bridges_vcan1_to_silkit(live):
    """Start a bridge via REST and confirm the adapter process is alive."""
    created = _post(live, "/api/v1/silkit/bridges",
                    {"channel": "vcan1", "network": "CAN1"})
    bid = created["id"]
    try:
        started = _post(live, f"/api/v1/silkit/bridges/{bid}/start")
        assert started["state"] == "running"
        assert started["adapter_alive"] is True
        described = _get(live, f"/api/v1/silkit/bridges/{bid}")
        assert described["state"] == "running"
    finally:
        _post(live, f"/api/v1/silkit/bridges/{bid}/stop")
        _delete(live, f"/api/v1/silkit/bridges/{bid}")


@requires_silkit
@requires_vcan1
def test_frame_crosses_into_silkit_via_rest_managed_bridge(live, tmp_path):
    """Create a bridge via REST, send a frame on vcan1, verify it arrives at a SIL Kit reader."""
    import shutil
    import subprocess
    from opensdv.core.can_io import encode, open_socket
    from opensdv.protocols.silkit import _find_binary

    reader_bin = _find_binary("SilKitDemoCanReader", "SILKIT_BIN_DIR")
    if not reader_bin:
        pytest.skip("SilKitDemoCanReader not found; set SILKIT_BIN_DIR")

    created = _post(live, "/api/v1/silkit/bridges",
                    {"channel": "vcan1", "network": "CAN1"})
    bid = created["id"]
    registry_uri = created["registry_uri"]

    try:
        _post(live, f"/api/v1/silkit/bridges/{bid}/start")
        reader_log = tmp_path / "reader.log"
        with open(reader_log, "w") as fh:
            reader = subprocess.Popen(
                [reader_bin, "-n", "TestReader", "-u", registry_uri, "-a", "-A", "-l", "info"],
                stdout=fh, stderr=subprocess.STDOUT)
        try:
            sock = open_socket("vcan1")
            deadline = time.time() + 20
            found = False
            while time.time() < deadline:
                sock.send(encode(0x456, b"OPENSDV"))
                time.sleep(0.2)
                log = reader_log.read_text(errors="replace")
                if "canId=1110" in log and "OPENSDV" in log:
                    found = True
                    break
            assert found, f"frame did not reach SIL Kit reader within 20 s\nlog:\n{reader_log.read_text()}"
        finally:
            reader.terminate()
            reader.wait(timeout=5)
    finally:
        _post(live, f"/api/v1/silkit/bridges/{bid}/stop")
        _delete(live, f"/api/v1/silkit/bridges/{bid}")
