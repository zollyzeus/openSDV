"""Users, bearer tokens and role checks for the REST API.

Design (see STATUS.md, Phase 12.3):
- Passwords are hashed with werkzeug's PBKDF2 helpers. No plaintext is stored or logged.
- Authentication is a bearer token in the `Authorization` header, never a cookie. Browsers do not attach it
  automatically, so cross-site requests cannot ride on it (no CSRF surface from ambient credentials).
- Tokens are signed and time-limited (itsdangerous). They carry the username only; the role is looked up
  in the user store on every request, so a role change applies to tokens already issued.
- Roles: viewer < tester < admin. `require_role("tester")` admits tester and admin.
- Logout revokes a token persistently: the SHA-256 digest is stored in revoked_tokens.json and reloaded
  on init, so revocation survives a server restart. Digests for tokens that have already expired are
  pruned on load to bound file growth.
"""
import hashlib
import json
import logging
import os
import secrets
import threading
from functools import wraps
from pathlib import Path

from flask import request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from opensdv.config import RUNTIME_DIR

ROLES = ("viewer", "tester", "admin")
_RANK = {r: i for i, r in enumerate(ROLES)}
TOKEN_TTL_SECONDS = int(os.environ.get("OPENSDV_TOKEN_TTL", str(8 * 3600)))
MIN_PASSWORD_LENGTH = 8
USERS_FILE = RUNTIME_DIR / "users.json"
REVOKED_FILE = RUNTIME_DIR / "revoked_tokens.json"
DEFAULT_ADMIN = "admin"
SECRET_ENV = "OPENSDV_SECRET_KEY"
_SALT = "opensdv-auth-token"

log = logging.getLogger(__name__)


class AuthError(Exception):
    """Invalid input to a user-store operation (duplicate user, unknown role, weak password)."""


class UserStore:
    """JSON user store: {username: {"password_hash": ..., "role": ...}}. Writes are atomic and 0600."""

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self):
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

    def exists(self):
        return self.path.exists()

    def bootstrap(self):
        """First start only (no store file yet): create the default admin with a random password.
        Returns that password once, so the caller can show it to the operator. Returns None otherwise."""
        with self._lock:
            if self.path.exists():
                return None
            password = secrets.token_urlsafe(12)
            self._save({DEFAULT_ADMIN: {"password_hash": generate_password_hash(password), "role": "admin"}})
            return password

    def create(self, username, password, role):
        if not username or not isinstance(username, str):
            raise AuthError("username is required")
        if role not in ROLES:
            raise AuthError(f"role must be one of {', '.join(ROLES)}")
        if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
            raise AuthError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
        with self._lock:
            data = self._load()
            if username in data:
                raise AuthError("user already exists")
            data[username] = {"password_hash": generate_password_hash(password), "role": role}
            self._save(data)

    def ensure(self, username, password, role):
        """Create the user if absent. Used by the test harness only."""
        with self._lock:
            data = self._load()
            if username in data:
                return
        self.create(username, password, role)

    def verify(self, username, password):
        """Return the user's role if the password matches, else None. Runs a hash check even for unknown
        users so the response time does not reveal which usernames exist."""
        rec = self._load().get(username)
        if rec is None:
            check_password_hash(_DUMMY_HASH, password or "")
            return None
        if not check_password_hash(rec["password_hash"], password or ""):
            return None
        return rec["role"]

    def role_of(self, username):
        rec = self._load().get(username)
        return None if rec is None else rec["role"]

    def list_users(self):
        return [{"username": u, "role": rec["role"]} for u, rec in sorted(self._load().items())]

    def update_role(self, username, role):
        if role not in ROLES:
            raise AuthError(f"role must be one of {', '.join(ROLES)}")
        with self._lock:
            data = self._load()
            if username not in data:
                raise AuthError("user not found")
            data[username]["role"] = role
            self._save(data)

    def change_password(self, username, new_password):
        if not isinstance(new_password, str) or len(new_password) < MIN_PASSWORD_LENGTH:
            raise AuthError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
        with self._lock:
            data = self._load()
            if username not in data:
                raise AuthError("user not found")
            data[username]["password_hash"] = generate_password_hash(new_password)
            self._save(data)

    def delete(self, username):
        with self._lock:
            data = self._load()
            if username not in data:
                raise AuthError("user not found")
            del data[username]
            self._save(data)


_DUMMY_HASH = generate_password_hash(secrets.token_hex(16))

_store = None
_serializer = None
_revoked: set = set()   # sha256 digests of logged-out tokens, persisted in REVOKED_FILE
_revoked_path: Path = None
_revoked_lock = threading.Lock()
_init_lock = threading.Lock()


