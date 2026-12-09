from alembic import context
from sqlalchemy import create_engine
from backend.db import database_url

# Migrations use the deployment owner; the application drops to bugnuke_runtime.
with create_engine(database_url()).begin() as connection:
    context.configure(connection=connection)
    context.run_migrations()
