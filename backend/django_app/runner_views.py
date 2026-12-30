"""Django routes for the runner and job protocols."""

from . import exploration, runner_management
from django.urls import path
from backend import execution, leases, runners, runner_artifacts
from .identity_views import endpoint

urlpatterns = []
PREFIX = "api/v1/projects/<uuid:project_id>/"


def route(pattern, method, operation, model=None, *, runner=False, status=200):
    @endpoint([method], model, authenticated=not runner, project=not runner, status=status)
    def view(request, response, user, principal, data, **kwargs):
        if model is not None:
            kwargs["data"] = data
        if runner:
            kwargs["request"] = request
        else:
            kwargs["principal"] = principal
        return operation(**kwargs)

    urlpatterns.append(path(PREFIX + pattern, view))


route("ai/explorations", "POST", exploration.start, exploration.Start)
route("ai/explorations/<uuid:session_id>", "GET", exploration.status)
route("ai/explorations/<uuid:session_id>/cancel", "POST", exploration.cancel)
route("runners/<uuid:runner_id>/explore", "POST", exploration.claim, exploration.Poll, runner=True)
route("runners/<uuid:runner_id>/explore/<uuid:session_id>", "POST", exploration.step, exploration.Step, runner=True)
route("runners/<uuid:runner_id>/explore/<uuid:session_id>/preview", "POST", exploration.preview, exploration.Preview, runner=True)
route("runners", "GET", runner_management.list_runners)
route("runners/pair", "POST", runner_management.pair, runners.Pair, runner=True)
route("runners/pairing-tokens", "POST", runner_management.pairing_token)
route("runners/pairing-tokens/revoke", "POST", runner_management.revoke_pairing)
route("runners/<uuid:runner_id>/revoke", "POST", runner_management.revoke)
route("runners/<uuid:runner_id>/hello", "POST", runner_management.hello, runners.Hello, runner=True)
route("runners/<uuid:runner_id>/claims", "POST", leases.claim, leases.Claim, runner=True)
route("runners/<uuid:runner_id>/jobs/<uuid:job_id>/renew", "POST", leases.renew, leases.Lease, runner=True)
route("runners/<uuid:runner_id>/jobs/<uuid:job_id>/complete", "POST", leases.complete, leases.Complete, runner=True)
route("runners/<uuid:runner_id>/jobs/<uuid:job_id>/events", "POST", leases.event, leases.Event, runner=True)
route("runners/<uuid:runner_id>/artifacts/<uuid:session_id>", "POST", runner_artifacts.start, runner=True)
route("runners/<uuid:runner_id>/artifacts/<uuid:session_id>/chunks", "PUT", runner_artifacts.chunk, runner=True)
route("runners/<uuid:runner_id>/artifacts/<uuid:session_id>/complete", "POST", runner_artifacts.finish, runner=True)
route("artifacts/<uuid:session_id>", "GET", runner_artifacts.download)
route("artifacts/cleanup", "POST", runner_artifacts.cleanup)
route("execution/jobs", "GET", execution.jobs)
route("execution/jobs/<uuid:job_id>", "PUT", execution.submit, execution.Submit, status=202)
route("execution/jobs/<uuid:job_id>/cancel", "POST", execution.cancel)
route("execution/reconcile", "POST", execution.reconcile)
route("execution/outbox", "GET", execution.outbox)
route("execution/outbox/ack", "POST", execution.ack_outbox, execution.OutboxAck)
route("execution/jobs/<uuid:job_id>/retry", "POST", execution.retry, execution.Retry)
