"""Redaction and deterministic assertion helpers for API result normalization."""
import re
from typing import Any

SECRET = re.compile(r"(authorization|cookie|set-cookie|api[-_]?key|token|password|secret)", re.I)
def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: "[REDACTED]" if SECRET.search(str(key)) else redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value

def assertions(response: dict, *, status: int | None = None, headers: dict[str, str] | None = None, body_contains: str | None = None) -> dict:
    checks = []
    if status is not None:
        checks.append({"kind": "status", "passed": response.get("status") == status, "expected": status, "actual": response.get("status")})
    for name, expected in (headers or {}).items():
        actual = response.get("headers", {}).get(name.lower())
        checks.append({"kind": "header", "passed": actual == expected, "expected": expected, "actual": actual})
    if body_contains is not None:
        actual = str(response.get("body", ""))
        checks.append({"kind": "body", "passed": body_contains in actual, "expected": body_contains, "actual": actual[:1000]})
    return {"passed": all(item["passed"] for item in checks), "checks": checks}
