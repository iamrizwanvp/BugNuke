"""Private reusable instructions for the AI test composer."""

from alembic import op

revision = "0017_authoring_instructions"
down_revision = "0016_authoring_sessions"


def upgrade():
    op.execute("""
        CREATE TABLE authoring_instruction (
            id uuid PRIMARY KEY, project_id uuid NOT NULL REFERENCES project(id),
            user_id uuid NOT NULL, version integer NOT NULL, payload bytea NOT NULL
        );
        CREATE INDEX instruction_owner ON authoring_instruction(project_id, user_id);
        GRANT SELECT, INSERT, UPDATE, DELETE ON authoring_instruction TO bugnuke_runtime;
        ALTER TABLE authoring_instruction ENABLE ROW LEVEL SECURITY;
        ALTER TABLE authoring_instruction FORCE ROW LEVEL SECURITY;
        CREATE POLICY project_scope ON authoring_instruction
            USING(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid);
    """)


def downgrade():
    op.drop_table("authoring_instruction")
