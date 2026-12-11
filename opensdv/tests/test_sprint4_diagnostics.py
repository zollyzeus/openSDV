"""Sprint 4: Diagnostics — 0x19 subfunctions, diag CAPL API, udsoncan integration."""
import pytest
from opensdv.protocols.uds import UdsServer
from opensdv.protocols.diag_capl import DiagClient, DiagLoopback, DiagError


def _server_with_dtcs():
    s = UdsServer("vcan0")
    s.dtcs = {
        0x010203: 0x01,   # testFailed
        0x040506: 0x08,   # confirmed
        0x070809: 0x21,   # testFailed + permanentDTC
        0x0A0B0C: 0x20,   # permanentDTC only
    }
    return s


def _client(server=None):
    srv = server or _server_with_dtcs()
    return DiagClient(DiagLoopback(srv))


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x01: ReportNumberOfDTCByStatusMask
# ---------------------------------------------------------------------------

def test_0x19_01_count_all():
    client = _client()
    count = client.read_dtc_count(0xFF)
    assert count == 4


def test_0x19_01_count_by_mask():
    client = _client()
    # Only DTCs with bit 0 set (testFailed): 0x010203 (0x01) and 0x070809 (0x21)
    count = client.read_dtc_count(0x01)
    assert count == 2


def test_0x19_01_count_empty():
    s = UdsServer("vcan0")
    client = _client(s)
    assert client.read_dtc_count(0xFF) == 0


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x02: ReportDTCByStatusMask
# ---------------------------------------------------------------------------

def test_0x19_02_all_dtcs():
    client = _client()
    dtcs = client.read_dtc_by_status(0xFF)
    codes = [d[0] for d in dtcs]
    assert 0x010203 in codes
    assert 0x040506 in codes
    assert len(dtcs) == 4


def test_0x19_02_filtered_by_mask():
    client = _client()
    dtcs = client.read_dtc_by_status(0x01)
    codes = [d[0] for d in dtcs]
    assert 0x010203 in codes
    assert 0x070809 in codes
    assert 0x040506 not in codes  # 0x08 & 0x01 == 0
    assert 0x0A0B0C not in codes  # 0x20 & 0x01 == 0


def test_0x19_02_status_field():
    client = _client()
    dtcs = client.read_dtc_by_status(0xFF)
    by_code = dict(dtcs)
    assert by_code[0x010203] == 0x01
    assert by_code[0x040506] == 0x08


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x06: ReportDTCExtDataRecordByDTCNumber
# ---------------------------------------------------------------------------

def test_0x19_06_known_dtc():
    s = _server_with_dtcs()
    # Direct server call
    resp = s.handle(bytes([0x19, 0x06, 0x01, 0x02, 0x03, 0xFF]))
    assert resp[0] == 0x59
    assert resp[1] == 0x06


def test_0x19_06_unknown_dtc():
    s = _server_with_dtcs()
    resp = s.handle(bytes([0x19, 0x06, 0xFF, 0xFF, 0xFF, 0xFF]))
    assert resp[0] == 0x7F  # negative response


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x0A: ReportSupportedDTCs
# ---------------------------------------------------------------------------

def test_0x19_0a_supported():
    client = _client()
    dtcs = client.read_supported_dtcs()
    assert len(dtcs) == 4


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x0F: ReportFirstTestFailedDTC
# ---------------------------------------------------------------------------

def test_0x19_0f_first_failed():
    client = _client()
    result = client.read_first_failed_dtc()
    assert result is not None
    code, status = result
    assert status & 0x01  # testFailed bit set


def test_0x19_0f_no_failed():
    s = UdsServer("vcan0")
    s.dtcs = {0x010203: 0x08}  # confirmed but not testFailed
    client = _client(s)
    result = client.read_first_failed_dtc()
    assert result is None


# ---------------------------------------------------------------------------
# 0x19 subfunction 0x17: ReportDTCWithPermanentStatus
# ---------------------------------------------------------------------------

def test_0x19_17_permanent():
    client = _client()
    dtcs = client.read_permanent_dtcs()
    codes = [d[0] for d in dtcs]
    assert 0x070809 in codes  # 0x21 has bit 5 set
    assert 0x0A0B0C in codes  # 0x20 has bit 5 set
    assert 0x010203 not in codes  # 0x01 does not have bit 5


