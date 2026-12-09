"""Django transport for project findings and saved evidence."""

from django.http import HttpResponse
from django.urls import path
from backend.errors import HTTPException
from backend import defects, evidence, memory, retests
from backend.identity import require_role
from .identity_views import endpoint

urlpatterns = []
PREFIX = "api/v1/projects/<uuid:project_id>/"


def route(pattern, method, operation, model=None):
    @endpoint([method], model, project=True)
    def view(request, response, user, principal, data, **kwargs):
        if model is not None:
            kwargs["data"] = data
        return operation(principal=principal, **kwargs)

    urlpatterns.append(path(PREFIX + pattern, view))


@endpoint(["GET"], project=True)
def search(request, response, user, principal, data, project_id):
    query = request.query.get("q", "")
    state = request.query.get("state", "confirmed")
    if len(query) > 300 or state not in {
        "confirmed",
        "proposed",
        "observed",
        "rejected",
        "superseded",
        "all",
    }:
        raise HTTPException(422, "Invalid memory search filters.")
    return memory.search(project_id, query, state, principal)


@endpoint(["PUT"], project=True, raw=True)
def upload(request, response, user, principal, data, project_id, run_id, item_id):
    require_role(principal, "maintainer", "reviewer", "author")
    mime = request.headers.get("content-type", "").split(";")[0]
    if mime not in evidence.types:
        raise HTTPException(415, "Attach a PNG, JPEG, WebP or WebM file.")
    limit = evidence.types[mime][0]
    content = request.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, "Evidence exceeds the file-size limit.")
    if not evidence.valid_header(mime, content):
        raise HTTPException(422, "The file header does not match its evidence type.")
    return evidence.store(project_id, run_id, item_id, mime, content, principal)


@endpoint(["GET"], project=True)
def download(request, response, user, principal, data, project_id, item_id):
    result = evidence.download(project_id, item_id, principal)
    return HttpResponse(
        result.content, status=result.status_code, headers=dict(result.headers)
    )


urlpatterns.extend(
    [
        path(PREFIX + "memory", search),
        path(PREFIX + "runs/<uuid:run_id>/evidence/<uuid:item_id>", upload),
        path(PREFIX + "evidence/<uuid:item_id>/content", download),
    ]
)
route("memory/<uuid:item_id>/revisions", "GET", memory.history)
route("memory/<uuid:item_id>", "PUT", memory.propose, memory.Proposal)
route("memory/<uuid:item_id>/review", "POST", memory.review, memory.Decision)
route("defects", "GET", defects.defects)
route("defects/<uuid:item_id>/revisions", "GET", defects.history)
route("defects/<uuid:item_id>", "PUT", defects.draft, defects.Draft)
route("defects/<uuid:item_id>/review", "POST", defects.review, defects.Review)
route("runs/<uuid:run_id>/retest-preview", "POST", retests.preview, retests.Retest)
route("runs/<uuid:run_id>/retest-start", "POST", retests.start, retests.Start)
route("runs/<uuid:run_id>/evidence", "GET", evidence.list_evidence)
