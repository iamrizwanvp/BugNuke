"""Persist separate BUGNUKE and ARTEMIS AI policy revisions."""
from alembic import op

revision = "0013_ai_agent_policies"
down_revision = "0012_ai_provider_configuration"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""CREATE TABLE ai_agent_policy (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL,
        revision integer NOT NULL, agent text NOT NULL, provider_config_id uuid NOT NULL,
        fallback_config_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
        allowed_tools jsonb NOT NULL DEFAULT '[]'::jsonb,
        monthly_budget_units integer NOT NULL DEFAULT 0 CHECK(monthly_budget_units >= 0),
        data_sharing text NOT NULL DEFAULT 'project_scoped',
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id,id,revision),
        UNIQUE(project_id,agent,revision));
        GRANT SELECT,INSERT ON ai_agent_policy TO bugnuke_runtime;
        ALTER TABLE ai_agent_policy ENABLE ROW LEVEL SECURITY; ALTER TABLE ai_agent_policy FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON ai_agent_policy USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid) WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);""")

def downgrade():
    op.drop_table("ai_agent_policy")
