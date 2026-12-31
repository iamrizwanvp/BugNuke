"""Durable request admission. Claiming and execution remain disabled."""

import json
from uuid import uuid4
from typing import Literal
from uuid import UUID
from .errors import HTTPException
from pydantic import Field
from sqlalchemy import text
from .identity import Input, project_transaction, audit
from .retests import environment_revision
from .catalog import case_references



class Submit(Input):
    case_id: UUID
    revision: int = Field(ge=1)
    runner_id: UUID
    environment: Literal["QA", "Staging", "Sandbox"]
    build: str = Field(min_length=1, max_length=160, pattern=r"\S")
    adapter: Literal["fixture_noop", "playwright"]


class OutboxAck(Input):
    id: UUID

class Retry(Input):
    job_id: UUID


def view(row):
    return {
        "id": row.id,
        "manifest": row.manifest,
        "state": row.state,
        "generation": row.generation,
        "retry_of": row.retry_of,
        "created_at": row.created_at,
        "execution_enabled": True,
    }


def lock(conn, project, id):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "execution:" + str(project) + str(id)},
    )


def submit(
    project_id: UUID, job_id: UUID, data: Submit, principal
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, job_id)
        request = data.model_dump(mode="json")
        prior = conn.execute(
            text("SELECT * FROM execution_job WHERE id=:id"), {"id": job_id}
        ).first()
        if prior:
            if prior.manifest["request"] != request:
                raise HTTPException(
                    409, "This job identity already has a different request."
                )
            return view(prior)
        case = conn.execute(
            text(
                "SELECT definition FROM case_revision WHERE case_id=:id AND revision=:revision"
            ),
            {"id": data.case_id, "revision": data.revision},
        ).scalar_one_or_none()
        if not case or not case["approved"]:
            raise HTTPException(409, "Select an approved case revision.")
        case_references(conn, case)
        runner = conn.execute(
            text(
                "SELECT 1 FROM runner WHERE id=:id AND revoked_at IS NULL AND credential_expires_at>now() AND capabilities ? :capability FOR SHARE"
            ),
            {"id": data.runner_id, "capability": data.adapter if data.adapter == "playwright" else "fixture_noop"},
        ).first()
        if not runner:
            raise HTTPException(
                409, "Select an enrolled runner advertising the fixture capability."
            )
        knowledge = pinned_memory(conn, project_id, case, data.environment)
        manifest = {
            "project_knowledge": knowledge,
            "request": request,
            "case": case,
            "environment_revision": environment_revision(conn, data.environment),
            "submitted_by": str(principal["user_id"]),
        }
        saved = conn.execute(
            text(
                "INSERT INTO execution_job(project_id,id,manifest) VALUES(:project,:id,CAST(:manifest AS jsonb)) RETURNING *"
            ),
            {"project": project_id, "id": job_id, "manifest": json.dumps(manifest)},
        ).one()
        conn.execute(
            text("INSERT INTO execution_outbox(project_id,id,job_id,kind,payload) VALUES(:project,:id,:job,'job_queued',CAST(:payload AS jsonb))"),
            {"project": project_id, "id": uuid4(), "job": job_id, "payload": json.dumps({"job_id": str(job_id)})},
        )
        audit(conn, principal, "execution.queued")
        return view(saved)


def jobs(project_id: UUID, principal):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("SELECT * FROM execution_job ORDER BY created_at DESC,id LIMIT 100")
        ).all()
        return [view(row) for row in rows]


def cancel(project_id: UUID, job_id: UUID, principal):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, job_id)
        row = conn.execute(
            text(
                "UPDATE execution_job SET state=CASE WHEN state IN ('queued','running') THEN 'cancelled' ELSE state END WHERE id=:id RETURNING *"
            ),
            {"id": job_id},
        ).first()
        if not row:
            raise HTTPException(404, "Job unavailable.")
        audit(conn, principal, "execution.cancelled")
        return view(row)


