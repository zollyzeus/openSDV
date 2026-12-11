"""Starts and stops event-script runner processes and forwards their output to the platform log."""
import os
import signal
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from opensdv.config import RUNTIME_DIR

ROOT = Path(__file__).resolve().parent.parent.parent  # project root, so `opensdv` imports in the runner


class EventScriptManager:
    def __init__(self, log, platform_url):
        self.log = log
        self.platform_url = platform_url
        self.runs = {}
        self._lock = threading.Lock()
        self.dir = RUNTIME_DIR / "event_scripts"
        self.dir.mkdir(parents=True, exist_ok=True)

    def start(self, script_path, name, channel="vcan0", database_path=None, budget_ms=10.0):
        run_id = uuid.uuid4().hex[:8]
        cmd = [sys.executable, "-m", "opensdv.scripting.runner", "--script", str(script_path),
               "--channel", channel, "--platform", self.platform_url, "--budget-ms", str(budget_ms)]
        if database_path:
            cmd += ["--database", str(database_path)]
        env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUNBUFFERED": "1"}
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                                cwd=str(ROOT))
        run = {"id": run_id, "script": name, "channel": channel, "pid": proc.pid, "proc": proc,
               "state": "running", "lines": []}
        with self._lock:
            self.runs[run_id] = run
        threading.Thread(target=self._pump, args=(run,), daemon=True, name=f"script-{run_id}").start()
        self.log.add(f"Event script {name} started on {channel} (run {run_id})", source="script")
        return self.describe(run)

    def _pump(self, run):
        for line in run["proc"].stdout:
            line = line.strip()
            if not line:
                continue
            run["lines"].append(line)
            del run["lines"][:-500]
            level = "INFO"
            msg = line
            if line.startswith("{"):
                try:
                    import json
                    rec = json.loads(line)
                    level, msg = rec.get("level", "INFO"), rec.get("msg", line)
                except ValueError:
                    pass
            self.log.add(f"[{run['script']}] {msg}", level=level if level in ("INFO", "WARNING", "ERROR") else "INFO",
                         source="script")
        code = run["proc"].wait()
        run["state"] = "stopped" if code in (0, -signal.SIGTERM) else f"exited({code})"
        self.log.add(f"Event script {run['script']} {run['state']} (run {run['id']})",
                     level="INFO" if run["state"] == "stopped" else "ERROR", source="script")

    def stop(self, run_id):
        run = self.runs.get(run_id)
        if run is None:
            raise KeyError(run_id)
        if run["proc"].poll() is None:
            run["proc"].send_signal(signal.SIGTERM)
            try:
                run["proc"].wait(timeout=5)
            except subprocess.TimeoutExpired:
                run["proc"].kill()
        return self.describe(run)

    def describe(self, run):
        return {"id": run["id"], "script": run["script"], "channel": run["channel"], "pid": run["pid"],
                "state": "running" if run["proc"].poll() is None else run["state"]}

    def list(self):
        return [self.describe(r) for r in self.runs.values()]
