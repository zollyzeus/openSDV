"""Virtual CAN ECUs: each owns a CAN socket and transmits its periodic messages on the bus.

A TX message is either raw ({"id", "data", "period_ms"}) or DBC-driven
({"message": "<DBC name>", "signals": {...}, "period_ms"}). Signal values can be changed while running.

RX message handlers react to incoming frames: {"id": 0x123, "respond": {"id": 0x456, "data": "aabb"}}
sends a one-shot reply whenever 0x123 arrives. "id" can be a DBC message name; "respond" can also be
DBC-driven ({"message": "Name", "signals": {...}}). Handlers run in a dedicated RX thread.

Transmission is driven by the shared real-time tick (opensdv.core.rtsched), not by one thread per
message sleeping on its own timer: every node's periodic TX is one task dispatched from the same
heartbeat, so timing is centrally measurable (jitter, overruns) instead of N independent sleepers
each drifting on their own.
"""
import collections
import socket as _socket
import threading
import time
import uuid

import opensdv.core.can_io as can_io
from opensdv.core.errors import BUS_OFF, PASSIVE, FaultConfinement
from opensdv.core.faults import INJECTOR
from opensdv.core.rtsched import rt


class _ScriptCtx:
    """Execution context passed to on_rx(can_id, data, ctx) in node scripts."""
    def __init__(self, sock_ref, log_fn):
        self._sock_ref = sock_ref
        self._log = log_fn

    def send(self, can_id, data_hex):
        """Send a CAN frame from this node's socket."""
        sock = self._sock_ref()
        if sock is None:
            return
        try:
            sock.send(can_io.encode(can_id, bytes.fromhex(data_hex)))
        except OSError:
            pass

    def log(self, msg):
        """Emit a log message to the platform event log."""
        self._log(str(msg))


_SUPPRESS = object()  # sentinel: on_tick returning None means "suppress this TX frame"


def _compile_script(source):
    """Compile Python source and return a namespace dict containing on_rx/on_tick if defined.
    Raises SyntaxError/ValueError on bad source."""
    ns = {}
    code = compile(source, "<node_script>", "exec")  # raises SyntaxError on bad code
    exec(code, ns)  # noqa: S102
    return ns


