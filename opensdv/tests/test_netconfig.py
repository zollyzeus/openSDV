"""Network config: single writer per message, real vs simulated, bus claims."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))
from opensdv.core import netconfig  # noqa: E402
import hil_can_server as srv  # noqa: E402


def test_hil_profile_ownership():
    c = netconfig.load("hil")
    assert c.writer(200) == "panel"          # VehicleSpeed: BodyControl simulated by the panel
    assert c.writer(590) == "gateway"        # HVACStatus: real UDOO over Ethernet, hub forwards
    assert c.writer(0x1) == "unknown"
    assert c.simulated_by("e2e_sim") == []   # no node simulation on the HIL profile


def test_sil_profile_has_e2e_nodes_on_own_bus():
    c = netconfig.load("sil")
    assert c.bus != netconfig.load("hil").bus
    assert c.writer(200) == "e2e_sim" and c.writer(562) == "panel"
    assert c.writer(560) == "panel"


def test_real_node_is_never_written():
    data = json.loads(netconfig.DEFAULT_PATH.read_text())
    data["profiles"]["hil"]["nodes"]["BodyControl"] = {"mode": "real", "via": "can0"}
    c = netconfig.NetConfig(data, "hil")
    assert c.writer(200) == "real" and not c.may_write("panel", 200)


def test_unknown_profile():
    with pytest.raises(netconfig.NetConfigError):
        netconfig.load("nope")


def test_bus_claim_refuses_other_profile(tmp_path):
    netconfig.claim_bus("vcanX", "hil", "panel", lock_dir=tmp_path)
    (tmp_path / "opensdv_bus_vcanX.json").write_text(json.dumps({"pid": os.getppid(), "profile": "hil", "role": "panel"}))
    with pytest.raises(netconfig.NetConfigError):
        netconfig.claim_bus("vcanX", "sil", "e2e_sim", lock_dir=tmp_path)
    netconfig.claim_bus("vcanX", "hil", "panel", lock_dir=tmp_path)   # same profile is fine


def test_server_blocks_frames_owned_by_others(monkeypatch):
    data = json.loads(netconfig.DEFAULT_PATH.read_text())
    data["profiles"]["hil"]["nodes"]["BodyControl"] = {"mode": "real", "via": "can0"}
    sent = []
    monkeypatch.setattr(srv, "NETCFG", netconfig.NetConfig(data, "hil"))
    monkeypatch.setattr(srv, "can_send", lambda i, d, iface=None: sent.append(i))
    monkeypatch.setattr(srv, "HUB", None)
    import io
    from http.server import BaseHTTPRequestHandler
    body = json.dumps({"speed": 50, "left_turn": True}).encode()

    class H(srv.Handler):
        def __init__(self):
            self.headers = {"Content-Length": str(len(body))}
            self.rfile = io.BytesIO(body); self.wfile = io.BytesIO(); self.client_address = ("x", 0)
        def send_response(self, *a): pass
        def send_header(self, *a): pass
        def end_headers(self): pass
    h = H(); h.do_POST()
    out = json.loads(h.wfile.getvalue())
    assert sent == [201, 560]                # SteeringController+HeadUnit frames still written
    assert {b["id"] for b in out["blocked"]} == {"0C8"}
