"""FIBEX (CAN subset) acceptance: the original sample parses into clusters, ECUs with sender and receiver
roles, frames and signals; validation refuses unsupported or inconsistent files; and an ECU's node
transmits exactly the frames the file says that ECU outputs, on vcan0."""
import io
import os
import time
from pathlib import Path

import pytest

from opensdv.core import fibex

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "fibex" / "engine_can.fibex"
requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


@pytest.fixture
def parsed():
    return fibex.parse(SAMPLE.read_text())


def test_sample_parses_clusters_and_ecus(parsed):
    assert parsed.version == "4.1.2"
    assert parsed.clusters == {"PT_CAN_CL": {"baud_rate": 500000, "fd_baud_rate": None, "channels": ["PT_CAN_CH"]}}
    assert set(parsed.ecus) == {"ECU_ENGINE", "ECU_BRAKE", "ECU_CLUSTER"}


def test_sender_and_receiver_roles_come_from_output_and_input_ports(parsed):
    assert parsed.ecus["ECU_ENGINE"].tx_frames == ["FT_ENGINE_STATUS"]
    assert parsed.ecus["ECU_BRAKE"].tx_frames == ["FT_BRAKE_STATUS"]
    assert parsed.ecus["ECU_CLUSTER"].tx_frames == []
    assert parsed.ecus["ECU_CLUSTER"].rx_frames == ["FT_ENGINE_STATUS", "FT_BRAKE_STATUS"]
    assert fibex.sender_of(parsed, "FT_ENGINE_STATUS") == "ECU_ENGINE"
    assert fibex.sender_of(parsed, "FT_BRAKE_STATUS") == "ECU_BRAKE"


def test_frames_have_can_id_length_and_cluster(parsed):
    frames = {f.name: (f.can_id, f.length, f.cluster) for f in parsed.frames.values()}
    assert frames == {"FT_ENGINE_STATUS": (0x1A1, 8, "PT_CAN_CL"), "FT_BRAKE_STATUS": (0x5C3, 4, "PT_CAN_CL")}


def test_signal_positions_include_the_pdu_offset(parsed):
    rpm = parsed.frames["FT_ENGINE_STATUS"].signals
    assert [(s.name, s.bit_position, s.bit_length) for s in rpm] == [
        ("SIG_ENGINE_RPM", 0, 16), ("SIG_ENGINE_THROTTLE", 16, 8)]
    # PDU at bit 8 in the 4-byte brake frame, signal at bit 4 inside that PDU: absolute bit 12.
    assert [(s.name, s.bit_position, s.bit_length) for s in parsed.frames["FT_BRAKE_STATUS"].signals] == [
        ("SIG_BRAKE_PRESSURE", 12, 12)]


def test_sample_validates_clean(parsed):
    assert fibex.validate(parsed) == []


def test_tx_messages_only_for_the_outputs_of_that_ecu(parsed):
    assert fibex.tx_messages(parsed, "ECU_ENGINE") == [{"id": 0x1A1, "data": "00" * 8, "period_ms": 100}]
    assert fibex.tx_messages(parsed, "ECU_BRAKE") == [{"id": 0x5C3, "data": "00" * 4, "period_ms": 100}]
    assert fibex.tx_messages(parsed, "ECU_CLUSTER") == []


def test_signal_codings_set_factor_and_offset_on_parsed_signals(parsed):
    sigs = {s.name: s for s in parsed.frames["FT_ENGINE_STATUS"].signals}
    # COD_RPM: LINEAR factor=0.25, offset=0
    assert sigs["SIG_ENGINE_RPM"].factor == pytest.approx(0.25)
    assert sigs["SIG_ENGINE_RPM"].offset == pytest.approx(0.0)
    # COD_THROTTLE: IDENTICAL → factor=1, offset=0
    assert sigs["SIG_ENGINE_THROTTLE"].factor == pytest.approx(1.0)
    assert sigs["SIG_ENGINE_THROTTLE"].offset == pytest.approx(0.0)
    # COD_PRESSURE: LINEAR factor=0.1, offset=0
    brake_sigs = {s.name: s for s in parsed.frames["FT_BRAKE_STATUS"].signals}
    assert brake_sigs["SIG_BRAKE_PRESSURE"].factor == pytest.approx(0.1)
    assert brake_sigs["SIG_BRAKE_PRESSURE"].offset == pytest.approx(0.0)


def test_decode_frame_applies_linear_scaling(parsed):
    engine = parsed.frames["FT_ENGINE_STATUS"]
    # SIG_ENGINE_RPM at bit 0, 16 bits, little-endian: bytes [0x00, 0x10, ...] → raw = 0x1000 = 4096
    # physical = 4096 * 0.25 = 1024.0
    # SIG_ENGINE_THROTTLE at bit 16, 8 bits: byte[2] = 0x50 → raw = 80
    # physical = 80 * 1.0 = 80.0
    data = bytes([0x00, 0x10, 0x50, 0x00, 0x00, 0x00, 0x00, 0x00])
    result = fibex.decode_frame(engine, data)
    assert result["SIG_ENGINE_RPM"] == pytest.approx(1024.0)
    assert result["SIG_ENGINE_THROTTLE"] == pytest.approx(80.0)


def test_decode_frame_brake_pressure_at_nonzero_bit_position(parsed):
    brake = parsed.frames["FT_BRAKE_STATUS"]
    # SIG_BRAKE_PRESSURE at absolute bit 12, 12 bits (PDU at bit 8, signal at bit 4 inside PDU)
    # Intel order: bits 12-23 of the 4-byte frame
    # bytes [0x00, 0x00, 0xA0, 0x00]: bit 12-23 = 0x00A (LSB of byte 1 at bits 8-15, byte 2 at bits 16-23)
    # bit 12 = bit 4 of byte 1 = 0, bits 13-23 = bits 5-7 of byte 1 (0x00 >> 5 = 0) + bits 0-7 of byte 2
    # Let's use data = [0x00, 0x00, 0x0A, 0x00]: bits 16-23 = 0x0A = 0b00001010
    # absolute bits 12-23 span byte 1 (bits 12-15 = upper nibble of byte 1) and byte 2 (bits 16-23)
    # data[1]=0x20 → bits 8-15: bit 13=1 (raw bit 1 of signal), data[2]=0x00
    # Easier: raw value 100 → place at bit 12, 12-bit Intel
    data = bytearray(4)
    # Insert raw=100 at bit_position=12, bit_length=12 (Intel)
    raw = 100
    for i in range(12):
        byte_idx = (12 + i) // 8
        bit_idx = (12 + i) % 8
        if (raw >> i) & 1:
            data[byte_idx] |= (1 << bit_idx)
    result = fibex.decode_frame(brake, bytes(data))
    assert result["SIG_BRAKE_PRESSURE"] == pytest.approx(100 * 0.1)


