"""Verify persistence against an isolated Compose project on a disposable host."""

import hashlib
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
import secrets
from urllib.error import HTTPError, URLError
from uuid import uuid4

if os.environ.get("BUGNUKE_COMPOSE_TEST") != "1":
    raise SystemExit(
        "Set BUGNUKE_COMPOSE_TEST=1 only for an isolated disposable Compose project."
    )

compose = ["docker", "compose"]
opener = build_opener(HTTPCookieProcessor(CookieJar()))
csrf = ""


def command(*args):
    return subprocess.check_output([*compose, *args], text=True).strip()


# Use this disposable project's published port, even when the host overrides it.
port = int(command("port", "workspace", "8000").rsplit(":", 1)[1])
base = f"http://127.0.0.1:{port}"


def request(path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(
        base + path,
        data=data,
        method=method or ("GET" if body is None else "PUT"),
        headers=(
            {}
            if body is None
            else {"Content-Type": "application/json", "x-csrf-token": csrf}
        ),
    )
    try:
        with opener.open(req, timeout=12) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def wait_ready():
    for _ in range(40):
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
    {
        "email": str(uuid4()) + "@example.invalid",
        "password": secrets.token_urlsafe(24),
        "name": "CI tester",
        "organization": "CI organization",
    },
    "POST",
)
assert status == 200, auth
csrf = auth["csrf"]
project = request("/api/v1/auth/session")[1]["projects"][0]["id"]
prefix = "/api/v1/projects/" + project
case_id, run_id = str(uuid4()), str(uuid4())
case = dict(
    title="Container persistence fixture",
    engine="API",
    actor="Buyer",
    given="A draft",
    when="Submit once",
    then="Pending approval",
    rule="Orders require review",
    source="Disposable policy v1",
    question="",
    approved=True,
)
status, saved = request(prefix + "/cases/" + case_id, case)
assert status == 200, saved
status, recorded = request(
    prefix + "/manual-runs/" + run_id,
    dict(
        case_id=case_id,
        revision=saved["revision"],
        environment="Staging",
        build="compose-fixture",
        observed="Approved",
        passed=False,
    ),
)
assert status == 200, recorded
status, environment = request(
    prefix + "/environments",
    {
        "name": "Staging",
        "base_url": "https://erp.example.invalid",
        "credential": "CI-synthetic-credential",
    },
)
assert status == 200 and environment["credential_configured"]
assert "CI-synthetic-credential" not in json.dumps(environment)


# Preserve linked failure, reproduction, fix and evidence across service replacement.
defect_id, evidence_id = str(uuid4()), str(uuid4())
status, defect = request(
    prefix + "/defects/" + defect_id,
    {"source_run_id": run_id, "title": "Review bypass"},
)
assert status == 200, defect
status, defect = request(
    prefix + "/defects/" + defect_id + "/review",
    {"revision": 1, "state": "open"},
    "POST",
)
assert status == 200, defect
image = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
)
with opener.open(
    Request(
        base + prefix + "/runs/" + run_id + "/evidence/" + evidence_id,
        data=image,
        method="PUT",
        headers={"Content-Type": "image/png", "x-csrf-token": csrf},
    ),
    timeout=12,
) as response:
    assert response.status == 200
case.update(revision=1, then="Pending reviewed approval")
assert request(prefix + "/cases/" + case_id, case)[0] == 200
linked_results = []
for mode, passed in (("reproduce", False), ("verify_fix", True)):
    status, preview = request(
        prefix + "/runs/" + run_id + "/retest-preview",
        {
            "mode": mode,
            "environment": "Staging",
            "build": "compose-fix",
            "defect_id": defect_id,
        },
        "POST",
    )
    assert status == 200, preview
    target_id = str(uuid4())
    assert (
        request(
            prefix + "/runs/" + run_id + "/retest-start",
            {"preview_token": preview["token"], "run_id": target_id},
            "POST",
        )[0]
        == 200
    )
    status, result = request(
        prefix + "/manual-runs/" + target_id,
        {
            "case_id": case_id,
            "revision": preview["selected_case"]["revision"],
            "environment": "Staging",
            "build": "compose-fix",
            "observed": "Pending" if passed else "Approved",
            "passed": passed,
            "preview_token": preview["token"],
        },
    )
    assert status == 200, result
    linked_results.append(result)
status, defect = request(
    prefix + "/defects/" + defect_id + "/review",
    {"revision": 2, "state": "verified", "verification_run_id": target_id},
    "POST",
)
assert status == 200, defect


