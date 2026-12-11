"""Stimulus generator: inject scripted sequences of CAN frames with controlled inter-step timing.

A stimulus defines a list of steps, each with a delay and a frame to send. The sequence
runs once (loop=False) or repeats until explicitly stopped (loop=True). Frames are injected
via Trace.add() so all registered listeners (DBC decode, signal stats, J1939) fire.
"""
import threading
import time
import uuid


class StimulusJob:
    """Runs a list of {delay_ms, id, data} steps, optionally looping."""

    def __init__(self, job_id, steps, trace, loop=False, name=""):
        self.id = job_id
        self.name = name
        self.loop = bool(loop)
        self.steps = steps          # list of (delay_s, can_id, data_bytes)
        self.total_steps = len(steps)
        self.frames_sent = 0
        self.runs_completed = 0
        self.status = "pending"
        self._trace = trace
        self._stop = threading.Event()
        self._paused = threading.Event()  # set = paused
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"stim-{job_id[:8]}"
        )

    def start(self):
        self.status = "running"
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._paused.clear()

    def pause(self):
        if self.status == "running":
            self._paused.set()
            self.status = "paused"

    def resume(self):
        if self.status == "paused":
            self.status = "running"
            self._paused.clear()

    def _run(self):
        try:
            while True:
                for delay_s, can_id, data in self.steps:
                    if self._stop.is_set():
                        self.status = "stopped"
                        return
                    while self._paused.is_set():
                        if self._stop.is_set():
                            self.status = "stopped"
                            return
                        self._stop.wait(0.05)
                    if delay_s > 0:
                        self._stop.wait(delay_s)
                        if self._stop.is_set():
                            self.status = "stopped"
                            return
                    self._trace.add(can_id, data)
                    self.frames_sent += 1
                self.runs_completed += 1
                if not self.loop:
                    break
            self.status = "done"
        except Exception as exc:
            self.status = "error"
            self._error = str(exc)

    def describe(self):
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "loop": self.loop,
            "total_steps": self.total_steps,
            "frames_sent": self.frames_sent,
            "runs_completed": self.runs_completed,
            "paused": self._paused.is_set(),
        }


def _parse_steps(raw_steps):
    """Validate and convert [{delay_ms, id, data}, ...] to [(delay_s, can_id, bytes)]."""
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("steps must be a non-empty list")
    out = []
    for i, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            raise ValueError(f"step {i} must be an object")
        try:
            delay_s = float(step.get("delay_ms", 0)) / 1000.0
            can_id = int(str(step["id"]), 0)
            data = bytes.fromhex(str(step.get("data", "")))
        except (KeyError, ValueError, TypeError) as e:
            raise ValueError(f"step {i}: {e}")
        if len(data) > 64:
            raise ValueError(f"step {i}: data too long ({len(data)} bytes; max 64)")
        out.append((delay_s, can_id, data))
    return out


class StimulusRegistry:
    def __init__(self):
        self._jobs = {}

    def create(self, raw_steps, trace, loop=False, name=""):
        steps = _parse_steps(raw_steps)
        job = StimulusJob(uuid.uuid4().hex, steps, trace, loop=loop, name=name)
        self._jobs[job.id] = job
        job.start()
        return job

    def get(self, job_id):
        return self._jobs.get(job_id)

    def stop(self, job_id):
        job = self._jobs.pop(job_id, None)
        if job:
            job.stop()
        return job is not None

    def list_all(self):
        return [j.describe() for j in self._jobs.values()]

    def create_ramp(self, can_id, byte_offset, from_value, to_value, steps, period_ms, trace, name=""):
        """Create a ramp stimulus: linearly interpolate a payload byte over `steps` frames."""
        raw_steps = []
        for i in range(steps):
            frac = i / max(steps - 1, 1)
            val = int(round(from_value + frac * (to_value - from_value))) & 0xFF
            data = bytearray(1)
            data[0] = val
            raw_steps.append({"id": can_id, "data": data.hex(), "delay_ms": period_ms})
        return self.create(raw_steps, trace, loop=False, name=name or f"ramp_{can_id:03X}")
