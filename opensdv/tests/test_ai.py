"""Phase 7 acceptance: a test script generated from a DBC runs on the live bus and passes.
The template path is used so the test is deterministic and needs no model."""
import json
import os
import threading
import time
import urllib.request

import pytest
from werkzeug.serving import make_server

from opensdv.dbc_sample import TEXT as DBC_TEXT
from opensdv.testing import ai_gen
from opensdv.core.dbc import parse

requires_vcan = pytest.mark.skipif(not os.path.isdir("/sys/class/net/vcan0"), reason="vcan0 not present")


def test_template_script_parses_and_covers_every_signal():
    msg = parse(DBC_TEXT)[291].to_dict()
    text, mode = ai_gen.generate(msg, use_llm=False)
    assert mode == "template"
    for sig in ("RPM", "Temp"):
        assert f"bus.wait_signal({sig!r}" in text


@requires_vcan
def test_generated_script_runs_against_bus(tmp_path):
    from opensdv.web.app import create_app
    from opensdv.runtime import dbcs, trace
    from opensdv.dbc_sample import TEXT
    trace.start()
    rec = dbcs.add("engine.dbc", TEXT)
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    node_id = None
    try:
        req = urllib.request.Request(base + "/api/v1/can/nodes", method="POST",
                                     data=json.dumps({"name": "Engine_ECU", "role": "EUT", "tx_messages": [
                                         {"message": "Engine_Status", "period_ms": 20,
                                          "signals": {"RPM": 2000, "Temp": 90}}]}).encode(),
                                     headers={"Content-Type": "application/json"})
        node_id = json.loads(urllib.request.urlopen(req, timeout=5).read())["id"]
        urllib.request.urlopen(urllib.request.Request(base + f"/api/v1/can/nodes/{node_id}/start", method="POST"),
                               timeout=5).read()
        time.sleep(0.5)
        req = urllib.request.Request(base + "/api/v1/ai/generate-test", method="POST",
                                     data=json.dumps({"dbc_id": rec["id"], "message": "Engine_Status",
                                                      "use_llm": False}).encode(),
                                     headers={"Content-Type": "application/json"})
        gen = json.loads(urllib.request.urlopen(req, timeout=10).read())
        assert gen["mode"] == "template"
        req = urllib.request.Request(base + "/api/v1/scripts/" + gen["script"]["id"] + "/run", method="POST",
                                     data=b"{}", headers={"Content-Type": "application/json"})
        result = json.loads(urllib.request.urlopen(req, timeout=60).read())
        assert result["status"] == "pass", result["output"]
    finally:
        if node_id:
            urllib.request.urlopen(urllib.request.Request(base + f"/api/v1/can/nodes/{node_id}/stop", method="POST"),
                                   timeout=5).read()
        server.shutdown()
        trace.stop()


def test_unbounded_loop_is_detected():
    assert ai_gen.unbounded_loops("while True:\n    pass\n")
    assert not ai_gen.unbounded_loops("for i in range(3):\n    pass\n")
