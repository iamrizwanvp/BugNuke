"""Project catalogue with exact revisions for requirements, test inputs and suites."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator
from sqlalchemy import text

from .identity import Input, project_access, project_transaction, audit
from .storage import data_root

router = APIRouter(prefix="/api/v1/projects/{project_id}")
Kind = Literal["module", "workflow", "requirement", "dataset", "suite", "automation"]
Engine = Literal["Web UI", "Mobile App", "API", "Performance"]


class Reference(Input):
    id: UUID
    revision: int = Field(ge=1)


class Definition(Input):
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
    if not row:
        raise HTTPException(
            missing_status,
            "A referenced " + kind + " revision is unavailable in this project.",
        )
    if approved and not row.definition["approved"]:
        raise HTTPException(422, "Approve the referenced " + kind + " revision first.")
    return view(row)


def source_path(project_id, digest):
    return data_root / "automation" / str(project_id) / digest


def persist_source(project_id, source):
    digest = hashlib.sha256(source.encode()).hexdigest()
    destination = source_path(project_id, digest)
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Write before committing the revision. An orphan can be reconciled later.
    fd, name = tempfile.mkstemp(dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(source.encode())
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, destination)
        directory = os.open(destination.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)
    return digest


@router.get("/catalog")
def catalog(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("""SELECT * FROM (SELECT DISTINCT ON(id) * FROM catalog_revision
            ORDER BY id,revision DESC) heads ORDER BY saved_at DESC,id""")
        ).all()
    return [view(row) for row in rows]


@router.get("/catalog/{item_id}/revisions/{revision}")
def revision(
    project_id: UUID, item_id: UUID, revision: int, principal=Depends(project_access)
):
    with project_transaction(principal) as conn:
        row = conn.execute(
            text("SELECT * FROM catalog_revision WHERE id=:id AND revision=:rev"),
            {"id": item_id, "rev": revision},
        ).first()
        if not row:
            raise HTTPException(404, "Revision unavailable.")
        return view(row)


@router.put("/catalog/{item_id}")
def save(
    project_id: UUID, item_id: UUID, data: Definition, principal=Depends(project_access)
):
    roles = (
        ("maintainer", "reviewer")
        if data.approved
        else ("maintainer", "reviewer", "author")
    )
    with project_transaction(principal, *roles) as conn:
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": str(project_id) + str(item_id)},
        )
        head = conn.execute(
            text(
                "SELECT * FROM catalog_revision WHERE id=:id ORDER BY revision DESC LIMIT 1"
            ),
            {"id": item_id},
        ).first()
        version = head.revision if head else 0
        payload = data.model_dump(
            mode="json", exclude={"revision", "code"}, exclude_none=True
        )
        if data.module_ref:
            resolve(conn, data.module_ref, "module", data.approved)
        if data.workflow_ref:
            workflow = resolve(conn, data.workflow_ref, "workflow", data.approved)
            if data.module_ref and workflow["module_ref"] != data.module_ref.model_dump(
                mode="json"
            ):
                raise HTTPException(422, "Workflow and module revisions do not match.")
        for ref in data.case_refs:
            case = conn.execute(
                text(
                    "SELECT definition FROM case_revision WHERE case_id=:id AND revision=:rev"
                ),
                {"id": ref.id, "rev": ref.revision},
            ).scalar_one_or_none()
            if not case or data.approved and not case["approved"]:
                raise HTTPException(422, "Select an available approved case revision.")
        refs = [(r.id, r.revision) for r in data.case_refs]
        if len(refs) != len(set(refs)):
            raise HTTPException(422, "Select each case revision once.")
        if data.code is not None:
            try:
                payload["digest"] = persist_source(project_id, data.code)
            except OSError:
                raise HTTPException(
                    503, "Automation source storage is unavailable."
                ) from None
        if (
            head
            and head.definition == payload
            and data.revision in (version, version - 1)
        ):
            return view(head)
        if data.revision != version:
            raise HTTPException(
                409, "The catalogue entry changed. Reload its latest revision."
            )
        if head and head.kind != data.kind:
            raise HTTPException(409, "Keep the original entry type when revising it.")
        row = conn.execute(
            text("""INSERT INTO catalog_revision(project_id,id,revision,kind,definition)
            VALUES(:project,:id,:rev,:kind,CAST(:definition AS jsonb)) RETURNING *"""),
            {
                "project": project_id,
                "id": item_id,
                "rev": version + 1,
                "kind": data.kind,
                "definition": json.dumps(payload),
            },
        ).one()
        audit(
            conn, principal, "catalog.approved" if data.approved else "catalog.drafted"
        )
        return view(row)


@router.get("/catalog/{item_id}/source")
def source(
    project_id: UUID, item_id: UUID, revision: int, principal=Depends(project_access)
):
    with project_transaction(principal) as conn:
        asset = resolve(
            conn,
            Reference(id=item_id, revision=revision),
            "automation",
            missing_status=404,
        )
    try:
        code = source_path(project_id, asset["digest"]).read_text()
    except OSError:
        raise HTTPException(
            503, "The retained automation source is unavailable."
        ) from None
    if hashlib.sha256(code.encode()).hexdigest() != asset["digest"]:
        raise HTTPException(503, "Automation source checksum failed.")
    return {"code": code, "digest": asset["digest"]}


def case_references(conn, definition):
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
            resolved = resolve(conn, Reference(**ref), kind, approved)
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


@router.get("/suites/{item_id}/preview")
def preview(
    project_id: UUID, item_id: UUID, revision: int, principal=Depends(project_access)
):
    with project_transaction(principal) as conn:
        suite = resolve(
            conn,
            Reference(id=item_id, revision=revision),
            "suite",
            True,
            missing_status=404,
        )
        items = []
        for ref in suite["case_refs"]:
            row = conn.execute(
                text("SELECT * FROM case_revision WHERE case_id=:id AND revision=:rev"),
                {"id": UUID(ref["id"]), "rev": ref["revision"]},
            ).first()
            if not row or not row.definition["approved"]:
                raise HTTPException(409, "A pinned case revision is unavailable.")
            case_references(conn, row.definition)
            items.append(
                {
                    "id": str(row.case_id),
                    "revision": row.revision,
                    "definition": row.definition,
                }
            )
    return {
        "project_id": project_id,
        "suite": {"id": item_id, "revision": revision},
        "items": items,
    }
