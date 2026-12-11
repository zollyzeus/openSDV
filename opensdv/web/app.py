"""Web composition: one Flask app, one SocketIO server, two UIs, one port.

  /platform  Cloud Virtual Platform UI (vECUs, binaries, console, display)
  /canoe     CANoe-alternative UI (bus, DBC, nodes, trace, signals, scripts, protocols)
"""
import threading
from pathlib import Path

from flask import Flask, redirect, request, send_file
from flask_cors import CORS
from flask_socketio import SocketIO

from opensdv import plugins
from opensdv.core import events
from opensdv.core.rtsched import rt
from opensdv.runstate import state as run_state
from opensdv.runtime import channels, registry
from opensdv import auth as auth_mod
from opensdv.web import (api_ai, api_auth, api_canoe, api_coverage, api_jobs, api_panel, api_pipeline, api_platform, api_plugins, api_project,
                         api_protocols, api_reqforge, api_scripting, api_fibex, api_silkit, api_vss, compat, metrics, mcp_server)

UI_DIR = Path(__file__).parent / "ui"

# API paths that do not require authentication (login itself, and the SocketIO ping/health paths).
_OPEN_PATHS = {"/api/v1/auth/login", "/api/v1/health"}


def create_app():
    app = Flask(__name__)
    auth_mod.init()  # user store + token signer; prints the one-time admin password on first start
    CORS(app)
    socketio = SocketIO(app, cors_allowed_origins="*")
    events.attach(socketio)
    app.extensions["socketio"] = socketio

    @socketio.on('connect')
    def _socket_connect(auth=None):
        """Reject unauthenticated SocketIO connections; accept token from auth dict or query string."""
        token = (auth or {}).get('token') or request.args.get('token', '')
        try:
            auth_mod.authenticate_token(token)
        except auth_mod._Unauthenticated:
            return False  # reject connection

    @socketio.on('join')
    def _socket_join(data):
        """Client joins a room to receive targeted events, e.g. {'room': 'channel/vcan0'}."""
        from flask_socketio import join_room
        room = (data or {}).get('room', '')
        if room:
            join_room(room)

    @socketio.on('leave')
    def _socket_leave(data):
        """Client leaves a room."""
        from flask_socketio import leave_room
        room = (data or {}).get('room', '')
        if room:
            leave_room(room)

    plugins.load_all()  # RUNTIME_DIR/plugins/*.py and installed opensdv.plugins entry points
    compat.register(app)
    metrics.register(app)  # GET /metrics: Prometheus exposition (open — Prometheus scrapes without a token)
    for module in (api_auth, api_platform, api_canoe, api_protocols, api_pipeline, api_jobs, api_ai, api_project, api_scripting, api_fibex, api_plugins, api_silkit, api_coverage, api_reqforge, api_panel, api_vss, mcp_server):
        app.register_blueprint(module.bp)

    app.add_url_rule("/", "root", lambda: redirect("/platform"))
    app.add_url_rule("/platform", "platform", lambda: send_file(UI_DIR / "platform.html"))
    app.add_url_rule("/canoe", "canoe", lambda: send_file(UI_DIR / "canoe.html"))
    app.add_url_rule("/panel", "panel", lambda: send_file(UI_DIR / "panel.html"))
    app.add_url_rule("/hil", "hil_panel", lambda: send_file(UI_DIR / "hil_panel.html"))
    app.add_url_rule("/reqforge", "reqforge", lambda: send_file(UI_DIR / "reqforge.html"))
    app.add_url_rule("/help", "help_page", lambda: send_file(UI_DIR / "help.html"))

    @app.before_request
    def _require_viewer_for_api():
        """All /api/v1/ routes require at least a valid bearer token (viewer level).
        This enforces the 'viewer' role on GET endpoints that were previously ungated."""
        if not request.path.startswith("/api/v1/"):
            return  # UIs, static files, /metrics, SocketIO transport — left open
        if request.path in _OPEN_PATHS:
            return  # login endpoint is open
        try:
            auth_mod.authenticate_request()
        except auth_mod._Unauthenticated as exc:
            return {"error": str(exc)}, 401, {"WWW-Authenticate": 'Bearer realm="openSDV"'}

    return app


def _install_sigterm_handler():
    """Register a SIGTERM handler that triggers a clean shutdown."""
    import signal, sys
    def _handler(signum, frame):
        _graceful_shutdown()
        sys.exit(0)
    signal.signal(signal.SIGTERM, _handler)


def _graceful_shutdown():
    """Flush recordings and pending webhooks, then stop background threads."""
    import sys
    print("OpenSDV: shutting down gracefully…", file=sys.stderr, flush=True)
    try:
        from opensdv.runtime import recordings as _rec
        _rec.flush_all()
    except Exception:
        pass
    try:
        from opensdv.runtime import webhooks as _wh
        _wh.flush()
    except Exception:
        pass
    try:
        rt.stop()
    except Exception:
        pass
    try:
        channels.stop_all()
    except Exception:
        pass
    print("OpenSDV: shutdown complete.", file=sys.stderr, flush=True)


def run(port, host="0.0.0.0", workers=1):
    from opensdv.web.api_platform import manager as vecu_manager
    app = create_app()
    _install_sigterm_handler()
    channels.start_all()  # bus monitors run for the life of the service, so traces are continuous
    rt.start()  # the real-time tick: drives CAN node TX and any other registered periodic task
    # Read the running-state snapshot before any request can rewrite it. The restore itself (Renode and
    # QEMU boots can take half a minute) runs in the background so the UIs come up at once.
    plan = run_state.prepare()
    if plan:
        threading.Thread(target=run_state.execute, args=(plan, vecu_manager, registry), daemon=True,
                         name="restore-running-state").start()
    try:
        app.extensions["socketio"].run(app, host=host, port=port, debug=False, allow_unsafe_werkzeug=True)
    finally:
        _graceful_shutdown()