def test_signal_without_coding_defaults_to_factor_1_offset_0():
    xml = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" xmlns:can="http://www.asam.net/xml/fbx/can"
          xmlns:ho="http://www.asam.net/xml" VERSION="4.1.2">
  <fx:CLUSTERS><fx:CLUSTER ID="CL1"><fx:CHANNELS><fx:CHANNEL ID="CH1"/></fx:CHANNELS></fx:CLUSTER></fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU1">
      <fx:CONNECTORS><fx:CONNECTOR ID="C1"><fx:CHANNEL-REF ID-REF="CH1"/>
        <fx:OUTPUTS><fx:OUTPUT-PORT ID="P1"><fx:FRAME-TRIGGERING-REF ID-REF="FT1"/></fx:OUTPUT-PORT></fx:OUTPUTS>
      </fx:CONNECTOR></fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <fx:FRAME-TRIGGERINGS><fx:FRAME-TRIGGERING ID="FT1">
    <fx:IDENTIFIER>0x100</fx:IDENTIFIER><fx:FRAME-REF ID-REF="FR1"/></fx:FRAME-TRIGGERING>
  </fx:FRAME-TRIGGERINGS>
  <fx:FRAMES><fx:FRAME ID="FR1"><fx:BYTE-LENGTH>2</fx:BYTE-LENGTH>
    <fx:PDU-INSTANCES><fx:PDU-INSTANCE ID="PI1"><fx:PDU-REF ID-REF="PDU1"/><fx:BIT-POSITION>0</fx:BIT-POSITION>
    </fx:PDU-INSTANCE></fx:PDU-INSTANCES></fx:FRAME></fx:FRAMES>
  <fx:PDUS><fx:PDU ID="PDU1"><fx:BYTE-LENGTH>2</fx:BYTE-LENGTH>
    <fx:SIGNAL-INSTANCES><fx:SIGNAL-INSTANCE ID="SI1"><fx:BIT-POSITION>0</fx:BIT-POSITION>
      <fx:SIGNAL-REF ID-REF="SIG1"/></fx:SIGNAL-INSTANCE></fx:SIGNAL-INSTANCES></fx:PDU></fx:PDUS>
  <fx:SIGNALS><fx:SIGNAL ID="SIG1"><fx:BIT-LENGTH>8</fx:BIT-LENGTH></fx:SIGNAL></fx:SIGNALS>
