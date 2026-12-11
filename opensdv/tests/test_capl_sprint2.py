"""Sprint 2: Test Feature Set — testcase, testfunction, testStep*, testWaitFor*,
verdict aggregation, HTML/JUnit reports.
"""
import pytest
from opensdv.scripting.capl import translate
from opensdv.scripting.capl_parser import CaplError
from opensdv.testing.capl_tfs import run_source
from opensdv.testing.tfs_report import build_html_report, build_junit_xml


# ---------------------------------------------------------------------------
# Grammar: testcase and testfunction definitions
# ---------------------------------------------------------------------------

def test_testcase_translates():
    src = """
testcase TC_01() {
  testStepPass("s1", "always pass");
}
"""
    out = translate(src)
    assert "@_tfs.testcase('TC_01')" in out
    assert "from opensdv.testing import capl_tfs as _tfs" in out


def test_testfunction_translates():
    src = """
testfunction Helper_Reset() {
  testStepComment("reset", "resetting ECU");
}
"""
    out = translate(src)
    assert "@_tfs.testfunction('Helper_Reset')" in out


def test_testcase_with_params():
    src = """
testcase TC_Range(int low, int high) {
  testStepPass("s1", "checking range");
}
"""
    out = translate(src)
    assert "@_tfs.testcase('TC_Range')" in out


def test_multiple_testcases():
    src = """
testcase TC_01() { testStepPass("s1", "pass"); }
testcase TC_02() { testStepFail("s1", "fail"); }
testcase TC_03() { testStepComment("s1", "note"); }
"""
    out = translate(src)
    assert "@_tfs.testcase('TC_01')" in out
    assert "@_tfs.testcase('TC_02')" in out
    assert "@_tfs.testcase('TC_03')" in out


def test_testcase_with_on_start():
    src = """
variables { int x; }
testcase TC_01() { testStepPass("s1", "done"); }
on start { x = 1; }
"""
    out = translate(src)
    assert "@_tfs.testcase('TC_01')" in out
    assert "@_api.on_start" in out


# ---------------------------------------------------------------------------
# testStep* built-ins
# ---------------------------------------------------------------------------

def test_teststep_pass():
    src = """
testcase TC() { testStepPass("step_01", "all good"); }
"""
    out = translate(src)
    assert "_tfs.step_pass('step_01', 'all good')" in out


def test_teststep_fail():
    src = """
testcase TC() { testStepFail("step_01", "it failed"); }
"""
    out = translate(src)
    assert "_tfs.step_fail('step_01', 'it failed')" in out


def test_teststep_warning():
    src = """
testcase TC() { testStepWarning("step_01", "watch out"); }
"""
    out = translate(src)
    assert "_tfs.step_warning('step_01', 'watch out')" in out


def test_teststep_comment():
    src = """
testcase TC() { testStepComment("step_01", "a note"); }
"""
    out = translate(src)
    assert "_tfs.step_comment('step_01', 'a note')" in out


def test_teststep_no_double_emit():
    src = """
testcase TC() {
  testStepPass("s1", "pass");
  testStepFail("s2", "fail");
}
"""
    out = translate(src)
    # Should not have lone "0" lines (double-emit artifact)
    lines = [l.strip() for l in out.splitlines()]
    assert "0" not in lines


# ---------------------------------------------------------------------------
# testWaitFor* built-ins
# ---------------------------------------------------------------------------

def test_testwaitfor_message():
    src = """
testcase TC() {
  int r;
  r = testWaitForMessage(0x100, 500);
}
"""
    out = translate(src)
    assert "_tfs.wait_for_message(256, 500)" in out


def test_testwaitfor_signal_in_range():
    src = """
testcase TC() {
  int r;
  r = testWaitForSignalInRange("EngineRPM", 0, 8000, 1000);
}
"""
    out = translate(src)
    assert "_tfs.wait_for_signal_in_range(" in out


def test_testwaitfor_timeout():
    src = """
testcase TC() {
  testWaitForTimeout(500);
}
"""
    out = translate(src)
    assert "_tfs.wait_for_timeout(500)" in out


def test_testget_verdict():
    src = """
testcase TC() {
  char v[32];
  testStepPass("s1", "done");
}
on start {
  int r;
  r = testGetVerdictLastTestcase();
}
"""
    out = translate(src)
    assert "_tfs.get_verdict_last()" in out


