"""Round 57: recording CSV export — to_csv_filtered, GET /can/recording/export.csv."""
import time
import pytest
from opensdv.core.recording import SignalRecorder


# ── 57.1 SignalRecorder.to_csv_filtered ───────────────────────────────────────

def _recorder_with_rows():
    rec = SignalRecorder()
    now = time.time()
    rec._rows = [
        (now - 10, "RPM",   1000.0, "rpm"),
        (now - 5,  "SPEED", 60.0,   "km/h"),
        (now - 2,  "RPM",   2000.0, "rpm"),
        (now - 1,  "TEMP",  85.0,   "°C"),
    ]
    return rec, now


def test_filtered_csv_header():
    rec, _ = _recorder_with_rows()
    csv = rec.to_csv_filtered()
    assert csv.splitlines()[0] == "time,signal,value"


def test_filtered_csv_all_rows():
    rec, _ = _recorder_with_rows()
    lines = [l for l in rec.to_csv_filtered().splitlines() if l and l != "time,signal,value"]
    assert len(lines) == 4


def test_filtered_csv_since():
    rec, now = _recorder_with_rows()
    lines = [l for l in rec.to_csv_filtered(since=now - 3).splitlines()
             if l and not l.startswith("time")]
    assert len(lines) == 2  # only rows at now-2 and now-1


def test_filtered_csv_signals_filter():
    rec, _ = _recorder_with_rows()
    lines = [l for l in rec.to_csv_filtered(signals={"RPM"}).splitlines()
             if l and not l.startswith("time")]
    assert len(lines) == 2
    assert all("RPM" in l for l in lines)


def test_filtered_csv_since_and_signals():
    rec, now = _recorder_with_rows()
    lines = [l for l in rec.to_csv_filtered(since=now - 3, signals={"RPM"}).splitlines()
             if l and not l.startswith("time")]
    assert len(lines) == 1
    assert "RPM" in lines[0]


def test_filtered_csv_empty_result():
    rec, _ = _recorder_with_rows()
    lines = [l for l in rec.to_csv_filtered(signals={"NOPE"}).splitlines()
             if l and not l.startswith("time")]
    assert lines == []


def test_filtered_csv_format_matches_replay_parser():
    """Output must be parseable by SignalReplay's _parse_csv."""
    from opensdv.core.signal_replay import _parse_csv
    rec, _ = _recorder_with_rows()
    csv_text = rec.to_csv_filtered()
    rows = _parse_csv(csv_text)
    assert len(rows) == 4
    assert all(len(r) == 3 for r in rows)


# ── 57.2 REST endpoint ────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _seed_recording(n=3):
    import opensdv.runtime as rt
    rt.recording.start()
    now = time.time()
    for i in range(n):
        rt.recording._rows.append((now - (n - i), f"SIG{i}", float(i * 10), ""))
    rt.recording.stop()


def test_export_csv_200(client):
    _seed_recording()
    r = client.get("/api/v1/can/recording/export.csv")
    assert r.status_code == 200


def test_export_csv_content_type(client):
    _seed_recording()
    r = client.get("/api/v1/can/recording/export.csv")
    assert "text/csv" in r.content_type


def test_export_csv_has_header(client):
    _seed_recording()
    r = client.get("/api/v1/can/recording/export.csv")
    assert r.data.decode().startswith("time,signal,value")


def test_export_csv_since_param(client):
    import opensdv.runtime as rt
    rt.recording._rows.clear()
    now = time.time()
    rt.recording._rows.append((now - 100, "OLD_SIG", 1.0, ""))
    rt.recording._rows.append((now - 1,   "NEW_SIG", 2.0, ""))
    r = client.get(f"/api/v1/can/recording/export.csv?since={now - 5}")
    lines = [l for l in r.data.decode().splitlines() if l and not l.startswith("time")]
    assert len(lines) == 1
    assert "NEW_SIG" in lines[0]


def test_export_csv_signals_param(client):
    import opensdv.runtime as rt
    rt.recording._rows.clear()
    now = time.time()
    rt.recording._rows.append((now - 1, "ALPHA", 1.0, ""))
    rt.recording._rows.append((now - 1, "BETA",  2.0, ""))
    r = client.get("/api/v1/can/recording/export.csv?signals=ALPHA")
    lines = [l for l in r.data.decode().splitlines() if l and not l.startswith("time")]
    assert len(lines) == 1
    assert "ALPHA" in lines[0]


def test_export_csv_bad_since_400(client):
    r = client.get("/api/v1/can/recording/export.csv?since=notanumber")
    assert r.status_code == 400


def test_export_csv_content_disposition(client):
    _seed_recording()
    r = client.get("/api/v1/can/recording/export.csv")
    assert "attachment" in r.headers.get("Content-Disposition", "")
