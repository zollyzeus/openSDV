"""Job queue: status transitions, cooperative cancel and failure, without the network."""
import threading
import time

from opensdv.testing.jobs import JobQueue, JobCancelled


def _wait(q, job, timeout=5):
    deadline = time.time() + timeout
    while job.status not in ("done", "failed", "cancelled") and time.time() < deadline:
        time.sleep(0.01)
    return job


def test_job_runs_and_reports_result_and_progress():
    q = JobQueue()
    seen = []

    def work(ctx, n):
        ctx.progress(50, "halfway")
        seen.append(ctx.cancelled)
        return {"n": n * 2}

    job = _wait(q, q.submit("demo", work, 21))
    assert job.status == "done" and job.result == {"n": 42}
    assert job.progress == 100 and job.stage == "done" and seen == [False]
    assert q.get(job.id) is job and q.list("demo")[0] is job


def test_failure_is_recorded_not_raised():
    q = JobQueue()

    def boom(ctx):
        raise ValueError("bad input")

    job = _wait(q, q.submit("demo", boom))
    assert job.status == "failed" and job.error == "ValueError: bad input"


def test_cancel_while_queued_never_starts():
    q = JobQueue()
    gate = threading.Event()
    q.submit("demo", lambda ctx: gate.wait(5))  # occupies the single worker
    ran = []
    job = q.submit("demo", lambda ctx: ran.append(1))
    assert q.cancel(job.id).status == "cancelled"
    gate.set()
    time.sleep(0.2)
    assert ran == [] and job.status == "cancelled"


def test_cancel_running_job_is_cooperative():
    q = JobQueue()
    started = threading.Event()

    def loop(ctx):
        started.set()
        for _ in range(500):
            ctx.check_cancelled()
            time.sleep(0.01)
        return "finished"

    job = q.submit("demo", loop)
    started.wait(5)
    q.cancel(job.id)
    _wait(q, job)
    assert job.status == "cancelled" and job.result is None


def test_cancel_finished_job_is_a_no_op():
    q = JobQueue()
    job = _wait(q, q.submit("demo", lambda ctx: 1))
    assert q.cancel(job.id).status == "done"
    assert q.cancel("nope") is None


def test_cancel_is_not_swallowed_by_generic_handlers():
    q = JobQueue()

    def step_with_handler(ctx):
        try:
            raise JobCancelled()
        except Exception:  # would catch a plain Exception subclass
            return "swallowed"

    job = _wait(q, q.submit("demo", step_with_handler))
    assert job.status == "cancelled"
