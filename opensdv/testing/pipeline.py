"""V&V pipeline: one request boots a vECU, drives the bus, runs test scripts and produces a report.

Steps: load DBCs -> start CAN nodes -> inject faults -> boot vECU (wait for its UART marker) ->
run scripts -> stop everything -> write report and artifacts.

When run as a background job, `ctx` (a JobContext from opensdv.testing.jobs) receives progress at each
step and is checked for cancellation between steps. A cancel raises JobCancelled after the cleanup in
`finally`, so no report is written for a cancelled run.
"""
import time
import uuid

import opensdv.testing.reports as reports
from opensdv.core.faults import INJECTOR
from opensdv.testing.jobs import NULL_CONTEXT


def run(spec, *, vecu_manager, registry, scripts, trace, log, dbcs, signals, base_url, ctx=NULL_CONTEXT):
    """spec["report_template"], if given, is Jinja2 source for the HTML report (see reports.render_html)."""
    run_id = uuid.uuid4().hex[:10]
    started = time.time()
    steps, tests, vecu, nodes_created = [], [], None, []
    # Planned steps (the report is the last one) give the progress percentage.
    planned = len(spec.get("dbc_ids", [])) + 2 + (1 if spec.get("vecu") else 0) + len(spec.get("script_ids", [])) + 1
    done = [0]

    def pct():
        return int(100 * done[0] / planned)

    def step(name, fn):
        ctx.check_cancelled()
        ctx.progress(pct(), name)
        t0 = time.time()
        try:
            status, detail = fn()
        except Exception as e:  # a failing step is recorded, the pipeline still writes its report
            status, detail = "error", f"{type(e).__name__}: {e}"
        steps.append({"name": name, "status": status, "detail": detail,
                      "duration_s": round(time.time() - t0, 3)})
        log.add(f"[{run_id}] {name}: {status}", level="INFO" if status == "pass" else "ERROR", source="pipeline")
        done[0] += 1
        return status

    signals.clear()  # each run starts from a clean signal state
    try:
        for dbc_id in spec.get("dbc_ids", []):
            if dbcs.databases.get(dbc_id) is None:
                step(f"database {dbc_id}", lambda: ("error", "unknown DBC id"))

        def start_nodes():
            for n in spec.get("can_nodes", []):
                node = registry.create(n.get("name", "ECU"), n.get("tx_messages"), n.get("role", "ECU"))
                node.start()
                nodes_created.append(node.id)
            return "pass", f"{len(nodes_created)} node(s) started"
        step("start CAN nodes", start_nodes)

        def inject():
            INJECTOR.set_rules(spec.get("faults", []))
            return "pass", f"{len(INJECTOR.rules)} fault rule(s) active"
        step("fault injection", inject)

        if spec.get("vecu"):
            vspec = spec["vecu"]

            def boot():
                nonlocal vecu
                vecu = vecu_manager.create(vspec.get("name", "vECU"), vspec.get("platform", "MCU"),
                                           vspec["binary_id"], vspec.get("config"))
                vecu_manager.start(vecu.id)
                marker = vspec.get("expect_uart")
                if not marker:
                    return "pass", "booted"
                deadline = time.time() + vspec.get("boot_timeout", 30)
                while time.time() < deadline:
                    ctx.check_cancelled()
                    lines = vecu.uart.tail(500) if vecu.uart else []
                    if any(marker in l["text"] for l in lines):
                        return "pass", f"boot marker '{marker}' seen"
                    time.sleep(0.5)
                raise TimeoutError(f"boot marker '{marker}' not seen within {vspec.get('boot_timeout', 30)} s")
            step("boot vECU", boot)

        for sid in spec.get("script_ids", []):
            def run_test(sid=sid):
                rec = scripts.run(sid, base_url=base_url)
                tests.append(rec)
                return rec["status"], rec["output"][-500:]
            step(f"test script {scripts.scripts.get(sid, {}).get('name', sid)}", run_test)
    finally:
        INJECTOR.clear()
        for nid in nodes_created:
            node = registry.get(nid)
            if node:
                node.stop()
                registry.delete(nid)
        if vecu:
            vecu_manager.stop(vecu.id)

    all_steps = [s["status"] for s in steps]
    verdict = "pass" if steps and all(s == "pass" for s in all_steps) else "fail"
    report = {"run_id": run_id, "name": spec.get("name", "V&V run"), "started": started,
              "duration_s": round(time.time() - started, 3), "verdict": verdict, "steps": steps,
              "tests": tests, "faults": spec.get("faults", []), "injector_stats": dict(INJECTOR.stats)}
    ctx.check_cancelled()
    ctx.progress(pct(), "writing report")
    frames = trace.tail(100000)
    bundle = reports.write(run_id, report, _asc(frames), log.query(limit=5000), frames=frames,
                           template=spec.get("report_template"))
    report["bundle"] = str(bundle)
    done[0] += 1
    return report


def _asc(frames):
    lines = ["date " + time.strftime("%a %b %d %H:%M:%S %Y", time.localtime()),
             "base hex  timestamps absolute", "internal events logged"]
    t0 = frames[0]["time"] if frames else 0.0
    for f in frames:
        data = " ".join(f["data"][i:i + 2].upper() for i in range(0, len(f["data"]), 2))
        lines.append(f"{f['time'] - t0:.6f} 1  {f['id']:X}  Rx   d {len(f['data']) // 2} {data}")
    return "\n".join(lines) + "\n"
