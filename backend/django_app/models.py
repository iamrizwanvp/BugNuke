"""ORM mappings for existing tables owned by Alembic."""

from django.contrib.postgres.functions import TransactionNow
from django.db import models


class Organization(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.TextField()

    class Meta:
        managed = False
        db_table = "organization"


class Project(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.TextField()
    organization = models.ForeignKey(Organization, on_delete=models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = "project"


class ProjectMember(models.Model):
    pk = models.CompositePrimaryKey("project_id", "user_id")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    user_id = models.UUIDField()
    role = models.TextField()

    class Meta:
        managed = False
        db_table = "project_member"


class AppUser(models.Model):
    id = models.UUIDField(primary_key=True)
    email = models.TextField(unique=True)
    password_hash = models.TextField()
    name = models.TextField()

    class Meta:
        managed = False
        db_table = "app_user"


class OrganizationMember(models.Model):
    pk = models.CompositePrimaryKey("organization_id", "user_id")
    organization = models.ForeignKey(Organization, on_delete=models.DO_NOTHING)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = "org_member"


class AppSession(models.Model):
    token_hash = models.TextField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING)
    csrf = models.TextField()
    expires_at = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "app_session"


class AuditEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, null=True)
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING, null=True)
    action = models.TextField()
    created_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "audit_event"


class ProjectEnvironment(models.Model):
    pk = models.CompositePrimaryKey("project_id", "name", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    name = models.TextField()
    revision = models.IntegerField()
    base_url = models.TextField()
    profile = models.JSONField(default=dict)
    secret = models.BinaryField(null=True)

    class Meta:
        managed = False
        db_table = "project_environment"


class CaseRevision(models.Model):
    pk = models.CompositePrimaryKey("project_id", "case_id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    case_id = models.UUIDField()
    revision = models.IntegerField()
    definition = models.JSONField()
    saved_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "case_revision"


class ManualResult(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    case_id = models.UUIDField()
    revision = models.IntegerField()
    environment = models.TextField()
    build = models.TextField()
    observed = models.TextField()
    passed = models.BooleanField()
    recorded_at = models.DateTimeField(db_default=TransactionNow())
    checks = models.JSONField(null=True)
    context = models.JSONField()

    class Meta:
        managed = False
        db_table = "manual_result"


class CatalogRevision(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    revision = models.IntegerField()
    kind = models.TextField()
    definition = models.JSONField()
    saved_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "catalog_revision"


class MemoryRevision(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    revision = models.IntegerField()
    definition = models.JSONField()
    saved_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "memory_revision"


class RetestPreview(models.Model):
    token_hash = models.TextField(primary_key=True)
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING)
    manifest = models.JSONField()
    expires_at = models.DateTimeField()
    committed_run = models.UUIDField(null=True)

    class Meta:
        managed = False
        db_table = "retest_preview"


class DefectRevision(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    revision = models.IntegerField()
    definition = models.JSONField()
    saved_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "defect_revision"


class ResultEvidence(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id")
    project_id = models.UUIDField()
    run_id = models.UUIDField()
    id = models.UUIDField()
    digest = models.TextField()
    mime = models.TextField()
    size = models.IntegerField()

    class Meta:
        managed = False
        db_table = "result_evidence"


class RunnerPairing(models.Model):
    pk = models.CompositePrimaryKey("project_id", "token_hash")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    token_hash = models.TextField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)
    created_by = models.ForeignKey(
        AppUser, on_delete=models.DO_NOTHING, db_column="created_by"
    )

    class Meta:
        managed = False
        db_table = "runner_pairing"


class AuthoringInstruction(models.Model):
    id = models.UUIDField(primary_key=True)
    project_id = models.UUIDField()
    user_id = models.UUIDField()
    version = models.IntegerField()
    payload = models.BinaryField()

    class Meta:
        managed = False
        db_table = "authoring_instruction"


class AuthoringSession(models.Model):
    id = models.UUIDField(primary_key=True)
    project_id = models.UUIDField()
    user_id = models.UUIDField()
    updated_at = models.DateTimeField(auto_now=True)
    version = models.IntegerField()
    summary = models.BinaryField()
    payload = models.BinaryField()

    class Meta:
        managed = False
        db_table = "authoring_session"


class BrowserExploration(models.Model):
    id = models.UUIDField(primary_key=True)
    project_id = models.UUIDField()
    user_id = models.UUIDField()
    runner_id = models.UUIDField()
    expires_at = models.DateTimeField()
    state = models.TextField()
    data = models.JSONField()

    class Meta:
        managed = False
        db_table = "browser_exploration"


class Runner(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    name = models.TextField()
    instance_id = models.UUIDField()
    credential_hash = models.TextField()
    credential_expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    paired_at = models.DateTimeField(db_default=TransactionNow())
    last_seen = models.DateTimeField(null=True)
    protocol = models.IntegerField()
    platform = models.TextField()
    capabilities = models.JSONField(default=list)

    class Meta:
        managed = False
        db_table = "runner"


class AIProviderConfig(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    revision = models.IntegerField()
    provider = models.TextField()
    model = models.TextField()
    definition = models.JSONField()
    credential = models.BinaryField(null=True)
    created_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "ai_provider_config"


class AIUsageEvent(models.Model):
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField(primary_key=True)
    provider = models.TextField()
    model = models.TextField()
    agent = models.TextField()
    input_units = models.IntegerField()
    output_units = models.IntegerField()
    estimated_cost = models.DecimalField(max_digits=18, decimal_places=8, null=True)
    created_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "ai_usage_event"


class AIAgentPolicy(models.Model):
    pk = models.CompositePrimaryKey("project_id", "id", "revision")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    id = models.UUIDField()
    revision = models.IntegerField()
    agent = models.TextField()
    provider_config_id = models.UUIDField()
    fallback_config_ids = models.JSONField()
    allowed_tools = models.JSONField()
    monthly_budget_units = models.IntegerField()
    data_sharing = models.TextField()
    created_at = models.DateTimeField(db_default=TransactionNow())

    class Meta:
        managed = False
        db_table = "ai_agent_policy"
