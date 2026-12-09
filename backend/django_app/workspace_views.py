"""Django views for immutable business cases and manual results."""

from backend import workspace_service as service
from backend.errors import HTTPException
from backend.results import case_view

from .identity_views import endpoint, project_transaction
from .models import CaseRevision


@endpoint(["GET"], project=True)
def workspace(request, response, user, principal, data, project_id):
    return service.workspace(project_id, principal)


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
