"""Trades between heroes, and the party chest: what the server decides about them.

A trade is a record of its own, data/trades/<id>.json, from the first offer on.
It is also the DM's log: every step is written into it in the same act as what
it did, and it stays when it is over. No page writes one.

    id, kind        "trade", "move" (the DM did it), "loot" (into the chest)
    state           open, waiting (for the DM), done, refused, off, back
    rev             moves with every change of what is in it. A yes names the
                    one it was said to, so nobody agrees to what they did not see
    sides           two of {hero, name, items, coins, yes, worth}. `hero` is an id,
                    or CHEST, or DM for loot. items: {id, name, qty, print, worth}
    gone            why it could not be done, until it is changed
    moved           [[{id, was, name, qty}], ...] what went from each side, for
                    taking it back
    endedBy         who turned it down or called it off: "The DM", or "Kim (Bob)",
                    a player and their hero
    log             [{at, day, who, seat, hero, what, said, note}]. `who` is what the
                    seat was called then. Players rename themselves, a seat stays

What moves is taken from the heroes as they are on disk at that moment, never
from the record: the record says which things, and what they looked like when
they were offered (`print`). One that looks otherwise by now is not that thing.

A bag is a record with `inventory` and `currency`: a hero, or the chest.
app/core/trade.js does the same for play without this server, and
tests/test_v37_trade.py gives both the same cases.
"""
from __future__ import annotations

import copy
import hashlib
import json

from together import Refused

# Sides that are no hero. No record can have such an id (safe_id in serve.py),
# so nobody can own one, or be taken for one. app/core/trade.js has the same.
CHEST, DM = ":chest", ":dm"
COINS = {"pp": 1000, "gp": 100, "ep": 50, "sp": 10, "cp": 1}
WAYS = ("approve", "free", "off")
MOST_THINGS = 60                # on one side
MOST_COINS = 10_000_000
MOST_OPEN = 20                  # one player's offers that nobody has answered
LOOT_LONG = 200_000
OPEN = ("open", "waiting")
SEEN_AFTER = 24 * 3600          # how long the two players still see how it ended
OFF = "The DM has turned off trading."
MOVED_ON = "It was changed a moment ago. Look at it again."


class Gone(Exception):
    """Some of it is not there any more. `words` are the things, for people."""

    def __init__(self, words: list):
        super().__init__(", ".join(words))
        self.words = words


# --------------------------------------------------------------------------
# things and coins
# --------------------------------------------------------------------------

