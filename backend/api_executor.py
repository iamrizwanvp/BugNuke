"""Normalized API execution adapters with redacted result records."""
from __future__ import annotations
import json
import subprocess
import urllib.request
from typing import Any, Callable
from .api_safety import redact, assertions

class APIExecutionError(RuntimeError):
    pass

def execute_http(request: dict[str, Any], *, opener=urllib.request.urlopen) -> dict[str, Any]:
    method = str(request.get("method", "GET")).upper()
    url = str(request.get("url", ""))
    if not url.startswith(("http://", "https://")):
        raise APIExecutionError("API URL must use HTTP or HTTPS.")
    body = request.get("body")
    encoded = json.dumps(body).encode() if isinstance(body, (dict, list)) else (body.encode() if isinstance(body, str) else None)
    # Credentials are supplied by the authenticated environment broker. They
    # may be sent to the target, but are never copied into the normalized
    # response/report payload (which is redacted below).
    req = urllib.request.Request(url, data=encoded, headers={str(k): str(v) for k, v in request.get("headers", {}).items()}, method=method)
    try:
        with opener(req, timeout=min(float(request.get("timeout", 15)), 60)) as response:
            raw = response.read(2 * 1024 * 1024)
            text = raw.decode("utf-8", errors="replace")
            return {"status": response.status, "headers": redact(dict(response.headers.items())), "body": text[:1_000_000], "assertions": assertions({"status": response.status, "headers": {k.lower(): v for k, v in response.headers.items()}, "body": text}, status=request.get("expected_status"), headers=request.get("expected_headers"), body_contains=request.get("body_contains"))}
    except Exception as error:
        raise APIExecutionError("API request failed.") from error

def execute_postman(collection_path: str, *, command: str = "postman", runner: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    """Run a local pinned Postman CLI against a reviewed file; no cloud account is used."""
    try:
        result = runner([command, "collection", "run", collection_path, "--reporters", "json"], capture_output=True, text=True, timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise APIExecutionError("Postman CLI is unavailable or timed out.") from error
    if result.returncode != 0:
        raise APIExecutionError("Postman CLI execution failed.")
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise APIExecutionError("Postman CLI returned an invalid JSON report.") from error
    return redact(report)
