"""Project catalogue with exact revisions for requirements, test inputs and suites."""

import hashlib
import json
from typing import Literal
from functools import partial
from uuid import UUID

from .errors import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import text

from .identity import Input
from .order_rules import OrderPolicy
from .storage import blob_path, write_blob

Kind = Literal["module", "workflow", "requirement", "dataset", "suite", "automation"]
Engine = Literal["Web UI", "Mobile App", "API", "Performance"]


class Reference(Input):
    id: UUID
    revision: int = Field(ge=1)


class Definition(Input):
    order_policy: OrderPolicy | None = None
    kind: Kind
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(default="", max_length=6000)
    source: str = Field(default="", max_length=1000)
    revision: int = Field(default=0, ge=0)
    approved: bool = False
    module_ref: Reference | None = None
    workflow_ref: Reference | None = None
    case_refs: list[Reference] = Field(default_factory=list, max_length=500)
    rows: list[dict[str, str]] = Field(default_factory=list, max_length=500)
    engine: Engine | None = None
    code: str | None = Field(default=None, max_length=65536)

    @model_validator(mode="after")
    def valid_definition(self):
        if self.order_policy:
            if self.kind != "requirement":
                raise ValueError("Order policies belong to requirements.")
            self.content = self.order_policy.clause()
        if not self.title.strip():
            raise ValueError("Enter a title.")
        if self.module_ref and self.kind not in ("workflow", "requirement"):
            raise ValueError("Module links belong to workflows and requirements.")
        if self.workflow_ref and self.kind != "requirement":
            raise ValueError("Workflow links belong to requirements.")
        if self.kind == "workflow" and not self.module_ref:
            raise ValueError("Choose the workflow's module.")
        if self.kind == "requirement" and not self.workflow_ref:
            raise ValueError("Choose the requirement's workflow.")
        if (
            self.approved
            and self.kind == "requirement"
            and not (self.content.strip() and self.source.strip())
        ):
            raise ValueError("An approved requirement needs a rule and its source.")
        if self.kind == "automation" and not (
            self.engine and self.code and self.code.strip()
        ):
            raise ValueError("An automation asset needs its engine and source.")
        if self.kind != "automation" and (
            self.code is not None or self.engine is not None
        ):
            raise ValueError("Only automation assets include code and engine.")
        if len(json.dumps(self.rows).encode()) > 1024 * 1024 or any(
            len(row) > 50 for row in self.rows
        ):
            raise ValueError("Keep dataset rows within 1 MiB and 50 columns per row.")
        if self.kind != "dataset" and self.rows:
            raise ValueError("Rows belong to a dataset.")
        if self.kind != "suite" and self.case_refs:
            raise ValueError("Case selections belong to a suite.")
        if self.approved and self.kind == "dataset" and not self.rows:
            raise ValueError("An approved dataset needs test rows.")
        if self.approved and self.kind == "suite" and not self.case_refs:
            raise ValueError("An approved suite needs case revisions.")
        return self


def view(row):
    return {**row.definition, "id": str(row.id), "revision": row.revision}


def resolve(conn, ref, kind, approved=False, missing_status=422):
    row = conn.execute(
        text(
            "SELECT * FROM catalog_revision WHERE id=:id AND revision=:rev AND kind=:kind"
        ),
        {"id": ref.id, "rev": ref.revision, "kind": kind},
    ).first()
    return validate_reference(row, kind, approved, missing_status)


def validate_reference(row, kind, approved, missing_status=422):
    if not row:
        raise HTTPException(
            missing_status,
            "A referenced " + kind + " revision is unavailable in this project.",
        )
    if approved and not row.definition["approved"]:
        raise HTTPException(422, "Approve the referenced " + kind + " revision first.")
    return view(row)


def source_path(project_id, digest):
    return blob_path("automation", project_id, digest)


def persist_source(project_id, source):
    return write_blob("automation", project_id, source.encode())


def retained_source(project_id, digest):
    try:
        code = source_path(project_id, digest).read_text()
    except OSError:
        raise HTTPException(
            503, "The retained automation source is unavailable."
        ) from None
    if hashlib.sha256(code.encode()).hexdigest() != digest:
        raise HTTPException(503, "Automation source checksum failed.")
    return {"code": code, "digest": digest}


def case_references(conn, definition):
    validate_case_references(definition, partial(resolve, conn))


def validate_case_references(definition, resolve_revision):
    approved = definition["approved"]
    for field, kind in (
        ("module_ref", "module"),
        ("workflow_ref", "workflow"),
        ("requirement_ref", "requirement"),
        ("dataset_ref", "dataset"),
        ("automation_ref", "automation"),
    ):
        ref = definition.get(field)
        if ref:
            resolved = resolve_revision(Reference(**ref), kind, approved)
            if kind == "automation" and resolved["engine"] != definition["engine"]:
                raise HTTPException(
                    422, "The automation engine does not match the case."
                )
            if (
                kind == "requirement"
                and definition.get("workflow_ref")
                and resolved["workflow_ref"] != definition["workflow_ref"]
            ):
                raise HTTPException(
                    422, "The requirement belongs to another workflow revision."
                )
            if (
                kind == "workflow"
                and definition.get("module_ref")
                and resolved["module_ref"] != definition["module_ref"]
            ):
                raise HTTPException(
                    422, "The case's module and workflow revisions do not match."
                )
