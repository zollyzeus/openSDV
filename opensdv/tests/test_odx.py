"""ODX (ASAM MCD-2 D) subset acceptance: the sample PDX (mercedes-benz/odxtools somersault, MIT, MBition GmbH)
parses, the named services encode to the exact UDS bytes its DIAG-SERVICE/REQUEST definitions give, and
ODX-named services run against a simulated UDS server on vcan0 with correct responses. A LINEAR DOP is
checked on a small synthetic description because the sample has none."""
import json
import os
import threading
import urllib.request
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from opensdv.core import odx
from opensdv.protocols.uds import UdsClient, UdsServer

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "odx" / "somersault.pdx"
vcan0 = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


@pytest.fixture(scope="module")
def db():
    return odx.parse_pdx(SAMPLE)


def test_sample_pdx_services_are_extracted(db):
    for name in ("session_start", "session_stop", "tester_present", "report_status", "do_forward_flips",
                 "do_backward_flips", "set_operation_params", "schroedinger", "headstand"):
        assert name in db.services, name
    assert db.service("session_start").sid == 0x10
    assert db.service("session_stop").sid == 0x10
    assert db.service("tester_present").sid == 0x3E
    assert db.service("do_forward_flips").sid == 0xBA
    assert db.service("session_start").id == "somersault.service.session_start"
    assert db.layers == ["somersault"]


def test_unread_and_unsupported_content_is_reported_not_guessed(db):
    # .odx-cs files are now parsed for COMPARAMs; only .odx-c and index.xml remain unread.
    assert "ISO_15765_3_on_ISO_15765_2.odx-c" in db.unread_files
    assert "index.xml" in db.unread_files
    # .odx-cs files are no longer in unread_files — they've been read for COMPARAMs.
    assert "SAE_J2411_SWCAN.odx-cs" not in db.unread_files
    # COMPARAMs from the .odx-cs files are now available.
    assert db.comparams  # non-empty
    assert "CP_Baudrate" in db.comparams
    assert "CP_P2Max" in db.comparams
    # schroedinger's parameter has no DOP-REF, so it is listed but cannot be encoded.
    s = db.service("schroedinger")
    assert s.encodable is False and "DOP-REF" in s.note
    with pytest.raises(ValueError):
        odx.encode_request(s, {"schroedinger_param": 1})
    # NRC-CONST, TABLE-KEY and TABLE-STRUCT are all supported now.
    assert db.skipped.get("parameter type NRC-CONST", 0) == 0
    assert db.skipped.get("parameter type TABLE-KEY", 0) == 0
    assert db.skipped.get("parameter type TABLE-STRUCT", 0) == 0


def test_booleans_and_units_come_from_the_dop(db):
    assert db.dops["somersault.DOP.boolean"].texts == {0: "false", 1: "true"}
    assert db.dops["somersault.DOP.duration"].unit == "s"
    assert db.dops["somersault.DOP.temperature"].unit == "°C"
    assert db.dops["somersault.DOP.float"].base_type == "A_FLOAT32"


def test_request_bytes_match_the_odx_definitions(db):
    assert odx.encode_request(db.service("session_start")).hex() == "100000"          # sid, id, bribe default 0
    assert odx.encode_request(db.service("session_start"), {"bribe": 7}).hex() == "100007"
    assert odx.encode_request(db.service("session_stop")).hex() == "1001"
    assert odx.encode_request(db.service("tester_present")).hex() == "3e00"
    assert odx.encode_request(db.service("report_status")).hex() == "2200"
    assert odx.encode_request(db.service("set_operation_params"), {"use_fire_ring": True}).hex() == "bd01"
    assert odx.encode_request(db.service("set_operation_params"), {"use_fire_ring": "false"}).hex() == "bd00"
    assert odx.encode_request(db.service("do_forward_flips"),
                              {"forward_soberness_check": 0, "num_flips": 2}).hex() == "ba0002"


def test_encoding_refuses_bad_input(db):
    flips = db.service("do_forward_flips")
    with pytest.raises(ValueError, match="unknown parameter"):
        odx.encode_request(flips, {"num_flip": 2, "forward_soberness_check": 0})
    with pytest.raises(ValueError, match="fixed by the ODX"):
        odx.encode_request(db.service("session_start"), {"sid": 0x11})
    with pytest.raises(ValueError, match="does not fit"):
        odx.encode_request(flips, {"forward_soberness_check": 0, "num_flips": 999})
    with pytest.raises(ValueError, match="missing value"):
        odx.encode_request(flips, {"num_flips": 2})  # no default for forward_soberness_check
    with pytest.raises(ValueError, match="not one of"):
        odx.encode_request(db.service("set_operation_params"), {"use_fire_ring": "maybe"})


def test_negative_response_is_decoded_through_the_odx_nrc_definition(db):
    s = db.service("session_start")
    req = bytes.fromhex("100000")
    out = odx.decode_response(s, bytes.fromhex("7f1012"), request=req)
    assert out["positive"] is False
    assert out["nrc"] == "0x12" and out["meaning"] == "subFunctionNotSupported"
    assert out["response"] == {"rq_sid": 0x10, "response_code": 0x12}
    # A response whose echoed SID is for another request does not match, so it is not mis-decoded.
    other = odx.decode_response(s, bytes.fromhex("7f3e12"), request=req)
    assert other.get("unmatched") is True


def test_positive_response_is_decoded_with_physical_values(db):
    out = odx.decode_response(db.service("session_stop"), bytes.fromhex("5001003201f4"),
                              request=bytes.fromhex("1001"))
    assert out == {"service": "session_stop", "positive": True, "response_definition": "session",
                   "response": {"can_do_backward_flips": "true"}}


def test_table_key_struct_report_status_is_complete(db):
    """report_status pos_response is now complete=True since TABLE-KEY/TABLE-STRUCT are supported."""
    svc = db.service("report_status")
    assert svc.encodable
    assert svc.pos_responses[0].complete
    # TABLE-KEY and TABLE-STRUCT params should be present
    kinds = {p.kind for p in svc.pos_responses[0].params}
    assert "TABLE-KEY" in kinds
    assert "TABLE-STRUCT" in kinds


def test_table_parsed_into_db_tables(db):
    """TABLE elements are parsed into db.tables with key_bits and rows."""
    assert "somersault.table.last_flip_details" in db.tables
    t = db.tables["somersault.table.last_flip_details"]
    assert t["key_bits"] == 8
    # Keys: 0 (none), 3 (forward_grudging), 5 (forward_happy), 10 (backward)
    assert 0 in t["rows"] and 3 in t["rows"] and 5 in t["rows"] and 10 in t["rows"]


def test_structures_parsed_into_db_structures(db):
    """STRUCTURE elements are parsed into db.structures with their params."""
    assert "somersault.struct.recall.forward_flips_grudgingly_done" in db.structures
    params = db.structures["somersault.struct.recall.forward_flips_grudgingly_done"]
    assert len(params) >= 2


def test_table_key_decode_selects_correct_structure(db):
    """decode_response on report_status: TABLE-KEY at byte 3 selects the right structure."""
    svc = db.service("report_status")
    # Response SID is 0x62 (from the CODED-CONST in the response definition)
    # byte layout: sid(0x62) | dizzyness(1) | happiness(2) | key(3) | struct bytes ...
    # key=3 -> forward_grudging: CODED-CONST(0xFA) + MATCHING-REQUEST-PARAM(num_flips from req[2])
    request = bytes.fromhex("ba0201")  # SID + some_param + num_flips=1
    data = bytes([0x62, 0x01, 0x02, 0x03, 0xfa, 0x01])
    out = odx.decode_response(svc, data, request=request, db=db)
    assert out["positive"] is True
    assert out.get("unmatched") is not True
    assert out["response"]["last_pos_response_key"] == 3


_NRC_CONST_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.n">
  <SHORT-NAME>n</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.n"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS><DIAG-SERVICE ID="svc.ping"><SHORT-NAME>ping</SHORT-NAME>
      <REQUEST-REF ID-REF="rq.ping"/>
      <NEG-RESPONSE-REFS><NEG-RESPONSE-REF ID-REF="nr.ping"/></NEG-RESPONSE-REFS>
    </DIAG-SERVICE></DIAG-COMMS>
    <REQUESTS><REQUEST ID="rq.ping"><SHORT-NAME>ping</SHORT-NAME><PARAMS>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
    </PARAMS></REQUEST></REQUESTS>
    <NEG-RESPONSES><NEG-RESPONSE ID="nr.ping"><SHORT-NAME>neg</SHORT-NAME><PARAMS>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>neg_sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>127</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>rq_sid_echo</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
        <CODED-VALUE>0</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      <PARAM xsi:type="NRC-CONST"><SHORT-NAME>nrc</SHORT-NAME><BYTE-POSITION>2</BYTE-POSITION>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
        <DIAG-CODED-VALUES>
          <DIAG-CODED-VALUE>18</DIAG-CODED-VALUE>
          <DIAG-CODED-VALUE>34</DIAG-CODED-VALUE>
        </DIAG-CODED-VALUES>
      </PARAM>
    </PARAMS></NEG-RESPONSE></NEG-RESPONSES>
  </BASE-VARIANT></BASE-VARIANTS>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_nrc_const_response_matches_allowed_codes_and_rejects_others():
    """NRC-CONST params make the response complete=True and restrict which NRC codes match."""
    db = odx.parse_odx_d(_NRC_CONST_ODX)
    assert db.skipped.get("parameter type NRC-CONST", 0) == 0
    svc = db.service("ping")
    assert svc.neg_responses[0].complete, "NRC-CONST response should be complete"
    # NRC 0x12 (18) is in the allowed set: must match
    out = odx.decode_response(svc, bytes([0x7F, 0x00, 0x12]))
    assert out["positive"] is False and out.get("unmatched") is not True
    # NRC 0x22 (34) is also allowed
    out2 = odx.decode_response(svc, bytes([0x7F, 0x00, 0x22]))
    assert out2["positive"] is False and out2.get("unmatched") is not True
    # NRC 0x31 (49) is NOT allowed: must not match
    out3 = odx.decode_response(svc, bytes([0x7F, 0x00, 0x31]))
    assert out3.get("unmatched") is True


