"""Plugin API: registry semantics, both discovery mechanisms, and each wired extension point changing real
platform behaviour (a file import over REST, a report written in a plugin format, a test script calling a
plugin function in its own process)."""
import copy
import importlib.metadata
import io
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from opensdv import plugins
from opensdv.config import RUNTIME_DIR
from opensdv.protocols import security
from opensdv.testing import reports

FIXTURES = Path(__file__).parent / "plugin_fixtures"
ROOT = Path(__file__).resolve().parents[2]
SIGNAL_CSV = (b"message_id,message_name,signal_name,start_bit,bit_length,factor,offset,unit\n"
              b"256,EngineData,rpm,0,16,0.25,0,rpm\n"
              b"256,EngineData,coolant,16,8,1,-40,degC\n"
              b"512,Brake,pressure,0,12,0.1,0,bar\n")


@pytest.fixture
def clean_registry():
    """Restore the process-wide registry after each test so plugins do not leak between tests."""
    saved = copy.deepcopy(plugins.REGISTRY._points)
    errors = list(plugins.load_errors)
    yield
    plugins.REGISTRY._points = saved
    plugins.load_errors[:] = errors


@pytest.fixture
def plugin_dir(tmp_path):
    d = tmp_path / "plugins"
    d.mkdir()
    shutil.copy(FIXTURES / "example_plugin.py", d / "example_plugin.py")
    return d


def test_registry_keeps_one_namespace_per_extension_point(clean_registry):
    reg = plugins.PluginRegistry()
    reg.register("import_format", "x", "a")
    reg.register("report_renderer", "x", "b")
    assert reg.get("import_format", "x") == "a"
    assert reg.get("report_renderer", "x") == "b"
    assert reg.list("import_format") == ["x"]
    assert reg.points() == ["import_format", "report_renderer"]
    with pytest.raises(KeyError, match="no 'missing' registered for 'import_format'"):
        reg.get("import_format", "missing")
    with pytest.raises(ValueError):
        reg.register("", "x", "c")


def test_security_registry_keeps_its_public_api(clean_registry):
    assert security.get()(0x1234) == 0x1234 ^ 0x5A3C          # the default demo algorithm
    assert "xor-demo" in security.names()
    security.register("test-algo", lambda seed: seed + 1)
    assert security.get("test-algo")(41) == 42
    assert plugins.REGISTRY.get("security_algorithm", "test-algo")(1) == 2   # same storage underneath
    with pytest.raises(TypeError):
        security.register("bad", 123)
    with pytest.raises(KeyError):
        security.get("nope")


def test_directory_discovery_loads_plugin_files_and_records_broken_ones(clean_registry, plugin_dir):
    (plugin_dir / "broken.py").write_text("raise RuntimeError('boom')\n")
    loaded = plugins.discover_directory(plugin_dir)
    assert loaded == ["example_plugin.py"]
    assert plugins.list_names("import_format") == ["signal-csv"]
    assert any("boom" in err for _, err in plugins.load_errors)


def test_directory_discovery_is_a_noop_without_a_plugins_folder(clean_registry, tmp_path):
    assert plugins.discover_directory(tmp_path / "absent") == []


def test_entry_point_discovery_runs_the_registering_target(clean_registry, monkeypatch):
    class FakeEntryPoint:
        name = "demo-package"

        def load(self):
            return lambda: plugins.register("testkit_function", "from_package", lambda: "pkg")

    monkeypatch.setattr(importlib.metadata, "entry_points",
                        lambda group=None: [FakeEntryPoint()] if group == "opensdv.plugins" else [])
    assert plugins.discover_entry_points() == ["demo-package"]
    assert plugins.get("testkit_function", "from_package")() == "pkg"


def test_import_format_plugin_imports_a_file_through_rest(clean_registry, plugin_dir):
    plugins.discover_directory(plugin_dir)
    from opensdv.web.app import create_app
    client = create_app().test_client()

    names = client.get("/api/v1/plugins").get_json()["extension_points"]
    assert names["import_format"] == ["signal-csv"]

    resp = client.post("/api/v1/import/signal-csv",
                       data={"file": (io.BytesIO(SIGNAL_CSV), "engine.csv")}, content_type="multipart/form-data")
    assert resp.status_code == 201, resp.get_json()
    rec = resp.get_json()
    assert rec["format"] == "signal-csv" and rec["message_count"] == 2 and rec["signal_count"] == 3

    msgs = client.get(f"/api/v1/dbc/{rec['id']}/messages").get_json()["messages"]
    by_name = {m["name"]: m for m in msgs}
    assert sorted(s["name"] for s in by_name["EngineData"]["signals"]) == ["coolant", "rpm"]

    missing = client.post("/api/v1/import/nope", data={"file": (io.BytesIO(b"x"), "a.csv")},
                          content_type="multipart/form-data")
    assert missing.status_code == 404 and missing.get_json()["available"] == ["signal-csv"]


