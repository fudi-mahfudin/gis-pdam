"""[ops] Backup retention keeps 7 daily / 4 weekly / 12 monthly dumps (US-31)."""

from datetime import date, datetime, time, timedelta
from pathlib import Path

from pdam_ops.retention import dump_name, prune

NIGHTLY = time(1, 0)


def simulate_nights(directory: Path, first: date, last: date) -> None:
    """Every night: write a dump (and its roles file), then prune, as the backup service does."""
    night = first
    while night <= last:
        stem = dump_name(datetime.combine(night, NIGHTLY))
        (directory / f"{stem}.dump").write_bytes(b"dump")
        (directory / f"{stem}.roles.sql").write_text("-- roles")
        prune(directory)
        night += timedelta(days=1)


def kept_dates(directory: Path) -> list[str]:
    return sorted(path.name[5:15] for path in directory.glob("*.dump"))


def test_a_year_of_nightly_dumps_keeps_7_daily_4_weekly_12_monthly(tmp_path: Path) -> None:
    simulate_nights(tmp_path, date(2026, 1, 1), date(2026, 12, 31))

    daily = [f"2026-12-{day}" for day in range(25, 32)]
    # Newest dump of each ISO week: W53 (Thu 31), W52 (Sun 27), W51 (Sun 20), W50 (Sun 13).
    weekly = ["2026-12-13", "2026-12-20", "2026-12-27", "2026-12-31"]
    # Newest dump of each month: the month's last night (December's is the 31st).
    monthly = [
        "2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31", "2026-06-30",
        "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31",
    ]  # fmt: skip
    assert kept_dates(tmp_path) == sorted({*daily, *weekly, *monthly})


def test_roles_files_go_with_their_dump(tmp_path: Path) -> None:
    simulate_nights(tmp_path, date(2026, 1, 1), date(2026, 3, 31))

    dumps = {path.name.removesuffix(".dump") for path in tmp_path.glob("*.dump")}
    roles = {path.name.removesuffix(".roles.sql") for path in tmp_path.glob("*.roles.sql")}
    assert roles == dumps


def test_other_files_in_the_backup_directory_are_left_alone(tmp_path: Path) -> None:
    (tmp_path / "before-upgrade.dump").write_bytes(b"manual")
    (tmp_path / "pdam-2026-01-01-010000.dump.partial").write_bytes(b"interrupted")
    simulate_nights(tmp_path, date(2026, 1, 1), date(2026, 2, 28))

    assert (tmp_path / "before-upgrade.dump").exists()
    assert (tmp_path / "pdam-2026-01-01-010000.dump.partial").exists()


def test_a_short_history_keeps_everything(tmp_path: Path) -> None:
    simulate_nights(tmp_path, date(2026, 6, 1), date(2026, 6, 5))

    assert len(kept_dates(tmp_path)) == 5
