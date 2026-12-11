"""Plugin registry and discovery: the platform's extension API.

A plugin registers an implementation under an *extension point* (a named namespace) and a *name*:

    from opensdv.plugins import register
    register("import_format", "signal-csv", parse_signal_csv)

Extension points wired into the platform:

- ``import_format``    callable(text) -> DBC text. Served by ``POST /api/v1/import/<name>``.
- ``report_renderer``  callable(report: dict) -> (suffix, text). Each run writes ``report.<suffix>``.
- ``report_template``  str (Jinja2 source). Named template for ``GET /api/v1/reports/<id>/render?template=<name>``.
- ``testkit_function`` any callable. Importable from test scripts: ``from opensdv.testkit import <name>``.
- ``security_algorithm`` callable(seed) -> key. Used by ``protocols/security.py`` (UDS SecurityAccess).

Discovery, at platform startup (``load_all``):

- files: every ``*.py`` in ``RUNTIME_DIR/plugins`` is executed. Use this for a single drop-in file.
- packages: installed distributions advertising an entry point in the ``opensdv.plugins`` group are loaded.
  Use this to distribute a plugin as a pip-installable package.

See PLUGIN_API.md for the full contract and examples.

Version contract: use ``@opensdv.plugins.api_version(1)`` on a plugin callable to declare the minimum
platform API version it requires. ``register()`` will refuse it with an informative error if the running
platform's ``PLUGIN_API_VERSION`` is below that threshold, so operators see a clear message rather than a
silent breakage when updating the platform.
"""
import importlib.metadata
import importlib.util
import logging
import re
import threading
from pathlib import Path

from opensdv.config import RUNTIME_DIR

log = logging.getLogger("opensdv.plugins")
ENTRY_POINT_GROUP = "opensdv.plugins"
PLUGINS_DIR = RUNTIME_DIR / "plugins"
PLUGIN_API_VERSION = 1  # increment when the extension-point contract changes in a breaking way


def api_version(min_version, max_version=None):
    """Decorator: declare the platform API version a plugin callable requires.

    Usage::

        @opensdv.plugins.api_version(1)
        def my_plugin(text):
            ...
        register("import_format", "my-fmt", my_plugin)

    ``register()`` raises ``PluginVersionError`` if ``PLUGIN_API_VERSION < min_version``
    or (when given) ``PLUGIN_API_VERSION > max_version``.
    """
    def decorator(fn):
        fn._plugin_api_min_version = min_version
        fn._plugin_api_max_version = max_version
        return fn
    return decorator


class PluginVersionError(ValueError):
    pass


class PluginRegistry:
    """Named extension points, each holding its own namespace of implementations.

    Registering an existing name replaces it, so a plugin file that is re-executed does not fail."""

    def __init__(self):
        self._points = {}
        self._lock = threading.Lock()

    def register(self, extension_point, name, obj):
        if not extension_point or not name:
            raise ValueError("extension point and name are required")
        min_v = getattr(obj, "_plugin_api_min_version", None)
        max_v = getattr(obj, "_plugin_api_max_version", None)
        if min_v is not None and PLUGIN_API_VERSION < min_v:
            raise PluginVersionError(
                f"plugin {name!r} requires platform API version >= {min_v}; "
                f"running {PLUGIN_API_VERSION}")
        if max_v is not None and PLUGIN_API_VERSION > max_v:
            raise PluginVersionError(
                f"plugin {name!r} requires platform API version <= {max_v}; "
                f"running {PLUGIN_API_VERSION}")
        with self._lock:
            self._points.setdefault(extension_point, {})[name] = obj

    def get(self, extension_point, name):
        try:
            return self._points[extension_point][name]
        except KeyError:
            known = ", ".join(self.list(extension_point)) or "none"
            raise KeyError(f"no {name!r} registered for {extension_point!r} (registered: {known})") from None

    def has(self, extension_point, name):
        return name in self._points.get(extension_point, {})

    def unregister(self, extension_point, name):
        with self._lock:
            self._points.get(extension_point, {}).pop(name, None)

    def list(self, extension_point):
        return sorted(self._points.get(extension_point, {}))

    def points(self):
        return sorted(p for p, names in self._points.items() if names)


REGISTRY = PluginRegistry()
load_errors = []  # (source, message) for each plugin that failed to load; shown by GET /api/v1/plugins
_loaded = False


def register(extension_point, name, obj):
    """Module-level shortcut for the process-wide registry."""
    REGISTRY.register(extension_point, name, obj)


def get(extension_point, name):
    return REGISTRY.get(extension_point, name)


def list_names(extension_point):
    return REGISTRY.list(extension_point)


def discover_directory(path=None):
    """Execute every *.py file in `path` (default RUNTIME_DIR/plugins), sorted by name. Returns the file
    names loaded. A plugin that raises is recorded in `load_errors` and does not stop the others."""
    path = Path(path) if path is not None else PLUGINS_DIR
    if not path.is_dir():
        return []
    loaded = []
    for file in sorted(path.glob("*.py")):
        module_name = "opensdv_plugin_" + re.sub(r"\W", "_", file.stem)
        try:
            spec = importlib.util.spec_from_file_location(module_name, file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            loaded.append(file.name)
        except PluginVersionError as e:
            load_errors.append((str(file), f"PluginVersionError: {e}"))
            log.warning("plugin %s incompatible API version: %s", file, e)
        except Exception as e:  # a broken plugin must not stop the platform
            load_errors.append((str(file), f"{type(e).__name__}: {e}"))
            log.warning("plugin %s failed to load: %s", file, e)
    return loaded


def discover_entry_points(group=ENTRY_POINT_GROUP):
    """Load every entry point in `group`. The entry point's module runs its register() calls on import;
    if the target is a callable, it is called with no arguments."""
    loaded = []
    for ep in importlib.metadata.entry_points(group=group):
        try:
            target = ep.load()
            if callable(target) and not hasattr(target, "__path__"):
                target()
            loaded.append(ep.name)
        except Exception as e:
            load_errors.append((f"entry point {ep.name}", f"{type(e).__name__}: {e}"))
            log.warning("plugin entry point %s failed to load: %s", ep.name, e)
    return loaded


def load_all(directory=None, *, force=False):
    """Run both discovery mechanisms once per process (later calls are no-ops unless force=True)."""
    global _loaded
    if _loaded and not force:
        return {"files": [], "entry_points": []}
    _loaded = True
    return {"files": discover_directory(directory), "entry_points": discover_entry_points()}
