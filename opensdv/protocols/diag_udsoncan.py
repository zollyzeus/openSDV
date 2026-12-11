"""udsoncan integration: use udsoncan as an independent oracle against the openSDV UDS server.

Provides a udsoncan-compatible Connection that routes through the in-process DiagLoopback,
so corpus tests can use udsoncan's high-level API to validate openSDV's UDS implementation.

Usage::

    from opensdv.protocols.uds import UdsServer
    from opensdv.protocols.diag_udsoncan import LoopbackConnection, make_udsoncan_client

    server = UdsServer("vcan0")
    client = make_udsoncan_client(server)
    client.change_session(udsoncan.services.DiagnosticSessionControl.Session.programmingSession)
    dtcs = client.get_dtc_by_status_mask(0xFF)
"""
from __future__ import annotations
from typing import Optional


class LoopbackConnection:
    """udsoncan Connection backed by an in-process UdsServer (no sockets, no threads)."""

    def __init__(self, server):
        self._server = server
        self._buf: Optional[bytes] = None

    def open(self):
        pass

    def is_open(self) -> bool:
        return True

    def close(self):
        pass

    def send(self, payload):
        resp = self._server.handle(bytes(payload))
        self._buf = resp

    def wait_frame(self, timeout=2, **kwargs):
        if self._buf is not None:
            data = self._buf
            self._buf = None
            return data
        return b""

    def empty_rxqueue(self):
        self._buf = None

    def empty_txqueue(self):
        pass


def make_udsoncan_client(server, services=None, did_config=None):
    """Create a udsoncan.Client connected to the given UdsServer via loopback.

    Returns a udsoncan.Client ready to use. The client does not use the network;
    it routes all messages through the in-process server.

    Pass did_config={0xF190: udsoncan.AsciiCodec(17)} to decode specific DIDs.
    """
    try:
        from udsoncan.client import Client, default_client_config
    except ImportError:
        raise ImportError("udsoncan is required: pip install udsoncan") from None

    conn = LoopbackConnection(server)
    config = dict(default_client_config)
    config["exception_on_negative_response"] = False
    config["exception_on_invalid_response"] = False
    config["exception_on_unexpected_response"] = False
    if did_config:
        config["data_identifiers"] = did_config
    return Client(conn, config=config)


def dtc_list_from_response(resp) -> list:
    """Extract a list of (dtc_code: int, status: int) pairs from a udsoncan DTC response."""
    if resp is None:
        return []
    # udsoncan v1.x: DTCs live under resp.service_data.dtcs
    dtcs = getattr(getattr(resp, "service_data", None), "dtcs", None)
    if dtcs is None:
        dtcs = getattr(resp, "dtcs", None)
    if not dtcs:
        return []
    result = []
    for dtc in dtcs:
        code = dtc.id if isinstance(dtc.id, int) else int(dtc.id)
        s = dtc.status
        if hasattr(s, "get_byte_as_int"):
            status = s.get_byte_as_int()
        elif hasattr(s, "byte") and s.byte is not None:
            status = int(s.byte)
        else:
            status = 0
        result.append((code, status))
    return result
