"""A real-time tick, modelled on an RTOS scheduler: one absolute-deadline heartbeat drives every
periodic task in the platform (CAN node transmission, polling, housekeeping), instead of each
task sleeping on its own relative timer in its own thread. That older pattern is how a desktop
app behaves, not a time-bound embedded system: N independent sleepers drift apart from each
other and from wall-clock time, with no way to see how late anything ran.

Here, one thread ticks at a fixed rate using absolute deadlines (`next_deadline += tick_period`,
never `+= elapsed`), so ticks do not accumulate drift the way repeated relative sleeps do. Tasks
register a period in whole ticks and run when due, in registration order, inside the tick thread.
A task's measured duration and overrun count are tracked individually, so "is this time-bound
system actually keeping up" is a question with a real, inspectable answer (`stats()`,
`GET /api/v1/platform/rt-tick`) instead of a guess.

A task must not block: it runs inside the shared tick thread, so a slow or sleeping task delays
every other task's tick. Work that genuinely needs a delay (e.g. a fault-injected transmission
delay) must schedule itself for a later time off the tick thread, not sleep inside its callback.
"""
import threading
import time
from dataclasses import dataclass, field

DEFAULT_TICK_HZ = 1000  # 1ms tick: CAN periods in the platform are specified in whole milliseconds


@dataclass
class _Task:
    name: str
    period_ticks: int
    fn: object
    next_due: int
    runs: int = 0
    overruns: int = 0
    errors: int = 0
    last_error: str = ""
    last_duration_s: float = 0.0
    max_duration_s: float = 0.0
    last_beat_at: float = 0.0


class RtScheduler:
    """One tick thread; many registered periodic tasks. Call `register` to add a task and it
    starts the tick thread automatically if it is not already running (so code that creates and
    starts things directly, as the tests do, does not need to also wire up a global startup
    hook). `start`/`stop` are for an explicit service lifecycle (see `opensdv/web/app.py`)."""

    def __init__(self, tick_hz=DEFAULT_TICK_HZ):
        self.tick_hz = tick_hz
        self.tick_period_s = 1.0 / tick_hz
        self._tasks = {}
        self._lock = threading.Lock()
        self._stop_evt = None
        self._thread = None
        self.tick_count = 0
        self.started_at = None
        self._jitter_ewma_s = 0.0
        self._max_jitter_s = 0.0
        # Jitter histogram: 10 µs buckets, 0–1 ms (100 buckets) + overflow
        self._jitter_hist = [0] * 101  # index 100 = overflow (> 1 ms)

    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        with self._lock:
            if self.running():
                return
            self._stop_evt = threading.Event()
            self.tick_count = 0
            self.started_at = time.time()
            self._jitter_ewma_s = 0.0
            self._max_jitter_s = 0.0
            self._jitter_hist = [0] * 101
            self._thread = threading.Thread(target=self._run, args=(self._stop_evt,),
                                            daemon=True, name="rt-tick")
            self._thread.start()

    def stop(self):
        stop_evt, thread = self._stop_evt, self._thread
        if stop_evt:
            stop_evt.set()
        if thread:
            thread.join(timeout=2)
        with self._lock:
            self._thread = None
            self._tasks.clear()

    def register(self, name, period_ms, fn):
        """Register (or replace) a periodic task. `period_ms` is rounded up to a whole tick."""
        period_ticks = max(1, round(period_ms / 1000.0 / self.tick_period_s))
        with self._lock:
            self._tasks[name] = _Task(name=name, period_ticks=period_ticks, fn=fn,
                                      next_due=self.tick_count + period_ticks)
        self.start()  # a task is only useful once the tick is running; starting twice is a no-op

    def unregister(self, name):
        with self._lock:
            self._tasks.pop(name, None)

    def mark_beat(self, name):
        """Record a real, inspectable heartbeat for a registered task (see `stats()`'s
        `last_beat_at`), so a task registered with no application-specific callback still
        proves it executes rather than sitting inert between dispatcher ticks."""
        with self._lock:
            task = self._tasks.get(name)
            if task is not None:
                task.last_beat_at = time.time()

    def _run(self, stop_evt):
        next_deadline = time.perf_counter() + self.tick_period_s
        while not stop_evt.is_set():
            now = time.perf_counter()
            remaining = next_deadline - now
            if remaining > 0:
                time.sleep(remaining)
            actual = time.perf_counter()
            jitter = actual - next_deadline  # how late this tick actually fired, vs its deadline
            self._max_jitter_s = max(self._max_jitter_s, jitter)
            self._jitter_ewma_s = 0.9 * self._jitter_ewma_s + 0.1 * jitter
            # Histogram: 10 µs buckets
            bucket = min(100, int(jitter * 100_000))  # each bucket = 10 µs
            self._jitter_hist[bucket] += 1
            self.tick_count += 1
            self._dispatch_due()
            next_deadline += self.tick_period_s  # absolute scheduling: ticks never accumulate drift
            if next_deadline < actual:
                next_deadline = actual + self.tick_period_s  # fell behind by a tick or more: resync, don't burst

    def _dispatch_due(self):
        with self._lock:
            due = [t for t in self._tasks.values() if self.tick_count >= t.next_due]
        for task in due:
            t0 = time.perf_counter()
            try:
                task.fn()
            except Exception as e:
                task.errors += 1
                task.last_error = f"{type(e).__name__}: {e}"
            duration = time.perf_counter() - t0
            task.runs += 1
            task.last_duration_s = duration
            task.max_duration_s = max(task.max_duration_s, duration)
            if duration > task.period_ticks * self.tick_period_s:
                task.overruns += 1
            task.next_due += task.period_ticks

    def stats(self):
        with self._lock:
            tasks = [{"name": t.name, "period_ms": round(t.period_ticks * self.tick_period_s * 1000, 3),
                      "runs": t.runs, "overruns": t.overruns, "errors": t.errors, "last_error": t.last_error,
                      "last_duration_ms": round(t.last_duration_s * 1000, 4),
                      "max_duration_ms": round(t.max_duration_s * 1000, 4),
                      "last_beat_at": t.last_beat_at}
                     for t in self._tasks.values()]
        hist = list(self._jitter_hist)
        total = sum(hist)
        p50, p95, p99 = self._hist_percentile(hist, total, (50, 95, 99))
        return {"running": self.running(), "tick_hz": self.tick_hz, "tick_count": self.tick_count,
                "uptime_s": round(time.time() - self.started_at, 3) if self.started_at else 0.0,
                "jitter_ms": round(self._jitter_ewma_s * 1000, 4),
                "max_jitter_ms": round(self._max_jitter_s * 1000, 4),
                "jitter_p50_us": p50, "jitter_p95_us": p95, "jitter_p99_us": p99,
                "jitter_hist": hist,
                "tasks": tasks}

    @staticmethod
    def _hist_percentile(hist: list, total: int, percentiles: tuple) -> list:
        """Return the bucket midpoint (in µs, 10 µs/bucket) at each percentile."""
        if total == 0:
            return [0] * len(percentiles)
        result = []
        for pct in percentiles:
            target = total * pct / 100
            cumulative = 0
            for idx, count in enumerate(hist):
                cumulative += count
                if cumulative >= target:
                    result.append(idx * 10)  # µs (10 µs per bucket)
                    break
            else:
                result.append(len(hist) * 10)
        return result


rt = RtScheduler()
