"""Verify persistence against an isolated Compose project on a disposable host."""
import hashlib
import json
import os
import subprocess
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from uuid import uuid4

if os.environ.get("BUGNUKE_COMPOSE_TEST") != "1":
    raise SystemExit("Set BUGNUKE_COMPOSE_TEST=1 only for an isolated disposable Compose project.")

base = "http://127.0.0.1:8000"
compose = ["docker", "compose"]


def command(*args):
    return subprocess.check_output([*compose, *args], text=True).strip()


def request(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(base + path, data=data, method="GET" if body is None else "PUT",
                  headers={} if body is None else {"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=12) as response:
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
case_id, run_id = str(uuid4()), str(uuid4())
case = dict(title="Container persistence fixture", engine="API", actor="Buyer", given="A draft",
            when="Submit once", then="Pending approval", rule="Orders require review",
            source="Disposable policy v1", question="", approved=True)
status, saved = request("/api/v1/cases/" + case_id, case)
assert status == 200, saved
status, recorded = request("/api/v1/manual-runs/" + run_id,
    dict(case_id=case_id, revision=saved["revision"], environment="Staging",
         build="compose-fixture", observed="Approved", passed=False))
assert status == 200, recorded

fixture = "container-persistence-fixture.txt"
content = b"BugNuke artifact persistence fixture"
digest = hashlib.sha256(content).hexdigest()
# Execute as the application's configured non-root identity, against its private mount.
command("exec", "-T", "workspace", "python", "-c",
        "from pathlib import Path; import os; assert os.getuid()!=0; "
        "p=Path(os.environ['BUGNUKE_DATA_DIR'])/" + repr(fixture) + "; p.write_bytes(" + repr(content) + ")")

command("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "120")
wait_ready()
status, workspace = request("/api/v1/workspace")
assert status == 200
historical = next(r for r in workspace["runs"] if r["id"] == "MAN-" + run_id)
assert historical == recorded
actual = command("exec", "-T", "workspace", "python", "-c",
                "import hashlib,os; from pathlib import Path; "
                "print(hashlib.sha256((Path(os.environ['BUGNUKE_DATA_DIR'])/" + repr(fixture) + ").read_bytes()).hexdigest())")
assert actual == digest

command("stop", "db")
assert request("/api/v1/health/live")[0] == 200
status, health = request("/api/v1/health/ready")
assert status == 503 and health["checks"]["database"] == "unavailable"
command("start", "db")
wait_ready()
assert any(r["id"] == "MAN-" + run_id for r in request("/api/v1/workspace")[1]["runs"])
print("PASS: non-root artifact write, database and artifact persistence after container recreation, database outage and recovery.")
