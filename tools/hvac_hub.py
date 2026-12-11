"""Single source of truth for the climate signals shared by the HIL/SIL panel, the head unit
and the instrument cluster (CANoe-style: one signal, many writers/readers, always in sync).

  panel  --POST /-->  hub  --SOME/IP notifications (multicast + unicast sinks)-->  head unit(s)
  head unit --SOME/IP :30504--> hub  --on_change--> CAN 0x24E (cluster) ; panel polls GET /

Without this, the panel wrote CAN 0x24E and the head unit independently re-asserted its own
stale state over SOME/IP every 5 s (the cluster merges SOME/IP over CAN), so each side
overwrote the other and nothing was shared.

SOME/IP: service 0x0007, NOTIFICATION; events TEMP 0x8010, AC 0x8011, FAN 0x8012 (1 byte).
"""
import socket
import struct
import threading
import time

SVC, EV_TEMP, EV_AC, EV_FAN = 0x0007, 0x8010, 0x8011, 0x8012
# Cruise-control HMI on the same service: the head unit sends EV_CC_CMD (one command per button press,
# values = CC_HMI_Command); the hub answers with EV_CC_STATE (0 off, 1 active) and EV_CC_SPD (set speed).
EV_CC_CMD, EV_CC_SPD, EV_CC_STATE = 0x8013, 0x8014, 0x8015
# A head unit that has just started sends EV_SYNC; the hub answers by publishing its full state, because it
# otherwise publishes only on change and a freshly booted display would stay blank.
EV_SYNC = 0x8000
CC_SET, CC_RESUME, CC_CANCEL, CC_ACCEL, CC_DECEL = 1, 2, 3, 4, 5
CC_MIN, CC_MAX, CC_STEP = 30, 200, 5
TEMP_RANGE, FAN_MAX = (16, 30), 5


def build_event(event: int, value: int, session: int = 1) -> bytes:
    """Same bytes the ClimateHU app sends (16-byte header + 1 payload byte)."""
    return struct.pack(">HHIHHBBBBB", SVC, event, 9, 0x0001, session & 0xFFFF, 1, 1, 0x02, 0x00, value & 0xFF)


