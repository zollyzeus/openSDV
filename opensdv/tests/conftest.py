"""Isolate platform state per test session: runtime data goes to a temp dir, not the user's home."""
import os
import tempfile

os.environ.setdefault("OPENSDV_RUNTIME", tempfile.mkdtemp(prefix="opensdv-test-"))


# REST auth (Phase 12.3): gated endpoints return 401 without a bearer token. Existing tests drive the API with
# Flask's test client and predate auth, so the client attaches an admin token unless a test passes its own
# Authorization header (an empty one suppresses the default, which the auth tests use to probe 401s).
from flask.testing import FlaskClient  # noqa: E402
from werkzeug.datastructures import Headers  # noqa: E402

from opensdv import auth as _auth  # noqa: E402

_TEST_ADMIN = "pytest-admin"
_TEST_ADMIN_PASSWORD = "pytest-only-password"
# Subprocess servers (started by tests) inherit these env vars, so they accept the same tokens.
import secrets as _secrets  # noqa: E402
os.environ.setdefault("OPENSDV_SECRET_KEY", _secrets.token_hex(32))
# OPENSDV_TEST_SETUP makes auth.init() call store.ensure() in every server process that starts
# (including subprocess CLI invocations with their own fresh RUNTIME_DIR), so tokens issued here
# are valid in those servers too.
os.environ["OPENSDV_TEST_SETUP"] = f"{_TEST_ADMIN}:{_TEST_ADMIN_PASSWORD}:admin"
_auth.init()
_auth.store().ensure(_TEST_ADMIN, _TEST_ADMIN_PASSWORD, "admin")
# OPENSDV_TOKEN is read by testkit.py when its calls are made from a subprocess (e.g. mvp_exit's
# test scripts), where the conftest urllib shim does not apply.
os.environ["OPENSDV_TOKEN"] = _auth.issue_token(_TEST_ADMIN)
_orig_open = FlaskClient.open


def _open_with_default_token(self, *args, **kwargs):
    headers = Headers(kwargs.get("headers"))
    if "Authorization" not in headers:
        headers["Authorization"] = f"Bearer {_auth.issue_token(_TEST_ADMIN)}"
    kwargs["headers"] = headers
    return _orig_open(self, *args, **kwargs)


FlaskClient.open = _open_with_default_token


# Cross-file state isolation (Phase 1 audit): several module-level stores are process-wide
# singletons that live for the whole pytest session (opensdv.runtime.alerts/recording, and the
# protocol-session dicts in opensdv.web.api_protocols). Some tests assert a pristine/empty state
# (e.g. "no alert rules yet", "recording export has zero rows"), which only holds if nothing
# earlier in the *same session* created a rule/row — true when a file runs alone, false once
# hundreds of other files run first. Reset once per test *module* (not per test function) so
# intra-file sequencing that deliberately builds up state across tests in one file (e.g. "rules
# list is empty" immediately followed by "add a rule") keeps working.
import pytest  # noqa: E402


@pytest.fixture(autouse=True, scope="module")
def _reset_cross_file_singletons():
    import opensdv.runtime as _rt
    from opensdv.web import api_protocols as _proto

    def _clear():
        with _rt.alerts._lock:
            _rt.alerts._rules.clear()
            _rt.alerts._active.clear()
            _rt.alerts._last_seen.clear()
            _rt.alerts._suppressed.clear()
            _rt.alerts._history.clear()

        rec = _rt.recording
        with rec._lock:
            rec._rows.clear()
            rec._filters = None
            rec._state = "idle"
            rec._started = None
            rec._checkpoints.clear()
            rec._label = None

        for d in (_proto._uds, _proto._doip, _proto._someip, _proto._schedules,
                  _proto._obd, _proto._isotp_sessions, _proto._ldfs):
            d.clear()

        from opensdv.web import api_platform as _plat
        for eid in list(_plat.manager.ecus):
            try:
                _plat.manager.delete(eid)
            except Exception:
                _plat.manager.ecus.pop(eid, None)

    _clear()
    yield
    _clear()


# Same default for tests that call the loopback live server with urllib directly (many of them, each with its
# own helper). Only requests to 127.0.0.1 get the default token; anything else is left alone.
import sys  # noqa: E402
import urllib.request as _urlreq  # noqa: E402

_orig_req_init = _urlreq.Request.__init__


def _request_with_default_token(self, url, *args, **kwargs):
    _orig_req_init(self, url, *args, **kwargs)
    # Only requests built by test code: product clients (e.g. opensdv/mcp_server.py) must send exactly what they
    # are configured with, so their own "no token" behaviour is tested for real.
    caller = sys._getframe(1).f_code.co_filename
    from_tests = os.sep + "opensdv" + os.sep + "tests" + os.sep in caller
    if from_tests and self.full_url.startswith("http://127.0.0.1:") and not self.has_header("Authorization"):
        self.add_unredirected_header("Authorization", f"Bearer {_auth.issue_token(_TEST_ADMIN)}")


_urlreq.Request.__init__ = _request_with_default_token


# ---------------------------------------------------------------------------
# HIL marker: skip tests that require the Embest Sabre Lite board (can0,
# SSH 192.168.1.6) unless OPENSDV_HIL=1 is set in the environment.
# Mark tests with @pytest.mark.hil to auto-skip in CI.
# ---------------------------------------------------------------------------
_HIL_AVAILABLE = os.environ.get("OPENSDV_HIL", "0") == "1"


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "hil: mark test as requiring Embest Sabre Lite HIL board (can0, 192.168.1.6); "
        "skipped unless OPENSDV_HIL=1",
    )


def pytest_runtest_setup(item):
    if item.get_closest_marker("hil") and not _HIL_AVAILABLE:
        pytest.skip("HIL board not available (set OPENSDV_HIL=1 to enable)")


# ---------------------------------------------------------------------------
# framegrab fixture: screenshot capture from vECU (SIL) or Sabre Lite (HIL)
# ---------------------------------------------------------------------------

@pytest.fixture
def framegrab(request):
    """Provides a FrameGrabber scoped to SIL or HIL based on OPENSDV_HIL.

    Usage::

        def test_my_display(framegrab):
            path = framegrab.grab("after_cc_engage")
            assert path.exists()

    On test failure the grabber auto-captures a ``on_fail`` screenshot when
    OPENSDV_QMP_SOCK (SIL) or OPENSDV_HIL=1 (HIL) are set.
    """
    from opensdv.core.framegrab import FrameGrabber
    grabber = FrameGrabber.from_env()

    yield grabber

    # Auto-grab after every test (pass and fail) when a display is reachable
    rep = getattr(request.node, "rep_call", None)
    if rep is not None:
        outcome = "FAIL" if rep.failed else ("SKIP" if rep.skipped else "PASS")
        try:
            grabber.grab(f"{outcome}_{request.node.name}")
        except Exception:
            pass


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, "rep_" + rep.when, rep)
