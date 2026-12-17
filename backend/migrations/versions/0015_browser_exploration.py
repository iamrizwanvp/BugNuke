"""Short-lived, project-scoped browser authoring sessions."""

from alembic import op

revision = "0015_browser_exploration"
down_revision = "0014_environment_profile"


def upgrade():
    op.execute("""
        CREATE TABLE browser_exploration (
            id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES project(id),
            user_id uuid NOT NULL, runner_id uuid NOT NULL,
            expires_at timestamptz NOT NULL, state text NOT NULL, data jsonb NOT NULL
        );
        CREATE INDEX exploration_expiry ON browser_exploration(project_id, expires_at);
        CREATE UNIQUE INDEX one_exploration ON browser_exploration(project_id, runner_id)
            WHERE state IN ('queued','running');
        GRANT SELECT, INSERT, UPDATE, DELETE ON browser_exploration TO bugnuke_runtime;
        ALTER TABLE browser_exploration ENABLE ROW LEVEL SECURITY;
        ALTER TABLE browser_exploration FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON browser_exploration
            USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);
    """)


def downgrade():
    op.drop_table("browser_exploration")
