"""SIL Kit <-> SocketCAN bridge PoC: a CAN frame sent on vcan1 must reach a SIL Kit CAN reader.

Needs the SIL Kit 5.0.8 binaries (sil-kit-registry, sil-kit-adapter-vcan, SilKitDemoCanReader) on PATH
or in the directory named by SILKIT_BIN_DIR, plus the vcan1 interface on the host. Skips otherwise.
See SILKIT_POC.md. Registry is started on a free local port, so it does not clash with a running one.
"""
import os
import shutil
import socket
import subprocess
import time

import pytest

from opensdv.core.can_io import encode, open_socket

CHANNEL = "vcan1"
NETWORK = "CAN1"
MARKER = b"OPENSDV"
MARKER_LINE = "canId=1110, data='OPENSDV'"  # 0x456 == 1110


def _find(name, env_dir_var):
    """Binary from the directory in env_dir_var, else PATH. None if absent."""
    d = os.environ.get(env_dir_var)
    if d and os.path.isfile(os.path.join(d, name)):
        return os.path.join(d, name)
    return shutil.which(name)


# SIL Kit package (registry + demos) and the separately built vcan adapter (its build/bin dir).
REGISTRY = _find("sil-kit-registry", "SILKIT_BIN_DIR")
READER = _find("SilKitDemoCanReader", "SILKIT_BIN_DIR")
ADAPTER = _find("sil-kit-adapter-vcan", "SILKIT_ADAPTER_BIN_DIR")
requires_silkit = pytest.mark.skipif(
    not (REGISTRY and READER and ADAPTER),
    reason="SIL Kit binaries not found: set SILKIT_BIN_DIR (registry + SilKitDemoCanReader) and "
           "SILKIT_ADAPTER_BIN_DIR (sil-kit-adapter-vcan) or put them on PATH; see SILKIT_POC.md",
)
requires_vcan = pytest.mark.skipif(
    not os.path.isdir(f"/sys/class/net/{CHANNEL}"),
    reason=f"{CHANNEL} not present on this host",
)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@requires_silkit
@requires_vcan
def test_vcan1_frame_crosses_into_silkit_can_network(tmp_path):
    port = _free_port()
    uri = f"silkit://localhost:{port}"
    procs = []
    try:
        reg = subprocess.Popen(
            [REGISTRY, "--listen-uri", f"silkit://127.0.0.1:{port}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(reg)
        time.sleep(1.0)

        adapter = subprocess.Popen(
            [ADAPTER, "--name", "PocAdapter", "--registry-uri", uri,
             "--can-name", CHANNEL, "--network", NETWORK],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(adapter)

        reader_log = tmp_path / "reader.log"
        with open(reader_log, "w") as fh:
            reader = subprocess.Popen(
                [READER, "-n", "PocCanReader", "-u", uri, "-a", "-A", "-l", "info"],
                stdout=fh, stderr=subprocess.STDOUT)
        procs.append(reader)

        # Send the frame repeatedly: the reader may not be connected yet when the first one goes out.
        sock = open_socket(CHANNEL)
        deadline = time.time() + 20
        seen = False
        while time.time() < deadline and not seen:
            sock.send(encode(0x456, MARKER))
            time.sleep(0.5)
            seen = MARKER_LINE in reader_log.read_text()
        sock.close()

        assert seen, f"frame on {CHANNEL} never reached the SIL Kit reader; log:\n{reader_log.read_text()}"
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
