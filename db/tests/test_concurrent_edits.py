"""Two editors at once (schema.md rule 11, code review S2): overlapping writes queue on the graph
lock and end in a rule code, never in a deadlock.

These tests commit, so they use connections of their own and remove what they wrote.
"""

import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass

import psycopg
import pytest
from psycopg.types.json import Jsonb

from .network import add_node, add_pipe, raises_rule, scalar


@dataclass
class Twin:
    """J1 -P1- J2 -P2- J5 and, apart, J3 -P3- J4: committed, so both editors see them."""

    j1: int
    j2: int
    j3: int
    j4: int
    j5: int
    p1: int
    p2: int
    p3: int


@pytest.fixture
def twin(database_url: str) -> Iterator[Twin]:
    with psycopg.connect(database_url) as conn:
        j1, j2, j5 = (add_node(conn, "Junction", x, 0) for x in (0, 100, 200))
        j3, j4 = (add_node(conn, "Junction", x, 500) for x in (0, 100))
        p1 = add_pipe(conn, j1, j2, (0, 0), (100, 0))
        p2 = add_pipe(conn, j2, j5, (100, 0), (200, 0))
        p3 = add_pipe(conn, j3, j4, (0, 500), (100, 500))
        conn.commit()
        yield Twin(j1, j2, j3, j4, j5, p1, p2, p3)
        conn.rollback()
        pipes, nodes = [p1, p2, p3], [j1, j2, j3, j4, j5]
        conn.execute("DELETE FROM network.pipes WHERE id = ANY(%s)", (pipes,))
        conn.execute("DELETE FROM network.nodes WHERE id = ANY(%s)", (nodes,))
        # The Edit History of these features, this clean-up's included.
        txids = [
            txid
            for (txid,) in conn.execute(
                "SELECT DISTINCT txid FROM network.audit_log"
                " WHERE (table_name = 'pipes' AND feature_id = ANY(%s))"
                " OR (table_name = 'nodes' AND feature_id = ANY(%s))",
                (pipes, nodes),
            )
        ]
        conn.execute("DELETE FROM network.audit_log WHERE txid = ANY(%s)", (txids,))
        conn.execute("DELETE FROM network.audit_tx WHERE txid = ANY(%s)", (txids,))
        conn.commit()


def wait_until_blocked(watcher: psycopg.Connection, pid: int) -> None:
    """Return once backend `pid` waits on a lock (fail after 10 s)."""
    for _ in range(200):
        waiting = scalar(
            watcher, "SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid = %s", (pid,)
        )
        if waiting:
            return
        time.sleep(0.05)
    pytest.fail(f"backend {pid} never waited on a lock")


def save_after_another_edit(b: psycopg.Connection, twin: Twin, outcome: list[object]) -> None:
    """Editor B: delete the unrelated P3, then save J2 with the version seen before A's save."""
    try:
        b.execute("SELECT network.delete_pipe(%s, 1)", (twin.p3,))
        with raises_rule("STALE_VERSION"):
            b.execute(
                "SELECT network.update_node(%s, 1, %s, NULL)", (twin.j2, Jsonb({"notes": "b"}))
            )
        outcome.append("stale")
    except BaseException as error:
        outcome.append(error)
    finally:
        b.rollback()


def test_overlapping_edits_queue_and_the_later_one_is_stale(database_url: str, twin: Twin) -> None:
    # A saves J2, then deletes P1 (two calls in one transaction, as move-to-nearest does) while
    # B runs save_after_another_edit. Taking row locks before the graph lock, A held J2 and B
    # the graph lock: a deadlock (40P01). Now B queues behind A and meets rule 11.
    with (
        psycopg.connect(database_url) as a,
        psycopg.connect(database_url) as b,
        psycopg.connect(database_url, autocommit=True) as watcher,
    ):
        a.execute("SELECT network.update_node(%s, 1, %s, NULL)", (twin.j2, Jsonb({"notes": "a"})))
        outcome: list[object] = []
        thread = threading.Thread(target=save_after_another_edit, args=(b, twin, outcome))
        thread.start()
        wait_until_blocked(watcher, b.info.backend_pid)

        a.execute("SELECT network.delete_pipe(%s, 1)", (twin.p1,))
        a.commit()
        thread.join(timeout=30)

        assert outcome == ["stale"]
        assert scalar(watcher, "SELECT notes FROM network.nodes WHERE id = %s", (twin.j2,)) == "a"
