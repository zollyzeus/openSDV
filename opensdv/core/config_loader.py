"""Load initial platform state from a YAML config file (OPENSDV_CONFIG env var).

Config schema (all sections are optional):

  dbcs:
    - path: /path/to/file.dbc        # or inline base64
      name: Engine                    # optional display name

  nodes:
    - name: SpeedSensor
      role: ECU                       # ECU | tester
      channel: vcan0
      canfd: false
      auto_start: true
      tx_messages:
        - id: "0x300"
          data: "0102030405060708"
          period_ms: 100
      rx_messages: []
      script: |
        def on_rx(can_id, data, ctx): ...

  alerts:
    - signal: RPM
      min: 500
      max: 8000
      stale_s: 5
      enabled: true

  webhooks:
    - url: https://hooks.example.com/opensdv
      events: [alert, job]
      secret: ""

  force_rules:
    - signal: EngineTemp
      value: 95.0

Also provides dump_config() to serialise the current runtime state to a YAML string.
"""
import os

import yaml


def load_file(path):
    with open(path) as f:
        return yaml.safe_load(f) or {}


def apply(cfg, runtime):
    """Apply a config dict to the live runtime (idempotent per section)."""
    _apply_dbcs(cfg.get("dbcs") or [], runtime)
    _apply_nodes(cfg.get("nodes") or [], runtime)
    _apply_alerts(cfg.get("alerts") or [], runtime)
    _apply_webhooks(cfg.get("webhooks") or [], runtime)
    _apply_force(cfg.get("force_rules") or [], runtime)


_DISCOVERY_NAMES = ("opensdv.toml", "opensdv.yaml", "opensdv.yml")


def _load_toml(path):
    """Parse a TOML config file — uses stdlib tomllib (3.11+) or tomli fallback."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]
    with open(path, "rb") as f:
        return tomllib.load(f)


def load_file(path):
    if str(path).endswith(".toml"):
        return _load_toml(path) or {}
    with open(path) as f:
        return yaml.safe_load(f) or {}


def discover_config_file(start_dir=None):
    """Return the first opensdv.toml / opensdv.yaml / opensdv.yml found in start_dir (CWD if None)."""
    import pathlib
    base = pathlib.Path(start_dir or os.getcwd())
    for name in _DISCOVERY_NAMES:
        candidate = base / name
        if candidate.is_file():
            return str(candidate)
    return None


def load_from_env(runtime):
    """Read OPENSDV_CONFIG or auto-discover opensdv.toml/yaml in CWD; apply. No-op if none found."""
    path = os.environ.get("OPENSDV_CONFIG", "").strip()
    if not path:
        path = discover_config_file() or ""
    if not path:
        return
    cfg = load_file(path)
    apply(cfg, runtime)


# ── serialise current state ───────────────────────────────────────────────────

def dump_config(runtime):
    """Return current runtime state as a YAML string suitable for OPENSDV_CONFIG."""
    doc = {
        "nodes": _dump_nodes(runtime),
        "alerts": _dump_alerts(runtime),
        "webhooks": _dump_webhooks(runtime),
    }
    return yaml.dump(doc, sort_keys=False, allow_unicode=True)


# ── apply helpers ─────────────────────────────────────────────────────────────

def _apply_dbcs(items, runtime):
    import base64, tempfile, pathlib
    for item in items:
        path = item.get("path")
        data_b64 = item.get("data")
        if data_b64:
            tmp = tempfile.NamedTemporaryFile(suffix=".dbc", delete=False)
            tmp.write(base64.b64decode(data_b64))
            tmp.close()
            path = tmp.name
        if path:
            try:
                runtime.dbcs.load(path)
            except Exception as e:
                import warnings
                warnings.warn(f"config: failed to load DBC {path!r}: {e}")


def _apply_nodes(items, runtime):
    for spec in items:
        try:
            node = runtime.registry.create(
                spec.get("name", "node"),
                tx_messages=spec.get("tx_messages"),
                role=spec.get("role", "ECU"),
                channel=spec.get("channel"),
                rx_messages=spec.get("rx_messages"),
                auto_start=bool(spec.get("auto_start", False)),
                canfd=bool(spec.get("canfd", False)),
            )
            script = spec.get("script")
            if script:
                node.set_script(script)
        except Exception as e:
            import warnings
            warnings.warn(f"config: failed to create node {spec.get('name')!r}: {e}")


def _apply_alerts(items, runtime):
    for spec in items:
        try:
            runtime.alerts.add(spec)
        except Exception as e:
            import warnings
            warnings.warn(f"config: failed to add alert for {spec.get('signal')!r}: {e}")


def _apply_webhooks(items, runtime):
    for spec in items:
        try:
            runtime.webhooks.add(spec)
        except Exception as e:
            import warnings
            warnings.warn(f"config: failed to add webhook {spec.get('url')!r}: {e}")


def _apply_force(items, runtime):
    for spec in items:
        try:
            runtime.force_registry.set(spec["signal"], spec["value"])
        except Exception as e:
            import warnings
            warnings.warn(f"config: failed to set force for {spec.get('signal')!r}: {e}")


# ── dump helpers ──────────────────────────────────────────────────────────────

def _dump_nodes(runtime):
    result = []
    for node in runtime.registry.nodes.values():
        d = node.to_dict()
        spec = {
            "name": d["name"],
            "role": d["role"],
            "channel": d["channel"],
            "auto_start": d.get("auto_start", False),
        }
        if d.get("canfd"):
            spec["canfd"] = True
        if d.get("tx_messages"):
            spec["tx_messages"] = d["tx_messages"]
        if d.get("rx_messages"):
            spec["rx_messages"] = d["rx_messages"]
        if d.get("script"):
            spec["script"] = d["script"]
        result.append(spec)
    return result


def _dump_alerts(runtime):
    return [
        {k: v for k, v in rule.items() if k != "id"}
        for rule in runtime.alerts.list_rules()
    ]


def _dump_webhooks(runtime):
    return [
        {"url": h["url"], "events": h["events"]}
        for h in runtime.webhooks.list_all()
    ]
