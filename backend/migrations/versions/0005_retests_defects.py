"""Retain step outcomes, linked retests, defect decisions and result evidence."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_retests_defects"
down_revision = "0004_memory"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("manual_result", sa.Column("checks", JSONB(), nullable=True))
    op.add_column(
        "manual_result",
        sa.Column(
            "context", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
    )
    op.execute("""CREATE TABLE retest_preview (
        token_hash text PRIMARY KEY, project_id uuid NOT NULL REFERENCES project(id),
        user_id uuid NOT NULL REFERENCES app_user(id), manifest jsonb NOT NULL,
        expires_at timestamptz NOT NULL, committed_run uuid);
        CREATE TABLE defect_revision (
        project_id uuid NOT NULL REFERENCES project(id), id uuid NOT NULL, revision integer NOT NULL,
        definition jsonb NOT NULL, saved_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id,id,revision));
        CREATE TABLE result_evidence (
        project_id uuid NOT NULL, run_id uuid NOT NULL, id uuid NOT NULL,
        digest text NOT NULL, mime text NOT NULL, size integer NOT NULL,
        PRIMARY KEY(project_id,id),
        FOREIGN KEY(project_id,run_id) REFERENCES manual_result(project_id,id));
        GRANT SELECT,INSERT,UPDATE ON retest_preview TO bugnuke_runtime;
        GRANT SELECT,INSERT ON defect_revision,result_evidence TO bugnuke_runtime;""")
    for table in ("retest_preview", "defect_revision", "result_evidence"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""CREATE POLICY project_scope ON {table} USING(
            project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
            WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)"""
        )


def downgrade():
    for table in ("result_evidence", "defect_revision", "retest_preview"):
        op.drop_table(table)
    op.drop_column("manual_result", "context")
    op.drop_column("manual_result", "checks")
