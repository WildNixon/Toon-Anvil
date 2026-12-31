"""Heroes trade: both change together or neither does, and the DM has it all in a log.

Everything goes over the wire to a real server. After every test the whole
table is added up: no thing and no copper may have been made or lost.
"""
from __future__ import annotations

import collections
import json
import re
import shutil
import subprocess
import threading
import unittest
from unittest import mock

from tests._harness import LiveServer
import serve
import table
import together
import trading

SWORD = {"id": "sw", "name": "Moonblade", "kind": "weapon", "qty": 1, "equipped": True, "attuned": True, "attunement": True,
         "costCp": 500000, "charges": {"now": 2, "max": 3}, "notes": "Hums near elves", "homebrew": "hb-moon", "customName": "Old Hum", "weight": "3 lb."}
HEROES = {
    "ann": {"inventory": [SWORD, {"id": "arr", "name": "Arrow", "qty": 20, "costCp": 5, "equipped": False}], "currency": {"gp": 12, "pp": 2}},
    "bob": {"inventory": [{"id": "lamp", "name": "Lamp", "costCp": 50}, {"id": "arr", "name": "Red arrow", "qty": 3}], "currency": {"gp": 5, "sp": 7}},
    "cid": {"inventory": [{"id": "gem", "name": "Garnet", "qty": 1, "valueGp": 100}], "currency": {}},
    "eve": {"inventory": [], "currency": {"gp": 1}},
}


def hero(hid, **more):
    return {"id": hid, "name": hid.title(), "classes": [{"class": "fighter", "level": 1}], "campaignId": "camp",
            "hp": {"max": 10, "current": 10, "temp": 0}, **HEROES[hid], **more}


def sold(items=(), **coins):
    return {"items": [{"id": i, "qty": 1} if isinstance(i, str) else {"id": i[0], "qty": i[1]} for i in items], "coins": coins}


class Table(LiveServer):
    """Ann, Bob and Cid with a phone each, and the DM. Eve has no player."""

    keeps = True                      # nothing made, nothing lost

    def setUp(self):
        super().setUp()
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "day": 4, "active": True})
        for hid in HEROES:
            self.sandbox.write_record("characters", hid, hero(hid))
        code = self.send("/api/table/open", {"name": "Dee", "campaignId": "camp", "campaignName": "Camp"})
        self.dm, self.seats = code["token"], {}
        for hid in ("ann", "bob", "cid"):
            token = self.send("/api/table/join", {"code": code["code"], "name": f"P{hid}"})["token"]
            self.send("/api/table/claim", {"characterId": hid}, token)
            self.seats[hid] = token
        serve._gave.clear()
        self.n = 0
        self.before = self.sum()

    def tearDown(self):
        try:
            if self.keeps:
                self.assertEqual(self.sum(), self.before, "made or lost")
        finally:
            super().tearDown()

    def call(self, method, path, body=None, token=None):
        out = self.request(method, path, body, token=token)
        return out.status, out.body

    def send(self, path, body, token=None, want=200):
        status, out = self.call("POST", path, body, token)
        self.assertEqual(status, want, out)
        return out

    def disk(self, kind, rid):
        path = serve.DATA / kind / f"{rid}.json"
        return json.loads(path.read_text("utf-8")) if path.exists() else None

    def sum(self):
        """Every thing by its name, and all the copper, wherever it lies."""
        all_, cp = collections.Counter(), 0
        for kind in ("characters", "chests"):
            for path in (serve.DATA / kind).glob("*.json"):
                rec = json.loads(path.read_text("utf-8"))
                cp += trading.copper(rec.get("currency"))
                for i in rec.get("inventory") or []:
                    all_[i["name"]] += i.get("qty", 1)
        return dict(all_), cp

    def ask(self, do, who, status=200, act=None, **body):
        self.n += 1
        token = self.dm if who == "dm" else self.seats.get(who)
        return self.send("/api/trade", {"act": act or f"act-{self.n:08d}", "do": do, **body}, token, status)

    def offer(self, a, b, give=None, back=None, want=200, who=None, **more):
        return self.ask("offer", who or a, want, **{"from": a, "to": b, "give": give or {}, "want": back or {}}, **more)

    def way(self, how):
        self.send("/api/table/trading", {"how": how}, self.dm)

    def has(self, hid, kind="characters"):
        rec = self.disk(kind, hid) or {}
        return {i["name"]: i.get("qty", 1) for i in rec.get("inventory") or []}, trading.copper(rec.get("currency"))

    def swapped(self, a="ann", b="bob", give=None, back=None):
        """A trade all the way through, the DM's yes too."""
        t = self.offer(a, b, give, back)
        t = self.ask("yes", b, trade=t["id"], rev=t["rev"])
        return self.ask("approve", "dm", trade=t["id"], rev=t["rev"]) if t["state"] == "waiting" else t

    def lines(self):
        rows = [json.loads(x) for x in serve.EVENT_LOG.read_text("utf-8").splitlines()] if serve.EVENT_LOG.exists() else []
        return [e for e in rows if e["type"] == "traded"]


RING = {"id": "r1", "name": "A grey ring", "kind": "gear", "qty": 3, "equipped": False, "costCp": 0, "text": "Cold.", "veil": "u-0000000000000001"}
OTHER = {**RING, "id": "r2", "qty": 1, "veil": "u-0000000000000002"}
TIDES = {"name": "Ring of Tides", "kind": "magic", "rarity": "rare", "costCp": 500000, "effects": [{"type": "ac_bonus", "value": 1}]}


def as_told(it):
    """As the DM's word leaves it in the pack: sayWhatItIs() in app/core/veil.js."""
    return {**TIDES, "id": it["id"], "qty": it["qty"], "equipped": False}


