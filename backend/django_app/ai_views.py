"""Project-scoped encrypted provider configuration and safe connection tests."""
from uuid import UUID, uuid4
from django.db import connection
from pydantic import BaseModel, Field, SecretStr
from django.db.models import Max
from .identity_views import endpoint, project_transaction
from .models import AIProviderConfig, AIUsageEvent, AIAgentPolicy
from backend.secrets import cipher
from backend.errors import HTTPException
from backend.ai_usage import totals
from backend.provider_adapters import probe_provider, ProviderAdapterError

class ProviderInput(BaseModel):
    id: str | None = None
    provider: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=200)
    endpoint: str | None = Field(default=None, max_length=2048)
    credential: SecretStr | None = None
    capabilities: list[str] = Field(default_factory=list, max_length=20)
    agent: str = Field(default="bugnuke", min_length=1, max_length=80)

class PolicyInput(BaseModel):
    id: str | None = None
    agent: str = Field(min_length=1, max_length=80)
    provider_config_id: UUID
    fallback_config_ids: list[UUID] = Field(default_factory=list, max_length=8)
    allowed_tools: list[str] = Field(default_factory=list, max_length=100)
    monthly_budget_units: int = Field(default=0, ge=0)
    data_sharing: str = Field(default="project_scoped", pattern="^(project_scoped|local_only|approved_external)$")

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
        if row.credential is None:
            return {"status": "not_tested", "provider": row.provider, "model": row.model, "message": "No provider credential is configured."}
        try:
            key = cipher().decrypt(bytes(row.credential)).decode()
            result = probe_provider(row.provider, row.model, row.definition.get("endpoint"), key)
            if row.provider != "anthropic":
                message = ("Model listed. Generation access has not been tested." if result["model_found"]
                           else "Provider connected but the model was not listed. Check the model name.")
                return {"status": "connected", "provider": row.provider, "model": row.model, **result, "message": message}
            return {"status": "passed", "provider": row.provider, "model": row.model, **result, "message": "Model responded to a test request."}
        except ProviderAdapterError as error:
            return {"status": "not_tested", "provider": row.provider, "model": row.model, "message": str(error)}
        except Exception:
            return {"status": "failed", "provider": row.provider, "model": row.model, "message": "Provider connection or model capability check failed."}

@endpoint(["GET"], project=True)
def policies(request, response, user, principal, data, project_id):
    with project_transaction(principal) as scoped:
        rows = AIAgentPolicy.objects.filter(project_id=scoped).order_by("agent", "-revision")
        latest = {}
        for row in rows:
            latest.setdefault(row.agent, row)
        return [{"id": str(row.id), "revision": row.revision, "agent": row.agent, "provider_config_id": str(row.provider_config_id), "fallback_config_ids": row.fallback_config_ids, "allowed_tools": row.allowed_tools, "monthly_budget_units": row.monthly_budget_units, "data_sharing": row.data_sharing} for row in latest.values()]

@endpoint(["PUT"], PolicyInput, project=True)
def save_policy(request, response, user, principal, data, project_id):
    with project_transaction(principal, "maintainer") as scoped:
        ids = [data.provider_config_id, *data.fallback_config_ids]
        available = AIProviderConfig.objects.filter(project_id=scoped, id__in=ids).values("id").distinct()
        if available.count() != len(ids):
            raise HTTPException(422, "Select distinct providers belonging to this project.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                           [f"policy:{scoped}:{data.agent}"])
        current = AIAgentPolicy.objects.filter(project_id=scoped, agent=data.agent).order_by("-revision").first()
        if data.id and (not current or str(current.id) != data.id):
            raise HTTPException(409, "Reload the current agent policy.")
        row = AIAgentPolicy.objects.create(
            project_id=scoped, id=current.id if current else uuid4(),
            revision=current.revision + 1 if current else 1, agent=data.agent,
            provider_config_id=data.provider_config_id,
            fallback_config_ids=list(map(str, data.fallback_config_ids)),
            allowed_tools=data.allowed_tools, monthly_budget_units=data.monthly_budget_units,
            data_sharing=data.data_sharing,
        )
        return {"id": str(row.id), "revision": row.revision, "agent": row.agent, "provider_config_id": str(row.provider_config_id), "fallback_config_ids": row.fallback_config_ids, "allowed_tools": row.allowed_tools, "monthly_budget_units": row.monthly_budget_units, "data_sharing": row.data_sharing}

@endpoint(["GET"], project=True)
def usage(request, response, user, principal, data, project_id):
    with project_transaction(principal) as scoped:
        return totals(scoped)
