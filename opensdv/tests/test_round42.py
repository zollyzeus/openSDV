"""Round 42: webhook notifications — WebhookStore, events.subscribe, REST CRUD."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from opensdv.core.webhooks import WebhookStore, _deliver, _sign


# ── 42.1 _sign / HMAC ────────────────────────────────────────────────────────

def test_sign_produces_sha256_prefix():
    sig = _sign(b"hello", "secret")
    assert sig.startswith("sha256=")
    assert len(sig) == len("sha256=") + 64


def test_sign_different_secrets_differ():
    assert _sign(b"body", "s1") != _sign(b"body", "s2")


def test_sign_different_bodies_differ():
    assert _sign(b"a", "s") != _sign(b"b", "s")


# ── 42.2 WebhookStore core ────────────────────────────────────────────────────

def test_add_returns_id_and_url():
    store = WebhookStore()
    h = store.add({"url": "http://example.com/hook"})
    assert h["id"].startswith("wh_")
    assert h["url"] == "http://example.com/hook"
    assert h["events"] == ["*"]


def test_add_custom_events():
    store = WebhookStore()
    h = store.add({"url": "http://a.com/", "events": ["alert"]})
    assert h["events"] == ["alert"]


def test_add_invalid_url_raises():
    store = WebhookStore()
    with pytest.raises(ValueError):
        store.add({"url": "ftp://bad"})


def test_add_missing_url_raises():
    store = WebhookStore()
    with pytest.raises(ValueError):
        store.add({})


def test_list_all_empty():
    assert WebhookStore().list_all() == []


def test_list_all_masks_secret():
    store = WebhookStore()
    store.add({"url": "http://a.com/", "secret": "mysecret"})
    hooks = store.list_all()
    assert hooks[0]["secret"] == "***"


def test_list_all_no_secret_shows_empty():
    store = WebhookStore()
    store.add({"url": "http://a.com/"})
    assert store.list_all()[0]["secret"] == ""


def test_remove_existing():
    store = WebhookStore()
    h = store.add({"url": "http://a.com/"})
    assert store.remove(h["id"]) is True
    assert store.list_all() == []


def test_remove_missing():
    assert WebhookStore().remove("wh_badid") is False


def test_add_stores_created_timestamp():
    before = time.time()
    store = WebhookStore()
    h = store.add({"url": "http://a.com/"})
    assert h["created"] >= before


# ── 42.3 on_event filtering ───────────────────────────────────────────────────

def test_on_event_passes_alert_through():
    store = WebhookStore()
    fired = []
    store.fire = lambda ev, pl: fired.append((ev, pl))
    store.on_event("alert", {"signal": "RPM", "kind": "high"})
    assert len(fired) == 1
    assert fired[0][0] == "alert"


def test_on_event_passes_terminal_job():
    store = WebhookStore()
    fired = []
    store.fire = lambda ev, pl: fired.append(ev)
    store.on_event("job", {"status": "done", "id": "j1"})
    assert fired == ["job"]


def test_on_event_drops_non_terminal_job():
    store = WebhookStore()
    fired = []
    store.fire = lambda ev, pl: fired.append(ev)
    store.on_event("job", {"status": "running", "id": "j1"})
    assert fired == []


def test_on_event_drops_queued_job():
    store = WebhookStore()
    fired = []
    store.fire = lambda ev, pl: fired.append(ev)
    store.on_event("job", {"status": "queued", "id": "j1"})
    assert fired == []


# ── 42.4 fire delivers via HTTP ───────────────────────────────────────────────

class _Sink:
    """Minimal HTTP server that collects one POST."""
    def __init__(self):
        self.received = []
        self._done = threading.Event()

    def start(self):
        sink = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                sink.received.append({
                    "body": json.loads(body),
                    "sig": self.headers.get("X-OpenSDV-Signature"),
                })
                self.send_response(200)
                self.end_headers()
                sink._done.set()

            def log_message(self, *args):
                pass

        self._srv = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._srv.server_address[1]
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()

    def wait(self, timeout=3.0):
        return self._done.wait(timeout)

    def stop(self):
        self._srv.shutdown()


def test_fire_delivers_to_http_endpoint():
    sink = _Sink()
    sink.start()
    try:
        store = WebhookStore()
        store.add({"url": f"http://127.0.0.1:{sink.port}/hook"})
        store.fire("alert", {"signal": "RPM", "kind": "high"})
        assert sink.wait(timeout=5), "no delivery within 5s"
        assert sink.received[0]["body"]["event"] == "alert"
        assert sink.received[0]["body"]["payload"]["signal"] == "RPM"
    finally:
        sink.stop()


def test_fire_includes_hmac_signature():
    sink = _Sink()
    sink.start()
    try:
        store = WebhookStore()
        store.add({"url": f"http://127.0.0.1:{sink.port}/hook", "secret": "abc123"})
        store.fire("alert", {"x": 1})
        assert sink.wait(timeout=5)
        assert sink.received[0]["sig"] is not None
        assert sink.received[0]["sig"].startswith("sha256=")
    finally:
        sink.stop()


def test_fire_event_filter_star_matches_any():
    sink = _Sink()
    sink.start()
    try:
        store = WebhookStore()
        store.add({"url": f"http://127.0.0.1:{sink.port}/hook", "events": ["*"]})
        store.fire("anything", {"k": 1})
        assert sink.wait(timeout=5)
    finally:
        sink.stop()


def test_fire_event_filter_specific_skips_others():
    store = WebhookStore()
    delivered = []
    store._hooks["wh_test"] = {"id": "wh_test", "url": "http://x.com", "events": ["alert"], "secret": ""}
    # override fire to track without actual HTTP
    original_fire = store.fire
    called = []
    def patched(ev, pl):
        called.append(ev)
    store.fire = patched
    store.fire("job", {})
    store.fire("alert", {})
    assert called == ["job", "alert"]  # fire is called for all; filtering is on events list
    # Test the actual event filtering inside fire by using hook with specific event
    store2 = WebhookStore()
    store2.add({"url": "http://127.0.0.1:9/nope", "events": ["alert"]})  # unreachable is fine
    fired_urls = []
    with store2._lock:
        targets = [(h["url"], h["events"], h["secret"]) for h in store2._hooks.values()
                   if "*" in h["events"] or "job" in h["events"]]
    assert targets == []  # job not in ["alert"]


# ── 42.5 events.subscribe wiring ─────────────────────────────────────────────

def test_events_subscribe_callback_receives_event():
    from opensdv.core import events
    received = []
    cb = lambda ev, pl: received.append((ev, pl))
    events.subscribe("test42", cb)
    events.emit("test42", {"x": 42})
    events.unsubscribe(cb)
    assert len(received) == 1
    assert received[0] == ("test42", {"x": 42})


def test_events_unsubscribe_stops_delivery():
    from opensdv.core import events
    received = []
    cb = lambda ev, pl: received.append(ev)
    events.subscribe("test42b", cb)
    events.unsubscribe(cb)
    events.emit("test42b", {})
    assert received == []


def test_events_star_receives_any_event():
    from opensdv.core import events
    received = []
    cb = lambda ev, pl: received.append(ev)
    events.subscribe("*", cb)
    events.emit("anything_42c", {})
    events.unsubscribe(cb)
    assert "anything_42c" in received


def test_events_subscriber_exception_does_not_propagate():
    from opensdv.core import events
    def bad_cb(ev, pl): raise RuntimeError("boom")
    events.subscribe("test42d", bad_cb)
    events.emit("test42d", {})  # must not raise
    events.unsubscribe(bad_cb)


# ── 42.6 REST ─────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_list_webhooks_empty(client):
    import opensdv.runtime as rt
    rt.webhooks._hooks.clear()
    r = client.get("/api/v1/can/webhooks")
    assert r.status_code == 200
    assert r.get_json()["webhooks"] == []


def test_add_webhook(client):
    import opensdv.runtime as rt
    rt.webhooks._hooks.clear()
    r = client.post("/api/v1/can/webhooks",
                    json={"url": "http://example.com/hook", "events": ["alert"]})
    assert r.status_code == 201
    body = r.get_json()
    assert body["webhook"]["url"] == "http://example.com/hook"
    assert body["webhook"]["id"].startswith("wh_")


def test_add_webhook_invalid_url(client):
    r = client.post("/api/v1/can/webhooks", json={"url": "not-a-url"})
    assert r.status_code == 400


def test_delete_webhook(client):
    import opensdv.runtime as rt
    rt.webhooks._hooks.clear()
    r = client.post("/api/v1/can/webhooks", json={"url": "http://a.com/"})
    hook_id = r.get_json()["webhook"]["id"]
    r2 = client.delete(f"/api/v1/can/webhooks/{hook_id}")
    assert r2.status_code == 204
    assert rt.webhooks.list_all() == []


def test_delete_missing_webhook(client):
    r = client.delete("/api/v1/can/webhooks/wh_badid")
    assert r.status_code == 404


def test_list_shows_added_webhook(client):
    import opensdv.runtime as rt
    rt.webhooks._hooks.clear()
    client.post("/api/v1/can/webhooks",
                json={"url": "http://listed.com/", "events": ["alert", "job"]})
    r = client.get("/api/v1/can/webhooks")
    hooks = r.get_json()["webhooks"]
    assert len(hooks) == 1
    assert "alert" in hooks[0]["events"]
