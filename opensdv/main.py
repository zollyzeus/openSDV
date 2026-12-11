"""Master entry point. Everything the platform needs is started from here.

  python3 -m opensdv                                     serve both UIs (default)
  python3 -m opensdv check                               report host capabilities (vcan, Renode, QEMU, Xvfb, Docker)
  python3 -m opensdv status                              same as check (alias)
  python3 -m opensdv install                             install and start the systemd user service
  python3 -m opensdv uninstall                           remove the systemd user service
  python3 -m opensdv test <project> [--unit NAME] [--junit out.xml]   run a project's test units (CI)
  python3 -m opensdv user add <username> [--role viewer|tester|admin]  create a user
  python3 -m opensdv user list                                          list users
  python3 -m opensdv user delete <username>                             delete a user
  python3 -m opensdv capl run <script.can> [--channel vcan0] [--dbc FILE]  translate and run a CAPL script
"""
import argparse
import subprocess
import sys
from pathlib import Path

from opensdv import DEFAULT_PORT, PROJECT_ROOT
from opensdv.selfcheck import run_checks

UNIT_NAME = "opensdv.service"
UNIT_PATH = Path.home() / ".config/systemd/user" / UNIT_NAME
UNIT_TEMPLATE = """[Unit]
Description=OpenSDV virtual platform (Cloud Platform UI + CANoe-alternative UI)
After=network-online.target

[Service]
Type=simple
WorkingDirectory={root}
ExecStart={python} -m opensdv serve --port {port}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""


def cmd_serve(args):
    from opensdv.web.app import run
    import opensdv.runtime as _rt
    from opensdv.core.config_loader import load_from_env
    load_from_env(_rt)
    if getattr(args, "dump_config", False):
        from opensdv.core.config_loader import dump_config
        print(dump_config(_rt), end="")
        return 0
    host = getattr(args, "host", "0.0.0.0")
    workers = getattr(args, "workers", 1)
    print(f"OpenSDV listening on http://{host}:{args.port}/platform  and  /canoe"
          + (f"  ({workers} workers)" if workers > 1 else ""), flush=True)
    run(args.port, host=host, workers=workers)
    return 0


def cmd_check(_args):
    checks = run_checks()
    for name, ok in checks.items():
        print(f"[{'OK' if ok else 'MISSING'}] {name}")
    missing = [n for n, ok in checks.items() if not ok]
    return 1 if missing else 0


def cmd_user(args):
    """user add/list/delete sub-commands."""
    from opensdv import auth
    import os
    # Ensure auth store is initialised (uses OPENSDV_RUNTIME if set)
    auth.init()
    sub = getattr(args, "user_cmd", None)
    if sub == "list":
        users = auth.store().list_users()
        if not users:
            print("(no users)")
        for u in users:
            print(f"  {u['username']:20s}  {u['role']}")
        return 0
    if sub == "add":
        username = args.username
        role = getattr(args, "role", "viewer")
        import secrets as _sec
        password = _sec.token_urlsafe(12)
        try:
            auth.store().create(username, password, role)
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"Created user {username!r} (role={role}). Password: {password}")
        print("Store it now — it will not be shown again.")
        return 0
    if sub == "delete":
        username = args.username
        try:
            auth.store().delete(username)
        except KeyError:
            print(f"error: user {username!r} not found", file=sys.stderr)
            return 1
        print(f"Deleted user {username!r}")
        return 0
    print("usage: opensdv user {add|list|delete} ...", file=sys.stderr)
    return 2


def _systemctl(*a):
    return subprocess.run(["systemctl", "--user", *a], check=False)


def cmd_install(args):
    UNIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    UNIT_PATH.write_text(UNIT_TEMPLATE.format(root=PROJECT_ROOT, python=sys.executable, port=args.port))
    _systemctl("daemon-reload")
    rc = _systemctl("enable", "--now", UNIT_NAME).returncode
    print(f"Installed {UNIT_PATH}" + ("" if rc == 0 else " (enable/start failed: see journalctl --user -u opensdv)"))
    print("For start at boot without login, run once: sudo loginctl enable-linger $USER")
    return rc


def cmd_uninstall(_args):
    _systemctl("disable", "--now", UNIT_NAME)
    if UNIT_PATH.exists():
        UNIT_PATH.unlink()
    _systemctl("daemon-reload")
    print("Uninstalled")
    return 0


def cmd_test(args):
    from opensdv.testing.project_tests import RunnerError, run_project
    if not args.target:
        print("usage: python3 -m opensdv test <project-file-or-saved-name> [--unit NAME] "
              "[--junit out.xml] [--coverage [out.json]] [--reqs requirements.csv]", file=sys.stderr)
        return 2
    try:
        return run_project(args.target, unit=args.unit, junit=args.junit, coverage=args.coverage,
                           reqs=args.reqs, parallel=args.parallel)
    except RunnerError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


def cmd_parity(args):
    """Run the Vector-parity corpus and print a scorecard."""
    from opensdv.parity.runner import run_all, CORPUS_ROOT
    from opensdv.parity.scorecard import print_scorecard
    corpus = getattr(args, "corpus", None) or str(CORPUS_ROOT)
    verbose = getattr(args, "verbose", False)
    results = list(run_all(corpus))
    if not results:
        print(f"No corpus cases found under: {corpus}", file=sys.stderr)
        return 1
    return print_scorecard(results, verbose=verbose)


def cmd_capl(args):
    """Translate a .can file and run it on a CAN channel (capl run)."""
    import os
    import tempfile
    from opensdv.scripting.capl import translate
    from opensdv.scripting import runner as script_runner

    sub = getattr(args, "capl_sub", None)
    if sub != "run":
        print("usage: python3 -m opensdv capl run <script.can> [--channel vcan0] [--dbc FILE] "
              "[--platform URL] [--budget-ms N]", file=sys.stderr)
        return 2

    script_path = args.target
    if not script_path:
        print("error: missing .can script path", file=sys.stderr)
        return 2
    if not os.path.isfile(script_path):
        print(f"error: file not found: {script_path}", file=sys.stderr)
        return 2

    source = open(script_path).read()
    try:
        py_source = translate(source, base_dir=os.path.dirname(os.path.abspath(script_path)))
    except Exception as e:
        print(f"translation error: {e}", file=sys.stderr)
        return 2

    # TFS test module: has testcase blocks → run via capl_tfs, not the event-loop runner
    is_tfs = "from opensdv.testing import capl_tfs" in py_source
    if is_tfs:
        return _cmd_capl_tfs(args, source, py_source)

    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
        f.write(py_source)
        tmp_py = f.name

    try:
        platform = args.platform or f"http://127.0.0.1:{args.port}"
        runner_argv = [
            "--script", tmp_py,
            "--channel", getattr(args, "channel", "vcan0"),
            "--platform", platform,
        ]
        if getattr(args, "dbc", None):
            runner_argv += ["--database", args.dbc]
        if getattr(args, "budget_ms", None) is not None:
            runner_argv += ["--budget-ms", str(args.budget_ms)]
        return script_runner.main(runner_argv)
    finally:
        os.unlink(tmp_py)


def _cmd_capl_tfs(args, source, py_source):
    """Run a TFS test module (.can with testcase blocks), print a verdict summary."""
    from opensdv.testing.capl_tfs import run_source
    from opensdv.testing.tfs_report import write_html_report, write_junit_xml

    results = run_source(source)
    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    n_fail = sum(1 for r in results if r["verdict"] in ("fail", "error"))
    overall = "PASS" if n_fail == 0 and results else "FAIL"

    for r in results:
        icon = "✓" if r["verdict"] == "pass" else "✗"
        print(f"  [{icon}] {r['name']}  ({r['verdict'].upper()}, {r['duration_s']:.3f}s)")
        for s in r.get("steps", []):
            print(f"       {s['id']}: {s['message']}")
    print(f"\n  {overall}  {n_pass} passed, {n_fail} failed  ({len(results)} testcases)")

    junit_path = getattr(args, "junit", None)
    if junit_path:
        write_junit_xml(results, junit_path)
        print(f"  JUnit XML: {junit_path}")

    html_path = getattr(args, "html", None)
    if html_path:
        write_html_report(results, html_path)
        print(f"  HTML report: {html_path}")

    return 0 if n_fail == 0 else 1


COMMANDS = {
    "serve": cmd_serve,
    "check": cmd_check,
    "status": cmd_check,   # alias
    "install": cmd_install,
    "uninstall": cmd_uninstall,
    "test": cmd_test,
    "user": cmd_user,
    "parity": cmd_parity,
    "capl": cmd_capl,
}


def main(argv=None):
    p = argparse.ArgumentParser(prog="opensdv")
    p.add_argument("command", nargs="?", default="serve", choices=sorted(COMMANDS))
    p.add_argument("target", nargs="?",
                   help="test: project path/name  |  user: sub-command (add|list|delete)  |  capl: 'run'")
    p.add_argument("username", nargs="?", help="user add/delete: username  |  capl run: .can file path")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--host", default="0.0.0.0", help="serve: bind address (default 0.0.0.0)")
    p.add_argument("--workers", type=int, default=1, help="serve: number of worker processes")
    p.add_argument("--role", default="viewer", choices=["viewer", "tester", "admin"],
                   help="user add: role to assign (default viewer)")
    p.add_argument("--unit", help="test: run only the test unit with this file name")
    p.add_argument("--junit", metavar="OUT.XML", help="test: also write a JUnit XML report")
    p.add_argument("--coverage", metavar="OUT.JSON", nargs="?", const="-",
                   help="test: print or write requirement coverage (- or omit path = stdout)")
    p.add_argument("--reqs", metavar="REQS.CSV",
                   help="test: CSV file with requirement IDs; untested ones appear in the coverage report")
    p.add_argument("--parallel", action="store_true",
                   help="test: run all test unit files concurrently (one subprocess per file)")
    p.add_argument("--dump-config", action="store_true",
                   help="serve: load OPENSDV_CONFIG, print current state as YAML and exit")
    p.add_argument("--corpus", metavar="DIR",
                   help="parity: path to corpus root (default use_cases/parity/)")
    p.add_argument("--verbose", "-v", action="store_true",
                   help="parity: also print passing cases")
    p.add_argument("--channel", default="vcan0",
                   help="capl run: SocketCAN channel (default vcan0)")
    p.add_argument("--dbc", metavar="FILE",
                   help="capl run: DBC file for signal names")
    p.add_argument("--platform", default=None,
                   help="capl run: opensdv platform URL (default http://127.0.0.1:<port>)")
    p.add_argument("--budget-ms", type=float, default=10.0, dest="budget_ms",
                   help="capl run: handler budget in ms (default 10)")
    p.add_argument("--html", metavar="FILE",
                   help="capl run (TFS): write HTML report to this path")
    p.add_argument("--junit-out", metavar="FILE", dest="junit",
                   help="capl run (TFS): write JUnit XML report to this path")
    args = p.parse_args(argv)
    # For `user` command: target holds the sub-command (add|list|delete)
    args.user_cmd = args.target if args.command == "user" else None
    # For `capl` command: target = sub-command ('run'), username = .can file path
    if args.command == "capl":
        args.capl_sub = args.target
        args.target = args.username
    return COMMANDS[args.command](args) or 0


if __name__ == "__main__":
    sys.exit(main())
