"""Round 109/110: MCP tool server."""
import pytest


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


# ── 109.1 GET /mcp/tools ───────────────────────────────────────────────────────

def test_list_tools_200(client):
    r = client.get("/api/v1/mcp/tools")
    assert r.status_code == 200


def test_list_tools_has_tools(client):
    data = client.get("/api/v1/mcp/tools").get_json()
    assert "tools" in data
    assert data["count"] > 0


def test_list_tools_schema_present(client):
    data = client.get("/api/v1/mcp/tools").get_json()
    for tool in data["tools"]:
        assert "name" in tool
        assert "description" in tool
        assert "inputSchema" in tool


# ── 109.2 POST /mcp/tools/<name> ──────────────────────────────────────────────

def test_get_signals_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_signals", json={})
    assert r.status_code == 200


def test_get_signals_tool_has_result(client):
    data = client.post("/api/v1/mcp/tools/get_signals", json={}).get_json()
    assert "result" in data
    assert "signals" in data["result"]


def test_get_alerts_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_alerts", json={})
    assert r.status_code == 200


def test_get_dtcs_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_dtcs", json={})
    assert r.status_code == 200


def test_get_audit_log_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_audit_log", json={"limit": 5})
    assert r.status_code == 200


def test_get_nodes_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_nodes", json={})
    assert r.status_code == 200


def test_get_system_status_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_system_status", json={})
    assert r.status_code == 200


def test_get_system_status_has_fields(client):
    data = client.post("/api/v1/mcp/tools/get_system_status", json={}).get_json()
    result = data["result"]
    assert "channels" in result
    assert "signals" in result


def test_unknown_tool_404(client):
    r = client.post("/api/v1/mcp/tools/no_such_tool", json={})
    assert r.status_code == 404


# ── 110: Recording and routing MCP tools ──────────────────────────────────────

def test_start_recording_tool_200(client):
    r = client.post("/api/v1/mcp/tools/start_recording", json={"name": "mcp_test"})
    assert r.status_code == 200


def test_start_recording_tool_returns_session(client):
    data = client.post("/api/v1/mcp/tools/start_recording", json={"name": "mcp_sess"}).get_json()
    assert "session" in data["result"]
    assert "id" in data["result"]["session"]


def test_list_routing_rules_tool_200(client):
    r = client.post("/api/v1/mcp/tools/list_routing_rules", json={})
    assert r.status_code == 200


def test_get_trace_tool_200(client):
    r = client.post("/api/v1/mcp/tools/get_trace", json={"limit": 10})
    assert r.status_code == 200


def test_get_trace_tool_has_frames(client):
    data = client.post("/api/v1/mcp/tools/get_trace", json={"limit": 10}).get_json()
    assert "frames" in data["result"]
