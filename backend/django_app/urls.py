import json
from pathlib import Path
from django.http import JsonResponse, HttpResponse
from django.urls import path
from django.views.decorators.http import require_safe
from backend.health import ready as legacy_readiness


@require_safe
def live(request):
    request.get_host()
    return JsonResponse({"status": "alive"}, headers={"Cache-Control": "no-store"})


@require_safe
def ready(request):
    result = legacy_readiness()
    request.get_host()
    return JsonResponse(
        json.loads(result.content),
        status=result.status_code,
        headers={"Cache-Control": "no-store"},
    )


urlpatterns = [path("api/v1/health/live", live), path("api/v1/health/ready", ready)]


@require_safe
def index(request):
    request.get_host()
    page = Path(__file__).resolve().parents[2] / "frontend" / "out" / "index.html"
    if not page.exists():
        return JsonResponse(
            {"detail": "Build the frontend with npm run build in frontend/."},
            status=503,
        )
    return HttpResponse(
        page.read_text().replace(
            "<head>", '<head><meta name="bugnuke-api" content="/api/v1">', 1
        ),
        headers={"Cache-Control": "no-store"},
    )


urlpatterns.append(path("", index))

from . import identity_views as identity

urlpatterns += [
    path("api/v1/auth/register", identity.register),
    path("api/v1/auth/login", identity.login),
    path("api/v1/auth/session", identity.session),
    path("api/v1/auth/rotate", identity.rotate),
    path("api/v1/auth/logout", identity.logout),
    path(
        "api/v1/organizations/<uuid:organization_id>/projects", identity.create_project
    ),
    path("api/v1/projects/<uuid:project_id>/members", identity.members),
    path("api/v1/projects/<uuid:project_id>/audit", identity.audit),
    path("api/v1/projects/<uuid:project_id>/environments", identity.environments),
]

from . import workspace_views as workspace

urlpatterns += [
    path("api/v1/projects/<uuid:project_id>/workspace", workspace.workspace),
    path(
        "api/v1/projects/<uuid:project_id>/cases/<uuid:case_id>/revisions",
        workspace.revisions,
    ),
    path("api/v1/projects/<uuid:project_id>/cases/<uuid:case_id>", workspace.save_case),
    path(
        "api/v1/projects/<uuid:project_id>/manual-runs/<uuid:run_id>",
        workspace.record_run,
    ),
]

from . import catalog_views as catalog

urlpatterns += [
    path("api/v1/projects/<uuid:project_id>/catalog", catalog.catalog),
    path("api/v1/projects/<uuid:project_id>/catalog/<uuid:item_id>", catalog.save),
    path("api/v1/projects/<uuid:project_id>/suites/<uuid:item_id>/selection", catalog.selection),
    path(
        "api/v1/projects/<uuid:project_id>/catalog/<uuid:item_id>/revisions/<int:revision>",
        catalog.revision,
    ),
    path(
        "api/v1/projects/<uuid:project_id>/catalog/<uuid:item_id>/source",
        catalog.source,
    ),
    path(
        "api/v1/projects/<uuid:project_id>/suites/<uuid:item_id>/preview",
        catalog.preview,
    ),
]

from .product_views import urlpatterns as product_patterns

urlpatterns += product_patterns

from .runner_views import urlpatterns as runner_patterns

urlpatterns += runner_patterns

from . import ai_views, authoring_history, draft_views, order_views

urlpatterns += [
    path("api/v1/projects/<uuid:project_id>/catalog/<uuid:item_id>/order-cases", order_views.preview),
    path("api/v1/projects/<uuid:project_id>/ai/case-drafts", draft_views.generate),
    path("api/v1/projects/<uuid:project_id>/ai/pending-coverage", draft_views.pending),
    path("api/v1/projects/<uuid:project_id>/ai/authoring-sessions", authoring_history.history),
    path("api/v1/projects/<uuid:project_id>/ai/instructions", authoring_history.instructions),
    path("api/v1/projects/<uuid:project_id>/ai/instructions/save", authoring_history.save_instruction),
    path("api/v1/projects/<uuid:project_id>/ai/instructions/<uuid:instruction_id>", authoring_history.delete_instruction),
    path("api/v1/projects/<uuid:project_id>/ai/authoring-sessions/<uuid:session_id>", authoring_history.detail),
    path("api/v1/projects/<uuid:project_id>/ai/draft-context", draft_views.draft_context),
    path("api/v1/projects/<uuid:project_id>/ai/models", ai_views.models),
    path("api/v1/projects/<uuid:project_id>/ai/providers", ai_views.providers),
    path("api/v1/projects/<uuid:project_id>/ai/providers/configure", ai_views.save),
    path("api/v1/projects/<uuid:project_id>/ai/providers/<uuid:config_id>/test", ai_views.connection_test),
    path("api/v1/projects/<uuid:project_id>/ai/policies", ai_views.policies),
    path("api/v1/projects/<uuid:project_id>/ai/policies/configure", ai_views.save_policy),
    path("api/v1/projects/<uuid:project_id>/ai/usage", ai_views.usage),
]

from . import api_asset_views
urlpatterns += [
    path("api/v1/projects/<uuid:project_id>/api-assets", api_asset_views.assets),
    path("api/v1/projects/<uuid:project_id>/api-assets/import", api_asset_views.import_asset),
]
from backend import api_run_views
urlpatterns += [
    path("api/v1/projects/<uuid:project_id>/api-runs", api_run_views.results),
    path("api/v1/projects/<uuid:project_id>/api-runs/execute", api_run_views.execute),
]

from django.views.static import serve
from django.urls import re_path


@require_safe
def exported_asset(request, asset):
    request.get_host()
    response = serve(
        request, asset, document_root=Path(__file__).resolve().parents[2] / "frontend" / "out"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


urlpatterns += [
    re_path(r"^(?P<asset>_next/.+|icon\.svg|favicon\.ico)$", exported_asset),
]
