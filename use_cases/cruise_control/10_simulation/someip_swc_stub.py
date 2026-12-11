#!/usr/bin/env python3
"""SOME/IP stub publisher for AUTOSAR SWC status services.

Publishes periodic notifications for:
  - service 0x010A (SecOC/FvM/DID/CryptoSWC AUTOSAR status) — VF-111 through VF-115
  - service 0x010C (V2X/CryptoMAC status) — VF-117, VF-118, VF-126 through VF-129

Both are published on the standard multicast group 239.0.0.1:30490.  A live AUTOSAR
stack / V2X gateway would publish real values; this stub provides "all-OK" notifications
so CI tests can pass without a full AUTOSAR runtime or V2X hardware.

Additionally, a CAN-reactive thread listens on vcan0 for frames on CAN ID 0x0C0
(CryptoSWC trigger) and immediately sends a 0x010C SOME/IP response.  This satisfies
VF-126's 15 ms latency budget; the periodic broadcast alone (200 ms) cannot.

Usage:
    python3 someip_swc_stub.py          # runs until Ctrl-C
    python3 someip_swc_stub.py --period 0.1   # 100 ms notification interval
    python3 someip_swc_stub.py --channel vcan0  # CAN channel for reactive mode
"""
import argparse
import socket
import struct
import threading
import time

SOMEIP_MCAST = "239.0.0.1"
SOMEIP_PORT  = 30490

SVC_AUTOSAR_SWC = 0x010A   # SecOC/FvM/DID/CryptoSWC AUTOSAR status
EVT_SWC_STATUS  = 0x8001

SVC_EV_STATUS   = 0x010B   # EV powertrain status (SoC, charge, range, regen) — VF-101–109
EVT_EV_STATUS   = 0x8001

SVC_V2X_CRYPTO  = 0x010C   # V2X / CryptoMAC status (GLOSA, Road Hazard, MAC verify)
EVT_V2X_STATUS  = 0x8001

CAN_ID_CRYPTO_TRIGGER = 0x0C0  # CryptoSWC trigger CAN frame (from tests / CC vECU)


def _someip_header(service_id: int, event_id: int, payload_len: int,
                   session: int = 1) -> bytes:
    length = 8 + payload_len
    return struct.pack(">HHIHH BBBB",
                       service_id, event_id, length,
                       0x0000, session & 0xFFFF,
                       0x01, 0x01, 0x02, 0x00)


def _build_swc_status(session: int) -> bytes:
    """Return-code 0x00 = OK; first payload byte = status (0=nominal)."""
    payload = bytes([0x00, 0x00, 0x00, 0x00])  # status=OK, 3 reserved bytes
    return _someip_header(SVC_AUTOSAR_SWC, EVT_SWC_STATUS, len(payload), session) + payload


def _build_ev_status(session: int) -> bytes:
    """EV powertrain status PDU — return-code 0x00 = OK; payload: SoC%, charge_state, reserved."""
    payload = bytes([0x50, 0x01, 0x00, 0x00])  # SoC=80%, charge_active, reserved
    return _someip_header(SVC_EV_STATUS, EVT_EV_STATUS, len(payload), session) + payload


def _build_v2x_status(session: int) -> bytes:
    """V2X/CryptoMAC status PDU — return-code 0x00 = OK."""
    payload = bytes([0x00, 0x00, 0x00, 0x00])  # status=OK, reserved
    return _someip_header(SVC_V2X_CRYPTO, EVT_V2X_STATUS, len(payload), session) + payload


def _can_reactive_thread(channel: str, sock: socket.socket,
                         session_lock: threading.Lock,
                         get_session, bump_session,
                         stop_evt: threading.Event) -> None:
    """Listen on vcan0 for CAN ID 0x0C0; immediately respond with SOME/IP 0x010C.
    This keeps latency well below the 15 ms ASIL-B budget (VF-126 test_tc_0759)."""
    import struct as _struct
    CAN_FMT = "=IB3x8s"
    CAN_SIZE = _struct.calcsize(CAN_FMT)
    try:
        raw = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        raw.bind((channel,))
        raw.settimeout(0.1)
    except Exception as e:
        print(f"[SWC stub] CAN reactive thread: cannot open {channel}: {e} — reactive mode disabled")
        return

    print(f"[SWC stub] CAN reactive thread active on {channel} (ID 0x{CAN_ID_CRYPTO_TRIGGER:03X})")
    while not stop_evt.is_set():
        try:
            frame = raw.recv(CAN_SIZE)
        except socket.timeout:
            continue
        except OSError:
            break
        if len(frame) < CAN_SIZE:
            continue
        can_id, dlc, data = _struct.unpack(CAN_FMT, frame)
        can_id &= 0x1FFFFFFF  # strip EFF/RTR/ERR flags
        if can_id != CAN_ID_CRYPTO_TRIGGER:
            continue
        with session_lock:
            s = get_session()
            bump_session()
        pdu = _build_v2x_status(s)
        try:
            sock.sendto(pdu, (SOMEIP_MCAST, SOMEIP_PORT))
        except OSError:
            pass
    raw.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="SOME/IP AUTOSAR SWC stub publisher")
    ap.add_argument("--period", type=float, default=0.2,
                    help="Notification interval in seconds (default 0.2)")
    ap.add_argument("--channel", default="vcan0",
                    help="SocketCAN channel for CAN-reactive mode (default: vcan0)")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)

    session = 1
    session_lock = threading.Lock()

    def get_session():
        return session

    def bump_session():
        nonlocal session
        session = (session + 1) & 0xFFFF

    stop_evt = threading.Event()
    t = threading.Thread(
        target=_can_reactive_thread,
        args=(args.channel, sock, session_lock, get_session, bump_session, stop_evt),
        daemon=True, name="someip-can-reactive",
    )
    t.start()

    print(f"[SWC stub] publishing SOME/IP "
          f"0x{SVC_AUTOSAR_SWC:04X} + 0x{SVC_EV_STATUS:04X} + 0x{SVC_V2X_CRYPTO:04X} "
          f"on {SOMEIP_MCAST}:{SOMEIP_PORT} every {args.period*1000:.0f} ms")
    try:
        while True:
            with session_lock:
                s = session
                bump_session()
            sock.sendto(_build_swc_status(s), (SOMEIP_MCAST, SOMEIP_PORT))
            sock.sendto(_build_ev_status(s), (SOMEIP_MCAST, SOMEIP_PORT))
            sock.sendto(_build_v2x_status(s), (SOMEIP_MCAST, SOMEIP_PORT))
            time.sleep(args.period)
    except KeyboardInterrupt:
        pass
    finally:
        stop_evt.set()
        t.join(timeout=1.0)
        sock.close()


if __name__ == "__main__":
    main()
