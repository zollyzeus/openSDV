"""Cockpit IC frame viewer.

Pulls /tmp/ic_qnx_frame.raw (800x480 RGBX8888) from the QNX Cockpit guest
via SSH and displays it in a Tk window that auto-refreshes every 500ms.

Access path:
  Host → QNX hypervisor host (:2223) → Cockpit guest (192.168.10.2 :22)

Both hops use 'root' with no password (or the key passed via --key).

Usage:
    python3 ic_frame_viewer.py \\
        [--host 127.0.0.1] [--port 2223] \\
        [--cockpit 192.168.10.2] [--key ~/.ssh/sabre_lite_id_rsa] \\
        [--interval 0.5]

Requires: paramiko  (pip install paramiko)
          PIL/Pillow (pip install Pillow)
          tkinter   (usually ships with Python)
"""
import argparse, io, sys, threading, time
try:
    import paramiko
except ImportError:
    sys.exit("pip install paramiko")
try:
    from PIL import Image, ImageTk
except ImportError:
    sys.exit("pip install Pillow")
import tkinter as tk

WIDTH, HEIGHT = 800, 480
FRAME_PATH = "/tmp/ic_qnx_frame.raw"


def pull_frame(host_client: paramiko.SSHClient,
               cockpit_ip: str) -> Image.Image | None:
    """Pull frame via two-hop SSH: host → cockpit guest."""
    try:
        transport = host_client.get_transport()
        chan = transport.open_channel(
            "direct-tcpip", (cockpit_ip, 22), ("127.0.0.1", 0))
        cockpit = paramiko.SSHClient()
        cockpit.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cockpit.connect(cockpit_ip, sock=chan, username="root",
                        look_for_keys=True, allow_agent=False,
                        password="", timeout=3)
        _, stdout, _ = cockpit.exec_command(
            f"cat {FRAME_PATH} 2>/dev/null", timeout=3)
        raw = stdout.read()
        cockpit.close()
        chan.close()
        if len(raw) != WIDTH * HEIGHT * 4:
            return None
        return Image.frombuffer("RGBX", (WIDTH, HEIGHT), raw,
                                "raw", "RGBX", 0, 1).convert("RGB")
    except Exception:
        return None


class Viewer:
    def __init__(self, root: tk.Tk, args):
        self.root     = root
        self.args     = args
        self.interval = args.interval
        self.client   = None
        self.label    = tk.Label(root, bg="black")
        self.label.pack(expand=True, fill="both")
        self.status   = tk.Label(root, text="Connecting …",
                                 bg="#111", fg="#aaa",
                                 font=("monospace", 10))
        self.status.pack(fill="x")
        root.title("QNX Cockpit IC — live")
        root.geometry(f"{WIDTH}x{HEIGHT + 24}")
        self._photo = None
        threading.Thread(target=self._connect, daemon=True).start()

    def _connect(self):
        a = self.args
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kw = dict(username="root", look_for_keys=True,
                  allow_agent=False, password="", timeout=5)
        if a.key:
            kw["key_filename"] = a.key
        try:
            c.connect(a.host, port=a.port, **kw)
            self.client = c
            self.root.after(0, lambda: self.status.config(text="Connected — pulling frames …"))
            self.root.after(0, self._tick)
        except Exception as e:
            self.root.after(0, lambda: self.status.config(
                text=f"SSH connect failed: {e}"))

    def _tick(self):
        if self.client is None:
            return
        img = pull_frame(self.client, self.args.cockpit)
        if img:
            photo = ImageTk.PhotoImage(img)
            self._photo = photo  # keep reference
            self.label.config(image=photo)
            self.status.config(
                text=f"Frame pulled @ {time.strftime('%H:%M:%S')}")
        else:
            self.status.config(text="No frame yet (waiting for ic_qnx_screen …)")
        self.root.after(int(self.interval * 1000), self._tick)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host",     default="127.0.0.1",
                    help="QEMU host IP (SSH port forward host)")
    ap.add_argument("--port",     type=int, default=2223,
                    help="SSH port on QEMU host (forwards to QNX host :22)")
    ap.add_argument("--cockpit",  default="192.168.10.2",
                    help="Cockpit guest IP inside QNX hypervisor network")
    ap.add_argument("--key",      default=None,
                    help="Path to SSH private key (optional)")
    ap.add_argument("--interval", type=float, default=0.5,
                    help="Refresh interval in seconds")
    args = ap.parse_args()

    root = tk.Tk()
    Viewer(root, args)
    root.mainloop()


if __name__ == "__main__":
    main()
