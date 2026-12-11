"""Rounds 181-190: DBC advanced operations and channel stats/management."""
import pytest

DBC_CONTENT = """\
VERSION ""
NS_ :
BS_:
BU_: ECU1 ECU2

BO_ 100 EngineData: 8 ECU1
 SG_ RPM : 0|16@1+ (0.25,0) [0|16383] "rpm" ECU2
 SG_ Speed : 16|8@1+ (1,0) [0|255] "km/h" ECU2

BO_ 200 BrakeData: 4 ECU2
 SG_ BrakePressure : 0|16@1+ (0.1,0) [0|100] "bar" ECU1
"""


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def client_with_dbc(client):
    import io
    data = {"file": (io.BytesIO(DBC_CONTENT.encode()), "test.dbc")}
    r = client.post("/api/v1/dbc", data=data, content_type="multipart/form-data")
    assert r.status_code == 201, f"DBC upload failed: {r.status_code} {r.get_json()}"
    dbc_id = r.get_json()["id"]
    return client, dbc_id


# ── Round 181: global DBC signal search ───────────────────────────────────────

def test_dbc_search_missing_query(client):
    r = client.get("/api/v1/dbc/search")
    assert r.status_code == 400


def test_dbc_search_no_dbs(client):
    r = client.get("/api/v1/dbc/search?q=rpm")
    assert r.status_code == 200
    data = r.get_json()
    assert "results" in data
    assert "count" in data


def test_dbc_search_finds_signal(client_with_dbc):
    c, _dbc_id = client_with_dbc
    r = c.get("/api/v1/dbc/search?q=rpm")
    assert r.status_code == 200
    data = r.get_json()
    assert data["count"] >= 1
    assert any(res["name"].lower() == "rpm" for res in data["results"])


def test_dbc_search_type_signal_only(client_with_dbc):
    c, _dbc_id = client_with_dbc
    r = c.get("/api/v1/dbc/search?q=data&type=signal")
    assert r.status_code == 200
    results = r.get_json()["results"]
    assert all(res["type"] == "signal" for res in results)


def test_dbc_search_type_message_only(client_with_dbc):
    c, _dbc_id = client_with_dbc
    r = c.get("/api/v1/dbc/search?q=data&type=message")
    assert r.status_code == 200
    results = r.get_json()["results"]
    assert all(res["type"] == "message" for res in results)


# ── Round 182: DBC statistics ─────────────────────────────────────────────────

def test_dbc_stats_unknown(client):
    r = client.get("/api/v1/dbc/nope/stats")
    assert r.status_code == 404


