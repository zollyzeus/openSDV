#!/usr/bin/env python3
"""
hil_fb_server.py — HTTP proxy that SSH-pulls /dev/fb0 from Sabre Lite,
converts BGR→RGB, and serves a PNG at GET /capture.

Runs on port 9202.
"""
import os
import io
import subprocess
import struct
import numpy as np
from http.server import BaseHTTPRequestHandler, HTTPServer
from PIL import Image

HIL_IP   = os.environ.get("BOARD_IP", "192.168.1.7")
SSH_OPTS = [
    "-o", "KexAlgorithms=+diffie-hellman-group1-sha1",
    "-o", "HostKeyAlgorithms=+ssh-dss,ssh-rsa",
    "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
    "-o", "StrictHostKeyChecking=no",
    "-o", "ConnectTimeout=10",
    "-i", os.environ.get("HIL_SSH_KEY", os.path.expanduser("~/.ssh/sabre_lite_id_rsa")),
]
SSH_CMD = ["ssh"] + SSH_OPTS + [f"root@{HIL_IP}"]
FB_ROW_BYTES = 1920 * 3
FB_SKIP_ROWS = 180
FB_CANVAS_ROWS = 720


def capture_png() -> bytes:
    cmd = f"dd if=/dev/fb0 bs={FB_ROW_BYTES} skip={FB_SKIP_ROWS} count={FB_CANVAS_ROWS} 2>/dev/null"
    result = subprocess.run(SSH_CMD + [cmd], capture_output=True, timeout=20)
    raw = result.stdout
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(FB_CANVAS_ROWS, 1920, 3)
    rgb = arr[:, :, ::-1].copy()
    img = Image.fromarray(rgb, "RGB")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=False)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/capture"):
            try:
                data = capture_png()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", len(data))
                self._cors()
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                msg = str(e).encode()
                self.send_response(500)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", len(msg))
                self._cors()
                self.end_headers()
                self.wfile.write(msg)
        else:
            resp = b'{"status":"ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", len(resp))
            self._cors()
            self.end_headers()
            self.wfile.write(resp)


if __name__ == "__main__":
    srv = HTTPServer(("127.0.0.1", 9202), Handler)
    print("HIL FB server on http://127.0.0.1:9202/capture", flush=True)
    srv.serve_forever()
