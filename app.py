"""OpenRouter Free Key Bench — backend proxy.

Endpoints (all under /api):
  GET  /health          -> liveness + whether a server key is configured
  GET  /key             -> validate key, return limits/usage
  GET  /models          -> free models only (filtered server-side)
  POST /chat            -> non-streaming chat completion
  POST /chat/stream     -> streaming chat completion (SSE passthrough)

Key handling: the client's `Authorization: Bearer <key>` is forwarded to
OpenRouter and never stored or logged. If the client sends none, the optional
server-side OPENROUTER_API_KEY is used as a fallback.
"""
import logging

from flask import Flask, request, jsonify, Response, stream_with_context
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException

import config
import openrouter as orouter

app = Flask(__name__)

CORS(
    app,
    resources={r"/api/*": {"origins": config.ALLOWED_ORIGINS}},
    allow_headers=["Authorization", "Content-Type"],
    methods=["GET", "POST", "OPTIONS"],
)

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=[config.RATE_LIMIT],
    storage_uri="memory://",
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bench")


# ---------- helpers ----------

def resolve_key():
    """Prefer the client's key; fall back to the server key if configured."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        key = auth[7:].strip()
        if key:
            return key
    return config.SERVER_API_KEY or None


def err(status, message):
    return jsonify({"error": {"message": message, "status": status}}), status


def require_key():
    key = resolve_key()
    if not key:
        return None, err(400, "No API key. Send 'Authorization: Bearer <key>' or set OPENROUTER_API_KEY on the server.")
    return key, None


# ---------- routes ----------

@app.get("/api/health")
def health():
    return jsonify({
        "ok": True,
        "service": "openrouter-key-bench",
        "server_key_configured": bool(config.SERVER_API_KEY),
    })


@app.get("/api/key")
def key_info():
    key, error = require_key()
    if error:
        return error
    try:
        return jsonify(orouter.get_key_info(key))
    except orouter.UpstreamError as e:
        return err(e.status, e.message)


@app.get("/api/models")
def models():
    # Auth optional for the catalog; pass it through if present.
    key = resolve_key()
    try:
        data = orouter.list_models(key)
    except orouter.UpstreamError as e:
        return err(e.status, e.message)
    items = data.get("data") or []
    free = [
        {"id": m.get("id"), "name": m.get("name"), "context_length": m.get("context_length")}
        for m in items if orouter.is_free(m)
    ]
    free.sort(key=lambda m: m["id"] or "")
    return jsonify({"data": free, "count": len(free)})


def _validate_chat_body():
    body = request.get_json(silent=True) or {}
    model = body.get("model")
    messages = body.get("messages")
    if not model or not isinstance(messages, list) or not messages:
        return None, err(400, "Body needs a 'model' string and a non-empty 'messages' array.")
    return {"model": model, "messages": messages}, None


@app.post("/api/chat")
def chat():
    key, error = require_key()
    if error:
        return error
    payload, error = _validate_chat_body()
    if error:
        return error
    try:
        return jsonify(orouter.chat(key, payload))
    except orouter.UpstreamError as e:
        return err(e.status, e.message)


@app.post("/api/chat/stream")
def chat_stream():
    key, error = require_key()
    if error:
        return error
    payload, error = _validate_chat_body()
    if error:
        return error
    payload["stream"] = True
    payload["stream_options"] = {"include_usage": True}  # token counts in the final chunk

    try:
        upstream = orouter.open_stream(key, payload)
    except orouter.UpstreamError as e:
        return err(e.status, e.message)

    @stream_with_context
    def generate():
        try:
            for chunk in upstream.iter_content(chunk_size=None):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    resp = Response(generate(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"  # tell nginx not to buffer
    resp.headers["Connection"] = "keep-alive"
    return resp


# ---------- error handlers ----------

@app.errorhandler(429)
def on_ratelimit(e):
    return err(429, "Rate limit exceeded on this proxy. Slow down and retry.")


@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return err(e.code, e.description)
    log.exception("unhandled error")
    return err(500, "Internal server error.")


@app.after_request
def log_request(resp):
    # method/path/status only — never the key or body
    log.info("%s %s -> %s", request.method, request.path, resp.status_code)
    return resp


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=config.PORT, threaded=True, debug=config.DEBUG)
