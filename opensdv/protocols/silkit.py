"""SIL Kit integration: process-level bridge manager and Python participant bindings.

Bridge manager (``SilKitBridge`` / ``SilKitManager``):
  Starts/stops a sil-kit-registry and sil-kit-adapter-vcan process pair that connects a
  SocketCAN interface to a named SIL Kit CAN network.  No library required.

Python participant (``SilKitParticipant`` / ``CanController``):
  ctypes binding to libSilKit.so.  Lets Python code join a SIL Kit simulation directly —
  publish and subscribe to CAN (classic) and CAN FD frames without running the vcan adapter.
  Raises ``SilKitNotAvailable`` when libSilKit.so cannot be found.  Library discovery order:
    1. ``SILKIT_LIB_DIR`` environment variable.
    2. Standard system library paths (ld.so cache).

vECU-to-network mapping (``SilKitVecuMapping``):
  REST-managed table that maps a vECU virtual CAN channel to a SIL Kit network name, so the
  bridge is started automatically when the vECU starts and torn down when it stops.

Binary discovery order for process tools:
  1. Environment variable (``SILKIT_BIN_DIR`` for registry/demos,
     ``SILKIT_ADAPTER_BIN_DIR`` for the vcan adapter).
  2. ``PATH``.
"""

import ctypes
import ctypes.util
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional


# ---------------------------------------------------------------------------
# SIL Kit Python participant (ctypes binding)
# ---------------------------------------------------------------------------

class SilKitNotAvailable(Exception):
    """libSilKit.so is not installed or not discoverable on this host."""


def _load_libsilkit() -> Optional[ctypes.CDLL]:
    """Try to load libSilKit.so; return None if it cannot be found."""
    # 1. SILKIT_LIB_DIR env var
    lib_dir = os.environ.get("SILKIT_LIB_DIR")
    if lib_dir:
        for name in ("libSilKit.so", "libSilKit.dylib", "SilKit.dll"):
            path = os.path.join(lib_dir, name)
            if os.path.isfile(path):
                try:
                    return ctypes.CDLL(path)
                except OSError:
                    pass
    # 2. System linker paths
    found = ctypes.util.find_library("SilKit") or ctypes.util.find_library("silkit")
    if found:
        try:
            return ctypes.CDLL(found)
        except OSError:
            pass
    return None


# SIL Kit C API types
_SilKitReturnCode = ctypes.c_int32
_SilKit_OK = 0

# CAN frame flags
SILKIT_CAN_FLAG_NONE = 0x00
SILKIT_CAN_FLAG_BRS  = 0x02   # bit-rate switch (FD)
SILKIT_CAN_FLAG_FDF  = 0x04   # FD frame format
SILKIT_CAN_FLAG_IDE  = 0x20   # extended frame ID


class _SilKitCanFrame(ctypes.Structure):
    _fields_ = [
        ("canId",  ctypes.c_uint32),
        ("flags",  ctypes.c_uint32),
        ("dlc",    ctypes.c_uint32),
        ("sdt",    ctypes.c_uint32),
        ("vcid",   ctypes.c_uint32),
        ("af",     ctypes.c_uint32),
        ("data",   ctypes.POINTER(ctypes.c_uint8)),
        ("size",   ctypes.c_size_t),
    ]


class _SilKitCanFrameHandler(ctypes.Structure):
    _fields_ = [("id", ctypes.c_uint32)]


# Callback type: (context, controller, event) — we simplify by ignoring context/event detail
_SilKitFrameHandlerFn = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


