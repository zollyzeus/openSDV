"""Test scripts: Python files run as separate processes against the platform REST API.

Exit code 0 = pass. An expectation failure (or AssertionError) = fail. Any other exit = error.
Scripts are the engineer's own code and run with the platform user's privileges.
"""
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from opensdv.config import RUNTIME_DIR

ROOT = Path(__file__).resolve().parent.parent.parent  # project root, so `opensdv.testkit` imports


class ScriptStore:
    def __init__(self, base_url="http://127.0.0.1:9000", timeout=60):
        self.dir = RUNTIME_DIR / "scripts"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self.timeout = timeout
        self.scripts = {}
        self.runs = []
        self._lock = threading.Lock()

    def add(self, filename, text):
        if not filename.endswith(".py"):
            raise ValueError("test scripts must be .py files")
        sid = uuid.uuid4().hex[:8]
        path = self.dir / f"{sid}_{Path(filename).name}"
        path.write_text(text)
        self.scripts[sid] = {"id": sid, "name": Path(filename).name, "path": str(path)}
        return self.scripts[sid]

    def clear(self):
        self.scripts.clear()

    def run(self, sid, base_url=None):
        script = self.scripts.get(sid)
        if script is None:
            raise KeyError(sid)
        env = {**os.environ, "OPENSDV_URL": base_url or self.base_url, "PYTHONPATH": str(ROOT),
               "PYTHONUNBUFFERED": "1"}
        started = time.time()
        try:
            proc = subprocess.run([sys.executable, script["path"]], capture_output=True, text=True,
                                  timeout=self.timeout, env=env, cwd=str(self.dir))
            output = proc.stdout + proc.stderr
            status = _classify(proc.returncode, output)
        except subprocess.TimeoutExpired as e:
            output = (e.stdout or "") + (e.stderr or "") if isinstance(e.stdout, str) else "timeout"
            status = "error"
            output += f"\n[timeout after {self.timeout}s]"
        record = {"id": uuid.uuid4().hex[:8], "script_id": sid, "script": script["name"], "status": status,
                  "started": started, "duration_s": round(time.time() - started, 3), "output": output[-20000:]}
        with self._lock:
            self.runs.append(record)
        return record


def _classify(returncode, output):
    if returncode == 0:
        return "pass"
    if "ExpectationFailed" in output or "AssertionError" in output:
        return "fail"
    return "error"
