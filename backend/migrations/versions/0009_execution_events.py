"""Ordered, immutable fixture events."""

from alembic import op

revision = "0009_execution_events"
down_revision = "0008_execution_leases"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE execution_event (
    project_id uuid NOT NULL,job_id uuid NOT NULL,event_id uuid NOT NULL,sequence integer NOT NULL CHECK(sequence>0),kind text NOT NULL,
    PRIMARY KEY(project_id,job_id,sequence),UNIQUE(project_id,event_id),
    FOREIGN KEY(project_id,job_id) REFERENCES execution_job(project_id,id));
    GRANT SELECT,INSERT ON execution_event TO bugnuke_runtime;
    ALTER TABLE execution_event ENABLE ROW LEVEL SECURITY;
    ALTER TABLE execution_event FORCE ROW LEVEL SECURITY;
    CREATE POLICY project_scope ON execution_event USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
    WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);""")


def downgrade():
    op.drop_table("execution_event")
