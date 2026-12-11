"""Protocol stacks REST API: UDS and OBD-II servers and requests, DoIP, SOME/IP, LIN and FlexRay schedules."""
import uuid

from flask import Blueprint, request

from opensdv.auth import require_role
from opensdv.core.gateway import Gateway
from opensdv.runtime import log
from opensdv.runtime import trace
import opensdv.core.can_io as can_io
from opensdv.protocols.doip import DoipServer
from opensdv.protocols.someip import SomeIpService
from opensdv.protocols.someip import SomeIpClient
from opensdv.protocols.schedules import FlexRayCluster
from opensdv.protocols.schedules import LinMaster, LinSlave
from opensdv.protocols.nm import NetworkManagement
from opensdv.protocols.obdii import ObdClient
from opensdv.protocols.obdii import ObdServer
from opensdv.protocols.obdii import PIDS
from opensdv.protocols.uds import NRC
from opensdv.protocols.uds import NEGATIVE
from opensdv.protocols.uds import UdsClient
from opensdv.protocols.uds import UdsServer
from opensdv.web.api_platform import manager as vecu_manager

bp = Blueprint("protocols_api", __name__, url_prefix="/api/v1")
_uds, _doip, _someip, _schedules, _obd = {}, {}, {}, {}, {}
_gateway, _nm, _sovd = {}, {}, {}


def _json():
    return request.get_json(silent=True) or {}


def _decode_uds(resp: bytes):
    if resp and resp[0] == NEGATIVE:
        return {"positive": False, "nrc": f"0x{resp[2]:02X}", "meaning": NRC.get(resp[2], "unknown")}
    return {"positive": True, "sid": f"0x{resp[0]:02X}"}


# ---- UDS -------------------------------------------------------------------
@bp.post("/uds/servers")
def create_uds_server():
    body = _json()
    try:
        req_id = int(str(body.get("req_id", 0x7E0)), 0)
        resp_id = int(str(body.get("resp_id", 0x7E8)), 0)
    except ValueError as e:
        return {"error": f"req_id/resp_id must be an integer or a 0x-prefixed hex string: {e}"}, 400
    vecu_id = body.get("vecu_id")
    on_reset = None
    if vecu_id is not None:
        try:
            vecu_manager._get(vecu_id)
        except KeyError:
            return {"error": f"unknown vecu_id: {vecu_id}"}, 400
        on_reset = lambda: vecu_manager.reset(vecu_id)  # noqa: E731
    srv = UdsServer(trace.channel, req_id=req_id, resp_id=resp_id, on_reset=on_reset)
    srv.start()
    sid = uuid.uuid4().hex[:8]
    _uds[sid] = {"id": sid, "req_id": srv.req_id, "resp_id": srv.resp_id, "server": srv, "vecu_id": vecu_id}
    log.add(f"UDS server started (req 0x{srv.req_id:03X}, resp 0x{srv.resp_id:03X})", source="uds")
    return _uds_view(sid), 201


def _uds_view(sid):
    s = _uds[sid]
    srv = s["server"]
    out = {"id": sid, "req_id": f"0x{s['req_id']:03X}", "resp_id": f"0x{s['resp_id']:03X}",
           "unlocked": srv.unlocked, "session": f"0x{srv.session:02X}", "requests": srv.requests}
    if s.get("vecu_id"):
        out["vecu_id"] = s["vecu_id"]
    return out


@bp.get("/uds/servers")
def list_uds_servers():
    return {"servers": [_uds_view(sid) for sid in _uds]}, 200


@bp.delete("/uds/servers/<sid>")
def delete_uds_server(sid):
    s = _uds.pop(sid, None)
    if s is None:
        return {"error": "unknown server"}, 404
    s["server"].stop()
    return {"deleted": sid}, 200


@bp.post("/uds/request")
def uds_request():
    body = _json()
    s = _uds.get(body.get("server_id"))
    if s is None:
        return {"error": "unknown UDS server"}, 404
    try:
        payload = bytes.fromhex(body.get("payload", ""))
    except ValueError as e:
        return {"error": str(e)}, 400
    if not payload:
        return {"error": "empty payload"}, 400
    client = UdsClient(trace.channel, req_id=s["req_id"], resp_id=s["resp_id"], timeout=2.0)
    try:
        resp = client.request(payload)
    except Exception as e:  # ISO-TP and timeout errors surface to the caller
        return {"error": str(e)}, 504
    finally:
        client.close()
    return {"response": resp.hex(), **_decode_uds(resp)}, 200


# ---- OBD-II (Mode 01) ------------------------------------------------------
@bp.post("/obd/servers")
def create_obd_server():
    body = _json()
    try:
        req_id = int(str(body.get("req_id", 0x7E0)), 0)
        resp_id = int(str(body.get("resp_id", 0x7E8)), 0)
        srv = ObdServer(trace.channel, req_id=req_id, resp_id=resp_id)
        for pid, value in _pid_map(body.get("pids", {})).items():
            srv.set_value(pid, value)
    except (ValueError, TypeError) as e:
        return {"error": f"invalid OBD server config: {e}"}, 400
    srv.start()
    sid = uuid.uuid4().hex[:8]
    _obd[sid] = {"id": sid, "req_id": req_id, "resp_id": resp_id, "server": srv}
    log.add(f"OBD-II server started (req 0x{req_id:03X}, resp 0x{resp_id:03X})", source="obd")
    return _obd_view(sid), 201