class NobodyHasSaid(Table):
    """A thing in a trade that is known by its look alone."""

    def setUp(self):
        with mock.patch.dict(HEROES["ann"], inventory=[RING, OTHER]):
            super().setUp()

    def pack(self, hid, kind="characters"):
        return self.disk(kind, hid)["inventory"]

    def tell(self, hid, token=RING["veil"], kind="characters"):
        rec = self.disk(kind, hid)
        self.keeps = False
        self.sandbox.write_record(kind, hid, {**rec, "inventory": [as_told(i) if i.get("veil") == token else i for i in rec["inventory"]]})

    def test_two_alike_and_a_part_of_a_stack_keep_their_own_tokens(self):
        t = self.offer("ann", "bob", sold([("r1", 2), "r2"]), sold(["lamp"]))
        self.assertEqual([i.get("veiled") for s in self.disk("trades", t["id"])["sides"] for i in s["items"]], [True, True, None], "each side reads that nobody has said")
        for who in ("ann", "bob"):
            seen = next(x for x in self.request("GET", "/api/trades", token=self.seats[who]).body if x["id"] == t["id"])
            self.assertEqual([i.get("veiled") for s in seen["sides"] for i in s["items"]], [True, True, None], who)
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        t = self.ask("approve", "dm", trade=t["id"], rev=t["rev"])
        self.assertEqual(sorted((i["veil"], i["qty"]) for i in self.pack("bob") if "veil" in i), [(RING["veil"], 2), (OTHER["veil"], 1)])
        self.assertEqual([(i["veil"], i["qty"]) for i in self.pack("ann") if "veil" in i], [(RING["veil"], 1)])
        for who in ("ann", "bob", "cid", None):
            raw = self.request("GET", "/api/trades", token=self.seats.get(who)).raw
            self.assertNotIn(b"u-00", raw, "two that look alike cannot be told apart by it")
        self.assertNotIn("u-00", json.dumps(self.lines()) + json.dumps(self.disk("trades", t["id"])["sides"]))

    def test_told_while_the_offer_is_open(self):
        t = self.offer("ann", "bob", sold([("r1", 1)]))
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        self.tell("ann")
        no = self.ask("approve", "dm", 409, trade=t["id"], rev=t["rev"])
        self.assertIn("not as it was", no["error"])
        kept = self.disk("trades", t["id"])
        self.assertEqual((kept["state"], [s["yes"] for s in kept["sides"]]), ("open", [False, False]), "asked again, with what it is")
        self.assertEqual([i["name"] for i in self.pack("bob")], ["Lamp", "Red arrow"])

    def test_told_and_then_taken_back(self):
        """Its name is another one by now. It is found by the id."""
        t = self.swapped(give=sold([("r1", 3)]))
        self.assertEqual(self.disk("trades", t["id"])["moved"][0][0].get("veil"), True)
        self.tell("bob")
        self.assertIn("Ring of Tides", self.has("bob")[0])
        t = self.ask("back", "dm", trade=t["id"])
        self.assertEqual((t["state"], t.get("missing") or []), ("back", []))
        self.assertEqual([(i["name"], i["qty"], i.get("veil")) for i in self.pack("ann")], [("A grey ring", 1, OTHER["veil"]), ("Ring of Tides", 3, None)])
        self.assertEqual(self.has("bob")[0], {"Lamp": 1, "Red arrow": 3})

    def test_a_thing_with_a_name_is_still_found_by_its_name(self):
        """Only a look may have been called something else since."""
        t = self.swapped("bob", "ann", give=sold(["lamp"]))
        ann = self.disk("characters", "ann")
        self.keeps = False
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": [{**i, "name": "Orb"} if i["name"] == "Lamp" else i for i in ann["inventory"]]})
        self.assertEqual(self.ask("back", "dm", 409, trade=t["id"])["missing"], ["Lamp"])

    def test_a_player_reads_what_there_is_to_read(self):
        """In the names of the fields that a trade and a chest may show."""
        self.way("free")
        self.offer("ann", trading.CHEST, sold([("r1", 3)]))
        got = self.request("GET", "/api/chests", token=self.seats["cid"]).body[0]["inventory"][0]
        self.assertEqual(got.get("veil"), RING["veil"], "the chest is a pack like a hero's, and says that nobody has said")
        self.assertEqual({got["name"], got["text"]}, {"A grey ring", "Cold."})
        plate = {"id": "p", "name": "Plate of the Tides", "kind": "magic", "qty": 1, "base": "Plate Armor", "strength": "Str 13", "stealth": "Disadvantage", "made": {"seed": 7}}
        self.sandbox.write_record("chests", "camp", {"id": "camp", "campaignId": "camp", "inventory": [plate], "currency": {}})
        self.keeps = False
        seen = self.request("GET", "/api/chests", token=self.seats["cid"]).body[0]["inventory"][0]
        self.assertEqual({k: seen.get(k) for k in ("strength", "stealth", "made")}, {k: plate[k] for k in ("strength", "stealth", "made")},
                         "what a made armour asks is read before it is taken out")