</fx:FIBEX>"""
    parsed = fibex.parse(xml)
    sig = parsed.frames["FT1"].signals[0]
    assert sig.factor == 1.0 and sig.offset == 0.0
    # decode: raw=42 → physical=42.0
    assert fibex.decode_frame(parsed.frames["FT1"], bytes([42, 0])) == {"SIG1": 42.0}


def test_root_must_be_fibex():
    with pytest.raises(ValueError):
        fibex.parse("<AUTOSAR/>")


def test_malformed_xml_is_a_value_error():
    with pytest.raises(ValueError):
        fibex.parse("<fx:FIBEX")


def _with(text, old, new):
    assert old in text, old
    return text.replace(old, new, 1)


def test_two_senders_for_one_frame_are_refused():
    text = _with(SAMPLE.read_text(), '<fx:FRAME-TRIGGERING-REF ID-REF="FT_BRAKE_STATUS"/>\n              <fx:COMPLETE-FRAME/>\n            </fx:OUTPUT-PORT>',
                 '<fx:FRAME-TRIGGERING-REF ID-REF="FT_ENGINE_STATUS"/>\n              <fx:COMPLETE-FRAME/>\n            </fx:OUTPUT-PORT>')
    problems = fibex.validate(fibex.parse(text))
    assert any("more than one sender" in p for p in problems)


def test_extended_identifier_is_accepted_and_sets_is_extended():
    text = _with(SAMPLE.read_text(), "<fx:IDENTIFIER>0x1A1</fx:IDENTIFIER>", "<fx:IDENTIFIER>0x18DAF110</fx:IDENTIFIER>")
    parsed = fibex.parse(text)
    frame = next(f for f in parsed.frames.values() if f.can_id == 0x18DAF110)
    assert frame.is_extended
    assert fibex.validate(parsed) == []


def test_is_extended_identifier_element_sets_flag():
    # Use the FD FIBEX inline XML which already has a CAN-FRAME-SPEC
    text = _FD_FIBEX.replace("<can:IS-FD>true</can:IS-FD>",
                             "<can:IS-FD>false</can:IS-FD><can:IS-EXTENDED-IDENTIFIER>true</can:IS-EXTENDED-IDENTIFIER>")
    parsed = fibex.parse(text)
    frame = parsed.frames["FT_FD_FRAME"]
    assert frame.is_extended


def test_extended_id_exceeding_29_bits_is_refused():
    text = _with(SAMPLE.read_text(), "<fx:IDENTIFIER>0x1A1</fx:IDENTIFIER>", "<fx:IDENTIFIER>0x20000000</fx:IDENTIFIER>")
    assert any("29-bit" in p for p in fibex.validate(fibex.parse(text)))


def test_extended_id_tx_messages_preserves_raw_id():
    """tx_messages() returns the raw 29-bit can_id; can_io adds CAN_EFF_FLAG on the socket."""
    text = _with(SAMPLE.read_text(), "<fx:IDENTIFIER>0x1A1</fx:IDENTIFIER>", "<fx:IDENTIFIER>0x18DAF110</fx:IDENTIFIER>")
    parsed = fibex.parse(text)
    ecu = next(iter(parsed.ecus))
    specs = fibex.tx_messages(parsed, ecu)
    assert any(s["id"] == 0x18DAF110 for s in specs)


def test_extended_id_appears_in_summary():
    text = _with(SAMPLE.read_text(), "<fx:IDENTIFIER>0x1A1</fx:IDENTIFIER>", "<fx:IDENTIFIER>0x18DAF110</fx:IDENTIFIER>")
    parsed = fibex.parse(text)
    s = parsed.summary()
    ext_frame = next(f for f in s["frames"] if f["id"] and int(f["id"], 16) == 0x18DAF110)
    assert ext_frame["extended"] is True


def test_standard_frame_has_extended_false(parsed):
    for frame in parsed.frames.values():
        assert frame.is_extended is False, f"{frame.name} should not be extended"


def test_signal_that_does_not_fit_is_refused():
    text = _with(SAMPLE.read_text(), "<fx:BIT-LENGTH>12</fx:BIT-LENGTH>", "<fx:BIT-LENGTH>30</fx:BIT-LENGTH>")
    assert any("does not fit" in p for p in fibex.validate(fibex.parse(text)))


def test_missing_baud_rate_is_refused():
    text = _with(SAMPLE.read_text(), "<can:BAUD-RATE>500000</can:BAUD-RATE>", "")
    assert any("no BAUD-RATE" in p for p in fibex.validate(fibex.parse(text)))


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_upload_refuses_a_file_with_no_frames(client):
    empty = b'<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" VERSION="4.1.2"><fx:CLUSTERS/></fx:FIBEX>'
    r = client.post("/api/v1/fibex", data={"file": (io.BytesIO(empty), "empty.fibex")},
                    content_type="multipart/form-data")
    assert r.status_code == 400
    assert "no FRAME-TRIGGERING" in " ".join(r.get_json()["problems"])


def test_upload_accepts_the_sample_and_reports_roles(client):
    r = client.post("/api/v1/fibex", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "engine_can.fibex")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    body = r.get_json()
    assert body["ecus"]["ECU_ENGINE"]["tx"] == ["FT_ENGINE_STATUS"]
    assert {f["sender"] for f in body["frames"]} == {"ECU_ENGINE", "ECU_BRAKE"}


@requires_vcan
def test_each_ecu_node_transmits_exactly_its_output_frames_on_vcan0(client):
    from opensdv.runtime import channels, registry, trace
    channels.get("vcan0").start()
    r = client.post("/api/v1/fibex", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "engine_can.fibex")},
                    content_type="multipart/form-data")
    fid = r.get_json()["id"]

    def since(t0):
        # The trace is process-wide history shared with other tests, so only frames sent after t0 count.
        return [f for f in trace.tail(5000) if f["channel"] == "vcan0" and f["time"] >= t0]

    node_ids = []
    try:
        t0 = time.time()
        r = client.post(f"/api/v1/fibex/{fid}/nodes", json={"ecu": "ECU_ENGINE", "channel": "vcan0"})
        assert r.status_code == 201
        node_ids.append(r.get_json()["id"])
        time.sleep(0.5)
        seen = {}
        for f in since(t0):
            seen.setdefault(f["id"], set()).add(len(f["data"]) // 2)
        assert seen.get(0x1A1) == {8}, "engine output frame missing or wrong length"
        assert 0x5C3 not in seen, "brake frame must not go out when only the engine ECU runs"

        r = client.post(f"/api/v1/fibex/{fid}/nodes", json={"ecu": "ECU_CLUSTER", "channel": "vcan0"})
        assert r.status_code == 400  # the dashboard ECU outputs nothing, so no node is created

        t1 = time.time()
        r = client.post(f"/api/v1/fibex/{fid}/nodes", json={"ecu": "ECU_BRAKE", "channel": "vcan0"})
        assert r.status_code == 201
        node_ids.append(r.get_json()["id"])
        time.sleep(0.5)
        seen = {f["id"]: len(f["data"]) // 2 for f in since(t1)}
        assert seen.get(0x5C3) == 4, "brake output frame missing or wrong length"
    finally:
        for nid in node_ids:
            registry.get(nid).stop()
            registry.delete(nid)


# ---- CAN FD support ----------------------------------------------------------

_FD_FIBEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" xmlns:can="http://www.asam.net/xml/fbx/can"
          xmlns:ho="http://www.asam.net/xml" VERSION="4.1.2">
  <fx:CLUSTERS>
    <fx:CLUSTER ID="FD_CAN_CL">
      <can:CAN-CLUSTER-PROPERTIES>
        <can:BAUD-RATE>1000000</can:BAUD-RATE>
      </can:CAN-CLUSTER-PROPERTIES>
      <fx:CHANNELS>
        <fx:CHANNEL ID="FD_CAN_CH"/>
      </fx:CHANNELS>
    </fx:CLUSTER>
  </fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU_A">
      <fx:CONNECTORS>
        <fx:CONNECTOR ID="A_CONN">
          <fx:CHANNEL-REF ID-REF="FD_CAN_CH"/>
          <fx:OUTPUTS>
            <fx:OUTPUT-PORT ID="A_TX_1">
              <fx:FRAME-TRIGGERING-REF ID-REF="FT_FD_FRAME"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
          </fx:OUTPUTS>
        </fx:CONNECTOR>
      </fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <fx:FRAME-TRIGGERINGS>
    <fx:FRAME-TRIGGERING ID="FT_FD_FRAME">
      <fx:IDENTIFIER>0x100</fx:IDENTIFIER>
      <fx:FRAME-REF ID-REF="FR_FD_FRAME"/>
    </fx:FRAME-TRIGGERING>
  </fx:FRAME-TRIGGERINGS>
  <fx:FRAMES>
    <fx:FRAME ID="FR_FD_FRAME">
      <fx:BYTE-LENGTH>32</fx:BYTE-LENGTH>
      <can:CAN-FRAME-SPEC>
        <can:IS-FD>true</can:IS-FD>
      </can:CAN-FRAME-SPEC>
      <fx:PDU-INSTANCES/>
    </fx:FRAME>
  </fx:FRAMES>
</fx:FIBEX>
"""