def _pid_map(raw):
    """{"0x0C": 3000, "5": 90} -> {0x0C: 3000, 5: 90}; PIDs must be in the implemented PID table."""
    out = {}
    for k, v in (raw or {}).items():
        pid = int(str(k), 0)
        if pid not in PIDS:
            raise ValueError(f"PID 0x{pid:02X} is not implemented")
        out[pid] = float(v)
    return out


def _obd_view(sid):
    s = _obd[sid]
    srv = s["server"]
    return {"id": sid, "req_id": f"0x{s['req_id']:03X}", "resp_id": f"0x{s['resp_id']:03X}",
            "requests": srv.requests,
            "pids": {f"0x{p:02X}": PIDS[p]["name"] for p in sorted(srv.values)},
            "dtcs": [f"0x{code:04X}" for code in srv.dtcs]}


@bp.get("/obd/servers")
def list_obd_servers():
    return {"servers": [_obd_view(sid) for sid in _obd], "implemented_pids": {
        f"0x{p:02X}": {"name": v["name"], "unit": v["unit"]} for p, v in PIDS.items()}}, 200


@bp.delete("/obd/servers/<sid>")
def delete_obd_server(sid):
    s = _obd.pop(sid, None)
    if s is None:
        return {"error": "unknown OBD server"}, 404
    s["server"].stop()
    return {"deleted": sid}, 200


@bp.post("/obd/servers/<sid>/dtcs")
def set_obd_dtcs(sid):
    s = _obd.get(sid)
    if s is None:
        return {"error": "unknown OBD server"}, 404
    body = _json()
    codes = body.get("dtcs", [])
    if not isinstance(codes, list):
        return {"error": "dtcs must be a list of integers"}, 400
    for code in codes:
        try:
            s["server"].set_dtc(int(str(code), 0))
        except (ValueError, TypeError) as e:
            return {"error": f"invalid DTC code: {e}"}, 400
    return _obd_view(sid), 200


@bp.delete("/obd/servers/<sid>/dtcs")
def clear_obd_dtcs(sid):
    s = _obd.get(sid)
    if s is None:
        return {"error": "unknown OBD server"}, 404
    s["server"].clear_dtcs()
    return _obd_view(sid), 200


@bp.post("/obd/servers/<sid>/pids")
def set_obd_pids(sid):
    s = _obd.get(sid)
    if s is None:
        return {"error": "unknown OBD server"}, 404
    try:
        values = _pid_map(_json().get("pids", {}))
        for pid, value in values.items():
            s["server"].set_value(pid, value)
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    return _obd_view(sid), 200


@bp.post("/obd/request")
def obd_request():
    body = _json()
    s = _obd.get(body.get("server_id"))
    if s is None:
        return {"error": "unknown OBD server"}, 404
    try:
        pid = int(str(body.get("pid")), 0)
    except (ValueError, TypeError) as e:
        return {"error": f"pid must be an integer or 0x-prefixed hex string: {e}"}, 400
    if pid not in PIDS:
        return {"error": f"PID 0x{pid:02X} is not implemented"}, 400
    client = ObdClient(trace.channel, req_id=s["req_id"], resp_id=s["resp_id"], timeout=2.0)
    try:
        value, unit, raw = client.request(pid)
    except Exception as e:  # ISO-TP, timeout and negative-response errors surface to the caller
        return {"error": str(e)}, 504
    finally:
        client.close()
    return {"pid": f"0x{pid:02X}", "name": PIDS[pid]["name"], "value": value, "unit": unit,
            "raw": raw.hex()}, 200


# ---- DoIP ------------------------------------------------------------------
@bp.post("/doip/start")
def start_doip():
    from opensdv.core.channels import bridge_ip as _bridge_ip
    body = _json()
    if not _uds:
        return {"error": "start a UDS server first (DoIP forwards to it)"}, 409
    first = next(iter(_uds.values()))
    port = int(body.get("port", 13400))
    network = body.get("network")  # "tap" | "loopback" | None (auto)
    if network == "tap":
        host = _bridge_ip()
        if not host:
            return {"error": "no TAP bridge (br0) with an IP address found on this host"}, 503
    elif network == "loopback":
        host = "127.0.0.1"
    else:
        host = body.get("host") or _bridge_ip() or "127.0.0.1"
    server = DoipServer(lambda: UdsClient(trace.channel, first["req_id"], first["resp_id"], timeout=2.0),
                        host=host, port=port)
    server.start()
    _doip["default"] = server
    log.add(f"DoIP server listening on {host}:{port}", source="doip")
    return {"host": host, "port": port, "forwards_to": first["id"]}, 201


@bp.post("/doip/stop")
def stop_doip():
    server = _doip.pop("default", None)
    if server:
        server.stop()
    return {"stopped": server is not None}, 200