def test_report_renderer_plugin_writes_a_markdown_report(clean_registry, plugin_dir):
    plugins.discover_directory(plugin_dir)
    run_id = reports.new_id()
    report = {"run_id": run_id, "name": "Bench", "started": 1_700_000_000.0, "duration_s": 2.0, "verdict": "pass",
              "steps": [{"name": "start CAN nodes", "status": "pass", "detail": "a | b", "duration_s": 0.1}],
              "tests": [{"script": "rpm.py", "status": "pass", "output": ""}], "faults": []}
    bundle = reports.write(run_id, report, "", [], frames=[])
    md = reports.load(run_id, "report.md")
    assert md is not None
    text = md.read_text()
    assert text.startswith(f"# V&V run {run_id}: PASS")
    assert "| start CAN nodes | pass | a / b |" in text
    assert "- `rpm.py`: pass" in text
    assert "report.md" in __import__("zipfile").ZipFile(bundle).namelist()
    assert reports.load(run_id, "report.html") is not None   # built-in outputs still written


def test_failing_report_renderer_leaves_an_error_file_not_a_lost_run(clean_registry):
    plugins.register("report_renderer", "broken-fmt", lambda report: 1 / 0)
    run_id = reports.new_id()
    report = {"run_id": run_id, "name": "x", "started": 1.0, "duration_s": 0.0, "verdict": "fail",
              "steps": [], "tests": [], "faults": []}
    reports.write(run_id, report, "", [], frames=[])
    assert reports.load(run_id, "report.broken-fmt.error.txt") is not None
    assert reports.load(run_id, "report.json") is not None


# ---------------------------------------------------------------------------
# Round 19 C: plugin API versioning contract
# ---------------------------------------------------------------------------

def test_api_version_decorator_sets_attribute():
    """@api_version(1) stores _plugin_api_min_version on the callable."""
    from opensdv import plugins as _plugins

    @_plugins.api_version(1)
    def my_fn(text):
        return text

    assert my_fn._plugin_api_min_version == 1
    assert my_fn._plugin_api_max_version is None


def test_register_accepts_compatible_api_version(clean_registry):
    """register() accepts a callable whose min_version <= PLUGIN_API_VERSION."""
    from opensdv import plugins as _plugins

    @_plugins.api_version(1)
    def fmt(text):
        return text

    _plugins.register("import_format", "compat-fmt", fmt)
    assert _plugins.REGISTRY.has("import_format", "compat-fmt")


def test_register_rejects_future_min_version(clean_registry):
    """register() raises PluginVersionError when min_version > PLUGIN_API_VERSION."""
    from opensdv import plugins as _plugins
    import pytest as _pytest

    @_plugins.api_version(999)
    def future_fn(text):
        return text

    with _pytest.raises(_plugins.PluginVersionError, match="requires platform API version >= 999"):
        _plugins.register("import_format", "future-fmt", future_fn)


def test_register_rejects_max_version_below_current(clean_registry):
    """register() raises PluginVersionError when max_version < PLUGIN_API_VERSION."""
    from opensdv import plugins as _plugins
    import pytest as _pytest

    @_plugins.api_version(1, max_version=0)
    def old_fn(text):
        return text

    with _pytest.raises(_plugins.PluginVersionError, match="requires platform API version <= 0"):
        _plugins.register("import_format", "old-fmt", old_fn)


def test_discover_directory_records_version_mismatch_in_load_errors(tmp_path, clean_registry):
    """A plugin file whose function declares an incompatible version gets a load_errors entry."""
    from opensdv import plugins as _plugins

    plugin_file = tmp_path / "bad_version.py"
    plugin_file.write_text(
        "import opensdv.plugins as p\n"
        "@p.api_version(999)\n"
        "def fn(text): return text\n"
        "p.register('import_format', 'bad-ver', fn)\n")

    original_errors = list(_plugins.load_errors)
    _plugins.load_errors.clear()
    try:
        _plugins.discover_directory(tmp_path)
        assert any("PluginVersionError" in msg for _, msg in _plugins.load_errors)
    finally:
        _plugins.load_errors.clear()
        _plugins.load_errors.extend(original_errors)


def test_testkit_function_is_callable_from_a_real_test_script(clean_registry, plugin_dir, tmp_path):
    """The script runs in its own process, as a platform test script does, and imports the plugin function
    from opensdv.testkit. The plugin is found by the same directory discovery the platform uses."""
    runtime = tmp_path / "runtime"
    (runtime / "plugins").mkdir(parents=True)
    shutil.copy(plugin_dir / "example_plugin.py", runtime / "plugins" / "example_plugin.py")
    script = tmp_path / "speed_check.py"
    script.write_text(
        "from opensdv.testkit import expect, rpm_to_kmh\n"
        "speed = rpm_to_kmh(1000, gear_ratio=4.0, tyre_m=2.0)\n"
        "expect(abs(speed - 30.0) < 1e-9, f'speed {speed}')\n"
        "print('speed ok', speed)\n")
    env = {"PATH": "/usr/bin:/bin", "OPENSDV_RUNTIME": str(runtime), "PYTHONPATH": str(ROOT)}
    result = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "speed ok 30.0" in result.stdout
