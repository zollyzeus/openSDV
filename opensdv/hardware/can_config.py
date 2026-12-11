"""CAN hardware configuration helpers for real SocketCAN adapters.

Generates the shell commands needed to bring up hardware CAN interfaces.
Does not execute them (needs root); prints or returns the command strings.

Supported hardware:
  KvaserLeafLight — Kvaser Leaf Light v2 (USB ID 0bfd:0120)
                    Classic CAN only (no CAN FD), single port.
                    Appears as can0 when kernel kvaser_usb driver is loaded.
  ImxSabreLite    — i.MX6Q SABRE Lite FlexCAN on header J22
                    Appears as can0 on the board itself; classic CAN only.

Usage::

    hw = KvaserLeafLight()
    hw.print_setup()       # prints ip link commands
    cmds = hw.setup_commands()  # returns list of command strings

    bridge = CanBridgeConfig(source="vcan0", dest="can0")
    bridge.print_setup()   # prints cangw or can_bridge command
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class CanHardware:
    """Base class for CAN hardware configuration."""
    interface: str = "can0"
    bitrate: int = 500_000
    listen_only: bool = False

    def setup_commands(self) -> List[str]:
        """Return a list of shell commands to bring up the interface."""
        cmds = [
            f"ip link set {self.interface} type can bitrate {self.bitrate}",
        ]
        if self.listen_only:
            cmds[-1] += " listen-only on"
        cmds.append(f"ip link set {self.interface} up")
        return cmds

    def teardown_commands(self) -> List[str]:
        return [f"ip link set {self.interface} down"]

    def status_command(self) -> str:
        return f"ip -details link show {self.interface}"

    def print_setup(self):
        print(f"# {self.__class__.__name__}: bring up {self.interface} at {self.bitrate} bps")
        for cmd in self.setup_commands():
            print(f"  sudo {cmd}")

    def is_present(self) -> bool:
        """Return True if the interface exists on this machine."""
        import os
        return os.path.isdir(f"/sys/class/net/{self.interface}")

    def link_state(self) -> Optional[str]:
        """Return 'up', 'down', or None if interface not present."""
        import os
        try:
            path = f"/sys/class/net/{self.interface}/operstate"
            if not os.path.exists(path):
                return None
            return open(path).read().strip()
        except OSError:
            return None

    def describe(self) -> dict:
        return {
            "interface": self.interface,
            "bitrate": self.bitrate,
            "listen_only": self.listen_only,
            "present": self.is_present(),
            "state": self.link_state(),
        }


@dataclass
class KvaserLeafLight(CanHardware):
    """Kvaser Leaf Light v2 (USB ID 0bfd:0120) — classic CAN only, single port.

    Kernel driver: kvaser_usb. Loaded automatically on Linux 6.17+ when the
    device is plugged in. Interface appears as can0 (MTU 16 for classic CAN).

    Bitrate limit: up to 1 Mbit/s. CAN FD NOT supported by this hardware.
    """
    interface: str = "can0"
    bitrate: int = 500_000

    USB_VENDOR = "0bfd"
    USB_PRODUCT = "0120"
    DRIVER = "kvaser_usb"
    FD_CAPABLE = False

    def usb_device_path(self) -> Optional[str]:
        """Return /sys path to the USB device if plugged in."""
        import os
        base = "/sys/bus/usb/devices"
        if not os.path.isdir(base):
            return None
        for dev in os.listdir(base):
            id_file = f"{base}/{dev}/idVendor"
            if os.path.exists(id_file):
                try:
                    vendor = open(id_file).read().strip()
                    product = open(f"{base}/{dev}/idProduct").read().strip()
                    if vendor == self.USB_VENDOR and product == self.USB_PRODUCT:
                        return f"{base}/{dev}"
                except OSError:
                    pass
        return None

    def is_plugged_in(self) -> bool:
        return self.usb_device_path() is not None

    def describe(self) -> dict:
        d = super().describe()
        d["hardware"] = "Kvaser Leaf Light v2"
        d["usb_id"] = f"{self.USB_VENDOR}:{self.USB_PRODUCT}"
        d["fd_capable"] = self.FD_CAPABLE
        d["plugged_in"] = self.is_plugged_in()
        return d


@dataclass
class ImxSabreLite(CanHardware):
    """i.MX6Q SABRE Lite FlexCAN on header J22 (CANH pin1, GND pin2, CANL pin3).

    TJA1040 transceiver. The kernel CAN driver (imx_flexcan) creates can0 on the
    board. Cross-compile with armv7l-timesys-linux-gnueabi-gcc 4.6.3.
    """
    interface: str = "can0"
    bitrate: int = 500_000
    BOARD = "i.MX6Q SABRE Lite (MCIMX6Q-SL)"
    CONNECTOR = "J22 pin1=CANH pin2=GND pin3=CANL"
    DRIVER = "imx_flexcan"

    def describe(self) -> dict:
        d = super().describe()
        d["board"] = self.BOARD
        d["connector"] = self.CONNECTOR
        d["driver"] = self.DRIVER
        return d


@dataclass
class CanBridgeConfig:
    """Configuration for a vcan↔can0 bridge.

    Generates cangw (kernel-level, lowest latency) or can_bridge (userspace)
    command strings. cangw is preferred when available (net-tools/can-utils).
    """
    source: str = "vcan0"
    dest: str = "can0"
    bidirectional: bool = True
    filter_id: Optional[int] = None    # only bridge this CAN ID (None = all)
    filter_mask: int = 0x7FF

    def cangw_commands(self) -> List[str]:
        """Return cangw (kernel gateway) commands for the bridge."""
        flt = ""
        if self.filter_id is not None:
            flt = f" -f {self.filter_id}:{self.filter_mask}"
        cmds = [f"cangw -A -s {self.source} -d {self.dest}{flt}"]
        if self.bidirectional:
            cmds.append(f"cangw -A -s {self.dest} -d {self.source}{flt}")
        return cmds

    def cangw_teardown(self) -> List[str]:
        cmds = [f"cangw -D -s {self.source} -d {self.dest}"]
        if self.bidirectional:
            cmds.append(f"cangw -D -s {self.dest} -d {self.source}")
        return cmds

    def print_setup(self):
        print(f"# CAN bridge: {self.source} ↔ {self.dest}")
        for cmd in self.cangw_commands():
            print(f"  sudo {cmd}")

    def describe(self) -> dict:
        return {
            "source": self.source,
            "dest": self.dest,
            "bidirectional": self.bidirectional,
            "filter_id": self.filter_id,
            "filter_mask": self.filter_mask,
            "commands": self.cangw_commands(),
        }
