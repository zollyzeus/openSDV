"""Virtual ECUs: a platform-configured target (MCU on Renode, MPU on QEMU) running an uploaded binary."""
import os
import re
import signal
import subprocess
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from opensdv.config import VECU_DIR
from opensdv.targets.binaries import BinaryStore
from opensdv.targets.targets import QemuTarget
from opensdv.targets.targets import RenodeTarget
from opensdv.targets.targets import free_port
from opensdv.targets.uart import UartBridge

MCU_DEFAULTS = {"board": "platforms/boards/stm32f4_discovery-kit.repl", "uart": "sysbus.usart2",
                "vector_table_offset": 0x08000000}
MPU_DEFAULTS = {"arch": "aarch64", "machine": "virt", "cpu": "cortex-a57", "memory": "256M"}


class VirtualEcu:
    def __init__(self, name, platform, binary_id, config, ecu_id=None, auto_start=False):
        self.id = ecu_id or f"vecu_{uuid.uuid4().hex[:8]}"
        self.auto_start = bool(auto_start)  # restarted with the service if it was running (runstate.py)
        self.name = name
        self.platform = platform
        self.binary_id = binary_id
        self.config = config
        self.state = "stopped"
        self.error = None
        self.target = None
        self.uart = None
        self.a2l = {}  # name -> {"kind", "address", "type"} from an uploaded A2L file
        self.xcp = None         # XcpServer when started
        self.xcp_master = None  # XcpMaster when connected
        self.xcp_daq_lists = {} # list_id -> {"pid": int, "entries": [(name, size, type), ...]}
        self.xcp_dto_buffers = {}  # list_id -> list[(t, data, ts_us)]; per-list DTO staging
        self.xcp_stim_tasks = {}   # task_name -> pid (active periodic STIM tasks)
        self.workdir = VECU_DIR / self.id

    def to_dict(self):
        running = self.target is not None and self.target.running()
        return {"id": self.id, "name": self.name, "platform": self.platform, "binary_id": self.binary_id,
                "config": self.config, "auto_start": self.auto_start, "state": "running" if running else self.state, "error": self.error,
                "engine": self.target.kind if self.target else ("Renode" if self.platform == "MCU" else "QEMU"),
                "uart_port": self.uart.port if self.uart else None}


