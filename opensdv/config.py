"""Runtime paths and external tool discovery.

The runtime directory must not contain spaces: Renode's script parser splits paths on whitespace.
"""
import os
import shutil
from pathlib import Path

RUNTIME_DIR = Path(os.environ.get("OPENSDV_RUNTIME", Path.home() / ".local/share/opensdv"))
FIRMWARE_DIR = RUNTIME_DIR / "firmware"
VECU_DIR = RUNTIME_DIR / "vecu"


def find_renode():
    candidates = [os.environ.get("OPENSDV_RENODE"), shutil.which("renode"),
                  str(Path.home() / ".local/bin/renode")]
    for c in candidates:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return c
    return None


def find_qemu(arch):
    return shutil.which(f"qemu-system-{arch}")