# ---------------------------------------------------------------------------
# 0x14 ClearDTCs
# ---------------------------------------------------------------------------

def test_clear_dtc_all():
    s = _server_with_dtcs()
    client = _client(s)
    assert client.clear_dtc(0xFFFFFF)
    assert client.read_dtc_count(0xFF) == 0


def test_clear_dtc_specific():
    s = _server_with_dtcs()
    client = _client(s)
    assert client.clear_dtc(0x010203)
    dtcs = client.read_dtc_by_status(0xFF)
    codes = [d[0] for d in dtcs]
    assert 0x010203 not in codes
    assert 0x040506 in codes


# ---------------------------------------------------------------------------
# 0x22 ReadDataByIdentifier
# ---------------------------------------------------------------------------

def test_read_did_vin():
    s = UdsServer("vcan0")
    client = _client(s)
    data = client.read_did(0xF190)
    assert data == b"OPENSDVVIN0000001"


def test_read_did_unknown():
    s = UdsServer("vcan0")
    client = _client(s)
    with pytest.raises(DiagError):
        client.read_did(0x1234)


# ---------------------------------------------------------------------------
# 0x2E WriteDataByIdentifier
# ---------------------------------------------------------------------------

def test_write_did():
    s = UdsServer("vcan0")
    s.session = 0x02  # programming session required for write
    client = _client(s)
    result = client.write_did(0x1234, b"\x01\x02\x03")
    # May fail (no such DID registered) but should not crash
    assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# 0x27 SecurityAccess
# ---------------------------------------------------------------------------

def test_security_access():
    s = UdsServer("vcan0", security="xor-demo")
    client = _client(s)
    # XOR demo key: seed XOR 0x5A3C (see opensdv/protocols/security.py)
    result = client.security_access(lambda seed: seed ^ 0x5A3C)
    assert result is True


def test_security_access_wrong_key():
    s = UdsServer("vcan0", security="xor-demo")
    client = _client(s)
    result = client.security_access(lambda seed: seed ^ 0x1234)  # wrong key
    assert result is False


# ---------------------------------------------------------------------------
# 0x10 SessionControl + 0x11 ECUReset
# ---------------------------------------------------------------------------

def test_session_control():
    s = UdsServer("vcan0")
    client = _client(s)
    resp = client.session_control(0x02)
    assert resp[0] == 0x50


def test_ecu_reset():
    reset_called = []
    s = UdsServer("vcan0", on_reset=lambda: reset_called.append(True))
    client = _client(s)
    resp = client.ecu_reset(0x01)
    assert resp[0] == 0x51


# ---------------------------------------------------------------------------
# DiagClient get_last_response / get_last_nrc
# ---------------------------------------------------------------------------

def test_get_last_response():
    s = UdsServer("vcan0")
    client = _client(s)
    client.read_did(0xF190)
    resp = client.get_last_response()
    assert resp[0] == 0x62


def test_get_last_nrc_on_error():
    s = UdsServer("vcan0")
    client = _client(s)
    try:
        client.read_did(0xBEEF)
    except DiagError as e:
        assert e.nrc != 0
    assert client.get_last_nrc() != 0


# ---------------------------------------------------------------------------
# udsoncan oracle integration
# ---------------------------------------------------------------------------

def test_udsoncan_integration_read_did():
    udsoncan = pytest.importorskip("udsoncan")
    from opensdv.protocols.diag_udsoncan import make_udsoncan_client
    s = UdsServer("vcan0")
    did_config = {0xF190: udsoncan.AsciiCodec(17)}
    client = make_udsoncan_client(s, did_config=did_config)
    resp = client.read_data_by_identifier([0xF190])
    assert resp is not None


def test_udsoncan_integration_session():
    pytest.importorskip("udsoncan")
    from opensdv.protocols.diag_udsoncan import make_udsoncan_client
    s = UdsServer("vcan0")
    client = make_udsoncan_client(s)
    resp = client.change_session(0x02)
    assert resp is not None


def test_udsoncan_integration_dtc():
    pytest.importorskip("udsoncan")
    from opensdv.protocols.diag_udsoncan import make_udsoncan_client
    s = _server_with_dtcs()
    client = make_udsoncan_client(s)
    resp = client.get_dtc_by_status_mask(0xFF)
    # Should not raise; response depends on udsoncan's parsing
    assert resp is not None
