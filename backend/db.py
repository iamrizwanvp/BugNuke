import os

from sqlalchemy import create_engine


def database_url():
    return os.environ.get("BUGNUKE_DATABASE_URL", "postgresql+psycopg://localhost/bugnuke")


engine = create_engine(database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 5})