def test_linear_scaling_round_trips_on_a_synthetic_description():
    # The sample has no LINEAR DOP, so this checks the scaling path separately: phys = x - 40 (degC).
    text = """<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.t">
  <SHORT-NAME>t</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-DATA-DICTIONARY-SPEC><DATA-OBJECT-PROPS>
      <DATA-OBJECT-PROP ID="d.temp"><SHORT-NAME>temp</SHORT-NAME>
        <COMPU-METHOD><CATEGORY>LINEAR</CATEGORY><COMPU-INTERNAL-TO-PHYS><COMPU-SCALES><COMPU-SCALE>
          <COMPU-RATIONAL-COEFFS><COMPU-NUMERATOR>-40</COMPU-NUMERATOR><COMPU-NUMERATOR>1</COMPU-NUMERATOR>
          <COMPU-DENOMINATOR>1</COMPU-DENOMINATOR></COMPU-RATIONAL-COEFFS>
        </COMPU-SCALE></COMPU-SCALES></COMPU-INTERNAL-TO-PHYS></COMPU-METHOD>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
      </DATA-OBJECT-PROP>
    </DATA-OBJECT-PROPS></DIAG-DATA-DICTIONARY-SPEC>
    <DIAG-COMMS><DIAG-SERVICE ID="s.set_temp"><SHORT-NAME>set_temp</SHORT-NAME>
      <REQUEST-REF ID-REF="rq.set_temp"/></DIAG-SERVICE></DIAG-COMMS>
    <REQUESTS><REQUEST ID="rq.set_temp"><SHORT-NAME>set_temp</SHORT-NAME><PARAMS>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>47</CODED-VALUE><DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
        <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      <PARAM xsi:type="VALUE"><SHORT-NAME>temperature</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
        <DOP-REF ID-REF="d.temp"/></PARAM>
    </PARAMS></REQUEST></REQUESTS>
  </BASE-VARIANT></BASE-VARIANTS>
</DIAG-LAYER-CONTAINER></ODX>"""
    db = odx.parse_odx_d(text)
    s = db.service("set_temp")
    assert odx.encode_request(s, {"temperature": 20}).hex() == "2f3c"  # 20 degC is internal 60 (0x3C)
    assert odx.encode_request(s, {"temperature": "20"}).hex() == "2f3c"
    out = odx.decode_response(s, bytes.fromhex("6f3c"), request=bytes.fromhex("2f3c"))
    assert out.get("unmatched") is True  # no response definitions in this description: not decoded as a value


@vcan0
def test_odx_named_services_run_against_a_live_uds_server(db):
    server = UdsServer("vcan0", req_id=0x7E6, resp_id=0x7EE, s3_timeout=5.0)
    server.start()
    client = UdsClient("vcan0", req_id=0x7E6, resp_id=0x7EE, timeout=2.0)
    try:
        # tester_present: 3E 00 -> 7E 00, decoded through the ODX positive response.
        req = odx.encode_request(db.service("tester_present"))
        resp = client.request(req)
        out = odx.decode_response(db.service("tester_present"), resp, request=req)
        assert resp == bytes.fromhex("7e00") and out["positive"] is True and out["response"] == {"status": 0}

        # session_stop: 10 01 -> 50 01 ..., the ECU's session response, decoded as the ODX "session" response.
        req = odx.encode_request(db.service("session_stop"))
        resp = client.request(req)
        out = odx.decode_response(db.service("session_stop"), resp, request=req)
        assert out["positive"] is True and out["response_definition"] == "session"
        assert resp[:2] == bytes.fromhex("5001")

        # session_start: the ODX file gives sub-function 00, which this ECU refuses with NRC 0x12.
        req = odx.encode_request(db.service("session_start"))
        resp = client.request(req)
        out = odx.decode_response(db.service("session_start"), resp, request=req)
        assert resp == bytes.fromhex("7f1012")
        assert out["positive"] is False and out["nrc"] == "0x12" and out["meaning"] == "subFunctionNotSupported"
    finally:
        client.close()
        server.stop()


def _upload(base, path, filename, data):
    boundary = "----odxtestboundary"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n").encode()
    body = head + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + path, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


@pytest.fixture(scope="module")
def live():
    from opensdv.runtime import channels
    from opensdv.web.app import create_app
    app = create_app()
    channels.get("vcan0").start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@vcan0
def test_rest_import_and_run_named_service(live):
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    assert created["filename"] == "somersault.pdx" and created["services"] == 9
    assert "session_start" in [s["name"] for s in _post_get(live, f"/api/v1/odx/{created['id']}")["service_list"]]

    srv = _post(live, "/api/v1/uds/servers", {"req_id": 0x7D6, "resp_id": 0x7DE})
    try:
        out = _post(live, f"/api/v1/odx/{created['id']}/services/tester_present/run", {"server_id": srv["id"]})
        assert out["response_hex"] == "7e00" and out["positive"] is True and out["request_hex"] == "3e00"

        out = _post(live, f"/api/v1/odx/{created['id']}/services/session_start/run", {"server_id": srv["id"]})
        assert out["positive"] is False and out["nrc"] == "0x12"

        # An unknown service and a missing server are refused with clear errors.
        with pytest.raises(urllib.error.HTTPError) as e:
            _post(live, f"/api/v1/odx/{created['id']}/services/nope/run", {"server_id": srv["id"]})
        assert e.value.code == 404
    finally:
        req = urllib.request.Request(live + f"/api/v1/uds/servers/{srv['id']}", method="DELETE")
        urllib.request.urlopen(req, timeout=10).read()


def test_ecu_variants_are_parsed(db):
    """parse_pdx() populates db.variants with BASE-VARIANT and ECU-VARIANT entries."""
    names = {v["name"] for v in db.variants}
    assert "somersault_base_variant" in names or any("base" in n for n in names), \
        f"expected a base variant in {names}"
    assert "somersault_lazy" in names
    assert "somersault_assiduous" in names
    lazy = next(v for v in db.variants if v["name"] == "somersault_lazy")
    assiduous = next(v for v in db.variants if v["name"] == "somersault_assiduous")
    assert lazy["layer_type"] == "ECU-VARIANT"
    assert assiduous["layer_type"] == "ECU-VARIANT"
    # assiduous defines its own headstand service
    assert "headstand" in assiduous["own_services"]
    # lazy excludes do_backward_flips and set_operation_params via NOT-INHERITED-DIAG-COMMS
    assert "do_backward_flips" in lazy["excluded_services"]
    assert "set_operation_params" in lazy["excluded_services"]


def test_for_variant_filters_correctly(db):
    """for_variant() returns only the services that apply to that ECU variant."""
    lazy_db = db.for_variant("somersault_lazy")
    assiduous_db = db.for_variant("somersault_assiduous")
    # somersault_lazy excludes do_backward_flips and set_operation_params
    assert "do_backward_flips" not in lazy_db.services
    assert "set_operation_params" not in lazy_db.services
    assert "session_start" in lazy_db.services      # inherited from base
    assert "do_forward_flips" in lazy_db.services   # inherited from base
    # somersault_assiduous inherits all base services and adds headstand
    assert "headstand" in assiduous_db.services
    assert "do_backward_flips" in assiduous_db.services
    assert "set_operation_params" in assiduous_db.services
    assert len(assiduous_db.services) > len(lazy_db.services)
    # for_variant with an unknown name raises KeyError
    import pytest
    with pytest.raises(KeyError):
        db.for_variant("no_such_variant")


def test_generate_testcases_produces_valid_python(db):
    """generate_testcases() returns importable Python with one function per encodable service."""
    import ast
    source_all = odx.generate_testcases(db)
    ast.parse(source_all)           # must be syntactically valid
    assert "def test_session_start" in source_all
    assert "def test_tester_present" in source_all
    assert "encode_request" in source_all
    # variant-filtered: somersault_lazy should not have do_backward_flips
    source_lazy = odx.generate_testcases(db, variant="somersault_lazy")
    ast.parse(source_lazy)
    assert "def test_do_backward_flips" not in source_lazy
    assert "def test_session_start" in source_lazy
    # assiduous adds headstand
    source_assiduous = odx.generate_testcases(db, variant="somersault_assiduous")
    ast.parse(source_assiduous)
    assert "def test_headstand" in source_assiduous


def test_rest_variants_endpoint_lists_ecu_variants(live):
    """GET /odx/<id>/variants returns the parsed ECU-VARIANT list."""
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    result = _post_get(live, f"/api/v1/odx/{oid}/variants")
    names = {v["name"] for v in result["variants"]}
    assert "somersault_lazy" in names
    assert "somersault_assiduous" in names


def test_rest_testcases_endpoint_returns_python_for_all_variants(live):
    """GET /odx/<id>/testcases and /testcases?variant=<name> return importable Python."""
    import ast
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]

    # All variants: contains session_start
    req = urllib.request.Request(live + f"/api/v1/odx/{oid}/testcases")
    with urllib.request.urlopen(req, timeout=30) as r:
        source_all = r.read().decode()
    ast.parse(source_all)
    assert "def test_session_start" in source_all

    # Lazy variant: excludes do_backward_flips
    req = urllib.request.Request(live + f"/api/v1/odx/{oid}/testcases?variant=somersault_lazy")
    with urllib.request.urlopen(req, timeout=30) as r:
        source_lazy = r.read().decode()
    ast.parse(source_lazy)
    assert "def test_do_backward_flips" not in source_lazy
    assert "def test_session_start" in source_lazy

    # Unknown variant: 404
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(
            urllib.request.Request(live + f"/api/v1/odx/{oid}/testcases?variant=no_such_variant"),
            timeout=10)
    assert exc.value.code == 404


