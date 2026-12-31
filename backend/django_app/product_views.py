"""Django transport for project findings and saved evidence."""

from django.db.models import F, Func, OuterRef, Subquery, TextField, Value, Window
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Lower, RowNumber, StrIndex
from django.http import HttpResponse
from django.urls import path
from backend.errors import HTTPException
from backend import defects, evidence, memory, retests
from backend.identity import require_role
from .identity_views import endpoint, project_transaction
from .models import DefectRevision, MemoryRevision
from . import defect_writes, memory_writes, result_writes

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
        "outdated",
        "all",
    }:
        raise HTTPException(422, "Invalid memory search filters.")
    with project_transaction(principal) as scoped_project:
        revisions = MemoryRevision.objects.filter(project_id=scoped_project)
        newest = revisions.filter(id=OuterRef("id")).order_by("-revision").values("revision")[:1]
        combined_text = Func(
            KeyTextTransform("title", "definition"),
            Value(" "),
            KeyTextTransform("content", "definition"),
            template="(%(expressions)s)",
            arg_joiner=" || ",
            output_field=TextField(),
        )
        heads = revisions.filter(revision=Subquery(newest)).alias(
            match_position=StrIndex(Lower(combined_text), Lower(Value(query)))
        ).filter(match_position__gt=0)
        if state != "all":
            heads = heads.filter(definition__state=state)
        return [memory.view(row) for row in heads.order_by("-saved_at", "id")]


def memory_history(project_id, item_id, principal):
    with project_transaction(principal) as scoped_project:
        rows = [
            memory.view(row)
            for row in MemoryRevision.objects.filter(
                project_id=scoped_project, id=item_id
            ).order_by("-revision")
        ]
        if not rows:
            raise HTTPException(404, "Memory entry unavailable.")
        return rows


def defect_list(project_id, principal):
    with project_transaction(principal) as scoped_project:
        heads = (
            DefectRevision.objects.filter(project_id=scoped_project)
            .annotate(
                position=Window(
                    expression=RowNumber(),
                    partition_by=F("id"),
                    order_by=F("revision").desc(),
                )
            )
            .filter(position=1)
            .order_by("-saved_at", "id")
        )
        return [defects.view(row) for row in heads]


def defect_history(project_id, item_id, principal):
    with project_transaction(principal) as scoped_project:
        history = [
            defects.view(row)
            for row in DefectRevision.objects.filter(
                project_id=scoped_project, id=item_id
            ).order_by("-revision")
        ]
        if not history:
            raise HTTPException(404, "Defect unavailable.")
        return history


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
route("memory/<uuid:item_id>/revisions", "GET", memory_history)
route("memory/<uuid:item_id>", "PUT", memory_writes.propose, memory.Proposal)
route("memory/<uuid:item_id>/review", "POST", memory_writes.review, memory.Decision)
route("defects", "GET", defect_list)
route("defects/<uuid:item_id>/revisions", "GET", defect_history)
route("defects/<uuid:item_id>", "PUT", defect_writes.draft, defects.Draft)
route("defects/<uuid:item_id>/review", "POST", defect_writes.review, defects.Review)
route("runs/<uuid:run_id>/retest-preview", "POST", result_writes.preview, retests.Retest)
route("runs/<uuid:run_id>/retest-start", "POST", result_writes.start, retests.Start)
route("runs/<uuid:run_id>/evidence", "GET", evidence.list_evidence)

route("memory/affected-cases", "GET", memory_writes.affected)
route("memory/<uuid:item_id>/invalidate", "POST", memory_writes.invalidate, memory.Invalidate)

from .knowledge_lifecycle import replay
route("memory/<uuid:item_id>/replay", "POST", replay, memory.Replay)
