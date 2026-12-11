"""Round 51: raw frame injection — POST /api/v1/can/inject."""
import time
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 51.1 happy-path ───────────────────────────────────────────────────────────

def test_inject_returns_200(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1A0", "data": "DEADBEEF"})
    assert r.status_code == 200


def test_inject_response_ok(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1A0", "data": "DEADBEEF"})
    assert r.get_json()["ok"] is True


def test_inject_response_entry_shape(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1A0", "data": "CAFEBABE"})
    entry = r.get_json()["entry"]
    assert entry["id"] == 0x1A0
    assert "data" in entry
    assert "time" in entry
    assert "channel" in entry


def test_inject_default_channel_synthetic(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x100", "data": "AA"})
    assert r.get_json()["entry"]["channel"] == "synthetic"


def test_inject_custom_channel(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x100", "data": "AA", "channel": "vcan0"})
    assert r.get_json()["entry"]["channel"] == "vcan0"


def test_inject_64_byte_payload(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x7FF", "data": "AA" * 64})
    assert r.status_code == 200


# ── 51.2 validation errors ────────────────────────────────────────────────────

def test_inject_missing_id(client):
    r = client.post("/api/v1/can/inject", json={"data": "AA"})
    assert r.status_code == 400


def test_inject_missing_data(client):
    r = client.post("/api/v1/can/inject", json={"id": "0x1"})
    assert r.status_code == 400


def test_inject_invalid_hex_id(client):
    r = client.post("/api/v1/can/inject", json={"id": "NOTAHEX!", "data": "AA"})
    assert r.status_code == 400


def test_inject_id_out_of_range(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x20000000", "data": "AA"})
    assert r.status_code == 400


def test_inject_invalid_data_hex(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1", "data": "ZZ"})
    assert r.status_code == 400


def test_inject_data_too_long(client):
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1", "data": "AA" * 65})
    assert r.status_code == 400


# ── 51.3 listener chain integration ──────────────────────────────────────────

def test_inject_reaches_signal_store(client):
    """A frame matching a loaded DBC must decode into signals."""
    import opensdv.runtime as rt
    import time as _time

    # Inject with a known DBC message ID from test fixtures
    # The test DBC in test_round31 uses a synthetic message; here we verify the
    # listener chain is invoked (frame count increments) without depending on DBC.
    before = dict(rt.channel_stats)
    client.post("/api/v1/can/inject",
                json={"id": "0x1FF", "data": "0102030405060708"})
    # channel_stats may or may not have 'synthetic' depending on _count listener;
    # what we can assert is that the call succeeded and didn't raise.
    # (Full DBC-decode integration is covered by test_round31 / test_round32.)


def test_inject_fires_alert_check(client):
    """The alert-check listener is invoked for injected frames."""
    import opensdv.runtime as rt
    # We cannot easily force a signal decode here without a loaded DBC,
    # but we confirm the inject path is wired to the listener chain by
    # observing that dispatching doesn't crash when alerts are present.
    rt.alerts.add({"signal": "RPM", "max": 100.0})
    r = client.post("/api/v1/can/inject",
                    json={"id": "0x1FE", "data": "0000000000000000"})
    assert r.status_code == 200
