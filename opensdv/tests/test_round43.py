"""Round 43: platform config file — YAML load/apply/dump via OPENSDV_CONFIG."""
import os
import textwrap

import pytest
import yaml

from opensdv.core.config_loader import apply, dump_config, load_file


# ── helpers ───────────────────────────────────────────────────────────────────

class _FakeAlerts:
    def __init__(self):
        self._rules = []
    def add(self, spec):
        self._rules.append(spec)
    def list_rules(self):
        return [{"id": f"a{i}", **r} for i, r in enumerate(self._rules)]


class _FakeWebhooks:
    def __init__(self):
        self._added = []
    def add(self, spec):
        self._added.append(spec)
    def list_all(self):
        return [{"url": s["url"], "events": s.get("events", ["*"]), "secret": ""} for s in self._added]


class _FakeRegistry:
    def __init__(self):
        self.nodes = {}
        self._created = []
    def create(self, name, **kwargs):
        node = _FakeNode(name, kwargs)
        self._created.append(node)
        self.nodes[name] = node
        return node


class _FakeNode:
    def __init__(self, name, kwargs):
        self._name = name
        self._kwargs = kwargs
        self._script = None
    def set_script(self, src):
        self._script = src
    def to_dict(self):
        return {"name": self._name, "role": self._kwargs.get("role", "ECU"),
                "channel": self._kwargs.get("channel", "vcan0"),
                "auto_start": self._kwargs.get("auto_start", False),
                "canfd": self._kwargs.get("canfd", False),
                "tx_messages": self._kwargs.get("tx_messages") or [],
                "rx_messages": self._kwargs.get("rx_messages") or [],
                "script": self._script}


class _FakeForce:
    def __init__(self):
        self._set = []
    def set(self, signal, value, **_):
        self._set.append((signal, value))


class _FakeRuntime:
    def __init__(self):
        self.alerts = _FakeAlerts()
        self.webhooks = _FakeWebhooks()
        self.registry = _FakeRegistry()
        self.force_registry = _FakeForce()
        self.dbcs = _FakeDbc()


class _FakeDbc:
    def __init__(self):
        self.loaded = []
    def load(self, path):
        self.loaded.append(path)


# ── 43.1 load_file ────────────────────────────────────────────────────────────

def test_load_file_parses_yaml(tmp_path):
    f = tmp_path / "cfg.yaml"
    f.write_text("nodes:\n  - name: N1\n    role: ECU\n")
    cfg = load_file(str(f))
    assert cfg["nodes"][0]["name"] == "N1"


def test_load_file_empty_returns_empty_dict(tmp_path):
    f = tmp_path / "empty.yaml"
    f.write_text("")
    cfg = load_file(str(f))
    assert cfg == {}


# ── 43.2 apply — nodes ────────────────────────────────────────────────────────

def test_apply_creates_nodes():
    rt = _FakeRuntime()
    apply({"nodes": [{"name": "SpeedSensor", "role": "ECU"}]}, rt)
    assert len(rt.registry._created) == 1
    assert rt.registry._created[0]._name == "SpeedSensor"


def test_apply_node_auto_start():
    rt = _FakeRuntime()
    apply({"nodes": [{"name": "N1", "auto_start": True}]}, rt)
    assert rt.registry._created[0]._kwargs["auto_start"] is True


def test_apply_node_with_script():
    rt = _FakeRuntime()
    src = "def on_rx(i, d, c): pass"
    apply({"nodes": [{"name": "N1", "script": src}]}, rt)
    assert rt.registry._created[0]._script == src


def test_apply_node_creation_error_is_warning(tmp_path):
    """A bad node spec warns but does not abort the rest of the config."""
    class _BrokenRegistry(_FakeRegistry):
        def create(self, name, **kwargs):
            raise ValueError("bad spec")

    rt = _FakeRuntime()
    rt.registry = _BrokenRegistry()
    import warnings
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        apply({"nodes": [{"name": "bad"}]}, rt)
    assert any("bad" in str(warning.message) for warning in w)


# ── 43.3 apply — alerts ───────────────────────────────────────────────────────