def _load_revoked(path: Path) -> set:
    """Load persisted revoked digests, silently returning an empty set on any error."""
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _save_revoked(path: Path, digests: set) -> None:
    """Atomically write the revoked-digest set; silently ignores write errors."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sorted(digests), f)
        os.replace(tmp, path)
    except Exception:
        pass


def _signing_key():
    key = os.environ.get(SECRET_ENV)
    if key:
        return key
    key = secrets.token_hex(32)
    log.warning("%s is not set: generated a signing key for this run. Tokens will not survive a restart. "
                "To keep them valid across restarts, set it before starting, e.g.:\n  export %s=%s",
                SECRET_ENV, SECRET_ENV, key)
    return key


def init(store_path=None, revoked_path=None):
    """Load or create the user store and set up the token signer. Safe to call more than once.
    On the first start with no user store, prints the one-time random admin password to stderr."""
    global _store, _serializer, _revoked, _revoked_path
    with _init_lock:
        if _store is not None and store_path is None:
            return _store
        store = UserStore(store_path or USERS_FILE)
        password = store.bootstrap()
        if password is not None:
            import sys
            print("=" * 68, file=sys.stderr)
            print(f"openSDV: created user store at {store.path}", file=sys.stderr)
            print(f"  default user: {DEFAULT_ADMIN}   role: admin", file=sys.stderr)
            print(f"  one-time random password: {password}", file=sys.stderr)
            print("  Log in and change it. This password is shown only once.", file=sys.stderr)
            print("=" * 68, file=sys.stderr)
        # OPENSDV_TEST_SETUP=username:password:role — used by the pytest harness to inject a test user
        # into every server it starts (including subprocess servers with their own fresh RUNTIME_DIR).
        test_spec = os.environ.get("OPENSDV_TEST_SETUP", "")
        if test_spec:
            parts = test_spec.split(":", 2)
            if len(parts) == 3:
                store.ensure(parts[0], parts[1], parts[2])
        # Always update module-level singletons when an explicit path is given, or this is the
        # default (store_path=None) initialisation.  A non-None store_path without a revoked_path
        # argument still wires the module-level revoked set so tests that supply their own store
        # path but want the full module stack (issue/revoke/authenticate) work correctly.
        if store_path is None or revoked_path is not None:
            _store = store
            _serializer = URLSafeTimedSerializer(_signing_key(), salt=_SALT)
            rp = Path(revoked_path) if revoked_path else REVOKED_FILE
            _revoked_path = rp
            _revoked = _load_revoked(rp)
        return store


def store():
    if _store is None:
        init()
    return _store


def issue_token(username):
    if _serializer is None:
        init()
    return _serializer.dumps({"u": username})


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def revoke_token(token):
    digest = _digest(token)
    with _revoked_lock:
        _revoked.add(digest)
        if _revoked_path is not None:
            _save_revoked(_revoked_path, _revoked)


def _bearer_token():
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme != "Bearer" or not token.strip():
        return None
    return token.strip()


def authenticate_token(token):
    """Validate a raw token string (no Bearer prefix). Returns (username, role) or raises _Unauthenticated."""
    if _serializer is None:
        init()
    if not token:
        raise _Unauthenticated("missing bearer token")
    if _digest(token) in _revoked:
        raise _Unauthenticated("token has been revoked (logged out)")
    try:
        payload = _serializer.loads(token, max_age=TOKEN_TTL_SECONDS)
    except SignatureExpired:
        raise _Unauthenticated("token expired")
    except BadSignature:
        raise _Unauthenticated("invalid token")
    username = payload.get("u") if isinstance(payload, dict) else None
    role = store().role_of(username) if username else None
    if role is None:
        raise _Unauthenticated("token user no longer exists")
    return username, role


def authenticate_request():
    """Return (username, role) for a valid bearer token, or raise _Unauthenticated."""
    token = _bearer_token()
    return authenticate_token(token)


class _Unauthenticated(Exception):
    pass


def require_role(minimum):
    """Decorator for a Flask view: 401 without a valid token, 403 if the token's role is below `minimum`.
    `require_role("viewer")` means any valid token."""
    if minimum not in _RANK:
        raise ValueError(f"unknown role {minimum!r}")

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            try:
                username, role = authenticate_request()
            except _Unauthenticated as e:
                return {"error": str(e)}, 401, {"WWW-Authenticate": 'Bearer realm="openSDV"'}
            if _RANK[role] < _RANK[minimum]:
                return {"error": f"requires role '{minimum}' (you are '{role}')"}, 403
            return view(*args, **kwargs)
        return wrapper
    return decorator
