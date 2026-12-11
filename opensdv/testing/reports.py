"""Run reports: JSON and HTML summaries plus a zip bundle of all artifacts."""
import html
import json
import re
import time
import zipfile
from pathlib import Path

from opensdv.config import RUNTIME_DIR

REPORTS_DIR = RUNTIME_DIR / "reports"


def _dir(run_id):
    d = REPORTS_DIR / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def write(run_id, report, trace_asc: str, logs: list, frames=None, template=None):
    d = _dir(run_id)
    if frames is not None:
        from opensdv.core.blf import write_frames
        write_frames(d / "trace.blf", frames)
    (d / "report.json").write_text(json.dumps(report, indent=2))
    (d / "trace.asc").write_text(trace_asc)
    (d / "logs.json").write_text(json.dumps(logs, indent=2))
    (d / "report.html").write_text(_html_or_default(report, template))
    write_pdf(d / "report.pdf", report)
    try:
        write_docx(d / "report.docx", report)
        docx_name = "report.docx"
    except Exception:
        docx_name = None
    names = ["report.json", "report.html", "report.pdf"]
    if docx_name:
        names.append(docx_name)
    names += _write_plugin_reports(d, report)
    bundle = d / "bundle.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names + ["trace.asc", "trace.blf", "logs.json"]:
            z.write(d / name, arcname=name)
    _append_history(report)
    return bundle


def _write_plugin_reports(d, report):
    """Each `report_renderer` plugin writes report.<suffix>. A failing renderer leaves report.<name>.error.txt
    so the run's other outputs are still produced and the failure is visible in the bundle."""
    from opensdv import plugins
    written = []
    for name in plugins.list_names("report_renderer"):
        try:
            suffix, text = plugins.get("report_renderer", name)(report)
            if not re.fullmatch(r"[A-Za-z0-9]+", suffix):
                raise ValueError(f"report suffix {suffix!r} must be alphanumeric")
            fname = f"report.{suffix}"
        except Exception as e:
            fname = f"report.{name}.error.txt"
            text = f"report renderer {name!r} failed: {type(e).__name__}: {e}"
        (d / fname).write_text(text, encoding="utf-8")
        written.append(fname)
    return written


def _html_or_default(report, template):
    """A custom template that fails to render must not lose the run's report: fall back to the default
    layout and say why at the top of the page."""
    if template is None:
        return render_html(report)
    try:
        return render_html(report, template)
    except Exception as e:
        banner = f"<p class='error'>Custom report template failed ({html.escape(str(e))}); default layout used.</p>"
        return render_html(report).replace("<body>", "<body>" + banner, 1)


def write_docx(path: Path, report):
    """Write a .docx test report using python-docx (pip install python-docx)."""
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_COLOR_INDEX
    except ImportError:
        raise RuntimeError("python-docx is required for DOCX export: pip install python-docx") from None

    _VERDICT_COLORS = {
        "pass": RGBColor(0x15, 0x80, 0x3D),
        "fail": RGBColor(0xB9, 0x1C, 0x1C),
        "error": RGBColor(0x92, 0x40, 0x0E),
        "inconclusive": RGBColor(0xB4, 0x53, 0x09),
    }

    doc = Document()
    doc.add_heading(f"V&V Run {report['run_id']}", level=1)
    p = doc.add_paragraph()
    p.add_run("Verdict: ").bold = True
    run = p.add_run(report["verdict"].upper())
    run.bold = True
    run.font.color.rgb = _VERDICT_COLORS.get(report["verdict"], RGBColor(0, 0, 0))
    doc.add_paragraph(
        f"{report['name']}  ·  "
        f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(report['started']))}  ·  "
        f"{report['duration_s']} s"
    )
    doc.add_heading("Steps", level=2)
    tbl = doc.add_table(rows=1, cols=4)
    tbl.style = "Light List Accent 1"
    hdr = tbl.rows[0].cells
    for i, h in enumerate(["Step", "Status", "Duration (s)", "Detail"]):
        hdr[i].text = h
        hdr[i].paragraphs[0].runs[0].bold = True
    for s in report.get("steps", []):
        row = tbl.add_row().cells
        row[0].text = str(s.get("name", ""))
        row[1].text = str(s.get("verdict") or s.get("status") or "")
        row[2].text = str(s.get("duration_s", ""))
        row[3].text = str((s.get("detail") or "")[-300:])

    if report.get("tests"):
        doc.add_heading("Test scripts", level=2)
        stbl = doc.add_table(rows=1, cols=3)
        stbl.style = "Light List Accent 1"
        shdr = stbl.rows[0].cells
        for i, h in enumerate(["Script", "Status", "Output (tail)"]):
            shdr[i].text = h
            shdr[i].paragraphs[0].runs[0].bold = True
        for t in report["tests"]:
            row = stbl.add_row().cells
            row[0].text = str(t.get("script", ""))
            row[1].text = str(t.get("verdict") or t.get("status") or "")
            row[2].text = str((t.get("output") or "")[-400:])

    doc.save(str(path))