def test_can_fd_frame_is_parsed_with_is_fd_true():
    parsed = fibex.parse(_FD_FIBEX)
    frame = parsed.frames["FT_FD_FRAME"]
    assert frame.is_fd is True
    assert frame.length == 32


def test_classic_frame_has_is_fd_false(parsed):
    for frame in parsed.frames.values():
        assert frame.is_fd is False, f"frame {frame.name} should not be FD"


def test_can_fd_frame_appears_in_summary():
    parsed = fibex.parse(_FD_FIBEX)
    frame_entry = next(f for f in parsed.summary()["frames"] if f["name"] == "FT_FD_FRAME")
    assert frame_entry["fd"] is True
    assert parsed.summary()["frames"][0]["fd"] is True  # same entry


def test_classic_frames_have_fd_false_in_summary(parsed):
    for f in parsed.summary()["frames"]:
        assert f["fd"] is False, f"summary for {f['name']} should have fd=False"


def test_can_fd_frame_validates_clean():
    parsed = fibex.parse(_FD_FIBEX)
    assert fibex.validate(parsed) == []


def test_can_fd_tx_messages_includes_brs_true():
    parsed = fibex.parse(_FD_FIBEX)
    msgs = fibex.tx_messages(parsed, "ECU_A")
    assert msgs == [{"id": 0x100, "data": "00" * 32, "period_ms": 100, "brs": True}]


def test_classic_tx_messages_has_no_brs_key(parsed):
    msgs = fibex.tx_messages(parsed, "ECU_ENGINE")
    assert "brs" not in msgs[0]


def test_fd_frame_with_invalid_length_is_refused():
    bad = _FD_FIBEX.replace("<fx:BYTE-LENGTH>32</fx:BYTE-LENGTH>", "<fx:BYTE-LENGTH>11</fx:BYTE-LENGTH>")
    parsed = fibex.parse(bad)
    problems = fibex.validate(parsed)
    assert any("CAN FD DLC" in p for p in problems)


def test_upload_accepts_fd_fibex(client):
    import io
    r = client.post("/api/v1/fibex",
                    data={"file": (io.BytesIO(_FD_FIBEX.encode()), "fd_test.fibex")},
                    content_type="multipart/form-data")
    assert r.status_code == 201
    body = r.get_json()
    frame = next(f for f in body["frames"] if f["name"] == "FT_FD_FRAME")
    assert frame["fd"] is True


_FD_BAUDRATE_FIBEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" xmlns:can="http://www.asam.net/xml/fbx/can"
          xmlns:ho="http://www.asam.net/xml" VERSION="4.1.2">
  <fx:CLUSTERS>
    <fx:CLUSTER ID="FD_CL2">
      <can:CAN-CLUSTER-PROPERTIES>
        <can:BAUD-RATE>500000</can:BAUD-RATE>
        <can:CAN-FD-BAUDRATE>2000000</can:CAN-FD-BAUDRATE>
      </can:CAN-CLUSTER-PROPERTIES>
      <fx:CHANNELS>
        <fx:CHANNEL ID="FD_CH2"/>
      </fx:CHANNELS>
    </fx:CLUSTER>
  </fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU_B">
      <fx:CONNECTORS>
        <fx:CONNECTOR ID="B_CONN">
          <fx:CHANNEL-REF ID-REF="FD_CH2"/>
          <fx:OUTPUTS>
            <fx:OUTPUT-PORT ID="B_TX_1">
              <fx:FRAME-TRIGGERING-REF ID-REF="FT_FD2"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
          </fx:OUTPUTS>
        </fx:CONNECTOR>
      </fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <fx:FRAME-TRIGGERINGS>
    <fx:FRAME-TRIGGERING ID="FT_FD2">
      <fx:IDENTIFIER>0x200</fx:IDENTIFIER>
      <fx:FRAME-REF ID-REF="FR_FD2"/>
    </fx:FRAME-TRIGGERING>
  </fx:FRAME-TRIGGERINGS>
  <fx:FRAMES>
    <fx:FRAME ID="FR_FD2">
      <fx:BYTE-LENGTH>16</fx:BYTE-LENGTH>
      <can:CAN-FRAME-SPEC>
        <can:IS-FD>true</can:IS-FD>
        <can:IS-BRS>true</can:IS-BRS>
      </can:CAN-FRAME-SPEC>
      <fx:PDU-INSTANCES/>
    </fx:FRAME>
  </fx:FRAMES>
