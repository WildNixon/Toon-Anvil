"""What the server sends of a shop and of a campaign, for the G2 collector.

tools/g2_collect.mjs hands this one JSON object on standard input:

    {"shops": [{"record": <the DM's shop>, "log": [<Story line>, ...]}, ...],
     "campaigns": [<the DM's campaign>, ...]}

and reads back, for each, the record as a player is sent it. It calls
table.redact_shop and table.redact_campaign, the server's own functions, and
holds no rule of its own. The log is that shop's whole Story: which of its lines
count, and for how much, table.spent_by says, and the sum goes in where serve.py
puts its own, table.shop_spent. When a function throws, the answer is
{"error": <the words>}. Nothing is written anywhere but standard output, and no
folder of the table's is read.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import table   # noqa: E402

PLAYER = {"id": "p-g2", "role": "player", "characterIds": ["hero-a"]}


def sent(name: str, record: dict) -> dict:
    try:
        return {"sent": getattr(table, name)(record, PLAYER)}
    except Exception as err:  # noqa: BLE001 - whatever it is, the row says it
        return {"error": f"{name}() threw: {type(err).__name__}: {err}"}


def shop_sent(shop: dict) -> dict:
    record, log = shop["record"], shop["log"]

    def spent(shop_id) -> float:
        sales = filter(None, (table.spent_by(ev) for ev in log))
        return sum(copper for sold_at, copper in sales if sold_at == shop_id)

    table.shop_spent = spent
    return sent("redact_shop", record)


def main() -> int:
    lacks = [n for n in ("redact_shop", "redact_campaign", "shop_spent", "spent_by") if not callable(getattr(table, n, None))]
    if lacks:
        print(f"tools/table.py has no {', '.join(f'{n}()' for n in lacks)}", file=sys.stderr)
        return 1
    asked = json.load(sys.stdin)
    json.dump({"shops": [shop_sent(s) for s in asked["shops"]],
               "campaigns": [sent("redact_campaign", c) for c in asked["campaigns"]]}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
