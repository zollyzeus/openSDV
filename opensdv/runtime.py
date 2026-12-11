"""Process-wide service instances: bus channels, nodes, trace, signals, logs, scripts and system variables."""
from opensdv.core.alerts import AlertStore
from opensdv.core.annotations import AnnotationStore
from opensdv.core.audit import AuditLog
from opensdv.core.derived_signals import DerivedSignalStore
from opensdv.core.edge_detector import EdgeDetectorStore
from opensdv.core.a2l_store import A2LStore
from opensdv.core.dtc_tracker import DtcTracker
from opensdv.core.gateway import GatewayStore
from opensdv.core.odx_store import OdxStore
from opensdv.core.routing import RoutingStore
from opensdv.core.rtsched import rt as rt_scheduler
from opensdv.core.signal_groups import SignalGroupStore
from opensdv.core.presets import PresetStore
from opensdv.core.recording import SignalRecorder
from opensdv.core.recording_sessions import RecordingSessionStore
from opensdv.core.signal_replay import SignalReplay
from opensdv.core.traffic_profiles import TrafficProfileStore
from opensdv.core.webhooks import WebhookStore
from opensdv.core.channels import ChannelRegistry
from opensdv.core.dbc_store import DbcStore
from opensdv.core.logs import EventLog
from opensdv.core.nodes import NodeRegistry
from opensdv.core.force import ForceRegistry
from opensdv.core.replay import ReplayRegistry
from opensdv.core.stimulus import StimulusRegistry
from opensdv.core.stats import ChannelStats
from opensdv.core.signals import SignalStore
from opensdv.core.trace import Trace
from opensdv.core import j1939 as _j1939
from opensdv.protocols.schedules import classify
from opensdv.scripting.manager import EventScriptManager
from opensdv.scripting.sysvars import SysVars
from opensdv.testing.jobs import JobQueue
from opensdv.testing.scripts import ScriptStore

DEFAULT_CHANNEL = "vcan0"

dbcs = DbcStore()
signals = SignalStore()
alerts = AlertStore()
annotations = AnnotationStore()
derived = DerivedSignalStore()
signal_groups = SignalGroupStore()
presets = PresetStore()
recording = SignalRecorder()
recording_sessions = RecordingSessionStore()
edge_detector = EdgeDetectorStore()
gateway_store = GatewayStore()
a2l_store = A2LStore()
odx_store = OdxStore()
dtc_tracker = DtcTracker()
routing_store = RoutingStore()
signal_replay = SignalReplay()
traffic_profiles = TrafficProfileStore()
webhooks = WebhookStore()
log = EventLog()
audit = AuditLog()
channel_stats = {}  # channel name -> ChannelStats
_stats_emit_times = {}  # channel -> last emit timestamp
_STATS_PUSH_INTERVAL = 5.0  # seconds between channel_stats pushes per channel


def _count(entry):
    import time as _time
    ch = entry["channel"]
    channel_stats.setdefault(ch, ChannelStats()).on_frame(entry)
    now = _time.time()
    if now - _stats_emit_times.get(ch, 0) >= _STATS_PUSH_INTERVAL:
        _stats_emit_times[ch] = now
        from opensdv.core import events as _ev
        _ev.emit("channel_stats", {"channel": ch, **channel_stats[ch].snapshot()})


arxml_signal_maps = {}  # can_id (int) -> list[ArxmlSignal]; populated when ARXML is loaded


def _arxml_decode(entry):
    sigs = arxml_signal_maps.get(entry["id"])
    if not sigs or entry.get("signals"):  # skip if DBC already decoded it
        return
    from opensdv.core.dbc import extract_raw, Signal as DbcSignal
    data = bytes.fromhex(entry["data"])
    decoded = {}
    for s in sigs:
        _dbc_sig = DbcSignal(name=s.name, start=s.start_bit, length=s.length,
                              big_endian=s.big_endian, signed=False,
                              factor=s.factor, offset=s.offset,
                              minimum=0.0, maximum=0.0, unit=s.unit)
        try:
            decoded[s.name] = extract_raw(data, _dbc_sig) * s.factor + s.offset
        except (IndexError, ValueError):
            pass
    if decoded:
        entry["signals"] = decoded


def _j1939_decode(entry):
    can_id = entry["id"]
    if not _j1939.is_29bit(can_id):
        return
    fields = _j1939.parse_29bit_id(can_id)
    spns = _j1939.decode_pgn(fields["pgn"], bytes.fromhex(entry["data"]))
    entry["j1939"] = {**fields, "pgn_hex": f"0x{fields['pgn']:04X}",
                      "pgn_name": (_j1939.PGN_TABLE.get(fields["pgn"]) or {}).get("name", ""),
                      "spns": spns}


colour_rules = []  # [{"expr": "...", "colour": "#rrggbb"}], shared by the trace views
def _push_signals(entry):
    names = entry.get("signals")
    if not names:
        return
    partial = signals.partial_snapshot(names)
    if partial:
        from opensdv.core import events
        events.emit("signal_update", {"signals": partial})


def _alert_check(entry):
    for name, val in entry.get("signals", {}).items():
        alerts.check(name, val, entry["time"])


def _edge_check(entry):
    for name, val in entry.get("signals", {}).items():
        edge_detector.on_signal(name, val)


def _record(entry):
    recording.record_entry(entry)


def _derived_eval(entry):
    if not entry.get("signals"):
        return
    snap = signals.snapshot()
    derived_vals = derived.evaluate(snap)
    if not derived_vals:
        return
    now = entry["time"]
    with signals._lock:
        for name, val in derived_vals.items():
            signals.latest[name] = {"value": val, "unit": "", "message": "derived", "time": now}
            s = signals._stats.get(name)
            if s is None:
                signals._stats[name] = {"min": val, "max": val, "sum": val, "count": 1}
            else:
                if val < s["min"]: s["min"] = val
                if val > s["max"]: s["max"] = val
                s["sum"] += val
                s["count"] += 1
    from opensdv.core import events as _ev
    _ev.emit("signal_update", {"signals": {
        k: {"value": v, "unit": "", "message": "derived", "time": now}
        for k, v in derived_vals.items()}})


channels = ChannelRegistry(listeners=[
    lambda entry: entry.setdefault("protocol", classify(entry["id"])),
    lambda entry: signals.on_frame(entry, dbcs.message_maps()),
    _arxml_decode,
    _j1939_decode,
    _push_signals,
    _alert_check,
    _edge_check,
    _record,
    _derived_eval,
    _count,
])
# The platform starts even when the default bus is missing (for example after a reboot, if the virtual
# interface was not recreated). The problem is reported by /health and /api/v1/channels instead.
startup_problems = []
try:
    channels.add(DEFAULT_CHANNEL)
except ValueError as e:
    startup_problems.append(str(e))
trace = channels.channels.get(DEFAULT_CHANNEL) or Trace(DEFAULT_CHANNEL)  # detached until the interface exists
registry = NodeRegistry(DEFAULT_CHANNEL, resolver=dbcs.find_message)
scripts = ScriptStore()
sysvars = SysVars()
script_runs = EventScriptManager(log, platform_url="http://127.0.0.1:9000")
jobs = JobQueue()  # background runs (pipeline, later test units): status, progress, cancel
replays = ReplayRegistry()
stimuli = StimulusRegistry()
force_registry = ForceRegistry()

from opensdv.core import events as _events  # noqa: E402
_events.subscribe("alert", webhooks.on_event)
_events.subscribe("job", webhooks.on_event)
