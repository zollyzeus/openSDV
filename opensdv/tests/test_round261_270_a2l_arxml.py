"""Rounds 261-270: A2L database extensions and ARXML description extensions."""
import io
import pytest


A2L_TEXT = """\
/begin PROJECT TestProject ""
  /begin MODULE TestModule ""
    /begin MEASUREMENT EngineRPM FLOAT32_IEEE
      LONG_IDENTIFIER "Engine RPM"
      BIT_MASK 0xFFFF
      BYTE_ORDER MSB_LAST
      ECU_ADDRESS 0x1000
      FORMAT "%.2f"
      /begin IF_DATA ... /end IF_DATA
      /end MEASUREMENT
    /begin MEASUREMENT EngineTemp FLOAT32_IEEE
      /end MEASUREMENT
    /begin CHARACTERISTIC FuelMap VALUE
      0x2000 NO_COMPU_METHOD 0 1
      /end CHARACTERISTIC
  /end MODULE
/end PROJECT
"""

# A minimal valid A2L that the store will actually parse
A2L_SIMPLE = """\
/begin PROJECT p ""
  /begin MODULE m ""
  /end MODULE
/end PROJECT
"""

ARXML_XML = """\
<?xml version="1.0" encoding="UTF-8"?>
<AUTOSAR xmlns="http://autosar.org/schema/r4.0">
  <AR-PACKAGES>
    <AR-PACKAGE>
      <SHORT-NAME>Cluster</SHORT-NAME>
      <ELEMENTS>
        <CAN-CLUSTER>
          <SHORT-NAME>Cluster</SHORT-NAME>
          <SPEED>500000</SPEED>
        </CAN-CLUSTER>
      </ELEMENTS>
    </AR-PACKAGE>
  </AR-PACKAGES>
</AUTOSAR>
"""


@pytest.fixture
def client():
    import os
    os.environ.setdefault("OPENSDV_TEST_SETUP", "1")
    from opensdv.web.app import create_app
    return create_app().test_client()


