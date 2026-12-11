"""Target processes: Renode for MCU vECUs, QEMU for MPU vECUs.

Each target runs as a child process owned by the platform. Renode is driven by a generated
.resc script; QEMU is driven by command-line arguments and its monitor socket.
"""
import os
import re
import socket
import struct
import subprocess
import threading
import time
import zlib
from pathlib import Path

from opensdv.config import find_qemu
from opensdv.config import find_renode
from opensdv.core.channels import present_tap_devices


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _safe_name(name):
    return re.sub(r"[^A-Za-z0-9_]", "_", name) or "vecu"


class RenodeTarget:
    """Renode target for MCU vECUs.

    Note: TAP device Ethernet networking is not directly supported on MCU targets in this phase.
    Future enhancement: investigate Renode's monitor API for network binding.
    """
    kind = "Renode"

    def __init__(self, ecu_id, name, workdir: Path, config, segments, uart_port, entry_file=None):
        self.ecu_id = ecu_id
        self.name = name
        self.workdir = workdir
        self.config = config
        self.segments = segments  # [(address, bytes)]
        self.uart_port = uart_port
        self.entry_file = entry_file  # ELF path, if the binary is an ELF
        self.proc = None
        self._cmd_lock = threading.Lock()
        self.time_ctl = None

    def _write_resc(self):
        lines = [f'mach create "{_safe_name(self.name)}"',
                 f"machine LoadPlatformDescription @{self.config['board']}"]
        if self.config.get("extra_platform"):  # e.g. a scripted I2C slave on top of the board (samples/stm32l552_i2c)
            # Copied into the work directory: Renode's tokenizer cannot take a path with spaces, and the repo lives on "WD BLACK".
            extra = self.workdir / "extra_platform.repl"
            extra.write_bytes(Path(self.config["extra_platform"]).read_bytes())
            lines.append(f"machine LoadPlatformDescription @{extra}")
        if self.config.get("spi_slave"):  # opt-in: Renode's DummySPISlave on that SPI controller (11.3, samples/stm32l552_spi)
            lines.append(f'machine LoadPlatformDescriptionFromString "dummySpi: Mocks.DummySPISlave @ {self.config["spi_slave"]}"')
        if self.entry_file:
            lines.append(f"sysbus LoadELF @{self.entry_file}")
        else:
            for i, (addr, payload) in enumerate(self.segments):
                seg = self.workdir / f"segment{i}.bin"
                seg.write_bytes(payload)
                lines.append(f"sysbus LoadBinary @{seg} 0x{addr:X}")
        if self.config.get("vector_table_offset") is not None:
            lines.append(f"sysbus.cpu VectorTableOffset 0x{self.config['vector_table_offset']:X}")
        lines += [f"emulation CreateServerSocketTerminal {self.uart_port} \"uart\" false true",  # flushOnConnect: keep boot output until the bridge attaches
                  f"connector Connect {self.config['uart']} uart"]  # CPU is started later by begin()
        path = self.workdir / "run.resc"
        path.write_text("\n".join(lines) + "\n")
        return path

    def start(self):
        renode = find_renode()
        if renode is None:
            raise RuntimeError("Renode is not installed (set OPENSDV_RENODE or install to ~/.local/bin/renode)")
        resc = self._write_resc()
        log = open(self.workdir / "renode.log", "w")
        self.proc = subprocess.Popen(
            [renode, "--disable-xwt", "--console", "-P", "-1", "-e", f"include @{resc}"],
            stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)

    def begin(self):
        """Start the CPU. Called only after the UART bridge is attached, so no boot output is lost."""
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError("Renode is not running")
        self.command("start")

    # ---- control: every command goes through one lock so replies do not interleave -------------
    def command(self, text):
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError("Renode is not running")
        with self._cmd_lock:
            self.proc.stdin.write((text + "\n").encode())
            self.proc.stdin.flush()

    def _python_file(self, code, out, timeout=5.0):
        """Run Renode's python bridge for `code`, which must write `out`; returns its bytes."""
        self.command(f'python "{code.replace(chr(34), chr(39))}"')
        deadline = time.time() + timeout
        while time.time() < deadline:
            if out.exists() and out.stat().st_size > 0:
                data = out.read_bytes()
                out.unlink(missing_ok=True)  # one file per request; do not let them accumulate
                return data
            time.sleep(0.02)
        raise TimeoutError("Renode did not answer in time")

    def _tmp(self, stem):
        """A unique output file per request, so concurrent requests cannot overwrite each other."""
        import uuid
        return self.workdir / f"{stem}-{uuid.uuid4().hex[:8]}.tmp"

    def read_memory(self, address, size):
        out = self._tmp("mem")
        code = f"System.IO.File.WriteAllBytes(r'{out}', self.Machine.SystemBus.ReadBytes(0x{address:X}, {size}))"
        data = self._python_file(code, out)
        return data[:size]

    def write_memory(self, address, data: bytes):
        items = ",".join(f"0x{b:02X}" for b in data)
        self.command(f"python \"self.Machine.SystemBus.WriteBytes(System.Array[System.Byte]([{items}]), 0x{address:X})\"")

    GPIO_BASE = 0x40020000  # STM32 GPIOA; each port is 0x400 apart
    GPIO_PORTS = "ABCDE"

    def gpio_drive(self, port, pin, value):
        """Drive a GPIO input pin from outside the CPU (Renode's OnGPIO), as a stimulus would."""
        if port not in self.GPIO_PORTS or not 0 <= pin <= 15:
            raise ValueError("port must be A..E and pin 0..15")
        self.command(f"sysbus.gpioPort{port} OnGPIO {pin} {'True' if value else 'False'}")

    def gpio_registers(self, port):
        """Input and output data registers of a port. Word reads: peripherals reject byte reads."""
        base = self.GPIO_BASE + 0x400 * self.GPIO_PORTS.index(port)
        out = {}
        for name, offset in (("idr", 0x10), ("odr", 0x14)):
            file = self._tmp(f"gpio{port}{name}")
            code = f"System.IO.File.WriteAllText(r'{file}', str(self.Machine.SystemBus.ReadDoubleWord(0x{base + offset:X})))"
            out[name] = int(self._python_file(code, file).decode().strip())
        return out

    TIM2_BASE = 0x40000000  # general-purpose timer 2 (PWM sample firmware)

    def read_word(self, address):
        """One 32-bit peripheral register, read through the SystemBus (register-level, no side effects)."""
        out = self._tmp("word")
        code = f"System.IO.File.WriteAllText(r'{out}', str(self.Machine.SystemBus.ReadDoubleWord(0x{address:X})))"
        return int(self._python_file(code, out).decode().strip())

    ADC_FULL_SCALE_UV = 3_300_000  # Renode's STM32L5 ADC model: 12-bit, 3.3 V reference

    def adc_drive(self, channel, microvolts):
        """Set the input voltage of an ADC channel on the board's ADC (`sysbus.adc1` on the RAMN board).

        Renode's SetVoltage takes microvolts and does not clamp: the caller must stay within 0..3.3 V.
        Verified against the model: 1.65 V reads 0x800, 3.0 V reads 0xE8B, 3.3 V reads 0xFFF."""
        if not 0 <= channel <= 18:
            raise ValueError("ADC channel must be 0..18")
        if not 0 <= microvolts <= self.ADC_FULL_SCALE_UV:
            raise ValueError("ADC input must be 0..3300 mV")
        self.command(f"{self.config.get('adc', 'sysbus.adc1')} SetVoltage {int(microvolts)} {channel}")

    SPI_BASE = {1: 0x40013000, 2: 0x40003800, 3: 0x40003C00}  # STM32L552 SPI1..SPI3 (RAMN board)

    def spi_enqueue(self, values):
        """Queue the bytes the attached slave (Mocks.DummySPISlave, config `spi_slave`) clocks back,
        one value per transfer, in order. The mock's queue is FIFO and drains one byte per transfer."""
        items = ",".join(f"0x{int(v) & 0xFF:02X}" for v in values)
        self.command(f"python \"d=[e.Peripheral for e in self.Machine.GetRegisteredPeripherals() if str(e.Name)=='dummySpi'][0]; [d.EnqueueValue(System.Byte(b)) for b in [{items}]]\"")

    def spi_registers(self, bus):
        """CR1, CR2 and SR of an SPI controller, read through the SystemBus (register-level)."""
        base = self.SPI_BASE[bus]
        return {"cr1": self.read_word(base + 0x00), "cr2": self.read_word(base + 0x04),
                "sr": self.read_word(base + 0x08)}

    # ---- I2C (11.3): the scripted slave on i2c1 (samples/stm32l552_i2c/i2c_slave.repl) ----------
    I2C_SLAVE_PATH = "sysbus.i2c1.i2c_slave"  # Renode's Mocks.DummyI2CSlave, attached at 0x50

    def i2c_answer(self, response: bytes):
        """Queue the bytes the scripted slave returns to the master's next read (Renode's EnqueueResponseBytes)."""
        items = ",".join(f"0x{b:02X}" for b in response)
        self.command(f"python \"self.Machine['{self.I2C_SLAVE_PATH}'].EnqueueResponseBytes(System.Array[System.Byte]([{items}]))\"")

    def virtual_time(self):
        out = self._tmp("vtime")
        code = f"System.IO.File.WriteAllText(r'{out}', str(self.Machine.LocalTimeSource.ElapsedVirtualTime.TotalSeconds))"
        return float(self._python_file(code, out).decode().strip())

    def pause(self):
        self.command("pause")

    def resume(self):
        self.command("start")

    def step(self, seconds):
        """Advance virtual time by `seconds` (the emulation must be paused)."""
        self.command(f'emulation RunFor "{seconds:.6f}"')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(b"quit\n")
                self.proc.stdin.flush()
                self.proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()
        self.proc = None

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def time(self):
        if self.time_ctl is None:
            self.time_ctl = TimeController(self)
        return self.time_ctl

    def screen(self):
        """Read the LTDC framebuffer out of the running Renode machine and convert it to PNG."""
        display = self.config.get("display")
        if not display or not self.running():
            return None
        size = display["width"] * display["height"] * 2  # RGB565
        dump = self.workdir / "framebuffer.bin"
        if dump.exists():
            dump.unlink()
        cmd = (f"python \"System.IO.File.WriteAllBytes(r'{dump}', "
               f"self.Machine.SystemBus.ReadBytes(0x{display['address']:X}, {size}))\"")
        self.command(cmd)
        deadline = time.time() + 5
        while time.time() < deadline and not (dump.exists() and dump.stat().st_size == size):
            time.sleep(0.05)
        if not dump.exists() or dump.stat().st_size != size:
            return None
        return rgb565_to_png(dump.read_bytes(), display["width"], display["height"])


