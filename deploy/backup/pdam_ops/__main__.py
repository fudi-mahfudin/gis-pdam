"""The ops tool of the `backup` service: `python3 -m pdam_ops <command>`.

Commands: daemon (the service itself), backup, health, restore, db-user. The justfile
recipes `backup`, `restore`, `upgrade` and `db-user` run it in a one-off container.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

from pdam_ops import backup, db_user, restore
from pdam_ops.pg import OpsError, default_database


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="pdam_ops")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("daemon", help="back up every night at BACKUP_TIME")
    commands.add_parser("backup", help="take one backup now, then apply retention")
    commands.add_parser("health", help="fail unless a backup is under 26 hours old")
    restore_cmd = commands.add_parser("restore", help="restore a dump into an empty database")
    restore_cmd.add_argument("dump", type=Path)
    restore_cmd.add_argument("database", nargs="?")
    user = commands.add_parser("db-user", help="DB logins for QGIS/DBeaver")
    user_commands = user.add_subparsers(dest="action", required=True)
    add = user_commands.add_parser("add")
    add.add_argument("username")
    add.add_argument("kind", choices=sorted(db_user.GROUPS))
    user_commands.add_parser("drop").add_argument("username")
    return root


def main(argv: list[str]) -> None:
    args = parser().parse_args(argv)
    directory = Path(os.environ.get("BACKUP_DIR", "/backups"))
    if args.command == "daemon":
        backup.daemon(directory, os.environ.get("BACKUP_TIME", "01:00"))
    elif args.command == "backup":
        sys.stdout.write(f"{backup.nightly(directory).name}\n")
    elif args.command == "health":
        backup.check_health(directory)
    elif args.command == "restore":
        database = args.database or default_database()
        restore.restore(args.dump, database)
        sys.stdout.write(f"restored {args.dump.name} into database {database}\n")
    elif args.action == "add":
        password = db_user.add(args.username, args.kind)
        sys.stdout.write(
            f"DB login {args.username} ({db_user.GROUPS[args.kind]}) created.\n"
            f"Password, shown only once: {password}\n"
        )
    else:
        db_user.drop(args.username)
        sys.stdout.write(f"DB login {args.username} dropped.\n")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        main(sys.argv[1:])
    except OpsError as error:
        sys.stderr.write(f"error: {error}\n")
        sys.exit(1)
