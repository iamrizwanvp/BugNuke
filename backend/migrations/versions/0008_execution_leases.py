"""Single-attempt fixture leases with immutable terminal payloads."""

from alembic import op

revision = "0008_execution_leases"
down_revision = "0007_execution_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """ALTER TABLE execution_job DROP CONSTRAINT execution_job_state_check;
    ALTER TABLE execution_job ADD CONSTRAINT execution_job_state_check CHECK(state IN ('queued','running','passed','failed','cancelled','timed_out'));
    ALTER TABLE execution_job ADD COLUMN claim_id uuid;
    ALTER TABLE execution_job ADD COLUMN lease_hash text;
    ALTER TABLE execution_job ADD COLUMN lease_expires_at timestamptz;
    ALTER TABLE execution_job ADD COLUMN deadline timestamptz;
    ALTER TABLE execution_job ADD COLUMN terminal jsonb;
    CREATE UNIQUE INDEX runner_claim_identity ON execution_job(project_id,(manifest->'request'->>'runner_id'),claim_id) WHERE claim_id IS NOT NULL;"""
    )


def downgrade():
    raise RuntimeError(
        "Restore the pre-lease backup to downgrade retained execution history."
    )
