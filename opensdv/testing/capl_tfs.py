"""CAPL Test Feature Set (TFS) runtime for translated test modules.

Translated CAPL test modules import this as `_tfs` and use:
  @_tfs.testcase("TC_01_Name")       — register a test case
  @_tfs.testfunction("Helper")       — register a helper (not counted as a test case)
  _tfs.step_pass(id, message)              — record a passed test step
  _tfs.step_fail(id, message)              — record a failed step (sets verdict to fail)
  _tfs.step_inconclusive(id, message)      — record inconclusive step (sets verdict to inconclusive)
  _tfs.step_warning(id, message)           — record a warning step
  _tfs.step_comment(id, message)           — add a comment
  _tfs.wait_for_message(id, timeout)       — wait for a CAN message (stub returns 0)
  _tfs.wait_for_signal_in_range(sig, lo, hi, timeout) — wait (stub)
  _tfs.wait_for_timeout(ms)               — sleep for ms milliseconds
  _tfs.get_verdict_last()                  — get verdict of most recent testcase ("pass"/"fail"/"inconclusive")
  _tfs.set_verdict_last(verdict)           — override verdict

run_all(module_path) loads and executes all registered testcases, returning a list of
result dicts compatible with opensdv.testing.units' format.
"""
import importlib.util
import time
from dataclasses import dataclass, field
from typing import Optional


_registry: list = []          # (name, is_testcase, fn)
_current_verdict: list = ["pass"]
_current_steps: list = []
_verdict_last: list = ["pass"]


def _reset():
    _registry.clear()
    _current_verdict[0] = "pass"
    _current_steps.clear()
    _verdict_last[0] = "pass"


def testcase(name: str):
    def deco(fn):
        _registry.append((name, True, fn))
        return fn
    return deco


def testfunction(name: str):
    def deco(fn):
        _registry.append((name, False, fn))
        return fn
    return deco


def step_pass(step_id, message):
    _current_steps.append({"id": str(step_id), "verdict": "pass", "message": str(message)})


def step_fail(step_id, message):
    _current_steps.append({"id": str(step_id), "verdict": "fail", "message": str(message)})
    _current_verdict[0] = "fail"


def step_inconclusive(step_id, message):
    _current_steps.append({"id": str(step_id), "verdict": "inconclusive", "message": str(message)})
    if _current_verdict[0] not in ("fail", "error"):
        _current_verdict[0] = "inconclusive"


def step_warning(step_id, message):
    _current_steps.append({"id": str(step_id), "verdict": "warning", "message": str(message)})


def step_comment(step_id, message):
    _current_steps.append({"id": str(step_id), "verdict": "comment", "message": str(message)})


def wait_for_message(msg_id, timeout_ms):
    """Stub: returns 0 (not received). Override for actual bus integration."""
    return 0


def wait_for_signal_in_range(signal_name, lo, hi, timeout_ms):
    """Stub: returns 0 (condition not met). Override for actual bus integration."""
    return 0


def wait_for_timeout(timeout_ms):
    time.sleep(float(timeout_ms) / 1000.0)


def get_verdict_last():
    return _verdict_last[0]


def set_verdict_last(verdict):
    _verdict_last[0] = str(verdict)


