"""Round 94: ODX/PDX diagnostic service browser."""
import io
import pytest

_ODX = """<?xml version="1.0" encoding="UTF-8"?>
<ODX MODEL-VERSION="2.2.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <DIAG-LAYER-CONTAINER>
    <BASE-VARIANTS>
      <BASE-VARIANT>
        <SHORT-NAME>TestECU</SHORT-NAME>
        <LONG-NAME>Test ECU</LONG-NAME>
        <DIAG-DATA-DICTIONARY-SPEC>
          <DATA-OBJECT-PROPS>
            <DATA-OBJECT-PROP>
              <SHORT-NAME>DOP_RPM</SHORT-NAME>
              <LONG-NAME>RPM</LONG-NAME>
              <COMPU-METHOD>
                <SHORT-NAME>CM_RPM</SHORT-NAME>
                <COMPU-CATEGORY>IDENTICAL</COMPU-CATEGORY>
              </COMPU-METHOD>
              <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT16" xsi:type="STANDARD-LENGTH-TYPE">
                <BIT-LENGTH>16</BIT-LENGTH>
              </DIAG-CODED-TYPE>
            </DATA-OBJECT-PROP>
          </DATA-OBJECT-PROPS>
        </DIAG-DATA-DICTIONARY-SPEC>
        <DIAG-COMMS>
          <DIAG-SERVICE>
            <SHORT-NAME>ReadRPM</SHORT-NAME>
            <LONG-NAME>Read RPM</LONG-NAME>
            <SDGS/>
            <REQUEST>
              <SHORT-NAME>Req_ReadRPM</SHORT-NAME>
              <PARAMS>
                <PARAM xsi:type="CODED-CONST">
                  <SHORT-NAME>ServiceID</SHORT-NAME>
                  <BYTE-POSITION>0</BYTE-POSITION>
                  <CODED-VALUE>0x22</CODED-VALUE>
                  <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT8" xsi:type="STANDARD-LENGTH-TYPE">
                    <BIT-LENGTH>8</BIT-LENGTH>
                  </DIAG-CODED-TYPE>
                </PARAM>
              </PARAMS>
            </REQUEST>
          </DIAG-SERVICE>
        </DIAG-COMMS>
      </BASE-VARIANT>
    </BASE-VARIANTS>
  </DIAG-LAYER-CONTAINER>
</ODX>
"""


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def _upload(client, content=_ODX):
    r = client.post("/api/v1/odx", json={"name": "test.odx-d", "content": content})
    assert r.status_code == 201
    return r.get_json()["id"]


# ── 94.1 POST /odx ───────────────────────────────────────────────────────────

def test_odx_upload_201(client):
    r = client.post("/api/v1/odx", json={"name": "test.odx-d", "content": _ODX})
    assert r.status_code == 201


def test_odx_upload_has_id(client):
    data = client.post("/api/v1/odx",
                       json={"name": "test.odx-d", "content": _ODX}).get_json()
    assert "id" in data
    assert data["id"].startswith("odx_")


def test_odx_upload_empty_400(client):
    r = client.post("/api/v1/odx", json={"content": ""})
    assert r.status_code == 400


# ── 94.2 GET /odx ────────────────────────────────────────────────────────────

def test_odx_list_200(client):
    r = client.get("/api/v1/odx")
    assert r.status_code == 200
    assert "databases" in r.get_json()


def test_odx_list_includes_uploaded(client):
    odx_id = _upload(client)
    data = client.get("/api/v1/odx").get_json()
    assert any(d["id"] == odx_id for d in data["databases"])


# ── 94.3 GET /odx/<id>/services ──────────────────────────────────────────────

def test_odx_services_200(client):
    odx_id = _upload(client)
    r = client.get(f"/api/v1/odx/{odx_id}/services")
    assert r.status_code == 200


def test_odx_services_count(client):
    odx_id = _upload(client)
    data = client.get(f"/api/v1/odx/{odx_id}/services").get_json()
    assert "count" in data
    assert isinstance(data["services"], list)


def test_odx_services_404(client):
    r = client.get("/api/v1/odx/no_such/services")
    assert r.status_code == 404


# ── 94.4 GET /odx/<id>/dtcs ──────────────────────────────────────────────────

def test_odx_dtcs_200(client):
    odx_id = _upload(client)
    r = client.get(f"/api/v1/odx/{odx_id}/dtcs")
    assert r.status_code == 200
    assert "dtcs" in r.get_json()


def test_odx_dtcs_404(client):
    r = client.get("/api/v1/odx/no_such/dtcs")
    assert r.status_code == 404


# ── 94.5 DELETE /odx/<id> ────────────────────────────────────────────────────

def test_odx_delete_204(client):
    odx_id = _upload(client)
    r = client.delete(f"/api/v1/odx/{odx_id}")
    assert r.status_code == 204


def test_odx_delete_404(client):
    r = client.delete("/api/v1/odx/no_such")
    assert r.status_code == 404
