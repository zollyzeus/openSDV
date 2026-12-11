"""Tests for the Sprint-0 parity harness: runner, scorecard, and CLI."""
import os
import json
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("OPENSDV_TEST_SETUP", "1")

from opensdv.parity.runner import (
    CaseResult, discover, run_case, run_all, _preprocess_capl, CORPUS_ROOT
)
from opensdv.parity.scorecard import build_scorecard, print_scorecard


# ---------------------------------------------------------------------------
# CaseResult
# ---------------------------------------------------------------------------

def test_case_result_str_pass():
    r = CaseResult("capl", "01_variables", True)
    assert "[PASS]" in str(r)
    assert "01_variables" in str(r)


def test_case_result_str_fail():
    r = CaseResult("dbc", "01_basic", False, "signal X not found")
    s = str(r)
    assert "[FAIL]" in s
    assert "signal X not found" in s


# ---------------------------------------------------------------------------
# discover()
# ---------------------------------------------------------------------------

def test_discover_finds_corpus_cases():
    cases = list(discover())
    assert len(cases) >= 10, f"expected at least 10 cases, found {len(cases)}"


def test_discover_respects_custom_root(tmp_path):
    # Custom root with one valid case
    area_dir = tmp_path / "myarea"
    case_dir = area_dir / "01_test"
    case_dir.mkdir(parents=True)
    (case_dir / "expected.json").write_text('{"runner":"dbc"}')
    cases = list(discover(tmp_path))
    assert len(cases) == 1
    area, path = cases[0]
    assert area == "myarea"
    assert path == case_dir


def test_discover_skips_dirs_without_expected_json(tmp_path):
    # Case dir without expected.json should be skipped
    (tmp_path / "area" / "case_no_json").mkdir(parents=True)
    assert list(discover(tmp_path)) == []


def test_discover_skips_dotdirs(tmp_path):
    # Dot-prefixed area dirs should be skipped
    dot_dir = tmp_path / ".hidden"
    case_dir = dot_dir / "01_case"
    case_dir.mkdir(parents=True)
    (case_dir / "expected.json").write_text('{"runner":"dbc"}')
    assert list(discover(tmp_path)) == []


# ---------------------------------------------------------------------------
# _preprocess_capl()
# ---------------------------------------------------------------------------

def test_preprocess_capl_strips_variables_block():
    # _preprocess_capl is now a passthrough; variables{} is handled by the
    # CAPL grammar natively, so the block is preserved rather than stripped.
    src = "variables {\n  int x = 0;\n}\non start { x = 1; }\n"
    out = _preprocess_capl(src)
    assert out == src
    assert "on start" in out


def test_preprocess_capl_strips_mstimer_declaration():
    # _preprocess_capl is now a passthrough; msTimer is handled natively.
    src = "msTimer heartbeat;\non start { setTimer(heartbeat, 100); }\n"
    out = _preprocess_capl(src)
    assert out == src
    assert "setTimer" in out


def test_preprocess_capl_preserves_event_handlers():
    src = "on start { write(\"hi\"); }\non message 0x100 { ; }\n"
    out = _preprocess_capl(src)
    assert "on start" in out
    assert "on message" in out


# ---------------------------------------------------------------------------
# run_case() — individual runners
# ---------------------------------------------------------------------------

def test_run_case_capl_01_variables():
    r = run_case("capl", CORPUS_ROOT / "capl" / "01_variables")
    assert r.passed, r.reason


def test_run_case_capl_02_on_message():
    r = run_case("capl", CORPUS_ROOT / "capl" / "02_on_message")
    assert r.passed, r.reason


def test_run_case_capl_03_timer():
    r = run_case("capl", CORPUS_ROOT / "capl" / "03_timer")
    assert r.passed, r.reason


def test_run_case_dbc_01_basic_signals():
    r = run_case("dbc", CORPUS_ROOT / "dbc" / "01_basic_signals")
    assert r.passed, r.reason


def test_run_case_dbc_02_mux_frame():
    r = run_case("dbc", CORPUS_ROOT / "dbc" / "02_mux_frame")
    assert r.passed, r.reason


def test_run_case_arxml_01_basic_cluster():
    r = run_case("arxml", CORPUS_ROOT / "arxml" / "01_basic_cluster")
    assert r.passed, r.reason


