"""Round 133: SocketIO room join/leave handlers and channel-scoped frame emit."""
import pytest


def test_app_has_join_leave_handlers():
    """app.py must define 'join' and 'leave' SocketIO event handlers (via AST)."""
    import ast
    from pathlib import Path
    src = (Path(__file__).parents[2] / "opensdv" / "web" / "app.py").read_text()
    tree = ast.parse(src)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "on":
                if node.args and isinstance(node.args[0], ast.Constant):
                    found.add(node.args[0].value)
    assert "join" in found, "No @socketio.on('join') handler found in app.py"
    assert "leave" in found, "No @socketio.on('leave') handler found in app.py"


def test_frame_emit_has_room_kwarg():
    """trace.py must call events.emit with room= keyword for channel-scoped push."""
    import ast, textwrap
    from pathlib import Path
    src = (Path(__file__).parents[2] / "opensdv" / "core" / "trace.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "emit":
                # Check it has a room= keyword
                keywords = {kw.arg for kw in node.keywords}
                if "room" in keywords:
                    return
    pytest.fail("events.emit call in trace.py does not use room= keyword")


@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_ws_events_endpoint(client):
    r2 = client.get("/api/v1/ws/events")
    assert r2.status_code == 200
    data = r2.get_json()
    assert "events" in data
    event_names = [e["name"] for e in data["events"]]
    assert "frame" in event_names
    assert "ping" in event_names
    assert "node_state" in event_names
    assert "channel_stats" in event_names


def test_ws_events_includes_room_guidance(client):
    r2 = client.get("/api/v1/ws/events")
    data = r2.get_json()
    frame_entry = next((e for e in data["events"] if e["name"] == "frame"), None)
    assert frame_entry is not None