@pytest.fixture
def a2l_id(client):
    """Upload a minimal A2L and return its id."""
    r = client.post("/api/v1/a2l",
                    data={"file": (io.BytesIO(A2L_SIMPLE.encode()), "test.a2l")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_data(as_text=True)
    return r.get_json()["id"]


@pytest.fixture
def arxml_id(client):
    """Inject a minimal ARXML description directly into the registry."""
    from opensdv.web.api_canoe import _arxml
    from opensdv.core.arxml import ArxmlDescription
    desc = ArxmlDescription()
    desc.ecus = ["Engine_ECU", "Body_ECU"]
    desc.clusters = {"MyCAN": {"speed": 500000}}
    aid = "arxml_test"
    _arxml[aid] = desc
    yield aid
    _arxml.pop(aid, None)


# ── Round 261: A2L aggregate summary ─────────────────────────────────────────

def test_a2l_aggregate_summary_returns_200(client):
    r = client.get("/api/v1/a2l/summary")
    assert r.status_code == 200


def test_a2l_aggregate_summary_shape(client):
    r = client.get("/api/v1/a2l/summary")
    data = r.get_json()
    assert "count" in data
    assert "total_variables" in data
    assert "databases" in data


def test_a2l_aggregate_summary_count(client, a2l_id):
    r = client.get("/api/v1/a2l/summary")
    assert r.get_json()["count"] >= 1


# ── Round 262: A2L get single database ───────────────────────────────────────

def test_a2l_get_unknown(client):
    r = client.get("/api/v1/a2l/no_such")
    assert r.status_code == 404


def test_a2l_get_returns_200(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}")
    assert r.status_code == 200


def test_a2l_get_shape(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}")
    data = r.get_json()
    assert "id" in data
    assert "name" in data
    assert "variable_count" in data


# ── Round 263: A2L per-database summary ──────────────────────────────────────

def test_a2l_db_summary_unknown(client):
    r = client.get("/api/v1/a2l/no_such/summary")
    assert r.status_code == 404


def test_a2l_db_summary_returns_200(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}/summary")
    assert r.status_code == 200


def test_a2l_db_summary_shape(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}/summary")
    data = r.get_json()
    for key in ("id", "name", "variable_count", "measurement_count", "characteristic_count"):
        assert key in data, f"missing key: {key}"


# ── Round 264: A2L list variables ─────────────────────────────────────────────

def test_a2l_variables_unknown(client):
    r = client.get("/api/v1/a2l/no_such/variables")
    assert r.status_code == 404


def test_a2l_variables_returns_200(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}/variables")
    assert r.status_code == 200


def test_a2l_variables_shape(client, a2l_id):
    r = client.get(f"/api/v1/a2l/{a2l_id}/variables")
    data = r.get_json()
    assert "variables" in data
    assert "count" in data
    assert isinstance(data["variables"], list)


# ── Round 265: A2L search variables ──────────────────────────────────────────

def test_a2l_search_unknown(client):
    r = client.post("/api/v1/a2l/no_such/search", json={"query": "x"})
    assert r.status_code == 404


def test_a2l_search_returns_200(client, a2l_id):
    r = client.post(f"/api/v1/a2l/{a2l_id}/search", json={"query": ""})
    assert r.status_code == 200


def test_a2l_search_shape(client, a2l_id):
    r = client.post(f"/api/v1/a2l/{a2l_id}/search", json={"query": "x"})
    data = r.get_json()
    assert "query" in data
    assert "variables" in data
    assert "measurements" in data
    assert "characteristics" in data
    assert "count" in data


# ── Round 266: ARXML list all ─────────────────────────────────────────────────

def test_arxml_list_returns_200(client):
    r = client.get("/api/v1/arxml")
    assert r.status_code == 200


def test_arxml_list_shape(client):
    r = client.get("/api/v1/arxml")
    data = r.get_json()
    assert "arxmls" in data
    assert "count" in data


def test_arxml_list_count(client, arxml_id):
    r = client.get("/api/v1/arxml")
    assert r.get_json()["count"] >= 1


# ── Round 267: ARXML aggregate summary ───────────────────────────────────────

def test_arxml_aggregate_summary_returns_200(client):
    r = client.get("/api/v1/arxml/summary")
    assert r.status_code == 200


def test_arxml_aggregate_summary_shape(client):
    r = client.get("/api/v1/arxml/summary")
    data = r.get_json()
    assert "count" in data
    assert "total_frames" in data
    assert "total_signals" in data
    assert "total_ecus" in data


def test_arxml_aggregate_summary_ecus(client, arxml_id):
    r = client.get("/api/v1/arxml/summary")
    assert r.get_json()["total_ecus"] >= 2


# ── Round 268: ARXML get single description ───────────────────────────────────

def test_arxml_get_unknown(client):
    r = client.get("/api/v1/arxml/no_such")
    assert r.status_code == 404


def test_arxml_get_returns_200(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}")
    assert r.status_code == 200


def test_arxml_get_shape(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}")
    data = r.get_json()
    assert "id" in data
    assert "ecus" in data
    assert "frames" in data


# ── Round 269: ARXML per-description summary ──────────────────────────────────

def test_arxml_desc_summary_unknown(client):
    r = client.get("/api/v1/arxml/no_such/summary")
    assert r.status_code == 404


def test_arxml_desc_summary_returns_200(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/summary")
    assert r.status_code == 200


def test_arxml_desc_summary_shape(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/summary")
    data = r.get_json()
    for key in ("id", "ecu_count", "frame_count", "signal_count", "cluster_count", "has_sender_mapping"):
        assert key in data, f"missing key: {key}"


def test_arxml_desc_summary_ecu_count(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/summary")
    assert r.get_json()["ecu_count"] == 2


# ── Round 270: ARXML list ECUs ────────────────────────────────────────────────

def test_arxml_ecus_unknown(client):
    r = client.get("/api/v1/arxml/no_such/ecus")
    assert r.status_code == 404


def test_arxml_ecus_returns_200(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/ecus")
    assert r.status_code == 200


def test_arxml_ecus_shape(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/ecus")
    data = r.get_json()
    assert "ecus" in data
    assert "count" in data


def test_arxml_ecus_lists_both(client, arxml_id):
    r = client.get(f"/api/v1/arxml/{arxml_id}/ecus")
    ecus = r.get_json()["ecus"]
    assert "Engine_ECU" in ecus
    assert "Body_ECU" in ecus