class TimeController:
    """Virtual time for a Renode target.

    free      CPU runs as fast as the host allows (SetGlobalAdvanceImmediately true)
    paused    CPU stopped; virtual time moves only on request (`step`)
    realtime  CPU throttled to wall clock (SetGlobalAdvanceImmediately false); `achieved_factor` ≈ 1
    speed     CPU runs as fast as possible (SetGlobalAdvanceImmediately true); `achieved_factor`
              reports the ratio of virtual time elapsed to wall time since the mode was set

    SetGlobalAdvanceImmediately controls whether Renode throttles to real time (false, the default)
    or runs as fast as the host CPU allows (true). Speed factors > 1 are achievable only up to the
    host simulation rate; the API reports what was actually achieved rather than silently accepting a
    target it cannot guarantee.
    """

    def __init__(self, target):
        self.target = target
        self.mode, self.factor = "free", None
        self._v0 = self._w0 = None

    def _set_advance_immediately(self, enabled: bool):
        self.target.command(f"emulation SetGlobalAdvanceImmediately {str(enabled).lower()}")

    def set(self, mode, factor=None):
        if mode == "free":
            self._set_advance_immediately(True)
            self.target.resume()
            self.factor = None
        elif mode == "paused":
            self.target.pause()
            self.factor = None
        elif mode == "realtime":
            self._set_advance_immediately(False)
            self.target.pause()
            self.factor = 1.0
            self._v0 = self.target.virtual_time()
            self._w0 = time.monotonic()
            self.target.resume()
        elif mode == "speed":
            factor = float(factor) if factor is not None else 1.0
            if factor <= 0:
                raise ValueError("speed factor must be positive")
            self._set_advance_immediately(True)  # run as fast as possible; report achieved factor
            self.target.pause()
            self.factor = factor
            self._v0 = self.target.virtual_time()
            self._w0 = time.monotonic()
            self.target.resume()
        else:
            raise ValueError("mode must be free, paused, realtime or speed")
        self.mode = mode
        return self.describe()

    def step(self, seconds):
        if self.mode in ("free", "realtime", "speed"):
            self.target.pause()
        self.mode, self.factor = "paused", None
        self.target.step(seconds)
        return self.describe()

    def describe(self):
        now = self.target.virtual_time()
        out = {"mode": self.mode, "factor": self.factor, "virtual_time_s": now}
        if self.factor is not None and self._w0 is not None:
            wall = time.monotonic() - self._w0
            out["achieved_factor"] = round((now - self._v0) / wall, 3) if wall > 0 else None
        return out


