"""Round 142: CLI polish — serve --host/--workers, status alias, user sub-commands."""
import sys
import pytest


def _run(argv):
    """Run main() with argv, return exit code."""
    from opensdv.main import main
    try:
        return main(argv)
    except SystemExit as e:
        return int(e.code) if e.code is not None else 0


# ── 142.1 status alias ────────────────────────────────────────────────────────

def test_status_alias_is_registered():
    from opensdv.main import COMMANDS
    assert "status" in COMMANDS


def test_status_same_handler_as_check():
    from opensdv.main import COMMANDS, cmd_check
    assert COMMANDS["status"] is cmd_check


# ── 142.2 serve --host / --workers args ──────────────────────────────────────

def test_main_parses_host_arg():
    import argparse
    from opensdv import DEFAULT_PORT
    from opensdv.main import main
    import unittest.mock as mock
    captured = {}

    def fake_serve(args):
        captured["host"] = args.host
        captured["workers"] = args.workers
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"serve": fake_serve}):
        main(["serve", "--host", "127.0.0.1", "--port", str(DEFAULT_PORT)])

    assert captured["host"] == "127.0.0.1"


def test_main_parses_workers_arg():
    import unittest.mock as mock
    from opensdv import DEFAULT_PORT
    captured = {}

    def fake_serve(args):
        captured["workers"] = args.workers
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"serve": fake_serve}):
        from opensdv.main import main
        main(["serve", "--workers", "4", "--port", str(DEFAULT_PORT)])

    assert captured["workers"] == 4


def test_main_serve_defaults():
    import unittest.mock as mock
    from opensdv import DEFAULT_PORT
    captured = {}

    def fake_serve(args):
        captured.update(host=args.host, workers=args.workers)
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"serve": fake_serve}):
        from opensdv.main import main
        main(["serve", "--port", str(DEFAULT_PORT)])

    assert captured["host"] == "0.0.0.0"
    assert captured["workers"] == 1


# ── 142.3 user sub-command wiring ────────────────────────────────────────────

def test_user_cmd_is_registered():
    from opensdv.main import COMMANDS
    assert "user" in COMMANDS


def test_user_cmd_sets_user_cmd_attribute():
    import unittest.mock as mock
    captured = {}

    def fake_user(args):
        captured["user_cmd"] = args.user_cmd
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"user": fake_user}):
        from opensdv.main import main
        main(["user", "list"])

    assert captured["user_cmd"] == "list"


def test_user_add_sets_role_default():
    import unittest.mock as mock
    captured = {}

    def fake_user(args):
        captured["role"] = args.role
        captured["username"] = args.username
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"user": fake_user}):
        from opensdv.main import main
        main(["user", "add", "alice"])

    assert captured["role"] == "viewer"
    assert captured["username"] == "alice"


def test_user_add_explicit_role():
    import unittest.mock as mock
    captured = {}

    def fake_user(args):
        captured["role"] = args.role
        return 0

    with mock.patch.dict("opensdv.main.COMMANDS", {"user": fake_user}):
        from opensdv.main import main
        main(["user", "add", "bob", "--role", "admin"])

    assert captured["role"] == "admin"


# ── 142.4 cmd_user unit tests ────────────────────────────────────────────────

class _FakeUser:
    def __init__(self, username, role):
        self.username = username
        self.role = role

    def __repr__(self):
        return f"<User {self.username}>"


class _FakeStore:
    def __init__(self):
        self._users = {}

    def list_users(self):
        return [{"username": u, "role": r} for u, r in self._users.items()]

    def create(self, username, password, role):
        if username in self._users:
            raise ValueError(f"{username} already exists")
        self._users[username] = role

    def delete(self, username):
        if username not in self._users:
            raise KeyError(username)
        del self._users[username]


def test_cmd_user_list_empty(capsys):
    import unittest.mock as mock
    from opensdv.main import cmd_user
    import argparse
    import opensdv.auth as _auth
    args = argparse.Namespace(user_cmd="list", username=None, role="viewer")
    fake_store = _FakeStore()
    with mock.patch.object(_auth, "init", lambda: None), \
         mock.patch.object(_auth, "store", return_value=fake_store):
        rc = cmd_user(args)
    assert rc == 0
    out = capsys.readouterr().out
    assert "no users" in out.lower()


def test_cmd_user_add_and_list(capsys):
    import unittest.mock as mock
    from opensdv.main import cmd_user
    import argparse
    import opensdv.auth as _auth
    fake_store = _FakeStore()
    with mock.patch.object(_auth, "init", lambda: None), \
         mock.patch.object(_auth, "store", return_value=fake_store):
        args = argparse.Namespace(user_cmd="add", username="alice", role="tester")
        rc = cmd_user(args)
        assert rc == 0
        args2 = argparse.Namespace(user_cmd="list", username=None, role="viewer")
        rc2 = cmd_user(args2)
    assert rc2 == 0
    out = capsys.readouterr().out
    assert "alice" in out


def test_cmd_user_delete(capsys):
    import unittest.mock as mock
    from opensdv.main import cmd_user
    import argparse
    import opensdv.auth as _auth
    fake_store = _FakeStore()
    fake_store._users["alice"] = "viewer"
    with mock.patch.object(_auth, "init", lambda: None), \
         mock.patch.object(_auth, "store", return_value=fake_store):
        args = argparse.Namespace(user_cmd="delete", username="alice", role="viewer")
        rc = cmd_user(args)
    assert rc == 0
    assert "alice" not in fake_store._users


def test_cmd_user_delete_nonexistent(capsys):
    import unittest.mock as mock
    from opensdv.main import cmd_user
    import argparse
    import opensdv.auth as _auth
    fake_store = _FakeStore()
    with mock.patch.object(_auth, "init", lambda: None), \
         mock.patch.object(_auth, "store", return_value=fake_store):
        args = argparse.Namespace(user_cmd="delete", username="nobody", role="viewer")
        rc = cmd_user(args)
    assert rc == 1
