"""Verify the QNX-native API surfaces of the running qnx_cruise_ecu on the QNX host.

Each test inspects the live target over the SSH relay (127.0.0.1:2223, root login,
keyboard-interactive) and checks the OS-level artifact the API call produces:

  shm_open/mmap      -> /dev/shmem/opensdv_bms_state exists, 16 bytes (sizeof bms_state_t)
  name_attach        -> /dev/name/local/opensdv/cruise_ecu is registered
  MsgReceive         -> an ECU thread is blocked in RECEIVE state (pidin)
  slog2_register     -> slog2info holds entries from the opensdv_ecu buffer
  SCHED_RR priority  -> ECU threads run at priority 10, round-robin ("10r" in pidin)

Scope: these verify the ECU as a native process on the QNX hypervisor host.
They do not show guest-domain workloads.
"""
import time

import pytest

SSH_HOST, SSH_PORT = "127.0.0.1", 2223
ECU = "qnx_cruise_ecu"


@pytest.fixture(scope="module")
def qnx():
    paramiko = pytest.importorskip("paramiko")
    client = paramiko.SSHClient()
    try:
        t = paramiko.Transport((SSH_HOST, SSH_PORT))
        t.start_client(timeout=5)
        t.auth_interactive("root", lambda title, instr, prompts: ["root"] * len(prompts))
        client._transport = t
    except Exception as e:
        pytest.skip(f"SSH to QNX host failed: {e}")

    def run(cmd, timeout=15):
        _, out, err = client.exec_command(cmd, timeout=timeout)
        return (out.read() + err.read()).decode(errors="replace")

    if ECU not in run("pidin -f an"):
        pytest.skip(f"{ECU} is not running on the QNX host")
    yield run
    client.close()


def test_bms_shared_memory_object(qnx):
    listing = qnx("ls -l /dev/shmem/opensdv_bms_state")
    assert "opensdv_bms_state" in listing, listing
    # 16 bytes == sizeof(bms_state_t) in qnx_cruise_ecu.c
    assert " 16 " in listing, f"unexpected size: {listing}"


def test_bms_shared_memory_readable(qnx):
    dump = qnx("od -A d -t u1 /dev/shmem/opensdv_bms_state")
    assert dump.strip().splitlines()[-1].strip() == "0000016", dump


def test_ipc_name_registered(qnx):
    assert "cruise_ecu" in qnx("ls /dev/name/local/opensdv")


def test_ecu_thread_blocked_in_msgreceive(qnx):
    rows = [r for r in qnx(f"pidin -p {ECU}").splitlines() if ECU in r]
    assert any("RECEIVE" in r for r in rows), rows


def test_slog2_entries_from_ecu(qnx):
    log = qnx("slog2info | grep opensdv_ecu | tail -3")
    assert "opensdv_ecu" in log, "no opensdv_ecu entries in slog2"


def test_ecu_runs_sched_rr_priority_10(qnx):
    rows = [r for r in qnx(f"pidin -p {ECU}").splitlines() if ECU in r]
    assert rows and all(" 10r " in r for r in rows), rows
