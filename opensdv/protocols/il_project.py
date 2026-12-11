"""IL-aware project configuration model: nodes ↔ channels ↔ databases ↔ CAPL ↔ panels.

A project is a JSON document (the opensdv-project format extended with IL and panel sections).
This module handles the IL-specific additions: IL node configs and panel definitions.

Usage::

    cfg = ILProjectConfig.from_dict(json.loads(path.read_text()))
    il_node = cfg.build_il_node("vcan0")
    panel = cfg.build_panel("Main")
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from opensdv.protocols.il import (
    CYCLIC, ON_WRITE, ON_CHANGE, MIXED,
    ILMessage, ILSignal, ILNode,
)
from opensdv.panels.widgets import Panel


@dataclass
class ILChannelConfig:
    """IL configuration for one CAN channel."""
    channel: str
    tick_ms: float = 1.0
    tx_messages: Dict[str, dict] = field(default_factory=dict)
    rx_message_names: List[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "channel": self.channel,
            "tick_ms": self.tick_ms,
            "tx_messages": self.tx_messages,
            "rx_message_names": self.rx_message_names,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(
            channel=d["channel"],
            tick_ms=float(d.get("tick_ms", 1.0)),
            tx_messages=d.get("tx_messages", {}),
            rx_message_names=d.get("rx_message_names", []),
        )


@dataclass
class ILProjectConfig:
    """Extended project config with IL channels and panel definitions."""
    name: str
    channels: List[ILChannelConfig] = field(default_factory=list)
    panels: List[dict] = field(default_factory=list)   # raw Panel dicts

    def build_il_node(self, channel: str, dbc_messages=None,
                      encode_fn=None, send_fn=None) -> Optional[ILNode]:
        """Build an ILNode for the given channel using the project's IL config."""
        cfg = next((c for c in self.channels if c.channel == channel), None)
        if cfg is None:
            return None
        messages = {}
        for msg_name, msg_cfg in cfg.tx_messages.items():
            mode = msg_cfg.get("mode", CYCLIC)
            signals = {}
            dbc_msg = (dbc_messages or {}).get(msg_name)
            if dbc_msg is not None:
                for sig in dbc_msg.signals.values():
                    init = float(msg_cfg.get("init_values", {}).get(sig.name, getattr(sig, "initial", 0) or 0))
                    sna = msg_cfg.get("sna_values", {}).get(sig.name)
                    signals[sig.name] = ILSignal(
                        name=sig.name, init_value=init,
                        sna_value=float(sna) if sna is not None else None,
                    )
                dlc = dbc_msg.dlc
                can_id = dbc_msg.id
            else:
                dlc = int(msg_cfg.get("dlc", 8))
                can_id = int(msg_cfg.get("can_id", 0))
            messages[msg_name] = ILMessage(
                name=msg_name,
                can_id=can_id,
                dlc=dlc,
                period_ms=float(msg_cfg.get("period_ms", 100.0)),
                mode=mode,
                fast_cycles=int(msg_cfg.get("fast_cycles", 3)),
                fast_period_ms=float(msg_cfg.get("fast_period_ms", 10.0)),
                tx_timeout_ms=msg_cfg.get("tx_timeout_ms"),
                rx_timeout_ms=msg_cfg.get("rx_timeout_ms"),
                signals=signals,
            )
        return ILNode(channel, messages, encode_fn=encode_fn,
                      send_fn=send_fn, tick_ms=cfg.tick_ms)

    def build_panel(self, name: str) -> Optional[Panel]:
        """Build a Panel from the project's panel definitions."""
        for pd in self.panels:
            if pd.get("name") == name:
                return Panel.from_dict(pd)
        return None

    def panel_names(self) -> List[str]:
        return [pd.get("name", "") for pd in self.panels]

    def to_dict(self):
        return {
            "format": "opensdv-il-project",
            "version": 1,
            "name": self.name,
            "channels": [c.to_dict() for c in self.channels],
            "panels": self.panels,
        }

    @classmethod
    def from_dict(cls, d):
        channels = [ILChannelConfig.from_dict(c) for c in d.get("channels", [])]
        return cls(name=d.get("name", ""), channels=channels, panels=d.get("panels", []))

    def save(self, path):
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
