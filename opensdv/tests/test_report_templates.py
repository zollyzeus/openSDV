"""Report templates: the default Jinja2 layout renders the run, a custom template replaces it with the
same data, hostile values are escaped, and a bad template is rejected before a run starts."""
import json
import xml.etree.ElementTree as ET

import pytest

import opensdv.testing.reports as reports


def _report(**over):
    r = {"run_id": "abc123", "name": "Bench <1>", "started": 1_700_000_000.0, "duration_s": 1.5,
         "verdict": "fail",
         "steps": [{"name": "start CAN nodes", "status": "pass", "detail": "1 node(s) started", "duration_s": 0.1},
                   {"name": "boot vECU", "status": "error", "detail": "TimeoutError: <boom>", "duration_s": 3.0}],
         "tests": [{"script": "rpm.py", "status": "fail", "output": "RPM never exceeded 1000 rpm"}],
         "faults": [{"action": "drop", "id": 291}], "injector_stats": {"dropped": 4}}
    r.update(over)
    return r


def test_default_template_renders_the_run_layout():
    html = reports.render_html(_report())
    assert html.startswith("<!doctype html>")
    assert "V&amp;V run abc123: <span class=\"fail\">FAIL</span>" in html
    assert "Bench &lt;1&gt;" in html                      # autoescaped
    assert "<td>boot vECU</td><td class=\"error\">error</td>" in html
    assert "RPM never exceeded 1000 rpm" in html
    assert "&#34;action&#34;: &#34;drop&#34;" in html     # quotes escaped by autoescape, shown as text
    assert "<h2>Fault injection</h2>" in html


def test_custom_template_replaces_layout_with_same_data():
    custom = ("<h1>{{ name }} / {{ verdict|upper }}</h1>"
              "{% for s in steps %}[{{ s.name }}={{ s.status }}]{% endfor %}"
              "{{ tests[0].output }}")
    html = reports.render_html(_report(), custom)
    assert html == "<h1>Bench &lt;1&gt; / FAIL</h1>[start CAN nodes=pass][boot vECU=error]RPM never exceeded 1000 rpm"
    assert "<table>" not in html


def test_custom_template_cannot_reach_python_internals():
    # The sandbox refuses attribute walks such as __class__ and raises instead of returning them.
    with pytest.raises(Exception):
        reports.render_html(_report(), "{{ ''.__class__.__mro__ }}")


def test_bad_template_is_rejected_up_front():
    with pytest.raises(ValueError, match="report template line 1"):
        reports.check_template("{% for x in steps %}")


def test_write_uses_custom_template_for_html_and_keeps_bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path)
    reports.write("run1", _report(run_id="run1"), "", [], frames=[], template="CUSTOM-LAYOUT {{ run_id }}")
    assert (tmp_path / "run1" / "report.html").read_text() == "CUSTOM-LAYOUT run1"
    assert (tmp_path / "run1" / "report.pdf").read_bytes()[:5] == b"%PDF-"   # PDF stays fixed
    assert (tmp_path / "run1" / "bundle.zip").exists()


def test_write_without_template_is_the_default_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path)
    reports.write("run2", _report(run_id="run2"), "", [], frames=[])
    assert (tmp_path / "run2" / "report.html").read_text() == reports.render_html(_report(run_id="run2"))


def test_failing_custom_template_falls_back_with_a_banner(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path)
    # Compiles, but fails at render time: calling an undefined value is an error in the sandbox.
    reports.write("run3", _report(run_id="run3"), "", [], frames=[], template="{{ steps[0].nope() }}")
    page = (tmp_path / "run3" / "report.html").read_text()
    assert "Custom report template failed" in page and "<h2>Test scripts</h2>" in page


def test_pipeline_api_rejects_bad_template_before_running(tmp_path):
    from opensdv.web.app import create_app
    client = create_app().test_client()
    r = client.post("/api/v1/pipeline/run", json={"name": "x", "script_ids": ["nope"],
                                                  "report_template": "{% if %}"})
    assert r.status_code == 400 and "report template" in r.get_json()["error"]
    r = client.post("/api/v1/pipeline/run", json={"name": "x", "script_ids": ["nope"], "report_template": 5})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Round 20 A: named template store, plugin extension point, REST CRUD, render
