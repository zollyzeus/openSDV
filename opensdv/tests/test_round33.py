"""Round 33: gateway — transform rules, auth, REST API."""
import pytest

from opensdv.core.gateway import validate, apply_transform, _parse_transform, Gateway


# ---- 33.1 transform parsing and application ---------------------------------

def test_parse_transform_basic():
    ops = _parse_transform([{"offset": 0, "mask": 0xF0, "value": 0x0A}])
    assert len(ops) == 1
    assert ops[0] == {"offset": 0, "mask": 0xF0, "value": 0x0A}


def test_parse_transform_empty_list():
    assert _parse_transform([]) == []
    assert _parse_transform(None) == []


def test_parse_transform_bad_offset():
    with pytest.raises(ValueError, match="offset"):
        _parse_transform([{"offset": 100, "mask": 0xFF, "value": 0}])


def test_apply_transform_mask_value():
    # new_byte = (0xAB & 0xF0) | 0x0A = 0xAA
    result = apply_transform(bytes([0xAB, 0x00]), [{"offset": 0, "mask": 0xF0, "value": 0x0A}])
    assert result[0] == 0xAA
    assert result[1] == 0x00


def test_apply_transform_overwrite_byte():
    result = apply_transform(bytes([0xFF, 0xFF]), [{"offset": 1, "mask": 0x00, "value": 0x42}])
    assert result[1] == 0x42


def test_apply_transform_offset_beyond_length_ignored():
    result = apply_transform(bytes([0xAA]), [{"offset": 5, "mask": 0x00, "value": 0xFF}])
    assert result == bytes([0xAA])  # out-of-range offset: data unchanged


def test_apply_transform_multiple_ops():
    data = bytes([0x00, 0x00, 0x00])
    ops = [{"offset": 0, "mask": 0x00, "value": 0xAA},
           {"offset": 2, "mask": 0x00, "value": 0xBB}]
    result = apply_transform(data, ops)
    assert result == bytes([0xAA, 0x00, 0xBB])


def test_apply_transform_no_ops_unchanged():
    data = bytes([1, 2, 3])
    assert apply_transform(data, []) is data


# ---- 33.2 validate loop detection -------------------------------------------

def test_validate_loop_rejected():
    rules = [{"src": "vcan0", "dst": "vcan1"}, {"src": "vcan1", "dst": "vcan0"}]
    with pytest.raises(ValueError, match="loop"):
        validate(rules)


def test_validate_self_loop_rejected():
    with pytest.raises(ValueError, match="itself"):
        validate([{"src": "vcan0", "dst": "vcan0"}])


def test_validate_missing_src_rejected():
    with pytest.raises(ValueError, match="src"):
        validate([{"dst": "vcan1"}])


def test_validate_stores_parsed_transform():
    rules = validate([{"src": "vcan0", "dst": "vcan1",
                       "transform": [{"offset": 0, "mask": 255, "value": 0}]}])
    assert rules[0]["transform"][0]["offset"] == 0


# ---- 33.3 REST API ----------------------------------------------------------

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_get_gateway_empty(client):
    r = client.get("/api/v1/gateway")
    assert r.status_code == 200
    body = r.get_json()
    assert body["rules"] == []
    assert body["forwarded"] == 0


def test_start_gateway_bad_rules(client):
    r = client.post("/api/v1/gateway", json={"rules": [{"src": "vcan0"}]})
    assert r.status_code == 400


def test_start_gateway_loop_rejected(client):
    rules = [{"src": "vcan0", "dst": "vcan1"}, {"src": "vcan1", "dst": "vcan0"}]
    r = client.post("/api/v1/gateway", json={"rules": rules})
    assert r.status_code == 400


def test_start_gateway_bad_transform(client):
    r = client.post("/api/v1/gateway", json={
        "rules": [{"src": "vcan0", "dst": "vcan1",
                   "transform": [{"offset": 200, "mask": 0}]}]})
    assert r.status_code == 400


def test_stop_gateway(client):
    r = client.delete("/api/v1/gateway")
    assert r.status_code == 200


def test_gateway_requires_auth(client):
    from opensdv.web.app import create_app
    bare = create_app().test_client()
    r = bare.post("/api/v1/gateway", json={"rules": []},
                  headers={"Authorization": "Bearer invalid-token"})
    assert r.status_code in (401, 403)