def reconcile(project_id: UUID, principal):
    """Fence expired leases after a control-plane or broker interruption."""
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        expired = conn.execute(
            text("""UPDATE execution_job
                    SET state='timed_out'
                    WHERE state='running'
                      AND (lease_expires_at <= now() OR deadline <= now())
                    RETURNING id""")
        ).all()
        audit(conn, principal, "execution.reconciled")
        return {"timed_out": len(expired), "execution_enabled": True}


def outbox(project_id: UUID, principal):
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        rows = conn.execute(text("""SELECT id,job_id,kind,payload,created_at
                                   FROM execution_outbox
                                   WHERE delivered_at IS NULL
                                   ORDER BY created_at,id LIMIT 100""")).all()
        return [{"id": r.id, "job_id": r.job_id, "kind": r.kind,
                 "payload": r.payload, "created_at": r.created_at} for r in rows]


def ack_outbox(project_id: UUID, data: OutboxAck, principal):
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        row = conn.execute(text("""UPDATE execution_outbox SET delivered_at=now()
                                   WHERE id=:id AND delivered_at IS NULL
                                   RETURNING id"""), {"id": data.id}).first()
        if not row:
            raise HTTPException(404, "Outbox intent unavailable or already acknowledged.")
        audit(conn, principal, "execution.outbox_acknowledged")
        return {"id": row.id, "acknowledged": True}


def retry(project_id: UUID, job_id: UUID, data: Retry, principal):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, job_id)
        existing = conn.execute(text("SELECT * FROM execution_job WHERE id=:id"), {"id": job_id}).first()
        if existing:
            if existing.retry_of == data.job_id:
                return view(existing)
            raise HTTPException(409, "This job identity already belongs to another request.")
        prior = conn.execute(text("SELECT * FROM execution_job WHERE id=:id FOR UPDATE"), {"id": data.job_id}).first()
        if not prior or prior.state not in ("timed_out", "failed"):
            raise HTTPException(409, "Only a timed-out or failed job can be retried.")
        if conn.execute(text("SELECT 1 FROM execution_job WHERE retry_of=:id"), {"id": data.job_id}).first():
            raise HTTPException(409, "This job already has a retry generation.")
        runner_id = prior.manifest["request"]["runner_id"]
        capability = prior.manifest["request"].get("adapter", "fixture_noop")
        if not conn.execute(text("""SELECT 1 FROM runner WHERE id=:id AND revoked_at IS NULL
                                 AND credential_expires_at>now() AND capabilities ? :capability"""),
                            {"id": runner_id, "capability": capability}).first():
            raise HTTPException(409, "The original runner is no longer eligible for a retry.")
        pinned_memory(conn, project_id, prior.manifest["case"], prior.manifest["request"]["environment"])
        new_id = job_id
        generation = prior.generation + 1
        saved = conn.execute(text("""INSERT INTO execution_job(project_id,id,manifest,retry_of,generation)
                                    VALUES(:project,:id,:manifest,:retry_of,:generation) RETURNING *"""),
                              {"project": project_id, "id": new_id, "manifest": json.dumps(prior.manifest), "retry_of": data.job_id, "generation": generation}).one()
        conn.execute(text("INSERT INTO execution_outbox(project_id,id,job_id,kind,payload) VALUES(:project,:id,:job,'job_queued',CAST(:payload AS jsonb))"),
                     {"project": project_id, "id": uuid4(), "job": new_id, "payload": json.dumps({"job_id": str(new_id), "retry_of": str(data.job_id), "generation": generation})})
        audit(conn, principal, "execution.retried")
        return view(saved)


def pinned_memory(conn, project_id, case, environment):
    from .project_knowledge import pin_knowledge
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": "memory-project:" + str(project_id)})
    def resolve(identifier):
        row = conn.execute(text("SELECT id,revision,definition FROM memory_revision WHERE project_id=:project AND id=:id ORDER BY revision DESC LIMIT 1"),
            {"project": project_id, "id": identifier}).first()
        return {**row.definition, "id": str(row.id), "revision": row.revision} if row else None
    return pin_knowledge(case.get("memory_refs", []), resolve,
        tenant=case.get("tenant", ""), environment=environment,
        role=case["actor"], module=case.get("business_module", ""))