class HvacHub:
    def __init__(self, on_change=None, group="239.0.0.1", port=30504, bind="0.0.0.0",
                 iface_ip=None, sinks=(), on_cc=None):
        self.state = {"temp": 22, "ac": 0, "fan": 0}
        self.ambient = 26
        self.rev = 0
        self.source = "init"
        self.changed_at = time.time()
        self.on_change = on_change
        self.on_cc = on_cc                   # called with (cmd, snapshot) after a head-unit CC command
        self.cc = {"state": 0, "set": 0}
        self.vehicle_kmh = 0.0               # last speed the panel reported (SET captures it)
        self.group, self.port, self.sinks = group, port, list(sinks)
        self._lock = threading.Lock()
        self._last_cmd_key, self._last_cmd_at = None, 0.0
        self._last_from = {}                 # (src ip, event) -> last value that device sent
        self._session = 1
        self._stop = False
        self.rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.rx.bind((bind, port))
        if group and iface_ip:
            try:
                mreq = socket.inet_aton(group) + socket.inet_aton(iface_ip)
                self.rx.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            except OSError:
                pass   # no multicast route: unicast sinks/sources still work
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if iface_ip:
            self.tx.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface_ip))
        self.tx.bind(("0.0.0.0", 0))
        self.tx_port = self.tx.getsockname()[1]

    # ---- state changes ---------------------------------------------------------------
    def _update(self, temp=None, ac=None, fan=None, source="panel"):
        """Apply values; returns True if anything changed."""
        with self._lock:
            new = dict(self.state)
            if temp is not None:
                new["temp"] = max(TEMP_RANGE[0], min(TEMP_RANGE[1], int(round(temp))))
            if ac is not None:
                new["ac"] = 1 if ac else 0
            if fan is not None:
                new["fan"] = max(0, min(FAN_MAX, int(fan)))
            if new == self.state:
                return False
            self.state, self.rev, self.source, self.changed_at = new, self.rev + 1, source, time.time()
            return True

    def set_from_panel(self, temp=None, ac=None, fan=None, ambient=None) -> bool:
        if ambient is not None:
            self.ambient = int(ambient)
        changed = self._update(temp, ac, fan, "panel")
        if changed:
            self.publish()
        return changed

    def cc_command(self, cmd: int) -> bool:
        """Cruise-control rules for the HMI commands; returns True if state changed."""
        with self._lock:
            st, spd, v = self.cc["state"], self.cc["set"], self.vehicle_kmh
            if cmd == CC_SET and CC_MIN <= v <= CC_MAX:
                st, spd = 1, int(round(v))
            elif cmd == CC_RESUME and spd >= CC_MIN:
                st = 1
            elif cmd == CC_CANCEL:
                st = 0
            elif cmd == CC_ACCEL and st == 1:
                spd = min(CC_MAX, spd + CC_STEP)
            elif cmd == CC_DECEL and st == 1:
                spd = max(CC_MIN, spd - CC_STEP)
            changed = (st, spd) != (self.cc["state"], self.cc["set"])
            self.cc = {"state": st, "set": spd}
            return changed

    def apply_packet(self, data: bytes, src_port: int = None, src_ip: str = None) -> bool:
        if src_port is not None and src_port == self.tx_port:
            return False                                   # our own multicast echo
        if len(data) < 17 or data[14] != 0x02 or struct.unpack(">H", data[0:2])[0] != SVC:
            return False
        ev, v = struct.unpack(">H", data[2:4])[0], data[16]
        if ev == EV_SYNC:
            self.publish()
            return False
        if ev == EV_CC_CMD:                                # a button press: never a keepalive
            # The head unit sends each event to the multicast group AND the unicast sink, so one press can
            # arrive twice, possibly from different source ports (the emulator's NAT does this). A command is
            # not idempotent (ACCEL twice = +10), so drop a copy with the same session id and command that
            # arrives within a moment of the first.
            key = (struct.unpack(">H", data[10:12])[0], v)
            now = time.time()
            if key == self._last_cmd_key and now - self._last_cmd_at < 0.5:
                return False
            self._last_cmd_key, self._last_cmd_at = key, now
            if 1 <= v <= 5:
                changed = self.cc_command(v)
                if changed:
                    self.publish()
                if self.on_cc:
                    self.on_cc(v, self.snapshot())         # the command itself goes onto CAN even if refused
                return changed
            return False
        kw = {EV_TEMP: {"temp": v} if v else None, EV_AC: {"ac": v & 1}, EV_FAN: {"fan": v & 0x07}}.get(ev)
        if not kw:
            return False
        if src_ip is not None:
            # A head unit re-sends its state every 5 s. A repeat of what that device last said is a
            # keepalive, not a user action, and must not overwrite a newer panel value.
            if self._last_from.get((src_ip, ev)) == v:
                return False
            self._last_from[(src_ip, ev)] = v
        changed = self._update(source="head-unit", **kw)
        if changed:
            self.publish()                                 # fan out to the other displays
            if self.on_change:
                self.on_change(self.snapshot())
        return changed

    # ---- I/O -------------------------------------------------------------------------------
    def publish(self):
        """Send the full state to the multicast group and every unicast sink."""
        s = self.snapshot()
        pkts = []
        for ev, v in ((EV_TEMP, s["temp"]), (EV_AC, s["ac"]), (EV_FAN, s["fan"]),
                      (EV_CC_STATE, s["cc_state"]), (EV_CC_SPD, s["cc_set"])):
            self._session += 1
            pkts.append(build_event(ev, v, self._session))
        targets = ([(self.group, self.port)] if self.group else []) + self.sinks
        for t in targets:
            for p in pkts:
                try:
                    self.tx.sendto(p, t)
                except OSError:
                    pass

    def snapshot(self) -> dict:
        with self._lock:
            return {**self.state, "ambient": self.ambient, "rev": self.rev, "source": self.source,
                    "cc_state": self.cc["state"], "cc_set": self.cc["set"],
                    "age_s": round(time.time() - self.changed_at, 2)}

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        self.rx.settimeout(0.5)
        while not self._stop:
            try:
                data, addr = self.rx.recvfrom(256)
            except socket.timeout:
                continue
            except OSError:
                return
            self.apply_packet(data, addr[1], addr[0])

    def close(self):
        self._stop = True
        self.rx.close()
        self.tx.close()
