"""Webhook delivery: fire HTTP POST to registered URLs when platform events occur.

Subscribed events: "alert" (fired by AlertStore) and "job" (terminal states only,
fired by JobQueue). Deliveries run in a background thread with 3 retries and
exponential backoff (1s, 2s, 4s). An HMAC-SHA256 signature is added when a secret
is configured: X-OpenSDV-Signature: sha256=<hex>.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse


_TERMINAL_JOB_STATES = {"done", "failed", "cancelled"}
_DEFAULT_RETRY_DELAYS = (1, 2, 4)
_MAX_DELIVERIES = 200


def _validate_url(url):
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc:
            raise ValueError
    except Exception:
        raise ValueError(f"invalid webhook URL: {url!r}")


def _sign(body_bytes, secret):
    return "sha256=" + hmac.new(secret.encode(), body_bytes, hashlib.sha256).hexdigest()


def _deliver(url, event, payload, secret, max_retries=3, retry_delay_ms=1000,
             on_result=None):
    """Deliver with configurable retry. Calls on_result(record) when done."""
    body = json.dumps({"event": event, "payload": payload}).encode()
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["X-OpenSDV-Signature"] = _sign(body, secret)
    delays = [retry_delay_ms / 1000.0 * (2 ** i) for i in range(max(max_retries - 1, 0))]
    attempts = max(max_retries, 1)
    t0 = time.time()
    status_code = None
    error = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=10) as resp:
                status_code = resp.status
                error = None
                break
        except urllib.error.HTTPError as e:
            status_code = e.code
            error = str(e)
        except (urllib.error.URLError, OSError) as e:
            status_code = None
            error = str(e)
        if i < len(delays):
            time.sleep(delays[i])
    latency_ms = round((time.time() - t0) * 1000)
    record = {
        "id": secrets.token_hex(4),
        "time": t0,
        "event": event,
        "status_code": status_code,
        "latency_ms": latency_ms,
        "success": status_code is not None and 200 <= status_code < 300,
        "error": error,
    }
    if on_result:
        on_result(record)
    return record


class WebhookStore:
    def __init__(self):
        self._hooks = {}
        self._deliveries = {}  # hook_id -> deque of delivery records
        self._lock = threading.Lock()

    def add(self, spec):
        url = (spec.get("url") or "").strip()
        _validate_url(url)
        events = spec.get("events") or ["*"]
        if not isinstance(events, list) or not events:
            raise ValueError("events must be a non-empty list")
        hook = {
            "id": "wh_" + secrets.token_hex(4),
            "url": url,
            "events": events,
            "secret": spec.get("secret") or "",
            "max_retries": int(spec.get("max_retries") or 3),
            "retry_delay_ms": int(spec.get("retry_delay_ms") or 1000),
            "created": time.time(),
        }
        with self._lock:
            self._hooks[hook["id"]] = hook
            self._deliveries[hook["id"]] = []
        return hook

    def remove(self, hook_id):
        with self._lock:
            if hook_id not in self._hooks:
                return False
            del self._hooks[hook_id]
            self._deliveries.pop(hook_id, None)
        return True

    def list_all(self):
        with self._lock:
            return [_safe(h) for h in self._hooks.values()]

    def get_deliveries(self, hook_id, limit=50):
        with self._lock:
            if hook_id not in self._hooks:
                return None
            records = self._deliveries.get(hook_id, [])
            return list(reversed(records[-_MAX_DELIVERIES:]))[:limit]

    def _record_delivery(self, hook_id, record):
        with self._lock:
            bucket = self._deliveries.get(hook_id)
            if bucket is None:
                return
            bucket.append(record)
            if len(bucket) > _MAX_DELIVERIES:
                bucket.pop(0)

    def fire(self, event, payload):
        with self._lock:
            targets = [
                (h["id"], h["url"], h["secret"], h["max_retries"], h["retry_delay_ms"])
                for h in self._hooks.values()
                if "*" in h["events"] or event in h["events"]
            ]
        for hook_id, url, secret, max_retries, retry_delay_ms in targets:
            def _run(hid=hook_id, u=url, s=secret, mr=max_retries, rd=retry_delay_ms):
                _deliver(u, event, payload, s, mr, rd,
                         on_result=lambda rec: self._record_delivery(hid, rec))
            threading.Thread(target=_run, daemon=True).start()

    def send_test(self, hook_id):
        with self._lock:
            hook = self._hooks.get(hook_id)
        if hook is None:
            return None
        payload = {"test": True, "ts": time.time()}
        record = _deliver(hook["url"], "test", payload, hook["secret"],
                          hook["max_retries"], hook["retry_delay_ms"],
                          on_result=lambda rec: self._record_delivery(hook_id, rec))
        return record

    def on_event(self, event, payload):
        """events.subscribe callback — filters job events to terminal states only."""
        if event == "job" and payload.get("status") not in _TERMINAL_JOB_STATES:
            return
        self.fire(event, payload)


def _safe(hook):
    """Return hook dict with secret masked."""
    return {k: ("***" if k == "secret" and v else v) for k, v in hook.items()}
