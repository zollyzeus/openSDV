"""Requirement coverage: which requirement IDs have a passing test case, which only have failing ones,
and which are not referenced by any test case at all.

Input is the same unit shape as opensdv.testing.junit:
    [{"name": "uds.py", "results": [{"name", "verdict", "requirements": [...]}, ...], "load_error": None}]

A requirement is "covered" when at least one referencing case passed, "failing" when it is referenced
but no referencing case passed, and "untested" when no case references it. Pass `requirement_ids` to
report on a fixed list (e.g. from a requirements export); IDs that tests reference but that are not in
the list are reported as "unknown". Without a list, the report covers every ID the tests reference.

CSV import: load_requirements_csv(path) reads a CSV whose first column is the requirement ID (header
optional; any column named "id" or "req_id" is used when present, else column 0). A second column
"title" is preserved as metadata but not required.

Persistence: CoverageStore appends each run's report to a JSONL file (one JSON object per line) so
coverage history survives service restarts and can be queried by a REST endpoint.
"""
import csv
import datetime
import json
import os
from pathlib import Path


def load_requirements_csv(path):
    """Return a list of requirement ID strings from a CSV file.

    Accepts:
    - A CSV with a header row containing a column named "id", "req_id", or "requirement_id"
      (case-insensitive). If no such column exists, column 0 is used.
    - A CSV with no header row (first cell of first row treated as an ID if it looks like a
      requirement ID, otherwise a header row is assumed and skipped).
    """
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return []
        id_col = 0
        lower = [h.strip().lower() for h in header]
        for candidate in ("id", "req_id", "requirement_id", "requirement"):
            if candidate in lower:
                id_col = lower.index(candidate)
                break
        else:
            # No recognised header — treat first row as data if it looks like an ID, else skip it
            first = header[id_col].strip() if header else ""
            if first:
                rows.append(first)
        for row in reader:
            if row and row[id_col].strip():
                rows.append(row[id_col].strip())
    return rows


def build_coverage(units, requirement_ids=None):
    refs = {}
    for unit in units:
        for r in unit.get("results") or []:
            for req in r.get("requirements") or []:
                refs.setdefault(req, []).append({"unit": unit["name"], "case": r["name"], "verdict": r["verdict"]})
    wanted = list(dict.fromkeys(requirement_ids)) if requirement_ids is not None else sorted(refs)
    rows = []
    for req in wanted:
        tests = refs.get(req, [])
        if any(t["verdict"] == "pass" for t in tests):
            status = "covered"
        elif tests:
            status = "failing"
        else:
            status = "untested"
        rows.append({"id": req, "status": status, "tests": tests})
    unknown = sorted(set(refs) - set(wanted)) if requirement_ids is not None else []
    summary = {s: sum(1 for r in rows if r["status"] == s) for s in ("covered", "failing", "untested")}
    summary["total"] = len(rows)
    return {"requirements": rows, "unknown": unknown, "summary": summary}


_DEFAULT_STORE_DIR = Path(os.environ.get("OPENSDV_RUNTIME",
                                         Path.home() / ".local/share/opensdv")) / "coverage"


class CoverageStore:
    """Append-only store for coverage reports. Each save() writes one JSON line to history.jsonl
    and overwrites latest.json. Both files are created on first write."""

    def __init__(self, store_dir=None):
        self._dir = Path(store_dir) if store_dir else _DEFAULT_STORE_DIR

    def _ensure(self):
        self._dir.mkdir(parents=True, exist_ok=True)

    def save(self, report, project_name=None, run_id=None):
        """Persist a coverage report. Returns the entry written."""
        self._ensure()
        entry = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "project": project_name or "",
            "run_id": run_id or "",
            "summary": report["summary"],
            "requirements": report["requirements"],
            "unknown": report.get("unknown", []),
        }
        with open(self._dir / "history.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        with open(self._dir / "latest.json", "w", encoding="utf-8") as f:
            json.dump(entry, f, indent=2)
        return entry

    def latest(self):
        """Return the most recent saved report, or None if none exists."""
        p = self._dir / "latest.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def history(self, limit=50):
        """Return up to `limit` recent entries, newest first."""
        p = self._dir / "history.jsonl"
        if not p.exists():
            return []
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        result = []
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                result.append(json.loads(line))
            except json.JSONDecodeError:
                continue
            if len(result) >= limit:
                break
        return result


# Module-level singleton used by the REST API and the CLI runner.
_store = None


def get_store():
    global _store
    if _store is None:
        _store = CoverageStore()
    return _store