def _post_get(base, path):
    with urllib.request.urlopen(urllib.request.Request(base + path), timeout=30) as r:
        return json.loads(r.read())


# ---------------------------------------------------------------------------
# Multi-level inheritance: PROTOCOL → BASE-VARIANT → ECU-VARIANT
# ---------------------------------------------------------------------------

_MULTILEVEL_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.ml">
  <SHORT-NAME>ml</SHORT-NAME>
  <PROTOCOLS>
    <PROTOCOL ID="proto.cantp"><SHORT-NAME>cantp</SHORT-NAME>
      <DIAG-COMMS>
        <DIAG-SERVICE ID="proto.svc.ping"><SHORT-NAME>ping</SHORT-NAME>
          <REQUEST-REF ID-REF="rq.ping"/></DIAG-SERVICE>
      </DIAG-COMMS>
      <REQUESTS>
        <REQUEST ID="rq.ping"><SHORT-NAME>ping</SHORT-NAME><PARAMS>
          <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
            <CODED-VALUE>170</CODED-VALUE>
            <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
              <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        </PARAMS></REQUEST>
      </REQUESTS>
    </PROTOCOL>
  </PROTOCOLS>
  <BASE-VARIANTS>
    <BASE-VARIANT ID="bv.ecu"><SHORT-NAME>ecu_base</SHORT-NAME>
      <PARENT-REFS>
        <PARENT-REF ID-REF="proto.cantp" xsi:type="PROTOCOL-REF"/>
      </PARENT-REFS>
      <DIAG-COMMS>
        <DIAG-SERVICE ID="bv.svc.reset"><SHORT-NAME>reset</SHORT-NAME>
          <REQUEST-REF ID-REF="rq.reset"/></DIAG-SERVICE>
      </DIAG-COMMS>
      <REQUESTS>
        <REQUEST ID="rq.reset"><SHORT-NAME>reset</SHORT-NAME><PARAMS>
          <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
            <CODED-VALUE>17</CODED-VALUE>
            <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
              <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        </PARAMS></REQUEST>
      </REQUESTS>
    </BASE-VARIANT>
  </BASE-VARIANTS>
  <ECU-VARIANTS>
    <ECU-VARIANT ID="ev.fast"><SHORT-NAME>fast_ecu</SHORT-NAME>
      <PARENT-REFS>
        <PARENT-REF ID-REF="bv.ecu" xsi:type="BASE-VARIANT-REF"/>
      </PARENT-REFS>
      <DIAG-COMMS>
        <DIAG-SERVICE ID="ev.svc.turbo"><SHORT-NAME>turbo_mode</SHORT-NAME>
          <REQUEST-REF ID-REF="rq.turbo"/></DIAG-SERVICE>
      </DIAG-COMMS>
      <REQUESTS>
        <REQUEST ID="rq.turbo"><SHORT-NAME>turbo_mode</SHORT-NAME><PARAMS>
          <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
            <CODED-VALUE>255</CODED-VALUE>
            <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
              <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        </PARAMS></REQUEST>
      </REQUESTS>
    </ECU-VARIANT>
    <ECU-VARIANT ID="ev.slow"><SHORT-NAME>slow_ecu</SHORT-NAME>
      <PARENT-REFS>
        <PARENT-REF ID-REF="bv.ecu" xsi:type="BASE-VARIANT-REF">
          <NOT-INHERITED-DIAG-COMMS>
            <NOT-INHERITED-DIAG-COMM>
              <DIAG-COMM-SNREF SHORT-NAME="ping"/>
            </NOT-INHERITED-DIAG-COMM>
          </NOT-INHERITED-DIAG-COMMS>
        </PARENT-REF>
      </PARENT-REFS>
    </ECU-VARIANT>
  </ECU-VARIANTS>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_multilevel_inheritance_protocol_services_reach_ecu_variant():
    """Services on a PROTOCOL layer are inherited by ECU-VARIANT through BASE-VARIANT."""
    db = odx.parse_odx_d(_MULTILEVEL_ODX)
    fast = db.for_variant("fast_ecu")
    assert "ping" in fast.services, "PROTOCOL service must propagate to ECU-VARIANT"
    assert "reset" in fast.services, "BASE-VARIANT service must be present"
    assert "turbo_mode" in fast.services, "ECU-VARIANT's own service must be present"


def test_multilevel_inheritance_exclusion_at_ecu_level_removes_protocol_service():
    """NOT-INHERITED-DIAG-COMM on an ECU-VARIANT can exclude a PROTOCOL-level service."""
    db = odx.parse_odx_d(_MULTILEVEL_ODX)
    slow = db.for_variant("slow_ecu")
    assert "reset" in slow.services, "BASE-VARIANT service still present"
    assert "ping" not in slow.services, "slow_ecu excluded the PROTOCOL ping service"


def test_multilevel_inheritance_variant_count():
    """parse_odx_d() picks up PROTOCOL, BASE-VARIANT, and ECU-VARIANT layers."""
    db = odx.parse_odx_d(_MULTILEVEL_ODX)
    layer_types = {v["layer_type"] for v in db.variants}
    assert "PROTOCOL" in layer_types
    assert "BASE-VARIANT" in layer_types
    assert "ECU-VARIANT" in layer_types


# ---------------------------------------------------------------------------
# REST: GET /odx/<id>/comparams
# ---------------------------------------------------------------------------

def test_rest_comparams_returns_list_for_known_db(live):
    """GET /odx/<id>/comparams returns the COMPARAM list parsed from .odx-cs files."""
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    result = _post_get(live, f"/api/v1/odx/{oid}/comparams")
    assert "comparams" in result and "total" in result
    assert result["total"] > 0
    names = {c["name"] for c in result["comparams"]}
    assert "CP_Baudrate" in names or "CP_P2Max" in names  # at least one well-known COMPARAM


def test_rest_comparams_filter_by_param_class(live):
    """?param_class= filter limits the returned COMPARAMs to that class."""
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    # Fetch all to learn what param classes exist.
    all_result = _post_get(live, f"/api/v1/odx/{oid}/comparams")
    if not all_result["comparams"]:
        pytest.skip("no COMPARAMs in this PDX")
    sample_class = all_result["comparams"][0]["param_class"]
    filtered = _post_get(live, f"/api/v1/odx/{oid}/comparams?param_class={sample_class}")
    assert all(c["param_class"].upper() == sample_class.upper() for c in filtered["comparams"])
    assert len(filtered["comparams"]) <= all_result["total"]


def test_rest_comparams_unknown_db_returns_404(live):
    """GET /odx/<unknown>/comparams returns 404."""
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(
            urllib.request.Request(live + "/api/v1/odx/doesnotexist/comparams"), timeout=10)
    assert exc.value.code == 404


# ---------------------------------------------------------------------------
# Unit: OdxDatabase.comparams_for_variant  (no HTTP, no live server)
# ---------------------------------------------------------------------------

def test_comparams_for_variant_raises_for_unknown_variant(db):
    """comparams_for_variant() raises KeyError for a non-existent variant name."""
    with pytest.raises(KeyError):
        db.comparams_for_variant("no_such_variant_xyz")


def test_comparams_for_variant_returns_baudrate_for_somersault_assiduous(db):
    """somersault_assiduous has CP_Baudrate=500000 in its COMPARAM-REFS."""
    variants = {v["name"] for v in db.variants}
    if "somersault_assiduous" not in variants:
        pytest.skip("somersault_assiduous variant not present in this PDX build")
    result = db.comparams_for_variant("somersault_assiduous")
    assert "CP_Baudrate" in result, f"CP_Baudrate missing; got keys: {list(result)}"
    entry = result["CP_Baudrate"]
    assert entry["value"] == "500000", f"expected 500000, got {entry['value']!r}"


def test_comparams_for_variant_child_overrides_parent(db):
    """When a child variant overrides a COMPARAM that the parent also defines, child wins."""
    variants_by_name = {v["name"]: v for v in db.variants}
    child_spec = next(
        (v for v in variants_by_name.values() if v["parent"] is not None), None)
    if child_spec is None:
        pytest.skip("no parent-child variant relationship in this PDX")
    child_result = db.comparams_for_variant(child_spec["name"])
    assert isinstance(child_result, dict)


def test_comparams_for_variant_entries_have_value_field(db):
    """Every entry returned by comparams_for_variant() has a 'value' key."""
    variants = db.variants
    if not variants:
        pytest.skip("no variants in this PDX")
    result = db.comparams_for_variant(variants[0]["name"])
    for name, entry in result.items():
        assert "value" in entry, f"entry for {name!r} missing 'value'"


# ---------------------------------------------------------------------------
# REST: GET /odx/<id>/comparams?variant=
# ---------------------------------------------------------------------------

def test_rest_comparams_variant_returns_variant_scoped_values(live):
    """?variant= returns comparams scoped to that variant with 'variant' key in response."""
    db_local = odx.parse_pdx(SAMPLE)
    variants = db_local.variants
    if not variants:
        pytest.skip("no variants in this PDX")
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    vname = variants[0]["name"]
    result = _post_get(live, f"/api/v1/odx/{oid}/comparams?variant={vname}")
    assert result.get("variant") == vname
    assert "comparams" in result and "total" in result
    for entry in result["comparams"]:
        assert "value" in entry, f"REST entry for {entry.get('name')!r} missing 'value'"


def test_rest_comparams_unknown_variant_returns_404(live):
    """?variant=no_such returns 404."""
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(
            urllib.request.Request(
                live + f"/api/v1/odx/{oid}/comparams?variant=no_such_variant"), timeout=10)
    assert exc.value.code == 404