# ---- SOME/IP ---------------------------------------------------------------
@bp.post("/someip/services")
def create_someip_service():
    from opensdv.core.channels import bridge_ip as _bridge_ip
    body = _json()
    network = body.get("network")  # "tap" | "loopback" | None (auto)
    if network == "tap":
        host = _bridge_ip()
        if not host:
            return {"error": "no TAP bridge (br0) with an IP address found on this host"}, 503
    elif network == "loopback":
        host = "127.0.0.1"
    else:
        host = body.get("host") or _bridge_ip() or "127.0.0.1"
    svc = SomeIpService(int(body.get("service_id", 0x1234)), int(body.get("instance_id", 1)),
                        host=host, sd_port=body.get("sd_port"))
    svc.start()
    sid = uuid.uuid4().hex[:8]
    _someip[sid] = svc
    log.add(f"SOME/IP service 0x{svc.service_id:04X} offered on UDP {svc.port} (host {host})", source="someip")
    return {"id": sid, "service_id": f"0x{svc.service_id:04X}", "host": host, "port": svc.port}, 201


@bp.post("/someip/call")
def someip_call():
    body = _json()
    service_id = int(str(body.get("service_id", 0)), 0)  # accepts 4660 or "0x1234"
    svc = next((s for s in _someip.values() if s.service_id == service_id), None)
    if svc is None:
        return {"error": "unknown service"}, 404
    client = SomeIpClient(host=svc.host)
    try:
        out = client.call(svc.service_id, int(str(body.get("method_id", 1)), 0),
                          bytes.fromhex(body.get("payload", "")), svc.port)
    except Exception as e:
        return {"error": str(e)}, 504
    finally:
        client.close()
    return {"payload": out.hex()}, 200


@bp.get("/someip/discover")
def someip_discover():
    port = request.args.get("sd_port", type=int)
    if not port:
        return {"error": "sd_port is required"}, 400
    return {"offers": SomeIpClient().find_offers(port, wait=1.5)}, 200


# ---- LIN and FlexRay -------------------------------------------------------
@bp.post("/lin/schedules")
def start_lin():
    try:
        lin = LinMaster(trace.channel, _json().get("table", []))
    except (ValueError, KeyError) as e:
        return {"error": str(e)}, 400
    lin.start()
    _schedules["lin"] = lin
    log.add(f"LIN schedule started ({len(lin.table)} frames)", source="lin")
    return {"status": "running", "frames": len(lin.table)}, 201


@bp.delete("/lin/schedules")
def stop_lin():
    lin = _schedules.pop("lin", None)
    if lin:
        lin.stop()
    return {"stopped": lin is not None}, 200


@bp.post("/flexray/clusters")
def start_flexray():
    body = _json()
    try:
        dyn = [int(str(d), 0) for d in body.get("dynamic_slots", [])]
        fr = FlexRayCluster(trace.channel, body.get("cycle_ms", 10), body.get("slots", []),
                            dynamic_slots=dyn, minislot_ms=body.get("minislot_ms", 0.1))
    except (ValueError, KeyError, TypeError) as e:
        return {"error": str(e)}, 400
    old = _schedules.pop("flexray", None)
    if old:
        old.stop()
    fr.start()
    _schedules["flexray"] = fr
    log.add(f"FlexRay cluster started ({fr.cycle_ms} ms cycle)", source="flexray")
    return {"status": "running", "slots": len(fr.slots), "dynamic_slots": fr.dynamic_slots}, 201


@bp.post("/flexray/clusters/dynamic")
def flexray_dynamic_pending():
    """Queue one frame for a dynamic minislot; it is sent in that minislot of the next cycle if still queued."""
    fr = _schedules.get("flexray")
    if fr is None:
        return {"error": "start a FlexRay cluster first"}, 409
    body = _json()
    try:
        slot = int(str(body.get("slot")), 0)
        fr.set_dynamic_pending(slot, bytes.fromhex(body.get("data", "")))
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    return {"queued": slot, "pending": fr.pending_dynamic()}, 200


@bp.get("/flexray/clusters/dynamic")
def flexray_dynamic_status():
    fr = _schedules.get("flexray")
    if fr is None:
        return {"error": "no FlexRay cluster running"}, 404
    return {"dynamic_slots": fr.dynamic_slots, "pending": fr.pending_dynamic(),
            "dynamic_frames_sent": fr.dynamic_frames, "minislots_skipped": fr.dynamic_skipped,
            "cycles": fr.cycles}, 200


@bp.delete("/flexray/clusters")
def stop_flexray():
    fr = _schedules.pop("flexray", None)
    if fr:
        fr.stop()
    return {"stopped": fr is not None}, 200


@bp.post("/uds/servers/<sid>/dtc")
def set_dtc(sid):
    s = _uds.get(sid)
    if s is None:
        return {"error": "unknown server"}, 404
    body = _json()
    code = int(str(body.get("code", "0")), 0)
    s["server"].set_dtc(code, int(str(body.get("status", 0x09)), 0))
    return {"dtcs": {f"0x{c:06X}": st for c, st in s["server"].dtcs.items()}}, 201


@bp.get("/uds/servers/<sid>/flash")
def read_flash(sid):
    s = _uds.get(sid)
    if s is None:
        return {"error": "unknown server"}, 404
    addr = int(request.args.get("addr", str(s["server"].flash_base)), 0)
    size = int(request.args.get("size", "16"), 0)
    return {"addr": f"0x{addr:08X}", "data": s["server"].flash_read(addr, size).hex()}, 200


