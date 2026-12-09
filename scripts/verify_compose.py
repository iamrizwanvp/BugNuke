"""Verify persistence against an isolated Compose project on a disposable host."""

import hashlib
import json
import os
import subprocess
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

base = "http://127.0.0.1:8000"
compose = ["docker", "compose"]
opener = build_opener(HTTPCookieProcessor(CookieJar()))
csrf = ""


def command(*args):
    return subprocess.check_output([*compose, *args], text=True).strip()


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
