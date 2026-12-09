"""Version the business catalogue and test-suite inputs inside each project."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_catalog"
down_revision = "0002_identity_projects"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "catalog_revision",
        sa.Column(
            "project_id", sa.Uuid(), sa.ForeignKey("project.id"), primary_key=True
        ),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("definition", JSONB(), nullable=False),
        sa.Column(
            "saved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.execute("GRANT SELECT,INSERT ON catalog_revision TO bugnuke_runtime")
    op.execute("ALTER TABLE catalog_revision ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE catalog_revision FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY project_scope ON catalog_revision USING(
        project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
        WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)"""
    )


def downgrade():
    op.drop_table("catalog_revision")