def write_pdf(path: Path, report):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()

    def mono(text):
        return Paragraph(html.escape(str(text or "-").strip() or "-").replace("\n", "<br/>"), styles["Code"])

    _vc = {"pass": "#15803d", "inconclusive": "#b45309"}
    verdict_color = colors.HexColor(_vc.get(report["verdict"], "#b91c1c"))
    story = [Paragraph(f"V&amp;V run {report['run_id']}: <font color='{verdict_color.hexval()}'>"
                       f"{report['verdict'].upper()}</font>", styles["Title"]),
             Paragraph(f"{report['name']} &middot; {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(report['started']))}"
                       f" &middot; {report['duration_s']} s", styles["Normal"]),
             Spacer(1, 12), Paragraph("Steps", styles["Heading2"])]
    rows = [["Step", "Status", "s", "Detail"]] + [
        [s["name"], s["status"], str(s.get("duration_s", "")), mono((s.get("detail") or "")[-300:])]
        for s in report["steps"]]
    story.append(_table(rows))
    story += [Spacer(1, 12), Paragraph("Test scripts", styles["Heading2"])]
    tests = [["Script", "Status", "Output (tail)"]] + [
        [t["script"], t["status"], mono((t["output"] or "")[-400:])] for t in report["tests"]]
    story.append(_table(tests if report["tests"] else [["Script", "Status", "Output"], ["none", "-", ""]]))
    story += [Spacer(1, 12), Paragraph("Fault injection", styles["Heading2"]),
              mono(json.dumps(report.get("faults", []), indent=2) + "\n" + json.dumps(report.get("injector_stats", {})))]
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
                            title=f"OpenSDV run {report['run_id']}")
    doc.build(story)