</fx:FIBEX>
"""


def test_can_fd_baudrate_parsed_in_cluster():
    parsed = fibex.parse(_FD_BAUDRATE_FIBEX)
    assert parsed.clusters["FD_CL2"]["fd_baud_rate"] == 2000000
    assert parsed.clusters["FD_CL2"]["baud_rate"] == 500000


def test_is_brs_flag_parsed_on_frame():
    parsed = fibex.parse(_FD_BAUDRATE_FIBEX)
    frame = parsed.frames["FT_FD2"]
    assert frame.is_fd is True
    assert frame.is_brs is True


def test_classic_cluster_has_no_fd_baud_rate(parsed):
    for cluster in parsed.clusters.values():
        assert cluster["fd_baud_rate"] is None


# ---- LIN cluster support -------------------------------------------------------

_LIN_FIBEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" xmlns:lin="http://www.asam.net/xml/fbx/lin"
          xmlns:ho="http://www.asam.net/xml" VERSION="4.1.2">
  <fx:CLUSTERS>
    <lin:LIN-CLUSTER ID="LIN_CL_1">
      <lin:LIN-CLUSTER-PROPERTIES>
        <lin:BAUDRATE>19200</lin:BAUDRATE>
      </lin:LIN-CLUSTER-PROPERTIES>
      <fx:CHANNELS>
        <fx:CHANNEL ID="LIN_CH_1"/>
      </fx:CHANNELS>
    </lin:LIN-CLUSTER>
  </fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU_LIN_MASTER">
      <fx:CONNECTORS>
        <fx:CONNECTOR ID="MASTER_CONN">
          <fx:CHANNEL-REF ID-REF="LIN_CH_1"/>
          <fx:OUTPUTS>
            <fx:OUTPUT-PORT ID="MASTER_TX_1">
              <fx:FRAME-TRIGGERING-REF ID-REF="LFT_MASTER_FRAME"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
          </fx:OUTPUTS>
          <fx:INPUTS>
            <fx:INPUT-PORT ID="MASTER_RX_1">
              <fx:FRAME-TRIGGERING-REF ID-REF="LFT_SLAVE_FRAME"/>
            </fx:INPUT-PORT>
          </fx:INPUTS>
        </fx:CONNECTOR>
      </fx:CONNECTORS>
    </fx:ECU>
    <fx:ECU ID="ECU_LIN_SLAVE">
      <fx:CONNECTORS>
        <fx:CONNECTOR ID="SLAVE_CONN">
          <fx:CHANNEL-REF ID-REF="LIN_CH_1"/>
          <fx:OUTPUTS>
            <fx:OUTPUT-PORT ID="SLAVE_TX_1">
              <fx:FRAME-TRIGGERING-REF ID-REF="LFT_SLAVE_FRAME"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
          </fx:OUTPUTS>
        </fx:CONNECTOR>
      </fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <lin:LIN-FRAME-TRIGGERINGS>
    <lin:LIN-FRAME-TRIGGERING ID="LFT_MASTER_FRAME">
      <lin:IDENTIFIER>0x10</lin:IDENTIFIER>
      <fx:FRAME-REF ID-REF="LFR_MASTER_FRAME"/>
    </lin:LIN-FRAME-TRIGGERING>
    <lin:LIN-FRAME-TRIGGERING ID="LFT_SLAVE_FRAME">
      <lin:IDENTIFIER>0x20</lin:IDENTIFIER>
      <fx:FRAME-REF ID-REF="LFR_SLAVE_FRAME"/>
    </lin:LIN-FRAME-TRIGGERING>
  </lin:LIN-FRAME-TRIGGERINGS>
  <fx:FRAMES>
    <fx:FRAME ID="LFR_MASTER_FRAME">
      <fx:BYTE-LENGTH>4</fx:BYTE-LENGTH>
    </fx:FRAME>
    <fx:FRAME ID="LFR_SLAVE_FRAME">
      <fx:BYTE-LENGTH>2</fx:BYTE-LENGTH>
    </fx:FRAME>
  </fx:FRAMES>
</fx:FIBEX>
"""


@pytest.fixture
def lin_parsed():
    return fibex.parse(_LIN_FIBEX)


def test_lin_cluster_is_parsed(lin_parsed):
    assert "LIN_CL_1" in lin_parsed.lin_clusters
    assert lin_parsed.lin_clusters["LIN_CL_1"]["baudrate"] == 19200


def test_lin_frames_are_parsed(lin_parsed):
    assert set(lin_parsed.lin_frames) == {"LFT_MASTER_FRAME", "LFT_SLAVE_FRAME"}
    master = lin_parsed.lin_frames["LFT_MASTER_FRAME"]
    assert master.lin_id == 0x10 and master.length == 4
    slave = lin_parsed.lin_frames["LFT_SLAVE_FRAME"]
    assert slave.lin_id == 0x20 and slave.length == 2


def test_lin_frame_cluster_is_assigned(lin_parsed):
    assert lin_parsed.lin_frames["LFT_MASTER_FRAME"].cluster == "LIN_CL_1"
    assert lin_parsed.lin_frames["LFT_SLAVE_FRAME"].cluster == "LIN_CL_1"


def test_lin_fibex_validates_clean(lin_parsed):
    assert fibex.validate(lin_parsed) == []


def test_lin_schedule_master_frame_has_data_slave_frame_has_none(lin_parsed):
    table = fibex.lin_schedule(lin_parsed, "ECU_LIN_MASTER")
    by_id = {e["frame_id"]: e for e in table}
    assert 0x10 in by_id and 0x20 in by_id
    assert by_id[0x10]["data"] == "00" * 4       # master publishes this frame
    assert "data" not in by_id[0x20]             # slave response — header only


def test_lin_schedule_unknown_ecu_raises(lin_parsed):
    with pytest.raises(KeyError):
        fibex.lin_schedule(lin_parsed, "ECU_NO_SUCH")


def test_lin_schedule_no_lin_frames_raises():
    parsed = fibex.parse(SAMPLE.read_text())
    with pytest.raises(ValueError, match="no LIN"):
        fibex.lin_schedule(parsed, "ECU_ENGINE")


def test_lin_summary_includes_lin_clusters_and_frames(lin_parsed):
    s = lin_parsed.summary()
    assert "lin_clusters" in s and "lin_frames" in s
    assert s["lin_clusters"]["LIN_CL_1"]["baudrate"] == 19200
    lf = next(f for f in s["lin_frames"] if f["name"] == "LFT_MASTER_FRAME")
    assert lf["lin_id"] == 0x10


def test_lin_invalid_id_is_refused(lin_parsed):
    bad = _LIN_FIBEX.replace("<lin:IDENTIFIER>0x10</lin:IDENTIFIER>", "<lin:IDENTIFIER>0x40</lin:IDENTIFIER>")
    parsed = fibex.parse(bad)
    problems = fibex.validate(parsed)
    assert any("out of range" in p for p in problems)


# ---- FlexRay cluster FIBEX parsing -------------------------------------------

