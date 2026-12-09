"""Durable, project-scoped synthetic execution requests."""

from alembic import op

revision = "0007_execution_jobs"
down_revision = "0006_runner_pairing"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """CREATE TABLE execution_job (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL,
        manifest jsonb NOT NULL, state text NOT NULL DEFAULT 'queued',
        created_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id,id), CHECK(state IN ('queued','cancelled')));
        GRANT SELECT,INSERT,UPDATE ON execution_job TO bugnuke_runtime;
        ALTER TABLE execution_job ENABLE ROW LEVEL SECURITY;
        ALTER TABLE execution_job FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON execution_job USING (
          project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
        WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);"""
    )


def downgrade():
    op.drop_table("execution_job")