def _table(rows):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle
    t = Table(rows, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4e7ec")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def load(run_id, artifact):
    allowed = {"report.json", "report.html", "report.pdf", "report.docx",
               "trace.asc", "trace.blf", "logs.json", "bundle.zip"}
    plugin_output = re.fullmatch(r"report\.[A-Za-z0-9]+", artifact or "") or re.fullmatch(
        r"report\.[A-Za-z0-9_-]+\.error\.txt", artifact or "")
    if artifact not in allowed and not plugin_output:
        return None
    p = REPORTS_DIR / run_id / artifact
    return p if p.exists() else None


TEMPLATES_DIR = Path(__file__).parent / "templates"
DEFAULT_TEMPLATE = TEMPLATES_DIR / "report.html.j2"
USER_TEMPLATES_DIR = RUNTIME_DIR / "templates"

# Built-in templates served by name alongside user-uploaded ones.
_BUILTIN_NAMES = {"summary.md": "summary.md.j2"}


def save_template(name: str, source: str):
    """Persist a named Jinja2 template to RUNTIME_DIR/templates/<name>. Raises ValueError on bad syntax."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name):
        raise ValueError(f"template name {name!r} must be 1-80 alphanumeric/underscore/dot/dash characters")
    check_template(source)
    USER_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    (USER_TEMPLATES_DIR / name).write_text(source, encoding="utf-8")


def delete_template(name: str):
    """Remove a user-uploaded named template. No-op if the name does not exist."""
    p = USER_TEMPLATES_DIR / name
    if p.exists():
        p.unlink()


def list_templates() -> dict:
    """Return {name: source} for all available named templates (built-ins + user-uploaded + plugins)."""
    from opensdv import plugins
    result = {}
    for bname, fname in _BUILTIN_NAMES.items():
        result[bname] = (TEMPLATES_DIR / fname).read_text(encoding="utf-8")
    if USER_TEMPLATES_DIR.exists():
        for p in sorted(USER_TEMPLATES_DIR.iterdir()):
            if p.is_file():
                result[p.name] = p.read_text(encoding="utf-8")
    for pname in plugins.list_names("report_template"):
        result[pname] = plugins.get("report_template", pname)
    return result


def get_template_source(name: str) -> str:
    """Return the Jinja2 source for a named template, or raise KeyError if not found."""
    templates = list_templates()
    if name not in templates:
        raise KeyError(f"no template named {name!r}; available: {sorted(templates)}")
    return templates[name]


def render_text(report, template: str) -> str:
    """Render a report dict with any Jinja2 template (HTML or plain text). Uses the same context as render_html."""
    check_template(template)
    context = {"report": report, "run_id": report["run_id"], "name": report["name"],
               "verdict": report["verdict"], "duration_s": report["duration_s"],
               "started_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(report["started"])),
               "steps": report["steps"], "tests": report["tests"],
               "faults_json": json.dumps(report.get("faults", []), indent=2)}
    return _env().from_string(template).render(**context)


def _env():
    from jinja2.sandbox import SandboxedEnvironment
    # Sandboxed and autoescaped: a template supplied over the API cannot reach Python internals,
    # and report values appear as text, not markup.
    return SandboxedEnvironment(autoescape=True)


def check_template(source):
    """Raise ValueError if a custom report template does not compile."""
    from jinja2 import TemplateSyntaxError
    try:
        _env().parse(source)
    except TemplateSyntaxError as e:
        raise ValueError(f"report template line {e.lineno}: {e.message}")


def render_html(report, template=None):
    """HTML for one run. `template` is Jinja2 source for a custom layout; None uses the default template.

    Variables: report (the full report dict), run_id, name, verdict, started_text, duration_s, steps,
    tests, faults_json (the fault rules as indented JSON text)."""
    source = template if template is not None else DEFAULT_TEMPLATE.read_text(encoding="utf-8")
    check_template(source)
    context = {"report": report, "run_id": report["run_id"], "name": report["name"],
               "verdict": report["verdict"], "duration_s": report["duration_s"],
               "started_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(report["started"])),
               "steps": report["steps"], "tests": report["tests"],
               "faults_json": json.dumps(report.get("faults", []), indent=2)}
    return _env().from_string(source).render(**context)


def _append_history(report):
    """Append a one-line summary of this run to REPORTS_DIR/history.jsonl."""
    entry = {
        "run_id": report.get("run_id", ""),
        "name": report.get("name", ""),
        "verdict": report.get("verdict", ""),
        "started": report.get("started", 0),
        "duration_s": report.get("duration_s", 0),
        "steps_total": len(report.get("steps", [])),
        "steps_pass": sum(1 for s in report.get("steps", []) if s.get("status") == "pass"),
    }
    history_path = REPORTS_DIR / "history.jsonl"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    with history_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def get_history(last_n: int = 50) -> list:
    """Return a list of the most recent run summaries (newest last), up to last_n entries.

    Each entry is a dict with run_id, name, verdict, started, duration_s,
    steps_total, steps_pass. Returns an empty list if no history exists.
    """
    history_path = REPORTS_DIR / "history.jsonl"
    if not history_path.exists():
        return []
    lines = history_path.read_text(encoding="utf-8").splitlines()
    entries = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries[-last_n:]


def new_id():
    import uuid
    return uuid.uuid4().hex[:10]