def test_run_case_arxml_02_fd_cluster():
    r = run_case("arxml", CORPUS_ROOT / "arxml" / "02_fd_cluster")
    assert r.passed, r.reason


def test_run_case_logs_01_blf_roundtrip():
    r = run_case("logs", CORPUS_ROOT / "logs" / "01_blf_roundtrip")
    assert r.passed, r.reason


def test_run_case_a2l_01_measurement():
    r = run_case("a2l", CORPUS_ROOT / "a2l" / "01_measurement")
    assert r.passed, r.reason


def test_run_case_tests_01_testcase_parse():
    r = run_case("tests", CORPUS_ROOT / "tests" / "01_testcase_parse")
    assert r.passed, r.reason


# ---------------------------------------------------------------------------
# Error handling in run_case()
# ---------------------------------------------------------------------------

def test_run_case_missing_expected_json(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    r = run_case("area", case_dir)
    assert not r.passed
    assert "expected.json" in r.reason


def test_run_case_missing_runner_key(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "expected.json").write_text("{}")
    r = run_case("area", case_dir)
    assert not r.passed
    assert "runner" in r.reason


def test_run_case_unknown_runner(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "expected.json").write_text('{"runner":"nonexistent"}')
    r = run_case("area", case_dir)
    assert not r.passed
    assert "unknown runner" in r.reason


def test_run_case_dbc_missing_frame(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "input.dbc").write_text("VERSION \"\"\nNS_:\nBS_:\nBU_:\n")
    (case_dir / "expected.json").write_text('{"runner":"dbc","frames":[{"name":"NoSuchFrame"}]}')
    r = run_case("dbc", case_dir)
    assert not r.passed
    assert "NoSuchFrame" in r.reason


def test_run_case_capl_bad_syntax(tmp_path):
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    (case_dir / "input.can").write_text("on start { BOGUS_TOKEN !!! }")
    (case_dir / "expected.json").write_text('{"runner":"capl","check":"translate","events":["start"]}')
    r = run_case("capl", case_dir)
    assert not r.passed


# ---------------------------------------------------------------------------
# run_all() against full corpus
# ---------------------------------------------------------------------------

def test_run_all_full_corpus():
    results = list(run_all())
    assert len(results) >= 10
    failures = [r for r in results if not r.passed]
    assert failures == [], f"Corpus failures: {[str(r) for r in failures]}"


# ---------------------------------------------------------------------------
# scorecard
# ---------------------------------------------------------------------------

def test_build_scorecard_groups_by_area():
    results = [
        CaseResult("capl", "01", True),
        CaseResult("capl", "02", False, "x"),
        CaseResult("dbc", "01", True),
    ]
    sc = build_scorecard(results)
    assert "capl" in sc
    assert "dbc" in sc
    assert len(sc["capl"]) == 2
    assert len(sc["dbc"]) == 1


def test_print_scorecard_returns_0_on_all_pass(capsys):
    results = [CaseResult("capl", "01", True), CaseResult("dbc", "01", True)]
    rc = print_scorecard(results)
    assert rc == 0


def test_print_scorecard_returns_1_on_failure(capsys):
    results = [CaseResult("capl", "01", False, "oops")]
    rc = print_scorecard(results)
    assert rc == 1


def test_print_scorecard_shows_fail_reason(capsys):
    results = [CaseResult("capl", "bad", False, "my specific reason")]
    print_scorecard(results, verbose=True)
    out = capsys.readouterr().out
    assert "my specific reason" in out


def test_print_scorecard_no_results(capsys):
    rc = print_scorecard([])
    assert rc == 1


# ---------------------------------------------------------------------------
# CLI via main()
# ---------------------------------------------------------------------------

def test_parity_cli_exits_zero_on_pass():
    from opensdv.main import main
    rc = main(["parity"])
    assert rc == 0


def test_parity_cli_verbose_flag():
    from opensdv.main import main
    rc = main(["parity", "--verbose"])
    assert rc == 0


def test_parity_cli_missing_corpus(tmp_path):
    from opensdv.main import main
    empty = tmp_path / "empty"
    empty.mkdir()
    rc = main(["parity", "--corpus", str(empty)])
    assert rc == 1
