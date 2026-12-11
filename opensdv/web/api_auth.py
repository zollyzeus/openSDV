"""Authentication REST API: login, logout, who-am-I, and admin-only user management."""
import logging
import threading
import time

from flask import Blueprint, request

from opensdv import auth
from opensdv.auth import AuthError, ROLES, TOKEN_TTL_SECONDS, require_role

bp = Blueprint("auth_api", __name__, url_prefix="/api/v1/auth")
log = logging.getLogger(__name__)

# Login throttle: track failed attempts per IP. After _MAX_FAILURES within _WINDOW_S seconds,
# block that IP for _LOCKOUT_S seconds. In-memory only; cleared on restart.
_MAX_FAILURES = 5
_WINDOW_S = 60
_LOCKOUT_S = 300
_throttle: dict = {}  # ip -> [fail_timestamp, ...]
_throttle_lock = threading.Lock()


def _emit_auth_event(event_type, actor, details=None):
    """Emit an auth event to the WebSocket backlog (best-effort)."""
    try:
        import time as _time
        from opensdv.core.events import emit as _emit
        _emit("auth_event", {"type": event_type, "actor": actor,
                             "ts": _time.time(), **(details or {})})
    except Exception:
        pass


def _check_throttle(ip: str):
    """Return a (blocked, retry_after_s) tuple. Prunes stale entries."""
    now = time.monotonic()
    with _throttle_lock:
        timestamps = [t for t in _throttle.get(ip, []) if now - t < _WINDOW_S]
        if len(timestamps) >= _MAX_FAILURES:
            oldest = timestamps[0]
            retry_after = int(_LOCKOUT_S - (now - oldest))
            if retry_after > 0:
                _throttle[ip] = timestamps
                return True, retry_after
        _throttle[ip] = timestamps
        return False, 0


def _record_failure(ip: str):
    now = time.monotonic()
    with _throttle_lock:
        _throttle.setdefault(ip, []).append(now)


def _clear_failures(ip: str):
    with _throttle_lock:
        _throttle.pop(ip, None)


def _json():
    return request.get_json(silent=True) or {}


@bp.post("/login")
def login():
    ip = request.remote_addr or "unknown"
    blocked, retry_after = _check_throttle(ip)
    if blocked:
        return {"error": f"too many failed attempts; try again in {retry_after}s"}, 429
    body = _json()
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or not username:
        return {"error": "username and password are required"}, 400
    role = auth.store().verify(username, password)
    if role is None:
        _record_failure(ip)
        log.warning("failed login for user %r from %s", username, ip)
        _emit_auth_event("login_failed", username, {"ip": ip})
        return {"error": "invalid username or password"}, 401
    _clear_failures(ip)
    log.info("user %r logged in from %s", username, ip)
    _emit_auth_event("login_success", username, {"ip": ip, "role": role})
    return {"token": auth.issue_token(username), "username": username, "role": role,
            "expires_in": TOKEN_TTL_SECONDS}, 200


@bp.post("/logout")
@require_role("viewer")
def logout():
    """Revokes this token in the server's in-memory set. The set is cleared on restart."""
    username, _role = auth.authenticate_request()
    token = request.headers.get("Authorization", "").partition(" ")[2].strip()
    auth.revoke_token(token)
    _emit_auth_event("logout", username)
    return {"logged_out": True}, 200


@bp.get("/me")
@require_role("viewer")
def me():
    username, role = auth.authenticate_request()
    return {"username": username, "role": role}


@bp.get("/users")
@require_role("admin")
def list_users():
    return {"users": auth.store().list_users()}


def _rank(role):
    return ROLES.index(role) if role in ROLES else -1


@bp.post("/users")
@require_role("admin")
def create_user():
    caller_username, caller_role = auth.authenticate_request()
    body = _json()
    target_role = body.get("role")
    if target_role and _rank(target_role) > _rank(caller_role):
        return {"error": f"cannot grant role '{target_role}' — it exceeds your own role '{caller_role}'"}, 403
    try:
        auth.store().create(body.get("username"), body.get("password"), target_role)
    except AuthError as e:
        status = 409 if str(e) == "user already exists" else 400
        return {"error": str(e)}, status
    log.info("user %r created with role %r", body.get("username"), target_role)
    _emit_auth_event("user_created", caller_username, {"new_user": body.get("username"), "role": target_role})
    return {"username": body.get("username"), "role": target_role, "roles": list(ROLES)}, 201


