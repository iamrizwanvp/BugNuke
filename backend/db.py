import os
from sqlalchemy import create_engine, event


def database_url():
    return os.environ.get(
        "BUGNUKE_DATABASE_URL", "postgresql+psycopg://localhost/bugnuke"
    )


engine = create_engine(
    database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 5}
)


@event.listens_for(engine, "begin")
def runtime_role(connection):
    connection.exec_driver_sql("SET LOCAL ROLE bugnuke_runtime")