class ATrade(Table):
    def test_from_the_offer_to_both_packs(self):
        t = self.offer("ann", "bob", sold(["sw", ("arr", 5)], gp=2), sold(["lamp"], sp=7))
        self.assertEqual(t["state"], "open")
        self.assertEqual(self.has("bob"), ({"Lamp": 1, "Red arrow": 3}, 570), "not before both said yes")
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        self.assertEqual(t["state"], "waiting", "the DM approves each trade, unless they say otherwise")
        self.assertEqual(self.has("bob")[1], 570)
        t = self.ask("approve", "dm", trade=t["id"], rev=t["rev"])
        self.assertEqual(t["state"], "done")
        self.assertEqual(self.has("ann"), ({"Arrow": 15, "Lamp": 1}, 1200 + 2000 - 200 + 70))
        self.assertEqual(self.has("bob"), ({"Red arrow": 3, "Moonblade": 1, "Arrow": 5}, 500 + 200))
        sword = next(i for i in self.disk("characters", "bob")["inventory"] if i["id"] == "sw")
        self.assertEqual(sword, {**SWORD, "equipped": False, "attuned": False}, "all of it goes along, but not in hand")
        ids = [i["id"] for i in self.disk("characters", "bob")["inventory"]]
        self.assertEqual(len(ids), len(set(ids)), "Bob had an 'arr' of his own")
        a, b = self.lines()
        self.assertEqual((a["characterId"], a["payload"]), ("ann", {"with": "Bob", "gave": ["Moonblade", "5 x Arrow", "2 GP"],
                         "got": ["Lamp", "7 SP"], "delta": -130, "day": 4}))
        self.assertEqual(a["summary"], "Traded Moonblade, 5 x Arrow and 2 GP to Bob for Lamp and 7 SP")
        self.assertEqual((b["characterId"], b["payload"]["delta"], b["campaignId"]), ("bob", 130, "camp"))

    def test_a_gift_and_change_out_of_a_larger_coin(self):
        self.way("free")
        self.assertEqual(self.swapped(give=sold(gp=15))["state"], "done")
        self.assertEqual((self.has("ann")[1], self.has("bob")[1]), (1700, 2070))
        self.assertEqual(self.disk("characters", "bob")["currency"]["gp"], 20, "as the coins they are")

    def test_the_other_changes_their_side_and_the_first_is_asked_again(self):
        t = self.offer("ann", "bob", sold(["sw"]), sold(gp=5))
        c = self.ask("change", "bob", trade=t["id"], rev=t["rev"], sides={"bob": sold(gp=1)})
        self.assertEqual([s["yes"] for s in self.disk("trades", t["id"])["sides"]], [False, True])
        self.ask("yes", "ann", 409, trade=t["id"], rev=t["rev"])        # what she saw was another trade
        self.assertEqual(self.ask("yes", "ann", trade=t["id"], rev=c["rev"])["state"], "waiting")

    def test_a_whole_stack_whose_id_the_other_has_too(self):
        self.way("free")
        t = self.swapped(give=sold([("arr", 20)]))
        self.assertEqual(len({i["id"] for i in self.disk("characters", "bob")["inventory"]}), 3)
        self.ask("back", "dm", trade=t["id"])
        self.assertEqual(self.disk("characters", "ann")["inventory"][-1]["id"], "arr")
        self.assertEqual((self.has("ann")[0]["Arrow"], self.has("bob")[0]), (20, {"Lamp": 1, "Red arrow": 3}))

    def test_no_and_calling_it_off(self):
        for who, state in (("bob", "refused"), ("ann", "off")):
            t = self.offer("ann", "bob", sold(["sw"]))
            self.assertEqual(self.ask("no", who, trade=t["id"])["state"], state)
            self.ask("yes", "bob", 409, trade=t["id"], rev=t["rev"])
        t = self.offer("ann", "bob", sold(["sw"]))
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        self.ask("no", "ann", trade=t["id"])
        self.ask("approve", "dm", 409, trade=t["id"], rev=t["rev"])
        self.assertEqual(self.lines(), [])

    def test_what_is_gone_moves_nothing_and_says_so(self):
        t = self.offer("ann", "bob", sold([("arr", 20)]), sold(["lamp"]))
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        ann = self.disk("characters", "ann")
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": [ann["inventory"][0], {**ann["inventory"][1], "qty": 12}]})
        self.before = self.sum()
        no = self.ask("approve", "dm", 409, trade=t["id"], rev=t["rev"])
        self.assertIn("Ann: Arrow (12 left)", no["error"])
        kept = self.disk("trades", t["id"])
        self.assertEqual((kept["state"], [s["yes"] for s in kept["sides"]], kept["gone"]), ("open", [False, False], ["Ann: Arrow (12 left)"]))
        self.assertEqual(self.has("bob")[0], {"Lamp": 1, "Red arrow": 3})

    def test_the_holders_own_note_does_not_make_it_another_thing(self):
        def noted(words):
            ann = self.disk("characters", "ann")
            self.sandbox.write_record("characters", "ann", {**ann, "inventory": [{**i, "note": words} for i in ann["inventory"]]})
        t = self.offer("ann", "bob", sold(["sw", ("arr", 5)]))
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        noted("For Bob")
        self.assertEqual(self.ask("approve", "dm", trade=t["id"], rev=t["rev"])["state"], "done")
        # Taken back, the arrows go on their stack, which keeps the words it has.
        noted("Fifteen left")
        self.ask("back", "dm", trade=t["id"])
        self.assertEqual([(i["qty"], i.get("note")) for i in self.disk("characters", "ann")["inventory"] if i["name"] == "Arrow"], [(20, "Fifteen left")])

    def test_another_thing_under_the_same_id_is_not_the_thing(self):
        t = self.offer("ann", "bob", sold(["sw"]), sold(gp=5))
        ann = self.disk("characters", "ann")
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": [{**ann["inventory"][0], "name": "Stick"}, ann["inventory"][1]]})
        self.before = self.sum()
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        self.assertIn("not as it was", self.ask("approve", "dm", 409, trade=t["id"], rev=t["rev"])["error"])


