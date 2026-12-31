"""Django views for immutable business cases and manual results."""

from functools import partial

from django.db import connection
from django.db.models import F, OuterRef, Subquery, Window
from django.db.models.functions import RowNumber

from backend import workspace_service as service
from backend.catalog import validate_case_references
from backend.errors import HTTPException
from backend.identity import require_role
from backend.results import case_view, run_view

from .catalog_queries import resolve_revision
from .database import runtime_transaction
from . import result_writes
from .order_views import check_decision
from .identity_views import endpoint, project_transaction
from .models import AuditEvent, CaseRevision, ManualResult


@endpoint(["GET"], project=True)
def workspace(request, response, user, principal, data, project_id):
    with runtime_transaction(repeatable_read=True):
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('bugnuke.project', %s, true)", [str(project_id)])
        cases = (
            CaseRevision.objects.filter(project_id=project_id)
            .annotate(
                position=Window(
                    expression=RowNumber(),
                    partition_by=F("case_id"),
                    order_by=F("revision").desc(),
                )
            )
            .filter(position=1)
            .order_by("-saved_at", "case_id")
        )
        definition = CaseRevision.objects.filter(
            project_id=OuterRef("project_id"),
            case_id=OuterRef("case_id"),
            revision=OuterRef("revision"),
        ).values("definition")
        runs = (
            ManualResult.objects.filter(project_id=project_id)
            .annotate(definition=Subquery(definition))
            .order_by("-recorded_at", "id")
        )
        return {
            "cases": [case_view(row) for row in cases],
            "runs": [run_view(row) for row in runs],
        }


@endpoint(["GET"], project=True)
def revisions(request, response, user, principal, data, project_id, case_id):
    with project_transaction(principal) as scoped_project:
        history = [
            case_view(row)
            for row in CaseRevision.objects.filter(
                project_id=scoped_project, case_id=case_id
            ).order_by("-revision")
        ]
        if not history:
            raise HTTPException(404, "Case unavailable.")
        return history


@endpoint(["PUT"], service.Case, project=True)
def save_case(request, response, user, principal, data, project_id, case_id):
    editors = ("maintainer", "reviewer", "author")
    approvers = ("maintainer", "reviewer")
    require_role(principal, *editors)
    if data.approved:
        require_role(principal, *approvers)
    definition = data.model_dump(mode="json", exclude={"revision"}, exclude_none=True)

    with project_transaction(principal, *(approvers if data.approved else editors)):
        validate_case_references(definition, partial(resolve_revision, project_id))
        from .memory_writes import pinned
        pinned(project_id, definition)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                ["case:" + str(project_id) + str(case_id)],
            )
        head = (
            CaseRevision.objects.filter(project_id=project_id, case_id=case_id)
            .order_by("-revision")
            .first()
        )
        check_decision(project_id, case_id, definition, head.definition if head else None)
        version = head.revision if head else 0
        if head and head.definition == definition and data.revision in (version, version - 1):
            return case_view(head)
        if data.revision != version:
            raise HTTPException(
                409,
                "This case changed. Copy your edits, then reload the workspace to review the latest revision.",
            )
        row = CaseRevision.objects.create(
            project_id=project_id, case_id=case_id, revision=version + 1, definition=definition
        )
        AuditEvent.objects.create(
            project_id=project_id,
            user_id=principal["user_id"],
            action="case.approved" if data.approved else "case.drafted",
        )
        from .memory_writes import source_changed
        source_changed(project_id, "case", case_id, row.revision, principal["user_id"])
        return case_view(row)


@endpoint(["PUT"], service.Observation, project=True)
def record_run(request, response, user, principal, data, project_id, run_id):
    return result_writes.record_run(project_id, run_id, data, principal)
