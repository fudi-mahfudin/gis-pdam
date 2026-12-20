"""The one way api/ writes the `network` schema (CODING_STANDARDS.md § api/ is thin)."""

from collections.abc import Iterator
from contextlib import contextmanager

from django.db import Error, connection, transaction
from django.db.backends.utils import CursorWrapper

from network.rules import rejection


@contextmanager
def network_write(username: str, operation: str) -> Iterator[CursorWrapper]:
    """A cursor in one transaction that names its actor and operation for the Edit History.

    `app.user` and `app.operation` are set transaction-locally (schema.md § Audit), so they
    never leak to the next request on a kept connection. A rule code `db/` raises leaves as
    `Rejected` once the transaction has rolled back.
    """
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.user', %s, true), set_config('app.operation', %s, true)",
                [username, operation],
            )
            yield cursor
    except Error as error:
        rejected = rejection(error)
        if rejected is None:
            raise
        raise rejected from error
