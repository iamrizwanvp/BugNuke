"""Project-scoped one-time runner enrollment and revocable credentials."""

from alembic import op

revision = "0006_runner_pairing"
down_revision = "0005_retests_defects"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE runner_pairing (
        project_id uuid NOT NULL REFERENCES project(id), token_hash text NOT NULL,
        expires_at timestamptz NOT NULL, used_at timestamptz, revoked_at timestamptz,
        created_by uuid NOT NULL REFERENCES app_user(id), PRIMARY KEY(project_id,token_hash));
        CREATE TABLE runner (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL,
        name text NOT NULL, instance_id uuid NOT NULL, credential_hash text NOT NULL,
        credential_expires_at timestamptz NOT NULL, revoked_at timestamptz,
        paired_at timestamptz NOT NULL DEFAULT now(), last_seen timestamptz,
        protocol integer NOT NULL, platform text NOT NULL,
        capabilities jsonb NOT NULL DEFAULT '[]'::jsonb,
        PRIMARY KEY(project_id,id), UNIQUE(project_id,instance_id));
        GRANT SELECT,INSERT,UPDATE ON runner_pairing,runner TO bugnuke_runtime;""")
    for table in ("runner_pairing", "runner"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY project_scope ON {table} USING (
            project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)"""
        )


def downgrade():
    op.drop_table("runner")
    op.drop_table("runner_pairing")
