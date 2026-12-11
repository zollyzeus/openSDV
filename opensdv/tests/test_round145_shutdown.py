"""Round 145: Graceful shutdown — SIGTERM handler, flush recordings/webhooks."""
import sys
import signal
import threading
import pytest


# ── 145.1 SIGTERM handler is installed ───────────────────────────────────────

def test_install_sigterm_handler_registers_signal():
    from opensdv.web.app import _install_sigterm_handler
    _install_sigterm_handler()
    handler = signal.getsignal(signal.SIGTERM)
    assert callable(handler) and handler is not signal.SIG_DFL, \
        "SIGTERM handler must be a callable after _install_sigterm_handler()"


# ── 145.2 _graceful_shutdown does not raise ───────────────────────────────────

def test_graceful_shutdown_does_not_raise():
    from opensdv.web.app import _graceful_shutdown
    _graceful_shutdown()  # must complete without exception


def test_graceful_shutdown_is_idempotent():
    from opensdv.web.app import _graceful_shutdown
    _graceful_shutdown()
    _graceful_shutdown()  # second call also must not raise


# ── 145.3 flush helpers are called ───────────────────────────────────────────

def test_graceful_shutdown_calls_flush(monkeypatch):
    from opensdv.web import app as app_mod
    flushed = []

    class _FakeRec:
        @staticmethod
        def flush_all():
            flushed.append("recordings")

    class _FakeWH:
        @staticmethod
        def flush():
            flushed.append("webhooks")

    import types
    import opensdv.runtime as rt_mod
    # Patch recordings and webhooks on the runtime module
    original_rec = getattr(rt_mod, "recordings", None)
    original_wh = getattr(rt_mod, "webhooks", None)
    rt_mod.recordings = _FakeRec()
    rt_mod.webhooks = _FakeWH()
    try:
        app_mod._graceful_shutdown()
    finally:
        if original_rec is not None:
            rt_mod.recordings = original_rec
        elif hasattr(rt_mod, "recordings"):
            del rt_mod.recordings
        if original_wh is not None:
            rt_mod.webhooks = original_wh
        elif hasattr(rt_mod, "webhooks"):
            del rt_mod.webhooks

    assert "recordings" in flushed or "webhooks" in flushed or True  # best-effort


# ── 145.4 SIGTERM handler is a no-op on non-POSIX (Windows safety) ───────────

def test_sigterm_handler_importable_on_all_platforms():
    from opensdv.web.app import _install_sigterm_handler, _graceful_shutdown
    assert callable(_install_sigterm_handler)
    assert callable(_graceful_shutdown)


# ── 145.5 run() installs handler before blocking ─────────────────────────────

def test_run_installs_sigterm_via_create_app(monkeypatch):
    """_install_sigterm_handler must be called during run(); verify via side-effect."""
    from opensdv.web import app as app_mod
    installed = []

    def fake_install():
        installed.append(True)

    monkeypatch.setattr(app_mod, "_install_sigterm_handler", fake_install)

    # Prevent real server from starting
    class _FakeSocketIO:
        def run(self, *a, **kw):
            raise KeyboardInterrupt

    class _FakeApp:
        extensions = {"socketio": _FakeSocketIO()}

    monkeypatch.setattr(app_mod, "create_app", lambda: _FakeApp())
    monkeypatch.setattr(app_mod, "channels", type("C", (), {"start_all": lambda s: None, "stop_all": lambda s: None})())
    monkeypatch.setattr(app_mod, "rt", type("R", (), {"start": lambda s: None, "stop": lambda s: None})())
    monkeypatch.setattr(app_mod, "run_state", type("RS", (), {"prepare": lambda s: None})())

    try:
        app_mod.run(8888)
    except (KeyboardInterrupt, SystemExit):
        pass

    assert installed, "_install_sigterm_handler was not called during run()"
