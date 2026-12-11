"""Safe API contract import diagnostics; imported scripts are never executed."""
from __future__ import annotations
from typing import Any

class APIImportError(ValueError):
    pass

def inspect(source: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(source, dict):
        raise APIImportError("API source must be a JSON object.")
    if source.get("openapi") in ("3.0", "3.0.0", "3.1", "3.1.0") or str(source.get("openapi", "")).startswith(("3.0.", "3.1.")):
        paths = source.get("paths", {})
        if not isinstance(paths, dict):
            raise APIImportError("OpenAPI paths must be an object.")
        operations = [{"method": method.upper(), "path": path, "operation_id": value.get("operationId")}
                      for path, item in paths.items() if isinstance(item, dict)
                      for method, value in item.items() if method.lower() in {"get", "post", "put", "patch", "delete", "head"} and isinstance(value, dict)]
        return {"format": "openapi", "version": source["openapi"], "operations": operations, "unresolved_references": []}
    if source.get("info", {}).get("schema") or source.get("schema") or source.get("item"):
        items = source.get("item", [])
        operations = []
        for item in items:
            request = item.get("request", {}) if isinstance(item, dict) else {}
            if request.get("method"):
                operations.append({"method": request["method"].upper(), "path": request.get("url", ""), "operation_id": item.get("name")})
        return {"format": "postman", "version": "2.1", "operations": operations, "unresolved_references": []}
    raise APIImportError("Only OpenAPI 3.x and Postman collection 2.1 sources are supported.")
