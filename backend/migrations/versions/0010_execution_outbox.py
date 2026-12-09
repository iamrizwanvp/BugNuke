"""Durable execution wakeups for broker recovery."""

from alembic import op

revision = "0010_execution_outbox"
down_revision = "0009_execution_events"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE execution_outbox (
        project_id uuid NOT NULL REFERENCES project(id),
        id uuid NOT NULL,
        job_id uuid NOT NULL,
        kind text NOT NULL CHECK(kind IN ('job_queued','job_cancelled')),
        payload jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        delivered_at timestamptz,
        PRIMARY KEY(project_id,id),
        UNIQUE(project_id,job_id,kind),
        FOREIGN KEY(project_id,job_id) REFERENCES execution_job(project_id,id));
        GRANT SELECT,INSERT,UPDATE ON execution_outbox TO bugnuke_runtime;
        ALTER TABLE execution_outbox ENABLE ROW LEVEL SECURITY;
        ALTER TABLE execution_outbox FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON execution_outbox USING(
          project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
        WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);""")


def downgrade():
    op.drop_table("execution_outbox")
