"""Overpass mirrors: one query, asked of each mirror in turn (`just fetch-osm`, fetch.py)."""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

# maps.mail.ru worked on 2026-12-20; the others are fallbacks (Overpass mirrors are flaky).
MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
USER_AGENT = "pdam-generator/0.1 (synthetic dataset build)"

# HTTP statuses (and pages that are not JSON) of a mirror at capacity: worth waiting for,
# where an out-of-memory remark or a timeout is worth splitting the box for.
_BUSY = {429, 502, 503, 504}
BUSY_ROUNDS = 3
BUSY_WAIT_S = 60


def _ask(mirror: str, body: bytes) -> tuple[dict[str, Any] | None, bool]:
    """One mirror's answer, or None and whether the mirror was only busy."""
    # overpass-api.de refuses the default Python-urllib User-Agent with 406.
    request = urllib.request.Request(mirror, data=body, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            result: dict[str, Any] = json.load(response)
    except urllib.error.HTTPError as error:
        print(f"{mirror}: {error}", file=sys.stderr)
        return None, error.code in _BUSY
    except ValueError as error:  # an HTML "at capacity" page
        print(f"{mirror}: {error}", file=sys.stderr)
        return None, True
    except OSError as error:
        print(f"{mirror}: {error}", file=sys.stderr)
        return None, False
    if "remark" in result:  # a runtime error (out of memory) comes as a remark
        print(f"{mirror}: {result['remark']}", file=sys.stderr)
        return None, False
    return result, False


def post(text: str) -> dict[str, Any]:
    """The answer to Overpass query `text` from the first mirror that gives one; a round in
    which every mirror was only busy is retried after a wait. Raises SystemExit."""
    body = urllib.parse.urlencode({"data": text}).encode()
    for round_ in range(BUSY_ROUNDS):
        busy = True
        for mirror in list(MIRRORS):
            result, was_busy = _ask(mirror, body)
            if result is not None:
                # The mirror that answered is asked first for the rest of the run: a busy
                # mirror can take minutes to time out on every one of the city's queries.
                MIRRORS.insert(0, MIRRORS.pop(MIRRORS.index(mirror)))
                return result
            busy = busy and was_busy
        if not busy or round_ == BUSY_ROUNDS - 1:
            break
        print(f"every mirror is busy: waiting {BUSY_WAIT_S * (round_ + 1)} s", file=sys.stderr)
        time.sleep(BUSY_WAIT_S * (round_ + 1))
    raise SystemExit("every Overpass mirror failed")