def test_dbc_stats_returns_200(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.get(f"/api/v1/dbc/{dbc_id}/stats")
    assert r.status_code == 200


def test_dbc_stats_shape(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.get(f"/api/v1/dbc/{dbc_id}/stats")
    data = r.get_json()
    for key in ("dbc_id", "filename", "message_count", "signal_count", "senders", "sender_count"):
        assert key in data, f"missing key: {key}"


def test_dbc_stats_counts(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.get(f"/api/v1/dbc/{dbc_id}/stats")
    data = r.get_json()
    assert data["message_count"] == 2
    assert data["signal_count"] == 3


# ── Round 183: DBC clone ──────────────────────────────────────────────────────

def test_dbc_clone_unknown(client):
    r = client.post("/api/v1/dbc/nope/clone", json={})
    assert r.status_code == 404


def test_dbc_clone_returns_201(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.post(f"/api/v1/dbc/{dbc_id}/clone", json={"name": "cloned.dbc"})
    assert r.status_code == 201


def test_dbc_clone_new_id(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.post(f"/api/v1/dbc/{dbc_id}/clone", json={})
    new_id = r.get_json()["id"]
    assert new_id != dbc_id


def test_dbc_clone_appears_in_list(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.post(f"/api/v1/dbc/{dbc_id}/clone", json={"name": "myclone.dbc"})
    new_id = r.get_json()["id"]
    ids = [d["id"] for d in c.get("/api/v1/dbc").get_json()["databases"]]
    assert new_id in ids


# ── Round 184: DBC rename ─────────────────────────────────────────────────────

def test_dbc_rename_unknown(client):
    r = client.patch("/api/v1/dbc/nope", json={"name": "new.dbc"})
    assert r.status_code == 404


def test_dbc_rename_missing_name(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.patch(f"/api/v1/dbc/{dbc_id}", json={})
    assert r.status_code == 400


def test_dbc_rename_returns_200(client_with_dbc):
    c, dbc_id = client_with_dbc
    r = c.patch(f"/api/v1/dbc/{dbc_id}", json={"name": "renamed.dbc"})
    assert r.status_code == 200


# ── Round 185: DBC summary ────────────────────────────────────────────────────

def test_dbc_summary_returns_200(client):
    r = client.get("/api/v1/dbc/summary")
    assert r.status_code == 200


def test_dbc_summary_shape(client):
    r = client.get("/api/v1/dbc/summary")
    data = r.get_json()
    for key in ("database_count", "total_messages", "total_signals", "databases"):
        assert key in data, f"missing key: {key}"


def test_dbc_summary_counts_after_load(client_with_dbc):
    c, _dbc_id = client_with_dbc
    r = c.get("/api/v1/dbc/summary")
    data = r.get_json()
    assert data["database_count"] >= 1
    assert data["total_messages"] >= 2
    assert data["total_signals"] >= 3


# ── Round 186: channel message stats ──────────────────────────────────────────

def test_channel_stats_unknown(client):
    r = client.get("/api/v1/channels/nonexistent_xyz/stats")
    assert r.status_code == 404


def test_channel_stats_known_channel(client):
    from opensdv.runtime import channels as ch_reg
    # ensure at least one channel known to describe()
    import opensdv.core.channels as ch_mod
    ch_reg.channels["vcan0_test"] = type("T", (), {
        "_running": False, "recording": False, "frames": []
    })()
    r = client.get("/api/v1/channels/vcan0_test/stats")
    # cleanup
    ch_reg.channels.pop("vcan0_test", None)
    assert r.status_code == 200


def test_channel_stats_shape(client):
    from opensdv.runtime import channels as ch_reg
    ch_reg.channels["vcan0_stat"] = type("T", (), {
        "_running": False, "recording": False, "frames": []
    })()
    r = client.get("/api/v1/channels/vcan0_stat/stats")
    ch_reg.channels.pop("vcan0_stat", None)
    data = r.get_json()
    assert "channel" in data
    assert "fps" in data
    assert "messages" in data


# ── Round 187: channel stats reset ────────────────────────────────────────────

def test_channel_clear_stats_unknown(client):
    r = client.post("/api/v1/channels/nonexistent_xyz/clear-stats", json={})
    assert r.status_code == 404


def test_channel_clear_stats_known(client):
    from opensdv.runtime import channels as ch_reg
    ch_reg.channels["vcan0_clr"] = type("T", (), {
        "_running": False, "recording": False, "frames": []
    })()
    r = client.post("/api/v1/channels/vcan0_clr/clear-stats")
    ch_reg.channels.pop("vcan0_clr", None)
    assert r.status_code == 200
    assert r.get_json()["cleared"] is True


# ── Round 188: channel frame history ──────────────────────────────────────────

def test_channel_messages_unknown(client):
    r = client.get("/api/v1/channels/nonexistent_xyz/messages")
    assert r.status_code == 404


def test_channel_messages_known(client):
    from opensdv.runtime import channels as ch_reg
    ch_reg.channels["vcan0_hist"] = type("T", (), {
        "_running": False, "recording": False, "frames": [],
        "tail": lambda self, n: []
    })()
    r = client.get("/api/v1/channels/vcan0_hist/messages")
    ch_reg.channels.pop("vcan0_hist", None)
    assert r.status_code == 200


def test_channel_messages_shape(client):
    from opensdv.runtime import channels as ch_reg
    ch_reg.channels["vcan0_page"] = type("T", (), {
        "_running": False, "recording": False, "frames": [],
        "tail": lambda self, n: []
    })()
    r = client.get("/api/v1/channels/vcan0_page/messages?limit=10&offset=0")
    ch_reg.channels.pop("vcan0_page", None)
    data = r.get_json()
    for key in ("channel", "total", "offset", "limit", "frames"):
        assert key in data, f"missing key: {key}"


def test_channel_messages_invalid_limit(client):
    from opensdv.runtime import channels as ch_reg
    ch_reg.channels["vcan0_bad"] = type("T", (), {
        "_running": False, "recording": False, "frames": [],
        "tail": lambda self, n: []
    })()
    r = client.get("/api/v1/channels/vcan0_bad/messages?limit=abc")
    ch_reg.channels.pop("vcan0_bad", None)
    assert r.status_code == 400


# ── Round 189: channel compare ────────────────────────────────────────────────

def test_channel_compare_missing_params(client):
    r = client.get("/api/v1/channels/compare")
    assert r.status_code == 400


def test_channel_compare_returns_200(client):
    r = client.get("/api/v1/channels/compare?a=vcan0&b=vcan1")
    assert r.status_code == 200


def test_channel_compare_shape(client):
    r = client.get("/api/v1/channels/compare?a=vcan0&b=vcan1")
    data = r.get_json()
    for key in ("channel_a", "channel_b", "only_a", "only_b", "common"):
        assert key in data, f"missing key: {key}"


def test_channel_compare_missing_b(client):
    r = client.get("/api/v1/channels/compare?a=vcan0")
    assert r.status_code == 400


# ── Round 190: channels summary ───────────────────────────────────────────────

def test_channels_summary_returns_200(client):
    r = client.get("/api/v1/channels/summary")
    assert r.status_code == 200


def test_channels_summary_shape(client):
    r = client.get("/api/v1/channels/summary")
    data = r.get_json()
    assert "channels" in data
    assert "count" in data
    assert isinstance(data["channels"], list)
