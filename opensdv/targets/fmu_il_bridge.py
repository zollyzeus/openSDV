"""FMU → Interaction Layer bridge (Vector VVT parity).

Loads an external FMU (FMI 2.0 or 3.0 co-simulation) using fmpy, steps it in real
or virtual time, and maps FMU output variables to openSDV IL signal values — and
vice versa for inputs.  This closes the "physical plant drives virtual ECU via bus"
loop that was previously missing.

Requirements: ``pip install fmpy``

Usage::

    from opensdv.targets.fmu_il_bridge import FmuIlBridge
    from opensdv.protocols.il import il_node_from_dbc

    il = il_node_from_dbc("vcan0", dbc_messages, tx_configs={})
    il.start()

    bridge = FmuIlBridge(
        fmu_path="vehicle_plant.fmu",
        il_node=il,
        variable_map={
            # fmu_output_var  → (il_message_name, il_signal_name)
            "vehicle_speed":  ("VehicleSpeed", "Speed_kph"),
            "engine_rpm":     ("EngineState", "RPM"),
        },
        input_map={
            # il_signal_name (flat) → fmu_input_var  — read from IL and push into FMU
            # Format: "MessageName/SignalName" → "fmu_var"
            "ThrottleControl/Throttle_pct": "throttle",
        },
        step_size=0.01,   # 10 ms per FMU step
    )
    bridge.start()
    # ... run tests for 5 seconds ...
    bridge.stop()
"""
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple


@dataclass
class FmuIlBridge:
    """Steps an FMU and synchronises its variables with an openSDV ILNode.

    variable_map: {fmu_output_var_name: (il_message_name, il_signal_name)}
        FMU output → IL signal write

    input_map: {"MessageName/SignalName": fmu_input_var_name}
        IL signal read → FMU input write (before each step)

    step_size: FMU step size in seconds (default 0.01 s = 10 ms)
    start_time / stop_time: FMU simulation time window (stop_time=None → run until stop())
    """

    fmu_path: str
    il_node: object
    variable_map: Dict[str, Tuple[str, str]] = field(default_factory=dict)
    input_map: Dict[str, str] = field(default_factory=dict)
    step_size: float = 0.01
    start_time: float = 0.0
    stop_time: Optional[float] = None

    def __post_init__(self):
        self._fmu = None
        self._sim = None
        self._t = self.start_time
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self):
        """Initialise the FMU and start the synchronisation thread."""
        try:
            from fmpy import read_model_description, extract
            from fmpy.fmi2 import FMU2Slave
            from fmpy.fmi3 import FMU3Slave
        except ImportError:
            raise ImportError("fmpy is required: pip install fmpy") from None

        md = read_model_description(self.fmu_path)
        unzip_dir = extract(self.fmu_path)
        fmi_version = md.fmiVersion

        if fmi_version.startswith("3"):
            self._fmu = FMU3Slave(
                guid=md.guid,
                unzipDirectory=unzip_dir,
                modelIdentifier=md.coSimulation.modelIdentifier,
                instanceName="FmuIlBridge",
            )
        else:
            self._fmu = FMU2Slave(
                guid=md.guid,
                unzipDirectory=unzip_dir,
                modelIdentifier=md.coSimulation.modelIdentifier,
                instanceName="FmuIlBridge",
            )

        # Build value-reference maps
        self._out_vrs: Dict[str, int] = {}  # fmu_var → vr
        self._in_vrs: Dict[str, int] = {}
        for var in md.modelVariables:
            if var.name in self.variable_map:
                self._out_vrs[var.name] = var.valueReference
            for il_key, fmu_var in self.input_map.items():
                if var.name == fmu_var:
                    self._in_vrs[fmu_var] = var.valueReference

        self._fmu.instantiate()
        self._fmu.setupExperiment(startTime=self.start_time, stopTime=self.stop_time)
        self._fmu.enterInitializationMode()
        self._fmu.exitInitializationMode()

        self._t = self.start_time
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="fmu-il-bridge")
        self._thread.start()

    def stop(self):
        """Stop the synchronisation thread and terminate the FMU."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
        if self._fmu:
            try:
                self._fmu.terminate()
                self._fmu.freeInstance()
            except Exception:
                pass
            self._fmu = None

    def step(self, dt_s: Optional[float] = None):
        """Advance the FMU by one step, sync IL signals. Blocking, single-threaded use."""
        dt = dt_s if dt_s is not None else self.step_size
        with self._lock:
            self._inject_inputs()
            self._fmu.doStep(currentCommunicationPoint=self._t, communicationStepSize=dt)
            self._t += dt
            self._read_outputs()

    def inject(self, il_key: str, value: float):
        """Write an IL signal value directly into the mapped FMU input variable.

        il_key format: "MessageName/SignalName"
        """
        fmu_var = self.input_map.get(il_key)
        if fmu_var is None or self._fmu is None:
            return
        vr = self._in_vrs.get(fmu_var)
        if vr is not None:
            with self._lock:
                self._fmu.setReal([vr], [float(value)])

    def run_loop(self, duration_s: float, step_s: Optional[float] = None):
        """Step the FMU + sync IL signals for *duration_s* seconds in the calling thread.

        Blocks until complete.  Uses real-time pacing (sleeps between steps).
        """
        dt = step_s if step_s is not None else self.step_size
        t_end = time.monotonic() + duration_s
        while time.monotonic() < t_end:
            wall0 = time.monotonic()
            self.step(dt)
            elapsed = time.monotonic() - wall0
            remaining = dt - elapsed
            if remaining > 0:
                time.sleep(remaining)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _loop(self):
        while self._running:
            if self.stop_time is not None and self._t >= self.stop_time:
                break
            wall0 = time.monotonic()
            self.step(self.step_size)
            elapsed = time.monotonic() - wall0
            remaining = self.step_size - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def _inject_inputs(self):
        """Read IL signals and write to FMU input variables."""
        for il_key, fmu_var in self.input_map.items():
            vr = self._in_vrs.get(fmu_var)
            if vr is None:
                continue
            msg_name, sig_name = (il_key.split("/", 1) + [""])[:2]
            value = self.il_node.get_signal(msg_name, sig_name)
            if value is not None:
                self._fmu.setReal([vr], [float(value)])

    def _read_outputs(self):
        """Read FMU output variables and write to IL signals."""
        for fmu_var, (msg_name, sig_name) in self.variable_map.items():
            vr = self._out_vrs.get(fmu_var)
            if vr is None:
                continue
            values = self._fmu.getReal([vr])
            if values:
                self.il_node.set_signal(msg_name, sig_name, float(values[0]))
