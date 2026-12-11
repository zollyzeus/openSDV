"""HilTarget: first-class Hardware-in-the-Loop target.

Wraps an SSH connection to a real ECU board (e.g. Embest Sabre Lite running
the ic_hil_openhmi binary) and optionally bridges its CAN traffic to a local
vcan interface via socat/can-utils, mirroring the VirtualEcu API surface so
test scripts can swap targets without change.

Typical usage::

    hil = HilTarget("sabre", host="192.168.7.2", user="root",
                    can_iface="can0", local_vcan="vcan0")
    hil.start()
    hil.send_frame(0x321, bytes([0x01, 0x02, 0x03, 0x04]))
    out = hil.exec("cat /proc/loadavg")
    hil.stop()
"""
from __future__ import annotations

import shlex
import subprocess
import threading
import time
from typing import Optional


class HilTarget:
    """Hardware-in-the-Loop target over SSH with optional CAN bridge.

    Parameters
    ----------
    name : str
        Human-readable label used in test reports.
    host : str
        SSH hostname or IP of the target board.
    user : str
        SSH username (default "root").
    can_iface : str
        CAN interface name *on the board* (e.g. "can0").
    local_vcan : str
        Local vcan interface to bridge to (e.g. "vcan0"). When non-empty a
        ``cangw`` bridge is started on ``start()`` and torn down on ``stop()``.
    ssh_key : str or None
        Path to an SSH private key; if None uses SSH agent / default key.
    port : int
        SSH port (default 22).
    """

    def __init__(self, name: str, host: str, user: str = "root",
                 can_iface: str = "can0", local_vcan: str = "vcan0",
                 ssh_key: Optional[str] = None, port: int = 22):
        self.id = f"hil_{name}"
        self.name = name
        self.host = host
        self.user = user
        self.can_iface = can_iface
        self.local_vcan = local_vcan
        self.ssh_key = ssh_key
        self.port = port
        self.state = "stopped"
        self.error: Optional[str] = None
        self._bridge_proc: Optional[subprocess.Popen] = None
        self._stats = {"frames_sent": 0, "errors": 0}

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def start(self):
        """Verify SSH reachability and optionally start the CAN bridge."""
        try:
            self.exec("true", timeout=5)
        except Exception as e:
            self.state = "error"
            self.error = f"SSH unreachable: {e}"
            return
        if self.local_vcan:
            self._start_bridge()
        self.state = "running"
        self.error = None

    def stop(self):
        """Stop the CAN bridge and mark the target as stopped."""
        if self._bridge_proc is not None:
            try:
                self._bridge_proc.terminate()
                self._bridge_proc.wait(timeout=3)
            except Exception:
                pass
            self._bridge_proc = None
        self.state = "stopped"

    # -------------------------------------------------------------------------
    # CAN frame injection
    # -------------------------------------------------------------------------

    def send_frame(self, can_id: int, data: bytes, iface: Optional[str] = None) -> bool:
        """Send a CAN frame to the board via cansend over SSH.

        Returns True on success, False on error.
        """
        iface = iface or self.can_iface
        hex_data = "".join(f"{b:02X}" for b in data)
        cmd = f"cansend {iface} {can_id:03X}#{hex_data}"
        try:
            self.exec(cmd, timeout=3)
            self._stats["frames_sent"] += 1
            return True
        except Exception as e:
            self._stats["errors"] += 1
            self.error = str(e)
            return False

    # -------------------------------------------------------------------------
    # Remote command execution
    # -------------------------------------------------------------------------

    def exec(self, cmd: str, timeout: int = 10) -> str:
        """Run a shell command on the board via SSH. Returns stdout as str."""
        ssh_cmd = self._ssh_base() + [cmd]
        result = subprocess.run(
            ssh_cmd, capture_output=True, text=True, timeout=timeout
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"SSH command failed (rc={result.returncode}): {result.stderr.strip()}"
            )
        return result.stdout

    def exec_background(self, cmd: str) -> subprocess.Popen:
        """Launch a command on the board in the background. Returns the Popen handle."""
        ssh_cmd = self._ssh_base() + [cmd]
        return subprocess.Popen(ssh_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    # -------------------------------------------------------------------------
    # Introspection
    # -------------------------------------------------------------------------

    def stats(self) -> dict:
        return dict(self._stats)

    def status(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "host": self.host,
            "state": self.state,
            "error": self.error,
            "can_iface": self.can_iface,
            "local_vcan": self.local_vcan,
            **self._stats,
        }

    # -------------------------------------------------------------------------
    # Internal helpers
    # -------------------------------------------------------------------------

    def _ssh_base(self) -> list:
        cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes",
               "-p", str(self.port)]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        cmd.append(f"{self.user}@{self.host}")
        return cmd

    def _start_bridge(self):
        """Start a cangw bridge: board can_iface ↔ local_vcan via SSH tunnel + socat."""
        # Use `candump` on the board piped via SSH to `canplayer` locally —
        # a simple, dependency-free one-way bridge sufficient for test injection.
        # For bidirectional bridging, cangw or a vxcan tunnel would be used.
        ssh_cmd = self._ssh_base() + [
            f"candump -L {self.can_iface}"
        ]
        canplayer_cmd = ["canplayer", f"-I", "/dev/stdin", f"{self.local_vcan}={self.can_iface}"]
        try:
            dump_proc = subprocess.Popen(ssh_cmd, stdout=subprocess.PIPE)
            player_proc = subprocess.Popen(canplayer_cmd, stdin=dump_proc.stdout)
            dump_proc.stdout.close()
            self._bridge_proc = player_proc
        except FileNotFoundError:
            # candump / canplayer not available; bridge silently skipped
            self._bridge_proc = None
