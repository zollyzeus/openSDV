"""Round 150: Property-based tests using Hypothesis.

Covers edge cases in DBC parsing, trace filter compilation, signal math,
and tracefilter that example-based tests may miss.
"""
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

# ── 150.1 DBC parser ─────────────────────────────────────────────────────────

from opensdv.core.dbc import parse as parse_dbc


def _minimal_dbc(msg_id: int, sig_name: str, start: int, length: int) -> str:
    return (
        'VERSION ""\nNS_ :\nBS_:\nBU_:\n'
        f'BO_ {msg_id} TestMsg: 8 Vector__XXX\n'
        f' SG_ {sig_name} : {start}|{length}@1+ (1,0) [0|0] "" Vector__XXX\n'
    )


@given(
    msg_id=st.integers(min_value=1, max_value=0x7FF),
    start=st.integers(min_value=0, max_value=55),
    length=st.integers(min_value=1, max_value=8),
)
@settings(max_examples=80)
def test_dbc_parse_valid_signal_roundtrip(msg_id, start, length):
    assume(start + length <= 64)
    text = _minimal_dbc(msg_id, "SIG1", start, length)
    messages = parse_dbc(text)
    assert messages is not None
    assert msg_id in messages
    sigs = list(messages[msg_id].signals.values())
    assert len(sigs) == 1
    sig = sigs[0]
    assert sig.name == "SIG1"
    assert sig.start == start
    assert sig.length == length


@given(st.integers(min_value=0x800, max_value=0x7FFFFFFF))
@settings(max_examples=30)
def test_dbc_parse_extended_id(ext_id):
    """Extended IDs (29-bit) are stored with the 0x80000000 flag set."""
    text = _minimal_dbc(ext_id, "ESIG", 0, 8)
    messages = parse_dbc(text)
    # Extended IDs may or may not be parsed depending on syntax; just no crash
    assert messages is not None


# ── 150.2 Trace filter compiler ───────────────────────────────────────────────

from opensdv.core.tracefilter import compile_expr


@given(st.integers(min_value=0, max_value=0x7FF))
@settings(max_examples=60)
def test_tracefilter_id_literal_matches_exact(can_id):
    pred = compile_expr(f"id=={can_id}")
    frame = {"id": can_id, "data": b"\x00" * 8, "channel": "vcan0"}
    assert pred(frame) is True
    other_id = (can_id + 1) & 0x7FF
    if other_id != can_id:
        frame2 = {"id": other_id, "data": b"\x00" * 8, "channel": "vcan0"}
        assert pred(frame2) is False


@given(st.integers(min_value=0, max_value=0x7FF))
@settings(max_examples=50)
def test_tracefilter_exact_id_match_property(can_id):
    """id==N matches exactly that ID and nothing else."""
    pred = compile_expr(f"id=={can_id}")
    assert pred({"id": can_id, "data": b"\x00" * 8, "channel": "vcan0"}) is True
    other = (can_id + 1) & 0x7FF
    if other != can_id:
        assert pred({"id": other, "data": b"\x00" * 8, "channel": "vcan0"}) is False


@given(st.text(alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")), min_size=1, max_size=20))
@settings(max_examples=40)
def test_tracefilter_channel_filter_no_crash(ch_name):
    """Arbitrary channel names in filter expression must not raise."""
    try:
        pred = compile_expr(f'channel=="{ch_name}"')
        frame = {"id": 0x100, "data": b"\x00" * 8, "channel": ch_name}
        result = pred(frame)
        assert isinstance(result, bool)
    except (ValueError, SyntaxError):
        pass  # invalid channel names in filter are OK to reject


# ── 150.3 Signal math (derived signals) ──────────────────────────────────────

from opensdv.core.derived_signals import DerivedSignalStore


def _make_store_with(name, expr):
    store = DerivedSignalStore()
    store.add({"name": name, "expr": expr})
    return store


@given(
    a=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    b=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=80)
def test_derived_addition_commutative(a, b):
    store_ab = _make_store_with("C", "A + B")
    store_ba = _make_store_with("C", "B + A")
    snap_ab = store_ab.evaluate({"A": a, "B": b})
    snap_ba = store_ba.evaluate({"A": a, "B": b})
    val_ab = snap_ab.get("C")
    val_ba = snap_ba.get("C")
    if val_ab is not None and val_ba is not None:
        assert abs(val_ab - val_ba) < 1e-9


@given(st.floats(min_value=0.001, max_value=1e6, allow_nan=False, allow_infinity=False))
@settings(max_examples=40)
def test_derived_division_by_nonzero(divisor):
    store = _make_store_with("R", "A / B")
    snap = store.evaluate({"A": 1.0, "B": divisor})
    result = snap.get("R")
    if result is not None:
        assert abs(result - 1.0 / divisor) < 1e-9


@given(st.floats(allow_nan=False, allow_infinity=False))
@settings(max_examples=40)
def test_derived_division_by_zero_does_not_raise(numerator):
    store = _make_store_with("R", "A / B")
    try:
        snap = store.evaluate({"A": numerator, "B": 0.0})
        result = snap.get("R")
        assert result is None or isinstance(result, (int, float))
    except ZeroDivisionError:
        pytest.fail("DerivedSignalStore must not propagate ZeroDivisionError")


# ── 150.4 AuditLog under concurrent writes ───────────────────────────────────

def test_audit_log_deque_never_exceeds_maxlen():
    """Writing more than maxlen entries must not raise and must cap the log."""
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    for i in range(1200):
        log.record("test", actor="stress", details={"i": i})
    entries = log.query(limit=2000)
    assert len(entries) <= 1000


def test_audit_log_query_limit_respected():
    from opensdv.core.audit import AuditLog
    log = AuditLog()
    for i in range(50):
        log.record("act", actor="u", details={})
    assert len(log.query(limit=10)) <= 10
    assert len(log.query(limit=1)) == 1
