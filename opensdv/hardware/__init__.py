"""openSDV hardware support: real CAN adapters and physical nodes.

Supported hardware:
  - Kvaser Leaf Light v2 (0bfd:0120): classic CAN only, single port, SocketCAN as can0
  - i.MX6Q SABRE Lite: FlexCAN on header J22 (CANH/CANL), appears as can0 on the board
"""
from opensdv.hardware.can_config import CanHardware, KvaserLeafLight, ImxSabreLite

__all__ = ["CanHardware", "KvaserLeafLight", "ImxSabreLite"]