# ---------------------------------------------------------------------------

def test_builtin_summary_template_renders_markdown(tmp_path, monkeypatch):
    """The built-in summary.md.j2 template is available by name and produces Markdown."""
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "tmpl")
    source = reports.get_template_source("summary.md")
    text = reports.render_text(_report(), source)
    assert "# V&V run abc123: FAIL" in text
    assert "| start CAN nodes |" in text
    assert "rpm.py" in text


def test_save_and_retrieve_named_template(tmp_path, monkeypatch):
    """save_template + get_template_source round-trip; list_templates includes user-uploaded templates."""
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "tmpl")
    reports.save_template("my-tmpl.html", "<b>{{ name }}</b>")
    assert reports.get_template_source("my-tmpl.html") == "<b>{{ name }}</b>"
    names = list(reports.list_templates())
    assert "my-tmpl.html" in names and "summary.md" in names


def test_save_template_rejects_bad_name_and_syntax(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "tmpl")
    with pytest.raises(ValueError, match="name"):
        reports.save_template("../bad", "ok")
    with pytest.raises(ValueError, match="report template"):
        reports.save_template("good.html", "{% for %}")


def test_delete_template_removes_user_template(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "tmpl")
    reports.save_template("del-me.html", "x")
    reports.delete_template("del-me.html")
    with pytest.raises(KeyError):
        reports.get_template_source("del-me.html")


def test_plugin_report_template_appears_in_list(tmp_path, monkeypatch):
    """A report_template registered via the plugin API shows up in list_templates()."""
    import copy
    from opensdv import plugins
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "tmpl")
    saved = copy.deepcopy(plugins.REGISTRY._points)
    try:
        plugins.register("report_template", "plugin-tmpl", "Hello {{ name }}")
        assert "plugin-tmpl" in reports.list_templates()
        result = reports.render_text(_report(), reports.get_template_source("plugin-tmpl"))
        assert result == "Hello Bench &lt;1&gt;"
    finally:
        plugins.REGISTRY._points = saved


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "USER_TEMPLATES_DIR", tmp_path / "api_tmpl")
    from opensdv.web.app import create_app
    return create_app().test_client()


def test_rest_list_templates_includes_builtins(api_client):
    r = api_client.get("/api/v1/reports/templates")
    assert r.status_code == 200
    names = r.get_json()["templates"]
    assert "summary.md" in names


def test_rest_upload_and_delete_template(api_client):
    r = api_client.post("/api/v1/reports/templates",
                        json={"name": "ci.html", "source": "<h1>{{ verdict }}</h1>"})
    assert r.status_code == 201
    assert api_client.get("/api/v1/reports/templates").get_json()["templates"].get("ci.html")
    d = api_client.delete("/api/v1/reports/templates/ci.html")
    assert d.status_code == 204
    assert "ci.html" not in api_client.get("/api/v1/reports/templates").get_json()["templates"]


def test_rest_delete_builtin_template_is_forbidden(api_client):
    r = api_client.delete("/api/v1/reports/templates/summary.md")
    assert r.status_code == 403


def test_rest_render_with_named_template(api_client, tmp_path, monkeypatch):
    """Upload a template, write a report.json, then GET /render returns the rendered text."""
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path / "reports")
    reports.write("run99", _report(run_id="run99"), "", [], frames=[])
    api_client.post("/api/v1/reports/templates",
                    json={"name": "ci-md.md", "source": "run={{ run_id }} verdict={{ verdict }}"})
    r = api_client.get("/api/v1/reports/run99/render?template=ci-md.md")
    assert r.status_code == 200
    assert "run=run99 verdict=fail" in r.get_data(as_text=True)
    assert "text/markdown" in r.content_type


def test_rest_render_unknown_template_returns_404(api_client, tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "REPORTS_DIR", tmp_path / "reports2")
    reports.write("run98", _report(run_id="run98"), "", [], frames=[])
    r = api_client.get("/api/v1/reports/run98/render?template=nope.html")
    assert r.status_code == 404


def test_rest_render_missing_run_returns_404(api_client):
    r = api_client.get("/api/v1/reports/noexist/render?template=summary.md")
    assert r.status_code == 404
