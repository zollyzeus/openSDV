"""Parameterized Test Table (PTT) runner — Vector vTestStudio PTT equivalent.

Each row in a table is a dict of inputs + expected values. A single test function
is called once per row; its verdict and actual return value are recorded per row.

Usage::

    from opensdv.testing.ptt import ParameterizedTestTable, parametrize

    # Decorator style:
    @parametrize(table=[
        {"speed": 0,  "cc_state": 0, "expected": False},
        {"speed": 30, "cc_state": 1, "expected": True},
        {"speed": 25, "cc_state": 1, "expected": False},
    ])
    def test_cc_active(speed, cc_state, expected):
        actual = speed >= 30 and cc_state == 1
        assert actual == expected, f"speed={speed} cc={cc_state}: got {actual}"

    result = test_cc_active()   # run all rows

    # Class style:
    table = ParameterizedTestTable(test_cc_active.fn, rows=[...])
    result = table.run()

Each result dict is compatible with opensdv.testing.units' format (name, group,
verdict, message, duration_s, requirements) so it can be fed directly to the
JUnit writer or HTML report.
"""
import time
import traceback
from opensdv.testing.units import Inconclusive


def _run_row(fn, row: dict, idx: int) -> dict:
    """Execute fn(**row) and return a single result dict."""
    t0 = time.time()
    name = f"row_{idx+1}[{', '.join(f'{k}={v!r}' for k, v in row.items())}]"
    try:
        fn(**row)
        verdict, message = "pass", ""
    except Inconclusive as e:
        verdict, message = "inconclusive", str(e) or "inconclusive"
    except (AssertionError, Exception) as e:
        from opensdv.testkit import ExpectationFailed
        if isinstance(e, (AssertionError, ExpectationFailed)):
            verdict, message = "fail", str(e)
        else:
            verdict = "error"
            message = f"{type(e).__name__}: {e}\n" + traceback.format_exc(limit=2)
    return {
        "name": name,
        "group": f"PTT:{fn.__name__}",
        "verdict": verdict,
        "message": message,
        "requirements": [],
        "duration_s": round(time.time() - t0, 4),
        "row": dict(row),
    }


class ParameterizedTestTable:
    """Run one test function against a table of input rows."""

    def __init__(self, fn, rows: list):
        self.fn = fn
        self.rows = rows

    def run(self) -> dict:
        """Execute all rows; return a units-compatible summary dict."""
        results = [_run_row(self.fn, row, i) for i, row in enumerate(self.rows)]
        counts = {v: sum(1 for r in results if r["verdict"] == v)
                  for v in ("pass", "fail", "error", "inconclusive")}
        counts["total"] = len(results)
        if counts["fail"] > 0 or counts["error"] > 0:
            overall = "fail"
        elif counts["inconclusive"] > 0:
            overall = "inconclusive"
        else:
            overall = "pass" if results else "fail"
        counts["verdict"] = overall
        return {"name": self.fn.__name__, "results": results, "summary": counts}


def parametrize(table: list):
    """Decorator: wraps a test function so calling it runs all rows and returns the PTT result."""
    def deco(fn):
        ptt = ParameterizedTestTable(fn, table)

        def wrapper():
            return ptt.run()
        wrapper.__name__ = fn.__name__
        wrapper.fn = fn   # expose original for direct use
        wrapper.ptt = ptt
        return wrapper
    return deco