class VEcuManager:
    def __init__(self, store: BinaryStore = None):
        self.store = store or BinaryStore()
        self.ecus = {}
        self._lock = threading.Lock()
        self._i2c_lock = threading.Lock()

    def create(self, name, platform, binary_id, config=None, ecu_id=None, auto_start=False):
        if platform not in ("MCU", "MPU"):
            raise ValueError("platform must be MCU or MPU")
        if self.store.get(binary_id) is None:
            raise ValueError(f"unknown binary: {binary_id}")
        defaults = MCU_DEFAULTS if platform == "MCU" else MPU_DEFAULTS
        merged = {**defaults, **(config or {})}
        ecu = VirtualEcu(name, platform, binary_id, merged, ecu_id=ecu_id, auto_start=auto_start)
        self.ecus[ecu.id] = ecu
        return ecu

    def set_auto_start(self, ecu_id, flag):
        ecu = self._get(ecu_id)
        ecu.auto_start = bool(flag)
        return ecu

    def start(self, ecu_id):
        ecu = self._get(ecu_id)
        with self._lock:
            if ecu.target is not None and ecu.target.running():
                return ecu
            record = self.store.get(ecu.binary_id)
            ecu.workdir.mkdir(parents=True, exist_ok=True)
            fmt = record["format"]
            segments = self._segments(record, ecu)
            entry_file = record["path"] if fmt == "ELF" else None
            if ecu.platform == "MCU":
                port = free_port()
                ecu.target = RenodeTarget(ecu.id, ecu.name, ecu.workdir, ecu.config, segments, port, entry_file)
            else:
                if fmt not in ("ELF", "BIN", "HEX", "SREC"):
                    raise ValueError("MPU targets accept ELF kernels or raw/HEX/S-record images")
                port = free_port()
                ecu.target = QemuTarget(ecu.id, ecu.name, ecu.workdir, ecu.config, segments, port, entry_file)
            if ecu.platform == "MCU" and ecu.config.get("display"):
                ecu.config["display"]["address"] = self._framebuffer_address(record, ecu.config["display"])
            ecu.uart = UartBridge(ecu.id, port)
            try:
                ecu.uart.start()
                ecu.target.start()
                if not ecu.uart.wait_connected(timeout=30):
                    raise RuntimeError(f"UART bridge could not attach to 127.0.0.1:{port}")
                ecu.target.begin()
                ecu.state, ecu.error = "running", None
            except Exception as e:  # surface the failure instead of leaving a half-started ECU
                ecu.state, ecu.error = "error", str(e)
                ecu.target = None
                raise
        return ecu

    @staticmethod
    def _framebuffer_address(record, display):
        """The framebuffer is an ELF symbol (default `opensdv_fb`), so firmware can name it.
        Resolved from the full symbol table; the stored metadata keeps only a sample of symbols."""
        from opensdv.targets.binaries import parse_elf
        name = display.get("symbol", "opensdv_fb")
        if record["format"] != "ELF":
            raise ValueError("display framebuffer lookup needs an ELF binary")
        for sym in parse_elf(Path(record["path"]).read_bytes())["symbols"]:
            if sym["name"] == name:
                return sym["address"]
        raise ValueError(f"display framebuffer symbol '{name}' not found in the binary")

    def _segments(self, record, ecu):
        data = Path(record["path"]).read_bytes()
        from opensdv.targets.binaries import analyse
        info = analyse(data, record["filename"], ecu.config.get("load_address", 0))
        return info["segments"]

    def reset(self, ecu_id):
        """Hard-reset the guest (MPU/QEMU only). Called by UdsServer.on_reset after ECUReset 0x51."""
        ecu = self._get(ecu_id)
        if ecu.target is None or not ecu.target.running():
            raise RuntimeError("vECU is not running")
        if not hasattr(ecu.target, "reset"):
            raise RuntimeError("reset is only supported for MPU (QEMU) targets")
        ecu.target.reset()

    def stop(self, ecu_id):
        ecu = self._get(ecu_id)
        if ecu.xcp is not None:
            ecu.xcp.stop()
            ecu.xcp = None
        with self._lock:
            if ecu.target:
                ecu.target.stop()
            if ecu.uart:
                ecu.uart.stop()
            ecu.state = "stopped"
        return ecu

    def delete(self, ecu_id):
        self.stop(ecu_id)
        return self.ecus.pop(ecu_id, None) is not None

    def screen(self, ecu_id):
        ecu = self._get(ecu_id)
        if ecu.target is None:
            return None
        return ecu.target.screen()

    # ---- virtual time and ECU variables (11.1, 11.2) ----------------------------------------------
    def _renode(self, ecu_id):
        ecu = self._get(ecu_id)
        if ecu.target is None or not ecu.target.running():
            raise RuntimeError("vECU is not running")
        if ecu.platform != "MCU":
            raise RuntimeError("virtual time and variable access are implemented for Renode (MCU) targets")
        return ecu, ecu.target

    def _time_target(self, ecu_id):
        """The running target behind the virtual time endpoints: Renode (MCU) or QEMU (MPU)."""
        ecu = self._get(ecu_id)
        if ecu.target is None or not ecu.target.running():
            raise RuntimeError("vECU is not running")
        if ecu.platform not in ("MCU", "MPU"):
            raise RuntimeError("virtual time is implemented for MCU (Renode) and MPU (QEMU) targets")
        return ecu.target

    def time_state(self, ecu_id):
        return self._time_target(ecu_id).time().describe()

    def set_time(self, ecu_id, mode, factor=None):
        return self._time_target(ecu_id).time().set(mode, factor)

    def step_time(self, ecu_id, seconds):
        return self._time_target(ecu_id).time().step(float(seconds))

    # ---- UART input: inject bytes as an external device on the RX pin would -----------------
    def uart_send(self, ecu_id, data: bytes):
        """Write `data` into the vECU's UART receive register. Works for MCU (Renode) and MPU
        (QEMU) targets alike, since both expose the same bidirectional terminal socket via
        UartBridge; unlike the ELF-symbol and register-level methods above, this does not need
        `_renode()`."""
        ecu = self._get(ecu_id)
        if ecu.target is None or not ecu.target.running():
            raise RuntimeError("vECU is not running")
        if ecu.uart is None:
            raise RuntimeError("vECU has no UART bridge")
        ecu.uart.send(data)

    # ---- digital I/O (11.3) ---------------------------------------------------------------
    def dio_state(self, ecu_id):
        _, target = self._renode(ecu_id)
        ports = {}
        for port in ("A", "B", "C", "D", "E"):
            regs = target.gpio_registers(port)
            ports[port] = {"input": f"0x{regs['idr']:04X}", "output": f"0x{regs['odr']:04X}"}
        return ports

    def drive_input(self, ecu_id, port, pin, value):
        _, target = self._renode(ecu_id)
        target.gpio_drive(port, pin, bool(value))
        return target.gpio_registers(port)

    # ---- PWM (11.3): the programmed waveform of a TIM2 channel, from its registers --------------
    # Renode's STM32 timer model has no output pin, so the output is not sampled: the period and duty
    # are derived from the registers the firmware programmed (samples/stm32l552_pwm). The timer clock is
    # the RAMN board's timer frequency (80 MHz); the firmware leaves the clock tree at reset defaults.
    PWM_TIMER_HZ = 80_000_000

    def pwm_state(self, ecu_id, channel):
        if int(channel) not in (1, 2, 3, 4):
            raise ValueError("PWM channel must be 1..4 (TIM2)")
        channel = int(channel)
        _, target = self._renode(ecu_id)
        base = target.TIM2_BASE
        cr1 = target.read_word(base + 0x00)
        ccmr = target.read_word(base + (0x18 if channel <= 2 else 0x1C))
        ccer = target.read_word(base + 0x20)
        psc = target.read_word(base + 0x28)
        arr = target.read_word(base + 0x2C)
        ccr = target.read_word(base + 0x34 + 4 * (channel - 1))
        shift = 8 if channel % 2 == 0 else 0
        mode = (ccmr >> (shift + 4)) & 0x7
        enabled = bool(ccer & (1 << (4 * (channel - 1)))) and bool(cr1 & 1)
        period_s = (psc + 1) * (arr + 1) / self.PWM_TIMER_HZ
        duty = None
        if arr and mode in (6, 7):  # PWM mode 1 (active high) and mode 2 (active low)
            duty = ccr / (arr + 1) * 100
            if mode == 7:
                duty = 100 - duty
        return {"channel": channel, "enabled": enabled, "mode": mode,
                "period_us": round(period_s * 1e6, 3), "frequency_hz": round(1 / period_s, 3) if period_s else None,
                "duty_percent": round(duty, 3) if duty is not None else None,
                "registers": {"psc": psc, "arr": arr, "ccr": ccr}}

    # ---- analog input (ADC, 11.3) ----------------------------------------------------------
    # The firmware (samples/stm32l552_adc) converts channels 0..18 in turn into the ELF symbol
    # `adc_raw` (one 32-bit word per channel), and counts completed scans in `adc_passes`.
    ADC_CHANNELS = 19

    def adc_drive(self, ecu_id, channel, millivolts):
        """Stimulate ADC input `channel` with `millivolts` (0..3300) and return the resulting state."""
        if not 0 <= int(channel) < self.ADC_CHANNELS:
            raise ValueError(f"ADC channel must be 0..{self.ADC_CHANNELS - 1}")
        if not 0 <= float(millivolts) <= 3300:
            raise ValueError("ADC input must be 0..3300 mV (3.3 V reference)")
        ecu, target = self._renode(ecu_id)
        before = self.adc_state(ecu_id)["passes"]
        target.adc_drive(int(channel), round(float(millivolts) * 1000))
        # Wait for one complete scan after the stimulus, but only while the CPU runs: paused virtual
        # time never completes a scan, so waiting there would only delay the answer.
        if target.time().mode != "paused":
            import time
            deadline = time.time() + 3.0
            while time.time() < deadline and self.adc_state(ecu_id)["passes"] < before + 2:
                time.sleep(0.02)
        return self.adc_state(ecu_id)

    def adc_state(self, ecu_id):
        """Raw 12-bit counts of every channel, the converted voltage, and the firmware's scan counter."""
        import struct
        ecu, target = self._memory_target(ecu_id)
        raw_addr, _ = self._symbol(ecu, "adc_raw")
        passes_addr, _ = self._symbol(ecu, "adc_passes")
        counts = struct.unpack(f"<{self.ADC_CHANNELS}I", target.read_memory(raw_addr, 4 * self.ADC_CHANNELS))
        passes = struct.unpack("<I", target.read_memory(passes_addr, 4))[0]
        return {"passes": passes,
                "channels": [{"channel": ch, "raw": counts[ch], "millivolts": round(counts[ch] * 3300 / 4095, 1)}
                             for ch in range(self.ADC_CHANNELS)]}

    # ---- SPI (11.3) ----------------------------------------------------------------------------
    # The firmware (samples/stm32l552_spi) is master on SPI2 and runs one SPI_BYTES transaction each time
    # the host asks: the host bumps `spi_request`, the firmware sets `spi_done` to match. The slave is
    # Renode's Mocks.DummySPISlave, attached to spi2 only when the vECU has config {"spi_slave": "spi2"}.
    # Only SPI2 carries a slave and a transaction; spi1 and spi3 are reported at register level only.
    SPI_BYTES = 4

    @staticmethod
    def _spi_bus(bus):
        bus = int(bus)
        if bus not in (1, 2, 3):
            raise ValueError("SPI bus must be 1..3 (spi1..spi3)")
        return bus

    def spi_drive(self, ecu_id, bus, response):
        """Run one SPI2 transaction in which the slave clocks back `response` (up to SPI_BYTES bytes).
        Bytes the slave does not supply are 0. Returns the state after the transaction."""
        import struct
        import time
        bus = self._spi_bus(bus)
        if bus != 2:
            raise ValueError("the SPI sample transacts on SPI2 only; spi1 and spi3 have no slave here")
        if not isinstance(response, (list, tuple)) or len(response) > self.SPI_BYTES:
            raise ValueError(f"response must be a list of up to {self.SPI_BYTES} bytes")
        if not all(isinstance(b, int) and not isinstance(b, bool) and 0 <= b <= 255 for b in response):
            raise ValueError("response bytes must be integers 0..255")
        ecu, target = self._renode(ecu_id)
        if ecu.config.get("spi_slave") != "spi2":
            raise ValueError('no slave attached: create the vECU with config {"spi_slave": "spi2"}')
        req_addr, _ = self._spi_symbol(ecu, "spi_request")
        done_addr, _ = self._spi_symbol(ecu, "spi_done")
        requested = struct.unpack("<I", target.read_memory(req_addr, 4))[0] + 1
        target.spi_enqueue(list(response) + [0] * (self.SPI_BYTES - len(response)))
        target.write_memory(req_addr, struct.pack("<I", requested))
        # Wait for the round only while the CPU runs: paused virtual time never completes it.
        if target.time().mode != "paused":
            deadline = time.time() + 3.0
            while time.time() < deadline and struct.unpack("<I", target.read_memory(done_addr, 4))[0] < requested:
                time.sleep(0.02)
            if struct.unpack("<I", target.read_memory(done_addr, 4))[0] < requested:
                raise RuntimeError("SPI transaction did not complete within 3 s")
        return self.spi_state(ecu_id, bus)

    def spi_state(self, ecu_id, bus):
        """SPI controller registers (any bus). For SPI2 also the firmware's view of the last round:
        the bytes it transmitted and received, the completed round count and the timeout count."""
        import struct
        bus = self._spi_bus(bus)
        ecu, target = self._renode(ecu_id)
        out = {"bus": bus, "slave": ecu.config.get("spi_slave"),
               "registers": target.spi_registers(bus)}
        if bus == 2:
            def words(name, count):
                addr, _ = self._spi_symbol(ecu, name)
                return list(struct.unpack(f"<{count}I", target.read_memory(addr, 4 * count)))
            out["transaction"] = {"tx": words("spi_tx", self.SPI_BYTES), "rx": words("spi_rx", self.SPI_BYTES),
                                  "rounds": words("spi_done", 1)[0],
                                  "tx_timeouts": words("spi_tx_timeouts", 1)[0],
                                  "rx_timeouts": words("spi_rx_timeouts", 1)[0]}
        return out

    def _spi_symbol(self, ecu, name):
        """An SPI sample symbol. A binary without it is a 409 (wrong firmware), not an unknown vECU (404)."""
        try:
            return self._symbol(ecu, name)
        except KeyError:
            raise ValueError(f"binary has no '{name}' symbol: run the SPI sample firmware (samples/stm32l552_spi)")

    # ---- I2C (11.3): a master transaction on i2c1 against the scripted slave at 0x50 --------------
    # The firmware (samples/stm32l552_i2c) runs one transaction per request: it writes i2c_tx (3 bytes) to the
    # address in `i2c_addr`, reads 2 bytes back, and reports through `i2c_done`, `i2c_errors`, `i2c_last_error`,
    # and `i2c_rx`. The platform sets `i2c_addr` and raises `i2c_request`; the firmware clears it when done.
    I2C_SLAVE_ADDRESS = 0x50
    I2C_RX_BYTES = 2
    I2C_ERRORS = {0: "ok", 1: "timeout", 2: "nack", 3: "other"}
    I2C_TIMEOUT_S = 3.0

    def i2c_drive(self, ecu_id, address, response=()):
        """Run one write-then-read transaction to `address` and return the state after it.

        `response` (0..2 bytes) is what the scripted slave answers with. It is queued only for the slave at 0x50;
        any other address has no device, so the master gets a NACK. The CPU must be running: a transaction needs
        the firmware to run."""
        import struct
        import time
        address = int(address)
        if not 0 <= address <= 0x7F:
            raise ValueError("I2C address must be a 7-bit value (0..127)")
        response = [int(b) for b in response]
        if len(response) > self.I2C_RX_BYTES or any(not 0 <= b <= 255 for b in response):
            raise ValueError(f"response must be at most {self.I2C_RX_BYTES} bytes, each 0..255")
        ecu, target = self._renode(ecu_id)
        if target.time().mode == "paused":
            raise RuntimeError("I2C transactions need the CPU running")
        with self._i2c_lock:
            if address == self.I2C_SLAVE_ADDRESS:
                target.i2c_answer(bytes(response + [0] * (self.I2C_RX_BYTES - len(response))))
            addr_sym, _ = self._symbol(ecu, "i2c_addr")
            request_sym, _ = self._symbol(ecu, "i2c_request")
            target.write_memory(addr_sym, struct.pack("<I", address))
            target.write_memory(request_sym, struct.pack("<I", 1))
            deadline = time.time() + self.I2C_TIMEOUT_S
            while time.time() < deadline:
                if struct.unpack("<I", target.read_memory(request_sym, 4))[0] == 0:
                    break
                time.sleep(0.01)
            else:
                raise RuntimeError("I2C transaction did not complete")
        return self.i2c_state(ecu_id)

    def i2c_state(self, ecu_id):
        """The last transaction: the address, the bytes the master wrote and read, and the outcome."""
        import struct
        ecu, target = self._memory_target(ecu_id)
        syms = {name: self._symbol(ecu, name)[0] for name in
                ("i2c_addr", "i2c_request", "i2c_done", "i2c_errors", "i2c_last_error", "i2c_tx", "i2c_rx")}
        word = lambda name: struct.unpack("<I", target.read_memory(syms[name], 4))[0]
        tx = list(target.read_memory(syms["i2c_tx"], 3))
        rx = list(target.read_memory(syms["i2c_rx"], self.I2C_RX_BYTES))
        last = word("i2c_last_error")
        return {"address": f"0x{word('i2c_addr'):02X}",
                "pending": word("i2c_request") != 0,
                "transactions": word("i2c_done"),
                "errors": word("i2c_errors"),
                "last_error": self.I2C_ERRORS.get(last, str(last)),
                "transmitted": tx,
                "received": rx}

    def _symbol(self, ecu, name):
        from .binaries import parse_elf
        record = self.store.get(ecu.binary_id)
        if record["format"] != "ELF":
            raise ValueError("variable access needs an ELF binary (symbols)")
        for sym in parse_elf(Path(record["path"]).read_bytes())["symbols"]:
            if sym["name"] == name:
                return sym["address"], sym["size"]
        raise KeyError(f"no symbol named {name}")

    VAR_FORMATS = {"u8": "<B", "i8": "<b", "u16": "<H", "i16": "<h", "u32": "<I", "i32": "<i", "f32": "<f"}

    def _memory_target(self, ecu_id):
        """Any running target that can read guest memory: Renode (MCU) or QEMU (MPU) through GDB."""
        ecu = self._get(ecu_id)
        if ecu.target is None or not ecu.target.running():
            raise RuntimeError("vECU is not running")
        return ecu, ecu.target

    def load_a2l(self, ecu_id, text):
        from opensdv.core import a2l
        ecu = self._get(ecu_id)
        ecu.a2l, skipped = a2l.parse_with_skips(text)
        return {"variables": len(ecu.a2l), "skipped": skipped,
                "measurements": sum(1 for v in ecu.a2l.values() if v["kind"] == "MEASUREMENT"),
                "characteristics": sum(1 for v in ecu.a2l.values() if v["kind"] == "CHARACTERISTIC")}

    def start_xcp(self, ecu_id, port=0, event_periods_ms=None):
        """Expose the vECU's A2L variables over XCP on TCP. Reads: any A2L variable. Writes: CHARACTERISTICs
        only, as calibration tools expect. Addresses outside the A2L are refused. DAQ event channels map to
        sample periods (`event_periods_ms`, default {0: 10, 1: 100}). CAL, DAQ and STIM stay locked until
        the tester unlocks them with seed and key."""
        from opensdv.protocols.xcp import XcpServer
        ecu, target = self._memory_target(ecu_id)
        if not ecu.a2l:
            raise ValueError("load an A2L file before starting XCP (it defines what may be accessed)")
        if ecu.xcp is not None:
            return {"port": ecu.xcp.port, "already_running": True}

        def covers(addr, n, kinds):
            for v in ecu.a2l.values():
                size = self._size_of(v["type"])
                if v["kind"] in kinds and v["address"] <= addr and addr + n <= v["address"] + size:
                    return True
            return False

        xcp = XcpServer(read=target.read_memory, write=target.write_memory,
                        may_read=lambda a, n: covers(a, n, ("MEASUREMENT", "CHARACTERISTIC")),
                        may_write=lambda a, n: covers(a, n, ("CHARACTERISTIC",)), port=port,
                        event_periods_ms=event_periods_ms,
                        read_many=getattr(target, "read_many_memory", None))
        xcp.start()
        ecu.xcp = xcp
        return {"port": xcp.port, "already_running": False}

    def stop_xcp(self, ecu_id):
        ecu = self._get(ecu_id)
        if ecu.xcp is not None:
            ecu.xcp.stop()
            ecu.xcp = None
        return {"stopped": True}

    # ---- XCP master (read/write A2L variables over XCP) --------------------------------

    def xcp_master_connect(self, ecu_id):
        """Connect an XcpMaster to this vECU's XCP server. Starts the server first if needed.

        Unlocks CAL, DAQ and STIM resources with the built-in demo seed-key so callers
        can read, write and configure DAQ immediately without a separate unlock step.
        """
        from opensdv.protocols.xcp import RES_CAL, RES_DAQ, RES_STIM, XcpMaster
        ecu = self._get(ecu_id)
        if ecu.xcp_master is not None:
            return {"port": ecu.xcp.port, "already_connected": True}
        if ecu.xcp is None:
            self.start_xcp(ecu_id)
        master = XcpMaster("127.0.0.1", ecu.xcp.port)
        info = master.connect()
        for resource in (RES_CAL, RES_DAQ, RES_STIM):
            master.unlock(resource)
        ecu.xcp_master = master
        return {"port": ecu.xcp.port, "already_connected": False, **info}

    def xcp_master_disconnect(self, ecu_id):
        ecu = self._get(ecu_id)
        if ecu.xcp_master is not None:
            try:
                ecu.xcp_master.close()
            except Exception:
                pass
            ecu.xcp_master = None
        return {"disconnected": True}

    def xcp_master_read(self, ecu_id, name):
        """Read one A2L variable by name over XCP."""
        import struct
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        if name not in ecu.a2l:
            raise KeyError(f"no A2L variable named {name!r}")
        v = ecu.a2l[name]
        size = struct.calcsize(self.VAR_FORMATS[v["type"]])
        raw = ecu.xcp_master.short_upload(v["address"], size)
        value = struct.unpack(self.VAR_FORMATS[v["type"]], raw[:size])[0]
        return {"name": name, "address": f"0x{v['address']:08X}", "type": v["type"],
                "kind": v["kind"], "value": value}

    def xcp_master_write(self, ecu_id, name, value):
        """Write one A2L CHARACTERISTIC variable by name over XCP."""
        import struct
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        if name not in ecu.a2l:
            raise KeyError(f"no A2L variable named {name!r}")
        v = ecu.a2l[name]
        if v["kind"] != "CHARACTERISTIC":
            raise ValueError(f"{name!r} is a {v['kind']}; only CHARACTERISTICs may be written")
        fmt = self.VAR_FORMATS[v["type"]]
        raw = struct.pack(fmt, int(value))
        ecu.xcp_master.short_download(v["address"], raw)
        return {"name": name, "address": f"0x{v['address']:08X}", "written": int(value)}

    def xcp_master_clock(self, ecu_id):
        """Return the XCP slave's DAQ clock in microseconds."""
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        clock_us = ecu.xcp_master.get_daq_clock()
        return {"clock_us": clock_us}

    def xcp_daq_setup(self, ecu_id, var_names, event=0, prescaler=1, timestamp=False):
        """Configure and start a DAQ list containing `var_names` (A2L names).

        Multiple calls are supported — each returns a distinct list_id and PID that can
        be sampled independently. Adding a new list stops all running lists, frees the
        DAQ configuration, re-allocates all (existing + new) in one ALLOC_DAQ call, and
        restarts them — which is required by the XCP protocol.

        When timestamp=True the ECU appends a 4-byte µs timestamp to each DTO; samples
        will include a ts_us field with the ECU-side capture time.
        """
        import struct
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        missing = [n for n in var_names if n not in ecu.a2l]
        if missing:
            raise KeyError(f"unknown A2L variables: {missing}")
        entries = []
        for name in var_names:
            v = ecu.a2l[name]
            size = struct.calcsize(self.VAR_FORMATS[v["type"]])
            entries.append((name, v["address"], size, v["type"]))
        new_cfg = {
            "entries": [(n, s, t) for n, _, s, t in entries],
            "_alloc": [(addr, size) for _, addr, size, _ in entries],
            "event": int(event), "prescaler": int(prescaler), "timestamp": bool(timestamp),
        }
        master = ecu.xcp_master
        # Stop all currently running lists so FREE_DAQ is accepted by the server.
        for lid in sorted(ecu.xcp_daq_lists):
            try:
                master.stop_daq_list(lid)
            except Exception:
                pass
        master.free_daq()
        # Drain and discard stale DTOs from the old configuration before re-allocating.
        master.take_dtos()
        ecu.xcp_dto_buffers.clear()
        all_cfgs = [ecu.xcp_daq_lists[lid] for lid in sorted(ecu.xcp_daq_lists)] + [new_cfg]
        master.alloc_daq(len(all_cfgs))
        for i, cfg in enumerate(all_cfgs):
            addrs = cfg["_alloc"]
            master.alloc_odt(i, 1)
            master.alloc_odt_entry(i, 0, len(addrs))
            master.set_daq_ptr(i, 0, 0)
            for addr, size in addrs:
                master.write_daq(addr, size)
        for i, cfg in enumerate(all_cfgs):
            master.set_daq_list_mode(i, event=cfg["event"], prescaler=cfg["prescaler"],
                                     timestamp=cfg["timestamp"])
            pid = master.start_daq_list(i, timestamp=cfg["timestamp"])
            cfg["pid"] = pid
        # Update all list configs with fresh PIDs (re-alloc resets the PID counter).
        for lid in sorted(ecu.xcp_daq_lists):
            ecu.xcp_daq_lists[lid] = all_cfgs[lid]
        new_list_id = len(ecu.xcp_daq_lists)
        ecu.xcp_daq_lists[new_list_id] = new_cfg
        return {"list_id": new_list_id, "pid": new_cfg["pid"], "timestamp": bool(timestamp),
                "vars": [{"name": n, "type": t} for n, _, _, t in entries]}

    def xcp_daq_samples(self, ecu_id, list_id):
        """Drain accumulated DTOs for `list_id` and decode them into named values."""
        import struct
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected")
        config = ecu.xcp_daq_lists.get(list_id)
        if config is None:
            raise KeyError(f"no DAQ list {list_id!r}")
        # Build a reverse map: PID -> list_id for all current lists.
        pid_to_lid = {cfg["pid"]: lid for lid, cfg in ecu.xcp_daq_lists.items()}
        # Drain the master's DTO queue and distribute into per-list buffers.
        for t, dto_pid, data, ts_us in ecu.xcp_master.take_dtos():
            target_lid = pid_to_lid.get(dto_pid)
            if target_lid is not None:
                ecu.xcp_dto_buffers.setdefault(target_lid, []).append((t, data, ts_us))
        pid, entries = config["pid"], config["entries"]
        raw_dtos = ecu.xcp_dto_buffers.pop(list_id, [])
        samples = []
        for t, data, ts_us in raw_dtos:
            sample = {"t": t}
            if ts_us is not None:
                sample["ts_us"] = ts_us
            offset = 0
            for name, size, vtype in entries:
                raw = data[offset:offset + size]
                if len(raw) < size:
                    break
                sample[name] = struct.unpack(self.VAR_FORMATS[vtype], raw)[0]
                offset += size
            if len(sample) > 1:
                samples.append(sample)
        return {"list_id": list_id, "samples": samples}

    def xcp_daq_stop(self, ecu_id, list_id):
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected")
        if list_id not in ecu.xcp_daq_lists:
            raise KeyError(f"no DAQ list {list_id!r}")
        try:
            ecu.xcp_master.stop_daq_list(0)
        except Exception:
            pass
        del ecu.xcp_daq_lists[list_id]
        ecu.xcp_dto_buffers.pop(list_id, None)
        return {"stopped": list_id}

    def xcp_stim_setup(self, ecu_id, char_names, values=None, period_ms=20):
        """Allocate a STIM DAQ list for `char_names` (A2L CHARACTERISTIC names) and start a
        periodic task that writes `values` (name→physical value dict) to those addresses.

        This is a convenience wrapper that: resolves names to addresses, calls the re-alloc
        protocol (same as xcp_daq_setup), sets up the list in STIM mode, and starts the
        periodic task. Returns {"task": task_name, "pid": pid, "list_id": list_id}.
        """
        import struct
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        values = values or {}
        missing = [n for n in char_names if n not in ecu.a2l]
        if missing:
            raise KeyError(f"unknown A2L variables: {missing}")
        entries = []
        for name in char_names:
            v = ecu.a2l[name]
            if v["kind"] != "CHARACTERISTIC":
                raise ValueError(f"{name!r} is a {v['kind']}; STIM only writes CHARACTERISTICs")
            fmt = self.VAR_FORMATS[v["type"]]
            size = struct.calcsize(fmt)
            entries.append((name, v["address"], size, fmt))

        def _make_data():
            buf = bytearray(sum(s for _, _, s, _ in entries))
            offset = 0
            for name, _, size, fmt in entries:
                val = values.get(name, 0)
                struct.pack_into(fmt, buf, offset, int(val))
                offset += size
            return bytes(buf)

        new_cfg = {
            "_alloc": [(addr, size) for _, addr, size, _ in entries],
            "_stim": True,
            "event": 0, "prescaler": 1, "timestamp": False,
            "entries": [(n, s, fmt) for n, _, s, fmt in entries],
        }
        master = ecu.xcp_master
        for lid in sorted(ecu.xcp_daq_lists):
            try: master.stop_daq_list(lid)
            except Exception: pass
        master.free_daq()
        master.take_dtos()
        ecu.xcp_dto_buffers.clear()
        all_cfgs = [ecu.xcp_daq_lists[lid] for lid in sorted(ecu.xcp_daq_lists)] + [new_cfg]
        master.alloc_daq(len(all_cfgs))
        for i, cfg in enumerate(all_cfgs):
            addrs = cfg["_alloc"]
            master.alloc_odt(i, 1)
            master.alloc_odt_entry(i, 0, len(addrs))
            master.set_daq_ptr(i, 0, 0)
            for addr, size in addrs:
                master.write_daq(addr, size)
        for i, cfg in enumerate(all_cfgs):
            is_stim = cfg.get("_stim", False)
            master.set_daq_list_mode(i, event=cfg["event"], prescaler=cfg["prescaler"],
                                     timestamp=False, stim=is_stim)
            pid = master.start_daq_list(i, timestamp=False)
            cfg["pid"] = pid
        for lid in sorted(ecu.xcp_daq_lists):
            ecu.xcp_daq_lists[lid] = all_cfgs[lid]
        new_list_id = len(ecu.xcp_daq_lists)
        ecu.xcp_daq_lists[new_list_id] = new_cfg
        pid = new_cfg["pid"]
        task_name = master.stim_periodic(pid, _make_data, period_ms=int(period_ms))
        ecu.xcp_stim_tasks[task_name] = pid
        return {"task": task_name, "pid": pid, "list_id": new_list_id, "period_ms": int(period_ms),
                "names": list(char_names)}

    def xcp_stim_start(self, ecu_id, pid, data, period_ms=20):
        """Start a periodic STIM task that sends `data` (bytes or list) every `period_ms` ms.

        Returns {"task": task_name, "pid": pid, "period_ms": period_ms}.
        """
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected; call xcp_master_connect first")
        if isinstance(data, list):
            data = bytes(data)
        elif isinstance(data, str):
            data = bytes.fromhex(data[2:] if data.startswith("0x") or data.startswith("0X") else data)
        raw = bytes(data)
        task_name = ecu.xcp_master.stim_periodic(int(pid), lambda: raw, period_ms=int(period_ms))
        ecu.xcp_stim_tasks[task_name] = int(pid)
        return {"task": task_name, "pid": int(pid), "period_ms": int(period_ms)}

    def xcp_stim_stop(self, ecu_id, task_name):
        """Stop a periodic STIM task previously started with xcp_stim_start()."""
        ecu = self._get(ecu_id)
        if ecu.xcp_master is None:
            raise RuntimeError("XCP master not connected")
        if task_name not in ecu.xcp_stim_tasks:
            raise KeyError(f"no STIM task {task_name!r}")
        ecu.xcp_master.stim_periodic_stop(task_name)
        del ecu.xcp_stim_tasks[task_name]
        return {"stopped": task_name}

    @classmethod
    def _size_of(cls, vtype):
        import struct
        return struct.calcsize(cls.VAR_FORMATS[vtype])

    def _resolve(self, ecu, name):
        """(address, size, type, kind). A2L first (it may describe calibration data), then ELF symbols."""
        import struct
        if name in ecu.a2l:
            v = ecu.a2l[name]
            return v["address"], struct.calcsize(self.VAR_FORMATS[v["type"]]), v["type"], v["kind"]
        address, size = self._symbol(ecu, name)
        return address, size, None, "SYMBOL"

    def read_variable(self, ecu_id, name, vtype=None):
        ecu, target = self._memory_target(ecu_id)
        address, size, a2l_type, kind = self._resolve(ecu, name)
        vtype = vtype or a2l_type
        fmt = self.VAR_FORMATS.get(vtype or {1: "u8", 2: "u16", 4: "u32"}.get(size, "u32"))
        if fmt is None:
            raise ValueError(f"unknown type {vtype}")
        import struct
        raw = target.read_memory(address, struct.calcsize(fmt))
        value = struct.unpack(fmt, raw)[0]
        return {"name": name, "address": f"0x{address:08X}", "type": vtype or "auto", "value": value,
                "size": struct.calcsize(fmt), "kind": kind}

    def write_variable(self, ecu_id, name, vtype, value):
        import struct
        ecu, target = self._memory_target(ecu_id)
        address, size, _, kind = self._resolve(ecu, name)
        if kind == "MEASUREMENT":
            raise ValueError(f"{name} is a MEASUREMENT (read-only); only CHARACTERISTICs can be written")
        fmt = self.VAR_FORMATS.get(vtype)
        if fmt is None:
            raise ValueError(f"unknown type {vtype}")
        if struct.calcsize(fmt) != size:
            raise ValueError(f"{name} is {size} bytes, not {struct.calcsize(fmt)}")
        data = struct.pack(fmt, value)
        target.write_memory(address, data)
        return self.read_variable(ecu_id, name, vtype)

    def drive_variable(self, ecu_id, name, vtype, value):
        """Write any A2L or ELF variable by GDB memory write, including MEASUREMENTs.

        Equivalent to write_variable() but bypasses the MEASUREMENT read-only guard.
        Used for MPU peripheral stimulus: inject an ADC reading, a sensor value or any
        mapped memory address by writing directly to the target's RAM via the GDB stub.
        """
        import struct
        ecu, target = self._memory_target(ecu_id)
        address, size, _, _ = self._resolve(ecu, name)
        fmt = self.VAR_FORMATS.get(vtype)
        if fmt is None:
            raise ValueError(f"unknown type {vtype}")
        if struct.calcsize(fmt) != size:
            raise ValueError(f"{name} is {size} bytes, not {struct.calcsize(fmt)}")
        data = struct.pack(fmt, value)
        target.write_memory(address, data)
        return self.read_variable(ecu_id, name, vtype)

    def uart_command(self, ecu_id, cmd: str, timeout: float = 2.0):
        """Send a command line to the vECU's firmware over UART and return the response line.

        Uses the UartBridge request/response protocol: sends ``cmd + CR LF`` and
        waits for the firmware to reply with a single line (e.g. ``OK`` or ``ERR ...``).
        Raises RuntimeError when UART is not running or no response arrives in time.
        """
        ecu = self._get(ecu_id)
        if ecu.uart is None:
            raise RuntimeError("UART bridge not started for this vECU")
        response = ecu.uart.send_command(cmd, timeout=float(timeout))
        return {"command": cmd, "response": response}

    def _get(self, ecu_id):
        ecu = self.ecus.get(ecu_id)
        if ecu is None:
            raise KeyError(ecu_id)
        return ecu


