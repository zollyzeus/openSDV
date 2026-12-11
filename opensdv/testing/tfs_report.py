"""TFS test report writers: HTML and JUnit XML from CAPL TFS run results.

Input is a list of result dicts as returned by capl_tfs.run_all():
  [{"name": str, "verdict": str, "message": str, "steps": [...], "duration_s": float}, ...]

Each step dict: {"id": str, "verdict": "pass"|"fail"|"warning"|"comment"|"error", "message": str}
"""
import html as _html
import time
import xml.etree.ElementTree as ET
from pathlib import Path


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

_CSS = """
body { font-family: system-ui, sans-serif; margin: 0; padding: 1.5rem 2rem;
       background: #f8f9fa; color: #212529; }
h1 { font-size: 1.4rem; margin-bottom: 1rem; }
.summary { display: flex; gap: 1.5rem; margin-bottom: 1.5rem; }
.badge { padding: .3rem .8rem; border-radius: 4px; font-weight: 600; font-size: .9rem; }
.pass  { background: #d1f5d3; color: #0a5a0d; }
.fail  { background: #ffd6d6; color: #7a0000; }
.error { background: #ffe8cc; color: #7a3300; }
table { border-collapse: collapse; width: 100%; background: #fff; border-radius: 6px;
        box-shadow: 0 1px 3px rgba(0,0,0,.12); }
th { background: #343a40; color: #fff; text-align: left; padding: .6rem 1rem; font-size: .85rem; }
td { padding: .55rem 1rem; border-bottom: 1px solid #e9ecef; font-size: .9rem; vertical-align: top; }
tr:last-child td { border-bottom: none; }
.v-pass    { color: #0a5a0d; font-weight: 600; }
.v-fail    { color: #7a0000; font-weight: 600; }
.v-error   { color: #7a3300; font-weight: 600; }
.v-warning { color: #7a5500; font-weight: 600; }
.v-comment { color: #555; }
.steps { margin-top: .4rem; padding-left: 1rem; border-left: 3px solid #dee2e6;
         font-size: .82rem; color: #495057; }
.steps li { margin-bottom: .2rem; }
"""

_VERDICT_CLASS = {"pass": "v-pass", "fail": "v-fail", "error": "v-error",
                  "warning": "v-warning", "comment": "v-comment"}


def _esc(s):
    return _html.escape(str(s or ""))


def build_html_report(results: list, suite_name: str = "CAPL Test Feature Set") -> str:
    total = len(results)
    n_pass = sum(1 for r in results if r["verdict"] == "pass")
    n_fail = sum(1 for r in results if r["verdict"] == "fail")
    n_err = sum(1 for r in results if r["verdict"] == "error")
    overall = "pass" if n_fail == 0 and n_err == 0 and total > 0 else "fail"
    ts = time.strftime("%Y-%m-%d %H:%M:%S")

    rows = []
    for r in results:
        vc = _VERDICT_CLASS.get(r["verdict"], "v-comment")
        steps_html = ""
        if r.get("steps"):
            items = "".join(
                f'<li><span class="{_VERDICT_CLASS.get(s["verdict"], "")}">[ {_esc(s["verdict"].upper())} ]'
                f"</span> <b>{_esc(s['id'])}</b> — {_esc(s['message'])}</li>"
                for s in r["steps"]
            )
            steps_html = f'<ul class="steps">{items}</ul>'
        dur = f"{float(r.get('duration_s', 0)):.3f}s"
        rows.append(
            f'<tr><td>{_esc(r["name"])}</td>'
            f'<td class="{vc}">{_esc(r["verdict"].upper())}</td>'
            f"<td>{_esc(r.get('message', ''))}{steps_html}</td>"
            f"<td>{dur}</td></tr>"
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(suite_name)}</title>
<style>{_CSS}</style></head>
<body>
<h1>{_esc(suite_name)}</h1>
<p style="color:#6c757d;font-size:.85rem">{_esc(ts)}</p>
<div class="summary">
  <span class="badge {overall}">Overall: {'PASS' if overall == 'pass' else 'FAIL'}</span>
  <span class="badge pass">Pass: {n_pass}</span>
  <span class="badge fail">Fail: {n_fail}</span>
  <span class="badge error">Error: {n_err}</span>
  <span>Total: {total}</span>
</div>
<table>
<thead><tr><th>Test Case</th><th>Verdict</th><th>Details</th><th>Time</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</body></html>"""


def write_html_report(results: list, path, suite_name: str = "CAPL Test Feature Set"):
    Path(path).write_text(build_html_report(results, suite_name), encoding="utf-8")


# ---------------------------------------------------------------------------
# JUnit XML
# ---------------------------------------------------------------------------

def build_junit_xml(results: list, suite_name: str = "CAPL TFS") -> str:
    root = ET.Element("testsuites", name=suite_name)
    suite = ET.SubElement(root, "testsuite", name=suite_name)
    n_pass = n_fail = n_err = 0
    total_time = 0.0
    for r in results:
        dur = float(r.get("duration_s", 0))
        total_time += dur
        case = ET.SubElement(suite, "testcase", classname=suite_name,
                             name=r["name"], time=f"{dur:.4f}")
        v = r["verdict"]
        if v == "fail":
            n_fail += 1
            ET.SubElement(case, "failure", message=r.get("message", "failed")).text = r.get("message", "")
        elif v == "error":
            n_err += 1
            ET.SubElement(case, "error", message=r.get("message", "error")).text = r.get("message", "")
        else:
            n_pass += 1
        if r.get("steps"):
            props = ET.SubElement(case, "properties")
            for s in r["steps"]:
                ET.SubElement(props, "property", name=f"step_{s['id']}", value=s["message"])
    suite.attrib.update(tests=str(n_pass + n_fail + n_err),
                        failures=str(n_fail), errors=str(n_err), time=f"{total_time:.4f}")
    root.attrib.update(tests=str(n_pass + n_fail + n_err),
                       failures=str(n_fail), errors=str(n_err), time=f"{total_time:.4f}")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode")


def write_junit_xml(results: list, path, suite_name: str = "CAPL TFS"):
    body = build_junit_xml(results, suite_name)
    Path(path).write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n", encoding="utf-8")