@bp.post("/lin/slaves")
def start_lin_slave():
    body = _json()
    try:
        slave = LinSlave(trace.channel, body.get("responses", {}))
    except (ValueError, KeyError) as e:
        return {"error": str(e)}, 400
    slave.start()
    _schedules["lin_slave"] = slave
    log.add(f"LIN slave started ({len(slave.responses)} frames)", source="lin")
    return {"status": "running", "frames": len(slave.responses)}, 201


@bp.delete("/lin/slaves")
def stop_lin_slave():
    slave = _schedules.pop("lin_slave", None)
    if slave:
        slave.stop()
    return {"stopped": slave is not None}, 200


_ldfs = {}


@bp.post("/lin/ldf")
def upload_ldf():
    from opensdv.protocols import ldf as ldf_mod
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    try:
        parsed = ldf_mod.parse(f.read().decode("utf-8", errors="strict"))
    except (ValueError, IndexError, UnicodeDecodeError) as e:
        return {"error": f"cannot read LDF: {e}"}, 400
    problems = ldf_mod.validate(parsed)
    if problems:
        return {"error": "LDF is invalid", "problems": problems}, 400
    lid = uuid.uuid4().hex[:8]
    _ldfs[lid] = parsed
    log.add(f"LDF loaded: {f.filename} ({len(parsed.frames)} frames)", source="lin")
    return {"id": lid, **parsed.summary()}, 201


@bp.post("/lin/ldf/<lid>/schedules/<table>/start")
def start_ldf_schedule(lid, table):
    from opensdv.protocols.schedules import LinSlave as _Slave
    parsed = _ldfs.get(lid)
    if parsed is None:
        return {"error": "unknown LDF"}, 404
    try:
        entries = parsed.schedule_table(table)
        master = LinMaster(trace.channel, entries)
    except (KeyError, ValueError) as e:
        return {"error": str(e)}, 400
    old_slave = _schedules.pop("ldf_slave", None)
    if old_slave:
        old_slave.stop()
    if request.get_json(silent=True, force=True) or request.args.get("slaves", "1") == "1":
        responses = {f"0x{f.frame_id:02X}": parsed.frame_bytes(f.name).hex()
                     for f in parsed.frames.values() if f.publisher != parsed.master}
        if responses:
            slave = _Slave(trace.channel, responses)
            slave.start()
            _schedules["ldf_slave"] = slave
    old = _schedules.pop("lin", None)
    if old:
        old.stop()
    master.start()
    _schedules["lin"] = master
    log.add(f"LDF schedule {table} started ({len(entries)} slots)", source="lin")
    return {"schedule": table, "slots": len(entries)}, 201


@bp.get("/lin/ldf")
def list_ldfs():
    return {"ldfs": [{"id": lid, **ldf.summary()} for lid, ldf in _ldfs.items()]}, 200


@bp.get("/lin/ldf/<lid>")
def get_ldf(lid):
    ldf = _ldfs.get(lid)
    if ldf is None:
        return {"error": "unknown LDF"}, 404
    return {"id": lid, **ldf.summary()}, 200


@bp.get("/lin/ldf/<lid>/signals")
def ldf_signals(lid):
    ldf = _ldfs.get(lid)
    if ldf is None:
        return {"error": "unknown LDF"}, 404
    sigs = [{"name": s.name, "size": s.size, "init": s.init, "publisher": s.publisher,
             "subscribers": s.subscribers} for s in ldf.signals.values()]
    return {"id": lid, "signals": sigs, "count": len(sigs)}, 200


@bp.get("/lin/ldf/<lid>/frames")
def ldf_frames(lid):
    ldf = _ldfs.get(lid)
    if ldf is None:
        return {"error": "unknown LDF"}, 404
    frames = [{"name": f.name, "frame_id": f.frame_id, "publisher": f.publisher,
               "length": f.length, "signals": [s for s, _ in f.layout]} for f in ldf.frames.values()]
    return {"id": lid, "frames": frames, "count": len(frames)}, 200


@bp.delete("/lin/ldf/<lid>")
def delete_ldf(lid):
    if lid not in _ldfs:
        return {"error": "unknown LDF"}, 404
    del _ldfs[lid]
    return {"deleted": lid}, 200


# ---- ISO-TP sessions --------------------------------------------------------
_isotp_sessions = {}


@bp.post("/can/isotp/sessions")
@require_role("tester")
def isotp_create():
    body = request.get_json(silent=True) or {}
    tx_id = body.get("tx_id")
    rx_id = body.get("rx_id")
    if tx_id is None or rx_id is None:
        return {"error": "tx_id and rx_id are required"}, 400
    channel = body.get("channel", "vcan0")
    timeout = float(body.get("timeout", 2.0))
    from opensdv.protocols.isotp import IsoTpEndpoint
    try:
        ep = IsoTpEndpoint(channel, int(tx_id, 0) if isinstance(tx_id, str) else int(tx_id),
                           int(rx_id, 0) if isinstance(rx_id, str) else int(rx_id), timeout=timeout)
    except Exception as e:
        return {"error": f"cannot open ISO-TP endpoint: {e}"}, 400
    sid = uuid.uuid4().hex[:8]
    _isotp_sessions[sid] = {"id": sid, "channel": channel, "tx_id": tx_id, "rx_id": rx_id, "ep": ep}
    log.add(f"ISO-TP session {sid} opened on {channel}", source="isotp")
    return {"id": sid, "channel": channel, "tx_id": tx_id, "rx_id": rx_id}, 201


