"""DoIP write bridge: openSDV panel sysvars → QNX ADAS ECU via UDS over DoIP.

Polls openSDV sysvars (TargetSpeed, CCActive, NavSpeedLimit) every 200ms and
writes changed values into the QNX ADAS ECU using UDS 0x2E WriteDataByIdentifier
over the DoIP ISO 13400-2 TCP transport.

DoIP session lifecycle (per UDS ISO 14229-1):
  1. Routing activation (0x0005)
  2. 0x10 03 — ExtendedDiagnosticSession
  3. 0x27 01 — RequestSeed  → 0x27 02 SendKey (key = seed XOR 0xA5A5A5A5)
  4. 0x2E — WriteDataByIdentifier for each changed DID

DID map (from qnx_cruise_ecu.c):
  0x0102 — cc_target_kph  (uint16 BE, 2 data bytes, max 200)
  0x0110 — nav fields     (nav_mode[1] + speed_limit[1] + eta_s[2])

Usage:
    python3 doip_write_bridge.py \\
        --server http://127.0.0.1:9100 --token TOKEN \\
        [--doip 127.0.0.1:13401]  [--interval 0.2]
"""
import argparse, socket, struct, time, urllib.request, json, sys

# ---------------------------------------------------------------------------
# DoIP helpers (ISO 13400-2)
# ---------------------------------------------------------------------------
DOIP_VER         = 0x02
DOIP_INV_VER     = 0xFD
DOIP_PT_ROUTING_REQ  = 0x0005
DOIP_PT_ROUTING_RESP = 0x0006
DOIP_PT_DIAG_MSG     = 0x8001
DOIP_PT_DIAG_ACK     = 0x8002

SRC_ADDR = 0x0E00  # tester logical address
TGT_ADDR = 0x0001  # ADAS ECU logical address


def doip_frame(payload_type: int, data: bytes) -> bytes:
    return struct.pack('>BBHI', DOIP_VER, DOIP_INV_VER,
                       payload_type, len(data)) + data


def diag_req(uds_payload: bytes) -> bytes:
    return doip_frame(DOIP_PT_DIAG_MSG,
                      struct.pack('>HH', SRC_ADDR, TGT_ADDR) + uds_payload)


def recv_doip(sock: socket.socket, timeout: float = 2.0) -> tuple[int, bytes]:
    """Read one DoIP frame; return (payload_type, payload_bytes)."""
    sock.settimeout(timeout)
    hdr = b''
    while len(hdr) < 8:
        chunk = sock.recv(8 - len(hdr))
        if not chunk:
            raise ConnectionError("DoIP socket closed")
        hdr += chunk
    _ver, _inv, pt, length = struct.unpack('>BBHI', hdr)
    payload = b''
    while len(payload) < length:
        chunk = sock.recv(length - len(payload))
        if not chunk:
            raise ConnectionError("DoIP socket closed mid-payload")
        payload += chunk
    return pt, payload


def doip_connect(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    # Routing activation
    activation = struct.pack('>HHB', SRC_ADDR, 0x0000, 0x00) + b'\x00' * 4
    sock.sendall(doip_frame(DOIP_PT_ROUTING_REQ, activation))
    pt, _ = recv_doip(sock)
    if pt != DOIP_PT_ROUTING_RESP:
        raise RuntimeError(f"Unexpected routing response type 0x{pt:04X}")
    return sock


def uds_request(sock: socket.socket, uds: bytes, timeout: float = 2.0) -> bytes:
    """Send UDS request, wait for positive/negative response."""
    sock.sendall(diag_req(uds))
    while True:
        pt, payload = recv_doip(sock, timeout)
        if pt == DOIP_PT_DIAG_ACK:
            continue
        if pt == DOIP_PT_DIAG_MSG:
            # payload: src(2) + tgt(2) + UDS response
            return payload[4:]
        raise RuntimeError(f"Unexpected DoIP payload type 0x{pt:04X}")


def security_unlock(sock: socket.socket) -> None:
    # Extended session
    resp = uds_request(sock, bytes([0x10, 0x03]))
    if resp[0] != 0x50:
        raise RuntimeError(f"ExtendedSession failed: {resp.hex()}")
    # Request seed
    resp = uds_request(sock, bytes([0x27, 0x01]))
    if resp[0] != 0x67:
        raise RuntimeError(f"RequestSeed failed: {resp.hex()}")
    seed = struct.unpack('>I', resp[2:6])[0]
    key  = seed ^ 0xA5A5A5A5
    # Send key
    resp = uds_request(sock, bytes([0x27, 0x02]) + struct.pack('>I', key))
    if resp[0] != 0x67:
        raise RuntimeError(f"SendKey failed: {resp.hex()}")


def write_did(sock: socket.socket, did: int, data: bytes) -> bool:
    req  = bytes([0x2E]) + struct.pack('>H', did) + data
    resp = uds_request(sock, req)
    return resp[0] == 0x6E


# ---------------------------------------------------------------------------
# openSDV sysvar polling
# ---------------------------------------------------------------------------
def get_sysvars(server: str, token: str) -> dict:
    req = urllib.request.Request(
        f"{server}/api/v1/sysvars",
        headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(req, timeout=2) as r:
        data = json.load(r)
    sv = data.get("sysvars", {})

    def v(name, default=0):
        return sv[name]["value"] if name in sv else default

    return {
        "target_kph":      int(float(v("TargetSpeed", 0))),
        "nav_speed_limit": int(float(v("NavSpeedLimit", 0))),
    }


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server",   default="http://127.0.0.1:9100")
    ap.add_argument("--token",    required=True)
    ap.add_argument("--doip",     default="127.0.0.1:13401",
                    help="host:port for DoIP TCP endpoint")
    ap.add_argument("--interval", type=float, default=0.2)
    args = ap.parse_args()

    doip_host, doip_port = args.doip.rsplit(":", 1)
    doip_port = int(doip_port)

    print(f"Connecting to DoIP {doip_host}:{doip_port} ...")
    sock = doip_connect(doip_host, doip_port)
    print("Routing activated. Unlocking security ...")
    security_unlock(sock)
    print("Security unlocked. Bridging sysvars → DoIP UDS (Ctrl-C to stop)\n")

    last = {}
    while True:
        try:
            sv = get_sysvars(args.server, args.token)

            if sv.get("target_kph") != last.get("target_kph"):
                val = max(0, min(200, sv["target_kph"]))
                ok  = write_did(sock, 0x0102, struct.pack('>H', val))
                print(f"DID 0x0102 TargetSpeed={val} → {'OK' if ok else 'FAIL'}")

            if sv.get("nav_speed_limit") != last.get("nav_speed_limit"):
                lim = max(0, min(255, sv["nav_speed_limit"]))
                ok  = write_did(sock, 0x0110,
                                bytes([0x01, lim]) + struct.pack('>H', 0))
                print(f"DID 0x0110 NavSpeedLimit={lim} → {'OK' if ok else 'FAIL'}")

            last = sv.copy()

        except KeyboardInterrupt:
            break
        except (BrokenPipeError, ConnectionError) as e:
            print(f"\nDoIP disconnected ({e}), reconnecting …", file=sys.stderr)
            try:
                sock.close()
            except Exception:
                pass
            time.sleep(1)
            sock = doip_connect(doip_host, doip_port)
            security_unlock(sock)
            last = {}
        except Exception as e:
            print(f"\nError: {e}", file=sys.stderr)

        time.sleep(args.interval)

    sock.close()
    print("Done.")


if __name__ == "__main__":
    main()