def _configure_lib(lib: ctypes.CDLL) -> None:
    """Set argtypes/restypes for the SIL Kit functions we use."""
    # SilKit_Config_ParticipantConfigurationFromString
    lib.SilKit_ParticipantConfiguration_FromString.restype = _SilKitReturnCode
    lib.SilKit_ParticipantConfiguration_FromString.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),  # out config handle
        ctypes.c_char_p,                  # yaml string
    ]
    # SilKit_Participant_Create
    lib.SilKit_Participant_Create.restype = _SilKitReturnCode
    lib.SilKit_Participant_Create.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),  # out participant handle
        ctypes.c_void_p,                  # config handle
        ctypes.c_char_p,                  # participant name
        ctypes.c_char_p,                  # registry URI
    ]
    # SilKit_CanController_Create
    lib.SilKit_CanController_Create.restype = _SilKitReturnCode
    lib.SilKit_CanController_Create.argtypes = [
        ctypes.POINTER(ctypes.c_void_p),  # out controller handle
        ctypes.c_void_p,                  # participant handle
        ctypes.c_char_p,                  # controller name
        ctypes.c_char_p,                  # network name
    ]
    # SilKit_CanController_Start / Stop
    lib.SilKit_CanController_Start.restype = _SilKitReturnCode
    lib.SilKit_CanController_Start.argtypes = [ctypes.c_void_p]
    lib.SilKit_CanController_Stop.restype = _SilKitReturnCode
    lib.SilKit_CanController_Stop.argtypes = [ctypes.c_void_p]
    # SilKit_CanController_AddFrameTransmitHandler (frame transmit direction from this participant)
    lib.SilKit_CanController_AddFrameHandler.restype = _SilKitReturnCode
    lib.SilKit_CanController_AddFrameHandler.argtypes = [
        ctypes.c_void_p,                    # controller
        ctypes.c_void_p,                    # context (user data)
        _SilKitFrameHandlerFn,              # handler function
        ctypes.c_uint32,                    # direction filter
        ctypes.POINTER(_SilKitCanFrameHandler),  # out handler id
    ]
    # SilKit_CanController_SendFrame
    lib.SilKit_CanController_SendFrame.restype = _SilKitReturnCode
    lib.SilKit_CanController_SendFrame.argtypes = [
        ctypes.c_void_p,                    # controller
        ctypes.POINTER(_SilKitCanFrame),    # frame
        ctypes.c_void_p,                    # user context
    ]
    # SilKit_Participant_Destroy
    lib.SilKit_Participant_Destroy.restype = ctypes.c_void_p
    lib.SilKit_Participant_Destroy.argtypes = [ctypes.c_void_p]
    # SilKit_ParticipantConfiguration_Destroy
    lib.SilKit_ParticipantConfiguration_Destroy.restype = ctypes.c_void_p
    lib.SilKit_ParticipantConfiguration_Destroy.argtypes = [ctypes.c_void_p]


class CanController:
    """Python wrapper for a single SIL Kit CAN controller on one network."""

    def __init__(self, lib: ctypes.CDLL, handle: ctypes.c_void_p, network: str):
        self._lib = lib
        self._handle = handle
        self.network = network
        self._handlers: list[_SilKitCanFrameHandler] = []
        self._callbacks: list[tuple[_SilKitFrameHandlerFn, Callable]] = []

    def start(self) -> None:
        rc = self._lib.SilKit_CanController_Start(self._handle)
        if rc != _SilKit_OK:
            raise RuntimeError(f"SilKit_CanController_Start failed: {rc}")

    def stop(self) -> None:
        self._lib.SilKit_CanController_Stop(self._handle)

    def add_frame_handler(self, callback: Callable[[int, bytes, int], None]) -> None:
        """Subscribe to CAN frames. callback(frame_id, data, flags) called for each received frame."""
        lib = self._lib

        def _raw(ctx, ctrl, event_ptr):
            if not event_ptr:
                return
            # event is SilKit_CanFrameTransmitEvent: [timestamp (uint64), frame (SilKitCanFrame*), ...]
            # We use a simplified struct: just read canId/flags/data from the embedded frame at offset 8.
            frame_ptr = ctypes.cast(event_ptr, ctypes.POINTER(ctypes.c_uint8))
            try:
                frame_offset = ctypes.sizeof(ctypes.c_uint64)  # timestamp field
                frame = ctypes.cast(ctypes.addressof(frame_ptr.contents) + frame_offset,
                                    ctypes.POINTER(_SilKitCanFrame)).contents
                data_bytes = bytes(frame.data[:frame.size])
                callback(frame.canId, data_bytes, frame.flags)
            except Exception:
                pass

        fn = _SilKitFrameHandlerFn(_raw)
        hid = _SilKitCanFrameHandler()
        # Direction 0x3 = TX | RX
        rc = lib.SilKit_CanController_AddFrameHandler(self._handle, None, fn, 0x3, ctypes.byref(hid))
        if rc != _SilKit_OK:
            raise RuntimeError(f"SilKit_CanController_AddFrameHandler failed: {rc}")
        self._callbacks.append((fn, callback))
        self._handlers.append(hid)

    def send(self, frame_id: int, data: bytes, fd: bool = False) -> None:
        """Transmit a CAN (classic or FD) frame to this network."""
        if fd and len(data) > 64:
            raise ValueError(f"CAN FD max payload is 64 bytes (got {len(data)})")
        if not fd and len(data) > 8:
            raise ValueError(f"Classic CAN max payload is 8 bytes (got {len(data)})")
        buf = (ctypes.c_uint8 * len(data))(*data)
        flags = (SILKIT_CAN_FLAG_FDF | SILKIT_CAN_FLAG_BRS) if fd else SILKIT_CAN_FLAG_NONE
        frame = _SilKitCanFrame(
            canId=frame_id,
            flags=flags,
            dlc=len(data),
            data=buf,
            size=len(data),
        )
        rc = self._lib.SilKit_CanController_SendFrame(self._handle, ctypes.byref(frame), None)
        if rc != _SilKit_OK:
            raise RuntimeError(f"SilKit_CanController_SendFrame failed: {rc}")


