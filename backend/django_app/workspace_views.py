"""Django views for immutable business cases and manual results."""

from django.db import connection
from django.db.models import F, OuterRef, Subquery, Window
from django.db.models.functions import RowNumber

from backend import workspace_service as service
from backend.errors import HTTPException
from backend.results import case_view, run_view

from .database import runtime_transaction
from .identity_views import endpoint, project_transaction
from .models import CaseRevision, ManualResult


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
    return service.save_case(project_id, case_id, data, principal)


@endpoint(["PUT"], service.Observation, project=True)
def record_run(request, response, user, principal, data, project_id, run_id):
    return service.record_run(project_id, run_id, data, principal)
