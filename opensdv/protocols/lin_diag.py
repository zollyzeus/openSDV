"""LIN diagnostics transport (LIN 2.x Transport Layer / ISO 17987-2).

The LIN diagnostic transport uses two reserved frame IDs:
  0x3C (60) — MasterReq  (master sends a Transport Layer PDU)
  0x3D (61) — SlaveResp  (slave answers with a Transport Layer PDU)

A PDU carries:
  Byte 0 : NAD (Node Address, 0x00–0x7F; 0x7E = functional, 0x7F = broadcast)
  Byte 1 : PCI (Protocol Control Information)
           0x0n — Single Frame, length n (n ≤ 6)
           0x1n — First Frame, length n*256 + next-byte
           0x2n — Consecutive Frame, sequence number n
  Bytes 2-7: data (zero-padded)

For the cruise-control BodyDiag use case the PDU is a single-frame UDS
request/response over LIN (sub-set of ISO 14229 / LIN TP).

Usage::

    master = LinDiagMaster(0x20)       # target NAD
    # Send UDS ReadDataById for DID 0xF190
    req_pdu = master.build_sf(bytes([0x22, 0xF1, 0x90]))
    # → b'\\x20\\x03\\x22\\xF1\\x90\\xFF\\xFF\\xFF'

    # On slave side:
    slave = LinDiagSlave(0x20)
    slave.register_did(0xF190, b"VIN12345678901234")
    resp_bytes = slave.handle(req_pdu)
    # → b'\\x20\\x07\\x62\\xF1\\x90\\x56\\x49\\x4E'  (truncated to 6-byte single-frame)
"""
from __future__ import annotations

LIN_MASTER_REQ_ID = 0x3C
LIN_SLAVE_RESP_ID = 0x3D

NAD_BROADCAST = 0x7F
NAD_FUNCTIONAL = 0x7E

# Single Frame PCI: 0x0n where n = data length (1-6)
_PCI_SF_MASK = 0xF0
_PCI_SF_TAG  = 0x00


def _sf_pdu(nad: int, data: bytes) -> bytes:
    """Build a single-frame LIN diagnostic PDU (8 bytes, FF-padded)."""
    if len(data) > 6:
        raise ValueError("Single-frame LIN PDU max 6 data bytes")
    pci = len(data) & 0x0F
    out = bytes([nad, pci]) + data
    return out.ljust(8, b"\xFF")[:8]


def _parse_sf(pdu: bytes) -> tuple[int, bytes]:
    """Parse a single-frame PDU. Returns (nad, data)."""
    nad = pdu[0]
    pci = pdu[1]
    if (pci & _PCI_SF_MASK) != _PCI_SF_TAG:
        raise ValueError(f"Not a single-frame PDU (PCI=0x{pci:02X})")
    length = pci & 0x0F
    data = pdu[2:2 + length]
    return nad, data


class LinDiagMaster:
    """Master side of the LIN diagnostic transport.

    Builds MasterReq PDUs and parses SlaveResp PDUs.
    """

    def __init__(self, target_nad: int):
        self.target_nad = target_nad

    def build_sf(self, uds_data: bytes) -> bytes:
        """Build a Single-Frame MasterReq PDU for the target NAD."""
        return _sf_pdu(self.target_nad, uds_data)

    def parse_response(self, pdu: bytes) -> tuple[int, bytes]:
        """Parse a SlaveResp PDU. Returns (nad, uds_response_bytes)."""
        return _parse_sf(pdu)


class LinDiagSlave:
    """Slave side of the LIN diagnostic transport.

    ``handle(pdu)`` processes an 8-byte MasterReq PDU and returns a SlaveResp
    PDU (8 bytes), or ``None`` if the request is not addressed to this slave.

    Supported UDS services (single-frame only, ≤ 6 bytes):
      0x22 ReadDataByIdentifier — register DIDs with ``register_did``
      0x14 ClearDiagnosticInformation — clears the pending DTC flag
      0x27 SecurityAccess (seed only, no genuine unlock)
    """

    def __init__(self, nad: int):
        self.nad = nad
        self._dids: dict[int, bytes] = {}
        self._dtc_pending: bool = False
        self._dtc_count: int = 0

    def register_did(self, did: int, value: bytes):
        """Register a DID value returned by 0x22 ReadDataByIdentifier."""
        self._dids[did] = bytes(value)

    def set_dtc_state(self, pending: bool, count: int = 0):
        """Update the DTC state reported by BodyDiag."""
        self._dtc_pending = pending
        self._dtc_count = count

    def handle(self, pdu: bytes) -> bytes | None:
        """Process a MasterReq PDU and return a SlaveResp PDU or None."""
        if len(pdu) < 2:
            return None
        nad = pdu[0]
        if nad not in (self.nad, NAD_BROADCAST, NAD_FUNCTIONAL):
            return None  # not addressed to this slave
        pci = pdu[1]
        if (pci & _PCI_SF_MASK) != _PCI_SF_TAG:
            return None  # only single-frame supported
        length = pci & 0x0F
        data = pdu[2:2 + length]
        if not data:
            return None

        sid = data[0]

        if sid == 0x22 and len(data) >= 3:
            did = (data[1] << 8) | data[2]
            if did in self._dids:
                resp = bytes([0x62, data[1], data[2]]) + self._dids[did][:3]
                return _sf_pdu(self.nad, resp[:6])
            # Negative response: NRC 0x31 (requestOutOfRange)
            return _sf_pdu(self.nad, bytes([0x7F, 0x22, 0x31]))

        if sid == 0x14:  # ClearDiagnosticInformation
            self._dtc_pending = False
            self._dtc_count = 0
            return _sf_pdu(self.nad, bytes([0x54]))  # positive response

        if sid == 0x27 and len(data) >= 2:
            access_type = data[1]
            if access_type == 0x01:  # requestSeed
                seed = bytes([0xAB, 0xCD])
                return _sf_pdu(self.nad, bytes([0x67, 0x01]) + seed)
            # sendKey: always accept in simulation
            if access_type == 0x02:
                return _sf_pdu(self.nad, bytes([0x67, 0x02]))

        # Default: negative response — service not supported
        return _sf_pdu(self.nad, bytes([0x7F, sid, 0x11]))
