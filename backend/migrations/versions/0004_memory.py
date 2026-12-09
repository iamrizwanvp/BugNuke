"""Preserve sourced memory proposals, reviews and run observations."""

import json
from uuid import UUID, uuid5
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_memory"
down_revision = "0003_catalog"
branch_labels = None
depends_on = None
namespace = UUID("a77d17a3-46c2-4f2d-b7cb-e7ccb48c5abb")


def upgrade():
    op.create_table(
        "memory_revision",
        sa.Column(
            "project_id", sa.Uuid(), sa.ForeignKey("project.id"), primary_key=True
        ),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("definition", JSONB(), nullable=False),
        sa.Column(
            "saved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # Backfill observations without promoting them to approved business rules.
    connection = op.get_bind()
    rows = connection.execute(sa.text("""SELECT m.*,c.definition FROM manual_result m
        JOIN case_revision c USING(project_id,case_id,revision)""")).yield_per(500)
    for row in rows:
        definition = {
            "category": "observation",
            "state": "observed",
            "title": row.definition["title"],
            "content": f'Build {row.build}: expected {row.definition["then"]}; observed {row.observed}. Outcome: {"passed" if row.passed else "failed"}.',
            "source": {"kind": "run", "id": str(row.id), "revision": row.revision},
        }
        connection.execute(
            sa.text("""INSERT INTO memory_revision(project_id,id,revision,definition)
            VALUES(:project,:id,1,CAST(:definition AS jsonb))"""),
            {
                "project": row.project_id,
                "id": uuid5(namespace, str(row.project_id) + ":" + str(row.id)),
                "definition": json.dumps(definition),
            },
        )
    op.execute("GRANT SELECT,INSERT ON memory_revision TO bugnuke_runtime")
    op.execute("ALTER TABLE memory_revision ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memory_revision FORCE ROW LEVEL SECURITY")
    op.execute(
        """CREATE POLICY project_scope ON memory_revision USING(
        project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)
        WITH CHECK(project_id=nullif(current_setting('bugnuke.project',true),'')::uuid)"""
    )


def downgrade():
    op.drop_table("memory_revision")
