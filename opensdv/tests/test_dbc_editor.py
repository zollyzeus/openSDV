"""DBC editor REST API: patch/add/remove messages and signals, DBC export."""
import io
import pytest
from opensdv.web.app import create_app

SIMPLE_DBC = b"""\
VERSION ""

NS_ :

BS_:

BU_:

BO_ 256 EngineStatus: 8 ECU1
 SG_ RPM : 0|16@1+ (0.5,0) [0|8000] "rpm" Vector__XXX
 SG_ Temp : 16|8@1- (1,-40) [-40|215] "C" Vector__XXX

BO_ 512 BrakeStatus: 4 ECU2
 SG_ BrakePressure : 0|8@1+ (1,0) [0|255] "kPa" Vector__XXX

"""


@pytest.fixture
def client():
    return create_app().test_client()


@pytest.fixture
def dbc_id(client):
    r = client.post("/api/v1/dbc", data={"file": (io.BytesIO(SIMPLE_DBC), "test.dbc")})
    assert r.status_code == 201
    return r.get_json()["id"]


# ---- messages endpoint -------------------------------------------------------

def test_dbc_messages_returns_all(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/messages")
    assert r.status_code == 200
    msgs = r.get_json()["messages"]
    assert len(msgs) == 2
    names = {m["name"] for m in msgs}
    assert names == {"EngineStatus", "BrakeStatus"}


# ---- add message -------------------------------------------------------------

def test_add_message(client, dbc_id):
    r = client.post(f"/api/v1/dbc/{dbc_id}/messages",
                    json={"id": 768, "name": "TransmissionData", "dlc": 8, "sender": "TCU"})
    assert r.status_code == 201
    assert r.get_json()["name"] == "TransmissionData"
    # verify it shows up in listing
    msgs = client.get(f"/api/v1/dbc/{dbc_id}/messages").get_json()["messages"]
    assert any(m["name"] == "TransmissionData" for m in msgs)


def test_add_message_bad_request(client, dbc_id):
    r = client.post(f"/api/v1/dbc/{dbc_id}/messages", json={"id": 1})  # missing name
    assert r.status_code == 400


# ---- patch message -----------------------------------------------------------

def test_patch_message_name(client, dbc_id):
    r = client.patch(f"/api/v1/dbc/{dbc_id}/messages/256", json={"name": "EngineData"})
    assert r.status_code == 200
    assert r.get_json()["name"] == "EngineData"


def test_patch_message_dlc(client, dbc_id):
    r = client.patch(f"/api/v1/dbc/{dbc_id}/messages/256", json={"dlc": 4})
    assert r.status_code == 200
    assert r.get_json()["dlc"] == 4


def test_patch_message_unknown(client, dbc_id):
    r = client.patch(f"/api/v1/dbc/{dbc_id}/messages/9999", json={"name": "X"})
    assert r.status_code == 404


# ---- delete message ----------------------------------------------------------

def test_delete_message(client, dbc_id):
    r = client.delete(f"/api/v1/dbc/{dbc_id}/messages/512")
    assert r.status_code == 200
    msgs = client.get(f"/api/v1/dbc/{dbc_id}/messages").get_json()["messages"]
    assert all(m["id"] != 512 for m in msgs)


# ---- add / update signal -----------------------------------------------------

def test_put_signal_new(client, dbc_id):
    r = client.put(f"/api/v1/dbc/{dbc_id}/messages/256/signals/Speed",
                   json={"start": 32, "length": 16, "factor": 0.1, "offset": 0.0, "unit": "km/h"})
    assert r.status_code == 200
    sig = r.get_json()
    assert sig["name"] == "Speed"
    assert sig["unit"] == "km/h"


def test_put_signal_update_existing(client, dbc_id):
    r = client.put(f"/api/v1/dbc/{dbc_id}/messages/256/signals/RPM",
                   json={"factor": 1.0})
    assert r.status_code == 200
    assert r.get_json()["factor"] == 1.0


# ---- delete signal -----------------------------------------------------------

def test_delete_signal(client, dbc_id):
    r = client.delete(f"/api/v1/dbc/{dbc_id}/messages/256/signals/Temp")
    assert r.status_code == 200
    msgs = client.get(f"/api/v1/dbc/{dbc_id}/messages").get_json()["messages"]
    eng = next(m for m in msgs if m["id"] == 256)
    assert all(s["name"] != "Temp" for s in eng["signals"])


# ---- export ------------------------------------------------------------------

def test_export_dbc(client, dbc_id):
    r = client.get(f"/api/v1/dbc/{dbc_id}/export")
    assert r.status_code == 200
    text = r.data.decode()
    assert "BO_ 256 EngineStatus" in text
    assert "SG_ RPM" in text
    assert r.headers["Content-Disposition"].endswith(".dbc\"")
