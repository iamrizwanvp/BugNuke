"""Track explicit retry lineage for execution jobs."""
from alembic import op

revision = "0011_execution_retry_generations"
down_revision = "0010_execution_outbox"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""ALTER TABLE execution_job ADD COLUMN generation integer NOT NULL DEFAULT 1 CHECK(generation>0);
        ALTER TABLE execution_job ADD COLUMN retry_of uuid;
        ALTER TABLE execution_job ADD CONSTRAINT execution_job_retry_fk FOREIGN KEY(project_id,retry_of) REFERENCES execution_job(project_id,id);
        CREATE UNIQUE INDEX execution_job_generation ON execution_job(project_id,retry_of,generation) WHERE retry_of IS NOT NULL;""")

def downgrade():
    op.execute("DROP INDEX execution_job_generation; ALTER TABLE execution_job DROP CONSTRAINT execution_job_retry_fk; ALTER TABLE execution_job DROP COLUMN retry_of; ALTER TABLE execution_job DROP COLUMN generation;")
