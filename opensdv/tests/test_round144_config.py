"""Round 144: Config file auto-discovery — opensdv.toml and opensdv.yaml at startup."""
import os
import textwrap
import pytest
from pathlib import Path


# ── 144.1 YAML discovery ──────────────────────────────────────────────────────

def test_discover_yaml_in_cwd(tmp_path):
    from opensdv.core.config_loader import discover_config_file
    (tmp_path / "opensdv.yaml").write_text("# test\n")
    found = discover_config_file(str(tmp_path))
    assert found is not None
    assert found.endswith("opensdv.yaml")


def test_discover_yml_extension(tmp_path):
    from opensdv.core.config_loader import discover_config_file
    (tmp_path / "opensdv.yml").write_text("# test\n")
    found = discover_config_file(str(tmp_path))
    assert found is not None
    assert "opensdv" in found


def test_discover_returns_none_when_absent(tmp_path):
    from opensdv.core.config_loader import discover_config_file
    assert discover_config_file(str(tmp_path)) is None


# ── 144.2 TOML discovery ──────────────────────────────────────────────────────

def test_discover_toml_in_cwd(tmp_path):
    from opensdv.core.config_loader import discover_config_file
    (tmp_path / "opensdv.toml").write_text("[metadata]\ntitle = 'test'\n")
    found = discover_config_file(str(tmp_path))
    assert found is not None
    assert found.endswith("opensdv.toml")


def test_load_toml_file(tmp_path):
    from opensdv.core.config_loader import load_file
    toml_file = tmp_path / "opensdv.toml"
    toml_file.write_text("[metadata]\ntitle = 'OpenSDV'\n")
    data = load_file(str(toml_file))
    assert isinstance(data, dict)
    assert data.get("metadata", {}).get("title") == "OpenSDV"


def test_load_yaml_file(tmp_path):
    from opensdv.core.config_loader import load_file
    yaml_file = tmp_path / "opensdv.yaml"
    yaml_file.write_text("metadata:\n  title: OpenSDV\n")
    data = load_file(str(yaml_file))
    assert data.get("metadata", {}).get("title") == "OpenSDV"


# ── 144.3 TOML takes priority over yaml ───────────────────────────────────────

def test_toml_takes_priority_over_yaml(tmp_path):
    from opensdv.core.config_loader import discover_config_file, _DISCOVERY_NAMES
    for name in _DISCOVERY_NAMES:
        (tmp_path / name).write_text("")
    found = discover_config_file(str(tmp_path))
    assert found is not None
    assert found.endswith(".toml"), \
        "opensdv.toml should take priority (listed first in _DISCOVERY_NAMES)"


# ── 144.4 OPENSDV_CONFIG env var still takes precedence ──────────────────────

def test_env_var_takes_precedence_over_discovery(tmp_path, monkeypatch):
    from opensdv.core.config_loader import load_from_env
    import opensdv.runtime as rt

    # auto-discovery file present
    (tmp_path / "opensdv.yaml").write_text("# auto\n")

    # explicit env var pointing to a different file
    explicit = tmp_path / "explicit.yaml"
    explicit.write_text("# explicit\nwebhooks: []\n")
    monkeypatch.setenv("OPENSDV_CONFIG", str(explicit))
    monkeypatch.chdir(str(tmp_path))

    # just confirm it doesn't raise (apply is a no-op with empty sections)
    load_from_env(rt)


# ── 144.5 empty / missing config graceful ─────────────────────────────────────

def test_load_from_env_no_config_is_noop(monkeypatch):
    from opensdv.core.config_loader import load_from_env
    import opensdv.runtime as rt
    monkeypatch.delenv("OPENSDV_CONFIG", raising=False)
    monkeypatch.chdir("/tmp")
    load_from_env(rt)  # must not raise


def test_load_empty_yaml(tmp_path):
    from opensdv.core.config_loader import load_file
    f = tmp_path / "empty.yaml"
    f.write_text("")
    assert load_file(str(f)) == {}
