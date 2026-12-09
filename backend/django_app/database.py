"""Database transaction and rate limiting helpers for Django requests."""

from contextlib import contextmanager

from django.db import connection, transaction

from backend.identity import digest


@contextmanager
def runtime_transaction(*, repeatable_read=False):
    with transaction.atomic():
        with connection.cursor() as cursor:
            if repeatable_read:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            cursor.execute("SET LOCAL ROLE bugnuke_runtime")
        yield


def allow_auth_attempt(request, email):
    # Keep the conditional upsert atomic across processes and commit blocked attempts.
    keys = ("peer:" + (request.client.host if request.client else "unknown"), "email:" + email)
    with runtime_transaction(), connection.cursor() as cursor:
        for key in keys:
            cursor.execute(
                """
                INSERT INTO auth_attempt(key, attempts) VALUES (%s, 1)
                ON CONFLICT(key) DO UPDATE SET
                    attempts = CASE
                        WHEN auth_attempt.window_start < now() - interval '15 minutes' THEN 1
                        ELSE auth_attempt.attempts + 1
                    END,
                    window_start = CASE
                        WHEN auth_attempt.window_start < now() - interval '15 minutes' THEN now()
                        ELSE auth_attempt.window_start
                    END
                RETURNING attempts
                """,
                [digest(key)],
            )
            if cursor.fetchone()[0] > 40:
                return False
    return True
