#!/usr/bin/env python3
"""
sdv_state_server.py — Lightweight HTTP state-injection server for the SDV stack.

Accepts POST /state with a JSON body whose keys match VehicleState fields.
Forwards updates to a running ICSignalSim via its apply_dict() method.

Runs on port 8765 (same host as ic_panel.py so Tab 12 "SDV Live" can POST to it).

Usage (standalone, for testing):
    python3 sdv_state_server.py

Usage (embedded, inside run_sdv_stack.sh):
    The stack script imports and starts this server in a daemon thread alongside
    ic_signal_sim.py so both share the same VehicleState instance.
"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable


PORT = 8767  # 8765 = ic_panel.py (KUKSA browser panel)
_apply: Callable[[dict], None] | None = None   # set by start()


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        if self.path != "/state":
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
            return
        if _apply is None:
            self._send(503, {"error": "sim not attached"})
            return
        try:
            _apply(body)
            self._send(200, {"ok": True, "applied": list(body.keys())})
        except Exception as exc:                           # noqa: BLE001
            self._send(500, {"error": str(exc)})

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "not found"})

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:  # suppress default logging
        pass


def start(apply_fn: Callable[[dict], None], port: int = PORT) -> threading.Thread:
    """Start the HTTP server in a daemon thread and return it.

    apply_fn — the sim's apply_dict() method (or any callable accepting a dict).
    """
    global _apply
    _apply = apply_fn

    server = HTTPServer(("127.0.0.1", port), _Handler)

    def _serve() -> None:
        print(f"[state-server] listening on http://127.0.0.1:{port}/state")
        server.serve_forever()

    t = threading.Thread(target=_serve, name="sdv-state-server", daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    # Standalone smoke test: accepts any JSON dict and prints it.
    print("[state-server] standalone mode — apply_fn prints to stdout")

    def _echo(d: dict) -> None:
        print(f"[state-server] received: {d}")

    start(_echo)
    print(f"[state-server] running. Try: curl -X POST http://127.0.0.1:{PORT}/state "
          "-H 'Content-Type: application/json' -d '{\"soc_pct\": 42.0}'")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\n[state-server] stopped.")
        sys.exit(0)
