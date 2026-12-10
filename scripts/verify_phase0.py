"""Verify the manual QA workflow on an isolated disposable Compose project."""

import base64
import json
import os
import secrets
import subprocess
import time
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4


if os.environ.get("BUGNUKE_COMPOSE_TEST") != "1":
    raise SystemExit("Use only an isolated disposable Compose project.")
if not os.environ.get("COMPOSE_PROJECT_NAME", "").startswith("bugnukephase0"):
    raise SystemExit("Set COMPOSE_PROJECT_NAME to an isolated bugnukephase0 fixture.")

base = "http://127.0.0.1:8000"
opener = build_opener(HTTPCookieProcessor(CookieJar()))
csrf = ""


def request(path, body=None, method=None, content_type="application/json"):
    raw = None
    if body is not None:
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    headers = {} if body is None else {"Content-Type": content_type, "x-csrf-token": csrf}
    operation = Request(base + path, data=raw, method=method or ("PUT" if body is not None else "GET"), headers=headers)
    try:
        with opener.open(operation, timeout=15) as response:
            payload = response.read()
            return response.status, json.loads(payload) if content_type == "application/json" or body is None else payload
    except HTTPError as error:
        return error.code, json.loads(error.read())


def wait_ready():
    for _ in range(60):
        try:
            if request("/api/v1/health/ready")[0] == 200:
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(1)
    raise AssertionError("Workspace did not become ready")


wait_ready()
status, auth = request(
    "/api/v1/auth/register",
    {"email": str(uuid4()) + "@example.invalid", "password": secrets.token_urlsafe(24),
     "name": "Phase 0 tester", "organization": "Disposable QA"},
    "POST",
)
assert status == 200, auth
csrf = auth["csrf"]
project = request("/api/v1/auth/session")[1]["projects"][0]["id"]
prefix = "/api/v1/projects/" + project
case_id, failed_id, defect_id, evidence_id = (str(uuid4()) for _ in range(4))
case = {"title": "Purchase approval", "engine": "API", "actor": "Buyer",
        "given": "A draft order", "when": "Submit the order", "then": "Pending approval",
        "rule": "Orders require reviewer approval", "source": "Disposable policy v1",
        "question": "", "approved": False}

status, draft = request(prefix + "/cases/" + case_id, case)
assert status == 200 and not draft["approved"] and draft["revision"] == 1, draft
assert request(prefix + "/manual-runs/" + failed_id,
               {"case_id": case_id, "revision": 1, "environment": "Staging",
                "build": "phase0-build-1", "observed": "Approved", "passed": False})[0] == 409
case.update(revision=1, approved=True)
status, approved = request(prefix + "/cases/" + case_id, case)
assert status == 200 and approved["approved"] and approved["revision"] == 2, approved

result_body = {"case_id": case_id, "revision": 2, "environment": "Staging",
               "build": "phase0-build-1", "observed": "Approved without review", "passed": False}
status, failed = request(prefix + "/manual-runs/" + failed_id, result_body)
assert status == 200, failed
assert request(prefix + "/manual-runs/" + failed_id, result_body)[1] == failed

image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")
status, evidence = request(prefix + "/runs/" + failed_id + "/evidence/" + evidence_id,
                           image, content_type="image/png")
assert status == 200, evidence
status, defect = request(prefix + "/defects/" + defect_id,
                         {"source_run_id": failed_id, "title": "Order bypasses review"})
assert status == 200 and defect["state"] == "draft", defect
status, defect = request(prefix + "/defects/" + defect_id + "/review",
                         {"revision": 1, "state": "open"}, "POST")
assert status == 200 and defect["state"] == "open", defect

case.update(revision=2, then="Awaiting reviewer approval")
status, revised = request(prefix + "/cases/" + case_id, case)
assert status == 200 and revised["revision"] == 3, revised

results = [failed]
for mode, passed, expected_revision in (("reproduce", False, 2), ("verify_fix", True, 3)):
    status, preview = request(prefix + "/runs/" + failed_id + "/retest-preview",
                              {"mode": mode, "environment": "Staging", "build": "phase0-build-2",
                               "defect_id": defect_id}, "POST")
    assert status == 200 and preview["selected_case"]["revision"] == expected_revision, preview
    new_id = str(uuid4())
    assert request(prefix + "/runs/" + failed_id + "/retest-start",
                   {"preview_token": preview["token"], "run_id": new_id}, "POST")[0] == 200
    status, result = request(prefix + "/manual-runs/" + new_id,
                             {"case_id": case_id, "revision": expected_revision,
                              "environment": "Staging", "build": "phase0-build-2",
                              "observed": "Awaiting reviewer approval" if passed else "Approved without review",
                              "passed": passed, "preview_token": preview["token"]})
    assert status == 200, result
    results.append(result)
    if passed:
        fix_id = new_id

status, defect = request(prefix + "/defects/" + defect_id + "/review",
                         {"revision": 2, "state": "verified", "verification_run_id": fix_id}, "POST")
assert status == 200 and defect["state"] == "verified", defect

subprocess.run(["docker", "compose", "up", "-d", "--force-recreate", "--wait", "--wait-timeout", "180"], check=True)
wait_ready()
status, workspace = request(prefix + "/workspace")
assert status == 200, workspace
assert len(workspace["runs"]) == 3, workspace["runs"]
for expected in results:
    assert next(item for item in workspace["runs"] if item["id"] == expected["id"]) == expected
assert request(prefix + "/defects")[1] == [defect]
with opener.open(base + prefix + "/evidence/" + evidence_id + "/content", timeout=15) as response:
    assert response.read() == image
assert request(prefix + "/cases/" + case_id + "/revisions")[1][1]["then"] == "Pending approval"
print("PASS: draft, approval, manual failure, evidence, defect, both retests and retained history after recreation.")
