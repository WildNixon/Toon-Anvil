"""What the server lets a player write into a fight, and sends them of one, for the G3 collector.

tools/g3_collect.mjs hands this a JSON list on standard input, one object a
line of server.jsonl:

    {"about": "write", "as": "player", "exists": true}
    {"about": "read", "as": "player", "fight": <the DM's record>}
    {"about": "cast" or "answer", "as": "player", "event": <the Story's line>}
    {"about": "clean", "ask": <the ask, as JSON text>}

and reads back a list of {"answer": ...}, or {"error": <the words>} where a
function threw or is not there. `clean` answers with JSON text too, because a
number written 15.0 would be 15 by the time a browser's language had read it.

The questions go to the server's own code: its guard on a write (serve.py) and
may_write, redact_encounter, refuse_readers and plain_ask (tools/table.py). The
seats are three made up here: the DM, a player who holds `ann`, and another who
holds `bo`. "solo" is an app with no table open. No rule is held here, nothing
is written but standard output, and no folder of the table's is read or made.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent):
    sys.path.insert(0, str(folder))

import serve   # noqa: E402
import table   # noqa: E402

SEATS = {
    "dm": {"id": "p-dm", "role": "dm", "characterIds": []},
    "player": {"id": "p-one", "role": "player", "characterIds": ["ann"]},
    "other": {"id": "p-two", "role": "player", "characterIds": ["bo"]},
}


class Asked(serve.Handler):
    """The server's handler with nobody on the line: only its guard is asked."""

    def __init__(self, who: str):   # noqa: D107 - no socket, so no super().__init__()
        self.who = who
        self.client_address = ("127.0.0.1", 0)

    def _table(self):
        return table

    def _token(self):
        return self.who


def sit(who: str) -> dict | None:
    """Open a table with these seats, or none at all for "solo". The profile of who asks."""
    seats = {**table._blank(), "open": who != "solo", "profiles": {p["id"]: p for p in SEATS.values()},
             "tokens": {name: {"profileId": p["id"]} for name, p in SEATS.items()}}
    table.read = lambda: seats
    return table.whoami(who)


def write(q: dict):
    sit(q["as"])
    incoming = {"id": "enc-g3", "combatants": []} if q["exists"] else None
    return bool(Asked(q["as"])._guard_write("encounters", "enc-g3", incoming)[0])


def read(q: dict):
    return table.redact_encounter(q["fight"], sit(q["as"]))


def line(q: dict):
    return table.refuse_readers([q["event"]], sit(q["as"])) is None


def clean(q: dict):
    sit("player")
    ev = table.plain_ask({"type": "spell_cast", "characterId": "ann", "payload": {"spell": "Fireball", "level": 3, "ask": json.loads(q["ask"])}})
    return json.dumps(ev["payload"].get("ask"))


DO = {"write": write, "read": read, "cast": line, "answer": line, "clean": clean}


def main() -> int:
    out = []
    # The server's code looks for heroes on disk. It finds an empty folder that is gone afterwards.
    with tempfile.TemporaryDirectory(prefix="g3-collect-") as empty:
        for mod in (serve, table):
            for name in ("DATA", "ROOT", "TABLE", "EVENT_LOG"):
                if hasattr(mod, name):
                    setattr(mod, name, Path(empty))
        for q in json.load(sys.stdin):
            try:
                out.append({"answer": DO[q["about"]](q)})
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                out.append({"error": f"{q.get('about')} threw: {type(err).__name__}: {err}"})
    json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
