"""Bus channels: each CAN interface the platform uses, with its own trace and monitor.

A channel must exist on the host before it is added (a SocketCAN interface, for example `vcan1`).
The platform does not create interfaces itself, because that needs root.

TAP devices and bridge support for Ethernet inter-vECU communication.
TAP creation requires root (like vcan module load). The systemd unit handles boot persistence.
"""
import collections
import os
import subprocess
import threading
import time

from opensdv.core.trace import Trace


_RATE_WINDOW = 5.0  # seconds used for rolling fps computation


class FrameRateTracker:
    """Rolling per-channel frame-rate counter."""

    def __init__(self, window=_RATE_WINDOW):
        self._window = window
        self._timestamps = collections.deque()
        self._total = 0
        self._peak = 0.0
        self._lock = threading.Lock()

    def on_frame(self):
        now = time.time()
        cutoff = now - self._window
        with self._lock:
            self._timestamps.append(now)
            self._total += 1
            # evict old timestamps
            while self._timestamps and self._timestamps[0] < cutoff:
                self._timestamps.popleft()
            fps = len(self._timestamps) / self._window
            if fps > self._peak:
                self._peak = fps

    def snapshot(self):
        now = time.time()
        cutoff = now - self._window
        with self._lock:
            while self._timestamps and self._timestamps[0] < cutoff:
                self._timestamps.popleft()
            fps = len(self._timestamps) / self._window
            return {"fps_now": round(fps, 2), "fps_peak": round(self._peak, 2),
                    "total_frames": self._total, "window_s": self._window}

class MessageStatsTracker:
    """Tracks per-CAN-ID frame counts and last-seen timestamps for a channel."""

    def __init__(self):
        self._ids = {}   # can_id -> {"count": int, "last_seen": float}
        self._lock = threading.Lock()

    def on_frame(self, can_id):
        now = time.time()
        with self._lock:
            entry = self._ids.get(can_id)
            if entry is None:
                self._ids[can_id] = {"count": 1, "last_seen": now}
            else:
                entry["count"] += 1
                entry["last_seen"] = now

    def snapshot(self):
        with self._lock:
            return [{"id": k, "id_hex": f"0x{k:03X}", "count": v["count"],
                     "last_seen": round(v["last_seen"], 3)}
                    for k, v in sorted(self._ids.items())]


ARPHRD_CAN = "280"


def present_can_interfaces():
    names = []
    try:
        candidates = os.listdir("/sys/class/net")
    except OSError:
        return names
    for name in candidates:
        try:
            with open(f"/sys/class/net/{name}/type") as f:
                if f.read().strip() == ARPHRD_CAN:
                    names.append(name)
        except OSError:
            continue
    return sorted(names)


def create_hint(name):
    return (f"channel {name} is not present on this host. Create it once with:\n"
            f"  sudo ip link add dev {name} type vcan && sudo ip link set up {name}")


class ChannelRegistry:
    def __init__(self, listeners=()):
        self.channels = {}
        self._listeners = list(listeners)
        self._frame_rates = {}    # channel name -> FrameRateTracker
        self._msg_stats = {}      # channel name -> MessageStatsTracker
        self._lock = threading.Lock()

    def add(self, name):
        """Register a channel. Raises ValueError if the interface is not present."""
        with self._lock:
            if name in self.channels:
                return self.channels[name]
            if name not in present_can_interfaces():
                raise ValueError(create_hint(name))
            trace = Trace(name)
            trace.listeners.extend(self._listeners)
            self.channels[name] = trace
            return trace

    def get(self, name):
        trace = self.channels.get(name)
        if trace is None:
            raise KeyError(name)
        return trace

    def start_all(self):
        for trace in self.channels.values():
            trace.start()

    def dispatch(self, entry):
        """Run the listener chain for a synthetic entry (no bus channel required)."""
        channel = entry.get("channel", "")
        if channel:
            with self._lock:
                if channel not in self._frame_rates:
                    self._frame_rates[channel] = FrameRateTracker()
                tracker = self._frame_rates[channel]
                if channel not in self._msg_stats:
                    self._msg_stats[channel] = MessageStatsTracker()
                msg_tracker = self._msg_stats[channel]
            tracker.on_frame()
            can_id = entry.get("id")
            if can_id is not None:
                msg_tracker.on_frame(can_id)
        for listener in self._listeners:
            try:
                listener(entry)
            except Exception:
                pass

    def frame_rate(self, channel):
        """Return rolling fps snapshot for a channel, or None if no frames seen."""
        with self._lock:
            tracker = self._frame_rates.get(channel)
        if tracker is None:
            return None
        return tracker.snapshot()

    def message_stats(self, channel):
        """Return per-CAN-ID frame counts for a channel, or None if no frames seen."""
        with self._lock:
            tracker = self._msg_stats.get(channel)
        if tracker is None:
            return None
        return tracker.snapshot()

    def describe(self):
        present = set(present_can_interfaces())
        out = [{"name": n, "present": n in present, "monitoring": t._running, "recording": t.recording,
                "frames": len(t.frames)}
               for n, t in self.channels.items()]
        out += [{"name": n, "present": True, "monitoring": False, "recording": False, "frames": 0}
                for n in sorted(present - set(self.channels))]
        return out


