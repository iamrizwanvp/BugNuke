"""Bounded manual evidence uploads retain the outcome independently."""

import hashlib
from uuid import UUID
from .errors import HTTPException
from django.db import connection
from django.http import HttpResponse
from .django_app.identity_views import project_transaction
from .django_app.models import AuditEvent, ManualResult, ResultEvidence
from .storage import write_blob, blob_path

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


def store(project_id, run_id, item_id, mime, body, principal):
    digest = hashlib.sha256(body).hexdigest()
    with project_transaction(principal, "maintainer", "reviewer", "author"):
        if not ManualResult.objects.filter(project_id=project_id, id=run_id).exists():
            raise HTTPException(404, "Run unavailable.")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                ["evidence:" + str(project_id) + str(item_id)],
            )
        prior = ResultEvidence.objects.filter(project_id=project_id, id=item_id).first()
        if prior:
            if prior.run_id != run_id or prior.digest != digest or prior.mime != mime:
                raise HTTPException(
                    409, "This evidence identity already refers to different content."
                )
            return {"id": item_id, "digest": digest, "mime": mime, "size": prior.size}
        try:
            write_blob("evidence", project_id, body)
        except OSError:
            raise HTTPException(
                503, "Evidence storage unavailable. The recorded outcome is retained."
            ) from None
        ResultEvidence.objects.create(
            project_id=project_id, run_id=run_id, id=item_id, digest=digest, mime=mime, size=len(body)
        )
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="evidence.attached"
        )
    return {"id": item_id, "digest": digest, "mime": mime, "size": len(body)}


def list_evidence(project_id: UUID, run_id: UUID, principal):
    with project_transaction(principal):
        if not ManualResult.objects.filter(project_id=project_id, id=run_id).exists():
            raise HTTPException(404, "Run unavailable.")
        return list(
            ResultEvidence.objects.filter(project_id=project_id, run_id=run_id)
            .order_by("id")
            .values("id", "digest", "mime", "size")
        )


def download(project_id: UUID, item_id: UUID, principal):
    with project_transaction(principal):
        row = ResultEvidence.objects.filter(project_id=project_id, id=item_id).first()
        if row is None:
            raise HTTPException(404, "Evidence unavailable.")
    try:
        content = blob_path("evidence", project_id, row.digest).read_bytes()
    except OSError:
        raise HTTPException(410, "The retained evidence file is unavailable.") from None
    if (
        len(content) != row.size
        or hashlib.sha256(content).hexdigest() != row.digest
    ):
        raise HTTPException(503, "Evidence verification failed.")
    return HttpResponse(
        content,
        content_type=row.mime,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": 'attachment; filename="evidence-'
            + str(item_id)
            + "."
            + types[row.mime][1]
            + '"',
            "Content-Security-Policy": "default-src 'none'",
            "Cache-Control": "no-store",
        },
    )
