"""Backup retention (US-31): 7 daily, 4 weekly and 12 monthly dumps.

Each rule keeps the newest dump of each of its most recent N periods (day, ISO week, month).
A dump that any rule keeps survives; the rest are deleted. Only `pdam-<timestamp>.dump`
files and their `.roles.sql` companions are managed: anything else in the backup directory
(a hand-made dump, an interrupted `.partial`) is left alone.
"""

import re
from collections.abc import Callable, Hashable, Iterable
from datetime import datetime
from pathlib import Path

PREFIX = "pdam-"
STAMP = "%Y-%m-%d-%H%M%S"
DUMP_PATTERN = re.compile(r"^pdam-(\d{4}-\d{2}-\d{2}-\d{6})\.dump$")
COMPANIONS = (".dump", ".roles.sql")

type Period = Callable[[datetime], Hashable]

RULES: tuple[tuple[Period, int], ...] = (
    (lambda at: at.date(), 7),
    (lambda at: at.isocalendar()[:2], 4),
    (lambda at: (at.year, at.month), 12),
)


def dump_name(at: datetime) -> str:
    """The file stem of the dump taken at `at` (add `.dump` / `.roles.sql`)."""
    return PREFIX + at.strftime(STAMP)


def to_keep(stamps: Iterable[datetime]) -> set[datetime]:
    """The dump times that the 7/4/12 rules keep."""
    newest_first = sorted(set(stamps), reverse=True)
    keep: set[datetime] = set()
    for period, count in RULES:
        seen: list[Hashable] = []
        for at in newest_first:
            if len(seen) == count:
                break
            if period(at) not in seen:
                seen.append(period(at))
                keep.add(at)
    return keep


def managed_dumps(directory: Path) -> dict[datetime, str]:
    """The managed dumps in `directory`: dump time → file stem."""
    dumps = {}
    for path in directory.iterdir():
        match = DUMP_PATTERN.match(path.name)
        if match:
            dumps[datetime.strptime(match.group(1), STAMP)] = path.name.removesuffix(".dump")
    return dumps


def prune(directory: Path) -> list[str]:
    """Delete the managed dumps the rules do not keep. Returns the deleted file stems."""
    dumps = managed_dumps(directory)
    keep = to_keep(dumps)
    deleted = []
    for at, stem in sorted(dumps.items()):
        if at not in keep:
            for suffix in COMPANIONS:
                (directory / f"{stem}{suffix}").unlink(missing_ok=True)
            deleted.append(stem)
    return deleted
