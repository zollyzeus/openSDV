"""JUnit XML writer for test unit verdicts. Standard library only.

Input is a list of units, one per test unit file:

    [{"name": "uds.py", "results": [{"name", "group", "verdict", "message", "duration_s"}, ...],
      "load_error": None}]

Each case becomes a <testcase>; pass has no child, fail gives <failure>, error gives <error>,
inconclusive gives <skipped reason="inconclusive">.
A unit with no cases gives one skipped testcase. A load error gives one errored testcase.
A case with requirement IDs gets <properties> with one <property name="requirement" value="..."/> each.
"""
import xml.etree.ElementTree as ET
from pathlib import Path


def _first_line(text):
    lines = (text or "").strip().splitlines()
    return lines[0] if lines else ""


def _cases(unit):
    """Yield (classname, name, requirements, verdict, message, duration) for every case of one unit."""
    if unit.get("load_error"):
        yield unit["name"], "load", [], "error", unit["load_error"], 0.0
        return
    if not unit.get("results"):
        yield unit["name"], "no test cases", [], "skipped", "no test cases in this file", 0.0
        return
    for r in unit["results"]:
        classname = f"{unit['name']}.{r.get('group') or 'Default'}"
        yield (classname, r["name"], list(r.get("requirements") or []), r["verdict"],
               r.get("message", ""), float(r.get("duration_s") or 0.0))


def build_junit_xml(units, suite_name="opensdv"):
    root = ET.Element("testsuites", name=suite_name)
    totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    total_time = 0.0
    for unit in units:
        suite = ET.SubElement(root, "testsuite", name=unit["name"])
        counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        suite_time = 0.0
        for classname, name, reqs, verdict, message, duration in _cases(unit):
            case = ET.SubElement(suite, "testcase", classname=classname, name=name, time=f"{duration:.4f}")
            if reqs:
                props = ET.SubElement(case, "properties")
                for req in reqs:
                    ET.SubElement(props, "property", name="requirement", value=req)
            counts["tests"] += 1
            suite_time += duration
            if verdict == "fail":
                counts["failures"] += 1
                ET.SubElement(case, "failure", message=_first_line(message) or "failed").text = message
            elif verdict == "error":
                counts["errors"] += 1
                ET.SubElement(case, "error", message=_first_line(message) or "error").text = message
            elif verdict in ("skipped", "inconclusive"):
                counts["skipped"] += 1
                reason = "inconclusive" if verdict == "inconclusive" else ""
                el = ET.SubElement(case, "skipped", message=message)
                if reason:
                    el.set("reason", reason)
        suite.attrib.update({k: str(v) for k, v in counts.items()}, time=f"{suite_time:.4f}")
        for k in totals:
            totals[k] += counts[k]
        total_time += suite_time
    root.attrib.update({k: str(v) for k, v in totals.items()}, time=f"{total_time:.4f}")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode")


def pipeline_report_to_junit(report):
    """Convert a pipeline report dict to the units list expected by build_junit_xml.

    Pipeline steps use status "pass" or "error"; both map to JUnit "pass"/"fail" respectively.
    """
    def _verdict(status):
        return "pass" if status == "pass" else "fail"

    results = [
        {"name": s["name"], "group": "Pipeline",
         "verdict": _verdict(s["status"]),
         "message": s.get("detail", ""),
         "duration_s": s.get("duration_s", 0.0)}
        for s in report.get("steps", [])
    ]
    return [{"name": report.get("name", "pipeline"), "results": results}]


def write_junit_xml(units, path, suite_name="opensdv"):
    body = build_junit_xml(units, suite_name)
    Path(path).write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n", encoding="utf-8")