@bp.post("/can/isotp/sessions/<sid>/send")
@require_role("tester")
def isotp_send(sid):
    sess = _isotp_sessions.get(sid)
    if sess is None:
        return {"error": "unknown ISO-TP session"}, 404
    body = request.get_json(silent=True) or {}
    payload_hex = body.get("payload_hex", "")
    try:
        payload = bytes.fromhex(payload_hex)
    except ValueError:
        return {"error": "invalid hex payload"}, 400
    try:
        sess["ep"].send(payload)
    except Exception as e:
        return {"error": str(e)}, 502
    return {"sent": len(payload)}, 200


@bp.get("/can/isotp/sessions/<sid>/recv")
@require_role("tester")
def isotp_recv(sid):
    sess = _isotp_sessions.get(sid)
    if sess is None:
        return {"error": "unknown ISO-TP session"}, 404
    timeout = float(request.args.get("timeout", 2.0))
    try:
        data = sess["ep"].recv(timeout=timeout)
    except TimeoutError:
        return {"error": "timeout waiting for response"}, 408
    except Exception as e:
        return {"error": str(e)}, 502
    return {"payload_hex": data.hex(), "length": len(data)}, 200


@bp.delete("/can/isotp/sessions/<sid>")
@require_role("tester")
def isotp_close(sid):
    sess = _isotp_sessions.pop(sid, None)
    if sess is None:
        return {"error": "unknown ISO-TP session"}, 404
    try:
        sess["ep"].close()
    except Exception:
        pass
    log.add(f"ISO-TP session {sid} closed", source="isotp")
    return {"closed": sid}, 200


@bp.get("/can/isotp/sessions")
@require_role("viewer")
def isotp_list():
    return {"sessions": [{"id": s["id"], "channel": s["channel"],
                          "tx_id": s["tx_id"], "rx_id": s["rx_id"]}
                         for s in _isotp_sessions.values()]}, 200


# ---- Security algorithms (UDS SecurityAccess) --------------------------------

@bp.get("/can/security/algorithms")
@require_role("viewer")
def security_algorithms():
    from opensdv.protocols import security as sec
    return {"algorithms": sec.names()}, 200


@bp.post("/uds/servers/<sid>/security/unlock")
@require_role("tester")
def uds_security_unlock(sid):
    from opensdv.protocols import security as sec
    srv = _uds.get(sid)
    if srv is None:
        return {"error": "unknown UDS server"}, 404
    body = request.get_json(silent=True) or {}
    algorithm = body.get("algorithm", "xor-demo")
    seed = body.get("seed")
    if seed is None:
        return {"error": "seed is required"}, 400
    try:
        key_fn = sec.get(algorithm)
    except KeyError as e:
        return {"error": str(e)}, 404
    seed_int = int(seed, 0) if isinstance(seed, str) else int(seed)
    key = key_fn(seed_int)
    return {"algorithm": algorithm, "seed": seed_int, "key": key,
            "key_hex": f"0x{key:04X}"}, 200


@bp.get("/lin/responses")
def lin_responses():
    master = _schedules.get("lin")
    return {"responses": {f"0x{k:02X}": v.hex() for k, v in (master.responses.items() if master else [])}}, 200


@bp.post("/gateway")
@require_role("tester")
def start_gateway():
    body = _json()
    old = _gateway.pop("gw", None)
    if old:
        old.stop()
    try:
        gw = Gateway(body.get("rules", []))
    except ValueError as e:
        return {"error": str(e)}, 400
    gw.start()
    _gateway["gw"] = gw
    log.add(f"Gateway started: {len(gw.rules)} rule(s)", source="can")
    return {"rules": gw.rules}, 201


@bp.get("/gateway")
@require_role("viewer")
def get_gateway():
    gw = _gateway.get("gw")
    return ({"rules": gw.rules, "forwarded": gw.forwarded}, 200) if gw else ({"rules": [], "forwarded": 0}, 200)


@bp.delete("/gateway")
@require_role("tester")
def stop_gateway():
    gw = _gateway.pop("gw", None)
    if gw:
        gw.stop()
    return {"stopped": gw is not None}, 200


@bp.post("/nm")
def start_nm():
    body = _json()
    old = _nm.pop("nm", None)
    if old:
        old.stop()
    try:
        nm = NetworkManagement(body.get("channel", trace.channel), body.get("nodes", {}),
                               cycle_ms=int(body.get("cycle_ms", 50)),
                               sleep_timeout_ms=int(body.get("sleep_timeout_ms", 300)))
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    nm.start()
    _nm["nm"] = nm
    log.add(f"Network management started: {len(nm.nodes)} node(s)", source="can")
    return nm.snapshot(), 201


@bp.get("/nm")
def get_nm():
    nm = _nm.get("nm")
    return (nm.snapshot(), 200) if nm else ({"error": "network management is not running"}, 404)


@bp.post("/nm/<node>/<action>")
def nm_node_action(node, action):
    nm = _nm.get("nm")
    if nm is None:
        return {"error": "network management is not running"}, 404
    try:
        if action == "sleep":
            nm.request_sleep(node)
        elif action == "wake":
            nm.request_bus(node)
        else:
            return {"error": "action must be sleep or wake"}, 400
    except KeyError:
        return {"error": "unknown NM node"}, 404
    return nm.snapshot(), 200


