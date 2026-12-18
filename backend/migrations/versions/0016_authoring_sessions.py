"""Private, encrypted AI authoring history, separate from browser sessions."""

from alembic import op

revision = "0016_authoring_sessions"
down_revision = "0015_browser_exploration"


def upgrade():
    op.execute("""
        CREATE TABLE authoring_session (
            id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES project(id),
            user_id uuid NOT NULL, updated_at timestamptz NOT NULL,
            version integer NOT NULL, summary bytea NOT NULL, payload bytea NOT NULL
        );
        CREATE INDEX authoring_history ON authoring_session(project_id, user_id, updated_at DESC);
        GRANT SELECT, INSERT, UPDATE, DELETE ON authoring_session TO bugnuke_runtime;
        ALTER TABLE authoring_session ENABLE ROW LEVEL SECURITY;
        ALTER TABLE authoring_session FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON authoring_session
            USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);
    """)


def downgrade():
    op.drop_table("authoring_session")
