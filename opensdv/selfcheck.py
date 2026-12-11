"""Host capability checks. Missing components are reported, never silently ignored."""
import os
import shutil
import subprocess

from opensdv.config import find_renode

def _vcan_interface_exists():
    # `ip link show type vcan` exits 0 even with no vcan links, so check the sysfs entries instead
    return any(os.path.isdir(f"/sys/class/net/{n}") and _is_vcan(n) for n in os.listdir("/sys/class/net"))


def _is_vcan(name):
    try:
        with open(f"/sys/class/net/{name}/type") as f:
            return f.read().strip() == "280"  # ARPHRD_CAN
    except OSError:
        return False


def _tap_interface_available():
    """Check if TAP devices can be created or if any exist.
    This is a graceful check — users may not have sudo available.
    Returns True if at least one TAP device exists, or if tuntap kernel support is available."""
    # Check if any TAP device exists
    try:
        taps = [n for n in os.listdir("/sys/class/net") if n.startswith("tap")]
        if taps:
            return True
    except OSError:
        pass

    # Check if tuntap kernel module is available (soft check, doesn't require creation)
    try:
        result = subprocess.run(["cat", "/proc/modules"], capture_output=True, timeout=5)
        return b"tun" in result.stdout  # tuntap module is loaded
    except (OSError, subprocess.TimeoutExpired):
        pass

    return False


CHECKS = {
    "vcan interface (virtual CAN bus)": _vcan_interface_exists,
    "TAP device (Ethernet bridge)": _tap_interface_available,
    "Renode (MCU engine)": lambda: find_renode() is not None,
    "QEMU ARM64 (MPU engine)": lambda: shutil.which("qemu-system-aarch64") is not None,
    "Xvfb (virtual display)": lambda: shutil.which("Xvfb") is not None,
    "Docker daemon": lambda: _cmd_ok(["docker", "info"]),
}


def _cmd_ok(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run_checks():
    return {name: bool(fn()) for name, fn in CHECKS.items()}
