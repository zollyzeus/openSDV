"""SOME/IP (AUTOSAR PRS_SOMEIP) over UDP: request/response RPC, service-discovery, and event
notification (EventGroup Subscribe / SubscribeAck / Notification).

Discovery supports both unicast (loopback) and multicast (SOME/IP-SD group).
Event notification: clients subscribe to an EventGroup; the server pushes a
SOME/IP notification message to every active subscriber on each ``publish_event`` call.
"""
import socket
import struct
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

PROTO_VER, IFACE_VER = 0x01, 0x01
MT_REQUEST, MT_RESPONSE, MT_ERROR, MT_NOTIFICATION = 0x00, 0x80, 0x81, 0x02
RC_OK, RC_UNKNOWN_METHOD = 0x00, 0x03
SD_SERVICE, SD_METHOD = 0xFFFF, 0x8100
SD_OFFER = 0x01

# SOME/IP-SD entry types
SD_SUBSCRIBE    = 0x06
SD_SUBSCRIBE_ACK = 0x07


def header(service, method, payload, client=0x0001, session=0x0001, mtype=MT_REQUEST, rc=RC_OK):
    return struct.pack(">HHIHHBBBB", service, method, 8 + len(payload), client, session,
                       PROTO_VER, IFACE_VER, mtype, rc) + payload


def parse(data):
    service, method, length, client, session, pv, iv, mtype, rc = struct.unpack(">HHIHHBBBB", data[:16])
    return {"service": service, "method": method, "client": client, "session": session,
            "type": mtype, "return_code": rc, "payload": data[16:16 + length - 8]}


SD_MULTICAST_GROUP = "224.224.224.245"  # IANA-assigned SOME/IP-SD group
SD_PORT = 30490


class SomeIpService:
    """Server-side service: handlers keyed by method id, bound to a UDP port.

    Discovery: with multicast=True (the SOME/IP-SD default) offers go to the SD group on loopback; with
    multicast=False they are unicast to sd_port (for hosts where multicast is not routed)."""

    def __init__(self, service_id, instance_id=1, host="127.0.0.1", port=0, sd_port=None, multicast=False):
        self.service_id, self.instance_id = service_id, instance_id
        self.multicast = multicast
        self.host = host
        self.handlers = {0x0001: lambda p: bytes((b + 1) & 0xFF for b in p)}  # method 1: echo+1
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self._sock.settimeout(0.2)
        self.port = self._sock.getsockname()[1]
        self.sd_port = sd_port
        if multicast:
            self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(host))
            self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        self._running = False

    def start(self):
        self._running = True
        threading.Thread(target=self._loop, daemon=True, name="someip-service").start()
        if self.sd_port or self.multicast:  # cyclic offers, as SOME/IP-SD does, for late listeners
            threading.Thread(target=self._offer_loop, daemon=True, name="someip-sd").start()

    def _offer_loop(self):
        while self._running:
            try:
                self.offer(SD_PORT if self.multicast else self.sd_port)
            except OSError:
                break
            time.sleep(0.5)

    def stop(self):
        self._running = False
        self._sock.close()

    def offer(self, sd_port):
        """Send a SOME/IP-SD OfferService entry to a discovery listener."""
        # OfferService entry (16 bytes): type, index1, index2, #options, service, instance, major, minor(4), ttl(3)
        entry = (bytes([SD_OFFER, 0, 0, 0]) + struct.pack(">HH", self.service_id, self.instance_id)
                 + bytes([1]) + struct.pack(">I", 0) + (3600).to_bytes(3, "big"))
        sd = struct.pack(">BBBB", 0x80, 0, 0, 0) + struct.pack(">I", len(entry)) + entry + struct.pack(">I", 0)
        target = (SD_MULTICAST_GROUP, sd_port) if self.multicast else (self.host, sd_port)
        self._sock.sendto(header(SD_SERVICE, SD_METHOD, sd, mtype=MT_REQUEST), target)

    def _loop(self):
        while self._running:
            try:
                data, addr = self._sock.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            msg = parse(data)
            if msg["service"] != self.service_id:
                continue
            handler = self.handlers.get(msg["method"])
            if handler is None:
                reply = header(msg["service"], msg["method"], b"", msg["client"], msg["session"], MT_ERROR,
                               RC_UNKNOWN_METHOD)
            else:
                reply = header(msg["service"], msg["method"], handler(msg["payload"]), msg["client"],
                               msg["session"], MT_RESPONSE)
            self._sock.sendto(reply, addr)


