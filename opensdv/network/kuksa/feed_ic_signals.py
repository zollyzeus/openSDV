#!/usr/bin/env python3
"""
feed_ic_signals.py — KUKSA Databroker → IC ECU UART bridge.

Subscribes to VSS paths in the KUKSA Databroker and forwards them to the
QEMU IC ECU's virtual UART socket in the openSDV wire protocol:

  V:<vehicle_speed> A:<actual_speed> S:<cc_state> B:<brake>
  P:<pid> T:<set_speed> H:<hu_cmd>
  D:<door_open> F:<fuel_low> L:<left_turn> R:<right_turn> X:<high_beam> N:<rpm>

Run after `docker compose up -d` or standalone:
  pip install kuksa-client
  python feed_ic_signals.py [--broker 127.0.0.1:55555] [--uart /tmp/cc_ic_uart.sock]
"""
import argparse
import json
import logging
import socket
import time

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger("kuksa-ic-bridge")

# VSS → wire-protocol field mapping
VSS_MAP = {
    "Vehicle.Speed":                                        ("V", float),
    "Vehicle.ADAS.CruiseControl.SpeedSet":                  ("T", float),
    "Vehicle.ADAS.CruiseControl.IsActive":                  ("_cc_active", bool),
    "Vehicle.Chassis.Brake.PedalPosition":                  ("B", lambda v: 1 if float(v) > 5 else 0),
    "Vehicle.Powertrain.CombustionEngine.Speed":            ("N", float),
    "Vehicle.Powertrain.FuelSystem.IsFuelLevelLow":         ("F", bool),
    "Vehicle.Body.Lights.DirectionIndicator.Left.IsSignaling":  ("L", bool),
    "Vehicle.Body.Lights.DirectionIndicator.Right.IsSignaling": ("R", bool),
    "Vehicle.Body.Lights.Beam.High.IsOn":                   ("X", bool),
    "Vehicle.Cabin.Door.Row1.DriverSide.IsOpen":            ("D", bool),
}

# Signal state (mutable)
state = {
    "V": 0.0,   # vehicle speed
    "A": 0.0,   # actual speed (same source for now; BCM owns V, CC owns A)
    "S": 0,     # cc_state: 0=INACTIVE 1=ACTIVE 2=OVERRIDE 3=FAULT 4=RESUME
    "B": 0,     # brake
    "P": 0.0,   # PID output
    "T": 0.0,   # set speed
    "H": "IDLE",
    "D": 0,     # door open
    "F": 0,     # fuel low
    "L": 0,     # left turn
    "R": 0,     # right turn
    "X": 0,     # high beam
    "N": 0.0,   # rpm
    "_cc_active": False,
    "Q": 0,     # dtc_active: polled from cc_diag_server status API :8766
}


def build_uart_line() -> str:
    return (
        f"V:{state['V']:.1f} A:{state['A']:.1f} "
        f"S:{state['S']} B:{state['B']} P:{state['P']:.1f} "
        f"T:{state['T']:.0f} H:{state['H']} "
        f"D:{state['D']} F:{state['F']} "
        f"L:{state['L']} R:{state['R']} X:{state['X']} N:{state['N']:.0f} "
        f"Q:{state['Q']}"
    )


def _poll_dtc_status(api_port: int = 8766):
    """Background thread: polls cc_diag_server status API every second for DTC active flag."""
    import threading
    def _loop():
        while True:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.5)
                s.connect(("127.0.0.1", api_port))
                s.sendall(b"GET /dtcs HTTP/1.0\r\n\r\n")
                resp = b""
                while True:
                    chunk = s.recv(1024)
                    if not chunk:
                        break
                    resp += chunk
                s.close()
                body = resp.split(b"\r\n\r\n", 1)[-1]
                dtcs = json.loads(body)
                state["Q"] = 1 if dtcs else 0
            except Exception:
                pass
            time.sleep(1.0)
    t = threading.Thread(target=_loop, daemon=True, name="dtc-poll")
    t.start()


class UartSock:
    """Non-blocking Unix socket writer with auto-reconnect."""

    def __init__(self, path: str):
        self.path = path
        self._sock = None

    def _connect(self):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(self.path)
            s.setblocking(False)
            self._sock = s
            log.info("Connected to IC UART socket %s", self.path)
        except (FileNotFoundError, ConnectionRefusedError) as e:
            log.debug("UART socket not ready (%s), retrying…", e)
            self._sock = None

    def send(self, line: str):
        if not self._sock:
            self._connect()
        if not self._sock:
            return
        try:
            self._sock.send((line + "\n").encode())
        except (BrokenPipeError, OSError):
            self._sock = None


def run_bridge(broker_addr: str, uart_path: str):
    try:
        from kuksa_client.grpc import VSSClient
        import kuksa_client
        log.info("kuksa-client %s", getattr(kuksa_client, '__version__', 'unknown'))
    except ImportError:
        log.error("kuksa-client not installed — pip install kuksa-client")
        return

    _poll_dtc_status()
    uart = UartSock(uart_path)
    host, port = broker_addr.rsplit(":", 1)

    log.info("Connecting to KUKSA Databroker at %s:%s …", host, port)
    while True:
        try:
            with VSSClient(host, int(port)) as client:
                log.info("Databroker connected — subscribing to %d VSS paths", len(VSS_MAP))

                for updates in client.subscribe_current_values(list(VSS_MAP.keys())):
                    for path, dp in updates.items():
                        if dp is None or dp.value is None:
                            continue
                        field, cast = VSS_MAP[path]
                        val = cast(dp.value)

                        # Derived signals
                        if field == "_cc_active":
                            state["_cc_active"] = val
                            state["S"] = 1 if val else 0
                        else:
                            state[field] = int(val) if isinstance(val, bool) else val
                            if field == "V":
                                state["A"] = state["V"]

                        line = build_uart_line()
                        log.info("UART → %s", line)
                        uart.send(line)

        except Exception as exc:
            log.warning("Databroker connection lost (%s) — retrying in 3 s…", exc)
            time.sleep(3)


def main():
    p = argparse.ArgumentParser(description="KUKSA → IC UART bridge")
    p.add_argument("--broker", default="127.0.0.1:55555",
                   help="KUKSA Databroker gRPC address (default: 127.0.0.1:55555)")
    p.add_argument("--uart", default="/tmp/cc_ic_uart.sock",
                   help="IC ECU UART Unix socket path (default: /tmp/cc_ic_uart.sock)")
    args = p.parse_args()
    run_bridge(args.broker, args.uart)


if __name__ == "__main__":
    main()