class Node:
    def __init__(self, name, channel, tx_messages, rx_messages=None, role="ECU", resolver=None,
                 node_id=None, auto_start=False, canfd=False):
        self.id = node_id or f"node_{uuid.uuid4().hex[:8]}"
        self.auto_start = bool(auto_start)  # restarted with the service if it was running (runstate.py)
        self.canfd = bool(canfd)  # when True every TX frame uses CAN FD (BRS set) regardless of DLC
        self.name = name
        self.role = role  # "ECU", or "EUT" for the ECU under test
        self.channel = channel
        self.status = "stopped"
        self.sent = 0
        self.received = 0
        self.errors = FaultConfinement()
        self._tx_timestamps = collections.deque()  # rolling window for fps_now
        self._tx_peak_fps = 0.0
        self._resolver = resolver
        self._specs = []
        self._values = {}
        self._rx_specs = []
        self._sock = None
        self._task_names = []
        self._rx_thread = None
        self._lock = threading.Lock()
        self._script_source = None    # uploaded Python source
        self._script_on_rx = None    # compiled on_rx callable, or None
        self._script_on_tick = None  # compiled on_tick callable, or None
        for i, spec in enumerate(tx_messages or []):
            self._specs.append(self._prepare(spec, i))
        for spec in rx_messages or []:
            self._rx_specs.append(self._prepare_rx(spec))

    def _prepare_rx(self, spec):
        """Compile one rx_messages spec into an internal dict with resolved CAN IDs."""
        if "message" in spec:
            if self._resolver is None:
                raise ValueError("DBC-driven rx_messages needs a loaded database")
            msg = self._resolver(spec["message"])
            if msg is None:
                raise ValueError(f"unknown DBC message in rx_messages: {spec['message']}")
            match_id, match_name = msg.id, spec["message"]
        else:
            match_id, match_name = int(spec["id"]), None
        respond = spec.get("respond")
        respond_spec = None
        if respond:
            if "message" in respond:
                if self._resolver is None:
                    raise ValueError("DBC-driven respond needs a loaded database")
                resp_msg = self._resolver(respond["message"])
                if resp_msg is None:
                    raise ValueError(f"unknown DBC message in respond: {respond['message']}")
                respond_spec = {"message": resp_msg, "signals": dict(respond.get("signals", {}))}
            else:
                respond_spec = {"id": int(respond["id"]), "raw": bytes.fromhex(respond.get("data", ""))}
        return {"match_id": match_id, "match_name": match_name, "respond": respond_spec}

    def _call_script_on_rx(self, can_id, data):
        """Invoke the uploaded on_rx handler, swallowing any exception."""
        on_rx = self._script_on_rx
        if on_rx is None:
            return
        try:
            ctx = _ScriptCtx(lambda: self._sock, self._log_script)
            on_rx(can_id, data, ctx)
        except Exception:
            pass

    def _call_script_on_tick(self, index, data):
        """Invoke the uploaded on_tick handler before TX.

        Returns:
          _SUPPRESS  — script returned None; caller should skip the send
          bytes      — script returned modified payload; use it
          data       — no on_tick, or exception; use original payload
        """
        on_tick = self._script_on_tick
        if on_tick is None:
            return data
        try:
            ctx = _ScriptCtx(lambda: self._sock, self._log_script)
            result = on_tick(index, data, ctx)
            if result is None:
                return _SUPPRESS
            if isinstance(result, (bytes, bytearray)):
                return bytes(result)
        except Exception:
            pass
        return data

    def _log_script(self, msg):
        from opensdv.runtime import log as _log
        _log.add(f"[{self.name}] {msg}", source="node-script")

    def _rx_loop(self):
        while True:
            with self._lock:
                if self.status != "running" or self._sock is None:
                    return
                sock = self._sock
            try:
                raw = sock.recv(can_io.RECV_SIZE)
            except _socket.timeout:
                continue
            except OSError:
                return
            try:
                can_id, data = can_io.decode(raw)
            except Exception:
                continue
            for spec in self._rx_specs:
                if spec["match_id"] == can_id:
                    with self._lock:
                        self.received += 1
                    self._respond_rx(spec["respond"])
            self._call_script_on_rx(can_id, data)

    def _respond_rx(self, respond_spec):
        if respond_spec is None:
            return
        with self._lock:
            if self.status != "running" or self._sock is None:
                return
            sock = self._sock
        try:
            if "message" in respond_spec:
                from opensdv.core.dbc import encode
                data = encode(respond_spec["message"], respond_spec["signals"])
                frame = can_io.encode(respond_spec["message"].id, data)
            else:
                frame = can_io.encode(respond_spec["id"], respond_spec["raw"])
            sock.send(frame)
        except OSError:
            pass

    def _prepare(self, spec, index):
        period = int(spec.get("period_ms", 100))
        if period <= 0:
            raise ValueError("period_ms must be positive")
        brs = bool(spec.get("brs", False))  # CAN FD bit rate switch; FD itself is auto-detected from payload size
        if "message" in spec:
            if self._resolver is None:
                raise ValueError("DBC-driven TX needs a loaded database")
            msg = self._resolver(spec["message"])
            if msg is None:
                raise ValueError(f"unknown DBC message: {spec['message']}")
            self._values[index] = dict(spec.get("signals", {}))
            return {"index": index, "id": msg.id, "message": msg, "period_ms": period, "brs": brs}
        data = bytes.fromhex(spec["data"])
        return {"index": index, "id": int(spec["id"]), "raw": data, "period_ms": period, "brs": brs}

    def frame_for(self, spec):
        if "message" in spec:
            from opensdv.core.dbc import encode
            return encode(spec["message"], self._values[spec["index"]])
        return spec["raw"]

    def set_signals(self, index, values):
        with self._lock:
            if index not in self._values:
                raise KeyError(f"TX message {index} is not DBC-driven")
            self._values[index].update(values)
            spec = self._specs[index]
            encoded = self.frame_for(spec)
            return encoded.hex()

    def to_dict(self):
        out = []
        for s in self._specs:
            item = {"index": s["index"], "id": s["id"], "id_hex": f"0x{s['id']:03X}", "period_ms": s["period_ms"],
                    "brs": s["brs"]}
            if "message" in s:
                item["message"] = s["message"].name
                item["signals"] = dict(self._values[s["index"]])
            else:
                item["data"] = s["raw"].hex()
            out.append(item)
        rx_out = []
        for spec in self._rx_specs:
            item = {"message": spec["match_name"]} if spec["match_name"] else {"id": spec["match_id"]}
            if spec["respond"]:
                r = spec["respond"]
                if "message" in r:
                    item["respond"] = {"message": r["message"].name, "signals": dict(r["signals"])}
                else:
                    item["respond"] = {"id": r["id"], "data": r["raw"].hex()}
            rx_out.append(item)
        return {"id": self.id, "name": self.name, "role": self.role, "status": self.status,
                "channel": self.channel, "auto_start": self.auto_start, "canfd": self.canfd,
                "sent": self.sent, "received": self.received, "tx_messages": out, "rx_messages": rx_out,
                "errors": self.errors.snapshot(),
                "script": self._script_source}

    def set_script(self, source):
        """Upload Python source defining on_rx(can_id, data, ctx) and/or on_tick(index, data, ctx).
        At least one must be present. Raises SyntaxError or ValueError on bad source."""
        ns = _compile_script(source)
        on_rx = ns.get("on_rx")
        on_tick = ns.get("on_tick")
        if (on_rx is None or not callable(on_rx)) and (on_tick is None or not callable(on_tick)):
            raise ValueError("script must define on_rx(can_id, data, ctx) and/or on_tick(index, data, ctx)")
        with self._lock:
            self._script_source = source
            self._script_on_rx = on_rx if callable(on_rx or None) else None
            self._script_on_tick = on_tick if callable(on_tick or None) else None

    def clear_script(self):
        with self._lock:
            self._script_source = None
            self._script_on_rx = None
            self._script_on_tick = None

    def start(self):
        with self._lock:
            if self.status == "running":
                return
            self._sock = can_io.open_socket(self.channel, recv_own=False, timeout=0.2, fd=True)
            self._task_names = []
            for spec in self._specs:
                name = f"node-tx:{self.id}:{spec['index']}"
                rt.register(name, spec["period_ms"], lambda spec=spec: self._tx_once(spec))
                self._task_names.append(name)
            if self._rx_specs or self._script_on_rx is not None:
                self._rx_thread = threading.Thread(target=self._rx_loop, daemon=True,
                                                   name=f"node-rx:{self.id}")
                self._rx_thread.start()
            self.status = "running"

    def stop(self):
        with self._lock:
            if self.status != "running":
                return
            for name in self._task_names:
                rt.unregister(name)
            self._task_names = []
            if self._sock:
                self._sock.close()
                self._sock = None
            self.status = "stopped"
        if self._rx_thread:
            self._rx_thread.join(timeout=1.0)
            self._rx_thread = None

    def _tx_once(self, spec):
        """Called once per tick when this message's period is due. Must not block: a fault-injected
        delay schedules the actual send for later instead of sleeping here, which would stall every
        other node's tick task too."""
        with self._lock:
            if self.status != "running" or self._sock is None:
                return
            data = self.frame_for(spec) if "message" in spec else spec["raw"]
        if self.errors.state == BUS_OFF:
            return  # a bus-off node does not transmit until recovered; simply skip this tick
        data = self._call_script_on_tick(spec["index"], data)
        if data is _SUPPRESS:
            return  # script suppressed this TX frame
        send, data, delay = INJECTOR.apply(spec["id"], data)
        if not send:
            return
        if delay:
            threading.Timer(delay, self._do_send, args=(spec, data)).start()
        else:
            self._do_send(spec, data)

    def tx_rate_snapshot(self, window=5.0):
        """Return rolling TX fps snapshot for this node."""
        now = time.time()
        cutoff = now - window
        with self._lock:
            while self._tx_timestamps and self._tx_timestamps[0] < cutoff:
                self._tx_timestamps.popleft()
            fps = len(self._tx_timestamps) / window
        return {"fps_now": round(fps, 2), "fps_peak": round(self._tx_peak_fps, 2),
                "total_sent": self.sent, "window_s": window}

    def _do_send(self, spec, data):
        with self._lock:
            if self.status != "running" or self._sock is None:
                return
            try:
                # CAN FD is needed once the payload exceeds the classic 8-byte limit; brs is opt-in for
                # smaller frames that still want the faster FD data phase. ESI announces this node's own
                # error state (ISO 11898-1), not injected - it reflects errors.state at the moment of send.
                if len(data) > 8 or spec["brs"] or self.canfd:
                    frame = can_io.encode_fd(spec["id"], data, brs=spec["brs"] or self.canfd, esi=self.errors.state == PASSIVE)
                else:
                    frame = can_io.encode(spec["id"], data)
                self._sock.send(frame)
                self.sent += 1
                self.errors.tx_ok()
                now = time.time()
                self._tx_timestamps.append(now)
                window = 5.0
                cutoff = now - window
                while self._tx_timestamps and self._tx_timestamps[0] < cutoff:
                    self._tx_timestamps.popleft()
                fps = len(self._tx_timestamps) / window
                if fps > self._tx_peak_fps:
                    self._tx_peak_fps = fps
            except OSError:
                pass