class TheDm(Table):
    def test_changes_it_and_both_say_yes_again(self):
        t = self.offer("ann", "bob", sold(["sw"]), sold(gp=1))
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        t = self.ask("change", "dm", trade=t["id"], rev=t["rev"], sides={"bob": sold(["lamp"], gp=5)})
        self.assertEqual((t["state"], [s["yes"] for s in self.disk("trades", t["id"])["sides"]]), ("open", [False, False]))
        self.ask("yes", "ann", trade=t["id"], rev=t["rev"])
        t = self.ask("yes", "bob", trade=t["id"], rev=t["rev"])
        self.assertEqual(self.ask("approve", "dm", trade=t["id"], rev=t["rev"])["state"], "done")

    def test_refuses_with_a_line_that_the_two_read(self):
        t = self.offer("ann", "bob", sold(["sw"]))
        self.ask("refuse", "dm", trade=t["id"], note="Not in the middle of a fight")
        seen = self.call("GET", f"/api/trades/{t['id']}", token=self.seats["bob"])[1]
        self.assertEqual((seen["state"], seen["note"]), ("refused", "Not in the middle of a fight"))

    def test_free_and_none_at_all(self):
        self.send("/api/table/trading", {"how": "free"}, self.seats["ann"], 403)
        self.send("/api/table/trading", {"how": "gambling"}, self.dm, 409)
        self.way("free")
        self.assertEqual(self.swapped(give=sold(["sw"]))["state"], "done")
        t = self.offer("ann", "bob", sold(gp=1))
        self.way("off")
        self.ask("yes", "bob", 403, trade=t["id"], rev=t["rev"])
        self.offer("ann", "bob", sold(gp=1), want=403)
        self.offer("ann", trading.CHEST, sold(gp=1), want=403)
        self.ask("no", "ann", trade=t["id"])
        self.offer("ann", "eve", sold(gp=1), who="dm")
        # And it stands the next evening.
        self.send("/api/table/close", {}, self.dm)
        self.dm = self.send("/api/table/open", {"name": "Dee", "campaignId": "camp"})["token"]
        self.assertEqual(self.call("GET", "/api/table", token=self.dm)[1]["trading"], "off")

    def test_takes_it_back(self):
        t = self.swapped(give=sold(["sw", ("arr", 5)], gp=2), back=sold(["lamp"]))
        self.ask("back", "ann", 403, trade=t["id"])
        out = self.ask("back", "dm", trade=t["id"])
        self.assertEqual((out["state"], out["missing"]), ("back", []))
        self.assertEqual(self.has("ann"), ({"Arrow": 20, "Moonblade": 1}, 3200))
        self.assertEqual(self.has("bob"), ({"Red arrow": 3, "Lamp": 1}, 570))
        self.ask("back", "dm", 409, trade=t["id"])
        self.assertEqual([(e["characterId"], e["payload"]["got"], e["payload"].get("back")) for e in self.lines()[2:]],
                         [("ann", ["Moonblade", "5 x Arrow", "2 GP"], True), ("bob", ["Lamp"], True)])

    def test_takes_back_what_is_left_and_says_what_is_not(self):
        t = self.swapped(give=sold(["sw", ("arr", 5)], gp=10))
        bob = self.disk("characters", "bob")
        inv = [{**i, "qty": 2} if i["name"] == "Arrow" else i for i in bob["inventory"] if i["name"] != "Moonblade"]
        self.sandbox.write_record("characters", "bob", {**bob, "inventory": inv, "currency": {"gp": 4}})
        self.before = self.sum()
        self.assertEqual(self.ask("back", "dm", trade=t["id"])["missing"], ["Moonblade", "3 x Arrow", "6 GP"])
        self.assertEqual((self.has("ann"), self.has("bob")[1]), (({"Arrow": 17}, 2200 + 400), 0))

    def test_the_log_has_every_step_and_nobody_else_writes_it(self):
        t = self.swapped(give=sold(["sw"], gp=1), back=sold(["lamp"]))
        kept = self.disk("trades", t["id"])
        self.assertEqual([(x["who"], x["what"], x["day"]) for x in kept["log"]],
                         [("Pann", "offered", 4), ("Pbob", "agreed", 4), ("The DM", "approved", 4), ("The DM", "done", 4)])
        self.assertEqual((kept["log"][0]["said"], kept["log"][0]["worth"]), ([["Moonblade", "1 GP"], ["Lamp"]], [500100, 50]))
        for token in self.seats.values():
            for kind, rid in (("trades", t["id"]), ("chests", "camp")):
                self.assertEqual(self.call("PUT", f"/api/{kind}/{rid}", {**kept, "id": rid}, token)[0], 403)
                self.assertEqual(self.call("DELETE", f"/api/{kind}/{rid}", token=token)[0], 403)
        # The DM puts a whole backup back during an evening, and the log is in it.
        self.assertEqual(self.call("PUT", f"/api/trades/{t['id']}", kept, self.dm)[0], 200)
        forged = {"id": "e1", "ts": "2026-12-24T10:00:00Z", "type": "traded", "characterId": "ann", "payload": {"delta": 1}}
        self.assertEqual(self.call("POST", "/api/events", [forged], self.seats["ann"])[0], 403)
        self.send("/api/table/close", {}, self.dm)
        self.assertEqual([x["id"] for x in self.call("GET", "/api/trades")[1]], [t["id"]])


