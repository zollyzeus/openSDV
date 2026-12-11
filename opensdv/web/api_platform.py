"""Cloud Virtual Platform REST API (binaries and virtual ECUs)."""
import io
from flask import Blueprint, Response, request, send_file
from opensdv.auth import require_role

from opensdv.targets.vecu import VEcuManager
from opensdv.targets.fmu import DEFAULT_FMI_VERSION, FmuExporter
from opensdv.core.channels import describe_tap_network
from opensdv.core.rtsched import rt
from opensdv.runstate import state as run_state
from opensdv.runtime import registry

bp = Blueprint("platform_api", __name__, url_prefix="/api/v1")
manager = VEcuManager()


def _persist():
    run_state.save(manager, registry)


@bp.get("/binaries")
def list_binaries():
    return {"binaries": manager.store.list()}


@bp.post("/binaries")
def upload_binary():
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    load_address = int(request.form.get("load_address", "0"), 0)
    try:
        record = manager.store.add(f.filename, f.read(), load_address)
    except (ValueError, RuntimeError, UnicodeDecodeError) as e:
        return {"error": str(e)}, 400
    return record, 201


@bp.get("/vecu")
def list_vecu():
    return {"vecus": [e.to_dict() for e in manager.ecus.values()]}


@bp.post("/vecu")
@require_role("tester")
def create_vecu():
    body = request.get_json(silent=True) or {}
    try:
        ecu = manager.create(body.get("name", "vECU"), body.get("platform", "MCU"),
                             body.get("binary_id", ""), body.get("config"),
                             auto_start=bool(body.get("auto_start", False)))
    except (ValueError, KeyError) as e:
        return {"error": str(e)}, 400
    _persist()
    return ecu.to_dict(), 201


@bp.put("/vecu/<ecu_id>/auto-start")
@require_role("admin")
def set_vecu_auto_start(ecu_id):
    """Body {"auto_start": true|false}. A vECU with auto_start that was running before a restart is started again."""
    body = request.get_json(silent=True) or {}
    if not isinstance(body.get("auto_start"), bool):
        return {"error": "body must be {\"auto_start\": true|false}"}, 400
    try:
        ecu = manager.set_auto_start(ecu_id, body["auto_start"])
    except KeyError:
        return {"error": "unknown vECU"}, 404
    _persist()
    return ecu.to_dict(), 200


@bp.get("/platform/running-state")
def running_state():
    return run_state.describe(), 200



