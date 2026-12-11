"""Authenticated runner routes for resumable artifact transfer."""
from uuid import UUID
from .errors import HTTPException
from .runners import runner_transaction
from .artifact_uploads import begin, append, finalize, UploadError

def _header(request, name):
    value = request.headers.get(name)
    if not value:
        raise HTTPException(400, f"Missing {name} header.")
    return value

def start(project_id: UUID, runner_id: UUID, session_id: UUID, request):
    try:
        size = int(_header(request, "X-Upload-Size"))
    except ValueError:
        raise HTTPException(400, "X-Upload-Size must be an integer.") from None
    digest = _header(request, "X-Upload-Digest")
    mime = request.headers.get("content-type", "application/octet-stream").split(";", 1)[0]
    try:
        with runner_transaction(project_id, runner_id, request):
            return begin(project_id, session_id, size=size, digest=digest, mime=mime)
    except UploadError as error:
        raise HTTPException(422, str(error)) from None

def chunk(project_id: UUID, runner_id: UUID, session_id: UUID, request):
    try:
        offset = int(_header(request, "X-Upload-Offset"))
    except ValueError:
        raise HTTPException(400, "X-Upload-Offset must be an integer.") from None
    body = request.read(16 * 1024 * 1024 + 1)
    if len(body) > 16 * 1024 * 1024:
        raise HTTPException(413, "Upload chunk exceeds the 16 MiB limit.")
    try:
        with runner_transaction(project_id, runner_id, request):
            return append(project_id, session_id, offset=offset, chunk=body)
    except UploadError as error:
        raise HTTPException(409, str(error)) from None

def finish(project_id: UUID, runner_id: UUID, session_id: UUID, request):
    try:
        with runner_transaction(project_id, runner_id, request):
            return finalize(project_id, session_id)
    except UploadError as error:
        raise HTTPException(409, str(error)) from None