class NodeRegistry:
    def __init__(self, channel, resolver=None):
        self.channel = channel
        self.resolver = resolver
        self.nodes = {}
        self.eut_id = None

    def create(self, name, tx_messages=None, role="ECU", channel=None, rx_messages=None,
               node_id=None, auto_start=False, canfd=False):
        node = Node(name, channel or self.channel, tx_messages, rx_messages=rx_messages,
                    role=role, resolver=self.resolver, node_id=node_id, auto_start=auto_start,
                    canfd=canfd)
        self.nodes[node.id] = node
        if role == "EUT":
            self.set_eut(node.id)
        return node

    def clone(self, node_id, name=None):
        """Create a stopped copy of a node with a new ID.

        The clone inherits tx_messages specs and role from the original.
        Returns the new node, or None if node_id is not found.
        """
        src = self.nodes.get(node_id)
        if src is None:
            return None
        raw_specs = []
        for s in src._specs:
            if "message" in s:
                raw_specs.append({"message": s["message"].name,
                                   "signals": dict(src._values.get(s["index"], {})),
                                   "period_ms": s["period_ms"]})
            else:
                raw_specs.append({"id": s["id"], "data": s["raw"].hex(),
                                   "period_ms": s["period_ms"]})
        clone_name = (name or "").strip() or f"{src.name}_copy"
        return self.create(clone_name, raw_specs, role=src.role, channel=src.channel,
                           canfd=src.canfd)

    def set_eut(self, node_id):
        if node_id not in self.nodes:
            raise KeyError(node_id)
        for n in self.nodes.values():
            n.role = "EUT" if n.id == node_id else ("ECU" if n.role == "EUT" else n.role)
        self.eut_id = node_id
        return self.nodes[node_id]

    def get(self, node_id):
        return self.nodes.get(node_id)

    def delete(self, node_id):
        node = self.nodes.pop(node_id, None)
        if node:
            node.stop()
            if self.eut_id == node_id:
                self.eut_id = None
        return node is not None

    def start_all(self):
        for n in self.nodes.values():
            n.start()

    def stop_all(self):
        for n in self.nodes.values():
            n.stop()

    def start_group(self, names):
        """Start nodes whose .name is in `names`. Returns per-node results list."""
        import concurrent.futures
        by_name = {n.name: n for n in self.nodes.values()}
        results = []

        def _start_one(name):
            node = by_name.get(name)
            if node is None:
                return {"name": name, "ok": False, "error": "not found"}
            try:
                node.start()
                return {"name": name, "ok": True, "error": None}
            except Exception as e:
                return {"name": name, "ok": False, "error": str(e)}

        with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(names), 16)) as ex:
            futures = {ex.submit(_start_one, n): n for n in names}
            for f in concurrent.futures.as_completed(futures):
                results.append(f.result())
        return results

    def stop_group(self, names):
        """Stop nodes whose .name is in `names`. Returns per-node results list."""
        import concurrent.futures
        by_name = {n.name: n for n in self.nodes.values()}
        results = []

        def _stop_one(name):
            node = by_name.get(name)
            if node is None:
                return {"name": name, "ok": False, "error": "not found"}
            try:
                node.stop()
                return {"name": name, "ok": True, "error": None}
            except Exception as e:
                return {"name": name, "ok": False, "error": str(e)}

        with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(names), 16)) as ex:
            futures = {ex.submit(_stop_one, n): n for n in names}
            for f in concurrent.futures.as_completed(futures):
                results.append(f.result())
        return results