def whole(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def held(n) -> float:
    """A number off the disk, as the app reads it: what is no number is none."""
    try:
        n = float(n)
    except (TypeError, ValueError, OverflowError):
        return 0
    return n if 0 <= n < 1e15 else 0


def count(item) -> int:
    """A stack from before counts were kept is one."""
    return max(1, int(held(item.get("qty"))))


def worth(item) -> int:
    """One of it, in copper."""
    return round(held(item.get("valueGp")) * 100 or held(item.get("costCp")))


def copper(coins) -> int:
    return round(sum(held((coins or {}).get(c)) * n for c, n in COINS.items()))


def side_worth(side) -> int:
    return sum(i.get("worth") or 0 for i in side["items"]) + copper(side["coins"])


def words(side) -> list:
    out = [f"{i['qty']} x {i['name']}" if i["qty"] > 1 else i["name"] for i in side["items"]]
    coins = ", ".join(f"{side['coins'][c]} {c.upper()}" for c in COINS if side["coins"].get(c))
    return out + ([coins] if coins else [])


def things(bag) -> list:
    return [i for i in (bag or {}).get("inventory") or [] if isinstance(i, dict)]


def look(item) -> str:
    """What makes it that thing. How many, and whether it is worn, do not."""
    rest = {k: v for k, v in item.items() if k not in ("qty", "equipped", "attuned")}
    return hashlib.sha256(json.dumps(rest, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def pay(purse, coins) -> dict | None:
    """The purse without these coins, or None. As they lie in it, and else
    changed as the Market does it (subtractCoins in shop.js)."""
    purse = dict(purse or {})
    if all(held(purse.get(c)) >= n for c, n in coins.items()):
        return {**purse, **{c: held_plain(held(purse.get(c)) - n) for c, n in coins.items() if n}}
    left = copper(purse) - copper(coins)
    return change(left) if left >= 0 else None


def held_plain(n):
    return int(n) if n == int(n) else n


def change(cp: int) -> dict:
    out = dict.fromkeys(COINS, 0)
    for c in ("pp", "gp", "sp", "cp"):
        out[c], cp = divmod(cp, COINS[c])
    return out


def get_coins(purse, coins) -> dict:
    return {**(purse or {}), **{c: held_plain(held((purse or {}).get(c)) + n) for c, n in coins.items() if n}}


def offer(ask, bag, name: str) -> dict:
    """What somebody asks to move out of this bag, checked and written down."""
    ask = ask if ask is not None else {}
    if not isinstance(ask, dict) or not isinstance(ask.get("items", []), list) \
            or not isinstance(ask.get("coins", {}), dict):
        raise Refused("That does not say what it is about.", 400)
    items, seen = [], set()
    if len(ask.get("items", [])) > MOST_THINGS:
        raise Refused(f"{MOST_THINGS} different things at most.", 400)
    for one in ask.get("items", []):
        tid, n = (one.get("id"), one.get("qty", 1)) if isinstance(one, dict) else (None, None)
        if not isinstance(tid, str) or tid in seen or not whole(n) or n < 1:
            raise Refused("Say which things, and how many: a whole number from 1.", 400)
        seen.add(tid)
        there = next((i for i in things(bag) if i.get("id") == tid), None)
        if there is None:
            raise Refused(f"{name} does not have that any more.")
        if n > count(there):
            raise Refused(f"{name} has only {count(there)} of {there.get('name') or 'that'}.")
        items.append({"id": tid, "name": str(there.get("name") or "Something")[:200], "qty": n,
                      "print": look(there), "worth": worth(there) * n,
                      **({"attunement": True} if there.get("attunement") else {}),
                      **({"worn": True} if there.get("equipped") or there.get("attuned") else {})})
    coins = {}
    for c, n in ask.get("coins", {}).items():
        if c not in COINS or not whole(n) or not 0 <= n <= MOST_COINS:
            raise Refused("Coins are whole numbers, and none of them below nothing.", 400)
        if n:
            coins[c] = n
    if coins and pay((bag or {}).get("currency"), coins) is None:
        raise Refused(f"{name} does not have that much coin.")
    return {"items": items, "coins": coins}


def take(bag, side) -> tuple:
    """(the bag without them, the things as they arrive). Raises Gone."""
    left, out, lost = list(bag.get("inventory") or []), [], []
    for want in side["items"]:
        at = next((i for i, x in enumerate(left) if isinstance(x, dict) and x.get("id") == want["id"]), None)
        if at is None:
            lost.append(want["name"])
        elif want.get("print") and look(left[at]) != want["print"]:
            lost.append(f"{want['name']} (it is not as it was)")
        elif count(left[at]) < want["qty"]:
            lost.append(f"{want['name']} ({count(left[at])} left)")
        else:
            there = left[at]
            thing = copy.deepcopy(there)
            if want["qty"] < count(there):
                left[at] = {**there, "qty": count(there) - want["qty"]}
                thing["_split"] = True
            else:
                left.pop(at)
            # All that it is goes along. In whose hand it was does not.
            thing.update(qty=want["qty"], equipped=False)
            if "attuned" in thing:
                thing["attuned"] = False
            out.append(thing)
    purse = pay(bag.get("currency"), side["coins"]) if side["coins"] else bag.get("currency")
    if side["coins"] and purse is None:
        lost.append(words({"items": [], "coins": side["coins"]})[0])
    if lost:
        raise Gone(lost)
    return {**bag, "inventory": left, **({"currency": purse} if side["coins"] else {})}, out


def put(bag, arrived, coins, mark: str) -> tuple:
    """(the bag with them, what each is called there). An id stays while it is
    the only one: what is written elsewhere about a thing goes by it."""
    now, moved = list(bag.get("inventory") or []), []
    for i, thing in enumerate(arrived):
        was = thing["id"]
        if thing.pop("_split", False) or any(isinstance(x, dict) and x.get("id") == was for x in now):
            thing["id"] = f"it-{mark}-{i}"
        now.append(thing)
        moved.append({"id": thing["id"], "was": was, "name": str(thing.get("name") or "Something")[:200], "qty": thing["qty"]})
    return {**bag, "inventory": now, **({"currency": get_coins(bag.get("currency"), coins)} if coins else {})}, moved


def _pools(bag) -> list:
    """(thing's id, {pool: the name its charges are kept under}), as withRules() in app/core/items.js names them."""
    seen, out = {}, []
    for at, thing in enumerate(bag.get("inventory") or []):
        rules = thing.get("effects") if isinstance(thing, dict) else None
        name = thing.get("name") if isinstance(thing, dict) else None
        if not isinstance(name, str) or not name.strip() or not isinstance(rules, list) or not any(isinstance(e, dict) for e in rules):
            continue
        seen[name] = seen.get(name, 0) + 1
        called = f"{name} ({seen[name]})" if seen[name] > 1 else name
        out.append((thing.get("id") or f"at-{at}", {e["name"]: f"{called}: {e['name']}" for e in rules
                    if isinstance(e, dict) and e.get("type") == "resource" and isinstance(e.get("name"), str)}))
    return out


def settle_charges(before, after):
    """Charges are kept by name. When the first of two wands goes, the other must
    not take over its count. settleCharges() in app/core/items.js does the same."""
    if not isinstance(after, dict) or not isinstance(before, dict) or not isinstance(after.get("resourceState"), dict):
        return after
    was, now = _pools(before), _pools(after)
    if was == now:
        return after
    state = dict(after["resourceState"])
    left = {tid: {pool: state.pop(key) for pool, key in pools.items() if key in state} for tid, pools in was}
    for tid, pools in now:
        for pool, key in pools.items():
            if pool in left.get(tid, {}):
                state[key] = left[tid][pool]
    return {**after, "resourceState": state}


def charges_along(giver, left, to, pairs):
    """What changes hands takes what is left in it along: chargesAlong() in
    app/core/items.js. One off a stack is a full one."""
    if not isinstance(giver, dict) or not isinstance(giver.get("resourceState"), dict) or not isinstance(to, dict):
        return to
    was, now, had = dict(_pools(giver)), dict(_pools(to)), giver["resourceState"]
    stays = {i.get("id") for i in (left or {}).get("inventory") or [] if isinstance(i, dict)}
    state = {now[b][pool]: had[key] for a, b in pairs if a not in stays and a in was and b in now
             for pool, key in was[a].items() if pool in now[b] and key in had}
    return {**to, "resourceState": {**(to.get("resourceState") or {}), **state}} if state else to


def swap(sides, bags, mark: str) -> tuple:
    """Both sides out of their bags first, and then in: ([bag, bag], moved)."""
    lost, out = [], []
    for side, bag in zip(sides, bags):
        try:
            out.append(take(bag, side))
        except Gone as gone:
            lost += [f"{side['name']}: {w}" for w in gone.words]
    if lost:
        raise Gone(lost)
    (a, from_a), (b, from_b) = out
    left_a, left_b = a, b
    b, moved_a = put(b, from_a, sides[0]["coins"], f"{mark}-a")
    a, moved_b = put(a, from_b, sides[1]["coins"], f"{mark}-b")
    a = charges_along(bags[1], left_b, settle_charges(bags[0], a), [(m["was"], m["id"]) for m in moved_b])
    b = charges_along(bags[0], left_a, settle_charges(bags[1], b), [(m["was"], m["id"]) for m in moved_a])
    return [a, b], [moved_a, moved_b]


def give_back(sides, moved, bags) -> tuple:
    """What is still there of it goes home: ([bag, bag], what went, what is missing)."""
    was, pairs = bags, [[], []]
    bags, went, missing = list(bags), [[], []], []
    for i in (0, 1):
        home, away = i, 1 - i
        if bags[away] is None:
            missing += [f"{w} ({sides[away]['name']} is gone)" for w in words(sides[i])]
            continue
        inv = list(bags[away].get("inventory") or [])
        for ref in moved[i]:
            at = next((k for k, x in enumerate(inv) if isinstance(x, dict) and x.get("id") == ref["id"]
                       and str(x.get("name") or "Something")[:200] == ref["name"]), None)
            n = min(ref["qty"], count(inv[at])) if at is not None else 0
            if n < ref["qty"]:
                missing.append(f"{ref['qty'] - n} x {ref['name']}" if ref["qty"] > 1 else ref["name"])
            if not n:
                continue
            thing = copy.deepcopy(inv[at])
            if n < count(inv[at]):
                inv[at] = {**inv[at], "qty": count(inv[at]) - n}
            else:
                inv.pop(at)
            thing.update(id=ref["was"], qty=n, equipped=False)
            if "attuned" in thing:
                thing["attuned"] = False
            went[i].append({"name": ref["name"], "qty": n})
            if bags[home] is not None:
                before = len(bags[home].get("inventory") or [])
                bags[home] = _home(bags[home], thing, ref["id"])
                if len(bags[home]["inventory"]) > before:
                    pairs[home].append((ref["id"], thing["id"]))
        purse, coins = bags[away].get("currency"), sides[i]["coins"]
        if coins:
            left = pay(purse, coins)
            if left is None:
                short = copper(coins) - copper(purse)
                missing.append(words({"items": [], "coins": {k: v for k, v in change(short).items() if v}})[0])
                coins, left = {k: v for k, v in change(copper(purse)).items() if v}, change(0)
            purse = left
            if coins:
                went[i].append({"name": words({"items": [], "coins": coins})[0], "qty": 1, "cp": copper(coins)})
            if bags[home] is not None:
                bags[home] = {**bags[home], "currency": get_coins(bags[home].get("currency"), coins)}
        bags[away] = {**bags[away], "inventory": inv, **({"currency": purse} if sides[i]["coins"] else {})}
    return [charges_along(was[1 - i], bags[1 - i], settle_charges(was[i], bags[i]), pairs[i]) for i in (0, 1)], went, missing


def _home(bag, thing, other: str) -> dict:
    """Back on the stack it was split from, or a thing of its own again."""
    inv = list(bag.get("inventory") or [])
    for i, x in enumerate(inv):
        if isinstance(x, dict) and x.get("id") == thing["id"]:
            if look(x) == look(thing):
                inv[i] = {**x, "qty": count(x) + thing["qty"]}
                return {**bag, "inventory": inv}
            thing["id"] = other
    return {**bag, "inventory": [*inv, thing]}


# --------------------------------------------------------------------------
# what is asked for
# --------------------------------------------------------------------------

def trade_id(ident: str) -> str:
    """The trade that begins with this act."""
    return f"tr-{ident}"


def _and(names) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""


def sentence(p) -> str:
    """The Story's line. app/core/events.js says the same without a server."""
    gave, got, who = _and(p["gave"]), _and(p["got"]), p["with"]
    if p.get("back"):
        return f"Trade with {who} taken back: " + ", ".join([*([f"got {got}"] if got else []), *([f"gave {gave}"] if gave else [])])
    if gave and got:
        return f"Traded {gave} to {who} for {got}"
    return f"Gave {gave} to {who}" if gave else f"Got {got} from {who}"


class Desk:
    """One request, over the records as they are on disk under the write lock.

    `me` is {dm, solo, name, seat, heroes}. `campaign` is the table's, or the
    one being played when there is no table. `worlds` are those there are: in
    Build anybody may type any word for a hero's campaign. `chest(cid)` gives the campaign's chest,
    `day(cid)` its day. act() answers (records, lines, answer) for
    change_together, or raises Refused.
    """

    DOES = ("offer", "change", "yes", "no", "approve", "refuse", "back", "loot")

    def __init__(self, me, way, heroes, claimed, trades, chest, day, now, campaign, worlds=()):
        self.me, self.way, self.heroes, self.claimed = me, way, heroes, claimed
        self.trades, self.chest, self.day, self.now, self.campaign = trades, chest, day, now, campaign
        self.worlds, self.records, self.lines = worlds, {}, []

    def act(self, do, ask, ident):
        answer = getattr(self, f"_{do}")(ask, ident)
        return self.records, self.lines, answer

    # ---- pieces ----------------------------------------------------------

    def _mine(self, hid) -> bool:
        return self.me["dm"] or hid in self.me["heroes"]

    def _only_dm(self):
        if not self.me["dm"]:
            raise Refused("Only the DM does that.", 403)

    def _allowed(self):
        if self.way == "off" and not self.me["dm"]:
            raise Refused(OFF, 403)

    def _bag(self, hid, trade):
        if hid == CHEST:
            return self.chest(trade["campaignId"])
        return self.heroes.get(hid)

    def _name(self, hid) -> str:
        return "Party chest" if hid == CHEST else str(self.heroes[hid].get("name") or "Somebody")[:60]

    def _by(self, trade) -> dict:
        """Who does this, so that another name later does not make it another's."""
        hero = next((s["name"] for s in trade["sides"] if s["hero"] in self.me["heroes"]), None)
        return {"who": self.me["name"], "seat": self.me["seat"], **({"hero": hero} if hero and not self.me["dm"] else {})}

    def _note(self, trade, what, said=True, **more):
        day = self.day(trade["campaignId"])
        trade["log"] = [*trade.get("log", []), {
            "at": self.now, **({"day": day} if whole(day) else {}), **self._by(trade), "what": what,
            **({"said": [words(s) for s in trade["sides"]], "worth": [s["worth"] for s in trade["sides"]]} if said else {}),
            **more}][-60:]

    def _end(self, trade, state):
        trade.update(state=state, ended=self.now)

    def _keep(self, trade):
        self.records[("trades", trade["id"])] = trade

    def _answer(self, trade, **more):
        self._keep(trade)
        return {"ok": True, "id": trade["id"], "state": trade["state"], "rev": trade["rev"], **more}

    def _open(self, ask, *states, ends=False):
        trade = self.trades(str(ask.get("trade")))
        if not trade or not (self.me["dm"] or any(s["hero"] in self.me["heroes"] for s in trade["sides"])):
            raise Refused("That trade is not here any more.", 404)
        trade = copy.deepcopy(trade)
        # Nothing moves by ending it, so that they always may.
        if not ends and not self.me["dm"] and trade.get("campaignId") != self.campaign and any(s["hero"] == CHEST for s in trade["sides"]):
            raise Refused("That is the chest of another campaign.", 403)
        if trade["state"] not in states:
            raise Refused({"done": "That trade is done already.", "off": "That trade was called off.",
                           "refused": "That trade was turned down.", "back": "That was taken back already.",
                           "open": "They have not both said yes to it."}.get(trade["state"], MOVED_ON))
        return trade

    def _same(self, trade, ask):
        if ask.get("rev") != trade["rev"]:
            raise Refused(MOVED_ON, 409, moved=True)

    # ---- the steps -------------------------------------------------------

    def _offer(self, ask, ident):
        a, b, dm = ask.get("from"), ask.get("to"), self.me["dm"]
        if any(not isinstance(h, str) or (h != CHEST and h not in self.heroes) for h in (a, b)):
            raise Refused("That hero is not here.", 404)
        if a == b:
            raise Refused("Pick somebody else to trade with.", 400)
        if a == CHEST or not self._mine(a):
            if not (dm and a == CHEST):
                raise Refused("You can only offer what your own hero has.", 403)
        self._allowed()
        where = [self.heroes[h].get("campaignId") for h in (a, b) if h != CHEST]
        if not dm and self.campaign and any(c in self.worlds and c != self.campaign for c in where):
            raise Refused("That hero is in another campaign than this table.", 403)
        if all(where) and len(set(where)) > 1:
            raise Refused("That hero is in another campaign.", 403)
        if not dm and b != CHEST and b not in self.claimed:
            raise Refused("Nobody at this table plays that hero.", 403)
        mine = [t for t in self.trades(None) if t.get("state") in OPEN and t.get("by") in self.me["heroes"]] if not dm else []
        if len(mine) >= MOST_OPEN:
            raise Refused("You have many offers open. Call some off first.", 429)
        trade = {"id": trade_id(ident), "kind": "move" if dm and not self.me["solo"] else "trade", "state": "open", "rev": 1,
                 "by": a, "campaignId": self._home(where, CHEST in (a, b)), "startedAt": self.now, "sides": []}
        for hid, part in ((a, ask.get("give")), (b, ask.get("want"))):
            side = {"hero": hid, "name": self._name(hid), **offer(part, self._bag(hid, trade), self._name(hid)),
                    "yes": hid == CHEST or self._mine(hid)}
            trade["sides"].append({**side, "worth": side_worth(side)})
        if not any(words(s) for s in trade["sides"]):
            raise Refused("Put something in first.", 400)
        self._note(trade, "offered")
        return self._settle(trade)

    def _home(self, where, chest):
        """The campaign it happens in. At a table the chest is the table's:
        what is written on a hero does not open another one."""
        return self.campaign if chest and not self.me["solo"] else next((c for c in where if c), None) or self.campaign

    def _settle(self, trade):
        """Both said yes: it is done, or it is the DM's to look at."""
        if not all(s["yes"] for s in trade["sides"]):
            trade["state"] = "open"
        elif self.way == "approve" and not self.me["dm"]:
            trade["state"] = "waiting"
        else:
            return self._do(trade)
        return self._answer(trade)

    def _do(self, trade):
        bags = [self._bag(s["hero"], trade) for s in trade["sides"]]
        try:
            for side, bag in zip(trade["sides"], bags):
                if bag is None:
                    raise Gone([f"{side['name']} is not here"])
            bags, moved = swap(trade["sides"], bags, trade["id"])
        except Gone as gone:
            # Nothing moves, and the trade says why until one of them changes it.
            trade.update(state="open", gone=gone.words, rev=trade["rev"] + 1)
            for s in trade["sides"]:
                s["yes"] = s["hero"] == CHEST
            self._note(trade, "gone", note="; ".join(gone.words))
            self._keep(trade)
            return {"ok": False, "status": 409, "gone": gone.words, "id": trade["id"], "state": "open", "rev": trade["rev"],
                    "error": f"Nothing changed hands. Not there any more: {'; '.join(gone.words)}."}
        trade.update(moved=moved)
        trade.pop("gone", None)
        self._end(trade, "done")
        self._note(trade, "done")
        self._store(trade, bags)
        self._tell(trade, [words(s) for s in trade["sides"]], [copper(s["coins"]) for s in trade["sides"]])
        return self._answer(trade)

    def _store(self, trade, bags):
        for side, bag in zip(trade["sides"], bags):
            if side["hero"] == CHEST:
                self.records[("chests", bag["id"])] = bag
            elif bag is not None and side["hero"] != DM:
                self.records[("characters", side["hero"])] = bag

    def _tell(self, trade, went, cp, **more):
        """One line on each hero's own day, with the coin that came or went."""
        day = self.day(trade["campaignId"])
        for i, side in enumerate(trade["sides"]):
            if side["hero"] in (CHEST, DM) or not (went[0] or went[1]):
                continue
            p = {"with": trade["sides"][1 - i]["name"], "gave": went[i], "got": went[1 - i], "delta": cp[1 - i] - cp[i],
                 **({"day": day} if whole(day) else {}), **more}
            self.lines.append({"type": "traded", "characterId": side["hero"], "campaignId": trade["campaignId"],
                               "summary": sentence(p), "payload": p})

    def _change(self, ask, _ident):
        trade = self._open(ask, *OPEN)
        self._allowed()
        self._same(trade, ask)
        part = ask.get("sides")
        if not isinstance(part, dict) or not part:
            raise Refused("Say what should be in it.", 400)
        for side in trade["sides"]:
            if side["hero"] not in part:
                continue
            mine = self._mine(side["hero"]) or (side["hero"] == CHEST)
            if not mine:
                raise Refused("You can only change your own side.", 403)
            bag = self._bag(side["hero"], trade)
            if bag is None:
                raise Refused("That hero is not here.", 404)
            side.update(offer(part[side["hero"]], bag, side["name"]))
            side["worth"] = side_worth(side)
        if set(part) - {s["hero"] for s in trade["sides"]}:
            raise Refused("That hero is not in this trade.", 400)
        if not any(words(s) for s in trade["sides"]):
            raise Refused("Then nothing is left in it. Call it off instead.", 400)
        for side in trade["sides"]:
            # What the DM changed, both have to see and say yes to.
            side["yes"] = side["hero"] == CHEST or (side["hero"] in self.me["heroes"] if not self.me["solo"] else True)
        trade["rev"] += 1
        trade.pop("gone", None)
        self._note(trade, "changed")
        return self._settle(trade)

    def _yes(self, ask, _ident):
        trade = self._open(ask, *OPEN)
        self._allowed()
        self._same(trade, ask)
        mine = [s for s in trade["sides"] if s["hero"] in self.me["heroes"]]
        if not mine and not self.me["solo"]:
            raise Refused("Only its player says yes for a hero. You can move things yourself.", 403)
        if trade["state"] == "waiting":
            return self._answer(trade)
        for s in mine or trade["sides"]:
            s["yes"] = True
        self._note(trade, "agreed", said=False)
        return self._settle(trade)

    def _no(self, ask, _ident):
        """Also while trading is off: what is open can always be ended."""
        trade = self._open(ask, *OPEN, ends=True)
        off = self.me["solo"] or trade["by"] in self.me["heroes"]
        if self.me["dm"] and not off:
            return self._refuse(ask, _ident)
        self._end(trade, "off" if off else "refused")
        by = self._by(trade)
        trade["endedBy"] = f"{by['who']} ({by['hero']})" if "hero" in by else by["who"]
        self._note(trade, trade["state"])
        return self._answer(trade)

    def _approve(self, ask, _ident):
        self._only_dm()
        trade = self._open(ask, "waiting")
        self._same(trade, ask)
        self._note(trade, "approved", said=False)
        return self._do(trade)

    def _refuse(self, ask, _ident):
        self._only_dm()
        trade = self._open(ask, *OPEN)
        note = ask.get("note") or ""
        if not isinstance(note, str) or len(note) > 300:
            raise Refused("A line of words: 300 letters is the most.", 400)
        self._end(trade, "refused")
        trade.update(endedBy="The DM", note=note.strip())
        self._note(trade, "refused", **({"note": note.strip()} if note.strip() else {}))
        return self._answer(trade)

    def _back(self, ask, _ident):
        self._only_dm()
        trade = self._open(ask, "done")
        bags = [None if s["hero"] == DM else self._bag(s["hero"], trade) for s in trade["sides"]]
        bags, went, missing = give_back(trade["sides"], trade["moved"], bags)
        if not any(went):
            raise Refused("Nothing of it is there any more, so nothing was taken back.", 409, missing=missing)
        self._end(trade, "back")
        trade["missing"] = missing
        self._note(trade, "back", said=False, **({"note": f"Not there any more: {', '.join(missing)}"} if missing else {}))
        self._store(trade, bags)
        said = [[f"{x['qty']} x {x['name']}" if x["qty"] > 1 else x["name"] for x in w] for w in went]
        cp = [sum(x.get("cp", 0) for x in w) for w in went]
        # What i once gave comes to i again.
        self._tell(trade, said[::-1], cp[::-1], back=True)
        return self._answer(trade, missing=missing)

    def _loot(self, ask, ident):
        """The DM puts something new into the chest. At a table that is the table's,
        whatever campaign the page names: nobody there can open another."""
        self._only_dm()
        items, coins = ask.get("items", []), ask.get("coins", {})
        cid = self.me["solo"] and ask.get("campaign") or self.campaign
        if not isinstance(items, list) or len(items) > MOST_THINGS or not isinstance(coins, dict) \
                or not (cid is None or isinstance(cid, str)) \
                or any(not isinstance(i, dict) or not isinstance(i.get("name"), str) or not i["name"].strip()
                       or not whole(i.get("qty", 1)) or i.get("qty", 1) < 1 for i in items) \
                or len(json.dumps(items)) > LOOT_LONG:
            raise Refused("That is not something for the chest.", 400)
        named = [{**i, "id": f"it-{ident}-{n}", "qty": i.get("qty", 1), "equipped": False} for n, i in enumerate(items)]
        pile = {"inventory": named, "currency": {c: MOST_COINS for c in COINS}}
        trade = {"id": trade_id(ident), "kind": "loot", "state": "open", "rev": 1, "by": DM, "campaignId": cid, "startedAt": self.now}
        gives = offer({"items": [{"id": i["id"], "qty": i["qty"]} for i in named], "coins": coins}, pile, "The DM")
        trade["sides"] = [{"hero": DM, "name": "The DM", **gives, "yes": True},
                          {"hero": CHEST, "name": "Party chest", "items": [], "coins": {}, "yes": True}]
        for s in trade["sides"]:
            s["worth"] = side_worth(s)
        if not words(gives):
            raise Refused("Put something in first.", 400)
        [_, chest], trade["moved"] = swap(trade["sides"], [pile, self.chest(cid)], trade["id"])
        self._end(trade, "done")
        self._note(trade, "done")
        self._store(trade, [None, chest])
        return self._answer(trade)


# --------------------------------------------------------------------------
# who sees it
# --------------------------------------------------------------------------

# What a player is sent, field by field. One that is not in here stays with the
# DM: the log, what a side is worth, `moved`, and whatever comes to be written
# into a trade or a thing later on.
TRADE_FIELDS = ("id", "kind", "state", "rev", "by", "campaignId", "startedAt", "ended", "endedBy", "note", "gone", "updatedAt")
SIDE_FIELDS = ("hero", "name", "coins", "yes")
OFFERED_FIELDS = ("id", "name", "qty", "attunement", "worn")
CHEST_FIELDS = ("id", "campaignId", "currency", "updatedAt")
# As carry() in stock.js, loot.js and the sheet write a thing. Taken out of the
# chest it is whole again, for that is read from the disk.
THING_FIELDS = ("id", "name", "customName", "kind", "category", "qty", "weight", "damage", "properties", "mastery", "ac",
                "armorClass", "base", "bonus", "rarity", "magical", "attunement", "attunementNote", "equipped", "attuned",
                "charges", "valueGp", "costCp", "notes", "text", "homebrew", "effects", "itemKind", "magic", "from", "inBook")


def _only(record, fields) -> dict:
    return {k: record[k] for k in fields if k in record}


def _rows(rows) -> list:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def for_player(trade, heroes, age: float) -> dict | None:
    """A trade as one of its two players has it. `age`: seconds since it ended."""
    sides = _rows(trade.get("sides"))
    if not any(s.get("hero") in heroes for s in sides):
        return None
    if trade.get("state") not in OPEN and age > SEEN_AFTER:
        return None
    return {**_only(trade, TRADE_FIELDS), "sides": [
        {**_only(s, SIDE_FIELDS), "items": [_only(i, OFFERED_FIELDS) for i in _rows(s.get("items"))]} for s in sides]}


def chest_for_player(chest) -> dict:
    return {**_only(chest, CHEST_FIELDS), "inventory": [_only(i, THING_FIELDS) for i in _rows(chest.get("inventory"))]}