LIBRARY_DIR = __import__("pathlib").Path(__file__).resolve().parent.parent / "testing" / "library"


@bp.get("/diaglib")
def list_diaglib():
    return {"suites": sorted(p.stem for p in LIBRARY_DIR.glob("*.py"))}, 200


@bp.post("/diaglib/<suite>/run")
def run_diaglib(suite):
    import json as _jsonlib
    import os as _os
    import subprocess as _sp
    import sys as _sys
    body = _json()
    path = LIBRARY_DIR / f"{suite}.py"
    if not path.exists():
        return {"error": "unknown diagnostic library suite"}, 404
    server = _uds.get(body.get("server_id"))
    if server is None:
        return {"error": "unknown UDS server"}, 404
    root = LIBRARY_DIR.parent.parent.parent
    env = {**_os.environ, "PYTHONPATH": str(root), "OPENSDV_URL": request.host_url.rstrip("/"),
           "UDS_SERVER_ID": server["id"], "UDS_SECURITY": body.get("security", "xor-demo")}
    proc = _sp.run([_sys.executable, "-m", "opensdv.testing.unit_runner", "--file", str(path)],
                   capture_output=True, text=True, env=env, cwd=str(root), timeout=int(body.get("timeout_s", 120)))
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT:")), None)
    if line is None:
        return {"error": "diagnostic suite did not produce a result", "stderr": proc.stderr[-800:]}, 500
    return {"suite": suite, **_jsonlib.loads(line[len("RESULT:"):])}, 200


@bp.get("/protocols/status")
def protocol_status():
    return {"uds_servers": len(_uds), "doip": "default" in _doip, "someip_services": len(_someip),
            "lin": "lin" in _schedules, "flexray": "flexray" in _schedules, "obd_servers": len(_obd)}, 200


@bp.get("/odx/<oid>/variants")
def get_odx_variants(oid):
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    return {"id": oid, "variants": o["db"].variants}, 200


@bp.get("/odx/<oid>/comparams")
def get_odx_comparams(oid):
    """List COMPARAMs. Optional ?variant= returns only the COMPARAMs effective for that ECU variant
    (from the variant's COMPARAM-REFS chain, with variant-specific value overrides). Optional
    ?param_class= filters by PARAM-CLASS in either mode."""
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    param_class = request.args.get("param_class")
    variant_name = request.args.get("variant")
    if variant_name:
        try:
            comparams_dict = o["db"].comparams_for_variant(variant_name)
        except KeyError:
            return {"error": f"no ECU variant named {variant_name!r}"}, 404
        comparams = list(comparams_dict.values())
        total = len(o["db"].comparams)
    else:
        comparams = list(o["db"].comparams.values())
        total = len(o["db"].comparams)
    if param_class:
        comparams = [c for c in comparams if (c.get("param_class") or "").upper() == param_class.upper()]
    return {"id": oid, "comparams": comparams, "total": total, "variant": variant_name}, 200


@bp.get("/odx/<oid>/dtcs")
def get_odx_dtcs(oid):
    """List all DIAG-TROUBLE-CODEs parsed from this ODX database."""
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    dtcs = [d.summary() for d in o["db"].dtcs.values()]
    return {"id": oid, "dtcs": dtcs, "total": len(dtcs)}, 200


@bp.get("/odx/<oid>/ecu-mem")
def get_odx_ecu_mem(oid):
    """List ECU-MEM memory segments parsed from this ODX database."""
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    mems = [m.summary() for m in o["db"].ecu_mems.values()]
    return {"id": oid, "ecu_mems": mems, "total": len(mems)}, 200


@bp.get("/odx/<oid>/state")
def get_odx_state(oid):
    """Return the current state of each STATE-CHART in this ODX database."""
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    sm = o["state_machine"]
    charts = [{"name": c.name, "id": c.id, "start_state": c.start_state,
               "states": sorted(c.states.keys())}
              for c in o["db"].state_charts.values()]
    return {"id": oid, "current": sm.current_states(), "charts": charts}, 200


@bp.post("/odx/<oid>/state")
def set_odx_state(oid):
    """Set the current state of a STATE-CHART. Body: {"chart": "<name>", "state": "<name>"}."""
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    body = _json()
    chart_name = body.get("chart")
    state_name = body.get("state")
    if not chart_name or not state_name:
        return {"error": "body must include 'chart' and 'state'"}, 400
    try:
        o["state_machine"].set_state(chart_name, state_name)
    except KeyError as e:
        return {"error": str(e)}, 404
    return {"id": oid, "current": o["state_machine"].current_states()}, 200


@bp.get("/odx/<oid>/testcases")
def get_odx_testcases(oid):
    from opensdv.core import odx as odx_mod
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    variant = request.args.get("variant")
    try:
        source = odx_mod.generate_testcases(o["db"], variant=variant)
    except KeyError as e:
        return {"error": str(e)}, 404
    return source, 200, {"Content-Type": "text/x-python"}


@bp.get("/network")
def get_network():
    """TAP/bridge network info: interfaces present, IP, bridge membership."""
    from opensdv.core.channels import describe_tap_network
    return describe_tap_network(), 200


# ---- ODX (diagnostic description) -------------------------------------------
# Imported PDX/.odx-d databases; named services run against the UDS servers above. See core/odx.py for scope.
_odx = {}


