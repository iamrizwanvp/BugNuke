"""Project-scoped encrypted AI provider and policy configuration."""
from alembic import op

revision = "0012_ai_provider_configuration"
down_revision = "0011_execution_retry_generations"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""CREATE TABLE ai_provider_config (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL,
        revision integer NOT NULL, provider text NOT NULL, model text NOT NULL,
        definition jsonb NOT NULL, credential bytea, created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id,id,revision));
        CREATE TABLE ai_usage_event (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL,
        provider text NOT NULL, model text NOT NULL, agent text NOT NULL,
        input_units integer NOT NULL DEFAULT 0, output_units integer NOT NULL DEFAULT 0,
        estimated_cost numeric, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(project_id,id));
        GRANT SELECT,INSERT ON ai_provider_config,ai_usage_event TO bugnuke_runtime;
        ALTER TABLE ai_provider_config ENABLE ROW LEVEL SECURITY; ALTER TABLE ai_provider_config FORCE ROW LEVEL SECURITY;
        ALTER TABLE ai_usage_event ENABLE ROW LEVEL SECURITY; ALTER TABLE ai_usage_event FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON ai_provider_config USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid) WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);
        CREATE POLICY project_scope ON ai_usage_event USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid) WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);""")

def downgrade():
    op.drop_table("ai_usage_event")
    op.drop_table("ai_provider_config")
