"""Prometheus exposition at GET /metrics.

Every value is read from live platform state at scrape time (a custom collector, not a set of static
counters), so the numbers move with real activity:

  opensdv_can_frames_total{channel}          counter, frames seen by the bus monitor (ChannelStats.total)
  opensdv_can_frames_per_second{channel}     gauge, frames in the last ChannelStats window / observed span
  opensdv_can_bus_load_percent{channel}      gauge, ChannelStats bus load over the same window
  opensdv_vecu_state{ecu_id,name,platform}   gauge, 0 = stopped, 1 = running, 2 = error
  opensdv_rt_*                               real-time tick scheduler health (rtsched.stats())
  opensdv_pipeline_verdicts{verdict}         gauge, pipeline jobs in the retained job history
                                             (pass / fail / error / cancelled). A gauge, not a counter:
                                             the job queue prunes old finished jobs, so the count can
                                             go down, and a Prometheus counter must not.
"""
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, ProcessCollector, generate_latest
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily
from flask import Response

from opensdv.core.rtsched import rt
from opensdv.runtime import channel_stats, jobs
from opensdv.web.api_platform import manager as vecu_manager

ECU_STATE = {"stopped": 0, "running": 1, "error": 2}


class PlatformCollector:
    def collect(self):
        yield from self._can()
        yield from self._vecus()
        yield from self._rt()
        yield from self._pipelines()

    def _can(self):
        frames = CounterMetricFamily("opensdv_can_frames", "CAN frames received per channel", labels=["channel"])
        fps = GaugeMetricFamily("opensdv_can_frames_per_second", "CAN frames per second, recent window",
                                labels=["channel"])
        load = GaugeMetricFamily("opensdv_can_bus_load_percent", "Estimated bus load, recent window",
                                 labels=["channel"])
        for channel, stats in list(channel_stats.items()):
            frames.add_metric([channel], stats.total)
            fps.add_metric([channel], stats.frames_per_second())
            load.add_metric([channel], stats.snapshot()["bus_load_percent"])
        yield frames
        yield fps
        yield load

    def _vecus(self):
        state = GaugeMetricFamily("opensdv_vecu_state", "vECU state: 0 stopped, 1 running, 2 error",
                                  labels=["ecu_id", "name", "platform"])
        for ecu in list(vecu_manager.ecus.values()):
            value = ECU_STATE.get(ecu.to_dict()["state"], 2)
            state.add_metric([ecu.id, ecu.name, ecu.platform], value)
        yield state

    def _rt(self):
        s = rt.stats()
        ticks = CounterMetricFamily("opensdv_rt_ticks", "Real-time scheduler ticks since start")
        ticks.add_metric([], s["tick_count"])
        yield ticks
        running = GaugeMetricFamily("opensdv_rt_running", "1 if the real-time tick thread is running")
        running.add_metric([], 1 if s["running"] else 0)
        yield running
        jitter = GaugeMetricFamily("opensdv_rt_jitter_ms", "Tick jitter, EWMA, milliseconds")
        jitter.add_metric([], s["jitter_ms"])
        yield jitter
        max_jitter = GaugeMetricFamily("opensdv_rt_max_jitter_ms", "Largest tick jitter since start, milliseconds")
        max_jitter.add_metric([], s["max_jitter_ms"])
        yield max_jitter
        runs = CounterMetricFamily("opensdv_rt_task_runs", "Runs per real-time task", labels=["task"])
        overruns = CounterMetricFamily("opensdv_rt_task_overruns", "Runs longer than the task period",
                                       labels=["task"])
        errors = CounterMetricFamily("opensdv_rt_task_errors", "Runs that raised an exception", labels=["task"])
        max_dur = GaugeMetricFamily("opensdv_rt_task_max_duration_ms", "Longest run per task, milliseconds",
                                    labels=["task"])
        for t in s["tasks"]:
            runs.add_metric([t["name"]], t["runs"])
            overruns.add_metric([t["name"]], t["overruns"])
            errors.add_metric([t["name"]], t["errors"])
            max_dur.add_metric([t["name"]], t["max_duration_ms"])
        for m in (runs, overruns, errors, max_dur):
            yield m

    def _pipelines(self):
        counts = {"pass": 0, "fail": 0, "error": 0, "cancelled": 0}
        for job in jobs.list("pipeline"):
            if job.status == "done":
                verdict = (job.result or {}).get("verdict")
                counts["pass" if verdict == "pass" else "fail"] += 1
            elif job.status == "failed":
                counts["error"] += 1
            elif job.status == "cancelled":
                counts["cancelled"] += 1
        family = GaugeMetricFamily("opensdv_pipeline_verdicts",
                                   "Pipeline runs in the retained job history, by verdict",
                                   labels=["verdict"])
        for verdict, n in counts.items():
            family.add_metric([verdict], n)
        yield family


_registry = CollectorRegistry(auto_describe=True)
_registry.register(PlatformCollector())
ProcessCollector(registry=_registry)


def register(app):
    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(_registry), mimetype=CONTENT_TYPE_LATEST)