class WhoSees(Table):
    def test_the_two_and_the_dm(self):
        t = self.swapped(give=sold(["sw"]))
        o = self.offer("ann", "bob", sold(gp=1))
        for kind in ("ann", "bob", "cid", None):
            token = self.seats.get(kind)
            got = self.call("GET", "/api/trades", token=token)[1]
            ids = {x["id"] for x in got} if isinstance(got, list) else set()
            self.assertEqual(ids, {t["id"], o["id"]} if kind in ("ann", "bob") else set(), kind)
            self.assertEqual(self.call("GET", f"/api/trades/{t['id']}", token=token)[0], 200 if ids else 404)
            story = json.dumps(self.call("GET", "/api/events", token=token)[1])
            self.assertEqual([h for h in ("ann", "bob") if f'"characterId": "{h}"' in story], [kind] if ids else [])
            news = json.dumps(self.call("GET", "/api/changes?since=0", token=token)[1])
            self.assertEqual(t["id"] in news, bool(ids), kind)
        mine = json.dumps(self.call("GET", "/api/trades", token=self.seats["ann"])[1])
        for word in ("log", "worth", "print", "moved"):
            self.assertNotIn(f'"{word}"', mine)
        self.assertIn('"log"', json.dumps(self.call("GET", "/api/trades", token=self.dm)[1]))

    def test_nobody_else_is_told_that_a_line_was_written(self):
        self.way("free")
        since = self.call("GET", "/api/changes?since=0", token=self.seats["cid"])[1]["rev"]
        self.swapped(give=sold(gp=1))
        kinds = lambda who: [c["kind"] for c in self.call("GET", f"/api/changes?since={since}", token=who)[1]["changes"]]   # noqa: E731
        self.assertIn("events", kinds(self.seats["bob"]))
        self.assertEqual({"events", "trades"} & set(kinds(self.seats["cid"])), set())

    def test_after_a_day_only_the_dm_has_it(self):
        t = self.swapped(give=sold(gp=1))
        self.sandbox.write_record("trades", t["id"], {**self.disk("trades", t["id"]), "ended": "2026-01-01T10:00:00+00:00"})
        self.assertEqual(self.call("GET", "/api/trades", token=self.seats["ann"])[1], [])
        self.assertEqual(len(self.call("GET", "/api/trades", token=self.dm)[1]), 1)


class Hostile(Table):
    def test_offers_that_are_refused(self):
        for want, why, a, b, give, back in (
            (403, "from another's hero", "bob", "ann", sold(["lamp"]), {}),
            (403, "from the chest as if it were theirs", trading.CHEST, "ann", sold(), {}),
            (403, "to a hero nobody plays", "ann", "eve", sold(gp=1), {}),
            (404, "to nobody", "ann", "zed", sold(gp=1), {}),
            (400, "to themselves", "ann", "ann", sold(gp=1), {}),
            (400, "of nothing", "ann", "bob", {}, {}),
            (409, "of what is not there", "ann", "bob", sold(["lamp"]), {}),
            (409, "of more than there is", "ann", "bob", sold([("arr", 21)]), {}),
            (409, "of more coin than there is", "ann", "bob", sold(gp=33), {}),
            (409, "for more than the other has", "ann", "bob", {}, sold(gp=50)),
            (400, "less than none", "ann", "bob", sold(gp=-5), {}),
            (400, "half a coin", "ann", "bob", sold(gp=1.5), {}),
            (400, "a coin in letters", "ann", "bob", sold(gp="5"), {}),
            (400, "a coin that is true", "ann", "bob", sold(gp=True), {}),
            (400, "far too many", "ann", "bob", sold(gp=10 ** 30), {}),
            (400, "a coin there is not", "ann", "bob", sold(xp=5), {}),
            (400, "minus one arrow", "ann", "bob", sold([("arr", -1)]), {}),
            (400, "no arrows", "ann", "bob", sold([("arr", 0)]), {}),
            (400, "half an arrow", "ann", "bob", sold([("arr", 0.5)]), {}),
            (400, "the same twice", "ann", "bob", sold([("arr", 15), ("arr", 15)]), {}),
            (400, "junk", "ann", "bob", {"items": "sw"}, {}),
            (400, "more junk", "ann", "bob", {"items": [7, None]}, {}),
            (400, "junk for coins", "ann", "bob", {"coins": [1]}, {}),
            (400, "no list at all", "ann", "bob", "sw", {}),
        ):
            with self.subTest(why):
                serve._gave.clear()
                self.offer(a, b, give, back, want=want, who="ann")
        self.assertEqual(self.lines(), [])

    def test_nobody_speaks_for_another(self):
        t = self.offer("ann", "bob", sold(["sw"]), sold(gp=1))
        self.ask("yes", "cid", 404, trade=t["id"], rev=1)
        self.ask("yes", "ann", trade=t["id"], rev=1)
        self.assertFalse(self.disk("trades", t["id"])["sides"][1]["yes"], "Ann's yes is Ann's")
        self.ask("change", "ann", 403, trade=t["id"], rev=1, sides={"bob": sold(["lamp"])})
        self.ask("yes", "dm", 403, trade=t["id"], rev=1)
        for do in ("approve", "refuse", "back", "loot"):
            self.ask(do, "ann", 403, trade=t["id"], rev=1, coins={"gp": 100})
        self.send("/api/trade", {"act": "act-nobody1", "do": "offer"}, None, 401)
        for body in ([], {"act": "x", "do": "offer"}, {"act": "act-junk01", "do": ["offer"]}, {"act": "settle-0000001", "do": "offer"},
                     {"act": "act-junk02", "do": "__init__"}):
            self.assertEqual(self.call("POST", "/api/trade", body, self.seats["ann"])[0], 400, body)
        for bad in ("../campaigns/camp", ["x"], None, {"a": 1}):
            self.ask("yes", "bob", 404, trade=bad, rev=1)

    def test_too_many_open(self):
        with mock.patch.object(serve, "GIVES_A_MINUTE", 500):
            for _ in range(trading.MOST_OPEN):
                self.offer("ann", "bob", sold(gp=1))
            self.offer("ann", "bob", sold(gp=1), want=429)


