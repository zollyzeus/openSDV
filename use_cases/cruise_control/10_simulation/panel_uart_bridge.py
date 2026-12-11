"""Panel → ic_display UART bridge.

Reads VehicleSpeed, CCActive, TargetSpeed, BrakePedal from openSDV sysvars
every 100 ms and forwards them as UART text to the ic_display QEMU window.

Usage:
    python3 panel_uart_bridge.py [--server http://127.0.0.1:9100] \
                                  [--token TOKEN] \
                                  [--socket /tmp/cc_ic_uart.sock]
"""
import argparse, socket, time, urllib.request, json, sys

UART_FMT = "V:{speed:.2f} A:{speed:.2f} S:{state} B:{brake} P:0.00 T:{target:.0f} H:{hmi}\n"

def get_sysvars(server, token):
    req = urllib.request.Request(
        f"{server}/api/v1/sysvars",
        headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(req, timeout=2) as r:
        data = json.load(r)
    sv = data.get("sysvars", {})
    def v(name, default=0):
        return sv[name]["value"] if name in sv else default
    return {
        "speed":  float(v("VehicleSpeed", 0)),
        "state":  int(v("CCActive", 0)),
        "brake":  int(v("BrakePedal", 0)),
        "target": float(v("TargetSpeed", 0)),
        "hmi":    "IDLE",
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:9100")
    ap.add_argument("--token", required=True)
    ap.add_argument("--socket", default="/tmp/cc_ic_uart.sock")
    ap.add_argument("--interval", type=float, default=0.1)
    args = ap.parse_args()

    print(f"Connecting to UART socket {args.socket} ...")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(args.socket)
    print("Connected. Bridging sysvars → ic_display UART (Ctrl-C to stop)")

    last_vals = {}
    while True:
        try:
            vals = get_sysvars(args.server, args.token)
            if vals != last_vals:
                line = UART_FMT.format(**vals)
                sock.sendall(line.encode())
                last_vals = vals
                print(f"\r{line.strip()}", end="", flush=True)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"\nError: {e}", file=sys.stderr)
        time.sleep(args.interval)

    sock.close()
    print("\nDone.")

if __name__ == "__main__":
    main()