def test_apply_adds_alerts():
    rt = _FakeRuntime()
    apply({"alerts": [{"signal": "RPM", "min": 500, "max": 8000}]}, rt)
    assert len(rt.alerts._rules) == 1
    assert rt.alerts._rules[0]["signal"] == "RPM"


def test_apply_multiple_alerts():
    rt = _FakeRuntime()
    apply({"alerts": [{"signal": "A", "min": 0}, {"signal": "B", "max": 10}]}, rt)
    assert len(rt.alerts._rules) == 2


# ── 43.4 apply — webhooks ─────────────────────────────────────────────────────

def test_apply_adds_webhooks():
    rt = _FakeRuntime()
    apply({"webhooks": [{"url": "http://example.com/wh", "events": ["alert"]}]}, rt)
    assert rt.webhooks._added[0]["url"] == "http://example.com/wh"


# ── 43.5 apply — force_rules ──────────────────────────────────────────────────

def test_apply_sets_force_rules():
    rt = _FakeRuntime()
    apply({"force_rules": [{"signal": "EngineTemp", "value": 95.0}]}, rt)
    assert rt.force_registry._set == [("EngineTemp", 95.0)]


# ── 43.6 apply — empty sections are no-ops ────────────────────────────────────

def test_apply_empty_cfg_is_noop():
    rt = _FakeRuntime()
    apply({}, rt)
    assert rt.registry._created == []
    assert rt.alerts._rules == []


# ── 43.7 dump_config ─────────────────────────────────────────────────────────

def test_dump_config_contains_nodes():
    rt = _FakeRuntime()
    rt.registry.nodes["N1"] = _FakeNode("N1", {"role": "ECU", "channel": "vcan0"})
    out = yaml.safe_load(dump_config(rt))
    assert any(n["name"] == "N1" for n in out.get("nodes", []))


def test_dump_config_contains_alerts():
    rt = _FakeRuntime()
    rt.alerts._rules.append({"signal": "RPM", "min": 500, "max": 8000, "enabled": True})
    out = yaml.safe_load(dump_config(rt))
    assert out["alerts"][0]["signal"] == "RPM"
    assert "id" not in out["alerts"][0]  # id stripped from dump


def test_dump_config_contains_webhooks():
    rt = _FakeRuntime()
    rt.webhooks._added.append({"url": "http://x.com/", "events": ["alert"]})
    out = yaml.safe_load(dump_config(rt))
    assert out["webhooks"][0]["url"] == "http://x.com/"


def test_dump_config_is_valid_yaml():
    rt = _FakeRuntime()
    rt.registry.nodes["N1"] = _FakeNode("N1", {"role": "ECU", "channel": "vcan0"})
    out = dump_config(rt)
    parsed = yaml.safe_load(out)
    assert isinstance(parsed, dict)


# ── 43.8 load_from_env / CLI integration ─────────────────────────────────────

def test_load_from_env_no_op_when_unset(monkeypatch):
    monkeypatch.delenv("OPENSDV_CONFIG", raising=False)
    from opensdv.core.config_loader import load_from_env
    rt = _FakeRuntime()
    load_from_env(rt)  # must not raise
    assert rt.registry._created == []


def test_load_from_env_loads_file(tmp_path, monkeypatch):
    f = tmp_path / "cfg.yaml"
    f.write_text("alerts:\n  - signal: TEMP\n    max: 120\n")
    monkeypatch.setenv("OPENSDV_CONFIG", str(f))
    from opensdv.core.config_loader import load_from_env
    rt = _FakeRuntime()
    load_from_env(rt)
    assert rt.alerts._rules[0]["signal"] == "TEMP"


def test_dump_config_cli_flag(tmp_path, monkeypatch):
    """--dump-config exits after printing YAML."""
    from opensdv.main import main
    import opensdv.runtime as _rt
    _rt.registry.nodes.clear()
    _rt.alerts._rules.clear() if hasattr(_rt.alerts, '_rules') else None
    monkeypatch.delenv("OPENSDV_CONFIG", raising=False)
    import io, sys
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    rc = main(["serve", "--dump-config"])
    assert rc == 0
    out = buf.getvalue()
    parsed = yaml.safe_load(out)
    assert isinstance(parsed, dict)
