#!/usr/bin/env python3
"""
doip_gateway.py — Lightweight DoIP (ISO 13400-2) gateway for openSDV.

Bridges UDS diagnostic traffic from an external tester (port 13400 TCP/UDP)
to virtual ECUs via their vcan interface.  Runs on VLAN40 (192.168.40.100).

Logical addresses:
  0x0001  Powertrain ECU  (vcan0)
  0x0002  Chassis ECU     (vcan1)
  0x0003  Comfort ECU     (vcan2)
  0x00FF  Gateway itself  (broadcast target)

Usage:
  pip install python-doipclient
  python doip_gateway.py [--host 192.168.40.100] [--port 13400]
"""
import argparse
import asyncio
import logging
import struct

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("doip-gw")

DOIP_VERSION = 0x02
DOIP_HEADER_LEN = 8

# Payload type codes (ISO 13400-2 Table 17)
PT_VEHICLE_IDENT_REQ    = 0x0001
PT_VEHICLE_IDENT_RESP   = 0x0004
PT_ROUTING_ACTIVATE_REQ = 0x0005
PT_ROUTING_ACTIVATE_RSP = 0x0006
PT_ALIVE_CHECK_REQ      = 0x0007
PT_ALIVE_CHECK_RSP      = 0x0008
PT_DIAG_MSG             = 0x8001
PT_DIAG_MSG_ACK         = 0x8002
PT_DIAG_MSG_NACK        = 0x8003

GW_LOGICAL_ADDR  = 0x00FF
GW_EID           = b'\x00\x00\xDE\xAD\xBE\xEF'  # 6-byte entity id
GW_VIN           = b'OPENSDVTEST00001'            # 17-byte VIN

LOGICAL_ADDRS = {0x0001: "vcan0", 0x0002: "vcan1", 0x0003: "vcan2"}


def encode_header(payload_type: int, payload: bytes) -> bytes:
    return struct.pack(">BBHI", DOIP_VERSION, ~DOIP_VERSION & 0xFF,
                       payload_type, len(payload)) + payload


def decode_header(data: bytes):
    if len(data) < DOIP_HEADER_LEN:
        return None, None, None
    ver, inv_ver, ptype, plen = struct.unpack(">BBHI", data[:DOIP_HEADER_LEN])
    if ver != DOIP_VERSION or (ver ^ inv_ver) != 0xFF:
        return None, None, None
    return ptype, plen, data[DOIP_HEADER_LEN:]


class DoIPGatewayProtocol(asyncio.Protocol):
    def __init__(self):
        self.transport = None
        self.buf = b""
        self.activated = False

    def connection_made(self, transport):
        self.transport = transport
        peer = transport.get_extra_info("peername")
        log.info("DoIP tester connected from %s", peer)

    def connection_lost(self, exc):
        log.info("DoIP tester disconnected")

    def data_received(self, data: bytes):
        self.buf += data
        self._process()

    def _process(self):
        while len(self.buf) >= DOIP_HEADER_LEN:
            ptype, plen, rest = decode_header(self.buf)
            if ptype is None:
                self.buf = b""
                return
            total = DOIP_HEADER_LEN + plen
            if len(self.buf) < total:
                return
            payload = self.buf[DOIP_HEADER_LEN:total]
            self.buf = self.buf[total:]
            self._handle(ptype, payload)

    def _handle(self, ptype: int, payload: bytes):
        if ptype == PT_VEHICLE_IDENT_REQ:
            self._send_ident()
        elif ptype == PT_ROUTING_ACTIVATE_REQ:
            self._send_routing_ack()
            self.activated = True
        elif ptype == PT_ALIVE_CHECK_REQ:
            self.transport.write(encode_header(PT_ALIVE_CHECK_RSP, b""))
        elif ptype == PT_DIAG_MSG and self.activated:
            self._forward_uds(payload)
        else:
            log.debug("Unhandled DoIP payload type 0x%04X", ptype)

    def _send_ident(self):
        payload = GW_VIN + struct.pack(">H", GW_LOGICAL_ADDR) + GW_EID
        self.transport.write(encode_header(PT_VEHICLE_IDENT_RESP, payload))

    def _send_routing_ack(self):
        # Routing activation response: source addr 0x0E00, GW addr, result 0x10 (OK)
        payload = struct.pack(">HHB", 0x0E00, GW_LOGICAL_ADDR, 0x10) + b'\x00' * 4
        self.transport.write(encode_header(PT_ROUTING_ACTIVATE_RSP, payload))

    def _forward_uds(self, payload: bytes):
        if len(payload) < 4:
            return
        src_addr, tgt_addr = struct.unpack(">HH", payload[:4])
        uds_data = payload[4:]

        if tgt_addr in LOGICAL_ADDRS:
            vcan = LOGICAL_ADDRS[tgt_addr]
            log.info("UDS → %s (0x%04X): %s", vcan, tgt_addr, uds_data.hex())
            # ACK to tester
            ack = struct.pack(">HHB", tgt_addr, src_addr, 0x00)
            self.transport.write(encode_header(PT_DIAG_MSG_ACK, ack))
            # In a full implementation: send uds_data to the ECU via
            # python-isotp / socketcan on the vcan interface.
            # Stub response for demonstration: echo 0x50 (positive response)
            resp_uds = bytes([uds_data[0] + 0x40]) + uds_data[1:] if uds_data else b'\x7F'
            resp_payload = struct.pack(">HH", tgt_addr, src_addr) + resp_uds
            self.transport.write(encode_header(PT_DIAG_MSG, resp_payload))
        else:
            nack = struct.pack(">HHB", tgt_addr, src_addr, 0x03)  # unknown tgt
            self.transport.write(encode_header(PT_DIAG_MSG_NACK, nack))


async def run_gateway(host: str, port: int):
    loop = asyncio.get_running_loop()
    server = await loop.create_server(DoIPGatewayProtocol, host, port)
    log.info("DoIP gateway listening on %s:%d", host, port)
    async with server:
        await server.serve_forever()


def main():
    p = argparse.ArgumentParser(description="openSDV DoIP gateway")
    p.add_argument("--host", default="192.168.40.100")
    p.add_argument("--port", type=int, default=13400)
    args = p.parse_args()
    asyncio.run(run_gateway(args.host, args.port))


if __name__ == "__main__":
    main()
