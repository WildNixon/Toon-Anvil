"""One thing bought in a shop: the coin, the thing and the shop's line, as one act.

The phone used to take the coin, save the hero and then write the line, so two
of them could buy the last one. Now it asks, and serve.py asks here while it
holds the write lock: what is left is counted from the Story as it is at that
moment, and together.py writes the hero and the line, both or neither.

What is left of a thing is worked out as leftNow() in app/modes/shop/market.js
does, which every screen draws its shelf from. tests/test_last_one.py holds the
two together. The price is the one on the label that was pressed, held only to
what a counter could ask, from cheapest() here to _refuse_purchase() in
table.py: pricing.js works it out. What the thing is and does is the phone's
word too. A player may write anything into their own hero's pack anyway.
"""
from __future__ import annotations

import json
import math

import table
import trading
from together import Refused

# TRADE and COMES_BACK of market.js: the days between two carts and what each
# brings of a plain thing; how likely one more of a magic thing that is short.
TRADE = {"hamlet": (10, 1), "village": (7, 1), "town": (4, 2), "city": (2, 3)}
COMES_BACK = {"common": 1, "uncommon": 0.5, "rare": 0.15, "very rare": 0.05}
HOSTILE = -6                      # from here down nothing is sold: REPUTE in pricing.js
LOWEST = 0.3                      # of the price on the shelf: region 0.5, regard 0.9, 30% haggled off, and the rounding
THING_MOST = 100_000              # letters of one thing in a pack
SAID = ("good", "regionId", "price")          # what the phone may say of a sale beside its price
_WORD = 0xFFFFFFFF


def _whole(n):
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n != math.floor(n):
        return None
    return int(n)


def chance(words: str) -> float:
    """The first number of seededRng(words) in app/core/rng.js."""
    h, raw = 0x811C9DC5, words.encode("utf-16-le", "surrogatepass")
    for i in range(0, len(raw), 2):
        h = (h ^ (raw[i] | raw[i + 1] << 8)) * 0x01000193 & _WORD
    a = h + 0x6D2B79F5 & _WORD
    t = (a ^ a >> 15) * (a | 1) & _WORD
    t ^= t + (t ^ t >> 7) * (t | 61) & _WORD
    return ((t ^ t >> 14) & _WORD) / 2 ** 32


def cheapest(price) -> int:
    """The least copper a counter could ask for what stands on the shelf at this."""
    return max(1, math.floor(LOWEST * table._copper(price)))


def left_of(shop: dict, row: dict, days: list, today) -> float:
    """How many of this row are left. `days` are those of its sales, None for
    one that does not say; `today` is the campaign's, None where none is counted."""
    qty = row.get("qty")
    qty = max(0, qty) if table._is_number(qty) else 1
    if today is None:
        return qty - min(qty, len(days))
    size = shop.get("size")
    every, brings = TRADE.get(size if isinstance(size, str) else "", TRADE["town"])
    magic = row.get("kind") == "magic"
    odds = 0 if row.get("made") else COMES_BACK.get(str(row.get("rarity") or "").strip().lower(), 0) if magic else 1
    first = every - math.floor(chance(f"{shop.get('id')}|carts") * every)
    missing = at = 0

    def carts_up_to(day):
        nonlocal missing, at
        while odds > 0 and missing > 0:
            cart = first if at < first else first + every * ((at - first) // every + 1)
            if cart > day:
                break
            if not magic:
                missing -= min(missing, brings)
            elif chance(f"{shop.get('id')}|{row.get('key')}|{cart}") < odds:
                missing = max(0, missing - 1)
            at = cart
        at = max(at, day)

    for day in sorted(max(0, d) for d in days if d is not None):
        carts_up_to(min(day, today))
        missing = min(qty, missing + 1)
    carts_up_to(today)
    return qty - missing


def buy(ask: dict, hero: dict, shop, sold: dict, day, ident: str) -> tuple:
    """(records, lines, answer) of one purchase, or Refused with the words for
    whoever pressed. `sold` is {key: [day]} of this shop, `ident` the act: the
    thing carries it as its id, so a pack says whether it has come."""
    said = {"stockKey": ask.get("key"), "priceCp": ask.get("priceCp")}
    thing = ask.get("thing")
    if not isinstance(said["stockKey"], str) or not table._is_number(said["priceCp"]) or not isinstance(thing, dict) \
            or not isinstance(thing.get("name"), str) or not 0 < len(thing["name"]) <= 200 \
            or len(json.dumps(thing)) > THING_MOST:
        raise Refused("Say what you buy.", 400)
    if not isinstance(shop, dict):
        raise Refused("That shop has closed", 404)
    if table.shop_regard(shop, table.shop_spent(shop.get("id"))) <= HOSTILE:
        raise Refused("You are not served here")
    # The shelf as a player has it, for the DM's own hero too: friends are shown more.
    shelf = table.redact_shop(shop, table.EVERYBODY).get("stock")
    row = next((r for r in shelf or [] if isinstance(r, dict) and r.get("key") == said["stockKey"]), None)
    if row is None:
        raise Refused(f"{thing['name']} can no longer be bought")
    why = table._refuse_purchase(said, shelf)
    if not why and said["priceCp"] < cheapest(row.get("priceCp")):
        why = "that is not a price this shop could ask"
    if why:
        raise Refused(why[0].upper() + why[1:])
    today = _whole(day)
    if left_of(shop, row, [_whole(d) for d in sold.get(said["stockKey"], [])], today) <= 0:
        raise Refused(f"The last {row.get('name')} has been sold")
    price = int(said["priceCp"])
    left = trading.copper(hero.get("currency")) - price
    if left < 0:
        raise Refused("Not enough coin")
    pack = hero.get("inventory")
    now = {**hero, "currency": trading.change(left), "inventory": [*(pack if isinstance(pack, list) else []), {
        **thing, "id": ident, "qty": 1, "equipped": False, "costCp": price}]}
    also = ask.get("said") if isinstance(ask.get("said"), dict) else {}
    also = {k: also[k][:200] for k in SAID if isinstance(also.get(k), str)}
    # As makeEvent() in app/core/events.js writes one.
    line = {"type": "purchase", "cat": "shop", "v": 2, "actor": None, "characterId": ask["hero"], "campaignId": shop.get("campaignId"),
            "summary": f"Bought {thing['name']}" + (f" for {also['price']}" if also.get("price") else ""), "payload": {
                "item": thing["name"], "priceCp": price, "vendor": shop.get("name"), "shopId": shop.get("id"), "stockKey": said["stockKey"],
                "kind": row.get("kind"), **also, **({"day": today} if today is not None else {})}}
    return {("characters", ask["hero"]): now}, [line], {"ok": True, "name": thing["name"], "priceCp": price}