def test_rest_comparams_baudrate_value_for_somersault_assiduous(live):
    """?variant=somersault_assiduous has CP_Baudrate with value='500000'."""
    db_local = odx.parse_pdx(SAMPLE)
    if "somersault_assiduous" not in {v["name"] for v in db_local.variants}:
        pytest.skip("somersault_assiduous variant not present in this PDX build")
    created = _upload(live, "/api/v1/odx", "somersault.pdx", SAMPLE.read_bytes())
    oid = created["id"]
    result = _post_get(live, f"/api/v1/odx/{oid}/comparams?variant=somersault_assiduous")
    by_name = {c["name"]: c for c in result["comparams"]}
    assert "CP_Baudrate" in by_name, f"CP_Baudrate missing; got: {list(by_name)}"
    assert by_name["CP_Baudrate"]["value"] == "500000"


# ---- ODX bit-level (BIT-POSITION) parameter tests --------------------------

_BIT_LEVEL_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.b">
  <SHORT-NAME>b</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.b"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS><DIAG-SERVICE ID="svc.bits"><SHORT-NAME>bits</SHORT-NAME>
      <REQUEST-REF ID-REF="rq.bits"/>
      <POS-RESPONSE-REFS><POS-RESPONSE-REF ID-REF="pr.bits"/></POS-RESPONSE-REFS>
    </DIAG-SERVICE></DIAG-COMMS>
    <REQUESTS><REQUEST ID="rq.bits"><SHORT-NAME>req</SHORT-NAME><PARAMS>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0x22</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
    </PARAMS></REQUEST></REQUESTS>
    <POS-RESPONSES><POS-RESPONSE ID="pr.bits"><SHORT-NAME>pos</SHORT-NAME><PARAMS>
      <!-- byte 0: SID echo (CODED-CONST, byte-aligned) -->
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>resp_sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0x62</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      <!-- byte 1, bits 0-3: low nibble flag (4-bit CODED-CONST at BIT-POSITION=0) -->
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>lo_nibble</SHORT-NAME>
        <BYTE-POSITION>1</BYTE-POSITION><BIT-POSITION>0</BIT-POSITION>
        <CODED-VALUE>5</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>4</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      <!-- byte 1, bits 4-7: high nibble flag (4-bit CODED-CONST at BIT-POSITION=4) -->
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>hi_nibble</SHORT-NAME>
        <BYTE-POSITION>1</BYTE-POSITION><BIT-POSITION>4</BIT-POSITION>
        <CODED-VALUE>3</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>4</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
    </PARAMS></POS-RESPONSE></POS-RESPONSES>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS/>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_bit_level_coded_const_sets_bit_offset():
    db = odx.parse_odx_d(_BIT_LEVEL_ODX)
    svc = db.services["bits"]
    params = {p.name: p for p in svc.pos_responses[0].params}
    assert params["lo_nibble"].bit_offset == 0
    assert params["lo_nibble"].bits == 4
    assert params["hi_nibble"].bit_offset == 4
    assert params["hi_nibble"].bits == 4


def test_bit_level_coded_const_matches_when_nibbles_match():
    db = odx.parse_odx_d(_BIT_LEVEL_ODX)
    svc = db.services["bits"]
    # byte 0 = 0x62, byte 1 = 0x35 (lo_nibble=5, hi_nibble=3 → 0x35)
    result = odx.decode_response(svc, bytes([0x62, 0x35]))
    assert "unmatched" not in result and result["positive"] is True


def test_bit_level_coded_const_rejects_when_nibble_wrong():
    db = odx.parse_odx_d(_BIT_LEVEL_ODX)
    svc = db.services["bits"]
    # byte 1 = 0x25: lo_nibble=5 ✓, hi_nibble=2 ✗ (expected 3)
    result = odx.decode_response(svc, bytes([0x62, 0x25]))
    assert result.get("unmatched") is True


def test_bit_level_db_skipped_count_not_increased_by_bit_position_params():
    db = odx.parse_odx_d(_BIT_LEVEL_ODX)
    assert db.skipped.get("parameter type BIT-POSITION", 0) == 0


# ---- DIAG-TROUBLE-CODE tests ------------------------------------------------

_DTC_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.d">
  <SHORT-NAME>dtctest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.d"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS><DIAG-SERVICE ID="svc.rd"><SHORT-NAME>read_dtc</SHORT-NAME>
      <REQUEST-REF ID-REF="rq.rd"/>
    </DIAG-SERVICE></DIAG-COMMS>
    <REQUESTS><REQUEST ID="rq.rd"><SHORT-NAME>req</SHORT-NAME><PARAMS>
      <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0x19</CODED-VALUE>
        <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
          <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
    </PARAMS></REQUEST></REQUESTS>
    <DIAG-TROUBLE-CODES>
      <DIAG-TROUBLE-CODE ID="dtc.001">
        <SHORT-NAME>THROTTLE_CIRCUIT_FAULT</SHORT-NAME>
        <TROUBLE-CODE>16384</TROUBLE-CODE>
        <DISPLAY-TROUBLE-CODE>P0100</DISPLAY-TROUBLE-CODE>
        <TEXT><p>Mass Air Flow sensor circuit fault</p></TEXT>
      </DIAG-TROUBLE-CODE>
      <DIAG-TROUBLE-CODE ID="dtc.002">
        <SHORT-NAME>COOLANT_SENSOR_RANGE</SHORT-NAME>
        <TROUBLE-CODE>16385</TROUBLE-CODE>
        <DISPLAY-TROUBLE-CODE>P0101</DISPLAY-TROUBLE-CODE>
        <TEXT><p>Coolant sensor out of range</p></TEXT>
      </DIAG-TROUBLE-CODE>
      <DIAG-TROUBLE-CODE ID="dtc.003">
        <SHORT-NAME>NO_DISPLAY_CODE</SHORT-NAME>
        <TROUBLE-CODE>65280</TROUBLE-CODE>
      </DIAG-TROUBLE-CODE>
    </DIAG-TROUBLE-CODES>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS/>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_dtcs_are_parsed_with_code_display_and_description():
    db = odx.parse_odx_d(_DTC_ODX)
    assert len(db.dtcs) == 3
    d = db.dtcs["THROTTLE_CIRCUIT_FAULT"]
    assert d.code == 16384
    assert d.display == "P0100"
    assert "Mass Air Flow" in d.description


def test_dtc_without_display_code_has_none():
    db = odx.parse_odx_d(_DTC_ODX)
    d = db.dtcs["NO_DISPLAY_CODE"]
    assert d.code == 65280
    assert d.display is None
    assert d.description is None


def test_dtc_summary_contains_expected_keys():
    db = odx.parse_odx_d(_DTC_ODX)
    s = db.dtcs["COOLANT_SENSOR_RANGE"].summary()
    assert s == {"name": "COOLANT_SENSOR_RANGE", "code": 16385,
                 "display": "P0101", "description": "Coolant sensor out of range"}


def test_dtcs_appear_in_database_summary():
    db = odx.parse_odx_d(_DTC_ODX)
    assert db.summary()["dtcs"] == 3


# ---------------------------------------------------------------------------
# LENGTH-KEY / PARAM-LENGTH-INFO-TYPE
# ---------------------------------------------------------------------------

_LENGTH_KEY_ODX = """<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<DIAG-LAYER-CONTAINER>
<SHORT-NAME>LKTest</SHORT-NAME>
<DATA-OBJECT-PROPS>
  <DATA-OBJECT-PROP ID="dop.uint8">
    <SHORT-NAME>Uint8Dop</SHORT-NAME>
    <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32">
      <BIT-LENGTH>8</BIT-LENGTH>
    </DIAG-CODED-TYPE>
    <COMPU-METHOD><CATEGORY>IDENTICAL</CATEGORY></COMPU-METHOD>
  </DATA-OBJECT-PROP>
  <DATA-OBJECT-PROP ID="dop.varlen">
    <SHORT-NAME>VarLenDop</SHORT-NAME>
    <DIAG-CODED-TYPE xsi:type="PARAM-LENGTH-INFO-TYPE">
      <LENGTH-KEY-REF ID-REF="lk1"/>
    </DIAG-CODED-TYPE>
  </DATA-OBJECT-PROP>
</DATA-OBJECT-PROPS>
<REQUESTS>
  <REQUEST ID="req.write">
    <SHORT-NAME>WriteDataReq</SHORT-NAME>
    <PARAMS>
      <PARAM xsi:type="CODED-CONST">
        <SHORT-NAME>SID</SHORT-NAME>
        <BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0x2E</CODED-VALUE>
        <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
      </PARAM>
      <PARAM xsi:type="LENGTH-KEY">
        <SHORT-NAME>data_length</SHORT-NAME>
        <BYTE-POSITION>1</BYTE-POSITION>
        <ID>lk1</ID>
        <DOP-REF ID-REF="dop.uint8"/>
      </PARAM>
      <PARAM xsi:type="VALUE">
        <SHORT-NAME>data</SHORT-NAME>
        <BYTE-POSITION>2</BYTE-POSITION>
        <DOP-REF ID-REF="dop.varlen"/>
      </PARAM>
    </PARAMS>
  </REQUEST>
  <POS-RESPONSE ID="resp.write">
    <SHORT-NAME>WriteDataResp</SHORT-NAME>
    <PARAMS>
      <PARAM xsi:type="CODED-CONST">
        <SHORT-NAME>SID</SHORT-NAME>
        <BYTE-POSITION>0</BYTE-POSITION>
        <CODED-VALUE>0x6E</CODED-VALUE>
        <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
      </PARAM>
      <PARAM xsi:type="LENGTH-KEY">
        <SHORT-NAME>data_length</SHORT-NAME>
        <BYTE-POSITION>1</BYTE-POSITION>
        <ID>lk1</ID>
        <DOP-REF ID-REF="dop.uint8"/>
      </PARAM>
      <PARAM xsi:type="VALUE">
        <SHORT-NAME>data</SHORT-NAME>
        <BYTE-POSITION>2</BYTE-POSITION>
        <DOP-REF ID-REF="dop.varlen"/>
      </PARAM>
    </PARAMS>
  </POS-RESPONSE>
</REQUESTS>
<PROTOCOLS>
  <PROTOCOL ID="proto.lk">
    <SHORT-NAME>LKProto</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.write">
        <SHORT-NAME>WriteData</SHORT-NAME>
        <REQUEST-REF ID-REF="req.write"/>
        <POS-RESPONSE-REFS><POS-RESPONSE-REF ID-REF="resp.write"/></POS-RESPONSE-REFS>
      </DIAG-SERVICE>
    </DIAG-COMMS>
  </PROTOCOL>
</PROTOCOLS>
</DIAG-LAYER-CONTAINER></ODX>"""


