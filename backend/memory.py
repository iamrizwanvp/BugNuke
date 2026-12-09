"""Human-reviewed memory and separately labelled observations, scoped to a project."""

import json
from typing import Literal
from uuid import UUID, uuid5

from .errors import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import text

from .catalog import Reference
from .identity import Input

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
