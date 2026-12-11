"""DoIP (ISO 13400-2) server over TCP: routing activation, alive check, diagnostic messages.

Diagnostic payloads are forwarded to a UDS server on the CAN bus, so a DoIP tester reaches the same
virtual ECU as a CAN tester.
"""
import socket
import struct
import threading

PROTO = 0x02
INV = 0xFD
T_ROUTING_REQ, T_ROUTING_RESP = 0x0005, 0x0006
T_ALIVE_REQ, T_ALIVE_RESP = 0x0007, 0x0008
T_DIAG, T_DIAG_ACK, T_DIAG_NACK, T_DIAG_RESP = 0x8001, 0x8002, 0x8003, 0x8001
RESP_OK = 0x10


def pack(ptype, payload=b""):
    return struct.pack(">BBHI", PROTO, INV, ptype, len(payload)) + payload


def unpack_header(data):
    version, inverse, ptype, length = struct.unpack(">BBHI", data[:8])
    if version != PROTO or inverse != INV:
        raise ValueError("invalid DoIP header")
    return ptype, length


class DoipServer:
    def __init__(self, uds_client_factory, host="127.0.0.1", port=13400, entity_addr=0x1000):
        self.host, self.port, self.entity_addr = host, port, entity_addr
        self.uds_factory = uds_client_factory
        self._uds = None
        self._uds_lock = threading.Lock()
        self._sock = None
        self._running = False
        self.activations = 0

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.listen(4)
        self._sock.settimeout(0.2)
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True, name="doip-accept").start()

    def stop(self):
        self._running = False
        if self._sock:
            self._sock.close()
            self._sock = None

    def _accept_loop(self):
        while self._running:
            try:
                conn, _ = self._sock.accept()
            except (socket.timeout, OSError):
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _recv_exact(self, conn, n):
        buf = b""
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError
            buf += chunk
        return buf

    def _serve(self, conn):
        activated_tester = None
        try:
            while self._running:
                header = self._recv_exact(conn, 8)
                ptype, length = unpack_header(header)
                payload = self._recv_exact(conn, length) if length else b""
                if ptype == T_ROUTING_REQ:
                    tester = struct.unpack(">H", payload[:2])[0]
                    activated_tester = tester
                    self.activations += 1
                    body = struct.pack(">HHB", tester, self.entity_addr, RESP_OK) + b"\x00" * 4
                    conn.sendall(pack(T_ROUTING_RESP, body))
                elif ptype == T_ALIVE_REQ:
                    conn.sendall(pack(T_ALIVE_RESP, struct.pack(">H", self.entity_addr)))
                elif ptype == T_DIAG:
                    if activated_tester is None:
                        conn.sendall(pack(T_DIAG_NACK, struct.pack(">HHB", activated_tester or 0, self.entity_addr, 0x02)))
                        continue
                    src, target = struct.unpack(">HH", payload[:4])
                    uds = payload[4:]
                    conn.sendall(pack(T_DIAG_ACK, struct.pack(">HHB", target, src, 0x00)))
                    response = self._forward(uds)
                    conn.sendall(pack(T_DIAG_RESP, struct.pack(">HH", target, src) + response))
        except (ConnectionError, ValueError, OSError):
            pass
        finally:
            conn.close()

    def _forward(self, uds_payload):
        with self._uds_lock:
            if self._uds is None:
                self._uds = self.uds_factory()
            return self._uds.request(uds_payload)


class DoipClient:
    """Minimal tester: routing activation then diagnostic requests."""

    def __init__(self, host, port, tester_addr=0x0E80, target_addr=0x1000, timeout=3.0):
        self.target = target_addr
        self.tester = tester_addr
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.sendall(pack(T_ROUTING_REQ, struct.pack(">HB", tester_addr, 0) + b"\x00" * 4))
        ptype, body = self._read()
        if ptype != T_ROUTING_RESP or body[4] != RESP_OK:
            raise ConnectionError("routing activation refused")

    def _read(self):
        header = self._recv(8)
        ptype, length = unpack_header(header)
        return ptype, self._recv(length) if length else b""

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
        return buf

    def diagnostic(self, uds_payload: bytes):
        self.sock.sendall(pack(T_DIAG, struct.pack(">HH", self.tester, self.target) + uds_payload))
        while True:
            ptype, body = self._read()
            if ptype == T_DIAG_ACK:
                continue
            if ptype == T_DIAG_NACK:
                raise ConnectionError(f"diagnostic message NACK code 0x{body[4]:02X}")
            if ptype == T_DIAG_RESP:
                return body[4:]

    def close(self):
        self.sock.close()


VEHICLE_ID_REQUEST, VEHICLE_ID_RESPONSE = 0x0001, 0x0004


class DoipDiscovery:
    """UDP vehicle identification (ISO 13400-2): answers VIN, logical address, EID and GID requests."""

    def __init__(self, vin, logical_address, eid=b"\x00\x00\x00\x00\x00\x01", gid=b"\x00\x00\x00\x00\x00\x02",
                 host="127.0.0.1", port=13400):
        if len(vin) != 17:
            raise ValueError("VIN must be 17 characters")
        self.vin = vin.encode("ascii")
        self.logical_address = logical_address
        self.eid, self.gid = eid, gid
        self.host, self.port = host, port
        self._sock = None
        self._running = False
        self.answered = 0

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.settimeout(0.2)
        self._running = True
        threading.Thread(target=self._loop, daemon=True, name="doip-discovery").start()

    def stop(self):
        self._running = False
        if self._sock:
            self._sock.close()
            self._sock = None

    def _loop(self):
        while self._running:
            try:
                data, addr = self._sock.recvfrom(1024)
            except (socket.timeout, OSError):
                continue
            try:
                ptype, length = unpack_header(data[:8])
            except ValueError:
                continue
            if ptype != VEHICLE_ID_REQUEST:
                continue
            body = self.vin + struct.pack(">H", self.logical_address) + self.eid + self.gid + b"\x00"
            self._sock.sendto(pack(VEHICLE_ID_RESPONSE, body), addr)
            self.answered += 1


def discover(port=13400, host="127.0.0.1", timeout=1.0):
    """Broadcast-style request to one host (unicast here). Returns the vehicle identification dict or None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(pack(VEHICLE_ID_REQUEST), (host, port))
        data, _ = s.recvfrom(1024)
    except socket.timeout:
        return None
    finally:
        s.close()
    ptype, length = unpack_header(data[:8])
    if ptype != VEHICLE_ID_RESPONSE:
        return None
    body = data[8:8 + length]
    return {"vin": body[:17].decode("ascii", errors="replace"),
            "logical_address": f"0x{struct.unpack('>H', body[17:19])[0]:04X}",
            "eid": body[19:25].hex(), "gid": body[25:31].hex()}