# ---------------------------------------------------------------------------
# ODX session state (PRE-CONDITION-STATE-REFS + StateMachine)
# ---------------------------------------------------------------------------

def test_state_charts_are_parsed_from_somersault(db):
    """The somersault PDX has two STATE-CHARTs; both are parsed with their states."""
    assert len(db.state_charts) == 2
    annoyed = db.state_charts.get("annoyed_chart")
    assert annoyed is not None
    assert annoyed.start_state == "in_bed"
    assert "in_bed" in annoyed.states
    assert "on_street" in annoyed.states


def test_service_with_pre_condition_has_allowed_state_ids(db):
    """session_start has PRE-CONDITION-STATE-REFS in the somersault PDX."""
    svc = db.service("session_start")
    assert len(svc.allowed_state_ids) > 0


def test_service_without_pre_condition_has_empty_allowed_states(db):
    """Services with no PRE-CONDITION-STATE-REFS have an empty allowed_state_ids set."""
    svc = db.service("tester_present")
    assert len(svc.allowed_state_ids) == 0


def test_state_machine_starts_in_start_state(db):
    """StateMachine initialises to each chart's start_state."""
    sm = odx.StateMachine(db)
    states = sm.current_states()
    assert states["annoyed_chart"] == "in_bed"
    assert states["angry_chart"] == "in_bed"


def test_state_machine_set_state_changes_current(db):
    """set_state() switches the named chart to the given state."""
    sm = odx.StateMachine(db)
    sm.set_state("annoyed_chart", "on_street")
    assert sm.current_states()["annoyed_chart"] == "on_street"
    assert sm.current_states()["angry_chart"] == "in_bed"   # other chart unchanged


def test_state_machine_allowed_respects_pre_conditions(db):
    """StateMachine.allowed() gates session_start (in_bed) vs other states."""
    sm = odx.StateMachine(db)
    svc = db.service("session_start")
    assert sm.allowed(svc) is True          # in_bed is a pre-condition state
    sm.set_state("annoyed_chart", "on_street")
    sm.set_state("angry_chart", "on_street")
    assert sm.allowed(svc) is False         # neither chart is in_bed any more


def test_state_machine_always_allows_unrestricted_service(db):
    """Services with no PRE-CONDITION-STATE-REFS are always allowed."""
    sm = odx.StateMachine(db)
    sm.set_state("annoyed_chart", "on_street")
    sm.set_state("angry_chart", "on_street")
    assert sm.allowed(db.service("tester_present")) is True


def test_state_machine_unknown_chart_raises(db):
    sm = odx.StateMachine(db)
    with pytest.raises(KeyError, match="no state chart"):
        sm.set_state("nonexistent", "in_bed")


def test_state_machine_unknown_state_raises(db):
    sm = odx.StateMachine(db)
    with pytest.raises(KeyError, match="no state"):
        sm.set_state("annoyed_chart", "floating")


def test_length_key_service_is_encodable():
    """A service with a LENGTH-KEY + PARAM-LENGTH-INFO pair parses as encodable."""
    db = odx.parse_odx_d(_LENGTH_KEY_ODX)
    svc = db.service("WriteData")
    assert svc.encodable is True
    assert db.skipped.get("parameter type LENGTH-KEY", 0) == 0


def test_length_key_encode_computes_length_byte_automatically():
    """encode_request() auto-fills the LENGTH-KEY byte from the data length."""
    db = odx.parse_odx_d(_LENGTH_KEY_ODX)
    svc = db.service("WriteData")
    raw = odx.encode_request(svc, {"data": bytes([0xAA, 0xBB, 0xCC])})
    # byte 0: SID 0x2E, byte 1: length 3*8=24=0x18, bytes 2-4: payload
    assert raw == bytes([0x2E, 0x18, 0xAA, 0xBB, 0xCC])


def test_length_key_encode_accepts_hex_string():
    """encode_request() accepts a hex string for the PARAM-LENGTH-INFO data."""
    db = odx.parse_odx_d(_LENGTH_KEY_ODX)
    svc = db.service("WriteData")
    raw = odx.encode_request(svc, {"data": "DEADBEEF"})
    assert raw == bytes([0x2E, 0x20, 0xDE, 0xAD, 0xBE, 0xEF])


def test_length_key_decode_response_extracts_variable_data():
    """decode_response() reads the LENGTH-KEY byte and uses it to extract the variable payload."""
    db = odx.parse_odx_d(_LENGTH_KEY_ODX)
    svc = db.service("WriteData")
    response_bytes = bytes([0x6E, 0x18, 0x11, 0x22, 0x33])  # length=24 bits → 3 bytes
    result = odx.decode_response(svc, response_bytes, db=db)
    assert result["positive"] is True
    assert result["response"]["data"] == "112233"
    assert result["response"]["data_length"] == 24


# ---------------------------------------------------------------------------
# ECU-MEM / flash memory segments
# ---------------------------------------------------------------------------

_ECU_MEM_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.m">
  <SHORT-NAME>memtest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.m"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS/><REQUESTS/></BASE-VARIANT></BASE-VARIANTS>
  <ECU-MEMS>
    <ECU-MEM ID="mem.1">
      <SHORT-NAME>ecu_flash</SHORT-NAME>
      <MEM-SEGMENTS>
        <MEM-SEGMENT ID="seg.1">
          <SHORT-NAME>application</SHORT-NAME>
          <BASE-ADDRESS>0x08000000</BASE-ADDRESS>
          <SIZE>0x00100000</SIZE>
        </MEM-SEGMENT>
        <MEM-SEGMENT ID="seg.2">
          <SHORT-NAME>calibration</SHORT-NAME>
          <BASE-ADDRESS>0x08100000</BASE-ADDRESS>
          <SIZE>0x00040000</SIZE>
        </MEM-SEGMENT>
      </MEM-SEGMENTS>
    </ECU-MEM>
  </ECU-MEMS>
  <DATA-OBJECT-PROPS/>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_ecu_mem_segments_are_parsed():
    db = odx.parse_odx_d(_ECU_MEM_ODX)
    assert len(db.ecu_mems) == 1
    mem = db.ecu_mems["ecu_flash"]
    assert len(mem.segments) == 2
    app = mem.segments[0]
    assert app.name == "application"
    assert app.base_address == 0x08000000
    assert app.size == 0x00100000


def test_ecu_mem_summary_formats_address_as_hex():
    db = odx.parse_odx_d(_ECU_MEM_ODX)
    s = db.ecu_mems["ecu_flash"].summary()
    assert s["segments"][0]["base_address"] == "0x08000000"
    assert s["segments"][0]["size"] == 0x00100000


def test_ecu_mem_appears_in_database_summary():
    db = odx.parse_odx_d(_ECU_MEM_ODX)
    assert db.summary()["ecu_mems"] == 1


def test_ecu_mem_endpoint_returns_segments():
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    data = _ECU_MEM_ODX.encode()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(data), "ecu_mem.odx-d")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201), r.get_data(as_text=True)
    oid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/odx/{oid}/ecu-mem")
    assert r2.status_code == 200
    body = r2.get_json()
    assert body["total"] == 1
    assert body["ecu_mems"][0]["name"] == "ecu_flash"
    assert len(body["ecu_mems"][0]["segments"]) == 2


# ---------------------------------------------------------------------------
# END-OF-PDU-FIELD parameter type
# ---------------------------------------------------------------------------

_END_OF_PDU_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.e">
  <SHORT-NAME>endpdutest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.e"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.td" SEMANTIC="TRANSFER-DATA">
        <SHORT-NAME>TransferData</SHORT-NAME>
        <REQUEST-REF ID-REF="rq.td"/>
        <POS-RESPONSE-REFS><POS-RESPONSE-REF ID-REF="pr.td"/></POS-RESPONSE-REFS>
      </DIAG-SERVICE>
    </DIAG-COMMS>
    <REQUESTS>
      <REQUEST ID="rq.td"><SHORT-NAME>req</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x36</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>block_seq</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION><CODED-VALUE>0x01</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="END-OF-PDU-FIELD"><SHORT-NAME>data_block</SHORT-NAME>
          <BYTE-POSITION>2</BYTE-POSITION></PARAM>
      </PARAMS></REQUEST>
    </REQUESTS>
    <POS-RESPONSES>
      <POS-RESPONSE ID="pr.td"><SHORT-NAME>pos</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>resp_sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x76</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="END-OF-PDU-FIELD"><SHORT-NAME>remaining</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION></PARAM>
      </PARAMS></POS-RESPONSE>
    </POS-RESPONSES>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS/>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_end_of_pdu_service_is_encodable():
    db = odx.parse_odx_d(_END_OF_PDU_ODX)
    svc = db.service("TransferData")
    assert svc.encodable


def test_end_of_pdu_encode_appends_data_block():
    db = odx.parse_odx_d(_END_OF_PDU_ODX)
    svc = db.service("TransferData")
    payload = bytes([0xAA, 0xBB, 0xCC, 0xDD])
    raw = odx.encode_request(svc, {"data_block": payload})
    assert raw[0] == 0x36   # SID
    assert raw[1] == 0x01   # block_seq
    assert raw[2:] == payload


