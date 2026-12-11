# Plugin API

openSDV can be extended without changing its source. A plugin registers an implementation under one of
three documented **extension points**. The platform then uses that implementation in its normal
behaviour: a REST import, a report, or a test script. This document covers how plugins are discovered,
what each extension point expects, and a complete example.

## The registry

`opensdv/plugins.py` holds a process-wide `PluginRegistry`. It has one namespace per extension point:

```python
from opensdv.plugins import register, get, list_names

register("import_format", "signal-csv", parse_fn)   # extension point, name, implementation
get("import_format", "signal-csv")                  # -> parse_fn (KeyError lists what is registered)
list_names("import_format")                         # -> ["signal-csv"]
```

Registering a name that already exists replaces it. This lets a plugin file be re-executed safely.
`GET /api/v1/plugins` lists every extension point, its registered names, and any plugin that failed to load.

The UDS security algorithms (`opensdv/protocols/security.py`, `security.register(name, key_fn)`) use the
same registry under the extension point `security_algorithm`. Their public API is unchanged.

## Discovery: two mechanisms

The platform runs both at startup, inside `create_app()`. Both are idempotent.

### 1. Drop-in files: `RUNTIME_DIR/plugins/*.py`

Every `*.py` file in `RUNTIME_DIR/plugins/` is executed in name order. `RUNTIME_DIR` is
`~/.local/share/opensdv`, or `$OPENSDV_RUNTIME` if set. Calls to `register(...)` at module level are picked up.
A plugin that raises on import is recorded in `load_errors` and the others still load.

**Use this when:** you have one site-specific file, such as a vendor's seed-to-key algorithm or a
company's CSV format. You want to copy it in, restart, and be done. Nothing is installed and nothing
needs packaging.

### 2. Installed packages: the `opensdv.plugins` entry-point group

A pip-installable package declares an entry point in the `opensdv.plugins` group. The platform loads it
at startup, using `importlib.metadata`:

```toml
# pyproject.toml of the plugin package
[project.entry-points."opensdv.plugins"]
acme-plugins = "acme_opensdv.plugin"
```

The target module runs its `register(...)` calls on import. If the target is a callable, it is called
with no arguments.

**Use this when:** you want to distribute a plugin to other installations, version it, depend on other
packages, or ship several extensions together. Install it with `pip install acme-opensdv` and restart.

## Extension points

### `import_format`: a new file format for the DBC store

- **Contract:** `parse(text: str) -> str`. Return **DBC text**. Raise an exception on bad input.
- **Platform behaviour:** `POST /api/v1/import/<name>` (multipart field `file`). The plugin converts the
  file to DBC, and the result is stored exactly like an uploaded `.dbc`. Signals, trace decoding and
  CAN nodes all work on it unchanged. Returns `201` with the stored database record, or `400` with the
  plugin's error. An unknown name returns `404` with the available names.
- **Why DBC text:** it reuses the existing store and decoder, so a plugin needs no knowledge of them.

### `report_renderer`: a new run-report output format

- **Contract:** `render(report: dict) -> (suffix, text)`. `report` is the same dict used for
  `report.json`. `suffix` is alphanumeric, for example `"md"`.
- **Platform behaviour:** every run writes `report.<suffix>` next to `report.html` and `report.pdf`, and
  includes it in `bundle.zip`. A renderer that raises does not lose the run. Its failure is written to
  `report.<name>.error.txt` instead.

### `testkit_function`: a helper callable from test scripts

- **Contract:** any callable.
- **Platform behaviour:** test scripts import it from `opensdv.testkit`, exactly like the built-in helpers:
  `from opensdv.testkit import rpm_to_kmh`. Test scripts run in their own process, so the first lookup
  there runs the same discovery the platform runs at startup.
- **Why this point:** test scripts already import `opensdv.testkit`, so a plugin helper needs no
  change to the script runner.

## Walkthrough: a complete plugin

Save this as `RUNTIME_DIR/plugins/example_plugin.py`. Restart the platform. The tests use a fuller copy with
the same three extension points, at `opensdv/tests/plugin_fixtures/example_plugin.py`.

```python
from opensdv.plugins import register


def parse_signal_csv(text):
    """import_format "signal-csv". Header: message_id,message_name,signal_name,start_bit,bit_length,factor,offset,unit"""
    messages = {}
    for line in text.splitlines()[1:]:
        if not line.strip():
            continue
        mid, mname, sname, start, length, factor, offset, unit = [c.strip() for c in line.split(",")]
        messages.setdefault((int(mid), mname), []).append(
            f' SG_ {sname} : {start}|{length}@1+ ({factor},{offset}) [0|0] "{unit}" Vector__XXX')
    out = ['VERSION ""', "", "BU_: Vector__XXX", ""]
    for (mid, mname), sigs in messages.items():
        out.append(f"BO_ {mid} {mname}: 8 Vector__XXX")
        out += sigs
        out.append("")
    return "\n".join(out)


def render_markdown(report):
    """report_renderer "markdown": returns (suffix, text)."""
    lines = [f"# V&V run {report['run_id']}: {report['verdict'].upper()}", "",
             "| Step | Status | Detail |", "| --- | --- | --- |"]
    lines += [f"| {s['name']} | {s['status']} | {(s.get('detail') or '').replace('|', '/')} |"
              for s in report["steps"]]
    return "md", "\n".join(lines) + "\n"


def rpm_to_kmh(rpm, gear_ratio=1.0, tyre_m=2.0):
    """testkit_function: vehicle speed from engine speed."""
    return rpm / gear_ratio * tyre_m * 0.06


register("import_format", "signal-csv", parse_signal_csv)
register("report_renderer", "markdown", render_markdown)
register("testkit_function", "rpm_to_kmh", rpm_to_kmh)
```

Then, from a shell:

```bash
# 1. The import_format plugin: upload a signal list, get back a stored DBC database
curl -F file=@engine.csv http://127.0.0.1:9000/api/v1/import/signal-csv

# 2. The report_renderer plugin: every run now also produces report.md (in bundle.zip)

# 3. The testkit_function plugin, from a test script
#    from opensdv.testkit import expect, rpm_to_kmh
#    expect(rpm_to_kmh(1000, gear_ratio=4.0, tyre_m=2.0) == 30.0)
```

## Caveats

- Plugins run with the platform's full privileges. Install only code you trust, as with any Python package.
- The registry is in memory. A plugin is loaded at startup, so a change needs a restart.
- Discovery runs once per process. In the web server, a plugin that fails is listed in
  `GET /api/v1/plugins` under `load_errors`, and the rest still load.
- `import_format` plugins must return DBC. Formats that need the platform's other parsers, such as ARXML,
  FIBEX, LDF or ODX, keep their dedicated endpoints.
- Extension points are fixed by the platform. A plugin cannot add a new extension point, and the set above
  is what is wired and tested.
