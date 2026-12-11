"""AUTOSAR E2E protection library — Profiles 1 and 2.

Implements the generate (protect) / verify (check) operations for the two most
common AUTOSAR E2E profiles, plus the fault-injection hooks needed for IVN Lab 6.

CRC algorithms
--------------
CRC-8/SAE-J1850   poly=0x1D init=0xFF  no reflect  no final-XOR  (Profile 1 default)
CRC-8/AUTOSAR     poly=0x2F init=0xFF  no reflect  XOR final 0xFF (Profile 2 default)

Profile 1 header layout (3 bytes, prepended to PDU payload):
  byte 0: [counter[3:0] | data_id_nibble[3:0]]
  byte 1: length  (total PDU length including 3-byte header, in bytes)
  byte 2: CRC     (over data_id high-byte, then all PDU bytes except CRC byte itself)

Profile 2 header layout (3 bytes, prepended to PDU payload):
  byte 0: [counter[3:0] | 0x00]   (high nibble reserved=0)
  byte 1: length  (total PDU length including 3-byte header)
  byte 2: CRC     (over 2-byte Data ID, then all PDU bytes except CRC byte itself)

Receiver status codes
---------------------
OK             — counter advanced correctly, CRC matches
REPEATED       — same counter as last frame (duplicate or cycle)
WRONG_SEQUENCE — counter delta > max_delta (gap / jump)
WRONG_CRC      — CRC mismatch
ERROR          — length or format error

Fault injection hooks (for test/lab use)
-----------------------------------------
freeze_counter(state) — stop incrementing the counter (stuck)
jump_counter(state, delta) — advance counter by delta instead of 1
corrupt_crc(state) — flip one bit in the CRC field on next protect() call

Usage::

    cfg = E2EProfile1Config(data_id=0x1234)
    state = E2ESenderState()
    pdu = cfg.protect(payload=b"\\x00\\x01\\x02\\x03", state=state)
    # ... send pdu over CAN ...

    rcfg = E2EProfile1Config(data_id=0x1234)
    rstate = E2EReceiverState()
    status = rcfg.check(pdu, rstate)   # → "OK"
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# ---------------------------------------------------------------------------
# CRC-8 tables
# ---------------------------------------------------------------------------

def _make_crc8_table(poly: int) -> List[int]:
    table = []
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ poly) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
        table.append(crc)
    return table

_CRC8_J1850_TABLE = _make_crc8_table(0x1D)   # SAE J1850
_CRC8_AUTOSAR_TABLE = _make_crc8_table(0x2F)  # AUTOSAR


def crc8_j1850(data: bytes, init: int = 0xFF) -> int:
    """CRC-8/SAE-J1850: poly=0x1D, init=0xFF, no reflect, no final XOR."""
    crc = init
    for b in data:
        crc = _CRC8_J1850_TABLE[(crc ^ b) & 0xFF]
    return crc


def crc8_autosar(data: bytes, init: int = 0xFF) -> int:
    """CRC-8/AUTOSAR: poly=0x2F, init=0xFF, no reflect, final XOR 0xFF."""
    crc = init
    for b in data:
        crc = _CRC8_AUTOSAR_TABLE[(crc ^ b) & 0xFF]
    return crc ^ 0xFF


# ---------------------------------------------------------------------------
# Receiver status
# ---------------------------------------------------------------------------

OK             = "OK"
REPEATED       = "REPEATED"
WRONG_SEQUENCE = "WRONG_SEQUENCE"
WRONG_CRC      = "WRONG_CRC"
ERROR          = "ERROR"


# ---------------------------------------------------------------------------
# Shared state objects
# ---------------------------------------------------------------------------

@dataclass
class E2ESenderState:
    """Mutable per-sender state shared across protect() calls."""
    counter: int = 0            # wraps at 0x0F (4-bit)
    _freeze: bool = False
    _jump_delta: Optional[int] = None
    _corrupt_crc: bool = False

    def advance(self) -> int:
        """Return the counter value to embed in the PDU, then advance state."""
        c = self.counter
        if self._freeze:
            return c                     # frozen: return current, don't move
        if self._jump_delta is not None:
            # Jump: embed the jumped-to value; set counter one beyond it so the
            # next normal advance does not repeat the same value.
            jumped = (c + self._jump_delta) & 0x0F
            self.counter = (jumped + 1) & 0x0F
            self._jump_delta = None
            return jumped
        self.counter = (c + 1) & 0x0F
        return c                         # normal: return pre-increment value


@dataclass
class E2EReceiverState:
    """Mutable per-receiver state shared across check() calls."""
    last_counter: int = -1      # -1 = not yet received
    rx_count: int = 0           # total frames checked
    ok_count: int = 0
    error_count: int = 0
    last_status: str = ""


# ---------------------------------------------------------------------------
# Fault injection helpers
# ---------------------------------------------------------------------------

def freeze_counter(state: E2ESenderState):
    """Stop advancing the counter on next protect() calls."""
    state._freeze = True


def unfreeze_counter(state: E2ESenderState):
    state._freeze = False


def jump_counter(state: E2ESenderState, delta: int = 5):
    """Advance counter by delta instead of 1 on next protect()."""
    state._jump_delta = delta


def corrupt_crc(state: E2ESenderState):
    """Flip bit 0 of CRC on next protect() call (one-shot)."""
    state._corrupt_crc = True


# ---------------------------------------------------------------------------
# Profile 1
# ---------------------------------------------------------------------------

@dataclass
class E2EProfile1Config:
    """Configuration for AUTOSAR E2E Profile 1.

    Parameters
    ----------
    data_id : int
        16-bit Data ID uniquely identifying the PDU (required by Profile 1 CRC).
    max_delta : int
        Maximum allowed counter increment between consecutive frames before
        WRONG_SEQUENCE is reported (default 15 = accept any single wrap).
    min_ok_state_init : int
        Minimum consecutive OK frames before receiver is considered synchronised.
    """
    data_id: int = 0x0000
    max_delta: int = 15
    min_ok_state_init: int = 1

    # -- sender --

    def protect(self, payload: bytes, state: E2ESenderState) -> bytes:
        """Return a PDU with the 3-byte E2E header prepended.

        Layout: [counter_nibble|data_id_nibble, length, crc] + payload
        """
        counter = state.advance()
        data_id_nibble = (self.data_id >> 8) & 0x0F  # high nibble of high byte
        byte0 = ((counter & 0x0F) << 4) | (data_id_nibble & 0x0F)
        length = 3 + len(payload)
        byte1 = length & 0xFF

        # CRC covers: data_id high byte, then header bytes 0,1, then payload
        crc_input = bytes([(self.data_id >> 8) & 0xFF, byte0, byte1]) + payload
        crc = crc8_j1850(crc_input)
        if state._corrupt_crc:
            crc ^= 0x01
            state._corrupt_crc = False

        return bytes([byte0, byte1, crc]) + payload

    # -- receiver --

    def check(self, pdu: bytes, state: E2EReceiverState) -> str:
        """Verify a received PDU. Returns one of OK/REPEATED/WRONG_SEQUENCE/WRONG_CRC/ERROR."""
        state.rx_count += 1
        if len(pdu) < 3:
            state.error_count += 1
            state.last_status = ERROR
            return ERROR

        byte0, byte1, received_crc = pdu[0], pdu[1], pdu[2]
        payload = pdu[3:]
        length = byte1

        if length != len(pdu):
            state.error_count += 1
            state.last_status = ERROR
            return ERROR

        # Verify CRC
        crc_input = bytes([(self.data_id >> 8) & 0xFF, byte0, byte1]) + payload
        expected_crc = crc8_j1850(crc_input)
        if received_crc != expected_crc:
            state.error_count += 1
            state.last_status = WRONG_CRC
            return WRONG_CRC

        counter = (byte0 >> 4) & 0x0F
        status = self._check_counter(counter, state)
        state.last_status = status
        if status == OK:
            state.ok_count += 1
        else:
            state.error_count += 1
        return status

    def _check_counter(self, counter: int, state: E2EReceiverState) -> str:
        if state.last_counter == -1:
            state.last_counter = counter
            return OK
        expected = (state.last_counter + 1) & 0x0F
        delta = (counter - state.last_counter) & 0x0F
        if delta == 0:
            return REPEATED
        if delta > self.max_delta:
            state.last_counter = counter
            return WRONG_SEQUENCE
        state.last_counter = counter
        return OK


# ---------------------------------------------------------------------------
# Profile 2
# ---------------------------------------------------------------------------

@dataclass
class E2EProfile2Config:
    """Configuration for AUTOSAR E2E Profile 2.

    Profile 2 differs from Profile 1 in:
    - CRC algorithm: CRC-8/AUTOSAR (0x2F, final XOR 0xFF)
    - CRC input: full 2-byte Data ID prepended to PDU bytes (except CRC byte)
    - byte0 high nibble is reserved (0); counter in low nibble
    """
    data_id: int = 0x0000
    max_delta: int = 15

    def protect(self, payload: bytes, state: E2ESenderState) -> bytes:
        counter = state.advance()
        byte0 = counter & 0x0F          # high nibble = 0 (reserved)
        length = 3 + len(payload)
        byte1 = length & 0xFF

        # CRC covers: data_id (2 bytes), then byte0, byte1, then payload
        data_id_bytes = bytes([(self.data_id >> 8) & 0xFF, self.data_id & 0xFF])
        crc_input = data_id_bytes + bytes([byte0, byte1]) + payload
        crc = crc8_autosar(crc_input)
        if state._corrupt_crc:
            crc ^= 0x01
            state._corrupt_crc = False

        return bytes([byte0, byte1, crc]) + payload

    def check(self, pdu: bytes, state: E2EReceiverState) -> str:
        state.rx_count += 1
        if len(pdu) < 3:
            state.error_count += 1
            state.last_status = ERROR
            return ERROR

        byte0, byte1, received_crc = pdu[0], pdu[1], pdu[2]
        payload = pdu[3:]

        if byte1 != len(pdu):
            state.error_count += 1
            state.last_status = ERROR
            return ERROR

        data_id_bytes = bytes([(self.data_id >> 8) & 0xFF, self.data_id & 0xFF])
        crc_input = data_id_bytes + bytes([byte0, byte1]) + payload
        expected_crc = crc8_autosar(crc_input)
        if received_crc != expected_crc:
            state.error_count += 1
            state.last_status = WRONG_CRC
            return WRONG_CRC

        counter = byte0 & 0x0F
        status = self._check_counter(counter, state)
        state.last_status = status
        if status == OK:
            state.ok_count += 1
        else:
            state.error_count += 1
        return status

    def _check_counter(self, counter: int, state: E2EReceiverState) -> str:
        if state.last_counter == -1:
            state.last_counter = counter
            return OK
        delta = (counter - state.last_counter) & 0x0F
        if delta == 0:
            return REPEATED
        if delta > self.max_delta:
            state.last_counter = counter
            return WRONG_SEQUENCE
        state.last_counter = counter
        return OK


# ---------------------------------------------------------------------------
# CAPL-style functional API (mirrors Vector's E2E library calls)
# ---------------------------------------------------------------------------

def e2e_protect(payload: bytes, data_id: int, counter: int, profile: int = 1) -> bytes:
    """One-shot protect: build PDU without persistent state."""
    state = E2ESenderState(counter=counter)
    if profile == 1:
        return E2EProfile1Config(data_id=data_id).protect(payload, state)
    return E2EProfile2Config(data_id=data_id).protect(payload, state)


def e2e_check(pdu: bytes, data_id: int, last_counter: int = -1,
              profile: int = 1) -> dict:
    """One-shot check: returns {status, counter, payload}."""
    state = E2EReceiverState(last_counter=last_counter)
    if profile == 1:
        status = E2EProfile1Config(data_id=data_id).check(pdu, state)
    else:
        status = E2EProfile2Config(data_id=data_id).check(pdu, state)
    counter = (pdu[0] >> 4) & 0x0F if profile == 1 else pdu[0] & 0x0F
    return {"status": status, "counter": counter, "payload": pdu[3:]}