@bp.post("/odx")
def import_odx():
    from opensdv.core import odx as odx_mod
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    data = f.read()
    name = (f.filename or "").lower()
    try:
        if name.endswith(".pdx") or data[:2] == b"PK":
            db = odx_mod.parse_pdx(data)
        else:
            db = odx_mod.parse_odx_d(data, name=f.filename or "layer.odx-d")
    except (ValueError, KeyError) as e:
        return {"error": f"cannot read ODX: {e}"}, 400
    oid = uuid.uuid4().hex[:8]
    sm = odx_mod.StateMachine(db)
    _odx[oid] = {"db": db, "filename": f.filename, "state_machine": sm, "raw": data}
    log.add(f"ODX loaded: {f.filename} ({len(db.services)} services)", source="odx")
    return {"id": oid, "filename": f.filename, **db.summary()}, 201


@bp.get("/odx/<oid>")
def get_odx(oid):
    from flask import request as flask_request
    from opensdv.core import odx as odx_mod
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404

    encodable_only = flask_request.args.get("encodable", "").lower() in ("1", "true", "yes")
    semantic_filter = flask_request.args.get("semantic", "").strip().upper() or None

    def _example(svc):
        d = svc.summary()
        if svc.encodable:
            try:
                d["example_request"] = odx_mod.encode_request(svc, {}).hex()
            except Exception:
                d["example_request"] = None
        else:
            d["example_request"] = None
        return d

    services = list(o["db"].services.values())
    if encodable_only:
        services = [s for s in services if s.encodable]
    if semantic_filter:
        services = [s for s in services if (s.semantic or "").upper() == semantic_filter]

    return {"id": oid, "filename": o["filename"], **o["db"].summary(),
            "service_list": [_example(s) for s in services]}, 200


@bp.get("/odx/<oid>/services")
def list_odx_services(oid):
    """List services for an ODX database. Accepts ?encodable=true and ?semantic=<value> filters."""
    from flask import request as flask_request
    from opensdv.core import odx as odx_mod
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404

    encodable_only = flask_request.args.get("encodable", "").lower() in ("1", "true", "yes")
    semantic_filter = flask_request.args.get("semantic", "").strip().upper() or None

    def _example(svc):
        d = svc.summary()
        if svc.encodable:
            try:
                d["example_request"] = odx_mod.encode_request(svc, {}).hex()
            except Exception:
                d["example_request"] = None
        else:
            d["example_request"] = None
        return d

    services = list(o["db"].services.values())
    if encodable_only:
        services = [s for s in services if s.encodable]
    if semantic_filter:
        services = [s for s in services if (s.semantic or "").upper() == semantic_filter]

    return {"id": oid, "services": [_example(s) for s in services],
            "total": len(services)}, 200


@bp.post("/odx/<oid>/services/<name>/run")
def run_odx_service(oid, name):
    from opensdv.core import odx as odx_mod
    o = _odx.get(oid)
    if o is None:
        return {"error": "unknown ODX database"}, 404
    try:
        svc = o["db"].service(name)
    except KeyError as e:
        return {"error": str(e)}, 404
    sm = o["state_machine"]
    if not sm.allowed(svc):
        current = sm.current_states()
        return {"error": f"service {name!r} not allowed in current state",
                "current_states": current, "allowed_states": sorted(svc.allowed_state_ids)}, 409
    body = _json()
    s = _uds.get(body.get("server_id"))
    if s is None:
        return {"error": "unknown UDS server"}, 404
    try:
        payload = odx_mod.encode_request(svc, body.get("params") or {})
    except ValueError as e:
        return {"error": str(e)}, 400
    client = UdsClient(trace.channel, req_id=s["req_id"], resp_id=s["resp_id"], timeout=2.0)
    try:
        resp = client.request(payload)
    except Exception as e:
        return {"error": str(e), "request": payload.hex()}, 504
    finally:
        client.close()
    decoded = odx_mod.decode_response(svc, resp, request=payload, db=o["db"])
    return {"request_hex": payload.hex(), "response_hex": resp.hex(), **decoded}, 200


# ── Round 126: DoIP status ────────────────────────────────────────────────────

@bp.get("/doip/status")
def doip_status():
    """Return the current DoIP server status."""
    server = _doip.get("default")
    if server is None:
        return {"running": False}, 200
    return {"running": True, "host": getattr(server, "host", None),
            "port": getattr(server, "port", None)}, 200


# ── Round 127: SOME/IP service management ─────────────────────────────────────

@bp.get("/someip/services")
def list_someip_services():
    """List all running SOME/IP services."""
    result = []
    for sid, svc in _someip.items():
        result.append({"id": sid, "service_id": f"0x{svc.service_id:04X}",
                        "host": getattr(svc, "host", None), "port": getattr(svc, "port", None)})
    return {"services": result, "count": len(result)}, 200


@bp.delete("/someip/services/<sid>")
@require_role("tester")
def delete_someip_service(sid):
    """Stop and remove a SOME/IP service by its instance ID."""
    svc = _someip.pop(sid, None)
    if svc is None:
        return {"error": "unknown service id"}, 404
    try:
        svc.stop()
    except Exception:
        pass
    return {"stopped": sid}, 200


# ── Round 128: CAN FD node toggle ─────────────────────────────────────────────