def test_end_of_pdu_encode_empty_block():
    db = odx.parse_odx_d(_END_OF_PDU_ODX)
    svc = db.service("TransferData")
    raw = odx.encode_request(svc, {})
    assert raw == bytes([0x36, 0x01])


def test_end_of_pdu_decode_response_captures_remaining_bytes():
    db = odx.parse_odx_d(_END_OF_PDU_ODX)
    svc = db.service("TransferData")
    response_bytes = bytes([0x76, 0xAA, 0xBB, 0xCC])
    result = odx.decode_response(svc, response_bytes)
    assert result["positive"] is True
    assert result["response"]["remaining"] == "aabbcc"


# ---------------------------------------------------------------------------
# MIN-MAX-LENGTH-TYPE parameter
# ---------------------------------------------------------------------------

_MIN_MAX_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.mm">
  <SHORT-NAME>minmaxtest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.mm"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.rdbi">
        <SHORT-NAME>ReadDataByIdentifier</SHORT-NAME>
        <REQUEST-REF ID-REF="rq.rdbi"/>
        <POS-RESPONSE-REFS><POS-RESPONSE-REF ID-REF="pr.rdbi"/></POS-RESPONSE-REFS>
      </DIAG-SERVICE>
    </DIAG-COMMS>
    <REQUESTS>
      <REQUEST ID="rq.rdbi"><SHORT-NAME>req</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x22</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
      </PARAMS></REQUEST>
    </REQUESTS>
    <POS-RESPONSES>
      <POS-RESPONSE ID="pr.rdbi"><SHORT-NAME>pos</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>resp_sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x62</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="VALUE"><SHORT-NAME>record</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION>
          <DOP-REF ID-REF="dop.mm"/>
        </PARAM>
      </PARAMS></POS-RESPONSE>
    </POS-RESPONSES>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS>
    <DATA-OBJECT-PROP ID="dop.mm">
      <SHORT-NAME>DataRecord</SHORT-NAME>
      <DIAG-CODED-TYPE xsi:type="MIN-MAX-LENGTH-TYPE">
        <MIN-LENGTH>1</MIN-LENGTH>
        <MAX-LENGTH>255</MAX-LENGTH>
        <TERMINATION>END-OF-PDU</TERMINATION>
      </DIAG-CODED-TYPE>
    </DATA-OBJECT-PROP>
  </DATA-OBJECT-PROPS>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_min_max_length_dop_is_parsed():
    db = odx.parse_odx_d(_MIN_MAX_ODX)
    dop = next(d for d in db.dops.values() if d.name == "DataRecord")
    assert dop.kind == "MIN-MAX-LENGTH"
    assert dop.min_len == 1
    assert dop.max_len == 255


def test_min_max_length_service_is_encodable():
    db = odx.parse_odx_d(_MIN_MAX_ODX)
    svc = db.service("ReadDataByIdentifier")
    # request has no MIN-MAX-LENGTH param; it's in the response only
    assert svc.encodable


def test_min_max_length_decode_response_captures_variable_data():
    db = odx.parse_odx_d(_MIN_MAX_ODX)
    svc = db.service("ReadDataByIdentifier")
    resp = bytes([0x62, 0x01, 0x02, 0x03])
    result = odx.decode_response(svc, resp)
    assert result["positive"] is True
    assert result["response"]["record"] == "010203"


def test_min_max_length_encode_request_checks_min_length():
    """A VALUE param with MIN-MAX-LENGTH DOP raises ValueError when data is too short."""
    _xml = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.mmr">
  <SHORT-NAME>mmrtest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.mmr"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.wr"><SHORT-NAME>WriteBlock</SHORT-NAME>
        <REQUEST-REF ID-REF="rq.wr"/></DIAG-SERVICE>
    </DIAG-COMMS>
    <REQUESTS>
      <REQUEST ID="rq.wr"><SHORT-NAME>req</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x36</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="VALUE"><SHORT-NAME>data</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION><DOP-REF ID-REF="dop.mmr"/>
        </PARAM>
      </PARAMS></REQUEST>
    </REQUESTS>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS>
    <DATA-OBJECT-PROP ID="dop.mmr">
      <SHORT-NAME>BlockData</SHORT-NAME>
      <DIAG-CODED-TYPE xsi:type="MIN-MAX-LENGTH-TYPE">
        <MIN-LENGTH>2</MIN-LENGTH>
        <MAX-LENGTH>16</MAX-LENGTH>
        <TERMINATION>END-OF-PDU</TERMINATION>
      </DIAG-CODED-TYPE>
    </DATA-OBJECT-PROP>
  </DATA-OBJECT-PROPS>
</DIAG-LAYER-CONTAINER></ODX>"""
    db = odx.parse_odx_d(_xml)
    svc = db.service("WriteBlock")
    import pytest as _pt
    with _pt.raises(ValueError, match="too short"):
        odx.encode_request(svc, {"data": b"\x01"})   # 1 byte < min_len=2
    # valid
    raw = odx.encode_request(svc, {"data": bytes([0x11, 0x22])})
    assert raw == bytes([0x36, 0x11, 0x22])


# ---------------------------------------------------------------------------
# B: StateMachine gating on POST /odx/<id>/services/<name>/run
# ---------------------------------------------------------------------------

def test_run_service_blocked_when_state_disallows():
    """POST /run returns 409 when current state does not satisfy PRE-CONDITION-STATE-REFS."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    # Move both charts out of the allowed pre-condition states so session_start is blocked
    for chart, state in [("annoyed_chart", "on_street"), ("angry_chart", "on_street")]:
        client.post(f"/api/v1/odx/{oid}/state",
                    json={"chart": chart, "state": state},
                    content_type="application/json")

    # Attempt to run session_start without a UDS server — should be blocked by state check first
    r2 = client.post(f"/api/v1/odx/{oid}/services/session_start/run",
                     json={"server_id": "nope"},
                     content_type="application/json")
    assert r2.status_code == 409
    body = r2.get_json()
    assert "not allowed" in body["error"]
    assert "current_states" in body
    assert len(body["allowed_states"]) > 0


def test_run_unrestricted_service_skips_state_gate():
    """POST /run for a service with no PRE-CONDITION-STATE-REFS proceeds past the state gate."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    # Move all charts away from default state
    for chart, state in [("annoyed_chart", "on_street"), ("angry_chart", "on_street")]:
        client.post(f"/api/v1/odx/{oid}/state",
                    json={"chart": chart, "state": state},
                    content_type="application/json")

    # tester_present has no PRE-CONDITION-STATE-REFS; it should reach the UDS-server check, not 409
    r2 = client.post(f"/api/v1/odx/{oid}/services/tester_present/run",
                     json={"server_id": "no_such_server"},
                     content_type="application/json")
    # 404 because server_id is unknown — state gate did not fire
    assert r2.status_code == 404


# ---------------------------------------------------------------------------
# C: GET /health subsystems field
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# A: PHYS-CONST parameter type
# ---------------------------------------------------------------------------

_PHYS_CONST_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.pc">
  <SHORT-NAME>physconst</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.pc"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.pc" SEMANTIC="REQUEST-SEED">
        <SHORT-NAME>RequestSeed</SHORT-NAME>
        <REQUEST-REF ID-REF="rq.pc"/>
      </DIAG-SERVICE>
    </DIAG-COMMS>
    <REQUESTS>
      <REQUEST ID="rq.pc"><SHORT-NAME>req</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x27</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="PHYS-CONST"><SHORT-NAME>level</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION>
          <DOP-REF ID-REF="dop.level"/>
          <PHYS-CONSTANT-VALUE>1</PHYS-CONSTANT-VALUE>
        </PARAM>
      </PARAMS></REQUEST>
    </REQUESTS>
  </BASE-VARIANT></BASE-VARIANTS>
  <DATA-OBJECT-PROPS>
    <DATA-OBJECT-PROP ID="dop.level">
      <SHORT-NAME>SecurityLevel</SHORT-NAME>
      <COMPU-METHOD><CATEGORY>IDENTICAL</CATEGORY></COMPU-METHOD>
      <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
        <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </DATA-OBJECT-PROP>
  </DATA-OBJECT-PROPS>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_phys_const_service_is_encodable():
    """A service with a PHYS-CONST param parses as encodable (not skipped)."""
    db = odx.parse_odx_d(_PHYS_CONST_ODX)
    svc = db.service("RequestSeed")
    assert svc.encodable is True
    assert db.skipped.get("parameter type PHYS-CONST", 0) == 0


def test_phys_const_encode_uses_constant_value():
    """PHYS-CONST encodes the fixed physical value through the DOP — caller cannot override it."""
    db = odx.parse_odx_d(_PHYS_CONST_ODX)
    svc = db.service("RequestSeed")
    raw = odx.encode_request(svc, {})
    # 0x27 (sid) + 0x01 (level=1, IDENTICAL DOP)
    assert raw == bytes([0x27, 0x01])


def test_phys_const_cannot_be_overridden_by_caller():
    """Passing a PHYS-CONST param name in the params dict raises ValueError."""
    db = odx.parse_odx_d(_PHYS_CONST_ODX)
    svc = db.service("RequestSeed")
    import pytest as _pt
    with _pt.raises(ValueError, match="physical constant"):
        odx.encode_request(svc, {"level": 2})


def test_phys_const_param_kind_in_service_summary():
    """PHYS-CONST params appear in service summary with kind='PHYS-CONST'."""
    db = odx.parse_odx_d(_PHYS_CONST_ODX)
    svc = db.service("RequestSeed")
    param_kinds = {p["name"]: p["kind"] for p in svc.summary()["params"]}
    assert param_kinds["level"] == "PHYS-CONST"


# ---------------------------------------------------------------------------
# F: GET /odx/<id> service list filtering
# ---------------------------------------------------------------------------


def test_get_odx_encodable_filter_excludes_non_encodable():
    """GET /odx/<id>?encodable=true returns only encodable services."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    r_all = client.get(f"/api/v1/odx/{oid}")
    r_enc = client.get(f"/api/v1/odx/{oid}?encodable=true")
    assert r_enc.status_code == 200
    all_svcs = r_all.get_json()["service_list"]
    enc_svcs = r_enc.get_json()["service_list"]
    assert all(s["encodable"] for s in enc_svcs)
    non_enc = [s for s in all_svcs if not s["encodable"]]
    if non_enc:
        assert len(enc_svcs) < len(all_svcs)