@bp.post("/vecu/<ecu_id>/start")
@require_role("tester")
def start_vecu(ecu_id):
    try:
        ecu = manager.start(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (ValueError, RuntimeError) as e:
        _persist()
        return {"error": str(e)}, 409
    _persist()
    return ecu.to_dict(), 200


@bp.post("/vecu/<ecu_id>/stop")
@require_role("tester")
def stop_vecu(ecu_id):
    try:
        ecu = manager.stop(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    run_state.forget(ecu_id)
    _persist()
    return ecu.to_dict(), 200


@bp.post("/vecu/<ecu_id>/reset")
@require_role("tester")
def reset_vecu(ecu_id):
    """Trigger a hard reset of the guest VM (MPU/QEMU only)."""
    try:
        manager.reset(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409
    return {"reset": ecu_id}, 200


@bp.delete("/vecu/<ecu_id>")
@require_role("tester")
def delete_vecu(ecu_id):
    run_state.forget(ecu_id)
    deleted = manager.delete(ecu_id)
    _persist()
    return ({"deleted": ecu_id}, 200) if deleted else ({"error": "unknown vECU"}, 404)


@bp.get("/vecu/<ecu_id>/uart")
def uart(ecu_id):
    try:
        ecu = manager._get(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    limit = request.args.get("limit", 200, type=int)
    lines = ecu.uart.tail(limit) if ecu.uart else []
    stats = ecu.uart.stats if ecu.uart else {"bytes_per_s": 0.0, "lines_per_s": 0.0, "last_line_age_s": None}
    return {"lines": lines, "stats": stats}, 200


@bp.post("/vecu/<ecu_id>/uart/send")
def uart_send(ecu_id):
    """Inject bytes into the vECU's UART, as an external device on the RX pin would. Body:
    {"text": "..."} (UTF-8) or {"data_hex": "..."} (raw bytes)."""
    body = request.get_json(silent=True) or {}
    if "data_hex" in body:
        try:
            data = bytes.fromhex(body["data_hex"])
        except ValueError as e:
            return {"error": f"bad data_hex: {e}"}, 400
    elif "text" in body:
        data = str(body["text"]).encode("utf-8")
    else:
        return {"error": "provide 'text' or 'data_hex'"}, 400
    try:
        manager.uart_send(ecu_id, data)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409
    return {"sent_bytes": len(data)}, 200


@bp.get("/vecu/<ecu_id>/screen.png")
def screen(ecu_id):
    try:
        png = manager.screen(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404
    if png is None:
        return {"error": "no display frame (target not running or no framebuffer)"}, 404
    return Response(png, mimetype="image/png", headers={"Cache-Control": "no-store"})


@bp.get("/vecu/<ecu_id>/time")
def get_time(ecu_id):
    try:
        return manager.time_state(ecu_id), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/time")
def set_time(ecu_id):
    body = request.get_json(silent=True) or {}
    try:
        return manager.set_time(ecu_id, body.get("mode", "free"), body.get("factor")), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/time/step")
def step_time(ecu_id):
    body = request.get_json(silent=True) or {}
    try:
        return manager.step_time(ecu_id, body.get("seconds", 0.1)), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/vars/<name>")
def get_variable(ecu_id, name):
    try:
        return manager.read_variable(ecu_id, name, request.args.get("type")), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/vars/<name>")
def put_variable(ecu_id, name):
    body = request.get_json(silent=True) or {}
    try:
        return manager.write_variable(ecu_id, name, body.get("type", "u32"), body["value"]), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError, TypeError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/vars/<name>/drive")
@require_role("tester")
def drive_variable(ecu_id, name):
    """Write any variable (including MEASUREMENTs) directly via GDB memory write.

    Used for MPU peripheral stimulus: inject sensor readings, ADC values or any
    RAM location. Body: {"value": <number>, "type": "u32"}.
    """
    body = request.get_json(silent=True) or {}
    try:
        return manager.drive_variable(ecu_id, name, body.get("type", "u32"), body["value"]), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError, TypeError) as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/uart/command")
@require_role("tester")
def uart_command(ecu_id):
    """Send a UART command to the firmware and wait for a response line.

    Body: {"cmd": "<command string>", "timeout": 2.0}.
    Returns: {"command": "...", "response": "<firmware reply>"}.
    """
    body = request.get_json(silent=True) or {}
    cmd = body.get("cmd")
    if not cmd:
        return {"error": "body must include 'cmd'"}, 400
    try:
        return manager.uart_command(ecu_id, cmd, timeout=float(body.get("timeout", 2.0))), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/dio")
def get_dio(ecu_id):
    try:
        return {"ports": manager.dio_state(ecu_id)}, 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/dio/<port>/<int:pin>")
def drive_dio(ecu_id, port, pin):
    body = request.get_json(silent=True) or {}
    try:
        regs = manager.drive_input(ecu_id, port.upper(), pin, int(body.get("value", 0)))
        return {"port": port.upper(), "pin": pin, "input": f"0x{regs['idr']:04X}",
                "output": f"0x{regs['odr']:04X}"}, 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/adc")
def get_adc(ecu_id):
    try:
        return manager.adc_state(ecu_id), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/adc/<int:channel>")
def drive_adc(ecu_id, channel):
    """Stimulate an ADC input. Body: {"millivolts": 0..3300}. Returns the state after the stimulus."""
    body = request.get_json(silent=True) or {}
    if "millivolts" not in body:
        return {"error": "missing 'millivolts'"}, 400
    try:
        state = manager.adc_drive(ecu_id, channel, body["millivolts"])
        return {"channel": channel, "millivolts": float(body["millivolts"]),
                "raw": state["channels"][channel]["raw"], "passes": state["passes"]}, 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError, TypeError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/pwm/<int:channel>")
def get_pwm(ecu_id, channel):
    """Programmed PWM waveform of TIM2 channel 1..4 (period and duty from the timer registers)."""
    try:
        return manager.pwm_state(ecu_id, channel), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/spi/<int:bus>")
def get_spi(ecu_id, bus):
    """SPI controller registers (bus 1..3). For SPI2, also the firmware's last transaction (tx, rx, rounds)."""
    try:
        return manager.spi_state(ecu_id, bus), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/spi/<int:bus>")
def drive_spi(ecu_id, bus):
    """Run one SPI2 transaction with the slave answering `response` (up to 4 bytes, 0..255 each).
    Body: {"response": [0x11, 0x22]}. Returns the state after the transaction."""
    body = request.get_json(silent=True) or {}
    if "response" not in body:
        return {"error": "missing 'response'"}, 400
    try:
        return manager.spi_drive(ecu_id, bus, body["response"]), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError, TypeError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/i2c")
def get_i2c(ecu_id):
    """The last I2C transaction of the firmware (samples/stm32l552_i2c): address, bytes, outcome."""
    try:
        return manager.i2c_state(ecu_id), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/i2c/<int:address>")
def drive_i2c(ecu_id, address):
    """Run one master transaction to `address` (7-bit, decimal in the URL: 80 is 0x50).
    Body: {"response": [0..2 bytes]} (optional).

    The slave at 0x50 answers with `response`; other addresses have no device and NACK. Returns the state after it."""
    body = request.get_json(silent=True) or {}
    response = body.get("response", [])
    if not isinstance(response, list):
        return {"error": "'response' must be a list of byte values"}, 400
    try:
        return manager.i2c_drive(ecu_id, address, response), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError, TypeError) as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/a2l")
def upload_a2l(ecu_id):
    f = request.files.get("file")
    if f is None:
        return {"error": "missing 'file'"}, 400
    try:
        return manager.load_a2l(ecu_id, f.read().decode("utf-8", errors="strict")), 201
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except UnicodeDecodeError as e:
        return {"error": f"A2L is not text: {e}"}, 400


@bp.post("/vecu/<ecu_id>/xcp")
def start_xcp(ecu_id):
    body = request.get_json(silent=True) or {}
    try:
        periods = body.get("event_periods_ms")
        periods = {int(k): float(v) for k, v in periods.items()} if periods else None
        return manager.start_xcp(ecu_id, int(body.get("port", 0)), periods), 201
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.delete("/vecu/<ecu_id>/xcp")
def stop_xcp(ecu_id):
    try:
        return manager.stop_xcp(ecu_id), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404


# ---- XCP master endpoints -------------------------------------------------------

@bp.post("/vecu/<ecu_id>/xcp/master")
@require_role("tester")
def xcp_master_connect(ecu_id):
    """Connect an XcpMaster to this vECU's XCP server (starts the server if not running)."""
    try:
        return manager.xcp_master_connect(ecu_id), 201
    except KeyError:
        return {"error": "unknown vECU"}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.delete("/vecu/<ecu_id>/xcp/master")
@require_role("tester")
def xcp_master_disconnect(ecu_id):
    try:
        return manager.xcp_master_disconnect(ecu_id), 200
    except KeyError:
        return {"error": "unknown vECU"}, 404


@bp.get("/vecu/<ecu_id>/xcp/master/variables/<name>")
@require_role("viewer")
def xcp_master_read(ecu_id, name):
    """Read one A2L variable by name over XCP."""
    try:
        return manager.xcp_master_read(ecu_id, name), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.put("/vecu/<ecu_id>/xcp/master/variables/<name>")
@require_role("tester")
def xcp_master_write(ecu_id, name):
    """Write one A2L CHARACTERISTIC by name over XCP. Body: {"value": <number>}."""
    body = request.get_json(silent=True) or {}
    if "value" not in body:
        return {"error": "missing 'value'"}, 400
    try:
        return manager.xcp_master_write(ecu_id, name, body["value"]), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/xcp/master/clock")
@require_role("viewer")
def xcp_master_clock(ecu_id):
    """Return the XCP slave's DAQ clock in microseconds (GET_DAQ_CLOCK)."""
    try:
        return manager.xcp_master_clock(ecu_id), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/xcp/master/daq")
@require_role("tester")
def xcp_daq_setup(ecu_id):
    """Configure and start one DAQ list.

    Body: {"vars": ["name", ...], "event": 0, "prescaler": 1, "timestamp": false}
    When timestamp=true the ECU appends a 4-byte µs capture time to each DTO; samples
    will include a ts_us field with the ECU-side timestamp.
    """
    body = request.get_json(silent=True) or {}
    var_names = body.get("vars", [])
    if not var_names:
        return {"error": "missing 'vars' list"}, 400
    try:
        return manager.xcp_daq_setup(ecu_id, var_names,
                                     event=int(body.get("event", 0)),
                                     prescaler=int(body.get("prescaler", 1)),
                                     timestamp=bool(body.get("timestamp", False))), 201
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/xcp/master/daq/<int:list_id>/samples")
@require_role("viewer")
def xcp_daq_samples(ecu_id, list_id):
    """Drain and return accumulated DTO samples for a DAQ list."""
    try:
        return manager.xcp_daq_samples(ecu_id, list_id), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.delete("/vecu/<ecu_id>/xcp/master/daq/<int:list_id>")
@require_role("tester")
def xcp_daq_stop(ecu_id, list_id):
    """Stop a DAQ list and remove it."""
    try:
        return manager.xcp_daq_stop(ecu_id, list_id), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.post("/vecu/<ecu_id>/xcp/master/stim")
@require_role("tester")
def xcp_stim_start(ecu_id):
    """Start a periodic STIM task.

    Raw mode (PID already allocated): {"pid": <int>, "data": "<hex>", "period_ms": 20}

    Name mode (auto-allocates STIM list): {"names": ["setpoint"], "values": {"setpoint": 1234},
                                           "period_ms": 20}

    Returns {"task": "<name>", "pid": ..., "period_ms": ...}. Pass task name to DELETE to stop.
    """
    body = request.get_json(silent=True) or {}
    period_ms = int(body.get("period_ms", 20))
    names = body.get("names")
    if names is not None:
        try:
            return manager.xcp_stim_setup(ecu_id, names,
                                          values=body.get("values", {}),
                                          period_ms=period_ms), 201
        except KeyError as e:
            return {"error": str(e)}, 404
        except (RuntimeError, ValueError) as e:
            return {"error": str(e)}, 409
    pid = body.get("pid")
    data = body.get("data")
    if pid is None or data is None:
        return {"error": "body must include 'pid' and 'data', or 'names' and 'values'"}, 400
    try:
        return manager.xcp_stim_start(ecu_id, pid, data, period_ms=period_ms), 201
    except KeyError as e:
        return {"error": str(e)}, 404
    except (RuntimeError, ValueError) as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/xcp/master/stim")
def xcp_stim_list(ecu_id):
    """List active periodic STIM tasks for this vECU. Returns {"tasks": [{"name": ..., "pid": ...}, ...]}."""
    try:
        ecu = manager._get(ecu_id)
    except KeyError as e:
        return {"error": str(e)}, 404
    tasks = [{"name": t, "pid": pid} for t, pid in ecu.xcp_stim_tasks.items()]
    return {"ecu_id": ecu_id, "tasks": tasks}, 200


@bp.delete("/vecu/<ecu_id>/xcp/master/stim/<task_name>")
@require_role("tester")
def xcp_stim_stop(ecu_id, task_name):
    """Stop a periodic STIM task by its task name."""
    try:
        return manager.xcp_stim_stop(ecu_id, task_name), 200
    except KeyError as e:
        return {"error": str(e)}, 404
    except RuntimeError as e:
        return {"error": str(e)}, 409


@bp.get("/vecu/<ecu_id>/fmu/variables")
def list_fmu_variables(ecu_id):
    """List variables available for FMU export."""
    try:
        ecu = manager._get(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404

    fmi_version = request.args.get("fmi_version", DEFAULT_FMI_VERSION)
    try:
        exporter = FmuExporter(ecu, manager, base_url=request.host_url, fmi_version=fmi_version)
    except ValueError as e:
        return {"error": str(e)}, 400
    return {
        "ecu_id": ecu_id,
        "ecu_name": ecu.name,
        "fmi_version": fmi_version,
        "variables": [
            {
                "name": v["name"],
                "type": v["type"],
                "kind": v["kind"],
                "direction": "input" if v["is_input"] else "output",
                "source": v["source"]
            }
            for v in exporter.variables
        ]
    }, 200


@bp.post("/vecu/<ecu_id>/export/fmu")
def export_fmu(ecu_id):
    """Export vECU as an FMI 2.0 (default) or FMI 3.0 co-simulation FMU. Query: fmi_version=2.0|3.0.

    The FMU calls back into this server (request.host_url) for every co-simulation step."""
    try:
        ecu = manager._get(ecu_id)
    except KeyError:
        return {"error": "unknown vECU"}, 404

    fmi_version = request.args.get("fmi_version", DEFAULT_FMI_VERSION)
    try:
        exporter = FmuExporter(ecu, manager, base_url=request.host_url, fmi_version=fmi_version)
    except ValueError as e:
        return {"error": str(e)}, 400
    try:
        fmu_bytes = exporter.export()
        filename = f"{exporter.model_name}_fmi{fmi_version.replace('.', '')}.fmu"
        return send_file(
            io.BytesIO(fmu_bytes),
            mimetype="application/zip",
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        return {"error": f"FMU export failed: {str(e)}"}, 409


@bp.get("/platform/network")
def get_network_status():
    """Query TAP devices, bridge, and Ethernet networking status."""
    return describe_tap_network(), 200


@bp.get("/platform/rt-tick")
def get_rt_tick():
    """The real-time tick's own health: rate, jitter, and per-task run/overrun/error counts.
    This is the platform's scheduler, the way an RTOS exposes its own tick statistics."""
    return rt.stats(), 200
