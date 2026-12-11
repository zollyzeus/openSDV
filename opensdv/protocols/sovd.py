"""SOVD (Service-Oriented Vehicle Diagnostics, ISO 20730) over HTTP.

Exposes a minimal SOVD REST interface that bridges to a UDS server on the CAN bus.

Resources implemented:
  GET  /sovd/v1/data-oriented-services          list data items (DIDs)
  GET  /sovd/v1/data-oriented-services/{id}     read one data item
  POST /sovd/v1/data-oriented-services/{id}     write one data item
  GET  /sovd/v1/faults                          read fault memory (DTCs)
  DELETE /sovd/v1/faults                        clear fault memory
  GET  /sovd/v1/capabilities                    capability discovery
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class SovdServer:
    """HTTP SOVD gateway that delegates to a UDS client factory.

    uds_client_factory(): returns a UdsClient connected to the target ECU.
    known_dids: iterable of int DID codes to advertise (default: 0xF190, 0xF18C).
    """

    DEFAULT_DIDS = (0xF190, 0xF18C)

    def __init__(self, uds_client_factory, host="127.0.0.1", port=8080, known_dids=None):
        self.host = host
        self.port = port
        self._factory = uds_client_factory
        self.known_dids = list(known_dids or self.DEFAULT_DIDS)
        self._server = None
        self._thread = None

    def start(self):
        handler = self._make_handler()
        self._server = HTTPServer((self.host, self.port), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name="sovd-http")
        self._thread.start()

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server = None

    def _make_handler(self):
        factory = self._factory
        known_dids = self.known_dids

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # silence request logs
                pass

            def _send_json(self, code, body):
                payload = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def _read_body(self):
                length = int(self.headers.get("Content-Length", 0))
                return json.loads(self.rfile.read(length)) if length else {}

            def do_GET(self):
                path = self.path.split("?")[0].rstrip("/")
                if path == "/sovd/v1/capabilities":
                    self._send_json(200, {
                        "category": "node",
                        "subcategories": [
                            {"name": "data-oriented-services"},
                            {"name": "faults"},
                        ],
                    })
                elif path == "/sovd/v1/data-oriented-services":
                    items = [{"id": f"0x{did:04X}", "category": "identification"} for did in known_dids]
                    self._send_json(200, {"items": items})
                elif path.startswith("/sovd/v1/data-oriented-services/"):
                    did_str = path[len("/sovd/v1/data-oriented-services/"):]
                    try:
                        did = int(did_str, 0)
                    except ValueError:
                        self._send_json(400, {"error": "invalid DID"}); return
                    try:
                        client = factory()
                        # UDS 0x22 ReadDataByIdentifier
                        req = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
                        resp = client.expect_positive(req)
                        self._send_json(200, {"id": f"0x{did:04X}", "value": resp[3:].hex()})
                    except Exception as e:
                        self._send_json(502, {"error": str(e)})
                elif path == "/sovd/v1/faults":
                    try:
                        client = factory()
                        # UDS 0x19 02 FF — report DTCs with any status mask
                        resp = client.expect_positive(bytes([0x19, 0x02, 0xFF]))
                        # resp[2:] is a list of 4-byte records: 3-byte DTC + 1-byte status
                        dtcs = []
                        payload = resp[3:]
                        for i in range(0, len(payload) - 3, 4):
                            code = int.from_bytes(payload[i:i+3], "big")
                            status = payload[i+3]
                            dtcs.append({"code": f"0x{code:06X}", "status": status})
                        self._send_json(200, {"faults": dtcs})
                    except Exception as e:
                        self._send_json(502, {"error": str(e)})
                else:
                    self._send_json(404, {"error": "not found"})

            def do_POST(self):
                path = self.path.split("?")[0].rstrip("/")
                if path.startswith("/sovd/v1/data-oriented-services/"):
                    did_str = path[len("/sovd/v1/data-oriented-services/"):]
                    try:
                        did = int(did_str, 0)
                    except ValueError:
                        self._send_json(400, {"error": "invalid DID"}); return
                    body = self._read_body()
                    value_hex = body.get("value", "")
                    try:
                        value = bytes.fromhex(value_hex)
                    except ValueError:
                        self._send_json(400, {"error": "value must be hex"}); return
                    try:
                        client = factory()
                        # UDS 0x2E WriteDataByIdentifier
                        req = bytes([0x2E, (did >> 8) & 0xFF, did & 0xFF]) + value
                        client.expect_positive(req)
                        self._send_json(200, {"id": f"0x{did:04X}", "status": "written"})
                    except Exception as e:
                        self._send_json(502, {"error": str(e)})
                else:
                    self._send_json(404, {"error": "not found"})

            def do_DELETE(self):
                path = self.path.split("?")[0].rstrip("/")
                if path == "/sovd/v1/faults":
                    try:
                        client = factory()
                        # UDS 0x14 ClearDiagnosticInformation — all groups (0xFFFFFF)
                        client.expect_positive(bytes([0x14, 0xFF, 0xFF, 0xFF]))
                        self._send_json(200, {"status": "cleared"})
                    except Exception as e:
                        self._send_json(502, {"error": str(e)})
                else:
                    self._send_json(404, {"error": "not found"})

        return _Handler