class Chest(Table):
    def test_in_and_out_under_the_same_setting(self):
        t = self.offer("ann", trading.CHEST, sold([("arr", 5)], gp=2))
        self.assertEqual(t["state"], "waiting")
        self.ask("approve", "dm", trade=t["id"], rev=t["rev"])
        self.assertEqual(self.has("camp", "chests"), ({"Arrow": 5}, 200))
        self.assertEqual(self.call("GET", "/api/chests/camp", token=self.seats["cid"])[0], 200)
        self.assertNotEqual(self.call("GET", "/api/chests/camp")[0], 200)
        self.way("free")
        thing = self.disk("chests", "camp")["inventory"][0]["id"]
        self.assertEqual(self.offer("cid", trading.CHEST, {}, sold([(thing, 3)]))["state"], "done")
        self.assertEqual((self.has("cid")[0], self.has("camp", "chests")[0]), ({"Garnet": 1, "Arrow": 3}, {"Arrow": 2}))
        self.assertEqual([e["payload"]["with"] for e in self.lines()], ["Party chest"] * 2)

    def test_two_reach_for_the_last_one(self):
        self.way("free")
        self.offer("ann", trading.CHEST, sold(["sw"]))
        out = []
        go = [threading.Thread(target=lambda w=w: out.append(self.call("POST", "/api/trade", {
            "act": f"act-grab-{w}", "do": "offer", "from": w, "to": trading.CHEST, "want": sold(["sw"])}, self.seats[w])[0])) for w in ("bob", "cid")]
        [t.start() for t in go]
        [t.join() for t in go]
        self.assertEqual(sorted(out), [200, 409])

    def test_loot_goes_in_and_can_be_taken_back(self):
        self.keeps = False
        t = self.ask("loot", "dm", items=[{"name": "Wand", "costCp": 9, "kind": "magic"}], coins={"gp": 30})
        self.assertEqual(self.has("camp", "chests"), ({"Wand": 1}, 3000))
        self.assertEqual(self.disk("trades", t["id"])["sides"][0]["name"], "The DM")
        self.ask("back", "dm", trade=t["id"])
        self.assertEqual(self.sum(), self.before)
        for bad in ({"items": [{"name": "X", "qty": -1}]}, {"items": [{"name": " "}]}, {"items": "x"}, {"coins": {"gp": -3}}, {}):
            self.ask("loot", "dm", 400, **bad)


class Races(Table):
    def test_two_trades_of_one_thing_fifty_times(self):
        self.way("free")
        for n in range(50):
            serve._gave.clear()
            owner, others = next((h, [o for o in self.seats if o != h]) for h in self.seats if "Moonblade" in self.has(h)[0])
            offers = [self.offer(owner, o, sold(["sw"]), sold()) for o in others]
            out = []
            go = [threading.Thread(target=lambda o=o, t=t, n=n: out.append(self.call("POST", "/api/trade", {
                "act": f"act-race-{n}-{o}", "do": "yes", "trade": t["id"], "rev": t["rev"]}, self.seats[o])[0])) for o, t in zip(others, offers)]
            [t.start() for t in go]
            [t.join() for t in go]
            self.assertEqual(sorted(out), [200, 409], n)
            self.assertEqual(self.sum(), self.before, n)
            for t in offers:
                if self.disk("trades", t["id"])["state"] == "open":
                    self.ask("no", owner, trade=t["id"])

    def test_two_taps_and_a_lost_reply(self):
        self.way("free")
        t = self.offer("ann", "bob", sold(gp=1))
        out = []
        go = [threading.Thread(target=lambda: out.append(self.ask("yes", "bob", act="act-same01", trade=t["id"], rev=1))) for _ in range(8)]
        [x.start() for x in go]
        [x.join() for x in go]
        self.assertEqual({(x["state"], x["rev"]) for x in out}, {("done", 1)})
        self.assertEqual((self.has("bob")[1], len(self.lines())), (670, 2))
        self.ask("yes", "bob", 409, trade=t["id"], rev=1)
        self.assertEqual(self.has("bob")[1], 670)

    def test_an_edit_in_between_is_kept(self):
        t = self.offer("ann", "bob", sold(["sw"]))
        old = self.disk("characters", "bob")
        t = self.ask("yes", "bob", trade=t["id"], rev=1)
        self.ask("approve", "dm", trade=t["id"], rev=t["rev"])
        # Bob's phone still has the pack from before, and drops the lamp in it.
        body = {**old, "inventory": old["inventory"][1:], "_was": {"inventory": old["inventory"]}}
        status, out = self.call("PUT", "/api/characters/bob?changed=inventory", body, self.seats["bob"])
        self.assertEqual((status, "Moonblade" in json.dumps(out["record"])), (409, True))

    def test_the_server_stopped_between_the_two_heroes(self):
        class Killed(BaseException):
            pass

        put = together._put

        def dies(path, text_):
            if path.stem == "bob":
                raise Killed
            put(path, text_)

        self.way("free")
        t = self.offer("ann", "bob", sold(["sw"], gp=2), sold(["lamp"]))
        with mock.patch.object(together, "_put", dies), mock.patch.object(serve.Handler, "handle_error", create=True):
            self.request("POST", "/api/trade", {"act": "act-kill01", "do": "yes", "trade": t["id"], "rev": 1}, token=self.seats["bob"])
        self.assertNotEqual(self.sum(), self.before, "it stopped half way")
        serve.finish_acts()
        self.assertEqual(self.sum(), self.before)
        self.assertIn("Moonblade", self.has("bob")[0])
        again = self.ask("yes", "bob", act="act-kill01", trade=t["id"], rev=1)
        self.assertEqual((again["state"], again["again"], len(self.lines())), ("done", True, 2))

    def test_a_full_disk_changes_nobody(self):
        real, hits = table.write_whole, []

        def full(path, text_, sync=True):
            if path.stem == "bob" and not hits:
                hits.append(1)
                raise OSError(28, "No space left on device")
            return real(path, text_, sync)
        self.way("free")
        t = self.offer("ann", "bob", sold(["sw"]))
        with mock.patch.object(together, "write_whole", full):
            self.ask("yes", "bob", 500, act="act-full01", trade=t["id"], rev=1)
        self.assertEqual((self.sum(), self.disk("trades", t["id"])["state"]), (self.before, "open"))
        self.assertEqual(self.ask("yes", "bob", act="act-full01", trade=t["id"], rev=1)["state"], "done")


