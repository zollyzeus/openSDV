#!/usr/bin/env python3
"""Launch QEMU SIL, inject UART signals, grab framebuffer as PNG.

Always kills any existing qemu-system-arm before starting a fresh instance
so old renders never bleed into the capture.
"""
import socket, subprocess, time, struct, json, os, sys

ELF       = "/media/anand/WD BLACK/projects2/openSDV/use_cases/cruise_control/09_vecu/ic_display/ic_display.elf"
QMP_SOCK  = "/tmp/claude-1000/s/659732608218/scratchpad/ic_qmp3.sock"
UART_SOCK = "/tmp/claude-1000/s/659732608218/scratchpad/ic_uart3.sock"
RAW_OUT   = "/tmp/fb_figma.raw"
PNG_OUT   = "/tmp/claude-1000/s/659732608218/scratchpad/sil_hmi_figma.png"
FB_BASE   = 0x47100000
FB_SIZE   = 1920 * 720 * 4

# ── Kill any stale QEMU instance before starting ─────────────────────────────
subprocess.run(["pkill", "-f", "qemu-system-arm"], capture_output=True)
time.sleep(1)  # wait for process to die

for f in [QMP_SOCK, UART_SOCK, RAW_OUT]:
    try: os.unlink(f)
    except: pass

proc = subprocess.Popen([
    "qemu-system-arm",
    "-M", "virt,highmem=off", "-cpu", "cortex-a15", "-m", "128",
    "-kernel", ELF,
    "-device", "ramfb",
    "-display", "none",
    "-serial", "chardev:uart0",
    "-chardev", f"socket,id=uart0,path={UART_SOCK},server=on,wait=off",
    "-qmp", f"unix:{QMP_SOCK},server=on,wait=off",
    "-nographic",
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def wait_sock(path, timeout=15):
    for _ in range(timeout * 10):
        if os.path.exists(path): return True
        time.sleep(0.1)
    return False

print("Waiting for QEMU...")
assert wait_sock(QMP_SOCK), "QMP socket never appeared"
time.sleep(2)

# QMP handshake
qmp = socket.socket(socket.AF_UNIX)
qmp.connect(QMP_SOCK)
qmp.settimeout(5)
def qmp_recv():
    buf = b""
    while True:
        chunk = qmp.recv(4096)
        if not chunk: break
        buf += chunk
        try: return json.loads(buf)
        except: continue
def qmp_send(cmd, **kwargs):
    msg = json.dumps({"execute": cmd, "arguments": kwargs} if kwargs else {"execute": cmd})
    qmp.sendall(msg.encode())
    return qmp_recv()

qmp_recv()  # greeting
qmp_send("qmp_capabilities")

assert wait_sock(UART_SOCK, 10), "UART socket never appeared"
time.sleep(1)

# Send UART signals: speed=85, rpm=2500, all 6 new telltales active (tt_mask2=63), speed_limit=80
uart = socket.socket(socket.AF_UNIX)
uart.connect(UART_SOCK)
# tt_mask2 = 0x3F (all 6 bits set: ABS|ESC|TPMS|HSA|RearFog|FrontFog)
line = "V:85.0 N:2500 K:0 m:63 C:80\n"
uart.sendall(line.encode())
print(f"Sent UART: {line.strip()}")
time.sleep(5)  # wait for parse + 2 render ticks

# Grab framebuffer via QMP pmemsave
resp = qmp_send("pmemsave", val=FB_BASE, size=FB_SIZE, filename=RAW_OUT)
print("memsave:", resp)
time.sleep(1)

uart.close()
qmp.close()
proc.terminate()
proc.wait(timeout=5)

# Check raw
if not os.path.exists(RAW_OUT):
    print("ERROR: raw file not created"); sys.exit(1)
raw_sz = os.path.getsize(RAW_OUT)
print(f"Raw file: {raw_sz} bytes (expected {FB_SIZE})")

# Convert to PNG
with open(RAW_OUT, "rb") as f:
    raw = f.read(FB_SIZE)

# XRGB8888 (little-endian uint32): bytes stored as B,G,R,X → PNG needs R,G,B
import zlib
W, H = 1920, 720
rows = []
for y in range(H):
    row = bytearray()
    for x in range(W):
        i = (y * W + x) * 4
        b = raw[i]; g = raw[i+1]; r = raw[i+2]
        row += bytes([r, g, b])
    rows.append(row)

def png_chunk(tag, data):
    c = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", c)

ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
idat_raw = b"".join(b"\x00" + bytes(r) for r in rows)
idat = zlib.compress(idat_raw, 6)

with open(PNG_OUT, "wb") as f:
    f.write(b"\x89PNG\r\n\x1a\n")
    f.write(png_chunk(b"IHDR", ihdr))
    f.write(png_chunk(b"IDAT", idat))
    f.write(png_chunk(b"IEND", b""))

print(f"PNG saved: {PNG_OUT} ({os.path.getsize(PNG_OUT)} bytes)")

# Quick sanity: count non-background pixels
bg = (225, 225, 225)
nonbg = sum(1 for y in range(H) for x in range(W)
            if (raw[(y*W+x)*4+2], raw[(y*W+x)*4+1], raw[(y*W+x)*4]) != bg)
print(f"Non-background pixels: {nonbg:,}")
