"""`just db-user add <username> editor|viewer` / `drop <username>` (US-32, schema.md § DB roles).

A DB login for QGIS/DBeaver is a LOGIN role in network_editor or network_viewer. Its name
equals the person's Django username, so History shows the same actor whichever client made
the edit; `add` therefore refuses a name with no Django user. The password is random and
printed once.
"""

import re
import secrets

from pdam_ops.pg import OpsError, psql

# Django's username characters, within PostgreSQL's 63-byte identifier limit.
USERNAME = re.compile(r"^[\w.@+-]{1,63}$", re.ASCII)
GROUPS = {"editor": "network_editor", "viewer": "network_viewer"}

ADD_CHECKS = """
SELECT
    EXISTS (SELECT 1 FROM public.auth_user WHERE username = :'name'),
    to_regrole(:'grp') IS NOT NULL,
    EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'name');
"""

IS_DB_LOGIN = """
SELECT count(*)
FROM pg_auth_members AS m
JOIN pg_roles AS member ON member.oid = m.member
JOIN pg_roles AS grp ON grp.oid = m.roleid
WHERE member.rolname = :'name' AND member.rolcanlogin
  AND grp.rolname IN ('network_editor', 'network_viewer');
"""


def check_username(name: str) -> None:
    if not USERNAME.match(name):
        raise OpsError(f"{name!r} is not a valid username")


def add(name: str, kind: str) -> str:
    """Create the login `name` in the role group for `kind`; return its new password."""
    check_username(name)
    group = GROUPS[kind]
    django_user, group_exists, taken = psql(ADD_CHECKS, {"name": name, "grp": group}).split("|")
    if django_user != "t":
        raise OpsError(f"no Django user {name!r}: create the user in /admin/ first")
    if group_exists != "t":
        raise OpsError(f"role {group} does not exist: apply the db/ migrations first")
    if taken == "t":
        raise OpsError(f"a database role {name!r} already exists")
    password = secrets.token_urlsafe(24)
    psql(
        """CREATE ROLE :"name" LOGIN PASSWORD :'password' IN ROLE :"grp";""",
        {"name": name, "password": password, "grp": group},
    )
    return password


def drop(name: str) -> None:
    """Drop the login `name`, ending its open sessions. Refuses any role it did not create."""
    check_username(name)
    if psql(IS_DB_LOGIN, {"name": name}) == "0":
        raise OpsError(f"{name!r} is not a DB login made by `just db-user`")
    psql(
        """SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE usename = :'name';
        DROP ROLE :"name";""",
        {"name": name},
    )