class Alone(Table):
    def test_one_person_with_several_heroes(self):
        self.send("/api/table/close", {}, self.dm)
        t = self.send("/api/trade", {"act": "act-solo01", "do": "offer", "from": "ann", "to": "eve", "give": sold(["sw"])})
        self.assertEqual((t["state"], self.has("eve")[0]), ("done", {"Moonblade": 1}))
        self.send("/api/trade", {"act": "act-solo02", "do": "back", "trade": t["id"]})
        self.assertIn("Moonblade", self.has("ann")[0])
        with mock.patch.object(serve.Handler, "_is_local", return_value=False):
            self.send("/api/trade", {"act": "act-solo03", "do": "offer", "from": "ann", "to": "eve", "give": sold(gp=1)}, want=403)

    def test_the_same_where_there_is_no_server(self):
        """app/core/trade.js, on a device's own storage, against the server: the same bags, lines and log."""
        self.same([
            ["offer", {"from": "ann", "to": "bob", "give": sold(["sw", ("arr", 5)], gp=2), "want": sold(["lamp"], sp=7)}],
            ["back", {"trade": 0}],
            ["offer", {"from": "ann", "to": "eve", "give": sold(gp=15)}],
            ["back", {"trade": 0}],                       # a second time
            ["offer", {"from": "eve", "to": "ann", "give": sold(gp=9)}],
            ["back", {"trade": 2}],                       # ten of the fifteen are left
            ["offer", {"from": "ann", "to": trading.CHEST, "give": sold([("arr", 20)])}],
            ["offer", {"from": "eve", "to": "ann", "give": {}, "want": sold(["sw"])}],
            ["offer", {"from": "bob", "to": trading.CHEST, "give": sold([("arr", 3)])}],   # another 'arr' is in there
            ["offer", {"from": "ann", "to": "bob", "give": sold([("arr", 1)])}],
            ["offer", {"from": "bob", "to": "ann", "give": sold(gp=5000)}],
            ["offer", {"from": "bob", "to": "ann", "give": {}, "want": {}}],
            ["offer", {"from": "bob", "to": "ann", "give": sold(gp=1.5)}],
            ["loot", {"items": [{"name": "Wand", "costCp": 9}], "coins": {"gp": 3}, "campaign": "camp"}],
        ])

    def test_the_same_with_a_thing_nobody_has_named(self):
        """Two looks alike, a part of a stack, and the DM's word between a trade and its taking back."""
        pack = {**HEROES, "ann": {**HEROES["ann"], "inventory": [RING, OTHER]}}
        with mock.patch.dict(HEROES, pack):
            for hid in HEROES:
                self.sandbox.write_record("characters", hid, hero(hid))
            theirs = self.same([
                ["offer", {"from": "ann", "to": "bob", "give": sold([("r1", 2), "r2"]), "want": sold(["lamp"])}],
                ["tell", {"hero": "bob", "token": OTHER["veil"]}],
                ["back", {"trade": 0}],                   # one of them has another name now
                ["offer", {"from": "ann", "to": trading.CHEST, "give": sold([("r1", 1)])}],
                ["offer", {"from": "bob", "to": "ann", "give": sold([("arr", 1)], sp=7)}],
                ["tell", {"hero": "ann", "name": "Red arrow"}],
                ["back", {"trade": 4}],                   # and an arrow with another name is not found
            ])
        ann = next(h for h in theirs["heroes"] if h["id"] == "ann")
        self.assertEqual(sorted(i["name"] for i in ann["inventory"]), ["A grey ring", "Ring of Tides", "Ring of Tides"])
        self.assertEqual([s[2] for s in theirs["said"]], [[], [], [], [], [], [], ["Red arrow"]])

    def test_both_are_told_how_worn_a_thing_is(self):
        """With one marked and one whole of the same name, the name alone does not say which."""
        axe = {"id": "ax", "name": "Notched axe", "kind": "weapon", "base": "Battleaxe", "qty": 1, "marks": {"wear": 2, "own-grow1": 1}}
        odd = [{**axe, "id": "a1", "marks": {"wear": 0}}, {**axe, "id": "a2", "marks": "two"}, {**axe, "id": "a3", "marks": {"wear": True}},
               {**axe, "id": "a4", "veil": "u-0000000000000003", "name": "An old axe"}]
        rec = self.disk("characters", "bob")
        self.sandbox.write_record("characters", "bob", {**rec, "inventory": [*rec["inventory"], axe, *odd]})
        self.before = self.sum()
        t = self.offer("bob", "ann", sold(["ax", "a1", "a2", "a3", "a4"]))
        tells = {"marks": {"wear": 2}, "kind": "weapon", "base": "Battleaxe"}
        for who in ("ann", "bob", "dm"):
            seen = next(x for x in self.request("GET", "/api/trades", token=self.seats.get(who, self.dm)).body if x["id"] == t["id"])
            self.assertEqual([{k: i[k] for k in tells if k in i} for i in seen["sides"][0]["items"]], [tells, {}, {}, {}, {}], who)
        with mock.patch.dict(HEROES["bob"], inventory=[*HEROES["bob"]["inventory"], axe, *odd[:3]]):      # nobody can mark a veiled thing
            self.sandbox.write_record("characters", "bob", hero("bob"))
            self.same([["offer", {"from": "bob", "to": "ann", "give": sold(["ax", "a1", "a3"])}],
                       ["offer", {"from": "ann", "to": "bob", "give": sold([("arr", 1)])}], ["offer", {"from": "bob", "to": trading.CHEST, "give": sold(["a2"])}]])

    def same(self, steps):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        self.send("/api/table/close", {}, self.dm)
        self.keeps = False                                # the last ones put loot in
        ids, ours = [], []
        for n, (do, body) in enumerate(steps):
            if do == "tell":
                rec = self.disk("characters", body["hero"])
                here = [as_told(i) if (i.get("veil") == body["token"] if "token" in body else i["name"] == body["name"]) else i for i in rec["inventory"]]
                self.sandbox.write_record("characters", body["hero"], {**rec, "inventory": here})
                ids.append(None)
                ours.append([True, None, []])
                continue
            body = {**body, **({"trade": ids[body["trade"]]} if "trade" in body else {})}
            status, out = self.call("POST", "/api/trade", {"act": f"act-same-{n}", "do": do, **body})
            ids.append(out.get("id"))
            ours.append([status == 200, out.get("state"), out.get("missing") or []])
        js = """
          import { readFileSync } from 'node:fs';
          const at = process.argv[1];
          const { heroes, camp, steps, tides } = JSON.parse(readFileSync(0, 'utf8'));
          globalThis.localStorage = globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
          const { MemoryAdapter, initDb, db } = await import(`${at}/core/db.js`);
          await initDb({ inject: new MemoryAdapter() });
          await db.put('campaigns', camp);
          for (const h of heroes) await db.put('characters', h);
          const { trade } = await import(`${at}/core/trade.js`);
          const ids = []; const said = [];
          for (const [what, body] of steps) {
            if (what === 'tell') {
              const h = await db.get('characters', body.hero);
              await db.put('characters', { ...h, inventory: h.inventory.map((i) => ((body.token ? i.veil === body.token : i.name === body.name)
                ? { ...tides, id: i.id, qty: i.qty, equipped: false } : i)) });
              ids.push(null); said.push([true, null, []]); continue;
            }
            const out = await trade(what, 'trade' in body ? { ...body, trade: ids[body.trade] } : body).catch((e) => ({ error: e.message }));
            ids.push(out.id); said.push([!out.error, out.state || null, out.missing || []]);
          }
          console.log(JSON.stringify({ said, heroes: await db.list('characters'), chests: await db.list('chests'),
            trades: await db.list('trades'), lines: (await db.queryEvents({})), coin: await (async () => {
              const { buildMetric } = await import(`${at}/core/chartdata.js`);
              const lines = await db.queryEvents({ characterId: 'eve' });
              return JSON.stringify(buildMetric('coin', lines.slice(0, 1), { characters: heroes, campaign: camp, seat: 'dm' }));
            })(), moved: await (async () => {
              // A sandbox's campaign whose id is taken goes in under another, and its chest with it.
              const { keepIn } = await import(`${at}/core/transfer.js`);
              const real = await new MemoryAdapter().init();
              await real.put('campaigns', { ...camp, name: 'Another' });
              await keepIn(real, { records: { chests: await db.list('chests'), campaigns: [camp] }, events: [] });
              const other = (await real.list('campaigns')).find((c) => c.id !== 'camp');
              return Boolean(other && (await real.get('chests', other.id)));
            })() }));
        """
        done = subprocess.run(["node", "--input-type=module", "-e", js, (serve.ROOT / "app").as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=60,
                              input=json.dumps({"heroes": [hero(h) for h in HEROES], "steps": steps, "tides": TIDES,
                                                "camp": {"id": "camp", "name": "Camp", "day": 4, "active": True}}))
        self.assertEqual(done.returncode, 0, done.stderr)
        theirs = json.loads(done.stdout)
        self.assertEqual(theirs["said"], ours)
        if steps[2][1].get("to") == "eve":
            self.assertIn("15", theirs["coin"], "the coin chart counts what came in a trade")
        self.assertTrue(theirs["moved"])

        def bare(x):
            """Without stamps, and without the ids that each made up."""
            text = json.dumps(x, sort_keys=True)
            return json.loads(re.sub(r'"(it|tr)-[^"]*"', '"made"', text))

        def bag(r):
            return bare({"id": r["id"], "inventory": r["inventory"], "purse": {k: v for k, v in r["currency"].items() if v}})

        for hid in HEROES:
            self.assertEqual(bag(next(h for h in theirs["heroes"] if h["id"] == hid)), bag(self.disk("characters", hid)), hid)
        self.assertEqual([bag(c) for c in theirs["chests"]], [bag(self.disk("chests", "camp"))])
        self.assertEqual([[e["characterId"], e["summary"], e["payload"]] for e in theirs["lines"]],
                         [[e["characterId"], e["summary"], e["payload"]] for e in self.lines()])

        def told(t):
            return bare([t["kind"], t["state"], [[s["hero"], s["name"], s["worth"], s["coins"], [[i["name"], i["qty"], i["worth"], i.get("veiled"), i.get("marks"), i.get("kind"), i.get("base")] for i in s["items"]]]
                                                 for s in t["sides"]], t["log"][-1]["what"], t["log"][-1].get("note"), t["log"][-1]["day"]])
        mine = [self.disk("trades", i) for i in ids if i and self.disk("trades", i)]
        self.assertEqual(sorted(map(json.dumps, map(told, theirs["trades"]))), sorted({json.dumps(told(t)) for t in mine}))
        return theirs


if __name__ == "__main__":
    unittest.main()
