"""Test-script generation from a DBC database.

Uses a local Ollama model when reachable (default qwen2.5-coder:7b on the RTX 4090). Otherwise falls
back to a deterministic template that checks every signal stays inside its DBC range. Either way the
script is syntax-checked before it is returned.
"""
import ast
import json
import os
import re
import urllib.error
import urllib.request

OLLAMA = os.environ.get("OPENSDV_OLLAMA", "http://127.0.0.1:11434")
MODEL = os.environ.get("OPENSDV_MODEL", "qwen3:latest")  # verified: correct signal names with think=false

API_DOC = """Test scripts run as Python. Import helpers from the platform test kit:
  from opensdv.testkit import bus, expect
  bus.signal(name) -> latest physical value or None (signals older than 1 s are None)
  bus.wait_signal(name, predicate, timeout=5) -> value or None
  bus.send(can_id:int, data_hex:str)
  expect(condition, message) -> raises on failure
Write only the script, no prose, no markdown fences."""


def describe(msg):
    sigs = "; ".join(f"{s['name']} ({s['unit'] or 'no unit'}, range {s['min']}..{s['max']})"
                     for s in msg["signals"])
    return f"message {msg['name']} id {msg['id_hex']}: {sigs}"


def template_script(msg):
    lines = ["from opensdv.testkit import bus, expect", "",
             f"# Generated from DBC message {msg['name']} ({msg['id_hex']}): every signal stays in range."]
    for s in msg["signals"]:
        lines.append(f"v = bus.wait_signal({s['name']!r}, lambda v: True, timeout=3)")
        lines.append(f"expect(v is not None, {s['name'] + ' not received'!r})")
        lines.append(f"expect({s['min']} <= v <= {s['max']}, "
                     f"'{s['name']} out of range: %s' % v)")
    lines.append("print('all signals in range')")
    return "\n".join(lines) + "\n"


def llm_script(msg, goal):
    names = ", ".join(repr(s["name"]) for s in msg["signals"])
    prompt = (f"{API_DOC}\n\nDBC message: {describe(msg)}\n"
              f"Signal names are exactly: {names}. Use these exact strings, with no message prefix.\n"
              "Guard against None values from wait_signal before comparing.\n"
              f"Goal: {goal}\nWrite a short test that checks the goal on this message's signals.")
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0.1}}).encode()
    req = urllib.request.Request(OLLAMA + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        text = json.loads(r.read())["response"]
    text = text.strip()
    if text.startswith("```"):
        text = "\n".join(l for l in text.splitlines() if not l.startswith("```"))
    return text + "\n"


def unbounded_loops(text):
    """True if the script contains `while True` (or any constant-true while): it would run until timeout."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value:
            return True
    return False


def referenced_signals(text):
    return set(re.findall(r"(?:wait_signal|signal)\(\s*['\"]([^'\"]+)['\"]", text))


def ollama_available():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2):
            return True
    except (urllib.error.URLError, OSError):
        return False


def generate(msg, goal="", use_llm=None):
    """Returns (script_text, mode). Raises ValueError if the generated script does not parse."""
    if use_llm is None:
        use_llm = ollama_available()
    text, mode = None, "template"
    if use_llm:
        candidate = llm_script(msg, goal or "signals stay within DBC range")
        known = {s["name"] for s in msg["signals"]}
        if unbounded_loops(candidate):
            mode = "template (llm wrote an unbounded loop)"
        elif not referenced_signals(candidate) <= known:  # signal names must exist in the database
            mode = "template (llm referenced unknown signals)"
        else:
            text, mode = candidate, f"llm:{MODEL}"
    if text is None:
        text = template_script(msg)
    ast.parse(text)  # syntax check before the script is stored
    return text, mode