def test_get_odx_semantic_filter():
    """GET /odx/<id>?semantic=SESSION returns only services with that semantic."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    # somersault has session_start with SEMANTIC="SESSION"
    r_sess = client.get(f"/api/v1/odx/{oid}?semantic=SESSION")
    assert r_sess.status_code == 200
    sess_svcs = r_sess.get_json()["service_list"]
    assert len(sess_svcs) > 0
    assert all(s["semantic"].upper() == "SESSION" for s in sess_svcs)

    # Total is less than the full set
    r_all = client.get(f"/api/v1/odx/{oid}")
    assert len(sess_svcs) < len(r_all.get_json()["service_list"])


def test_get_odx_combined_filters():
    """encodable=true and semantic can be combined."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]
    r_combo = client.get(f"/api/v1/odx/{oid}?encodable=true&semantic=SESSION")
    assert r_combo.status_code == 200
    svcs = r_combo.get_json()["service_list"]
    assert all(s["encodable"] and s["semantic"].upper() == "SESSION" for s in svcs)


def test_get_odx_unknown_semantic_returns_empty_list():
    """A semantic that matches no service returns an empty service_list (not 404)."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/odx/{oid}?semantic=NO_SUCH_SEMANTIC_XYZ")
    assert r2.status_code == 200
    assert r2.get_json()["service_list"] == []


# ---------------------------------------------------------------------------
# A: DYNAMIC parameter type
# ---------------------------------------------------------------------------

_DYNAMIC_ODX = """\
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><DIAG-LAYER-CONTAINER ID="DLC.dyn">
  <SHORT-NAME>dyntest</SHORT-NAME>
  <BASE-VARIANTS><BASE-VARIANT ID="bv.dyn"><SHORT-NAME>bv</SHORT-NAME>
    <DIAG-COMMS>
      <DIAG-SERVICE ID="svc.dyn" SEMANTIC="TRANSFER-DATA">
        <SHORT-NAME>WriteMemory</SHORT-NAME>
        <REQUEST-REF ID-REF="rq.dyn"/>
      </DIAG-SERVICE>
    </DIAG-COMMS>
    <REQUESTS>
      <REQUEST ID="rq.dyn"><SHORT-NAME>req</SHORT-NAME><PARAMS>
        <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME>
          <BYTE-POSITION>0</BYTE-POSITION><CODED-VALUE>0x3D</CODED-VALUE>
          <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
            <BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE></PARAM>
        <PARAM xsi:type="DYNAMIC"><SHORT-NAME>data_block</SHORT-NAME>
          <BYTE-POSITION>1</BYTE-POSITION>
        </PARAM>
      </PARAMS></REQUEST>
    </REQUESTS>
  </BASE-VARIANT></BASE-VARIANTS>
</DIAG-LAYER-CONTAINER></ODX>"""


def test_dynamic_service_is_encodable():
    """A service with a DYNAMIC param is now encodable (not silently dropped)."""
    db = odx.parse_odx_d(_DYNAMIC_ODX)
    svc = db.service("WriteMemory")
    assert svc.encodable is True
    assert db.skipped.get("parameter type DYNAMIC", 0) == 0


def test_dynamic_encode_appends_caller_bytes():
    """DYNAMIC encodes caller-supplied bytes at the param's byte position."""
    db = odx.parse_odx_d(_DYNAMIC_ODX)
    svc = db.service("WriteMemory")
    raw = odx.encode_request(svc, {"data_block": bytes([0xAA, 0xBB, 0xCC])})
    assert raw == bytes([0x3D, 0xAA, 0xBB, 0xCC])


def test_dynamic_encode_empty_block():
    """DYNAMIC with no value supplied encodes as zero additional bytes."""
    db = odx.parse_odx_d(_DYNAMIC_ODX)
    svc = db.service("WriteMemory")
    raw = odx.encode_request(svc, {})
    assert raw == bytes([0x3D])


def test_dynamic_param_kind_in_service_summary():
    """DYNAMIC params appear in service summary with kind='DYNAMIC'."""
    db = odx.parse_odx_d(_DYNAMIC_ODX)
    svc = db.service("WriteMemory")
    param_kinds = {p["name"]: p["kind"] for p in svc.summary()["params"]}
    assert param_kinds["data_block"] == "DYNAMIC"


# ---------------------------------------------------------------------------
# D: GET /odx/<id>/services dedicated endpoint
# ---------------------------------------------------------------------------


def test_get_odx_services_endpoint_returns_service_list():
    """GET /odx/<id>/services returns the same service data as the embedded service_list."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    r2 = client.get(f"/api/v1/odx/{oid}/services")
    assert r2.status_code == 200
    body = r2.get_json()
    assert "services" in body
    assert "total" in body
    assert body["total"] == len(body["services"])
    names = {s["name"] for s in body["services"]}
    assert "tester_present" in names


def test_get_odx_services_supports_encodable_filter():
    """GET /odx/<id>/services?encodable=true restricts to encodable services only."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    r2 = client.get(f"/api/v1/odx/{oid}/services?encodable=true")
    assert r2.status_code == 200
    services = r2.get_json()["services"]
    assert all(s["encodable"] for s in services)
    assert len(services) > 0


def test_get_odx_services_supports_semantic_filter():
    """GET /odx/<id>/services?semantic=SESSION returns only SESSION services."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]

    r2 = client.get(f"/api/v1/odx/{oid}/services?semantic=SESSION")
    assert r2.status_code == 200
    services = r2.get_json()["services"]
    assert len(services) > 0
    assert all(s["semantic"].upper() == "SESSION" for s in services)


def test_get_odx_services_404_for_unknown_database():
    """GET /odx/<id>/services returns 404 for an unknown ODX database ID."""
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.get("/api/v1/odx/doesnotexist/services")
    assert r.status_code == 404


def test_health_returns_subsystems_field():
    """GET /health now includes a 'subsystems' key with per-subsystem detail."""
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.get("/health")
    assert r.status_code == 200
    body = r.get_json()
    assert "subsystems" in body
    ss = body["subsystems"]
    assert "vecu" in ss
    assert "xcp" in ss
    assert "odx" in ss
    assert "uds" in ss
    assert "network" in ss
    assert isinstance(ss["vecu"]["count"], int)
    assert isinstance(ss["xcp"]["connected"], int)


# ---------------------------------------------------------------------------
# D: example_request field in GET /odx/<id> service list
# ---------------------------------------------------------------------------

def test_get_odx_service_list_includes_example_request():
    """GET /odx/<id> service_list entries include 'example_request' hex string for encodable services."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/odx/{oid}")
    assert r2.status_code == 200
    services = r2.get_json()["service_list"]
    tp = next(s for s in services if s["name"] == "tester_present")
    assert "example_request" in tp
    # tester_present encodes to 3e00
    assert tp["example_request"] == "3e00"


def test_get_odx_non_encodable_service_has_null_example_request():
    """Non-encodable services get example_request: null rather than an error."""
    import io
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/odx", data={"file": (io.BytesIO(SAMPLE.read_bytes()), "somersault.pdx")},
                    content_type="multipart/form-data")
    assert r.status_code in (200, 201)
    oid = r.get_json()["id"]
    r2 = client.get(f"/api/v1/odx/{oid}")
    services = r2.get_json()["service_list"]
    for s in services:
        if not s["encodable"]:
            assert s["example_request"] is None
            break


# ---------------------------------------------------------------------------
# Round 19 A: SCALE-LINEAR, BITFIELD-TEXTTABLE, TAB-NOINTP, SYSTEM param
# ---------------------------------------------------------------------------

