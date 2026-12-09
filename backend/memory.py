"""Human-reviewed memory and separately labelled observations, scoped to a project."""

import json
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import text

from .catalog import Reference, resolve
from .identity import Input, project_access, project_transaction, audit

router = APIRouter(prefix="/api/v1/projects/{project_id}/memory")
namespace = UUID("a77d17a3-46c2-4f2d-b7cb-e7ccb48c5abb")


class Source(Reference):
    kind: Literal["requirement", "case", "run"]


class Proposal(Input):
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=6000)
    category: Literal["business_rule", "test_note"]
    source: Source
    revision: int = Field(default=0, ge=0)
    supersedes: Reference | None = None

    @model_validator(mode="after")
    def nonblank(self):
        if not self.title.strip() or not self.content.strip():
            raise ValueError("Enter a title and a sourced statement.")
        if self.category == "business_rule" and self.source.kind != "requirement":
            raise ValueError(
                "Use an approved requirement as the source of a business rule."
            )
        return self


class Decision(Input):
    revision: int = Field(ge=1)
    state: Literal["confirmed", "rejected"]


def view(row):
    return {**row.definition, "id": str(row.id), "revision": row.revision}


def head(conn, id):
    return conn.execute(
        text(
            "SELECT * FROM memory_revision WHERE id=:id ORDER BY revision DESC LIMIT 1"
        ),
        {"id": id},
    ).first()


def lock(conn, project, id):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "memory:" + str(project) + str(id)},
    )


def insert(conn, project, id, revision, payload):
    return conn.execute(
        text("""INSERT INTO memory_revision(project_id,id,revision,definition)
        VALUES(:project,:id,:revision,CAST(:data AS jsonb)) RETURNING *"""),
        {
            "project": project,
            "id": id,
            "revision": revision,
            "data": json.dumps(payload),
        },
    ).one()


def validate_source(conn, source):
    if source.kind == "requirement":
        resolve(conn, source, "requirement", True)
    elif source.kind == "case":
        exists = conn.execute(
            text("SELECT 1 FROM case_revision WHERE case_id=:id AND revision=:rev"),
            {"id": source.id, "rev": source.revision},
        ).first()
        if not exists:
            raise HTTPException(422, "Case source revision unavailable.")
    else:
        exists = conn.execute(
            text("SELECT 1 FROM manual_result WHERE id=:id AND revision=:rev"),
            {"id": source.id, "rev": source.revision},
        ).first()
        if not exists:
            raise HTTPException(422, "Run source unavailable.")


def record_observation(conn, project, run):
    definition = {
        "category": "observation",
        "state": "observed",
        "title": run["name"],
        "content": "Build "
        + run["build"]
        + ". Outcome: "
        + ("passed" if all(c["passed"] for c in run["checks"]) else "failed")
        + ". "
        + " ".join(
            c["name"]
            + ": expected "
            + c["expected"]
            + "; observed "
            + c["actual"]
            + "."
            for c in run["checks"]
        ),
        "source": {
            "kind": "run",
            "id": run["id"][4:],
            "revision": run["businessCase"]["revision"],
        },
    }
    id = uuid5(namespace, str(project) + ":" + run["id"][4:])
    insert(conn, project, id, 1, definition)


@router.get("")
def search(
    project_id: UUID,
    q: str = Query(default="", max_length=300),
    state: Literal[
        "confirmed", "proposed", "observed", "rejected", "superseded", "all"
    ] = "confirmed",
    principal=Depends(project_access),
):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("""SELECT * FROM(
            SELECT DISTINCT ON(id) * FROM memory_revision ORDER BY id,revision DESC
        ) heads WHERE (:state='all' OR definition->>'state'=:state)
        AND strpos(lower((definition->>'title')||' '||(definition->>'content')),lower(:query))>0
        ORDER BY saved_at DESC,id"""),
            {"state": state, "query": q},
        ).all()
    return [view(row) for row in rows]


@router.get("/{item_id}/revisions")
def history(project_id: UUID, item_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("SELECT * FROM memory_revision WHERE id=:id ORDER BY revision DESC"),
            {"id": item_id},
        ).all()
        if not rows:
            raise HTTPException(404, "Memory entry unavailable.")
        return [view(row) for row in rows]


@router.put("/{item_id}")
def propose(
    project_id: UUID, item_id: UUID, data: Proposal, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, item_id)
        current = head(conn, item_id)
        definition = data.model_dump(
            mode="json", exclude={"revision"}, exclude_none=True
        )
        definition["state"] = "proposed"
        if (
            current
            and current.definition == definition
            and data.revision in (current.revision, current.revision - 1)
        ):
            return view(current)
        if (current.revision if current else 0) != data.revision:
            raise HTTPException(409, "Memory changed. Reload its latest revision.")
        if current and current.definition["state"] != "proposed":
            raise HTTPException(
                409, "Create a successor proposal for a reviewed entry."
            )
        validate_source(conn, data.source)
        if data.supersedes:
            previous = head(conn, data.supersedes.id)
            if (
                not previous
                or previous.revision != data.supersedes.revision
                or previous.definition["state"] != "confirmed"
            ):
                raise HTTPException(
                    409, "The predecessor is no longer the current confirmed entry."
                )
            if previous.definition["category"] != data.category:
                raise HTTPException(422, "Keep the predecessor's memory category.")
        saved = insert(conn, project_id, item_id, data.revision + 1, definition)
        audit(conn, principal, "memory.proposed")
        return view(saved)


@router.post("/{item_id}/review")
def review(
    project_id: UUID, item_id: UUID, data: Decision, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        lock(conn, project_id, item_id)
        current = head(conn, item_id)
        if not current:
            raise HTTPException(404, "Memory entry unavailable.")
        if (
            current.definition["state"] == data.state
            and current.revision == data.revision + 1
        ):
            return view(current)
        if (
            current.revision != data.revision
            or current.definition["state"] != "proposed"
        ):
            raise HTTPException(409, "Review the current proposal revision.")
        validate_source(conn, Source(**current.definition["source"]))
        prior = current.definition.get("supersedes")
        if prior and data.state == "confirmed":
            prior_id = UUID(prior["id"])
            lock(conn, project_id, prior_id)
            previous = head(conn, prior_id)
            if (
                not previous
                or previous.revision != prior["revision"]
                or previous.definition["state"] != "confirmed"
            ):
                raise HTTPException(
                    409, "A competing proposal already changed this confirmed entry."
                )
            insert(
                conn,
                project_id,
                prior_id,
                previous.revision + 1,
                {
                    **previous.definition,
                    "state": "superseded",
                    "successor": str(item_id),
                },
            )
        saved = insert(
            conn,
            project_id,
            item_id,
            current.revision + 1,
            {**current.definition, "state": data.state},
        )
        audit(conn, principal, "memory." + data.state)
        return view(saved)