class SomeIpClient:
    def __init__(self, host="127.0.0.1", timeout=2.0):
        self.host = host
        self.timeout = timeout
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)
        self.session = 0

    def call(self, service_id, method_id, payload: bytes, port):
        self.session = (self.session % 0xFFFF) + 1
        self.sock.sendto(header(service_id, method_id, payload, session=self.session), (self.host, port))
        data, _ = self.sock.recvfrom(4096)
        msg = parse(data)
        if msg["type"] == MT_ERROR:
            raise RuntimeError(f"SOME/IP error return code 0x{msg['return_code']:02X}")
        return msg["payload"]

    def find_offers(self, listen_port, wait=2.0, multicast=False):
        """Listen for SD offers for `wait` seconds; returns [{service, instance}]. With multicast=True the
        listener joins the SD group on loopback instead of waiting for unicast offers."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("" if multicast else self.host, listen_port))
        if multicast:
            mreq = struct.pack("4s4s", socket.inet_aton(SD_MULTICAST_GROUP), socket.inet_aton(self.host))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        found, end = {}, time.time() + wait
        try:
            while time.time() < end:
                s.settimeout(max(0.05, end - time.time()))
                try:
                    data, _ = s.recvfrom(4096)
                except socket.timeout:
                    break
                msg = parse(data)
                if msg["service"] != SD_SERVICE:
                    continue
                entry = msg["payload"][8:24]
                if entry and entry[0] == SD_OFFER:
                    service, instance = struct.unpack(">HH", entry[4:8])
                    found[(service, instance)] = {"service": service, "instance": instance}
        finally:
            s.close()
        return list(found.values())

    def close(self):
        self.sock.close()


# ---------------------------------------------------------------------------
# Event notification (EventGroup Subscribe / SubscribeAck / Notification)
# ---------------------------------------------------------------------------

class SomeIpEventGroup:
    """Server-side event group: maintains a subscriber list and pushes notifications.

    Parameters
    ----------
    service_id : int
    eventgroup_id : int
    event_id : int
        The SOME/IP method ID used for notification messages (usually ≥ 0x8000).
    """

    def __init__(self, service_id: int, eventgroup_id: int, event_id: int,
                 host: str = "127.0.0.1", port: int = 0):
        self.service_id = service_id
        self.eventgroup_id = eventgroup_id
        self.event_id = event_id
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self.port = self._sock.getsockname()[1]
        self._subscribers: List[Tuple[str, int]] = []
        self._lock = threading.Lock()
        self._session = 0
        self._running = False

    def start(self):
        """Start a thread that listens for Subscribe SD entries."""
        self._running = True
        threading.Thread(target=self._sd_listener, daemon=True,
                         name="someip-eg-sd").start()

    def stop(self):
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass

    def _sd_listener(self):
        """Listen for SOME/IP-SD Subscribe entries addressed to this EventGroup."""
        while self._running:
            try:
                self._sock.settimeout(0.2)
                data, addr = self._sock.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            msg = parse(data)
            if msg["service"] != SD_SERVICE:
                continue
            # Parse SD entries looking for Subscribe to our EventGroup
            payload = msg["payload"]
            if len(payload) < 8:
                continue
            entries_len = struct.unpack(">I", payload[:4])[0]
            entries_raw = payload[4:4 + entries_len]
            i = 0
            while i + 16 <= len(entries_raw):
                entry_type = entries_raw[i]
                if entry_type == SD_SUBSCRIBE:
                    svc, inst = struct.unpack(">HH", entries_raw[i + 4:i + 8])
                    eg = struct.unpack(">H", entries_raw[i + 14:i + 16])[0]
                    if svc == self.service_id and eg == self.eventgroup_id:
                        subscriber = (addr[0], addr[1])
                        with self._lock:
                            if subscriber not in self._subscribers:
                                self._subscribers.append(subscriber)
                        # Send SubscribeAck
                        self._send_subscribe_ack(addr)
                i += 16

    def _send_subscribe_ack(self, addr: Tuple[str, int]):
        """Send a SOME/IP-SD SubscribeEventGroupAck back to the subscriber."""
        entry = (bytes([SD_SUBSCRIBE_ACK, 0, 0, 0])
                 + struct.pack(">HH", self.service_id, 0x0001)
                 + bytes([1]) + struct.pack(">I", 0)
                 + (3600).to_bytes(3, "big")
                 + struct.pack(">H", self.eventgroup_id))
        sd = (struct.pack(">BBBB", 0x80, 0, 0, 0)
              + struct.pack(">I", len(entry)) + entry
              + struct.pack(">I", 0))
        try:
            self._sock.sendto(header(SD_SERVICE, SD_METHOD, sd, mtype=MT_REQUEST), addr)
        except OSError:
            pass

    def subscribe(self, host: str, port: int):
        """Programmatically add a subscriber (bypasses SD handshake)."""
        with self._lock:
            if (host, port) not in self._subscribers:
                self._subscribers.append((host, port))

    def unsubscribe(self, host: str, port: int):
        """Remove a subscriber."""
        with self._lock:
            self._subscribers = [(h, p) for h, p in self._subscribers
                                 if not (h == host and p == port)]

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish_event(self, payload: bytes):
        """Push a notification to all current subscribers."""
        self._session = (self._session % 0xFFFF) + 1
        msg = header(self.service_id, self.event_id, payload,
                     session=self._session, mtype=MT_NOTIFICATION)
        with self._lock:
            targets = list(self._subscribers)
        dead = []
        for addr in targets:
            try:
                self._sock.sendto(msg, addr)
            except OSError:
                dead.append(addr)
        if dead:
            with self._lock:
                self._subscribers = [a for a in self._subscribers if a not in dead]


class SomeIpEventSubscriber:
    """Client-side event subscription: sends a SOME/IP-SD Subscribe and receives notifications.

    Usage::

        sub = SomeIpEventSubscriber(service_id=0x0101, eventgroup_id=0x0001,
                                    event_id=0x8001)
        sub.start(server_host="127.0.0.1", server_sd_port=30491)
        # sub.events is a list of received payloads
        sub.stop()
    """

    def __init__(self, service_id: int, eventgroup_id: int, event_id: int,
                 host: str = "127.0.0.1", port: int = 0,
                 on_event: Optional[Callable] = None):
        self.service_id = service_id
        self.eventgroup_id = eventgroup_id
        self.event_id = event_id
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self.port = self._sock.getsockname()[1]
        self.host = host
        self._on_event = on_event
        self.events: list = []
        self._running = False
        self._lock = threading.Lock()

    def start(self, server_host: str = "127.0.0.1", server_sd_port: int = SD_PORT):
        """Start the subscription and listener thread."""
        self._running = True
        threading.Thread(target=self._listen, daemon=True,
                         name="someip-subscriber").start()
        self._send_subscribe(server_host, server_sd_port)

    def stop(self):
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass

    def _send_subscribe(self, server_host: str, server_sd_port: int):
        """Send a SOME/IP-SD SubscribeEventGroup entry."""
        entry = (bytes([SD_SUBSCRIBE, 0, 0, 0])
                 + struct.pack(">HH", self.service_id, 0x0001)
                 + bytes([1]) + struct.pack(">I", 0)
                 + (3600).to_bytes(3, "big")
                 + struct.pack(">H", self.eventgroup_id))
        sd = (struct.pack(">BBBB", 0x80, 0, 0, 0)
              + struct.pack(">I", len(entry)) + entry
              + struct.pack(">I", 0))
        try:
            self._sock.sendto(
                header(SD_SERVICE, SD_METHOD, sd, mtype=MT_REQUEST),
                (server_host, server_sd_port),
            )
        except OSError:
            pass

    def _listen(self):
        while self._running:
            try:
                self._sock.settimeout(0.2)
                data, _ = self._sock.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            msg = parse(data)
            if msg["service"] == self.service_id and msg["method"] == self.event_id:
                with self._lock:
                    self.events.append(msg["payload"])
                if self._on_event:
                    self._on_event(msg["payload"])

    def wait_for_event(self, timeout: float = 2.0) -> Optional[bytes]:
        """Block until an event arrives or timeout, returning the payload."""
        end = time.time() + timeout
        while time.time() < end:
            with self._lock:
                if self.events:
                    return self.events[-1]
            time.sleep(0.01)
        return None
