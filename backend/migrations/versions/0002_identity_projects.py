"""Add project scope, users, revocable sessions, audit and database isolation."""

from alembic import op
import sqlalchemy as sa
from uuid import UUID

revision = "0002_identity_projects"
down_revision = "0001_case_history"
branch_labels = None
depends_on = None

LEGACY_ORG = "00000000-0000-0000-0000-000000000001"
LEGACY_PROJECT = "00000000-0000-0000-0000-000000000002"


def upgrade():
    op.execute("""
    CREATE TABLE organization (id uuid PRIMARY KEY, name text NOT NULL);
    CREATE TABLE project (id uuid PRIMARY KEY, organization_id uuid NOT NULL REFERENCES organization(id), name text NOT NULL);
    CREATE TABLE app_user (id uuid PRIMARY KEY, email text NOT NULL UNIQUE, name text NOT NULL, password_hash text NOT NULL);
    CREATE TABLE org_member (organization_id uuid REFERENCES organization(id), user_id uuid REFERENCES app_user(id), PRIMARY KEY(organization_id,user_id));
    CREATE TABLE project_member (project_id uuid REFERENCES project(id), user_id uuid REFERENCES app_user(id),
        role text NOT NULL CHECK(role IN ('maintainer','reviewer','author','viewer')), PRIMARY KEY(project_id,user_id));
    CREATE TABLE app_session (token_hash text PRIMARY KEY, user_id uuid NOT NULL REFERENCES app_user(id), csrf text NOT NULL,
        expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
    CREATE TABLE auth_attempt (key text PRIMARY KEY, attempts integer NOT NULL, window_start timestamptz NOT NULL DEFAULT now());
    CREATE TABLE audit_event (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, user_id uuid REFERENCES app_user(id),
        project_id uuid REFERENCES project(id), action text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
    """)
    op.execute(
        sa.text(
            "INSERT INTO organization VALUES (:org, 'Local organization')"
        ).bindparams(org=UUID(LEGACY_ORG))
    )
    op.execute(
        sa.text(
            "INSERT INTO project VALUES (:project,:org,'ERP workspace')"
        ).bindparams(project=UUID(LEGACY_PROJECT), org=UUID(LEGACY_ORG))
    )
    op.execute("""CREATE TABLE project_environment (
        project_id uuid NOT NULL REFERENCES project(id), name text NOT NULL,
        revision integer NOT NULL, base_url text NOT NULL, secret bytea,
        PRIMARY KEY(project_id,name,revision))""")
    for table in ("case_revision", "manual_result"):
        op.add_column(
            table,
            sa.Column(
                "project_id",
                sa.Uuid(),
                nullable=False,
                server_default=sa.text("'" + LEGACY_PROJECT + "'::uuid"),
            ),
        )
        op.create_foreign_key(
            table + "_project_fk", table, "project", ["project_id"], ["id"]
        )
        op.alter_column(table, "project_id", server_default=None)
        op.create_index(table + "_project_idx", table, ["project_id"])
    op.drop_constraint(
        "manual_result_case_id_revision_fkey", "manual_result", type_="foreignkey"
    )
    op.drop_constraint("case_revision_pkey", "case_revision", type_="primary")
    op.create_primary_key(
        "case_revision_pkey", "case_revision", ["project_id", "case_id", "revision"]
    )
    op.drop_constraint("manual_result_pkey", "manual_result", type_="primary")
    op.create_primary_key("manual_result_pkey", "manual_result", ["project_id", "id"])
    op.create_foreign_key(
        "result_project_case_fk",
        "manual_result",
        "case_revision",
        ["project_id", "case_id", "revision"],
        ["project_id", "case_id", "revision"],
    )
    op.execute("""
    DO $role$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='bugnuke_runtime') THEN
        CREATE ROLE bugnuke_runtime NOLOGIN NOSUPERUSER NOBYPASSRLS;
      END IF;
    END $role$;
    GRANT bugnuke_runtime TO CURRENT_USER;
    GRANT USAGE ON SCHEMA public TO bugnuke_runtime;
    GRANT SELECT ON alembic_version TO bugnuke_runtime;
    GRANT SELECT, INSERT, UPDATE, DELETE ON organization, project, app_user, org_member, project_member,
      app_session, auth_attempt TO bugnuke_runtime;
    GRANT SELECT, INSERT ON audit_event, case_revision, manual_result, project_environment TO bugnuke_runtime;
    GRANT USAGE ON SEQUENCE audit_event_id_seq TO bugnuke_runtime;
    """)
    for table in (
        "case_revision",
        "manual_result",
        "audit_event",
        "project_environment",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY project_scope ON {table} USING (
            project_id = nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK (project_id = nullif(current_setting('bugnuke.project',true),'')::uuid)"""
        )


def downgrade():
    # A scoped installation cannot safely collapse back into a shared workspace.
    raise RuntimeError(
        "Identity migration requires a pre-upgrade backup to restore the single-project version."
    )