def run_all(module_path: str, backend=None) -> list:
    """Load a translated CAPL test module and run all testcases. Returns list of result dicts.

    backend: optional object with send/sysvar_get/sysvar_set/log methods; bound to the scripting
    api so testcases may call write(), putValue(), getValue() without raising.
    """
    _reset()
    _capl_api = None
    if backend is not None:
        from opensdv.scripting import api as _a
        from opensdv.scripting import capl_runtime as _r
        _capl_api = _a
        _a._bind(backend)
        _r._timer_handlers.clear()

    spec = importlib.util.spec_from_file_location("_capl_test_module", module_path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        if _capl_api:
            _capl_api._bind(None)
        return [{"name": str(module_path), "verdict": "error",
                 "message": f"load error: {type(e).__name__}: {e}", "steps": []}]

    results = []
    for name, is_tc, fn in _registry:
        if not is_tc:
            continue
        _current_verdict[0] = "pass"
        _current_steps.clear()
        t0 = time.monotonic()
        try:
            fn()
            verdict = _current_verdict[0]
        except Exception as e:
            verdict = "error"
            _current_steps.append({"id": "exception", "verdict": "error",
                                    "message": f"{type(e).__name__}: {e}"})
        _verdict_last[0] = verdict
        results.append({
            "name": name,
            "group": "CAPL TFS",
            "verdict": verdict,
            "message": "" if verdict == "pass" else next(
                (s["message"] for s in _current_steps if s["verdict"] in ("fail", "error", "inconclusive")), ""),
            "steps": list(_current_steps),
            "duration_s": round(time.monotonic() - t0, 4),
        })

    if _capl_api:
        _capl_api._bind(None)
    return results


def run_source(source: str, backend=None) -> list:
    """Translate CAPL source and run all testcases. Returns list of result dicts."""
    import tempfile, os
    from opensdv.scripting.capl import translate
    py_code = translate(source)
    fd, path = tempfile.mkstemp(suffix=".py")
    os.close(fd)
    try:
        open(path, "w").write(py_code)
        return run_all(path, backend=backend)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def run_vtresult(path: str) -> list:
    """Import a Vector .vtresult XML file and return a list of result dicts.

    .vtresult is a Vector proprietary XML format produced by vTestStudio and CANoe
    after a test run.  The root element is ``<TestResults>`` or ``<TestReport>``;
    each ``<TestCase>`` child carries a ``verdict`` attribute ("PASS", "FAIL",
    "INCONCLUSIVE", "ERROR") and a ``name`` attribute.  ``<TestStep>`` children
    carry verdict/message details.

    Example structure::

        <TestResults>
          <TestCase name="TC_01" verdict="PASS">
            <TestStep id="1" verdict="PASS">speed >= 30 km/h</TestStep>
          </TestCase>
          <TestCase name="TC_02" verdict="FAIL">
            <TestStep id="1" verdict="FAIL">unexpected NRC</TestStep>
          </TestCase>
        </TestResults>
    """
    import xml.etree.ElementTree as ET
    import time as _time

    path = str(path)
    try:
        tree = ET.parse(path)
    except (OSError, ET.ParseError) as e:
        return [{"name": path, "verdict": "error", "message": f"vtresult load error: {e}", "steps": []}]

    root = tree.getroot()
    # Strip namespace if present: {http://...}TestResults → TestResults
    tag = root.tag.split("}")[-1] if "}" in root.tag else root.tag
    if tag not in ("TestResults", "TestReport", "VTEST_RESULTS", "TestExecutionReport"):
        return [{"name": path, "verdict": "error",
                 "message": f"unrecognised root element {tag!r}", "steps": []}]

    _verdict_map = {"PASS": "pass", "FAILED": "fail", "FAIL": "fail",
                    "ERROR": "error", "INCONCLUSIVE": "inconclusive",
                    "NOTEXECUTED": "inconclusive"}

    def _tag(el):
        t = el.tag
        return t.split("}")[-1] if "}" in t else t

    def _process_node(el, group_name, out):
        """Recursively walk TestGroup/TestCase nodes, collecting result dicts."""
        t = _tag(el)
        if t in ("TestGroup", "TESTGROUP", "Group"):
            child_group = (el.get("name") or el.get("Title") or el.get("id") or group_name)
            for child in el:
                _process_node(child, child_group, out)
        elif t == "TestCase":
            tc_name = el.get("name") or el.get("Title") or el.get("id") or "unnamed"
            raw_v = (el.get("verdict") or el.get("Verdict") or "PASS").upper()
            verdict = _verdict_map.get(raw_v, "inconclusive")
            steps = []
            for step in el:
                st = _tag(step)
                if st not in ("TestStep", "Step", "Verdict"):
                    # Recurse into nested groups inside a TestCase (edge case)
                    _process_node(step, group_name, out)
                    continue
                sv_raw = (step.get("verdict") or step.get("Verdict") or "PASS").upper()
                sv = _verdict_map.get(sv_raw, "pass")
                steps.append({
                    "id": str(step.get("id") or step.get("Id") or len(steps) + 1),
                    "verdict": sv,
                    "message": (step.text or "").strip(),
                })
            message = next((s["message"] for s in steps if s["verdict"] in ("fail", "error")), "")
            out.append({
                "name": tc_name,
                "group": group_name,
                "verdict": verdict,
                "message": message,
                "steps": steps,
                "duration_s": 0.0,
            })

    results = []
    for child in root:
        _process_node(child, "vtresult", results)

    if not results:
        return [{"name": path, "verdict": "error",
                 "message": "no TestCase elements found", "steps": []}]
    return results


def run_vtm(path: str, backend=None) -> list:
    """Import and run a Vector Test Module (.vtm) JSON file.

    A .vtm file is a JSON document with the following structure::

        {
          "module_name": "MyCruiseControlTests",
          "testcases": [
            {
              "name": "TC_01_ActivateCC",
              "steps": [
                {"id": 1, "verdict": "pass",   "message": "speed >= 30 km/h confirmed"},
                {"id": 2, "verdict": "pass",   "message": "CC activated"},
                {"id": 3, "verdict": "fail",   "message": "unexpected speed drop"}
              ]
            }
          ]
        }

    The verdicts ``pass``, ``fail``, ``error``, ``inconclusive``, ``warning``
    and ``comment`` are accepted; ``warning`` and ``comment`` do not affect the
    overall testcase verdict.  Any testcase with at least one ``fail`` or
    ``error`` step is marked ``fail``.  Any with only ``inconclusive`` steps
    (and no fail/error) is marked ``inconclusive``.

    When the .vtm file contains a ``"capl_source"`` field its value is treated
    as a CAPL source string; run_source() is called on it and those results are
    prepended to the testcase results from the ``"testcases"`` list.
    """
    import json as _json
    path = str(path)
    try:
        with open(path, encoding="utf-8") as f:
            doc = _json.load(f)
    except (OSError, _json.JSONDecodeError) as e:
        return [{"name": path, "verdict": "error", "message": f"vtm load error: {e}", "steps": []}]

    results = []

    # Optional embedded CAPL source
    capl_src = doc.get("capl_source", "")
    if capl_src:
        try:
            results.extend(run_source(capl_src, backend=backend))
        except Exception as e:
            results.append({"name": "capl_source", "verdict": "error",
                            "message": f"CAPL source error: {e}", "steps": []})

    for tc in doc.get("testcases", []):
        name = tc.get("name", "unnamed")
        steps = list(tc.get("steps", []))
        t0 = time.monotonic()
        verdict = "pass"
        for step in steps:
            sv = str(step.get("verdict", "pass")).lower()
            if sv in ("fail", "error"):
                verdict = "fail"
                break
            if sv == "inconclusive" and verdict == "pass":
                verdict = "inconclusive"
        message = next(
            (s.get("message", "") for s in steps if s.get("verdict") in ("fail", "error", "inconclusive")),
            ""
        )
        results.append({
            "name": name,
            "group": doc.get("module_name", "VTM"),
            "verdict": verdict,
            "message": message,
            "steps": steps,
            "duration_s": round(time.monotonic() - t0, 4),
        })

    return results