# ── Rounds 136-140: Auth hardening ────────────────────────────────────────────

@bp.post("/tokens/refresh")
@require_role("viewer")
def refresh_token():
    """Issue a new token for the currently authenticated user (sliding expiry).
    The old token remains valid until it expires naturally; call /logout to invalidate it."""
    username, role = auth.authenticate_request()
    new_token = auth.issue_token(username)
    return {"token": new_token, "username": username, "role": role,
            "expires_in": TOKEN_TTL_SECONDS}, 200


@bp.post("/me/password")
@require_role("viewer")
def change_own_password():
    """Change the currently authenticated user's own password."""
    username, _role = auth.authenticate_request()
    body = _json()
    new_password = body.get("password")
    if not new_password:
        return {"error": "password is required"}, 400
    try:
        auth.store().change_password(username, new_password)
    except AuthError as e:
        return {"error": str(e)}, 400
    log.info("user %r changed their own password", username)
    return {"username": username, "changed": True}, 200


# ── Round 116: User management ─────────────────────────────────────────────────

@bp.patch("/users/<username>")
@require_role("admin")
def update_user(username):
    caller_username, caller_role = auth.authenticate_request()
    body = _json()
    changed = []
    if "role" in body:
        target_role = body["role"]
        if _rank(target_role) > _rank(caller_role):
            return {"error": f"cannot grant role '{target_role}' — it exceeds your own role '{caller_role}'"}, 403
        try:
            auth.store().update_role(username, target_role)
            changed.append("role")
        except AuthError as e:
            return {"error": str(e)}, 400 if "role must be" in str(e) else 404
    rec = next((u for u in auth.store().list_users() if u["username"] == username), None)
    if rec is None:
        return {"error": "user not found"}, 404
    log.info("user %r updated: %s", username, ", ".join(changed) or "no fields changed")
    return {**rec, "changed": changed}, 200


@bp.delete("/users/<username>")
@require_role("admin")
def delete_user(username):
    try:
        auth.store().delete(username)
    except AuthError as e:
        return {"error": str(e)}, 404
    log.info("user %r deleted", username)
    return {"deleted": username}, 200


@bp.post("/users/<username>/rotate-password")
@require_role("admin")
def rotate_password(username):
    body = _json()
    new_password = body.get("password")
    if not new_password:
        import secrets as _sec
        new_password = _sec.token_urlsafe(12)
        generated = True
    else:
        generated = False
    try:
        auth.store().change_password(username, new_password)
    except AuthError as e:
        return {"error": str(e)}, 400 if "password must be" in str(e) else 404
    log.info("password rotated for user %r", username)
    resp = {"username": username, "rotated": True}
    if generated:
        resp["new_password"] = new_password
    return resp, 200


# ── Round 117: Token introspection/revocation ─────────────────────────────────

@bp.post("/tokens/revoke")
@require_role("viewer")
def revoke_token_endpoint():
    """Revoke the current token (same as logout) or a specific token passed in the body."""
    body = _json()
    token = body.get("token") or request.headers.get("Authorization", "").partition(" ")[2].strip()
    if not token:
        return {"error": "token is required"}, 400
    auth.revoke_token(token)
    return {"revoked": True}, 200


# ── Round 118: Role-based audit middleware ─────────────────────────────────────

@bp.after_request
def _audit_auth_mutations(response):
    """Auto-record mutating auth operations to the audit log."""
    if request.method not in ("POST", "PATCH", "DELETE", "PUT"):
        return response
    if response.status_code >= 400:
        return response
    try:
        username, role = auth.authenticate_request()
    except Exception:
        username, role = "anonymous", "viewer"
    try:
        from opensdv.runtime import audit as audit_log
        audit_log.record(action=f"auth:{request.method.lower()}:{request.path}",
                         actor=username,
                         details={"status": response.status_code, "role": role})
    except Exception:
        pass
    return response
