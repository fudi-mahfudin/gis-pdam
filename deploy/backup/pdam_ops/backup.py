"""The nightly backup (US-31): pg_dump -Fc plus the cluster roles, then retention and purge.

A dump is written as `.partial` and renamed when complete, so an interrupted run never
looks like a backup and retention never counts it.
"""

import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

from pdam_ops.pg import OpsError, default_database, psql, run
from pdam_ops.retention import dump_name, managed_dumps, prune

log = logging.getLogger("pdam_ops.backup")

# export_log is kept 2 years (docs/spec/prd.md § Retention). The table arrives with Export
# (S16); until then the purge has nothing to do.
PURGE_EXPORT_LOG = """
DO $$
BEGIN
    IF to_regclass('network.export_log') IS NOT NULL THEN
        DELETE FROM network.export_log WHERE at < now() - interval '2 years';
    END IF;
END
$$;
"""


def take_backup(directory: Path) -> Path:
    """Dump the database and the roles into `directory`; return the `.dump` path."""
    stem = dump_name(datetime.now())
    dump = directory / f"{stem}.dump"
    roles = directory / f"{stem}.roles.sql"
    for final, args in (
        (roles, ["pg_dumpall", "--roles-only"]),
        (dump, ["pg_dump", "--format=custom", "--dbname", default_database()]),
    ):
        partial = final.with_name(final.name + ".partial")
        run([*args, "--file", str(partial)])
        partial.rename(final)
    return dump


def nightly(directory: Path) -> Path:
    """One nightly run: backup, retention, export_log purge."""
    dump = take_backup(directory)
    log.info("backup written: %s (%d bytes)", dump.name, dump.stat().st_size)
    for stem in prune(directory):
        log.info("retention removed %s", stem)
    psql(PURGE_EXPORT_LOG)
    return dump


def newest_age(directory: Path, now: datetime) -> timedelta | None:
    dumps = managed_dumps(directory)
    return now - max(dumps) if dumps else None


def seconds_until(at: str, now: datetime) -> float:
    """Seconds from `now` to the next local `HH:MM`."""
    hour, minute = (int(part) for part in at.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def daemon(directory: Path, at: str) -> None:
    """Run forever: back up now if the newest dump is over a day old, then every night at `at`."""
    age = newest_age(directory, datetime.now())
    if age is None or age > timedelta(days=1):
        nightly(directory)
    while True:
        time.sleep(seconds_until(at, datetime.now()))
        try:
            nightly(directory)
        except OpsError:
            log.exception("nightly backup failed; retrying tomorrow")


def check_health(directory: Path) -> None:
    """Healthy while the newest dump is under 26 hours old (one missed night is a failure)."""
    age = newest_age(directory, datetime.now())
    if age is None or age > timedelta(hours=26):
        raise OpsError(f"no backup in the last 26 hours in {directory}")
