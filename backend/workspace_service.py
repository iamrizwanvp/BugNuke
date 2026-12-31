"""Validated payloads for case revisions and manual results."""

from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from .catalog import Reference

Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
Required = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Step(Payload):
    actor: Short = ""
    action: Note
    expected: Note


class Outcome(Payload):
    observed: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    passed: bool


class CustomColumn(Payload):
    name: Required
    value: Note


class Case(Payload):
    tenant: Short = ""
    memory_refs: list[Reference] = Field(default_factory=list)
    business_module: Required | None = None
    category: Required | None = None
    custom_columns: list[CustomColumn] | None = Field(default=None, max_length=50)
    steps: list[Step] | None = Field(default=None, min_length=1, max_length=50)
    module_ref: Reference | None = None
    workflow_ref: Reference | None = None
    requirement_ref: Reference | None = None
    dataset_ref: Reference | None = None
    automation_ref: Reference | None = None
    title: Required
    engine: Literal["Web UI", "Mobile App", "API", "Performance"]
    actor: Short
    given: Note
    when: Note
    then: Note
    rule: Note
    source: Short
    question: Note
    approved: bool
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def approval_requires_rule(self):
        columns = self.custom_columns or []
        if len({column.name.casefold() for column in columns}) != len(columns):
            raise ValueError("Give each custom column a unique name.")
        if (
            self.approved
            and self.steps
            and any(not step.action or not step.expected for step in self.steps)
        ):
            raise ValueError("Complete each step's action and expected outcome.")
        if self.approved and (
            self.question
            or not all(
                (self.actor, self.given, self.when, self.then, self.rule, self.source)
            )
        ):
            raise ValueError(
                "Resolve open questions and complete the sourced business rule before approval."
            )
        return self


class Observation(Payload):
    preview_token: str | None = Field(default=None, max_length=100)
    checks: list[Outcome] | None = Field(default=None, min_length=1, max_length=50)
    case_id: UUID
    revision: int = Field(ge=1)
    environment: Literal["QA", "Staging", "Sandbox"]
    build: Required
    observed: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    passed: bool
