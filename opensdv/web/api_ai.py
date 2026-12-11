"""AI-assisted test generation REST API."""
from flask import Blueprint, request

from opensdv.auth import require_role
from opensdv.runtime import dbcs
from opensdv.runtime import log
from opensdv.runtime import scripts
import opensdv.testing.ai_gen as ai_gen

bp = Blueprint("ai_api", __name__, url_prefix="/api/v1")


@bp.get("/ai/status")
def ai_status():
    return {"ollama": ai_gen.OLLAMA, "model": ai_gen.MODEL, "reachable": ai_gen.ollama_available()}, 200


@bp.post("/ai/generate-test")
def generate_test():
    body = request.get_json(silent=True) or {}
    msgs = dbcs.messages(body.get("dbc_id", ""))
    if msgs is None:
        return {"error": "unknown DBC"}, 404
    name = body.get("message")
    msg = next((m for m in msgs if m["name"] == name), None) if name else (msgs[0] if msgs else None)
    if msg is None:
        return {"error": "no such message in that DBC"}, 404
    try:
        text, mode = ai_gen.generate(msg, body.get("goal", ""), use_llm=body.get("use_llm"))
    except SyntaxError as e:
        return {"error": f"generated script did not parse: {e}"}, 502
    except Exception as e:
        return {"error": f"generation failed: {e}"}, 502
    rec = scripts.add(f"gen_{msg['name']}.py", text)
    log.add(f"Test generated for {msg['name']} via {mode}", source="ai")
    return {"script": rec, "mode": mode, "source": text}, 201


# ── Round 123: AI test generation improvements ─────────────────────────────────

@bp.post("/ai/generate-test/batch")
@require_role("tester")
def generate_test_batch():
    """Generate tests for multiple DBC messages at once."""
    body = request.get_json(silent=True) or {}
    dbc_id = body.get("dbc_id", "")
    msgs = dbcs.messages(dbc_id)
    if msgs is None:
        return {"error": "unknown DBC"}, 404
    goal = body.get("goal", "")
    names = body.get("messages")
    if names:
        msgs = [m for m in msgs if m["name"] in names]
    results = []
    for msg in msgs[:10]:  # cap at 10 to avoid long waits
        try:
            text, mode = ai_gen.generate(msg, goal, use_llm=body.get("use_llm"))
            rec = scripts.add(f"gen_{msg['name']}.py", text)
            results.append({"message": msg["name"], "script": rec, "mode": mode})
        except Exception as e:
            results.append({"message": msg["name"], "error": str(e)})
    log.add(f"Batch AI test generation: {len(results)} messages", source="ai")
    return {"results": results, "count": len(results)}, 201


@bp.get("/ai/models")
@require_role("viewer")
def list_ai_models():
    """List available AI models for test generation."""
    available = ai_gen.ollama_available()
    return {"ollama_available": available, "configured_model": ai_gen.MODEL,
            "ollama_url": ai_gen.OLLAMA, "use_llm": available}, 200
