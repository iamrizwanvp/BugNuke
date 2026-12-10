"""Periodically fence expired execution leases without replaying work."""

import argparse
import logging
import time

from sqlalchemy import text

from .db import engine
from .identity import set_scope


log = logging.getLogger(__name__)


def sweep_once():
    """Sweep every project under its own database scope; return fenced count."""
    with engine.begin() as conn:
        projects = conn.execute(text("SELECT id FROM project ORDER BY id")).scalars().all()

    timed_out = 0
    for project_id in projects:
        with engine.begin() as conn:
            set_scope(conn, project_id)
            rows = conn.execute(
                text(
                    """UPDATE execution_job SET state='timed_out'
                    WHERE state='running'
                      AND (lease_expires_at <= now() OR deadline <= now())
                    RETURNING id"""
                )
            ).all()
            timed_out += len(rows)
    return timed_out


def main():
    parser = argparse.ArgumentParser(description="Fence expired BugNuke execution leases.")
    parser.add_argument("--once", action="store_true", help="Run one recovery sweep and exit.")
    parser.add_argument("--interval", type=int, default=10, help="Seconds between sweeps.")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be at least one second")
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            log.info("Fenced %s expired execution leases", sweep_once())
        except Exception:
            log.exception("Execution reconciliation failed; will retry")
            if args.once:
                raise
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
