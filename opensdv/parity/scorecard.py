"""Format and print the parity scorecard."""
from collections import defaultdict
from typing import Iterable

from opensdv.parity.runner import CaseResult

AREA_LABELS = {
    "capl": "CAPL",
    "dbc": "DBC / databases",
    "arxml": "ARXML / FIBEX",
    "logs": "Data & logs",
    "a2l": "A2L / CANape",
    "tests": "Test Feature Set",
}


def build_scorecard(results: Iterable[CaseResult]) -> dict:
    """Aggregate CaseResults into a scorecard dict."""
    by_area: dict[str, list] = defaultdict(list)
    for r in results:
        by_area[r.area].append(r)
    return dict(by_area)


def print_scorecard(results: Iterable[CaseResult], verbose: bool = False) -> int:
    """Print scorecard to stdout. Returns 0 if all pass, 1 if any fail."""
    scorecard = build_scorecard(results)
    if not scorecard:
        print("No corpus cases found.")
        return 1

    total_pass = total_fail = 0
    max_label = max((len(AREA_LABELS.get(a, a)) for a in scorecard), default=20)
    sep = "-" * (max_label + 22)

    print(sep)
    print(f"{'Area':<{max_label}}  {'Pass':>5}  {'Fail':>5}  {'Total':>6}")
    print(sep)

    for area, cases in sorted(scorecard.items()):
        passed = sum(1 for c in cases if c.passed)
        failed = len(cases) - passed
        total_pass += passed
        total_fail += failed
        label = AREA_LABELS.get(area, area)
        bar = _bar(passed, len(cases))
        print(f"{label:<{max_label}}  {passed:>5}  {failed:>5}  {len(cases):>6}  {bar}")

        if verbose or failed:
            for c in cases:
                if not c.passed or verbose:
                    status = "PASS" if c.passed else "FAIL"
                    suffix = f"  ({c.reason})" if not c.passed else ""
                    print(f"    [{status}] {c.name}{suffix}")

    print(sep)
    total = total_pass + total_fail
    pct = round(100 * total_pass / total) if total else 0
    print(f"{'TOTAL':<{max_label}}  {total_pass:>5}  {total_fail:>5}  {total:>6}  {pct}%")
    print(sep)

    return 0 if total_fail == 0 else 1


def _bar(passed, total, width=10):
    if total == 0:
        return ""
    filled = round(width * passed / total)
    pct = round(100 * passed / total)
    return f"[{'#' * filled}{'.' * (width - filled)}] {pct:3d}%"
