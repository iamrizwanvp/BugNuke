"""Private authoring sessions. Persist validated suggestions, never live browser state."""

import json
from uuid import UUID, uuid4

from cryptography.fernet import InvalidToken

from backend.ai_generation import Instruction
from backend.errors import HTTPException
from backend.secrets import cipher

from .identity_views import endpoint, project_transaction
from .models import AuthoringInstruction, AuthoringSession


def encode(value):
    return cipher().encrypt(json.dumps(value, ensure_ascii=False).encode())


def decode(token):
    try:
        return json.loads(cipher().decrypt(bytes(token)))
    except InvalidToken:
        raise HTTPException(409, "This session is unreadable with the current key.") from None


class EditInstruction(Instruction):
    enabled: bool | None = None
    id: UUID | None = None
    version: int = 0


def instructions_for(project, principal):
    return AuthoringInstruction.objects.filter(project_id=project, user_id=principal["user_id"])


@endpoint(["GET"], project=True)
def instructions(request, response, user, principal, data, project_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as project:
        return [{"id": row.id, "version": row.version, **decode(row.payload)}
                for row in instructions_for(project, principal)]


@endpoint(["PUT"], EditInstruction, project=True)
def save_instruction(request, response, user, principal, data, project_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as project:
        rows = instructions_for(project, principal)
        if data.id:
            row = rows.select_for_update().filter(id=data.id, version=data.version).first()
            if not row:
                raise HTTPException(409, "Instructions changed. Reopen the composer.")
        else:
            if rows.count() >= 50:
                raise HTTPException(409, "Remove an unused instruction before adding another.")
            row = AuthoringInstruction(id=uuid4(), project_id=project, user_id=principal["user_id"], version=0)
        value = data.model_dump(exclude={"id", "version"}, exclude_none=True)
        row.payload = encode(value)
        row.version += 1
        row.save()
        return {"id": row.id, "version": row.version, **value}


@endpoint(["DELETE"], project=True)
def delete_instruction(request, response, user, principal, data, project_id, instruction_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as project:
        version = request.query.get("version")
        row = instructions_for(project, principal).select_for_update().filter(id=instruction_id).first()
        if not row or str(row.version) != version:
            raise HTTPException(409, "Instructions changed. Reopen the composer.")
        row.delete()
        return {"deleted": True}


def owned(project, principal):
    return AuthoringSession.objects.filter(project_id=project, user_id=principal["user_id"])


def find(query, identifier):
    row = query.filter(id=identifier).first()
    if row is None:
        raise HTTPException(404, "Authoring session unavailable.")
    return row


def prepare(project, principal, data, rules, policy):
    if not data.keep_session:
        if data.session_id or data.session_version:
            raise HTTPException(422, "Choose a saved session or start a new brief.")
        return None
    brief = data.model_dump(mode="json", exclude_none=True, exclude={
        "exploration_id", "review", "keep_session", "session_id", "session_version",
    })
    if not data.additional_roles:
        brief.pop("additional_roles", None)
    sources = [rule["source"] for rule in rules]
    if not data.session_id:
        if data.session_version:
            raise HTTPException(422, "Start a new brief without a version.")
        row = AuthoringSession(
            id=uuid4(), project_id=project, user_id=principal["user_id"], version=0,
            summary=encode({"feature": data.feature, "environment": data.environment}),
        )
        return row, {"brief": brief, "sources": sources, "batches": []}
    row = find(owned(project, principal).select_for_update(), data.session_id)
    if row.version != data.session_version:
        raise HTTPException(409, "This session changed. Reopen it before adding scenarios.")
    payload = decode(row.payload)
    if (
        data.exploration_id or brief != payload["brief"] or sources != payload["sources"]
        or policy.revision != payload["batches"][0]["policy_revision"]
    ):
        raise HTTPException(409, "The brief, sources or policy changed. Review a new scope.")
    return row, payload


def append(session, preview, review):
    row, payload = session
    batch = {k: v for k, v in preview.items() if k != "observations"}
    batch["focus"] = review.focus if review else ""
    payload["batches"].append(batch)
    row.version += 1
    row.payload = encode(payload)
    row.save()
    return {"id": str(row.id), "version": row.version}


@endpoint(["GET"], project=True)
def history(request, response, user, principal, data, project_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as project:
        rows = owned(project, principal).defer("payload").order_by("-updated_at")
        return [
            {"id": str(row.id), "version": row.version, "updated_at": row.updated_at,
             **decode(row.summary)}
            for row in rows
        ]


@endpoint(["GET", "DELETE"], project=True)
def detail(request, response, user, principal, data, project_id, session_id):
    with project_transaction(principal, "author", "reviewer", "maintainer") as project:
        query = owned(project, principal)
        if request.method == "DELETE":
            row = find(query.select_for_update(), session_id)
            if request.query.get("version") != str(row.version):
                raise HTTPException(409, "The session changed. Refresh before deleting.")
            row.delete()
            return {"deleted": True}
        row = find(query, session_id)
        return {"id": str(row.id), "version": row.version, **decode(row.payload)}
