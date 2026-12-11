"""Requirement coverage REST API.

  GET  /api/v1/coverage/latest         — the most recent saved coverage report
  GET  /api/v1/coverage/history        — last N reports (default 20, up to 50 via ?limit=N)
  GET  /api/v1/coverage/summary        — aggregated summary (Round 124)
  GET  /api/v1/coverage/by-tag         — coverage grouped by tag (Round 124)
"""
from flask import Blueprint, jsonify, request

from opensdv.auth import require_role
from opensdv.testing.coverage import get_store

bp = Blueprint("coverage", __name__, url_prefix="/api/v1/coverage")


@bp.get("/latest")
def latest():
    report = get_store().latest()
    if report is None:
        return jsonify({"error": "no coverage report yet — run: python3 -m opensdv test <project> --coverage"}), 404
    return jsonify(report)


@bp.get("/history")
@require_role("viewer")
def history():
    try:
        limit = min(int(request.args.get("limit", 20)), 50)
    except ValueError:
        return jsonify({"error": "limit must be an integer"}), 400
    return jsonify({"history": get_store().history(limit=limit)})


# ── Round 124: Coverage report REST ────────────────────────────────────────────

@bp.get("/summary")
@require_role("viewer")
def coverage_summary():
    """Return a top-level pass/fail/skip/total summary from the latest report."""
    report = get_store().latest()
    if report is None:
        return jsonify({"error": "no coverage report yet"}), 404
    reqs = report.get("requirements", [])
    total = len(reqs)
    passed = sum(1 for r in reqs if r.get("status") == "pass")
    failed = sum(1 for r in reqs if r.get("status") == "fail")
    skipped = sum(1 for r in reqs if r.get("status") == "skip")
    untested = total - passed - failed - skipped
    pct = round(passed / total * 100, 1) if total else 0
    return jsonify({
        "total": total, "passed": passed, "failed": failed,
        "skipped": skipped, "untested": untested, "pass_pct": pct,
        "timestamp": report.get("timestamp"),
    })


@bp.get("/by-tag")
@require_role("viewer")
def coverage_by_tag():
    """Return coverage grouped by requirement tag."""
    report = get_store().latest()
    if report is None:
        return jsonify({"error": "no coverage report yet"}), 404
    by_tag = {}
    for req in report.get("requirements", []):
        for tag in req.get("tags", ["untagged"]):
            by_tag.setdefault(tag, {"pass": 0, "fail": 0, "skip": 0, "total": 0})
            by_tag[tag]["total"] += 1
            status = req.get("status", "untested")
            if status in by_tag[tag]:
                by_tag[tag][status] += 1
    return jsonify({"by_tag": by_tag, "tag_count": len(by_tag)})
