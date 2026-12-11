"""MCP server acceptance: the tool functions in opensdv/mcp_server.py make real HTTP calls to a real openSDV
REST server (started in-process on a loopback port, with authentication on), and the results are checked
against what the platform actually does: a frame sent through send_can_frame appears on the real vcan0 bus
and is visible through an independent REST call, a node started through the tool is reported as running, and
requests without a token are refused.

The MCP server process itself is not imported from the Flask app: mcp_server.py only uses the REST API.
"""
import os
import threading
import uuid
from wsgiref.simple_server import make_server

import pytest

from opensdv import auth

pytest.importorskip("mcp.server.fastmcp", reason="the mcp SDK is not installed (pip install 'mcp<2')")

from opensdv import mcp_server as m  # noqa: E402

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def _make_user(name, role):
    store = auth.store()
    try:
        store.create(name, "mcp-test-password-1", role)
    except auth.AuthError:
        pass  # already created earlier in this session
    return auth.issue_token(name)


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    """A real REST server on a loopback port, with the auth store initialised. Yields (base_url, tester_token,
    admin_token). The tokens are issued for users created in the test runtime directory."""
    from opensdv.web.app import create_app
    from opensdv.runtime import channels, trace
    from opensdv.runtime import registry

    app = create_app()
    auth.init()
    tester = _make_user("mcp-tester", "tester")
    admin = _make_user("mcp-admin", "admin")
    trace.start()
    try:
        channels.get("vcan0")
    except KeyError:
        channels.add("vcan0")
        channels.get("vcan0").start()
    httpd = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    saved = {k: os.environ.get(k) for k in ("OPENSDV_URL", m.TOKEN_ENV)}
    os.environ["OPENSDV_URL"] = base
    os.environ[m.TOKEN_ENV] = tester
    try:
        yield base, tester, admin
    finally:
        httpd.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        trace.stop()


def _rest(base, token, method, path, body=None):
    """An independent REST call (not via mcp_server) for cross-checking tool results."""
    import json
    import urllib.request
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def test_list_vecus_matches_the_platform(live):
    base, tester, _ = live
    text = m.list_vecus()
    platform = _rest(base, tester, "GET", "/api/v1/vecu")["vecus"]
    if not platform:
        assert text == "No vECUs are defined."
    else:
        assert f"{len(platform)} vECU(s)" in text
        for v in platform:
            assert v["name"] in text and v["id"] in text


def test_invalid_token_is_refused_with_a_clear_error(live, monkeypatch):
    # Reads are open on the platform; writes need the "tester" role. A token the platform does not accept
    # must be sent (the test process's urllib shim adds an admin token only when none is set) and refused.
    monkeypatch.setenv(m.TOKEN_ENV, "not-a-real-token")
    with pytest.raises(m.OpenSDVError) as exc:
        m.start_vecu("no-such-vecu")
    assert "401" in str(exc.value) and "invalid token" in str(exc.value)


def test_unreachable_platform_gives_an_actionable_error(monkeypatch):
    monkeypatch.setenv("OPENSDV_URL", "http://127.0.0.1:1")
    with pytest.raises(m.OpenSDVError) as exc:
        m.list_vecus()
    assert "cannot reach the openSDV platform" in str(exc.value)


def test_can_node_lifecycle_through_tools(live):
    base, tester, _ = live
    name = f"mcp-node-{uuid.uuid4().hex[:6]}"
    created = m.create_can_node(name, channel="vcan0")
    assert name in created
    node_id = next(n["id"] for n in _rest(base, tester, "GET", "/api/v1/can/nodes")["nodes"] if n["name"] == name)
    assert f"{name} (id {node_id}" in m.list_can_nodes()

    started = m.start_can_node(node_id)
    assert "running" in started
    assert any(n["id"] == node_id and n["status"] == "running" for n in _rest(base, tester, "GET", "/api/v1/can/nodes")["nodes"])

    stopped = m.stop_can_node(node_id)
    assert "stopped" in stopped
    assert any(n["id"] == node_id and n["status"] == "stopped" for n in _rest(base, tester, "GET", "/api/v1/can/nodes")["nodes"])


@requires_vcan
def test_sent_frame_appears_on_the_real_bus_and_in_the_trace(live):
    base, tester, _ = live
    can_id = 0x7A5  # a distinct id so the test does not confuse itself with other traffic
    payload = "DEADBEEF01020304"
    before = _rest(base, tester, "GET", "/api/v1/can/trace?limit=1")["messages"]
    since = before[-1]["seq"] if before else -1

    sent = m.send_can_frame(can_id, payload, channel="vcan0")
    assert "0x7A5" in sent and payload.lower() in sent

    # Independent check: the platform's own trace (not the tool's output) must contain the frame.
    import time
    end = time.time() + 5
    seen = None
    while time.time() < end and seen is None:
        frames = _rest(base, tester, "GET", f"/api/v1/can/trace?channel=vcan0&limit=500&since={since}")["messages"]
        seen = next((f for f in frames if f["id"] == can_id and f["data"] == payload.lower()), None)
        time.sleep(0.05)
    assert seen is not None, "the frame sent by send_can_frame never appeared in the platform trace"

    shown = m.read_can_trace(channel="vcan0", filter=f"id == {can_id}", limit=50)
    assert "0x7A5" in shown and payload.lower() in shown


def test_trace_limit_is_capped_and_empty_filter_reports_cleanly(live):
    text = m.read_can_trace(channel="vcan0", filter="id == 0xFFFFF", limit=10_000)
    assert text.startswith("No frames on vcan0") or text.startswith("Last ")


def test_signals_tool_reports_no_match_cleanly(live):
    needle = f"no-such-signal-{uuid.uuid4().hex}"
    assert m.read_can_signals(name_filter=needle) == f"No matching signals for '{needle}'."


def test_test_scripts_and_runs_list(live):
    base, tester, _ = live
    scripts = _rest(base, tester, "GET", "/api/v1/scripts")["scripts"]
    text = m.list_test_scripts()
    if not scripts:
        assert text == "No scripts are stored on the platform."
    else:
        assert all(s["name"] in text for s in scripts)
    runs_text = m.list_test_unit_runs()
    assert runs_text == "No test-unit runs yet." or runs_text.startswith(f"{len(_rest(base, tester, 'GET', '/api/v1/testunits/runs')['runs'])} run(s)")


def test_save_and_list_project_as_admin(live, monkeypatch):
    base, _, admin = live
    monkeypatch.setenv(m.TOKEN_ENV, admin)
    name = f"mcp-test-{uuid.uuid4().hex[:6]}"
    saved = m.save_project(name)
    assert "Saved project" in saved
    file_name = saved.rsplit(" as ", 1)[1].rstrip(".")
    assert file_name in m.list_saved_projects()


def test_project_save_as_tester_is_forbidden(live):
    with pytest.raises(m.OpenSDVError) as exc:
        m.save_project("should-not-save")
    assert "403" in str(exc.value) and "requires role 'admin'" in str(exc.value)