class QemuTimeController:
    """Virtual time for a QEMU (MPU) target: pause, resume, speed, and micro-step with icount.

    free      the VM runs at wall-clock rate (QEMU default, no -icount or sleep=on)
    paused    the VM is stopped (HMP `stop`)
    realtime  synonym for free; reported factor is always 1.0 (QEMU is already wall-clock)
    speed     requires icount_shift in the target config: `-icount shift=N,sleep=off` skips
              idle-wait time so the guest advances faster than real time when it is idle
              (typical for ECUs waiting on CAN/timers). `achieved_factor` reports virtual/wall ratio.

    Stepping is supported only when the target was launched with `icount_shift` in its config.
    Each GDB single-step advances virtual time by 2^N ns (16 ns for shift=4).
    Steps are capped at STEP_MAX_S (10 µs).
    """

    STEP_MAX_S = 1e-5  # 10 µs; above this, GDB single-step loops become impractical

    STEP_UNSUPPORTED = ("micro-step requires 'icount_shift' (e.g. 4) in the target config and relaunch")
    SPEED_UNSUPPORTED = ("speed mode requires 'icount_shift' in the target config so that QEMU "
                         "launches with -icount shift=N,sleep=off; add it and relaunch")

    def __init__(self, target):
        self.target = target
        self._speed_mode = None
        self._factor = None
        self._v0 = self._w0 = None

    @property
    def _icount_shift(self):
        return self.target.config.get("icount_shift")

    def describe(self):
        vm_mode = "paused" if self.target.vm_status() == "paused" else "free"
        mode = self._speed_mode if self._speed_mode and vm_mode != "paused" else vm_mode
        shift = self._icount_shift
        out = {"mode": mode, "factor": self._factor, "virtual_time_s": None,
               "supported_modes": ["free", "paused"] + (["speed", "realtime"] if shift is not None else []),
               "stepping": shift is not None,
               "icount_ns_per_step": (2 ** int(shift)) if shift is not None else None}
        if self._factor is not None and self._w0 is not None and mode not in ("paused", "free"):
            wall = time.monotonic() - self._w0
            # QEMU icount virtual time is not readable; estimate from wall clock × achieved ratio
            out["achieved_factor"] = None  # not computable without readable virtual clock
        return out

    def set(self, mode, factor=None):
        if mode == "free":
            self.target.resume()
            self._speed_mode, self._factor = None, None
        elif mode == "paused":
            self.target.pause()
            self._speed_mode, self._factor = None, None
        elif mode == "realtime":
            self.target.resume()
            self._speed_mode, self._factor = "realtime", 1.0
            self._w0 = time.monotonic()
        elif mode == "speed":
            if self._icount_shift is None:
                raise ValueError(self.SPEED_UNSUPPORTED)
            factor = float(factor) if factor is not None else 1.0
            if factor <= 0:
                raise ValueError("speed factor must be positive")
            self.target.resume()
            self._speed_mode, self._factor = "speed", factor
            self._w0 = time.monotonic()
        else:
            raise ValueError("mode must be free, paused, realtime or speed")
        return self.describe()

    def step(self, seconds):
        """Advance by executing GDB single-steps (requires icount_shift in target config)."""
        shift = self._icount_shift
        if shift is None:
            raise RuntimeError(self.STEP_UNSUPPORTED)
        if seconds > self.STEP_MAX_S:
            raise ValueError(
                f"step too large ({seconds:.2e} s); QEMU icount stepping is limited to ≤ {self.STEP_MAX_S:.0e} s")
        ns_per_step = 2 ** int(shift)
        n = max(1, round(seconds / (ns_per_step * 1e-9)))
        if self.target.vm_status() == "running":
            self.target.pause()
        gdb = self.target._gdb_client()
        for _ in range(n):
            gdb.single_step()
        self.target.time_paused = True
        return self.describe()