# Exercise the shipped CLI over HTTP, then reconnect after service recreation.
status, pairing = request(prefix + "/runners/pairing-tokens", {}, "POST")
assert status == 200
runner_state = tempfile.TemporaryDirectory(prefix="bugnuke-ci-runner-")
runner_cli = [
    sys.executable,
    "-m",
    "runner",
    "--state-dir",
    runner_state.name + "/state",
]
paired_cli = subprocess.run(
    [*runner_cli, "pair", "--server", base, "--project", project],
    input=pairing["token"] + "\n",
    text=True,
    capture_output=True,
    timeout=20,
)
assert paired_cli.returncode == 0, "CLI enrollment failed"
hello_cli = subprocess.run(
    [*runner_cli, "hello"], text=True, capture_output=True, timeout=20
)
assert hello_cli.returncode == 0, "CLI initial handshake failed"
runner_id = request(prefix + "/runners")[1][0]["id"]
fixture_job_id = str(uuid4())
status, fixture_job = request(
    prefix + "/execution/jobs/" + fixture_job_id,
    {
        "case_id": case_id,
        "revision": 2,
        "runner_id": runner_id,
        "environment": "Staging",
        "build": "protocol-witness",
        "adapter": "fixture_noop",
    },
)
assert status == 202, fixture_job
fixture_cli = subprocess.run(
    [*runner_cli, "fixture-once"], text=True, capture_output=True, timeout=20
)
assert (
    fixture_cli.returncode == 0 and "passed" in fixture_cli.stdout
), "CLI fixture witness failed"


fixture = "container-persistence-fixture.txt"
content = b"BugNuke artifact persistence fixture"
digest = hashlib.sha256(content).hexdigest()
# Execute as the application's configured non-root identity, against its private mount.
command(
    "exec",
    "-T",
    "workspace",
    "python",
    "-c",
    "from pathlib import Path; import os; assert os.getuid()!=0; "
    "p=Path(os.environ['BUGNUKE_DATA_DIR'])/"
    + repr(fixture)
    + "; p.write_bytes("
    + repr(content)
    + ")",
)

command("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "120")
wait_ready()
status, workspace = request(prefix + "/workspace")
assert status == 200
historical = next(r for r in workspace["runs"] if r["id"] == "MAN-" + run_id)
assert historical == recorded
retained_job = next(
    j for j in request(prefix + "/execution/jobs")[1] if j["id"] == fixture_job_id
)
assert retained_job["state"] == "passed"

assert len(workspace["runs"]) == 3
for retained in linked_results:
    assert next(r for r in workspace["runs"] if r["id"] == retained["id"]) == retained
assert request(prefix + "/defects")[1] == [defect]
assert len(request(prefix + "/defects/" + defect_id + "/revisions")[1]) == 3
with opener.open(
    base + prefix + "/evidence/" + evidence_id + "/content", timeout=12
) as response:
    assert response.read() == image

actual = command(
    "exec",
    "-T",
    "workspace",
    "python",
    "-c",
    "import hashlib,os; from pathlib import Path; "
    "print(hashlib.sha256((Path(os.environ['BUGNUKE_DATA_DIR'])/"
    + repr(fixture)
    + ").read_bytes()).hexdigest())",
)
assert actual == digest
hello_cli = subprocess.run(
    [*runner_cli, "hello"], text=True, capture_output=True, timeout=20
)
assert hello_cli.returncode == 0, "CLI did not reconnect after recreation"
assert request(prefix + "/runners/" + runner_id + "/revoke", {}, "POST")[0] == 200
hello_cli = subprocess.run(
    [*runner_cli, "hello"], text=True, capture_output=True, timeout=20
)
assert hello_cli.returncode != 0 and "HTTP 401" in hello_cli.stderr
runner_state.cleanup()

# The encryption key and ciphertext must also survive container replacement.
credential_digest = command(
    "exec",
    "-T",
    "workspace",
    "python",
    "-c",
    "from backend.db import engine; from backend.identity import set_scope; from backend.secrets import cipher; "
    "from uuid import UUID; from sqlalchemy import text; import hashlib; "
    "conn=engine.connect(); set_scope(conn,UUID(" + repr(project) + ")); "
    "value=conn.execute(text('SELECT secret FROM project_environment')).scalar_one(); "
    "print(hashlib.sha256(cipher().decrypt(value)).hexdigest()); conn.close()",
)
assert credential_digest == hashlib.sha256(b"CI-synthetic-credential").hexdigest()


command("stop", "db")
assert request("/api/v1/health/live")[0] == 200
status, health = request("/api/v1/health/ready")
assert status == 503 and health["checks"]["database"] == "unavailable"
command("start", "db")
wait_ready()
assert any(
    r["id"] == "MAN-" + run_id for r in request(prefix + "/workspace")[1]["runs"]
)
print(
    "PASS: non-root artifact write, database and artifact persistence after container recreation, database outage and recovery."
)
