"""Fixed no-op protocol witness; never executes a business case or source asset."""

import fcntl
import json
import os
import secrets
import stat
from uuid import uuid4, UUID, uuid5


def run_once(folder, identity, transport):
    from .__main__ import private_directory

    private_directory(folder)
    fd = os.open(folder / "fixture.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(
                "Another fixture client is using this identity."
            ) from None
        pending = folder / "fixture-pending.json"
        if pending.exists():
            fd = os.open(pending, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd) as file:
                info = os.fstat(file.fileno())
                if (
                    not stat.S_ISREG(info.st_mode)
                    or stat.S_IMODE(info.st_mode) != 0o600
                    or info.st_uid != os.getuid()
                ):
                    raise ValueError(
                        "Pending fixture identity must be private and owned by you."
                    )
                lease = json.load(file)
            UUID(lease["claim_id"])
        else:
            lease = {"claim_id": str(uuid4()), "lease_token": secrets.token_urlsafe(32)}
            fd = os.open(
                pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600
            )
            with os.fdopen(fd, "w") as file:
                json.dump(lease, file)
                file.flush()
                os.fsync(file.fileno())
            sync(folder)
        prefix = (
            f'/api/v1/projects/{identity["project"]}/runners/{identity["runner_id"]}'
        )

        def post(path, body):
            return transport(
                identity["server"], prefix + path, body, identity["credential"]
            )

        assignment = post("/claims", lease)
        state = assignment["state"]
        if state == "running":
            if assignment["manifest"]["request"]["adapter"] != "fixture_noop":
                raise RuntimeError("Unsupported adapter. No action executed.")
            UUID(assignment["job_id"])
            post("/jobs/" + assignment["job_id"] + "/renew", lease)
            for sequence, kind in ((1, "fixture_started"), (2, "fixture_finished")):
                post(
                    "/jobs/" + assignment["job_id"] + "/events",
                    {
                        **lease,
                        "event_id": str(uuid5(UUID(lease["claim_id"]), kind)),
                        "sequence": sequence,
                        "kind": kind,
                    },
                )
            # Deliberately no ERP, imported source or external target operation.
            result = post(
                "/jobs/" + assignment["job_id"] + "/complete",
                {
                    **lease,
                    "outcome": "passed",
                    "classification": "fixture_noop",
                    "final_sequence": 2,
                },
            )
            state = result["state"]
        if state not in ("idle", "passed", "failed", "cancelled", "timed_out"):
            raise RuntimeError("Unknown fixture state; pending identity retained.")
        pending.unlink()
        sync(folder)
        return state


def sync(folder):
    fd = os.open(folder, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