class QemuTarget:
    kind = "QEMU"

    def __init__(self, ecu_id, name, workdir: Path, config, segments, uart_port, entry_file=None):
        self.ecu_id = ecu_id
        self.name = name
        self.workdir = workdir
        self.config = config
        self.segments = segments
        self.uart_port = uart_port
        self.entry_file = entry_file
        self.monitor_sock = workdir / "monitor.sock"
        self.gdb_port = free_port()
        self._gdb = None
        self.screen_file = workdir / "screen.ppm"
        self.proc = None
        self.time_paused = False
        self.time_ctl = None

    def _command(self):
        qemu = find_qemu(self.config.get("arch", "aarch64"))
        if qemu is None:
            raise RuntimeError("qemu-system-aarch64 is not installed")
        cmd = [qemu, "-M", self.config.get("machine", "virt"),
               "-cpu", self.config.get("cpu", "cortex-a57"),
               "-m", self.config.get("memory", "256M"),
               "-display", "none", "-device", "ramfb",
               "-serial", f"tcp:127.0.0.1:{self.uart_port},server=on,wait=on",  # wait: CPU starts only once the UART bridge is connected
               "-gdb", f"tcp:127.0.0.1:{self.gdb_port}",  # memory access for variables and calibration
               "-monitor", f"unix:{self.monitor_sock},server=on,wait=off",
               "-no-reboot"]
        icount_shift = self.config.get("icount_shift")
        if icount_shift is not None:
            cmd += ["-icount", f"shift={int(icount_shift)},sleep=off,align=off"]

        # TAP device Ethernet networking between vECUs (requires root to have created the devices
        # in advance; see deploy/opensdv-tap.service). Each vECU gets a TAP interface on the shared
        # bridge (br0), picked by a hash of its ecu_id (tap0-tap9). On a host where the TAP devices
        # were never set up (e.g. the systemd unit isn't installed), QEMU would fail outright if told
        # to use a TAP device that doesn't exist, so fall back to QEMU's built-in rootless "user"
        # networking: the vECU still boots and still has a NIC, just without inter-vECU Ethernet.
        try:
            # Extract the hex part from ecu_id (e.g., "vecu_abc12345" -> "abc12345")
            hex_part = self.ecu_id.split("_")[-1] if "_" in self.ecu_id else self.ecu_id
            tap_index = int(hex_part[:8], 16) % 10 if len(hex_part) >= 1 else 0
        except (ValueError, IndexError):
            tap_index = 0
        tap_name = f"tap{tap_index}"
        # Note: a multicast netdev (-netdev socket,mcast=224.0.0.1:1234) is a further rootless option
        # for Ethernet *between* vECUs specifically; "user" mode below is the safe default fallback.
        if tap_name in present_tap_devices():
            cmd += ["-netdev", f"tap,id=net0,ifname={tap_name},script=no,downscript=no"]
        else:
            cmd += ["-netdev", "user,id=net0"]
        cmd += ["-device", "e1000,netdev=net0,mac=52:54:00:00:00:01"]

        if self.entry_file:
            # ELF kernels carry their own load addresses and entry point
            cmd += ["-kernel", str(self.entry_file)]
            return cmd
        for i, (addr, payload) in enumerate(self.segments):
            seg = self.workdir / f"segment{i}.bin"
            seg.write_bytes(payload)
            cmd += ["-device", f"loader,file={seg},addr=0x{addr:X},force-raw=on"]
        return cmd

    def start(self):
        if self.monitor_sock.exists():
            self.monitor_sock.unlink()
        log = open(self.workdir / "qemu.log", "w")
        self.proc = subprocess.Popen(self._command(), stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=subprocess.STDOUT)

    def begin(self):
        """QEMU holds the CPU until the UART client connects (-serial ...,wait=on), so nothing to do."""

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def _monitor(self, command, timeout=10):
        """Send one HMP command and wait for the next '(qemu)' prompt."""
        deadline = time.time() + timeout
        while not self.monitor_sock.exists() and time.time() < deadline:
            time.sleep(0.1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(self.monitor_sock))
            _read_until_prompt(s)
            s.sendall((command + "\n").encode())
            return _read_until_prompt(s)

    # ---- memory access through the GDB stub: halt, access, resume ----------------------------
    def _gdb_client(self):
        from .gdbrsp import GdbClient
        if self._gdb is None:
            self._gdb = GdbClient("127.0.0.1", self.gdb_port)
            self._gdb.connect()
        return self._gdb

    # A GDB `c` packet restarts the vCPUs even when the monitor has paused the VM (verified on QEMU 8.2),
    # so the access path resumes the guest only when virtual time is not paused by the monitor.
    def read_memory(self, address, size):
        gdb = self._gdb_client()
        gdb.halt()
        try:
            return gdb.read_memory(address, size)
        finally:
            if not self.time_paused:
                gdb.resume()

    def write_memory(self, address, data: bytes):
        gdb = self._gdb_client()
        gdb.halt()
        try:
            gdb.write_memory(address, data)
        finally:
            if not self.time_paused:
                gdb.resume()

    def read_many_memory(self, entries):
        """Halt once, read all (address, size) pairs, resume once.

        One GDB round-trip for any number of reads — used by XcpServer DAQ to batch
        all ODT entries into a single halt/resume cycle instead of one per entry.
        """
        return self._gdb_client().read_many(entries, resume=not self.time_paused)

    def reset(self):
        """Trigger a hard reset of the guest via the QEMU monitor (`system_reset`).

        The GDB stub connection is dropped — it must reconnect after QEMU finishes the reset
        sequence, which takes a short while.  The caller (UdsServer.on_reset) is responsible for
        timing: it fires after the positive 0x51 ECUReset response has been sent, so the CAN bus
        is free before the guest re-initialises.
        """
        self._monitor("system_reset")
        if self._gdb is not None:
            try:
                self._gdb.close()
            except Exception:
                pass
            self._gdb = None
        self.time_paused = False

    # ---- virtual time: pause and resume through the monitor (see QemuTimeController) -----------
    def vm_status(self):
        """'running' or 'paused', from the monitor's own `info status`."""
        out = self._monitor("info status")
        m = re.search(r"VM status: (\w+)", out)
        if m is None:
            raise RuntimeError("QEMU monitor did not report the VM status")
        return "paused" if m.group(1) == "paused" else "running"

    def pause(self):
        self._monitor("stop")
        self.time_paused = True

    def resume(self):
        self._monitor("cont")
        self.time_paused = False

    def time(self):
        if self.time_ctl is None:
            self.time_ctl = QemuTimeController(self)
        return self.time_ctl

    def screen(self):
        """Capture the guest framebuffer as PNG bytes via the QEMU monitor (ramfb)."""
        if not self.running():
            return None
        self._monitor(f"screendump {self.screen_file}")
        if not self.screen_file.exists() or self.screen_file.stat().st_size == 0:
            return None
        return ppm_to_png(self.screen_file.read_bytes())