# ---------------------------------------------------------------------------
# Verdict aggregation (run-time)
# ---------------------------------------------------------------------------

def test_verdict_all_pass():
    src = """
testcase TC_01() { testStepPass("s1", "ok"); }
testcase TC_02() { testStepPass("s1", "ok"); testStepPass("s2", "ok"); }
"""
    results = run_source(src)
    assert len(results) == 2
    assert all(r["verdict"] == "pass" for r in results)


def test_verdict_fail_on_step_fail():
    src = """
testcase TC_Fail() {
  testStepPass("s1", "first ok");
  testStepFail("s2", "this fails");
  testStepPass("s3", "after fail");
}
"""
    results = run_source(src)
    assert results[0]["verdict"] == "fail"
    assert results[0]["message"] == "this fails"


def test_verdict_warning_still_passes():
    src = """
testcase TC_Warn() {
  testStepWarning("w1", "non-critical");
  testStepPass("s1", "done");
}
"""
    results = run_source(src)
    assert results[0]["verdict"] == "pass"


def test_verdict_steps_recorded():
    src = """
testcase TC_Steps() {
  testStepPass("s1", "first");
  testStepComment("c1", "note");
  testStepFail("s2", "oops");
}
"""
    results = run_source(src)
    steps = results[0]["steps"]
    assert len(steps) == 3
    assert steps[0]["verdict"] == "pass"
    assert steps[1]["verdict"] == "comment"
    assert steps[2]["verdict"] == "fail"


def test_testfunction_not_in_results():
    src = """
testcase TC_01() { testStepPass("s1", "pass"); }
testfunction Helper() { testStepComment("h1", "helper"); }
"""
    results = run_source(src)
    names = [r["name"] for r in results]
    assert "TC_01" in names
    assert "Helper" not in names


def test_multiple_testcases_independent():
    src = """
testcase TC_A() { testStepFail("f", "fail"); }
testcase TC_B() { testStepPass("p", "pass"); }
"""
    results = run_source(src)
    assert results[0]["verdict"] == "fail"
    assert results[1]["verdict"] == "pass"


# ---------------------------------------------------------------------------
# HTML report
# ---------------------------------------------------------------------------

def test_html_report_contains_testcase_names():
    src = """
testcase TC_Alpha() { testStepPass("s1", "ok"); }
testcase TC_Beta() { testStepFail("s1", "fail"); }
"""
    results = run_source(src)
    html = build_html_report(results)
    assert "TC_Alpha" in html
    assert "TC_Beta" in html


def test_html_report_shows_overall_fail():
    results = [{"name": "TC_X", "verdict": "fail", "message": "oops", "steps": [], "duration_s": 0.1}]
    html = build_html_report(results)
    assert "FAIL" in html


def test_html_report_shows_overall_pass():
    results = [{"name": "TC_X", "verdict": "pass", "message": "", "steps": [], "duration_s": 0.0}]
    html = build_html_report(results)
    assert "Overall: PASS" in html


def test_html_report_includes_steps():
    src = """
testcase TC() {
  testStepPass("step_01", "detail message");
  testStepFail("step_02", "fail detail");
}
"""
    results = run_source(src)
    html = build_html_report(results)
    assert "detail message" in html
    assert "fail detail" in html


# ---------------------------------------------------------------------------
# JUnit XML report
# ---------------------------------------------------------------------------

def test_junit_xml_valid():
    src = """
testcase TC_Pass() { testStepPass("s1", "ok"); }
testcase TC_Fail() { testStepFail("s1", "fail"); }
"""
    results = run_source(src)
    xml = build_junit_xml(results)
    assert 'failures="1"' in xml
    assert "TC_Pass" in xml
    assert "TC_Fail" in xml


def test_junit_xml_pass_no_failure_element():
    results = [{"name": "TC_Pass", "verdict": "pass", "message": "", "steps": [], "duration_s": 0.0}]
    xml = build_junit_xml(results)
    assert "<failure" not in xml
    assert "TC_Pass" in xml


def test_junit_xml_fail_has_failure_element():
    results = [{"name": "TC_Fail", "verdict": "fail", "message": "went wrong", "steps": [], "duration_s": 0.0}]
    xml = build_junit_xml(results)
    assert "<failure" in xml
    assert "went wrong" in xml
