"""Keep application metadata and test accounts on each environment revision."""
from alembic import op

revision = "0014_environment_profile"
down_revision = "0013_ai_agent_policies"


def upgrade():
    op.execute("ALTER TABLE project_environment ADD COLUMN profile jsonb NOT NULL DEFAULT '{}'::jsonb")


def downgrade():
    op.drop_column("project_environment", "profile")
