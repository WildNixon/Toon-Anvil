"""What the server sends of a shop, for the G1 collector.

tools/g1_collect.mjs hands this a list of opened shops as JSON on standard
input, and reads back, for each, the keys of the rows three readers are sent:
a player the shop is no friend of (regard 0), a player it is a friend of
(regard 2), and the DM. It calls table.redact_shop, the server's own function,
and holds no rule of its own. When that function throws for a shop, the answer is
null for the reader it threw for, with the words in `error`. Nothing is written anywhere but standard output.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import table   # noqa: E402

PLAYER = {"id": "p-g1", "role": "player", "characterIds": ["g1-hero"]}
DM = {"id": "p-dm", "role": "dm"}


def keys(shop: dict, reader: dict) -> list:
    return [row.get("key") for row in table.redact_shop(shop, reader).get("stock", [])]


def main() -> int:
    shops = json.load(sys.stdin)
    out = []
    for shop in shops:
        sent = {}
        for who, standing, reader in (("stranger", 0, PLAYER), ("friend", 2, PLAYER), ("dm", 0, DM)):
            try:
                sent[who] = keys({**shop, "standing": standing}, reader)
            except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
                sent[who] = None
                sent["error"] = f"redact_shop() threw: {type(err).__name__}: {err}"
        out.append(sent)
    json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
