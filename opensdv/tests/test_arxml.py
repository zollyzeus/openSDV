"""Phase 11.5 (ARXML subset) acceptance: a communication matrix from an ARXML file produces CAN traffic on
vcan0 with the declared identifiers; a file without frames is refused; the cluster baud rate is read.
Round 27 additions: I-SIGNAL/PDU signal mapping, summary includes signals, arxml_signal_maps populated."""
import io
import os
import time
from pathlib import Path

import pytest

from opensdv.core import arxml

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "comm_matrix.arxml"
SIGNALS_SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "comm_matrix_signals.arxml"


def test_parse_reads_clusters_frames_and_ecus():
    desc = arxml.parse(SAMPLE.read_text())
    assert desc.clusters == {"PT_CAN": 500000}
    assert desc.ecus == ["Engine_ECU"]
    assert [(f.can_id, f.length) for f in desc.frames] == [(0x123, 8), (0x456, 4)]


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_upload_refuses_file_without_frames(client):
    empty = b'<AUTOSAR xmlns="x"><AR-PACKAGE><SHORT-NAME>A</SHORT-NAME></AR-PACKAGE></AUTOSAR>'
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(empty), "empty.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 400


# ---- Round 27: I-SIGNAL/PDU signal mapping ----------------------------------

def test_arxml_signals_parsed():
    desc = arxml.parse(SIGNALS_SAMPLE.read_text())
    # CAN-FRAME-TRIGGERING SHORT-NAME is used as the frame name; FRAME element name resolves signals
    eng = next(f for f in desc.frames if f.can_id == 291)
    assert len(eng.signals) == 2
    names = {s.name for s in eng.signals}
    assert "RPM_sig" in names and "CoolantTemp_sig" in names


def test_arxml_signal_start_bit_and_length():
    desc = arxml.parse(SIGNALS_SAMPLE.read_text())
    eng = next(f for f in desc.frames if f.can_id == 291)
    rpm = next(s for s in eng.signals if s.name == "RPM_sig")
    assert rpm.start_bit == 0
    assert rpm.length == 16
    assert rpm.big_endian is False


def test_arxml_frames_without_signals_have_empty_list():
    # The basic sample has no I-SIGNAL-I-PDU elements
    desc = arxml.parse(SAMPLE.read_text())
    assert all(f.signals == [] for f in desc.frames)


def test_arxml_summary_includes_signals():
    desc = arxml.parse(SIGNALS_SAMPLE.read_text())
    summary = desc.summary()
    eng = next(f for f in summary["frames"] if f["id"] == "0x123")  # 291 decimal
    assert len(eng["signals"]) == 2
    sig = eng["signals"][0]
    assert "name" in sig and "start_bit" in sig and "length" in sig and "endian" in sig


def test_upload_arxml_with_signals_populates_signal_maps(client):
    from opensdv.runtime import arxml_signal_maps
    arxml_signal_maps.clear()
    r = client.post("/api/v1/arxml",
                    data={"file": (io.BytesIO(SIGNALS_SAMPLE.read_bytes()), "signals.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    # can_id 291 (EngineStatus) should now have signals registered
    assert 291 in arxml_signal_maps
    names = {s.name for s in arxml_signal_maps[291]}
    assert "RPM_sig" in names


def test_upload_arxml_summary_in_response_includes_signals(client):
    r = client.post("/api/v1/arxml",
                    data={"file": (io.BytesIO(SIGNALS_SAMPLE.read_bytes()), "signals.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    frames = r.get_json()["frames"]
    eng = next(f for f in frames if f["id"] == "0x123")  # EngineStatus_Trig, CAN ID 291
    assert len(eng["signals"]) == 2


@pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
def test_arxml_traffic_appears_on_the_bus(client):
    from opensdv.runtime import channels, registry, trace
    channels.get("vcan0").start()
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "comm_matrix.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    aid = r.get_json()["id"]
    r = client.post(f"/api/v1/arxml/{aid}/nodes", json={"channel": "vcan0"})
    assert r.status_code == 201
    node_id = r.get_json()["id"]
    try:
        time.sleep(0.5)
        seen = {f["id"] for f in trace.tail(2000)}
        assert 0x123 in seen and 0x456 in seen
    finally:
        registry.get(node_id).stop()
        registry.delete(node_id)