# ---------------------------------------------------------------------------
# gcov / source-code coverage bridge (Vector VVT parity)
# ---------------------------------------------------------------------------

@dataclass
class CoverageReport:
    """Result from GcovBridge.generate_report()."""
    html_path: str
    line_pct: float   # 0–100
    branch_pct: float # 0–100
    info_path: str    # path to lcov .info file


class GcovBridge:
    """Source-code coverage bridge for Linux-native vECU binaries compiled with --coverage.

    Usage::

        bridge = GcovBridge(vecu_manager, ecu_id)
        bridge.setup_env()          # call BEFORE vecu_manager.start(ecu_id)
        vecu_manager.start(ecu_id)
        ... run tests ...
        bridge.flush_coverage()     # sends SIGTERM → atexit gcov flush
        report = bridge.generate_report("coverage_html")

    For QEMU/Renode targets the firmware process is not a Linux binary, so GCOV_PREFIX
    is forwarded to the QEMU host process env — this only produces coverage data when
    the vECU binary is a Linux process (e.g. a native simulation build, not bare-metal).
    """

    _LCOV_SUMMARY = re.compile(r"lines\.*:\s*([\d.]+)%.*\nbranches\.*:\s*([\d.]+)%", re.MULTILINE)

    def __init__(self, manager: "VEcuManager", ecu_id: str):
        self._manager = manager
        self._ecu_id = ecu_id
        self._run_id = uuid.uuid4().hex[:8]
        self.gcov_dir = Path(f"/tmp/opensdv_gcov/{self._run_id}")

    def setup_env(self):
        """Inject GCOV_PREFIX into the process environment before the vECU is started.

        Call this before vecu_manager.start(ecu_id).  The environment is inherited by
        the subprocess spawned by QemuTarget/RenodeTarget, so .gcda files are written
        under gcov_dir instead of their source-tree paths.
        """
        self.gcov_dir.mkdir(parents=True, exist_ok=True)
        os.environ["GCOV_PREFIX"] = str(self.gcov_dir)
        os.environ["GCOV_PREFIX_STRIP"] = "4"

    def flush_coverage(self):
        """Flush coverage data.

        For Linux-native vECUs (subprocess), sends SIGTERM which triggers the atexit()
        gcov flush handler compiled in by --coverage.  For UART-accessible firmware,
        sends COV_FLUSH over UART if the firmware supports it.
        """
        ecu = self._manager.ecus.get(self._ecu_id)
        if ecu is None:
            return
        # Try UART flush command first (firmware opt-in)
        try:
            if ecu.uart is not None:
                ecu.uart.send(b"COV_FLUSH\n")
                import time; time.sleep(0.5)
        except Exception:
            pass
        # For native Linux process (Renode wraps a .NET process, QEMU is a separate process)
        # signal the QEMU/Renode process so the firmware ELF's atexit() fires on host side
        try:
            if ecu.target is not None and hasattr(ecu.target, "proc") and ecu.target.proc:
                proc = ecu.target.proc
                if proc.poll() is None:
                    proc.send_signal(signal.SIGTERM)
                    proc.wait(timeout=3)
        except Exception:
            pass

    def generate_report(self, output_dir: str = "coverage_report") -> CoverageReport:
        """Run lcov + genhtml over the collected .gcda files and return a CoverageReport.

        Requires lcov and genhtml to be installed (apt install lcov).
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        info_path = str(out / "coverage.info")
        html_path = str(out / "html" / "index.html")

        # Capture gcda files
        lcov_result = subprocess.run(
            ["lcov", "--capture", "--directory", str(self.gcov_dir),
             "--output-file", info_path, "--ignore-errors", "source"],
            capture_output=True, text=True
        )
        if lcov_result.returncode != 0:
            raise RuntimeError(f"lcov failed: {lcov_result.stderr[-500:]}")

        # Generate HTML report
        genhtml_result = subprocess.run(
            ["genhtml", info_path, "--output-directory", str(out / "html")],
            capture_output=True, text=True
        )

        line_pct = branch_pct = 0.0
        m = self._LCOV_SUMMARY.search(genhtml_result.stdout)
        if m:
            line_pct = float(m.group(1))
            branch_pct = float(m.group(2))

        return CoverageReport(
            html_path=html_path,
            line_pct=line_pct,
            branch_pct=branch_pct,
            info_path=info_path,
        )
