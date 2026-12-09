"""One bounded fixture attempt. Expiry never automatically replays work."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, SecretStr
from sqlalchemy import text
from .identity import Input, digest
from .runners import runner_transaction

router = APIRouter(prefix="/api/v1/projects/{project_id}/runners/{runner_id}")


def now():
    return datetime.now(timezone.utc)


class Claim(Input):
    claim_id: UUID
    # Client-generated opaque token makes a lost claim response recoverable without storing plaintext.
    lease_token: SecretStr = Field(min_length=32, max_length=100)


class Lease(Input):
    claim_id: UUID
    lease_token: SecretStr = Field(min_length=32, max_length=100)


class Complete(Lease):
    final_sequence: int = Field(default=0, ge=0, le=10000)
    outcome: Literal["passed", "failed"]
    classification: Literal["fixture_noop"]


def expire(conn, runner_id):
    conn.execute(
        text(
            """UPDATE execution_job SET state='timed_out' WHERE state='running'
        AND manifest->'request'->>'runner_id'=:runner AND (lease_expires_at<=:now OR deadline<=:now)"""
        ),
        {"runner": str(runner_id), "now": now()},
    )


def assignment(row):
    return {
        "job_id": row.id,
        "claim_id": row.claim_id,
        "generation": 1,
        "lease_expires_at": row.lease_expires_at,
        "deadline": row.deadline,
        "manifest": row.manifest,
        "state": row.state,
    }


@router.post("/claims")
def claim(project_id: UUID, runner_id: UUID, data: Claim, request: Request):
    with runner_transaction(project_id, runner_id, request) as (conn, runner):
        expire(conn, runner_id)
        prior = conn.execute(
            text(
                "SELECT * FROM execution_job WHERE manifest->'request'->>'runner_id'=:runner AND claim_id=:claim FOR UPDATE"
            ),
            {"runner": str(runner_id), "claim": data.claim_id},
        ).first()
        if prior:
            if not secrets.compare_digest(
                prior.lease_hash, digest(data.lease_token.get_secret_value())
            ):
                raise HTTPException(409, "Claim identity has a different token.")
            return assignment(prior)
        if "fixture_noop" not in runner.capabilities:
            raise HTTPException(409, "Advertise the fixture capability first.")
        if conn.execute(
            text(
                "SELECT 1 FROM execution_job WHERE state='running' AND manifest->'request'->>'runner_id'=:runner"
            ),
            {"runner": str(runner_id)},
        ).first():
            raise HTTPException(409, "Runner already has a live fixture lease.")
        row = conn.execute(
            text(
                "SELECT * FROM execution_job WHERE state='queued' AND manifest->'request'->>'runner_id'=:runner ORDER BY created_at,id LIMIT 1 FOR UPDATE"
            ),
            {"runner": str(runner_id)},
        ).first()
        if not row:
            return {"state": "idle"}
        saved = conn.execute(
            text(
                """UPDATE execution_job SET state='running',claim_id=:claim,lease_hash=:hash,
            lease_expires_at=:expires,deadline=:deadline WHERE id=:id RETURNING *"""
            ),
            {
                "claim": data.claim_id,
                "hash": digest(data.lease_token.get_secret_value()),
                "expires": now() + timedelta(seconds=30),
                "deadline": now() + timedelta(minutes=5),
                "id": row.id,
            },
        ).one()
        return assignment(saved)


def owned(conn, runner_id, job_id, data):
    row = conn.execute(
        text("SELECT * FROM execution_job WHERE id=:id FOR UPDATE"), {"id": job_id}
    ).first()
    if not row or row.manifest["request"]["runner_id"] != str(runner_id):
        raise HTTPException(404, "Job unavailable.")
    if (
        row.claim_id != data.claim_id
        or not row.lease_hash
        or not secrets.compare_digest(
            row.lease_hash, digest(data.lease_token.get_secret_value())
        )
    ):
        raise HTTPException(409, "Lease identity differs.")
    return row


def active(row):
    if row.state != "running" or row.lease_expires_at <= now() or row.deadline <= now():
        raise HTTPException(409, "Lease ended. Stop execution; do not replay work.")


@router.post("/jobs/{job_id}/renew")
def renew(
    project_id: UUID, runner_id: UUID, job_id: UUID, data: Lease, request: Request
):
    with runner_transaction(project_id, runner_id, request) as (conn, runner):
        row = owned(conn, runner_id, job_id, data)
        active(row)
        row = conn.execute(
            text(
                "UPDATE execution_job SET lease_expires_at=:expires WHERE id=:id RETURNING *"
            ),
            {"id": job_id, "expires": min(now() + timedelta(seconds=30), row.deadline)},
        ).one()
        return assignment(row)


@router.post("/jobs/{job_id}/complete")
def complete(
    project_id: UUID, runner_id: UUID, job_id: UUID, data: Complete, request: Request
):
    with runner_transaction(project_id, runner_id, request) as (conn, runner):
        row = owned(conn, runner_id, job_id, data)
        payload = data.model_dump(mode="json", exclude={"lease_token", "claim_id"})
        if row.terminal is not None:
            if row.terminal != payload:
                raise HTTPException(409, "Terminal result already differs.")
            return assignment(row)
        active(row)
        count, maximum = conn.execute(
            text(
                "SELECT count(*),coalesce(max(sequence),0) FROM execution_event WHERE job_id=:job"
            ),
            {"job": job_id},
        ).one()
        if count != data.final_sequence or maximum != data.final_sequence:
            raise HTTPException(
                409,
                "Event sequence incomplete. Replay missing events before completion.",
            )
        row = conn.execute(
            text(
                "UPDATE execution_job SET state=:state,terminal=CAST(:terminal AS jsonb) WHERE id=:id RETURNING *"
            ),
            {"id": job_id, "state": data.outcome, "terminal": json.dumps(payload)},
        ).one()
        return assignment(row)


class Event(Lease):
    event_id: UUID
    sequence: int = Field(ge=1, le=10000)
    kind: Literal["fixture_started", "fixture_finished"]


@router.post("/jobs/{job_id}/events")
def event(
    project_id: UUID, runner_id: UUID, job_id: UUID, data: Event, request: Request
):
    with runner_transaction(project_id, runner_id, request) as (conn, runner):
        row = owned(conn, runner_id, job_id, data)
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "event:" + str(project_id) + str(data.event_id)},
        )
        prior = conn.execute(
            text(
                "SELECT * FROM execution_event WHERE event_id=:id OR (job_id=:job AND sequence=:seq)"
            ),
            {"id": data.event_id, "job": job_id, "seq": data.sequence},
        ).all()
        if prior:
            if (
                len(prior) != 1
                or prior[0].job_id != job_id
                or prior[0].event_id != data.event_id
                or prior[0].sequence != data.sequence
                or prior[0].kind != data.kind
            ):
                raise HTTPException(
                    409, "Event identity already has different content."
                )
        else:
            active(row)
            conn.execute(
                text(
                    "INSERT INTO execution_event(project_id,job_id,event_id,sequence,kind) VALUES(:project,:job,:id,:seq,:kind)"
                ),
                {
                    "project": project_id,
                    "job": job_id,
                    "id": data.event_id,
                    "seq": data.sequence,
                    "kind": data.kind,
                },
            )
        sequences = (
            conn.execute(
                text(
                    "SELECT sequence FROM execution_event WHERE job_id=:job ORDER BY sequence"
                ),
                {"job": job_id},
            )
            .scalars()
            .all()
        )
        contiguous = 0
        for sequence in sequences:
            if sequence != contiguous + 1:
                break
            contiguous = sequence
        return {"acknowledged": data.sequence, "contiguous": contiguous}
