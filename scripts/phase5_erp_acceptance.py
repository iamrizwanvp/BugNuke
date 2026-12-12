"""Run an ERP API acceptance probe using environment-provided values."""
from __future__ import annotations
import json, os
from urllib.parse import urljoin
from backend.api_executor import execute_http, APIExecutionError

def main():
    base = os.environ.get("BUGNUKE_ERP_BASE_URL", "").strip()
    if not base:
        print(json.dumps({"status": "blocked", "reason": "BUGNUKE_ERP_BASE_URL is not configured"})); return 2
    path = os.environ.get("BUGNUKE_ERP_HEALTH_PATH", "/health")
    headers = {"Accept": "application/json"}
    if os.environ.get("BUGNUKE_ERP_TOKEN"): headers["Authorization"] = "Bearer " + os.environ["BUGNUKE_ERP_TOKEN"]
    request = {"method":"GET", "url":urljoin(base.rstrip("/") + "/", path.lstrip("/")), "headers":headers, "expected_status":int(os.environ.get("BUGNUKE_ERP_EXPECTED_STATUS", "200"))}
    if os.environ.get("BUGNUKE_ERP_BODY_CONTAINS"): request["body_contains"] = os.environ["BUGNUKE_ERP_BODY_CONTAINS"]
    try: result = execute_http(request)
    except APIExecutionError as error: print(json.dumps({"status":"failed","error":str(error)})); return 1
    passed = result["assertions"]["passed"]
    print(json.dumps({"status":"passed" if passed else "failed", "result":result}, sort_keys=True)); return 0 if passed else 1

if __name__ == "__main__": raise SystemExit(main())
