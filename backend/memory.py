"""Human-reviewed memory and separately labelled observations, scoped to a project."""

from typing import Literal
from uuid import UUID, uuid5

from .errors import HTTPException
from pydantic import Field, model_validator

from .catalog import Reference
from .identity import Input

namespace = UUID("a77d17a3-46c2-4f2d-b7cb-e7ccb48c5abb")


class Source(Reference):
    kind: Literal["requirement", "case", "run", "exploration"]


class Proposal(Input):
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=6000)
    category: Literal["business_rule", "test_note", "workflow", "application_structure"]
    module: str = Field(default="", max_length=160)
    environment: Literal["", "QA", "Staging", "Sandbox"] = ""
    role: str = Field(default="", max_length=160)
    tenant: str = Field(default="", max_length=160)
    steps: list[str] = Field(default_factory=list)
    source: Source
    revision: int = Field(default=0, ge=0)
    supersedes: Reference | None = None

    @model_validator(mode="after")
    def nonblank(self):
        if not self.title.strip() or not self.content.strip():
            raise ValueError("Enter a title and a sourced statement.")
        if any(not step.strip() or len(step) > 1000 for step in self.steps):
            raise ValueError("Each workflow step must contain 1 to 1000 characters.")
        if self.category == "workflow" and not self.steps:
            raise ValueError("Add the workflow steps before saving.")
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


def observation(project, run):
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
    return id, definition


class Invalidate(Input):
    revision: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=600, pattern=r"\S")


class Replay(Input):
    additional_accounts: list[UUID] = Field(default_factory=list)
    revision: int = Field(ge=1)
    runner_id: UUID
    account_id: UUID | None = None
