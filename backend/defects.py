"""Reviewed defect decisions retain the failing and verification results."""

from typing import Literal
from uuid import UUID
from pydantic import Field

from .identity import Input


class Draft(Input):
    source_run_id: UUID
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=6000)


class Review(Input):
    revision: int = Field(ge=1)
    state: Literal["open", "rejected", "verified", "closed"]
    verification_run_id: UUID | None = None


def view(row):
    return {**row.definition, "id": str(row.id), "revision": row.revision}