# ---- TAP Ethernet device management ----

def present_tap_devices():
    """List TAP devices currently present on the system (tap0, tap1, etc)."""
    names = []
    try:
        candidates = os.listdir("/sys/class/net")
    except OSError:
        return names
    for name in candidates:
        if name.startswith("tap") and os.path.isdir(f"/sys/class/net/{name}"):
            names.append(name)
    return sorted(names)


def _is_bridge(name):
    """Check if a network interface is a bridge."""
    try:
        return os.path.isdir(f"/sys/class/net/{name}/bridge")
    except OSError:
        return False


def present_bridge(name="br0"):
    """Check if a bridge exists on the system (default: br0)."""
    return _is_bridge(name)


def create_tap_hint(name):
    """Hint for creating a TAP device and bridge at boot."""
    return (f"TAP device {name} is not present. Create it with:\n"
            f"  sudo ip tuntap add mode tap name {name}\n"
            f"If this is the first TAP device, also create a bridge:\n"
            f"  sudo ip link add br0 type bridge\n"
            f"  sudo ip link set br0 up\n"
            f"Then add the TAP device to the bridge:\n"
            f"  sudo ip link set {name} master br0\n"
            f"Or enable the systemd service for persistent setup:\n"
            f"  sudo systemctl enable --now opensdv-tap.service")


def create_tap(name, bridge="br0"):
    """Create a TAP device and add it to a bridge. Requires root.

    Args:
        name: TAP device name (e.g., 'tap0')
        bridge: Bridge name to attach to (e.g., 'br0')

    Returns:
        dict with 'created_tap', 'created_bridge', 'added_to_bridge' keys

    Raises:
        RuntimeError: if operations fail (missing permissions, etc)
    """
    result = {"created_tap": False, "created_bridge": False, "added_to_bridge": False}

    # Check if TAP already exists
    if name in present_tap_devices():
        result["created_tap"] = True
    else:
        # Create TAP device
        try:
            subprocess.run(["sudo", "ip", "tuntap", "add", "mode", "tap", "name", name],
                          check=True, capture_output=True, timeout=5)
            result["created_tap"] = True
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"Failed to create TAP device {name}: {e}")

    # Check if bridge exists; if not, create it
    if not present_bridge(bridge):
        try:
            subprocess.run(["sudo", "ip", "link", "add", bridge, "type", "bridge"],
                          check=True, capture_output=True, timeout=5)
            subprocess.run(["sudo", "ip", "link", "set", bridge, "up"],
                          check=True, capture_output=True, timeout=5)
            result["created_bridge"] = True
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"Failed to create bridge {bridge}: {e}")

    # Add TAP to bridge if not already there
    try:
        # Check if TAP is already in the bridge
        bridge_members = _get_bridge_members(bridge)
        if name not in bridge_members:
            subprocess.run(["sudo", "ip", "link", "set", name, "master", bridge],
                          check=True, capture_output=True, timeout=5)
            subprocess.run(["sudo", "ip", "link", "set", name, "up"],
                          check=True, capture_output=True, timeout=5)
            result["added_to_bridge"] = True
        else:
            result["added_to_bridge"] = True
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Failed to add {name} to bridge {bridge}: {e}")

    return result


def _get_bridge_members(bridge):
    """Get list of member devices in a bridge."""
    members = []
    try:
        brctl_members_path = f"/sys/class/net/{bridge}/brif"
        if os.path.isdir(brctl_members_path):
            members = os.listdir(brctl_members_path)
    except OSError:
        pass
    return members


def bridge_ip(name="br0"):
    """Return the first IPv4 address assigned to a bridge, or None if unset or not present."""
    try:
        result = subprocess.run(["ip", "-4", "addr", "show", "dev", name],
                                capture_output=True, text=True, timeout=3)
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if stripped.startswith("inet "):
                return stripped.split()[1].split("/")[0]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def describe_tap_network():
    """Describe TAP devices and bridge status."""
    taps = present_tap_devices()
    bridge = "br0" if present_bridge("br0") else None
    bridge_members = _get_bridge_members("br0") if bridge else []

    return {
        "taps": taps,
        "bridge": bridge,
        "bridge_ip": bridge_ip() if bridge else None,
        "bridge_members": bridge_members,
        "bridge_present": bridge is not None
    }