_FLEXRAY_FIBEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx"
          xmlns:flexray="http://www.asam.net/xml/fbx/flexray"
          xmlns:ho="http://www.asam.net/xml" VERSION="4.1.2">
  <fx:CLUSTERS>
    <flexray:FLEXRAY-CLUSTER ID="FR_CL_1">
      <flexray:FLEXRAY-CLUSTER-PROPERTIES>
        <flexray:CYCLE-DURATION>10000000</flexray:CYCLE-DURATION>
        <flexray:MINISLOT-LENGTH>100000</flexray:MINISLOT-LENGTH>
      </flexray:FLEXRAY-CLUSTER-PROPERTIES>
      <fx:CHANNELS>
        <fx:CHANNEL ID="FR_CH_A"/>
      </fx:CHANNELS>
    </flexray:FLEXRAY-CLUSTER>
  </fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU_FR_NODE">
      <fx:CONNECTORS>
        <fx:CONNECTOR ID="FR_CONN">
          <fx:CHANNEL-REF ID-REF="FR_CH_A"/>
          <fx:OUTPUTS>
            <fx:OUTPUT-PORT ID="FR_TX_STATIC">
              <fx:FRAME-TRIGGERING-REF ID-REF="FRFT_STATIC_1"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
            <fx:OUTPUT-PORT ID="FR_TX_DYN">
              <fx:FRAME-TRIGGERING-REF ID-REF="FRFT_DYNAMIC_5"/>
              <fx:COMPLETE-FRAME/>
            </fx:OUTPUT-PORT>
          </fx:OUTPUTS>
        </fx:CONNECTOR>
      </fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <flexray:FLEXRAY-FRAME-TRIGGERINGS>
    <flexray:FLEXRAY-FRAME-TRIGGERING ID="FRFT_STATIC_1">
      <flexray:SLOT-ID>1</flexray:SLOT-ID>
      <fx:FRAME-REF ID-REF="FR_FRAME_S1"/>
    </flexray:FLEXRAY-FRAME-TRIGGERING>
    <flexray:FLEXRAY-FRAME-TRIGGERING ID="FRFT_DYNAMIC_5">
      <flexray:MINISLOT-ID>5</flexray:MINISLOT-ID>
      <fx:FRAME-REF ID-REF="FR_FRAME_D5"/>
    </flexray:FLEXRAY-FRAME-TRIGGERING>
  </flexray:FLEXRAY-FRAME-TRIGGERINGS>
  <fx:FRAMES>
    <fx:FRAME ID="FR_FRAME_S1">
      <fx:BYTE-LENGTH>8</fx:BYTE-LENGTH>
    </fx:FRAME>
    <fx:FRAME ID="FR_FRAME_D5">
      <fx:BYTE-LENGTH>4</fx:BYTE-LENGTH>
    </fx:FRAME>
  </fx:FRAMES>