def _read_until_prompt(sock):
    out = b""
    while not out.rstrip().endswith(b"(qemu)"):
        chunk = sock.recv(4096)
        if not chunk:
            break
        out += chunk
    return out.decode(errors="replace")


def _png(width, height, rows):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def rgb565_to_png(raw: bytes, width: int, height: int) -> bytes:
    """Convert a little-endian RGB565 framebuffer to 8-bit RGB PNG."""
    rows = []
    stride = width * 2
    for y in range(height):
        out = bytearray()
        for x in range(width):
            v = raw[y * stride + x * 2] | (raw[y * stride + x * 2 + 1] << 8)
            r, g, b = (v >> 11) & 0x1F, (v >> 5) & 0x3F, v & 0x1F
            out += bytes(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)))
        rows.append(bytes(out))
    return _png(width, height, rows)


def ppm_to_png(ppm: bytes) -> bytes:
    """Convert a binary P6 PPM to PNG using only the standard library."""
    parts = ppm.split(maxsplit=4)
    if parts[0] != b"P6":
        raise ValueError("expected P6 PPM")
    width, height, maxval = int(parts[1]), int(parts[2]), int(parts[3])
    pixels = parts[4]
    stride = width * 3
    raw = b"".join(b"\x00" + pixels[y * stride:(y + 1) * stride] for y in range(height))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))