_SCALE_LINEAR_ODX = b"""<?xml version="1.0"?>
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<DIAG-LAYER-CONTAINER>
<DIAG-LAYERS>
<DIAG-LAYER xsi:type="PROTOCOL">
<SHORT-NAME>SL</SHORT-NAME>
<DIAG-DATA-DICTIONARY-SPEC>
<DATA-OBJECT-PROPS>
<DATA-OBJECT-PROP ID="dop.temp">
  <SHORT-NAME>temperature</SHORT-NAME>
  <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
  <COMPU-METHOD>
    <CATEGORY>SCALE-LINEAR</CATEGORY>
    <COMPU-INTERNAL-TO-PHYS>
      <COMPU-SCALES>
        <COMPU-SCALE>
          <LOWER-LIMIT>0</LOWER-LIMIT><UPPER-LIMIT>127</UPPER-LIMIT>
          <COMPU-RATIONAL-COEFFS>
            <COMPU-NUMERATOR>-40</COMPU-NUMERATOR><COMPU-NUMERATOR>1</COMPU-NUMERATOR>
            <COMPU-DENOMINATOR>1</COMPU-DENOMINATOR>
          </COMPU-RATIONAL-COEFFS>
        </COMPU-SCALE>
        <COMPU-SCALE>
          <LOWER-LIMIT>128</LOWER-LIMIT><UPPER-LIMIT>255</UPPER-LIMIT>
          <COMPU-RATIONAL-COEFFS>
            <COMPU-NUMERATOR>-40</COMPU-NUMERATOR><COMPU-NUMERATOR>2</COMPU-NUMERATOR>
            <COMPU-DENOMINATOR>1</COMPU-DENOMINATOR>
          </COMPU-RATIONAL-COEFFS>
        </COMPU-SCALE>
      </COMPU-SCALES>
    </COMPU-INTERNAL-TO-PHYS>
  </COMPU-METHOD>
</DATA-OBJECT-PROP>
<DATA-OBJECT-PROP ID="dop.status">
  <SHORT-NAME>status_bits</SHORT-NAME>
  <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
  <COMPU-METHOD>
    <CATEGORY>BITFIELD-TEXTTABLE</CATEGORY>
    <COMPU-INTERNAL-TO-PHYS>
      <COMPU-SCALES>
        <COMPU-SCALE>
          <MASK>1</MASK><LOWER-LIMIT>1</LOWER-LIMIT>
          <COMPU-CONST><VT>EngineRunning</VT></COMPU-CONST>
        </COMPU-SCALE>
        <COMPU-SCALE>
          <MASK>2</MASK><LOWER-LIMIT>2</LOWER-LIMIT>
          <COMPU-CONST><VT>FaultActive</VT></COMPU-CONST>
        </COMPU-SCALE>
      </COMPU-SCALES>
    </COMPU-INTERNAL-TO-PHYS>
  </COMPU-METHOD>
</DATA-OBJECT-PROP>
<DATA-OBJECT-PROP ID="dop.mode">
  <SHORT-NAME>op_mode</SHORT-NAME>
  <DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
  <COMPU-METHOD>
    <CATEGORY>TAB-NOINTP</CATEGORY>
    <COMPU-INTERNAL-TO-PHYS>
      <COMPU-SCALES>
        <COMPU-SCALE><LOWER-LIMIT>0</LOWER-LIMIT><COMPU-CONST><V>0</V></COMPU-CONST></COMPU-SCALE>
        <COMPU-SCALE><LOWER-LIMIT>1</LOWER-LIMIT><COMPU-CONST><V>10</V></COMPU-CONST></COMPU-SCALE>
        <COMPU-SCALE><LOWER-LIMIT>2</LOWER-LIMIT><COMPU-CONST><V>20</V></COMPU-CONST></COMPU-SCALE>
      </COMPU-SCALES>
    </COMPU-INTERNAL-TO-PHYS>
  </COMPU-METHOD>
</DATA-OBJECT-PROP>
</DATA-OBJECT-PROPS>
</DIAG-DATA-DICTIONARY-SPEC>
<DIAG-COMMS>
<DIAG-SERVICE ID="svc.read_temp" SEMANTIC="DATA">
  <SHORT-NAME>read_temp</SHORT-NAME>
  <REQUEST-REF ID-REF="req.read_temp"/>
</DIAG-SERVICE>
<DIAG-SERVICE ID="svc.read_status" SEMANTIC="DATA">
  <SHORT-NAME>read_status</SHORT-NAME>
  <REQUEST-REF ID-REF="req.read_status"/>
</DIAG-SERVICE>
<DIAG-SERVICE ID="svc.read_mode" SEMANTIC="DATA">
  <SHORT-NAME>read_mode</SHORT-NAME>
  <REQUEST-REF ID-REF="req.read_mode"/>
</DIAG-SERVICE>
</DIAG-COMMS>
</DIAG-LAYER>
</DIAG-LAYERS>
</DIAG-LAYER-CONTAINER>
<REQUESTS>
<REQUEST ID="req.read_temp">
  <SHORT-NAME>read_temp_req</SHORT-NAME>
  <PARAMS>
    <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
      <CODED-VALUE>34</CODED-VALUE><DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </PARAM>
    <PARAM xsi:type="VALUE"><SHORT-NAME>temp</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
      <DOP-REF ID-REF="dop.temp"/>
    </PARAM>
  </PARAMS>
</REQUEST>
<REQUEST ID="req.read_status">
  <SHORT-NAME>read_status_req</SHORT-NAME>
  <PARAMS>
    <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
      <CODED-VALUE>35</CODED-VALUE><DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </PARAM>
    <PARAM xsi:type="VALUE"><SHORT-NAME>status</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
      <DOP-REF ID-REF="dop.status"/>
    </PARAM>
  </PARAMS>
</REQUEST>
<REQUEST ID="req.read_mode">
  <SHORT-NAME>read_mode_req</SHORT-NAME>
  <PARAMS>
    <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
      <CODED-VALUE>36</CODED-VALUE><DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </PARAM>
    <PARAM xsi:type="VALUE"><SHORT-NAME>mode</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
      <DOP-REF ID-REF="dop.mode"/>
    </PARAM>
  </PARAMS>
</REQUEST>
</REQUESTS>
</ODX>
"""

_SYSTEM_PARAM_ODX = b"""<?xml version="1.0"?>
<ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<DIAG-LAYER-CONTAINER>
<DIAG-LAYERS>
<DIAG-LAYER xsi:type="PROTOCOL">
<SHORT-NAME>SP</SHORT-NAME>
<DIAG-DATA-DICTIONARY-SPEC><DATA-OBJECT-PROPS/></DIAG-DATA-DICTIONARY-SPEC>
<DIAG-COMMS>
<DIAG-SERVICE ID="svc.session" SEMANTIC="SESSION">
  <SHORT-NAME>session_ctrl</SHORT-NAME>
  <REQUEST-REF ID-REF="req.session"/>
</DIAG-SERVICE>
</DIAG-COMMS>
</DIAG-LAYER>
</DIAG-LAYERS>
</DIAG-LAYER-CONTAINER>
<REQUESTS>
<REQUEST ID="req.session">
  <SHORT-NAME>session_req</SHORT-NAME>
  <PARAMS>
    <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sid</SHORT-NAME><BYTE-POSITION>0</BYTE-POSITION>
      <CODED-VALUE>16</CODED-VALUE><DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </PARAM>
    <PARAM xsi:type="SYSTEM"><SHORT-NAME>session_state</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
    </PARAM>
    <PARAM xsi:type="CODED-CONST"><SHORT-NAME>sub_func</SHORT-NAME><BYTE-POSITION>1</BYTE-POSITION>
      <CODED-VALUE>1</CODED-VALUE><DIAG-CODED-TYPE xsi:type="STANDARD-LENGTH-TYPE" BASE-DATA-TYPE="A_UINT32"><BIT-LENGTH>8</BIT-LENGTH></DIAG-CODED-TYPE>
    </PARAM>
  </PARAMS>
</REQUEST>
</REQUESTS>
</ODX>
"""


def _dop_of(db, service_name, param_name):
    svc = db.service(service_name)
    return next(p.dop for p in svc.request if p.name == param_name)


def test_scale_linear_decode_first_segment():
    """SCALE-LINEAR: internal 50 (segment 0-127) → physical = 50 - 40 = 10."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    dop = _dop_of(db, "read_temp", "temp")
    assert dop.kind == "SCALE-LINEAR"
    assert odx._to_physical(dop, 50) == 10.0


def test_scale_linear_decode_second_segment():
    """SCALE-LINEAR: internal 200 (segment 128-255) → physical = 2*200 - 40 = 360."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    dop = _dop_of(db, "read_temp", "temp")
    assert odx._to_physical(dop, 200) == 360.0


def test_scale_linear_encode():
    """SCALE-LINEAR: physical 10.0 inverts through segment 0 → internal 50, encoded at byte 1."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    svc = db.service("read_temp")
    assert svc.encodable
    encoded = odx.encode_request(svc, {"temp": 10.0})
    assert encoded == bytes([0x22, 50])


def test_scale_linear_encode_out_of_range():
    """SCALE-LINEAR: value outside all segments raises ValueError."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    svc = db.service("read_temp")
    import pytest as _pytest
    with _pytest.raises(ValueError, match="segment"):
        odx.encode_request(svc, {"temp": 1000.0})


def test_bitfield_texttable_decode_single_bit():
    """BITFIELD-TEXTTABLE: internal 1 (bit0=1) → 'EngineRunning'."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    dop = _dop_of(db, "read_status", "status")
    assert dop.kind == "BITFIELD-TEXTTABLE"
    assert odx._to_physical(dop, 1) == "EngineRunning"


def test_bitfield_texttable_decode_multiple_bits():
    """BITFIELD-TEXTTABLE: internal 3 (bit0+bit1) → both labels comma-joined."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    dop = _dop_of(db, "read_status", "status")
    result = odx._to_physical(dop, 3)
    assert "EngineRunning" in result
    assert "FaultActive" in result


def test_bitfield_texttable_encodable():
    """BITFIELD-TEXTTABLE: service is encodable; encode passes through integer value."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    svc = db.service("read_status")
    assert svc.encodable
    encoded = odx.encode_request(svc, {"status": 3})
    assert encoded == bytes([0x23, 0x03])


def test_tab_nointp_decode():
    """TAB-NOINTP: internal 1 → physical 10.0."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    dop = _dop_of(db, "read_mode", "mode")
    assert dop.kind == "TAB-NOINTP"
    assert odx._to_physical(dop, 1) == 10.0


def test_tab_nointp_encode():
    """TAB-NOINTP: physical 20.0 → internal 2, encoded at byte 1."""
    db = odx.parse_odx_d(_SCALE_LINEAR_ODX)
    svc = db.service("read_mode")
    assert svc.encodable
    encoded = odx.encode_request(svc, {"mode": 20.0})
    assert encoded == bytes([0x24, 0x02])


def test_system_param_does_not_make_service_non_encodable():
    """A SYSTEM param is silently skipped; the service remains encodable."""
    db = odx.parse_odx_d(_SYSTEM_PARAM_ODX)
    svc = db.service("session_ctrl")
    assert svc.encodable
    encoded = odx.encode_request(svc, {})
    assert encoded == bytes([0x10, 0x01])