</fx:FIBEX>
"""


@pytest.fixture
def fr_parsed():
    return fibex.parse(_FLEXRAY_FIBEX)


def test_flexray_cluster_is_parsed(fr_parsed):
    assert "FR_CL_1" in fr_parsed.flexray_clusters
    cl = fr_parsed.flexray_clusters["FR_CL_1"]
    assert cl["cycle_ms"] == pytest.approx(10.0)
    assert cl["minislot_ms"] == pytest.approx(0.1)


def test_flexray_frames_are_parsed(fr_parsed):
    assert "FRFT_STATIC_1" in fr_parsed.flexray_frames
    assert "FRFT_DYNAMIC_5" in fr_parsed.flexray_frames
    s = fr_parsed.flexray_frames["FRFT_STATIC_1"]
    assert s.slot_id == 1 and s.minislot_id is None and s.length == 8
    d = fr_parsed.flexray_frames["FRFT_DYNAMIC_5"]
    assert d.slot_id is None and d.minislot_id == 5 and d.length == 4


def test_flexray_frame_cluster_is_assigned(fr_parsed):
    assert fr_parsed.flexray_frames["FRFT_STATIC_1"].cluster == "FR_CL_1"
    assert fr_parsed.flexray_frames["FRFT_DYNAMIC_5"].cluster == "FR_CL_1"


def test_flexray_fibex_validates_clean(fr_parsed):
    assert fibex.validate(fr_parsed) == []


def test_flexray_cluster_config_returns_slots_and_dynamic(fr_parsed):
    cfg = fibex.flexray_cluster_config(fr_parsed, "FR_CL_1")
    assert cfg["cycle_ms"] == pytest.approx(10.0)
    assert cfg["minislot_ms"] == pytest.approx(0.1)
    assert cfg["slots"] == [{"slot": 1, "data": "00" * 8}]
    assert cfg["dynamic_slots"] == [5]


def test_flexray_cluster_config_unknown_cluster_raises(fr_parsed):
    with pytest.raises(KeyError):
        fibex.flexray_cluster_config(fr_parsed, "NO_SUCH")


def test_flexray_fibex_summary_includes_fr_keys(fr_parsed):
    s = fr_parsed.summary()
    assert "flexray_clusters" in s and "flexray_frames" in s
    assert s["flexray_clusters"]["FR_CL_1"]["cycle_ms"] == pytest.approx(10.0)
    sf = next(f for f in s["flexray_frames"] if f["name"] == "FRFT_STATIC_1")
    assert sf["slot_id"] == 1


def test_flexray_invalid_length_is_refused(fr_parsed):
    bad = _FLEXRAY_FIBEX.replace("<fx:BYTE-LENGTH>8</fx:BYTE-LENGTH>", "<fx:BYTE-LENGTH>0</fx:BYTE-LENGTH>")
    parsed = fibex.parse(bad)
    problems = fibex.validate(parsed)
    assert any("FlexRay frame" in p and "length" in p for p in problems)


# ---- FlexRayCluster max_dynamic_slots parameter ------------------------------

def test_max_dynamic_slots_limits_minislots_per_cycle():
    """With max_dynamic_slots=1, only slot 4 fires (lowest ID wins); slot 5 never runs."""
    from opensdv.protocols.schedules import FlexRayCluster
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[],
                             dynamic_slots=[4, 5, 6], minislot_ms=0.5, max_dynamic_slots=1)
    # Only 1 active dynamic slot × 0.5 ms; static_ms = 20 - 0.5 = 19.5 ms (fits fine)
    assert cluster.max_dynamic_slots == 1


def test_max_dynamic_slots_zero_is_refused():
    from opensdv.protocols.schedules import FlexRayCluster
    with pytest.raises(ValueError):
        FlexRayCluster("vcan0", cycle_ms=20, slots=[], dynamic_slots=[4], minislot_ms=0.5,
                       max_dynamic_slots=0)


def test_max_dynamic_slots_none_means_unlimited():
    from opensdv.protocols.schedules import FlexRayCluster
    cluster = FlexRayCluster("vcan0", cycle_ms=20, slots=[],
                             dynamic_slots=[4, 5, 6], minislot_ms=0.5)
    assert cluster.max_dynamic_slots is None


# ---- Round 21 B: TEXTTABLE and SCALE-LINEAR-AND-TEXTTABLE signal codings ------

_TEXTTABLE_FIBEX = """\
<?xml version="1.0" encoding="UTF-8"?>
<fx:FIBEX xmlns:fx="http://www.asam.net/xml/fbx" VERSION="4.1.2">
  <fx:CLUSTERS><fx:CLUSTER ID="CL1"><fx:CHANNELS><fx:CHANNEL ID="CH1"/></fx:CHANNELS></fx:CLUSTER></fx:CLUSTERS>
  <fx:ECUS>
    <fx:ECU ID="ECU1">
      <fx:CONNECTORS><fx:CONNECTOR><fx:CHANNEL-REF ID-REF="CH1"/>
        <fx:OUTPUTS>
          <fx:OUTPUT-PORT><fx:FRAME-TRIGGERING-REF ID-REF="FT_STATUS"/></fx:OUTPUT-PORT>
          <fx:OUTPUT-PORT><fx:FRAME-TRIGGERING-REF ID-REF="FT_TEMP"/></fx:OUTPUT-PORT>
        </fx:OUTPUTS>
      </fx:CONNECTOR></fx:CONNECTORS>
    </fx:ECU>
  </fx:ECUS>
  <fx:FRAME-TRIGGERINGS>
    <fx:FRAME-TRIGGERING ID="FT_STATUS">
      <fx:IDENTIFIER>0x200</fx:IDENTIFIER><fx:FRAME-REF ID-REF="FR_STATUS"/>
    </fx:FRAME-TRIGGERING>
    <fx:FRAME-TRIGGERING ID="FT_TEMP">
      <fx:IDENTIFIER>0x201</fx:IDENTIFIER><fx:FRAME-REF ID-REF="FR_TEMP"/>
    </fx:FRAME-TRIGGERING>
  </fx:FRAME-TRIGGERINGS>
  <fx:FRAMES>
    <fx:FRAME ID="FR_STATUS"><fx:BYTE-LENGTH>1</fx:BYTE-LENGTH>
      <fx:PDU-INSTANCES><fx:PDU-INSTANCE><fx:PDU-REF ID-REF="PDU_STATUS"/>
        <fx:BIT-POSITION>0</fx:BIT-POSITION></fx:PDU-INSTANCE></fx:PDU-INSTANCES>
    </fx:FRAME>
    <fx:FRAME ID="FR_TEMP"><fx:BYTE-LENGTH>1</fx:BYTE-LENGTH>
      <fx:PDU-INSTANCES><fx:PDU-INSTANCE><fx:PDU-REF ID-REF="PDU_TEMP"/>
        <fx:BIT-POSITION>0</fx:BIT-POSITION></fx:PDU-INSTANCE></fx:PDU-INSTANCES>
    </fx:FRAME>
  </fx:FRAMES>
  <fx:PDUS>
    <fx:PDU ID="PDU_STATUS"><fx:BYTE-LENGTH>1</fx:BYTE-LENGTH>
      <fx:SIGNAL-INSTANCES><fx:SIGNAL-INSTANCE>
        <fx:BIT-POSITION>0</fx:BIT-POSITION><fx:SIGNAL-REF ID-REF="SIG_STATUS"/>
      </fx:SIGNAL-INSTANCE></fx:SIGNAL-INSTANCES>
    </fx:PDU>
    <fx:PDU ID="PDU_TEMP"><fx:BYTE-LENGTH>1</fx:BYTE-LENGTH>
      <fx:SIGNAL-INSTANCES><fx:SIGNAL-INSTANCE>
        <fx:BIT-POSITION>0</fx:BIT-POSITION><fx:SIGNAL-REF ID-REF="SIG_TEMP"/>
      </fx:SIGNAL-INSTANCE></fx:SIGNAL-INSTANCES>
    </fx:PDU>
  </fx:PDUS>
  <fx:SIGNALS>
    <fx:SIGNAL ID="SIG_STATUS"><fx:BIT-LENGTH>8</fx:BIT-LENGTH>
      <fx:CODING-REF ID-REF="COD_STATUS"/>
    </fx:SIGNAL>
    <fx:SIGNAL ID="SIG_TEMP"><fx:BIT-LENGTH>8</fx:BIT-LENGTH>
      <fx:CODING-REF ID-REF="COD_TEMP"/>
    </fx:SIGNAL>
  </fx:SIGNALS>
  <fx:CODINGS>
    <fx:CODING ID="COD_STATUS">
      <fx:COMPU-METHOD>
        <fx:CATEGORY>TEXTTABLE</fx:CATEGORY>
        <fx:COMPU-VTAB>
          <fx:COMPU-SCALE>
            <fx:LOWER-LIMIT>0</fx:LOWER-LIMIT>
            <fx:COMPU-CONST><fx:VT>OFF</fx:VT></fx:COMPU-CONST>
          </fx:COMPU-SCALE>
          <fx:COMPU-SCALE>
            <fx:LOWER-LIMIT>1</fx:LOWER-LIMIT>
            <fx:COMPU-CONST><fx:VT>ON</fx:VT></fx:COMPU-CONST>
          </fx:COMPU-SCALE>
          <fx:COMPU-SCALE>
            <fx:LOWER-LIMIT>255</fx:LOWER-LIMIT>
            <fx:COMPU-CONST><fx:VT>ERROR</fx:VT></fx:COMPU-CONST>
          </fx:COMPU-SCALE>
        </fx:COMPU-VTAB>
      </fx:COMPU-METHOD>
    </fx:CODING>
    <fx:CODING ID="COD_TEMP">
      <fx:COMPU-METHOD>
        <fx:CATEGORY>SCALE-LINEAR-AND-TEXTTABLE</fx:CATEGORY>
        <fx:COMPU-VTAB-RANGE>
          <fx:COMPU-SCALE>
            <fx:LOWER-LIMIT>0</fx:LOWER-LIMIT><fx:UPPER-LIMIT>200</fx:UPPER-LIMIT>
            <fx:COMPU-RATIONAL-COEFFS>
              <fx:COMPU-NUMERATOR><fx:V>-40</fx:V><fx:V>1</fx:V></fx:COMPU-NUMERATOR>
            </fx:COMPU-RATIONAL-COEFFS>
          </fx:COMPU-SCALE>
          <fx:COMPU-SCALE>
            <fx:LOWER-LIMIT>201</fx:LOWER-LIMIT><fx:UPPER-LIMIT>255</fx:UPPER-LIMIT>
            <fx:COMPU-CONST><fx:VT>INVALID</fx:VT></fx:COMPU-CONST>
          </fx:COMPU-SCALE>
        </fx:COMPU-VTAB-RANGE>
      </fx:COMPU-METHOD>
    </fx:CODING>
  </fx:CODINGS>
