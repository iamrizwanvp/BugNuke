"""Project-scoped encrypted provider configuration and safe connection tests."""
from uuid import uuid4
from pydantic import BaseModel, Field, SecretStr
from django.db.models import Max
from .identity_views import endpoint, project_transaction
from .models import AIProviderConfig, AIUsageEvent
from backend.secrets import cipher
from backend.errors import HTTPException

class ProviderInput(BaseModel):
    id: str | None = None
    provider: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=200)
    endpoint: str | None = Field(default=None, max_length=2048)
    credential: SecretStr | None = None
    capabilities: list[str] = Field(default_factory=list, max_length=20)
    agent: str = Field(default="bugnuke", min_length=1, max_length=80)

@endpoint(["GET"], project=True)
def providers(request, response, user, principal, data, project_id):
    with project_transaction(principal) as scoped:
        rows = AIProviderConfig.objects.filter(project_id=scoped).order_by("id", "-revision")
        latest = {}
        for row in rows:
            latest.setdefault(str(row.id), row)
        return [{"id": str(row.id), "revision": row.revision, "provider": row.provider, "model": row.model, "definition": {**row.definition, "credential_configured": row.credential is not None}} for row in latest.values()]

@endpoint(["PUT"], ProviderInput, project=True)
def save(request, response, user, principal, data, project_id):
    with project_transaction(principal, "maintainer") as scoped:
        config_id = data.id or str(uuid4())
        current = AIProviderConfig.objects.filter(project_id=scoped, id=config_id).aggregate(Max("revision"))["revision__max"] or 0
        credential = cipher().encrypt(data.credential.get_secret_value().encode()) if data.credential else None
        definition = {"endpoint": data.endpoint, "capabilities": data.capabilities, "agent": data.agent}
        row = AIProviderConfig.objects.create(project_id=scoped, id=config_id, revision=current + 1, provider=data.provider, model=data.model, definition=definition, credential=credential)
        return {"id": str(row.id), "revision": row.revision, "provider": row.provider, "model": row.model, "credential_configured": credential is not None}

@endpoint(["POST"], project=True)
def connection_test(request, response, user, principal, data, project_id, config_id):
    with project_transaction(principal, "maintainer", "reviewer") as scoped:
        row = AIProviderConfig.objects.filter(project_id=scoped, id=config_id).order_by("-revision").first()
        if not row:
            raise HTTPException(404, "AI provider configuration unavailable.")
        # Real network adapters are intentionally added in the provider-adapter phase.
        return {"status": "not_tested", "provider": row.provider, "model": row.model, "message": "Provider adapter not installed; no external request was made."}