class SilKitParticipant:
    """Python SIL Kit participant — publishes and subscribes to CAN / CAN FD networks.

    Raises ``SilKitNotAvailable`` on construction when libSilKit.so is not found.

    Example::

        with SilKitParticipant("MyECU", "silkit://localhost:8501") as p:
            ctrl = p.create_can_controller("CAN1", "CAN1")
            ctrl.add_frame_handler(lambda fid, data, flags: print(fid, data.hex()))
            ctrl.start()
            ctrl.send(0x123, b"hello")
    """

    def __init__(self, name: str, registry_uri: str = "silkit://localhost:8501",
                 config_yaml: str = ""):
        lib = _load_libsilkit()
        if lib is None:
            raise SilKitNotAvailable(
                "libSilKit.so not found; install the SIL Kit SDK and set SILKIT_LIB_DIR")
        _configure_lib(lib)
        self._lib = lib
        self._controllers: list[CanController] = []

        cfg_handle = ctypes.c_void_p()
        yaml = config_yaml.encode() or b""
        rc = lib.SilKit_ParticipantConfiguration_FromString(ctypes.byref(cfg_handle), yaml)
        if rc != _SilKit_OK:
            raise RuntimeError(f"SilKit_ParticipantConfiguration_FromString failed: {rc}")
        self._cfg = cfg_handle

        part_handle = ctypes.c_void_p()
        rc = lib.SilKit_Participant_Create(ctypes.byref(part_handle),
                                           cfg_handle,
                                           name.encode(),
                                           registry_uri.encode())
        if rc != _SilKit_OK:
            lib.SilKit_ParticipantConfiguration_Destroy(cfg_handle)
            raise RuntimeError(f"SilKit_Participant_Create failed: {rc}")
        self._handle = part_handle

    def create_can_controller(self, ctrl_name: str, network: str) -> CanController:
        """Create a CAN controller on the given SIL Kit network name."""
        handle = ctypes.c_void_p()
        rc = self._lib.SilKit_CanController_Create(
            ctypes.byref(handle), self._handle,
            ctrl_name.encode(), network.encode())
        if rc != _SilKit_OK:
            raise RuntimeError(f"SilKit_CanController_Create failed: {rc}")
        ctrl = CanController(self._lib, handle, network)
        self._controllers.append(ctrl)
        return ctrl

    def close(self) -> None:
        for ctrl in self._controllers:
            try:
                ctrl.stop()
            except Exception:
                pass
        self._controllers.clear()
        if self._handle:
            self._lib.SilKit_Participant_Destroy(self._handle)
            self._handle = None
        if self._cfg:
            self._lib.SilKit_ParticipantConfiguration_Destroy(self._cfg)
            self._cfg = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ---------------------------------------------------------------------------
# vECU-to-network mapping
# ---------------------------------------------------------------------------

@dataclass
class VecuMapping:
    """Maps a vECU virtual CAN channel to a SIL Kit network."""
    id: str
    vecu_id: str          # vECU id as tracked by api_platform
    channel: str          # SocketCAN interface, e.g. "vcan0"
    network: str          # SIL Kit network name, e.g. "CAN1"
    registry_uri: str     # target SIL Kit registry
    auto_start: bool      # start the bridge when the vECU starts
    _bridge_id: Optional[str] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        return {"id": self.id, "vecu_id": self.vecu_id, "channel": self.channel,
                "network": self.network, "registry_uri": self.registry_uri,
                "auto_start": self.auto_start, "bridge_id": self._bridge_id}