@bp.get("/can/canfd/status")
def canfd_status():
    """Return the CAN FD capability of each active channel."""
    from opensdv.runtime import channels
    result = {}
    for name, ch in channels.channels.items():
        result[name] = {"canfd": getattr(ch, "canfd", False)}
    return {"channels": result}, 200


@bp.patch("/can/nodes/<node_id>/canfd")
@require_role("tester")
def set_node_canfd(node_id):
    """Enable or disable CAN FD mode on a CAN node."""
    from opensdv.runtime import registry
    node = registry.get(node_id)
    if node is None:
        return {"error": "unknown node"}, 404
    body = _json()
    enabled = bool(body.get("enabled", True))
    try:
        node.canfd = enabled
    except AttributeError:
        return {"error": "node does not support canfd attribute"}, 400
    return {"id": node_id, "canfd": enabled}, 200


# ── Round 129: J1939 decode ────────────────────────────────────────────────────

@bp.get("/j1939/pgns")
def j1939_pgns():
    """Return the J1939 PGN table (name and description for known PGNs)."""
    from opensdv.core import j1939 as _j1939
    rows = [{"pgn": pgn, "pgn_hex": f"0x{pgn:04X}", **meta}
            for pgn, meta in sorted(_j1939.PGN_TABLE.items())]
    return {"pgns": rows, "count": len(rows)}, 200


@bp.post("/j1939/decode")
def j1939_decode():
    """Decode a raw 29-bit CAN ID + data bytes as J1939.
    Body: {can_id: int, data: "hex"}.
    """
    from opensdv.core import j1939 as _j1939
    body = _json()
    raw_id = body.get("can_id")
    data_hex = body.get("data", "")
    if raw_id is None:
        return {"error": "can_id is required"}, 400
    try:
        can_id = int(str(raw_id), 0)
        data = bytes.fromhex(data_hex)
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    if not _j1939.is_29bit(can_id):
        return {"error": "not a 29-bit J1939 frame (bit 29 must be set)"}, 400
    fields = _j1939.parse_29bit_id(can_id)
    spns = _j1939.decode_pgn(fields["pgn"], data)
    return {"fields": fields, "pgn_hex": f"0x{fields['pgn']:04X}",
            "pgn_name": (_j1939.PGN_TABLE.get(fields["pgn"]) or {}).get("name", ""),
            "spns": spns}, 200


# ── Round 130: FlexRay cluster status & slot update ───────────────────────────

@bp.get("/flexray/clusters")
def flexray_status():
    """Return the current FlexRay cluster configuration and counters."""
    fr = _schedules.get("flexray")
    if fr is None:
        return {"running": False}, 200
    return {"running": True, "cycle_ms": fr.cycle_ms, "slots": len(fr.slots),
            "dynamic_slots": fr.dynamic_slots, "cycles": fr.cycles,
            "minislot_ms": fr.minislot_ms}, 200


@bp.patch("/flexray/clusters")
@require_role("tester")
def update_flexray():
    """Update the static slot table of a running FlexRay cluster."""
    fr = _schedules.get("flexray")
    if fr is None:
        return {"error": "no FlexRay cluster running"}, 409
    body = _json()
    if "slots" in body:
        try:
            fr.update_slots(body["slots"])
        except (ValueError, AttributeError) as e:
            return {"error": str(e)}, 400
    return {"slots": len(fr.slots), "dynamic_slots": fr.dynamic_slots}, 200


# ---- SOVD ------------------------------------------------------------------
@bp.post("/sovd/start")
@require_role("tester")
def start_sovd():
    """Start an SOVD HTTP gateway on the given host/port (default 127.0.0.1:8080).

    Requires an active UDS server.  The SOVD server exposes:
      GET  /sovd/v1/data-oriented-services          list data items
      GET  /sovd/v1/data-oriented-services/{id}     read DID
      POST /sovd/v1/data-oriented-services/{id}     write DID
      GET  /sovd/v1/faults                          read DTCs
      DELETE /sovd/v1/faults                        clear DTCs
      GET  /sovd/v1/capabilities                    capability list
    """
    from opensdv.protocols.sovd import SovdServer
    body = _json()
    if not _uds:
        return {"error": "start a UDS server first (SOVD forwards to it)"}, 409
    first = next(iter(_uds.values()))
    host = body.get("host", "127.0.0.1")
    port = int(body.get("port", 8080))
    known_dids = [int(d, 0) if isinstance(d, str) else int(d) for d in body.get("dids", [])] or None
    server = SovdServer(
        lambda: UdsClient(trace.channel, first["req_id"], first["resp_id"], timeout=2.0),
        host=host, port=port, known_dids=known_dids,
    )
    server.start()
    _sovd["default"] = server
    log.add(f"SOVD server listening on {host}:{port}", source="sovd")
    return {"host": host, "port": port, "forwards_to": first["id"]}, 201


@bp.post("/sovd/stop")
@require_role("tester")
def stop_sovd():
    """Stop the SOVD gateway."""
    server = _sovd.pop("default", None)
    if server:
        server.stop()
    return {"stopped": server is not None}, 200


@bp.get("/sovd/status")
@require_role("viewer")
def sovd_status():
    """Return whether an SOVD server is running."""
    server = _sovd.get("default")
    if server is None:
        return {"running": False}, 200
    return {"running": True, "host": server.host, "port": server.port}, 200
