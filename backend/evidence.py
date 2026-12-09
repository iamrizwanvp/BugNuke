"""Bounded manual evidence uploads retain the outcome independently."""

import hashlib
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from .identity import project_access, project_transaction, audit, require_role
from .storage import write_blob, blob_path

router = APIRouter(prefix="/api/v1/projects/{project_id}")
types = {
    "image/png": (5 * 1024 * 1024, "png"),
    "image/jpeg": (5 * 1024 * 1024, "jpg"),
    "image/webp": (5 * 1024 * 1024, "webp"),
    "video/webm": (20 * 1024 * 1024, "webm"),
}


def valid_header(mime, body):
    if mime == "image/png":
        return body.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/jpeg":
        return body.startswith(b"\xff\xd8\xff")
    if mime == "image/webp":
        return body[:4] == b"RIFF" and body[8:12] == b"WEBP"
    return body.startswith(b"\x1aE\xdf\xa3")


def store(project, run_id, id, mime, body, principal):
    digest = hashlib.sha256(body).hexdigest()
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        exists = conn.execute(
            text("SELECT 1 FROM manual_result WHERE id=:id"), {"id": run_id}
        ).first()
        if not exists:
            raise HTTPException(404, "Run unavailable.")
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "evidence:" + str(project) + str(id)},
        )
        prior = (
            conn.execute(text("SELECT * FROM result_evidence WHERE id=:id"), {"id": id})
            .mappings()
            .first()
        )
        if prior:
            if (
                prior["run_id"] != run_id
                or prior["digest"] != digest
                or prior["mime"] != mime
            ):
                raise HTTPException(
                    409, "This evidence identity already refers to different content."
                )
            return {"id": id, "digest": digest, "mime": mime, "size": prior["size"]}
        try:
            write_blob("evidence", project, body)
        except OSError:
            raise HTTPException(
                503, "Evidence storage unavailable. The recorded outcome is retained."
            ) from None
        conn.execute(
            text("""INSERT INTO result_evidence(project_id,run_id,id,digest,mime,size)
            VALUES(:project,:run,:id,:digest,:mime,:size)"""),
            {
                "project": project,
                "run": run_id,
                "id": id,
                "digest": digest,
                "mime": mime,
                "size": len(body),
            },
        )
        audit(conn, principal, "evidence.attached")
    return {"id": id, "digest": digest, "mime": mime, "size": len(body)}


@router.put("/runs/{run_id}/evidence/{item_id}")
async def upload(
    project_id: UUID,
    run_id: UUID,
    item_id: UUID,
    request: Request,
    principal=Depends(project_access),
):
    require_role(principal, "maintainer", "reviewer", "author")
    mime = request.headers.get("content-type", "").split(";")[0]
    if mime not in types:
        raise HTTPException(415, "Attach a PNG, JPEG, WebP or WebM file.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > types[mime][0]:
            raise HTTPException(413, "Evidence exceeds the file-size limit.")
        content.extend(chunk)
    if not valid_header(mime, content):
        raise HTTPException(422, "The file header does not match its evidence type.")
    return await run_in_threadpool(
        store, project_id, run_id, item_id, mime, bytes(content), principal
    )


@router.get("/runs/{run_id}/evidence")
def list_evidence(project_id: UUID, run_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        if not conn.execute(
            text("SELECT 1 FROM manual_result WHERE id=:id"), {"id": run_id}
        ).first():
            raise HTTPException(404, "Run unavailable.")
        rows = (
            conn.execute(
                text(
                    "SELECT id,digest,mime,size FROM result_evidence WHERE run_id=:run ORDER BY id"
                ),
                {"run": run_id},
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


@router.get("/evidence/{item_id}/content")
def download(project_id: UUID, item_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        row = (
            conn.execute(
                text("SELECT * FROM result_evidence WHERE id=:id"), {"id": item_id}
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "Evidence unavailable.")
    try:
        content = blob_path("evidence", project_id, row["digest"]).read_bytes()
    except OSError:
        raise HTTPException(410, "The retained evidence file is unavailable.") from None
    if (
        len(content) != row["size"]
        or hashlib.sha256(content).hexdigest() != row["digest"]
    ):
        raise HTTPException(503, "Evidence verification failed.")
    return Response(
        content,
        media_type=row["mime"],
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": 'attachment; filename="evidence-'
            + str(item_id)
            + "."
            + types[row["mime"]][1]
            + '"',
            "Content-Security-Policy": "default-src 'none'",
            "Cache-Control": "no-store",
        },
    )