def _find_binary(name: str, env_dir_var: str) -> Optional[str]:
    d = os.environ.get(env_dir_var)
    if d:
        candidate = os.path.join(d, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return shutil.which(name)


def find_registry() -> Optional[str]:
    return _find_binary("sil-kit-registry", "SILKIT_BIN_DIR")


def find_adapter() -> Optional[str]:
    return _find_binary("sil-kit-adapter-vcan", "SILKIT_ADAPTER_BIN_DIR")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class SilKitBridge:
    """Manages a registry + adapter pair for one SocketCAN channel."""
    id: str
    channel: str           # e.g. "vcan0"
    network: str           # SIL Kit CAN network name, e.g. "CAN1"
    registry_uri: str      # e.g. "silkit://localhost:8501" — may point to an external registry
    own_registry: bool     # True if we started the registry ourselves

    _registry_proc: Optional[subprocess.Popen] = field(default=None, repr=False)
    _adapter_proc: Optional[subprocess.Popen] = field(default=None, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _state: str = field(default="stopped", repr=False)
    _error: str = field(default="", repr=False)

    def describe(self) -> dict:
        with self._lock:
            reg_alive = self._registry_proc is not None and self._registry_proc.poll() is None
            adp_alive = self._adapter_proc is not None and self._adapter_proc.poll() is None
            return {
                "id": self.id,
                "channel": self.channel,
                "network": self.network,
                "registry_uri": self.registry_uri,
                "own_registry": self.own_registry,
                "state": self._state,
                "registry_alive": reg_alive,
                "adapter_alive": adp_alive,
                "error": self._error,
            }

    def start(self, adapter_name: str = "opensdv-adapter") -> None:
        with self._lock:
            if self._state == "running":
                return
            self._state = "starting"
            self._error = ""

        reg_bin = find_registry()
        adp_bin = find_adapter()
        if not adp_bin:
            with self._lock:
                self._state = "error"
                self._error = "sil-kit-adapter-vcan binary not found; set SILKIT_ADAPTER_BIN_DIR"
            raise RuntimeError(self._error)

        try:
            if self.own_registry:
                if not reg_bin:
                    with self._lock:
                        self._state = "error"
                        self._error = "sil-kit-registry binary not found; set SILKIT_BIN_DIR"
                    raise RuntimeError(self._error)
                reg_proc = subprocess.Popen(
                    [reg_bin, "--listen-uri", self.registry_uri],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with self._lock:
                    self._registry_proc = reg_proc
                # Give the registry a moment to bind its port
                time.sleep(0.8)
                if reg_proc.poll() is not None:
                    raise RuntimeError(f"sil-kit-registry exited immediately (code {reg_proc.returncode})")

            adp_proc = subprocess.Popen(
                [adp_bin, "--name", adapter_name,
                 "--registry-uri", self.registry_uri,
                 "--can-name", self.channel,
                 "--network", self.network],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            with self._lock:
                self._adapter_proc = adp_proc
                self._state = "running"
        except Exception as exc:
            self._stop_locked()
            with self._lock:
                self._state = "error"
                self._error = str(exc)
            raise

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()
            self._state = "stopped"

    def _stop_locked(self) -> None:
        for proc in (self._adapter_proc, self._registry_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        self._adapter_proc = None
        self._registry_proc = None


class SilKitManager:
    """Singleton that tracks SIL Kit bridges and exposes a REST-friendly interface."""

    def __init__(self):
        self._bridges: dict[str, SilKitBridge] = {}
        self._lock = threading.Lock()

    def create(self, channel: str, network: str = "CAN1",
               registry_uri: str = None, own_registry: bool = None) -> SilKitBridge:
        """Create (but do not start) a bridge.

        If ``registry_uri`` is omitted, a new registry is started on a free local port
        (``own_registry=True``). If it is given, the bridge connects to that external
        registry (``own_registry=False`` unless overridden).
        """
        if registry_uri is None:
            port = _free_port()
            registry_uri = f"silkit://localhost:{port}"
            if own_registry is None:
                own_registry = True
        elif own_registry is None:
            own_registry = False

        bid = "sk_" + uuid.uuid4().hex[:8]
        bridge = SilKitBridge(
            id=bid, channel=channel, network=network,
            registry_uri=registry_uri, own_registry=own_registry,
        )
        with self._lock:
            self._bridges[bid] = bridge
        return bridge

    def get(self, bridge_id: str) -> SilKitBridge:
        with self._lock:
            if bridge_id not in self._bridges:
                raise KeyError(bridge_id)
            return self._bridges[bridge_id]

    def list(self) -> list[dict]:
        with self._lock:
            bridges = list(self._bridges.values())
        return [b.describe() for b in bridges]

    def start(self, bridge_id: str) -> dict:
        bridge = self.get(bridge_id)
        bridge.start()
        return bridge.describe()

    def stop(self, bridge_id: str) -> dict:
        bridge = self.get(bridge_id)
        bridge.stop()
        return bridge.describe()

    def delete(self, bridge_id: str) -> None:
        bridge = self.get(bridge_id)
        bridge.stop()
        with self._lock:
            self._bridges.pop(bridge_id, None)

    def stop_all(self) -> None:
        with self._lock:
            bridges = list(self._bridges.values())
        for b in bridges:
            try:
                b.stop()
            except Exception:
                pass


manager = SilKitManager()
