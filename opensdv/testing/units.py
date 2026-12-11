"""Test units: named test cases in ordered groups, with setup, teardown and a verdict per case.

    from opensdv.testing.units import testcase, setup, teardown
    from opensdv.testkit import bus, expect

    @setup
    def start():
        bus.send(0x123, "0102030405060708")

    @testcase("RPM is reported", group="Engine")
    def rpm_reported():
        expect(bus.wait_signal("RPM", lambda v: v > 0, timeout=3) is not None, "no RPM")

    @teardown
    def stop():
        pass

Requirement IDs: @testcase("...", requirement="REQ-123") or requirement=["REQ-1", "REQ-2"]. They are
reported per case in the result dicts, in JUnit properties and in the coverage report.

Verdicts: pass; fail (an expectation or assertion failed); error (anything else raised);
inconclusive (test could not determine a verdict, e.g. missing precondition).
Groups run in the order their first case was declared. Teardown runs even if a case failed.
A failing setup marks every case as error without running it. Run as a process:

    python3 -m opensdv.testing.unit_runner --file unit.py
prints one JSON line starting with RESULT: on stdout.
"""
import importlib.util
import time
import traceback
from dataclasses import dataclass, field


@dataclass
class _Registry:
    cases: list = field(default_factory=list)   # (name, group, requirements, fn)
    setup: object = None
    teardown: object = None


REG = _Registry()


def _requirement_list(requirement):
    if requirement is None:
        return []
    ids = [requirement] if isinstance(requirement, str) else list(requirement)
    if not all(isinstance(i, str) and i.strip() for i in ids):
        raise TypeError("requirement must be an ID string or a list of ID strings")
    return [i.strip() for i in ids]


class Inconclusive(Exception):
    """Raise inside a test to signal inconclusive (precondition not met, environment issue, etc.)."""


def testcase(name=None, group="Default", requirement=None):
    """requirement: an ID such as "REQ-123", or a list of IDs, that this case verifies (for coverage reports)."""
    reqs = _requirement_list(requirement)

    def deco(fn):
        REG.cases.append((name or fn.__name__, group, reqs, fn))
        return fn
    return deco


def setup(fn):
    REG.setup = fn
    return fn


def teardown(fn):
    REG.teardown = fn
    return fn


def _verdict(exc):
    from opensdv.testkit import ExpectationFailed
    if isinstance(exc, Inconclusive):
        return "inconclusive", str(exc) or "inconclusive"
    if isinstance(exc, (AssertionError, ExpectationFailed)):
        return "fail", str(exc)
    return "error", f"{type(exc).__name__}: {exc}"


def run(module_path):
    REG.cases.clear()
    REG.setup = REG.teardown = None
    spec = importlib.util.spec_from_file_location("opensdv_test_unit", module_path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        return {"load_error": f"{type(e).__name__}: {e}", "results": [], "summary": {}}

    results = []
    setup_failed = None
    if REG.setup is not None:
        try:
            REG.setup()
        except Exception as e:
            setup_failed = _verdict(e)[1]

    for name, group, reqs, fn in REG.cases:
        t0 = time.time()
        if setup_failed:
            verdict, message = "error", f"setup failed: {setup_failed}"
        else:
            try:
                fn()
                verdict, message = "pass", ""
            except Exception as e:
                verdict, message = _verdict(e)
                message = message + "\n" + traceback.format_exc(limit=2) if verdict == "error" else message
        results.append({"name": name, "group": group, "requirements": list(reqs), "verdict": verdict,
                        "message": message, "duration_s": round(time.time() - t0, 4)})

    if REG.teardown is not None:
        try:
            REG.teardown()
        except Exception as e:
            results.append({"name": "teardown", "group": "Teardown", "requirements": [], "verdict": "error",
                            "message": f"{type(e).__name__}: {e}", "duration_s": 0.0})

    summary = {v: sum(1 for r in results if r["verdict"] == v)
               for v in ("pass", "fail", "error", "inconclusive")}
    summary["total"] = len(results)
    if summary["fail"] > 0 or summary["error"] > 0:
        summary["verdict"] = "fail"
    elif summary["inconclusive"] > 0:
        summary["verdict"] = "inconclusive"
    elif results:
        summary["verdict"] = "pass"
    else:
        summary["verdict"] = "fail"
    return {"results": results, "summary": summary}


if __name__ == "__main__":  # run `opensdv.testing.unit_runner` instead; see its docstring
    raise SystemExit("use: python3 -m opensdv.testing.unit_runner --file unit.py")