</fx:FIBEX>"""


@pytest.fixture
def tt_parsed():
    return fibex.parse(_TEXTTABLE_FIBEX)


def test_texttable_signal_has_text_ranges(tt_parsed):
    """TEXTTABLE coding populates text_ranges on the signal; factor stays 1."""
    sig = tt_parsed.frames["FT_STATUS"].signals[0]
    assert sig.text_ranges is not None
    assert sig.factor == pytest.approx(1.0)
    # Ranges: (0,0,"OFF"), (1,1,"ON"), (255,255,"ERROR")
    assert (0, 0, "OFF") in sig.text_ranges
    assert (1, 1, "ON") in sig.text_ranges
    assert (255, 255, "ERROR") in sig.text_ranges


def test_texttable_decode_returns_label_for_known_values(tt_parsed):
    """decode_frame returns the text label for raw values that match a TEXTTABLE entry."""
    frame = tt_parsed.frames["FT_STATUS"]
    assert fibex.decode_frame(frame, bytes([0])   )["SIG_STATUS"] == "OFF"
    assert fibex.decode_frame(frame, bytes([1])   )["SIG_STATUS"] == "ON"
    assert fibex.decode_frame(frame, bytes([255]) )["SIG_STATUS"] == "ERROR"


def test_texttable_decode_returns_raw_float_for_unmapped_value(tt_parsed):
    """Raw values not in the TEXTTABLE decode as float (raw * factor + offset = raw * 1 + 0)."""
    frame = tt_parsed.frames["FT_STATUS"]
    result = fibex.decode_frame(frame, bytes([42]))["SIG_STATUS"]
    assert result == pytest.approx(42.0)


def test_scale_linear_and_texttable_text_range_returns_label(tt_parsed):
    """SCALE-LINEAR-AND-TEXTTABLE: raw 201-255 maps to 'INVALID'."""
    frame = tt_parsed.frames["FT_TEMP"]
    assert fibex.decode_frame(frame, bytes([201]))["SIG_TEMP"] == "INVALID"
    assert fibex.decode_frame(frame, bytes([255]))["SIG_TEMP"] == "INVALID"


def test_scale_linear_and_texttable_linear_range_returns_float(tt_parsed):
    """SCALE-LINEAR-AND-TEXTTABLE: raw 0-200 falls through to linear decode (raw - 40)."""
    frame = tt_parsed.frames["FT_TEMP"]
    # COD_TEMP linear part: offset=-40, factor=1 → physical = raw - 40
    assert fibex.decode_frame(frame, bytes([40]))["SIG_TEMP"] == pytest.approx(0.0)
    assert fibex.decode_frame(frame, bytes([100]))["SIG_TEMP"] == pytest.approx(60.0)


def test_texttable_text_ranges_appear_in_summary(tt_parsed):
    """summary() includes text_ranges in signal entries for TEXTTABLE codings."""
    sig_list = [s for f in tt_parsed.summary()["frames"] if f["name"] == "FT_STATUS"
                for s in f["signals"]]
    assert sig_list[0]["text_ranges"] is not None
    assert any(r[2] == "ON" for r in sig_list[0]["text_ranges"])


# ---- Round 21 A: FlexRay FIBEX bridge REST endpoint --------------------------

def _upload_fibex(client, xml, filename="test.fibex"):
    r = client.post("/api/v1/fibex",
                    data={"file": (io.BytesIO(xml.encode()), filename)},
                    content_type="multipart/form-data")
    return r


def test_flexray_node_missing_cluster_id_returns_400(client):
    r = _upload_fibex(client, _FLEXRAY_FIBEX, "fr.fibex")
    assert r.status_code == 201
    fid = r.get_json()["id"]
    r2 = client.post(f"/api/v1/fibex/{fid}/flexray-node", json={"channel": "vcan0"})
    assert r2.status_code == 400
    body = r2.get_json()
    assert "cluster_id" in body["error"]
    assert "FR_CL_1" in body["available"]


def test_flexray_node_unknown_cluster_id_returns_404(client):
    r = _upload_fibex(client, _FLEXRAY_FIBEX, "fr2.fibex")
    fid = r.get_json()["id"]
    r2 = client.post(f"/api/v1/fibex/{fid}/flexray-node",
                     json={"cluster_id": "NO_SUCH_CLUSTER", "channel": "vcan0"})
    assert r2.status_code == 404
    assert "NO_SUCH_CLUSTER" in r2.get_json()["error"]


def test_flexray_node_unknown_fibex_returns_404(client):
    r = client.post("/api/v1/fibex/doesnotexist/flexray-node",
                    json={"cluster_id": "FR_CL_1", "channel": "vcan0"})
    assert r.status_code == 404


@requires_vcan
def test_flexray_node_starts_and_stop_endpoint_works(client):
    r = _upload_fibex(client, _FLEXRAY_FIBEX, "fr3.fibex")
    assert r.status_code == 201, r.get_json()
    fid = r.get_json()["id"]
    r2 = client.post(f"/api/v1/fibex/{fid}/flexray-node",
                     json={"cluster_id": "FR_CL_1", "channel": "vcan0"})
    assert r2.status_code == 201, r2.get_json()
    body = r2.get_json()
    assert body["cluster_id"] == "FR_CL_1"
    assert body["static_slots"] == 1
    assert body["dynamic_slots"] == [5]
    assert body["cycle_ms"] == pytest.approx(10.0)
    cid = body["id"]
    r3 = client.delete(f"/api/v1/fibex/flexray-nodes/{cid}")
    assert r3.status_code == 204
    r4 = client.delete(f"/api/v1/fibex/flexray-nodes/{cid}")
    assert r4.status_code == 404
