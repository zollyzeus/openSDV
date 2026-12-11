#!/usr/bin/env python3
"""
ic_panel.py — Interactive signal panel for the IC ECU (like a CANoe panel).

Serves a browser-based panel on http://localhost:8765 with sliders and
toggles for every VSS path the IC bridge subscribes to.  Publishes changes
directly to the KUKSA Databroker.

Usage:
    # activate the venv first if needed:
    source /path/to/venv/bin/activate
    python ic_panel.py [--broker 127.0.0.1:55555]
"""
import argparse
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("ic-panel")

# ---------------------------------------------------------------------------
# HTML panel (self-contained, no CDN dependencies)
# ---------------------------------------------------------------------------
HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>IC Signal Panel</title>
<style>
:root {
  --bg: #0d1117; --surface: #161b22; --border: #30363d;
  --accent: #58a6ff; --text: #e6edf3; --muted: #8b949e;
  --green: #3fb950; --red: #f85149; --yellow: #d29922;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: var(--bg); color: var(--text); font: 14px/1.5 'Segoe UI', system-ui, sans-serif; padding: 16px; }
h1 { font-size: 18px; font-weight: 600; margin-bottom: 4px; color: var(--accent); letter-spacing: .5px; }
.subtitle { color: var(--muted); font-size: 12px; margin-bottom: 20px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 14px; }
.card-title { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .8px; color: var(--muted); margin-bottom: 10px; }
.row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.row:last-child { margin-bottom: 0; }
label { font-size: 13px; color: var(--text); flex: 0 0 auto; min-width: 90px; }
.val { font-size: 13px; font-weight: 600; color: var(--accent); min-width: 48px; text-align: right; flex: 0 0 auto; }
input[type=range] {
  flex: 1; -webkit-appearance: none; appearance: none; height: 4px;
  border-radius: 2px; background: var(--border); outline: none; cursor: pointer;
}
input[type=range]::-webkit-slider-thumb {
  -webkit-appearance: none; width: 16px; height: 16px; border-radius: 50%;
  background: var(--accent); cursor: pointer; border: 2px solid var(--bg);
}
.toggle-wrap { display: flex; align-items: center; gap: 10px; }
.toggle { position: relative; width: 40px; height: 22px; flex: 0 0 auto; }
.toggle input { opacity: 0; width: 0; height: 0; }
.slider-sw {
  position: absolute; inset: 0; background: var(--border); border-radius: 22px;
  transition: .2s; cursor: pointer;
}
.slider-sw:before {
  content: ''; position: absolute; height: 16px; width: 16px; left: 3px; bottom: 3px;
  background: var(--muted); border-radius: 50%; transition: .2s;
}
input:checked + .slider-sw { background: var(--green); }
input:checked + .slider-sw:before { transform: translateX(18px); background: #fff; }
.tog-label { font-size: 13px; color: var(--text); }
.tog-state { font-size: 11px; color: var(--muted); min-width: 32px; }
.btn-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
button {
  padding: 7px 14px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface); color: var(--text); font-size: 13px; cursor: pointer;
  transition: background .15s;
}
button:hover { background: var(--border); }
button.primary { background: var(--accent); color: #000; border-color: var(--accent); font-weight: 600; }
button.primary:hover { opacity: .85; }
button.danger { border-color: var(--red); color: var(--red); }
button.danger:hover { background: var(--red); color: #fff; }
#status { margin-top: 14px; font-size: 12px; color: var(--muted); min-height: 18px; }
#status.ok  { color: var(--green); }
#status.err { color: var(--red); }
</style>
</head>
<body>
<h1>IC Signal Panel</h1>
<p class="subtitle">openSDV · KUKSA Databroker live publisher</p>

<div class="grid">

  <!-- Speed & drivetrain -->
  <div class="card">
    <div class="card-title">Speed &amp; Drivetrain</div>

    <div class="row">
      <label>Speed</label>
      <input type="range" id="speed" min="0" max="250" step="1" value="0">
      <span class="val" id="speed-val">0 kph</span>
    </div>
    <div class="row">
      <label>RPM</label>
      <input type="range" id="rpm" min="0" max="8000" step="50" value="0">
      <span class="val" id="rpm-val">0</span>
    </div>
    <div class="row">
      <label>Brake pedal</label>
      <input type="range" id="brake" min="0" max="100" step="1" value="0">
      <span class="val" id="brake-val">0 %</span>
    </div>
  </div>

  <!-- Cruise Control -->
  <div class="card">
    <div class="card-title">Cruise Control</div>

    <div class="row toggle-wrap">
      <label class="toggle">
        <input type="checkbox" id="cc_active">
        <span class="slider-sw"></span>
      </label>
      <span class="tog-label">CC Active</span>
      <span class="tog-state" id="cc_active-state">OFF</span>
    </div>
    <div class="row">
      <label>Set speed</label>
      <input type="range" id="cc_speed" min="0" max="200" step="1" value="100">
      <span class="val" id="cc_speed-val">100 kph</span>
    </div>
  </div>

  <!-- Telltales -->
  <div class="card">
    <div class="card-title">Telltales</div>

    <div class="row toggle-wrap">
      <label class="toggle"><input type="checkbox" id="fuel_low"><span class="slider-sw"></span></label>
      <span class="tog-label">Fuel Low</span>
      <span class="tog-state" id="fuel_low-state">OFF</span>
    </div>
    <div class="row toggle-wrap">
      <label class="toggle"><input type="checkbox" id="door_open"><span class="slider-sw"></span></label>
      <span class="tog-label">Door Open</span>
      <span class="tog-state" id="door_open-state">OFF</span>
    </div>
    <div class="row toggle-wrap">
      <label class="toggle"><input type="checkbox" id="left_turn"><span class="slider-sw"></span></label>
      <span class="tog-label">Left Indicator</span>
      <span class="tog-state" id="left_turn-state">OFF</span>
    </div>
    <div class="row toggle-wrap">
      <label class="toggle"><input type="checkbox" id="right_turn"><span class="slider-sw"></span></label>
      <span class="tog-label">Right Indicator</span>
      <span class="tog-state" id="right_turn-state">OFF</span>
    </div>
    <div class="row toggle-wrap">
      <label class="toggle"><input type="checkbox" id="high_beam"><span class="slider-sw"></span></label>
      <span class="tog-label">High Beam</span>
      <span class="tog-state" id="high_beam-state">OFF</span>
    </div>
  </div>

  <!-- Scenarios -->
  <div class="card">
    <div class="card-title">Quick Scenarios</div>
    <div class="btn-row">
      <button onclick="scenario('idle')">Idle</button>
      <button onclick="scenario('cruise_80')">80 kph</button>
      <button onclick="scenario('cruise_120')">120 kph</button>
      <button onclick="scenario('cc_on')">CC On @100</button>
      <button class="danger" onclick="scenario('all_telltales')">All Telltales</button>
      <button class="primary" onclick="scenario('reset')">Reset All</button>
    </div>
  </div>

</div>

<div id="status">connecting…</div>

<script>
const SLIDERS = {
  speed:    { path:'Vehicle.Speed',                                    suffix:' kph', factor:1 },
  rpm:      { path:'Vehicle.Powertrain.CombustionEngine.Speed',        suffix:'',     factor:1 },
  brake:    { path:'Vehicle.Chassis.Brake.PedalPosition',              suffix:' %',   factor:1 },
  cc_speed: { path:'Vehicle.ADAS.CruiseControl.SpeedSet',              suffix:' kph', factor:1 },
};
const TOGGLES = {
  cc_active:  'Vehicle.ADAS.CruiseControl.IsActive',
  fuel_low:   'Vehicle.Powertrain.FuelSystem.IsFuelLevelLow',
  door_open:  'Vehicle.Cabin.Door.Row1.DriverSide.IsOpen',
  left_turn:  'Vehicle.Body.Lights.DirectionIndicator.Left.IsSignaling',
  right_turn: 'Vehicle.Body.Lights.DirectionIndicator.Right.IsSignaling',
  high_beam:  'Vehicle.Body.Lights.Beam.High.IsOn',
};

function status(msg, cls) {
  const el = document.getElementById('status');
  el.textContent = msg;
  el.className = cls || '';
}

function set_signal(path, value) {
  fetch('/set', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({path, value})
  })
  .then(r => r.json())
  .then(d => {
    if (d.ok) status(`✔ ${path} = ${value}`, 'ok');
    else      status(`✘ ${d.error}`, 'err');
  })
  .catch(e => status(`✘ ${e}`, 'err'));
}

// Wire sliders
Object.entries(SLIDERS).forEach(([id, cfg]) => {
  const el  = document.getElementById(id);
  const val = document.getElementById(id + '-val');
  el.addEventListener('input', () => {
    val.textContent = el.value + cfg.suffix;
  });
  el.addEventListener('change', () => {
    set_signal(cfg.path, parseFloat(el.value) * cfg.factor);
  });
});

// Wire toggles
Object.entries(TOGGLES).forEach(([id, path]) => {
  const el  = document.getElementById(id);
  const lbl = document.getElementById(id + '-state');
  el.addEventListener('change', () => {
    lbl.textContent = el.checked ? 'ON' : 'OFF';
    set_signal(path, el.checked);
  });
});

// Scenarios
const SCENARIOS = {
  idle:          { speed:0,   rpm:850,  brake:0, cc_active:false, cc_speed:0,
                   fuel_low:false, door_open:false, left_turn:false, right_turn:false, high_beam:false },
  cruise_80:     { speed:80,  rpm:2800, brake:0, cc_active:false, cc_speed:80  },
  cruise_120:    { speed:120, rpm:3800, brake:0, cc_active:false, cc_speed:120 },
  cc_on:         { speed:100, rpm:3200, brake:0, cc_active:true,  cc_speed:100 },
  all_telltales: { fuel_low:true, door_open:true, left_turn:true, right_turn:false, high_beam:true },
  reset:         { speed:0, rpm:0, brake:0, cc_active:false, cc_speed:0,
                   fuel_low:false, door_open:false, left_turn:false, right_turn:false, high_beam:false },
};

function scenario(name) {
  const vals = SCENARIOS[name];
  if (!vals) return;
  Object.entries(vals).forEach(([id, v]) => {
    const cfg = SLIDERS[id];
    if (cfg) {
      document.getElementById(id).value = v;
      document.getElementById(id+'-val').textContent = v + cfg.suffix;
      set_signal(cfg.path, parseFloat(v));
    } else if (TOGGLES[id] !== undefined) {
      document.getElementById(id).checked = v;
      document.getElementById(id+'-state').textContent = v ? 'ON' : 'OFF';
      set_signal(TOGGLES[id], v);
    }
  });
}

// Initial ping
fetch('/ping').then(r=>r.json()).then(d=>status(`Connected to ${d.broker}`, 'ok'))
              .catch(()=>status('Server not reachable', 'err'));
</script>
</body>
</html>
"""

# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------
_client = None          # VSSClient — created once, shared
_client_lock = threading.Lock()
_broker_addr = "127.0.0.1:55555"


def get_client():
    global _client
    with _client_lock:
        if _client is None:
            try:
                from kuksa_client.grpc import VSSClient
                host, port = _broker_addr.rsplit(":", 1)
                _client = VSSClient(host, int(port))
                _client.__enter__()
                log.info("Connected to KUKSA Databroker at %s", _broker_addr)
            except Exception as e:
                log.warning("Databroker connect failed: %s", e)
                _client = None
        return _client


def reset_client():
    global _client
    with _client_lock:
        if _client is not None:
            try:
                _client.__exit__(None, None, None)
            except Exception:
                pass
        _client = None


def publish(path: str, raw_value):
    from kuksa_client.grpc import Datapoint
    client = get_client()
    if client is None:
        return False, "not connected to databroker"
    try:
        # Coerce type: booleans stay bool, numbers stay float
        if isinstance(raw_value, bool):
            dp = Datapoint(raw_value)
        else:
            dp = Datapoint(float(raw_value))
        client.set_current_values({path: dp})
        return True, None
    except Exception as e:
        reset_client()
        return False, str(e)


class PanelHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass   # silence access log

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path == "/":
            body = HTML.encode()
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/ping":
            body = json.dumps({"ok": True, "broker": _broker_addr}).encode()
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/set":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            req = json.loads(body)
            path  = req["path"]
            value = req["value"]
        except Exception as e:
            resp = json.dumps({"ok": False, "error": f"bad request: {e}"}).encode()
            self.send_response(400)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
            return

        ok, err = publish(path, value)
        log.info("%s %s = %s", "✔" if ok else "✘", path, value)
        resp = json.dumps({"ok": ok, "error": err}).encode()
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    global _broker_addr
    p = argparse.ArgumentParser(description="IC Signal Panel — browser-based CANoe panel")
    p.add_argument("--broker", default="127.0.0.1:55555",
                   help="KUKSA Databroker gRPC address")
    p.add_argument("--port", type=int, default=8765,
                   help="HTTP port for the panel (default: 8765)")
    args = p.parse_args()
    _broker_addr = args.broker

    # Pre-connect
    get_client()

    server = HTTPServer(("127.0.0.1", args.port), PanelHandler)
    log.info("IC Panel running → http://127.0.0.1:%d", args.port)
    log.info("Open in browser, adjust sliders/toggles to inject signals live.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Stopped.")
    finally:
        reset_client()


if __name__ == "__main__":
    main()
