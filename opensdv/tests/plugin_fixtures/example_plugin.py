"""Example openSDV plugin: one file that wires all three extension points.

Drop it into RUNTIME_DIR/plugins/ (or copy it there) and restart the platform.
"""
from opensdv.plugins import register


def parse_signal_csv(text):
    """import_format "signal-csv": a signal list (one signal per row) to DBC text.
    Header: message_id,message_name,signal_name,start_bit,bit_length,factor,offset,unit
    Signals are little-endian (Intel) and unsigned."""
    messages = {}
    for line in text.splitlines()[1:]:
        if not line.strip():
            continue
        mid, mname, sname, start, length, factor, offset, unit = [c.strip() for c in line.split(",")]
        messages.setdefault((int(mid), mname), []).append(
            f' SG_ {sname} : {start}|{length}@1+ ({factor},{offset}) [0|0] "{unit}" Vector__XXX')
    out = ['VERSION ""', "", "BU_: Vector__XXX", ""]
    for (mid, mname), sigs in messages.items():
        out.append(f"BO_ {mid} {mname}: 8 Vector__XXX")
        out += sigs
        out.append("")
    return "\n".join(out)


def render_markdown(report):
    """report_renderer "markdown": the run as a Markdown document. Returns (file suffix, text)."""
    lines = [f"# V&V run {report['run_id']}: {report['verdict'].upper()}", "",
             f"{report['name']} · {report['duration_s']} s", "", "## Steps", "",
             "| Step | Status | Detail |", "| --- | --- | --- |"]
    lines += [f"| {s['name']} | {s['status']} | {(s.get('detail') or '').replace('|', '/')} |"
              for s in report["steps"]]
    lines += ["", "## Test scripts", ""]
    lines += [f"- `{t['script']}`: {t['status']}" for t in report["tests"]] or ["- none"]
    return "md", "\n".join(lines) + "\n"


def rpm_to_kmh(rpm, gear_ratio=1.0, tyre_m=2.0):
    """testkit_function: vehicle speed from engine speed, for test scripts."""
    return rpm / gear_ratio * tyre_m * 0.06


register("import_format", "signal-csv", parse_signal_csv)
register("report_renderer", "markdown", render_markdown)
register("testkit_function", "rpm_to_kmh", rpm_to_kmh)
