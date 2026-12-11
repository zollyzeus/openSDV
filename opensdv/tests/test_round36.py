"""Round 36: signal recording and CSV export."""
import csv
import io
import time
import pytest

from opensdv.core.recording import SignalRecorder


# ---- 36.1 SignalRecorder state transitions ----------------------------------

def test_initial_state_idle():
    r = SignalRecorder()
    assert r.state == "idle"


def test_start_sets_recording():
    r = SignalRecorder()
    r.start()
    assert r.state == "recording"


def test_stop_returns_to_idle():
    r = SignalRecorder()
    r.start()
    r.stop()
    assert r.state == "idle"


def test_start_clears_previous_rows():
    r = SignalRecorder()
    r.start()
    r.record_entry({"signals": {"RPM": 3000.0}, "time": time.time()})
    r.stop()
    assert r.row_count() == 1
    r.start()
    assert r.row_count() == 0


# ---- 36.2 signal filtering --------------------------------------------------

def test_record_all_signals_when_no_filter():
    r = SignalRecorder()
    r.start()
    r.record_entry({"signals": {"RPM": 3000.0, "SPEED": 120.0}, "time": time.time()})
    assert r.row_count() == 2


def test_record_only_selected_signals():
    r = SignalRecorder()
    r.start(["RPM"])
    r.record_entry({"signals": {"RPM": 3000.0, "SPEED": 120.0}, "time": time.time()})
    assert r.row_count() == 1


def test_no_recording_when_idle():
    r = SignalRecorder()
    r.record_entry({"signals": {"RPM": 3000.0}, "time": time.time()})
    assert r.row_count() == 0


def test_no_recording_after_stop():
    r = SignalRecorder()
    r.start()
    r.stop()
    r.record_entry({"signals": {"RPM": 3000.0}, "time": time.time()})
    assert r.row_count() == 0


def test_entry_without_signals_ignored():
    r = SignalRecorder()
    r.start()
    r.record_entry({"time": time.time()})  # no 'signals' key
    assert r.row_count() == 0


# ---- 36.3 status ------------------------------------------------------------

def test_status_idle():
    s = SignalRecorder().status()
    assert s["state"] == "idle"
    assert s["rows"] == 0
    assert s["started"] is None


def test_status_recording_with_filter():
    r = SignalRecorder()
    r.start(["RPM", "SPEED"])
    s = r.status()
    assert s["state"] == "recording"
    assert s["signals"] == ["RPM", "SPEED"]


def test_status_recording_all_signals():
    r = SignalRecorder()
    r.start()
    assert r.status()["signals"] is None


def test_status_row_count_increments():
    r = SignalRecorder()
    r.start()
    for _ in range(5):
        r.record_entry({"signals": {"RPM": 1.0}, "time": time.time()})
    assert r.status()["rows"] == 5


# ---- 36.4 CSV export --------------------------------------------------------

def test_to_csv_headers():
    r = SignalRecorder()
    rows = list(csv.reader(io.StringIO(r.to_csv())))
    assert rows[0] == ["time", "signal", "value"]


def test_to_csv_data_rows():
    r = SignalRecorder()
    r.start()
    ts = time.time()
    r.record_entry({"signals": {"RPM": 3000.0, "SPEED": 120.5}, "time": ts})
    r.stop()
    rows = list(csv.reader(io.StringIO(r.to_csv())))
    signals = {row[1]: float(row[2]) for row in rows[1:]}
    assert signals["RPM"] == 3000.0
    assert signals["SPEED"] == 120.5


def test_to_csv_empty_when_no_data():
    r = SignalRecorder()
    rows = list(csv.reader(io.StringIO(r.to_csv())))
    assert rows == [["time", "signal", "value"]]


# ---- 36.5 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_recording_status_idle(client):
    r = client.get("/api/v1/can/recording/status")
    assert r.status_code == 200
    assert r.get_json()["state"] == "idle"


def test_start_recording(client):
    r = client.post("/api/v1/can/recording/start",
                    json={}, content_type="application/json")
    assert r.status_code == 200
    assert r.get_json()["state"] == "recording"
    # cleanup
    client.post("/api/v1/can/recording/stop")


def test_start_recording_with_signals(client):
    r = client.post("/api/v1/can/recording/start",
                    json={"signals": ["RPM"]}, content_type="application/json")
    assert r.status_code == 200
    body = r.get_json()
    assert body["state"] == "recording"
    assert body["signals"] == ["RPM"]
    client.post("/api/v1/can/recording/stop")


def test_start_recording_invalid_signals(client):
    r = client.post("/api/v1/can/recording/start",
                    json={"signals": "RPM"}, content_type="application/json")
    assert r.status_code == 400


def test_stop_recording(client):
    client.post("/api/v1/can/recording/start", json={}, content_type="application/json")
    r = client.post("/api/v1/can/recording/stop")
    assert r.status_code == 200
    assert r.get_json()["state"] == "idle"


def test_download_csv_content_type(client):
    r = client.get("/api/v1/can/recording/download")
    assert r.status_code == 200
    assert "csv" in r.content_type or "text" in r.content_type


def test_download_csv_has_header(client):
    r = client.get("/api/v1/can/recording/download")
    first_line = r.data.decode().splitlines()[0]
    assert first_line == "time,signal,value"


def test_recording_requires_auth(client):
    from opensdv.web.app import create_app
    bare = create_app().test_client()
    r = bare.post("/api/v1/can/recording/start",
                  json={}, headers={"Authorization": "Bearer invalid"})
    assert r.status_code in (401, 403)
