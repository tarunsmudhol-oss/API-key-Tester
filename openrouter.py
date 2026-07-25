"""Minimal OpenRouter client. Never logs keys. Normalizes upstream errors."""
import requests
import config


class UpstreamError(Exception):
    """Raised for any non-2xx or connectivity problem talking to OpenRouter."""
    def __init__(self, status, message, payload=None):
        self.status = status
        self.message = message
        self.payload = payload
        super().__init__(message)


def _request(method, path, api_key=None, json_body=None, stream=False):
    url = f"{config.OPENROUTER_BASE}{path}"
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if json_body is not None:
        headers["Content-Type"] = "application/json"
    try:
        return requests.request(
            method, url, headers=headers, json=json_body,
            stream=stream, timeout=config.REQUEST_TIMEOUT,
        )
    except requests.Timeout:
        raise UpstreamError(504, "OpenRouter request timed out.")
    except requests.RequestException:
        raise UpstreamError(502, "Could not reach OpenRouter.")


def _error_message(resp):
    try:
        data = resp.json()
    except ValueError:
        return None, None
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return err.get("message"), data
        if isinstance(err, str):
            return err, data
    return None, data


def _handle(resp):
    if not resp.ok:
        msg, payload = _error_message(resp)
        raise UpstreamError(resp.status_code, msg or f"OpenRouter returned {resp.status_code}.", payload)
    try:
        return resp.json()
    except ValueError:
        raise UpstreamError(502, "OpenRouter returned a non-JSON response.")


def get_key_info(api_key):
    """GET /key — validates the key and returns limits/usage."""
    return _handle(_request("GET", "/key", api_key=api_key))


def list_models(api_key=None):
    """GET /models — full catalog (auth optional)."""
    return _handle(_request("GET", "/models", api_key=api_key))


def chat(api_key, payload):
    """POST /chat/completions — non-streaming."""
    return _handle(_request("POST", "/chat/completions", api_key=api_key, json_body=payload))


def open_stream(api_key, payload):
    """POST /chat/completions with stream=True. Returns the live response to iterate.
    Raises UpstreamError if the request fails before streaming starts."""
    resp = _request("POST", "/chat/completions", api_key=api_key, json_body=payload, stream=True)
    if not resp.ok:
        msg, payload_json = _error_message(resp)
        status = resp.status_code
        resp.close()
        raise UpstreamError(status, msg or f"OpenRouter returned {status}.", payload_json)
    return resp


def is_free(model):
    pricing = model.get("pricing") or {}
    zero = str(pricing.get("prompt")) == "0" and str(pricing.get("completion")) == "0"
    return zero or str(model.get("id", "")).endswith(":free")
