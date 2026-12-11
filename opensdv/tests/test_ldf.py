"""Phase 8.3 (LDF) acceptance: a description file parses, validates (overlaps and unknown signals are
reported), packs master frames, and a schedule from the file runs on vcan0 with a slave answering the
slave-published frame."""
import io
import json
import os
import threading
import time

import pytest

from opensdv.protocols import ldf

SAMPLE = '''LIN_description_file;
LIN_protocol_version = "2.1";
LIN_speed = 19.2 kbps;
Nodes { Master: Master, 5 ms, 0.1 ms; Slaves: Slave1; }
Signals {
  EngineSpeed: 16, 0x1234, Master, Slave1;
  Gear: 4, 3, Master, Slave1;
  Temp: 8, 0, Slave1, Master;
}
Frames {
  EngineFrame: 0x10, Master, 3 { EngineSpeed, 0; Gear, 16; }
  TempFrame: 0x11, Slave1, 1 { Temp, 0; }
}
Schedule_tables { Normal { EngineFrame delay 10 ms; TempFrame delay 30 ms; } }
'''


def test_parse_and_summary():
    parsed = ldf.parse(SAMPLE)
    s = parsed.summary()
    assert s["protocol"] == "2.1" and s["speed_kbps"] == 19.2 and s["master"] == "Master"
    assert s["slaves"] == ["Slave1"] and s["signals"] == 3 and s["frames"] == 2
    assert s["schedules"] == {"Normal": 2}


def test_frame_packing_and_schedule_table():
    parsed = ldf.parse(SAMPLE)
    assert parsed.frame_bytes("EngineFrame", {"Gear": 0}).hex() == "341200"
    table = parsed.schedule_table("Normal")
    assert table[0] == {"frame_id": 0x10, "slot_ms": 10.0, "data": "341203"}
    assert table[1] == {"frame_id": 0x11, "slot_ms": 30.0}          # slave frame: a response slot


def test_validation_reports_overlap_and_unknown_names():
    bad = SAMPLE.replace("Gear, 16;", "Gear, 4;").replace("TempFrame: 0x11, Slave1, 1 { Temp, 0; }",
                                                        "TempFrame: 0x11, Slave1, 1 { Temp, 0; Nope, 0; }")
    problems = ldf.validate(ldf.parse(bad))
    assert any("overlaps" in p for p in problems)
    assert any("unknown signal Nope" in p for p in problems)


@pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")
def test_ldf_schedule_runs_with_slave_response():
    from opensdv.runtime import channels
    from opensdv.web.app import create_app
    channels.get("vcan0").start()
    client = create_app().test_client()
    r = client.post("/api/v1/lin/ldf", data={"file": (io.BytesIO(SAMPLE.encode()), "engine.ldf")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    lid = r.get_json()["id"]
    r = client.post(f"/api/v1/lin/ldf/{lid}/schedules/Normal/start", json={"slaves": True})
    assert r.status_code == 201, r.get_json()
    try:
        deadline = time.time() + 3
        responses = {}
        while time.time() < deadline and not responses:
            responses = client.get("/api/v1/lin/responses").get_json()["responses"]
            time.sleep(0.1)
        assert responses.get("0x11") == "00"                # Temp initial value from the file
    finally:
        client.delete("/api/v1/lin/schedules")
        client.delete("/api/v1/lin/slaves")
