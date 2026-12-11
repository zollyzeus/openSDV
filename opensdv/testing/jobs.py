"""Background job queue: long V&V work (pipeline runs, and later test units) runs on a worker thread
instead of blocking the HTTP request. Clients poll a job's status and progress, or listen for the
"job" SocketIO event, and read the result once it is done.

Jobs run one at a time on a single worker thread. The pipeline uses process-wide state (the fault
injector, the signal store, the vECU and node registries), so two pipelines must not overlap.

Cancellation is cooperative and best effort. Python threads cannot be killed, so a cancel request
only sets a flag. The job function checks the flag between steps (and inside the vECU boot wait).
A test script that is already running is a blocking subprocess, so the cancel takes effect when that
script exits or times out. A job cancelled while still queued never starts.
"""
import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

import opensdv.core.events as events

log = logging.getLogger(__name__)

FINISHED = ("done", "failed", "cancelled")
KEEP_FINISHED = 200  # finished jobs kept for polling; older ones are dropped


class JobCancelled(BaseException):
    """Raised inside a job function when cancellation was requested. A BaseException, so that the
    generic `except Exception` handlers in the pipeline steps do not swallow it."""


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"  # queued | running | done | failed | cancelled
    progress: int = 0  # percent, 0-100
    stage: str = "queued"  # text describing the current step
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    result: Any = None
    error: Optional[str] = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _stage_patched: bool = field(default=False, repr=False, compare=False)

    def to_dict(self, result=True):
        end = self.finished_at or time.time()
        out = {"id": self.id, "kind": self.kind, "status": self.status, "progress": self.progress,
               "stage": self.stage, "created_at": self.created_at, "started_at": self.started_at,
               "finished_at": self.finished_at,
               "duration_s": round(end - self.started_at, 3) if self.started_at else None,
               "error": self.error, "cancel_requested": self.cancel_event.is_set()}
        if result:
            out["result"] = self.result
        return out


class JobContext:
    """Handed to a job function as its first argument. It reports progress and checks for cancellation."""

    def __init__(self, job, queue):
        self._job = job
        self._queue = queue

    @property
    def cancelled(self):
        return self._job.cancel_event.is_set()

    def check_cancelled(self):
        if self.cancelled:
            raise JobCancelled()

    def progress(self, percent=None, stage=None):
        if percent is not None:
            self._job.progress = max(0, min(100, int(percent)))
        if stage is not None:
            self._job.stage = stage
        self._queue._emit(self._job)


class NullContext:
    """Stands in for a JobContext when a job function runs outside the queue (for example in tests)."""
    cancelled = False

    def check_cancelled(self):
        pass

    def progress(self, percent=None, stage=None):
        pass


NULL_CONTEXT = NullContext()


class JobQueue:
    def __init__(self, keep=KEEP_FINISHED):
        self._jobs = {}  # id -> Job, insertion order = submission order
        self._lock = threading.Lock()
        self._pending = queue.Queue()
        self._keep = keep
        threading.Thread(target=self._work, daemon=True, name="job-worker").start()

    def submit(self, kind, fn, *args, **kwargs):
        """Queue fn(ctx, *args, **kwargs) to run on the worker. Returns the Job immediately."""
        job = Job(id=uuid.uuid4().hex[:12], kind=kind)
        with self._lock:
            self._jobs[job.id] = job
            self._prune()
        self._pending.put((job, fn, args, kwargs))
        self._emit(job)
        return job

    def get(self, job_id):
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, kind=None):
        """Newest first."""
        with self._lock:
            jobs = list(self._jobs.values())
        jobs.reverse()
        return [j for j in jobs if kind is None or j.kind == kind]

    def cancel(self, job_id):
        """Request cancellation. Returns the Job, or None if unknown. A finished job is returned unchanged;
        callers can tell from its status. A queued job is cancelled at once."""
        job = self.get(job_id)
        if job is None:
            return None
        with self._lock:
            if job.status in FINISHED:
                return job
            job.cancel_event.set()
            if job.status == "queued":
                job.status = "cancelled"
                job.stage = "cancelled before start"
                job.finished_at = time.time()
        self._emit(job)
        return job

    # internals

    def _work(self):
        while True:
            job, fn, args, kwargs = self._pending.get()
            with self._lock:
                if job.cancel_event.is_set():  # cancelled while queued
                    job.status = "cancelled"
                    job.stage = "cancelled before start"
                    job.finished_at = job.finished_at or time.time()
                    skip = True
                else:
                    job.status = "running"
                    job.started_at = time.time()
                    job.stage = "starting"
                    skip = False
            self._emit(job)
            if skip:
                continue
            ctx = JobContext(job, self)
            try:
                result = fn(ctx, *args, **kwargs)
            except JobCancelled:
                self._finish(job, "cancelled", stage="cancelled")
            except Exception as e:
                log.exception("job %s (%s) failed", job.id, job.kind)
                self._finish(job, "failed", error=f"{type(e).__name__}: {e}", stage="failed")
            else:
                job.result = result
                self._finish(job, "done", progress=100, stage="done")

    def _finish(self, job, status, error=None, progress=None, stage=None):
        with self._lock:
            job.status = status
            job.finished_at = time.time()
            job.error = error
            if not job._stage_patched:
                if progress is not None:
                    job.progress = progress
                if stage is not None:
                    job.stage = stage
        self._emit(job)

    def _prune(self):
        # drop the oldest finished jobs once there are more than `keep`
        excess = len(self._jobs) - self._keep
        for jid in [j.id for j in self._jobs.values() if j.status in FINISHED][:max(0, excess)]:
            del self._jobs[jid]

    def _emit(self, job):
        try:
            events.emit("job", job.to_dict(result=False))
        except Exception:  # live updates are best effort; never fail a job over them
            log.debug("job event emit failed", exc_info=True)
