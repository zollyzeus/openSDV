"""ISO 15765-2 (ISO-TP) over raw SocketCAN, standard 11-bit IDs, normal addressing.

Pure-Python so it runs without the kernel can-isotp module. Supports single frames and
multi-frame transfers with flow control (block size 0, STmin 0).
"""
import time

import opensdv.core.can_io as can_io

PCI_SF, PCI_FF, PCI_CF, PCI_FC = 0x0, 0x1, 0x2, 0x3
MAX_SF = 7


class IsoTpError(Exception):
    pass


class IsoTpEndpoint:
    """One ISO-TP link: sends on tx_id, receives on rx_id, over its own CAN socket."""

    def __init__(self, channel, tx_id, rx_id, timeout=2.0):
        self.tx_id = tx_id
        self.rx_id = rx_id
        self.timeout = timeout
        self.sock = can_io.open_socket(channel, recv_own=False, timeout=0.05)

    def close(self):
        self.sock.close()

    def _send_frame(self, data):
        self.sock.send(can_io.encode(self.tx_id, bytes(data).ljust(8, b"\x00")))

    def _recv_frame(self, timeout):
        """Next frame on rx_id, or None on timeout."""
        end = time.time() + timeout
        while time.time() < end:
            try:
                raw = self.sock.recv(16)
            except TimeoutError:
                continue
            can_id, data = can_io.decode(raw)
            if can_id == self.rx_id:
                return data
        return None

    def send(self, payload: bytes):
        payload = bytes(payload)
        if len(payload) <= MAX_SF:
            self._send_frame([(PCI_SF << 4) | len(payload)] + list(payload))
            return
        if len(payload) > 4095:
            raise IsoTpError("payload exceeds 4095 bytes (single-byte-escape not supported)")
        n = len(payload)
        self._send_frame([(PCI_FF << 4) | (n >> 8), n & 0xFF] + list(payload[:6]))
        fc = self._wait_flow_control()
        block_size, stmin = fc[1], fc[2]
        offset, sn, sent_in_block = 6, 1, 0
        while offset < n:
            chunk = payload[offset:offset + 7]
            self._send_frame([(PCI_CF << 4) | (sn & 0x0F)] + list(chunk))
            offset += len(chunk)
            sn += 1
            sent_in_block += 1
            if stmin:
                time.sleep(stmin / 1000.0)
            if block_size and sent_in_block == block_size and offset < n:
                fc = self._wait_flow_control()
                block_size, stmin = fc[1], fc[2]
                sent_in_block = 0

    def _wait_flow_control(self):
        end = time.time() + self.timeout
        while time.time() < end:
            data = self._recv_frame(max(0.01, end - time.time()))
            if data is None:
                break
            if data[0] >> 4 == PCI_FC:
                if data[0] & 0x0F == 1:  # WAIT: keep waiting
                    continue
                if data[0] & 0x0F == 2:
                    raise IsoTpError("receiver overflow")
                return data
        raise IsoTpError("timeout waiting for flow control")

    def recv(self, timeout=None):
        timeout = self.timeout if timeout is None else timeout
        first = self._recv_frame(timeout)
        if first is None:
            return None
        pci = first[0] >> 4
        if pci == PCI_SF:
            length = first[0] & 0x0F
            return bytes(first[1:1 + length])
        if pci != PCI_FF:
            raise IsoTpError("unexpected first frame type")
        total = ((first[0] & 0x0F) << 8) | first[1]
        buf = bytearray(first[2:8])
        self._send_frame([(PCI_FC << 4) | 0, 0, 0])  # continue, unlimited block, no STmin
        expected_sn = 1
        while len(buf) < total:
            data = self._recv_frame(self.timeout)
            if data is None:
                raise IsoTpError("timeout during multi-frame reception")
            if data[0] >> 4 != PCI_CF:
                raise IsoTpError("expected consecutive frame")
            if data[0] & 0x0F != expected_sn & 0x0F:
                raise IsoTpError("sequence number mismatch")
            buf.extend(data[1:8])
            expected_sn += 1
        return bytes(buf[:total])
