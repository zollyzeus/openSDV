"""Round 107: ARXML signal maps REST."""
import io
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


_MINIMAL_ARXML = b"""<?xml version="1.0" encoding="UTF-8"?>
<AUTOSAR xmlns="http://autosar.org/schema/r4.0">
  <AR-PACKAGES>
    <AR-PACKAGE>
      <SHORT-NAME>Comm</SHORT-NAME>
      <ELEMENTS>
        <CAN-CLUSTER>
          <SHORT-NAME>PT_CAN</SHORT-NAME>
          <BAUDRATE>500000</BAUDRATE>
        </CAN-CLUSTER>
        <I-SIGNAL>
          <SHORT-NAME>EngSpeed</SHORT-NAME>
          <LENGTH>8</LENGTH>
        </I-SIGNAL>
        <I-SIGNAL-I-PDU>
          <SHORT-NAME>EngData</SHORT-NAME>
          <I-SIGNAL-TO-PDU-MAPPINGS>
            <I-SIGNAL-TO-I-PDU-MAPPING>
              <I-SIGNAL-REF>/Comm/EngSpeed</I-SIGNAL-REF>
              <START-POSITION>0</START-POSITION>
              <PACKING-BYTE-ORDER>MOST-SIGNIFICANT-BYTE-LAST</PACKING-BYTE-ORDER>
            </I-SIGNAL-TO-I-PDU-MAPPING>
          </I-SIGNAL-TO-PDU-MAPPINGS>
        </I-SIGNAL-I-PDU>
        <FRAME>
          <SHORT-NAME>EngStatus</SHORT-NAME>
          <FRAME-LENGTH>2</FRAME-LENGTH>
          <PDU-TO-FRAME-MAPPINGS>
            <PDU-TO-FRAME-MAPPING>
              <PDU-REF>/Comm/EngData</PDU-REF>
            </PDU-TO-FRAME-MAPPING>
          </PDU-TO-FRAME-MAPPINGS>
        </FRAME>
        <CAN-FRAME-TRIGGERING>
          <SHORT-NAME>EngStatus_Trigger</SHORT-NAME>
          <IDENTIFIER>0x100</IDENTIFIER>
          <FRAME-REF>/Comm/EngStatus</FRAME-REF>
        </CAN-FRAME-TRIGGERING>
      </ELEMENTS>
    </AR-PACKAGE>
  </AR-PACKAGES>
</AUTOSAR>"""


def _upload_arxml(client):
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(_MINIMAL_ARXML), "test.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


# ── 107.1 POST /arxml ─────────────────────────────────────────────────────────

def test_arxml_upload_201(client):
    r = client.post("/api/v1/arxml", data={"file": (io.BytesIO(_MINIMAL_ARXML), "test.arxml")},
                    content_type="multipart/form-data")
    assert r.status_code == 201


def test_arxml_upload_has_id(client):
    data = client.post("/api/v1/arxml", data={"file": (io.BytesIO(_MINIMAL_ARXML), "test.arxml")},
                       content_type="multipart/form-data").get_json()
    assert "id" in data


def test_arxml_upload_missing_file_400(client):
    r = client.post("/api/v1/arxml", json={})
    assert r.status_code == 400


# ── 107.2 GET /arxml/<id>/signals ─────────────────────────────────────────────

def test_arxml_signals_200(client):
    aid = _upload_arxml(client)
    r = client.get(f"/api/v1/arxml/{aid}/signals")
    assert r.status_code == 200


def test_arxml_signals_has_list(client):
    aid = _upload_arxml(client)
    data = client.get(f"/api/v1/arxml/{aid}/signals").get_json()
    assert "signals" in data
    assert "count" in data


def test_arxml_signals_404(client):
    r = client.get("/api/v1/arxml/no_such/signals")
    assert r.status_code == 404


# ── 107.3 GET /arxml/<id>/frames ──────────────────────────────────────────────

def test_arxml_frames_200(client):
    aid = _upload_arxml(client)
    r = client.get(f"/api/v1/arxml/{aid}/frames")
    assert r.status_code == 200


def test_arxml_frames_has_list(client):
    aid = _upload_arxml(client)
    data = client.get(f"/api/v1/arxml/{aid}/frames").get_json()
    assert "frames" in data
    assert "count" in data


def test_arxml_frames_404(client):
    r = client.get("/api/v1/arxml/no_such/frames")
    assert r.status_code == 404


# ── 107.4 DELETE /arxml/<id> ──────────────────────────────────────────────────

def test_arxml_delete_200(client):
    aid = _upload_arxml(client)
    r = client.delete(f"/api/v1/arxml/{aid}")
    assert r.status_code == 200


def test_arxml_delete_404(client):
    r = client.delete("/api/v1/arxml/no_such")
    assert r.status_code == 404
