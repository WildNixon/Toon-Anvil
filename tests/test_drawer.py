"""What lies in the DM's drawer is the DM's, and a thing nobody has named yet
is known by its look alone.

Two locks, each asked with requests made by hand. The first: no player and no
device without a seat reads, writes or hears of a record of the kind `drawer`.
The second: whoever writes a hero or a party chest, a veiled thing in it keeps
what the look may have and nothing more. For each refusal there is the same
save by somebody who may, and it goes through.
"""
from __future__ import annotations

import copy
import http.client
import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer, serve, table, without_chance
from tests.test_items import NODE, ROOT, ask, data
from tests.test_words import CAMPAIGN, Screens, setUpModule, tearDownModule   # noqa: F401  # they open and shut the browser
import giving
import trading

ID, NOBODY, TOKEN = "mk-0a1b2c3d4e5f", "mk-ffffffffffff", "u-0123456789abcdef"
LONG_AGO = "2026-12-20T09:00:00+00:00"
# No word of it may reach a player. Some look like nothing at all.
TRUE = {"name": "Ring of Protection", "kind": "magic", "magic": "Ring of Protection", "rarity": "rare", "attunement": True,
        "magical": True, "effects": [{"type": "ac_bonus", "value": 1}], "costCp": 341700, "listCp": 341700,
        "text": "You gain a bonus while you wear it.", "quirk": "It hums at noon", "made": {"seed": 40917}}
LOOK = {"id": "it-look", "name": "A grey ring", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0,
        "text": "Cold to the touch.", "veil": TOKEN}
RECORD = {"id": ID, "campaignId": "c", "state": "veiled", "thing": TRUE, "to": "ann", "shopId": None,
          "cover": {"name": LOOK["name"], "text": LOOK["text"]}, "veil": TOKEN, "day": 12, "createdAt": LONG_AGO, "updatedAt": LONG_AGO}
SECRETS = ("Protection", "rare", "341700", "ac_bonus", "hums at noon", "40917", "grey ring", TOKEN, "bonus while")


def hero(hid, *pack, **more):
    return {"id": hid, "name": hid.title(), "classes": [{"class": "fighter", "level": 1}], "campaignId": "c",
            "hp": {"max": 10, "current": 10, "temp": 0}, "inventory": list(pack), "currency": {"gp": 50}, **more}


class Seated(LiveServer):
    """The DM, Ann and Bo at an open table, a device that has not joined, and one record in the drawer."""

    def setUp(self):
        super().setUp()
        self.sandbox.write_record("campaigns", "c", CAMPAIGN)
        for hid in ("ann", "bo"):
            self.sandbox.write_record("characters", hid, hero(hid))
        self.keep(RECORD)
        got = self.open_table("DM")
        self.code, self.dm = got["code"], got["token"]
        self.ann, self.bo = self.sit("Ann", "ann"), self.sit("Bo", "bo")

    def sit(self, name, hid):
        got = self.join(self.code, name)
        table.set_owner(got["profile"]["id"], hid)
        return got["token"]

    def keep(self, rec):
        self.sandbox.write_record("drawer", rec["id"], rec)

    def file(self, kind, rid):
        return self.sandbox.data / kind / f"{rid}.json"

    def disk(self, kind, rid):
        return json.loads(self.file(kind, rid).read_text(encoding="utf-8"))

    def readers(self):
        """Everybody who is not the DM, and what a look through a seat adds to the address."""
        return (("Ann", self.ann, ""), ("Bo", self.bo, ""), ("no seat", None, ""), ("a wrong seat", "nonsense", ""),
                ("a look as Ann", self.dm, "as=ann"), ("a look as Bo", self.dm, "as=bo"))

    def ask(self, path, token, more=""):
        return self.get(f"{path}{('&' if '?' in path else '?') + more if more else ''}", token=token)

    def tells(self, res, *but):
        said = without_chance(res.raw.decode()) + json.dumps(res.headers)
        for word in SECRETS:
            if word not in but:
                self.assertNotIn(word, said)


class NobodyReadsIt(Seated):
    LISTS = ("/api/drawer", "/api/drawer?light=1", "/api/drawer?whole=1", "/api/drawer?light=1&whole=1", "/api/drawer?campaign=c")

    def test_the_list_is_empty(self):
        for broken in (False, True):
            if broken:
                self.file("drawer", ID).write_text('{"id": "' + ID + '", "thing": {"name": "Ring of Prot', encoding="utf-8")
            for who, token, more in self.readers():
                for path in self.LISTS:
                    with self.subTest(who, path=path, broken=broken):
                        res = self.ask(path, token, more)
                        self.assertEqual((res.status, res.raw), (200, b"[]"))
            got = self.get("/api/drawer", token=self.dm).body
            self.assertEqual([(r["id"], r.get("_error")) for r in got], [(ID, "unreadable" if broken else None)], "the DM's own list")
        self.keep(RECORD)
        self.assertEqual(self.get("/api/drawer", token=self.dm).body, [RECORD])

    def test_a_file_that_is_in_use_is_named_to_nobody_but_the_dm(self):
        """A virus scanner holds it for longer than the server waits. Of the kinds that are hidden whole, /api/npcs has the name in the id."""
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "hidden": True})
        read = Path.read_text

        def held(path, *args, **kw):
            if path.parent.name in ("drawer", "npcs"):
                raise PermissionError(13, "in use", str(path))
            return read(path, *args, **kw)
        with mock.patch.object(Path, "read_text", held), mock.patch("time.sleep"):
            for who, token, more in self.readers():
                for path in (*self.LISTS, "/api/npcs"):
                    with self.subTest(who, path=path):
                        res = self.ask(path, token, more)
                        self.assertEqual((res.status, res.raw), (200, b"[]"))
                there, none = (self.ask(f"/api/drawer/{i}", token, more) for i in (ID, NOBODY))
                self.assertEqual((there.status, there.raw), (404, none.raw), who)
            for kind, rid in (("drawer", ID), ("npcs", "npc-baron-vex")):
                self.assertEqual([(r["id"], r["_error"]) for r in self.get(f"/api/{kind}", token=self.dm).body], [(rid, "unreadable")])

    def test_one_record_is_answered_as_one_that_never_was(self):
        for broken in (False, True):
            if broken:
                self.file("drawer", ID).write_bytes(b"{")
            for who, token, more in self.readers():
                for rest in ("", "?light=1", "?whole=1"):
                    with self.subTest(who, rest=rest, broken=broken):
                        there, none = (self.ask(f"/api/drawer/{i}{rest}", token, more) for i in (ID, NOBODY))
                        self.assertEqual((there.status, there.raw), (404, none.raw))
                        self.assertEqual(there.headers.get("ETag"), none.headers.get("ETag"))
                        self.tells(there)
                there, none = (self.ask(f"/api/drawer/{i}/picture", token, more) for i in (ID, NOBODY))
                self.assertEqual((there.status, there.raw), (none.status, none.raw))
                self.assertGreaterEqual(there.status, 400)
        self.assertEqual(self.get(f"/api/drawer/{ID}", token=self.dm).status, 500, "the DM is told that it is damaged")
        self.keep(RECORD)
        self.assertEqual(self.get(f"/api/drawer/{ID}", token=self.dm).body, RECORD)

    def test_with_no_table_open_it_is_this_computers_own(self):
        table.close_table()
        self.assertEqual(self.get("/api/drawer").body, [RECORD])
        with mock.patch.object(serve.Handler, "_is_local", lambda h: False):        # a phone, before there is a table
            for token in (None, self.ann):
                for path in ("/api/drawer", f"/api/drawer/{ID}", f"/api/drawer/{NOBODY}"):
                    res = self.get(path, token=token)
                    self.tells(res)
                    self.assertTrue(res.status >= 400 or res.body == [], path)
            res = self.put(f"/api/drawer/{ID}", {"id": ID, "state": "waiting"})
            self.assertGreaterEqual(res.status, 400)
        self.assertEqual(self.disk("drawer", ID), RECORD)

    def said(self, token):
        """The first word the open line says to that device."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/stream?since=0", headers={"X-Toon-Token": token} if token else {})
        res = conn.getresponse()

        def nxt():
            while True:
                got = res.fp.readline()
                if got.startswith(b"data: "):
                    return json.loads(got[6:])
        return nxt

    def test_no_word_that_one_was_saved(self):
        lines = {who: self.said(token) for who, token in (("Ann", self.ann), ("no seat", None), ("DM", self.dm))}
        for line in lines.values():
            line()
        since = self.get("/api/changes?since=0", token=self.dm).body["rev"]
        self.assertEqual(self.put(f"/api/drawer/{ID}?changed=day", {"id": ID, "day": 13}, token=self.dm).status, 200)
        self.assertEqual(self.put(f"/api/drawer/{NOBODY}?new=1", {**RECORD, "id": NOBODY}, token=self.dm).status, 200)
        self.assertEqual(self.delete(f"/api/drawer/{NOBODY}", token=self.dm).status, 200)
        # A late player asks for all there was.
        late = self.sit("Cy", "cy")
        for who, token, more in (*self.readers(), ("Cy", late, "")):
            for frm in (0, since):
                with self.subTest(who, since=frm):
                    res = self.ask(f"/api/changes?since={frm}", token, more)
                    self.assertNotIn("drawer", [c.get("kind") for c in res.body.get("changes") or []])
                    self.assertNotIn(b"drawer", res.raw)
                    self.assertNotIn(b"mk-", res.raw)
        self.assertIn(("drawer", ID), [(c["kind"], c["id"]) for c in self.get(f"/api/changes?since={since}", token=self.dm).body["changes"]])
        # Something of everybody's comes after, so there is a line to hear.
        self.put("/api/characters/bo?changed=hp", {"id": "bo", "hp": {"max": 10, "current": 9, "temp": 0}}, token=self.bo)
        for who, line in lines.items():
            heard = []
            while "characters" not in [c.get("kind") for c in heard]:
                heard += line().get("changes") or []
            self.assertEqual("drawer" in json.dumps(heard), who == "DM", who)

    def test_the_copies_the_counts_and_the_story(self):
        self.put(f"/api/drawer/{ID}?changed=day", {"id": ID, "day": 13}, token=self.dm)
        self.put(f"/api/drawer/{ID}?changed=day", {"id": ID, "day": 14}, token=self.dm)
        self.delete(f"/api/drawer/{ID}", token=self.dm)
        row = next(r for r in self.get("/api/copies", token=self.dm).body["copies"] if r["kind"] == "drawer")
        self.assertEqual((row["id"], row["now"], row["name"]), (ID, "gone", "Ring of Protection"), "the DM reads which thing it was")
        for who, token, more in self.readers():
            with self.subTest(who):
                res = self.ask("/api/copies", token, more)
                self.assertIn(res.status, (401, 403))
                self.tells(res)
                self.assertNotIn("counts", self.ask("/api/health", token, more).body)
                for path in ("/api/events", "/api/events?limit=0", "/api/events?own=*"):
                    self.tells(self.ask(path, token, more))
            if not more:
                answers = [self.post("/api/copies/restore", {"kind": "drawer", "id": i, "day": row["days"][0]["day"]}, token=token) for i in (ID, NOBODY)]
                self.assertEqual(len({(a.status, a.raw) for a in answers}), 1)
                self.assertIn(answers[0].status, (401, 403))
        self.assertFalse(self.file("drawer", ID).exists())
        self.assertFalse(serve.EVENT_LOG.exists(), "nothing is written in the Story of what is done to a record")
        self.assertEqual(self.post("/api/copies/restore", {"kind": "drawer", "id": ID, "day": row["days"][0]["day"]}, token=self.dm).status, 200)
        got = self.get("/api/drawer", token=self.dm).body
        self.assertEqual([(r["thing"], r["day"]) for r in got], [(TRUE, 14)], "thrown away by mistake and had back")
        self.assertEqual(self.get("/api/health", token=self.dm).body["counts"]["drawer"], 1)
        for who, token, more in self.readers():
            self.assertEqual(self.ask("/api/drawer", token, more).body, [], who)

    def test_the_rule_is_said_in_each_place_that_asks(self):
        self.assertIs(table.PLAYER_SEES["drawer"], table.redact_drawer)
        for rules in (serve.KINDS, table.SHARED_KINDS, table.HIDES_WHOLE, table.DMS_OWN, serve.COPY_KINDS):
            self.assertIn("drawer", rules)
        for profile in ({"role": "player"}, {"role": "player", "characterIds": ["ann"]}, {}, {"role": "DM"}):
            self.assertIsNone(table.redact_drawer({**RECORD, "shown": True, "public": True, "who": "party"}, profile))
        self.assertEqual([table.redact_drawer(RECORD, p) for p in (None, {"role": "dm"})], [RECORD, RECORD])


class NobodyWritesIt(Seated):
    def sent(self, i):
        """The bodies of the contract (foundry-gym/contracts/G4-artifacts.md, F7)."""
        whole, part = {"id": i, "state": "waiting", "thing": {"name": "Changed by hand"}}, {"id": i, "thing": {"name": "Changed by hand"}}
        return (("PUT", f"/api/drawer/{i}", whole), ("PUT", f"/api/drawer/{i}?changed=thing", part), ("PUT", f"/api/drawer/{i}?new=1", whole),
                ("DELETE", f"/api/drawer/{i}", None), ("DELETE", f"/api/drawer/{i}?gone=1", None))

    def test_one_refusal_whether_it_is_there_or_not(self):
        for broken in (False, True):
            if broken:
                self.file("drawer", ID).write_bytes(b"{")
            before = self.file("drawer", ID).read_bytes()
            for who, token in (("Ann", self.ann), ("Bo", self.bo), ("no seat", None), ("a wrong seat", "nonsense")):
                for here, none in zip(self.sent(ID), self.sent(NOBODY)):
                    with self.subTest(who, how=here[:2], broken=broken):
                        a, b = (self.request(m, p, body, token=token) for m, p, body in (here, none))
                        self.assertTrue(400 <= a.status < 500, a.status)
                        self.assertEqual((a.status, a.raw.replace(ID.encode(), b"")), (b.status, b.raw.replace(NOBODY.encode(), b"")))
                        self.tells(a)
            self.assertEqual(self.file("drawer", ID).read_bytes(), before)
            self.assertFalse(self.file("drawer", NOBODY).exists())

    def test_a_look_through_a_seat_writes_nothing_either(self):
        for method, path, body in self.sent(ID):
            res = self.request(method, path + ("&" if "?" in path else "?") + "as=ann", body, token=self.dm)
            self.assertTrue(400 <= res.status < 500, (method, path, res.status))
        self.assertEqual(self.disk("drawer", ID), RECORD)

    def test_the_dm_makes_changes_and_throws_away(self):
        new = {**RECORD, "id": NOBODY, "state": "waiting", "to": None, "cover": None, "veil": None}
        self.assertEqual(self.put(f"/api/drawer/{NOBODY}?new=1", new, token=self.dm).status, 200)
        self.assertEqual(self.put(f"/api/drawer/{NOBODY}?new=1", {**new, "day": 1}, token=self.dm).status, 409, "a second press")
        got = self.disk("drawer", NOBODY)
        self.assertEqual({k: v for k, v in got.items() if k != "updatedAt"}, {k: v for k, v in new.items() if k != "updatedAt"},
                         "all of it, also what a veiled thing in a pack may not have")
        self.assertEqual(self.put(f"/api/drawer/{NOBODY}?changed=state,to", {"id": NOBODY, "state": "given", "to": "ann"}, token=self.dm).status, 200)
        self.assertEqual((self.disk("drawer", NOBODY)["state"], self.disk("drawer", NOBODY)["thing"]), ("given", TRUE))
        # Two of the DM's screens: the second had not seen what the first did.
        late = self.put(f"/api/drawer/{NOBODY}?changed=state", {"id": NOBODY, "state": "shelf", "_was": {"state": "waiting"}}, token=self.dm)
        self.assertEqual((late.status, self.disk("drawer", NOBODY)["state"]), (409, "given"))
        self.assertEqual(self.delete(f"/api/drawer/{NOBODY}", token=self.dm).status, 200)
        self.assertFalse(self.file("drawer", NOBODY).exists())

    def test_only_the_dm_says_what_a_thing_is(self):
        line = {"type": "item_known", "characterId": "ann", "payload": {"was": "A grey ring", "item": "Ring of Protection", "day": 12}}
        for token in (self.ann, self.bo, None):
            for body in (line, [{"type": "journal", "characterId": "ann", "payload": {"text": "hm"}}, line]):
                self.assertIn(self.post("/api/events", body, token=token).status, (401, 403))
        self.assertFalse(serve.EVENT_LOG.exists())
        self.assertEqual(self.post("/api/events", line, token=self.dm).status, 200)
        for token in (self.ann, self.bo, self.dm):
            got = self.get("/api/events?type=item_known", token=token).body
            self.assertEqual([e["payload"] for e in got], [line["payload"]], "and then everybody reads it")


STUFFED = {**TRUE, **LOOK, "secret": "It hums at noon", "weight": "1 lb.", "properties": "Heavy", "strength": "Str 15", "stealth": "Disadvantage",
           "attuned": True, "charges": {"now": 1}, "note": "found in the well"}
PLAIN = {**LOOK, "weight": "1 lb.", "properties": "Heavy", "strength": "Str 15", "stealth": "Disadvantage", "note": "found in the well"}


class OnlyItsLook(Seated):
    """plain_veils(): the second lock, on every way into a pack."""

    def test_whoever_saves_the_hero(self):
        rope = {"id": "rope", "name": "Rope", "qty": 1, "mystery": {"kept": "as it was"}}
        for who, token in (("Ann", self.ann), ("DM", self.dm)):
            for how in ("whole", "changed"):
                with self.subTest(who, how=how):
                    self.sandbox.write_record("characters", "ann", hero("ann"))
                    if how == "whole":
                        res = self.put("/api/characters/ann", hero("ann", rope, STUFFED), token=token)
                    else:
                        res = self.put("/api/characters/ann?changed=inventory", {"id": "ann", "inventory": [rope, STUFFED]}, token=token)
                    self.assertEqual(res.status, 200, res.raw)
                    self.assertEqual(self.disk("characters", "ann")["inventory"], [rope, PLAIN])
                    # Another player opens that sheet, and so does a device without a seat.
                    for reader in (self.bo, None):
                        for path in ("/api/characters/ann", "/api/characters", "/api/characters?light=1"):
                            self.tells(self.get(path, token=reader), "grey ring", TOKEN)
                    self.assertIn("grey ring", self.get("/api/characters/ann", token=self.bo).raw.decode())
        table.close_table()
        self.assertEqual(self.put("/api/characters/ann", hero("ann", STUFFED)).status, 200)
        self.assertEqual(self.disk("characters", "ann")["inventory"], [PLAIN], "and with no table open")

    def test_a_look_keeps_no_price_field_but_its_own(self):
        """A price of the true thing on its look would say what it is. Its own, `costCp`, is what the players are told."""
        look = {**LOOK, "costCp": 1500}
        res = self.put("/api/characters/ann", hero("ann", {**look, "valueGp": 3417, "listCp": 341700, "rarity": "rare"}), token=self.ann)
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(self.disk("characters", "ann")["inventory"], [look])

    def test_a_change_of_something_else_leaves_the_pack(self):
        self.sandbox.write_record("characters", "ann", hero("ann", PLAIN))
        self.assertEqual(self.put("/api/characters/ann?changed=hp", {"id": "ann", "hp": {"max": 10, "current": 3, "temp": 0}}, token=self.ann).status, 200)
        self.assertEqual((self.disk("characters", "ann")["inventory"], self.disk("characters", "ann")["hp"]["current"]), ([PLAIN], 3))

    def test_the_party_chest_a_loot_and_a_trade(self):
        self.assertEqual(self.put("/api/chests/c", {"id": "c", "campaignId": "c", "inventory": [STUFFED], "currency": {}}, token=self.dm).status, 200)
        self.assertEqual(self.disk("chests", "c")["inventory"], [PLAIN])
        self.assertGreaterEqual(self.put("/api/chests/c", {"id": "c", "inventory": []}, token=self.ann).status, 400, "nobody else writes it")
        for reader in (self.bo, None):
            self.tells(self.get("/api/chests", token=reader), "grey ring", TOKEN)
        serve._gave.clear()
        res = self.post("/api/trade", {"act": "act-loot-1", "do": "loot", "campaign": "c", "coins": {}, "items": [STUFFED]}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        for it in self.disk("chests", "c")["inventory"]:
            self.assertLessEqual(set(it), set(table.VEIL_KEYS))
        # What an older app left in a pack is cleaned as it changes hands.
        self.sandbox.write_record("characters", "ann", hero("ann", STUFFED))
        self.post("/api/table/trading", {"how": "free"}, token=self.dm)
        t = self.post("/api/trade", {"act": "act-swap-1", "do": "offer", "from": "ann", "to": "bo", "give": {"items": [{"id": LOOK["id"], "qty": 1}]}},
                      token=self.ann).body
        if t["state"] == "open":
            t = self.post("/api/trade", {"act": "act-swap-2", "do": "yes", "trade": t["id"], "rev": t["rev"]}, token=self.bo).body
        self.assertEqual(t["state"], "done")
        got = self.disk("characters", "bo")["inventory"]
        self.assertEqual([i["veil"] for i in got], [TOKEN])
        self.assertLessEqual(set(got[0]), set(table.VEIL_KEYS))
        for reader in (self.ann, self.bo, None):
            self.tells(self.get("/api/trades", token=reader), "grey ring")
            self.assertNotIn(TOKEN.encode(), self.get("/api/trades", token=reader).raw, "a trade has no token to match by")

    def test_odd_shapes(self):
        thing = {"id": "x", "name": "Ring", "effects": [1], "rarity": "rare"}
        for odd in (None, "", 7, True, [TOKEN], {"a": 1}, False, 0):
            got = table.plain_veils({"inventory": [{**thing, "veil": odd}]})
            self.assertEqual(got, {"inventory": [thing]}, f"{odd!r} hides nothing, and nothing is lost by it")
        for whole in ({"inventory": None}, {"inventory": "x"}, {"inventory": {"veil": TOKEN}}, {}, {"inventory": []}, None, 7, [STUFFED]):
            self.assertEqual(table.plain_veils(copy.deepcopy(whole)), whole)
        self.assertEqual(table.plain_veils({"inventory": [None, 7, "veil", ["veil"]]}), {"inventory": [None, 7, "veil", ["veil"]]})
        self.assertEqual(table.plain_veils({"inventory": [{"veil": TOKEN, "name": {"en": "Ring of Protection"}, "text": ["x"], "qty": None, "costCp": 1.5}]}),
                         {"inventory": [{"veil": TOKEN, "qty": None, "costCp": 1.5}]}, "a word, a number, yes or no, or nothing")
        mine = {"id": "ann", "inventory": [dict(STUFFED)], "name": "Ann"}
        kept = copy.deepcopy(mine)
        self.assertEqual(table.plain_veils(mine), {"id": "ann", "inventory": [PLAIN], "name": "Ann"})
        self.assertEqual(mine, kept, "what was handed in is not touched")

    def test_a_hero_nobody_could_open_is_refused_as_before(self):
        for bad in ({"inventory": [None]}, {"inventory": "x"}, {"hp": "x", "inventory": [STUFFED]}):
            res = self.put("/api/characters/ann", {**hero("ann"), **bad}, token=self.ann)
            if res.status != 200:
                self.assertEqual(res.status, 400)
                self.assertIn("cannot be read", res.body["error"])
                self.assertEqual(self.disk("characters", "ann"), hero("ann"))
        self.assertEqual(self.put("/api/characters/ann", {**hero("ann"), "inventory": "x"}, token=self.ann).status, 400)

    def test_a_look_that_bears_a_books_name_adds_nothing(self):
        """The server reckons what is worn by the name, so a look called after a real thing would show by the numbers."""
        rules, books = data("item-effects.json")["items"], {m["id"]: m for m in data("compendium/magic-items.json")}
        for key, effects in rules.items():
            if any(e["type"] in ("ability_set", "ability_increase") for e in effects):
                with self.subTest(key):
                    look = {**LOOK, "name": books[key]["name"], "equipped": True}
                    self.assertEqual(giving.worn_rules({"inventory": [look]}), [], "it asks to be attuned to, and a look never is")

    def test_both_languages_have_one_list(self):
        src = (ROOT / "app/core/veil.js").read_text(encoding="utf-8")
        ours = re.findall(r"'(\w+)'", re.search(r"VEIL_KEYS = \[(.*?)\]", src, re.S).group(1))
        self.assertEqual(ours, list(table.VEIL_KEYS))
        self.assertEqual((len(set(ours)), "attuned" in ours, "effects" in ours), (18, False, False))


MADE = {"key": "k3v9-thing", "name": "Longsword of the Tides", "kind": "magic", "base": "Longsword", "rarity": "rare", "attunement": True, "bonus": 1,
        "effects": [{"type": "save_bonus", "value": 1}], "text": "Salt water runs off it.", "made": {"seed": 7}, "priceCp": 420000, "qty": 1}


class OffTheShelf(Seated):
    """A made thing goes through the counter's check like any other."""

    def setUp(self):
        super().setUp()
        self.shop = {"id": "s1", "name": "Wick's", "campaignId": "c", "standing": 0, "stock": [MADE, {**MADE, "key": "p0q1-thing", "reserve": True}]}
        self.sandbox.write_record("shops", "s1", self.shop)

    def buy(self, key, who="ann", price=420000, token=None):
        return self.post("/api/events", {"type": "purchase", "characterId": who, "payload": {
            "shopId": "s1", "stockKey": key, "priceCp": price, "item": "x"}}, token=token or self.ann).status

    def test_bought_kept_for_friends_taken_off_and_for_another(self):
        self.assertEqual(self.buy("k3v9-thing"), 200)
        self.assertEqual(self.buy("k3v9-thing", who="bo"), 403, "for another player's hero")
        self.assertEqual(self.buy("p0q1-thing"), 403, "kept for friends")
        self.assertEqual(self.buy("k3v9-thing", price=420000 * 50), 403)
        self.sandbox.write_record("shops", "s1", {**self.shop, "standing": 2})
        self.assertEqual(self.buy("p0q1-thing"), 200)
        self.sandbox.write_record("shops", "s1", {**self.shop, "stock": self.shop["stock"][1:]})
        self.assertEqual(self.buy("k3v9-thing"), 403, "taken off the shelf")
        seen = self.get("/api/shops/s1", token=self.ann).body["stock"]
        self.assertNotIn("p0q1-thing", json.dumps(seen))


VEIL = """
const veil = await import(app + 'core/veil.js');
const db = await import(app + 'core/db.js');
const equipment = await read('compendium/equipment.json');
const say = (x) => console.log(JSON.stringify(x));
const ring = { name: 'Ring of Tides', kind: 'magic', rarity: 'rare', text: 'It pulls at the sea.', attunement: true, effects: [{ type: 'ac_bonus', value: 1 }],
  costCp: 500000, listCp: 500000, someday: 'a field nobody has heard of' };
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheLook(unittest.TestCase):
    def rules(self, script):
        return ask(VEIL + script)

    def test_the_entry_is_made_of_the_look(self):
        got = self.rules("""
          const of = (base, more = {}, cover = { name: '  A grey   ring ', text: ' Cold. ' }) => veil.veiledEntry({ ...ring, ...more, ...(base ? { base } : {}) }, cover, equipment, 'u-1');
          say([of(null), of(null, {}, { name: 'A ring' }), of('Longsword', { damage: '9d9 Force', weight: 'none' }), of('Plate Armor', { stealth: '--', strength: 'Str 1' }),
            of('Padded Armor'), of('Shield'), of('Leather Armor', { stealth: 'Disadvantage' }), of('Nothing of the kind'),
            [of(null).id === of(null).id]]);""")
        bare, wordless, sword, plate, padded, shield, leather, none, same = got
        self.assertEqual({k: v for k, v in bare.items() if k != "id"},
                         {"name": "A grey ring", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0, "text": "Cold.", "veil": "u-1"})
        self.assertNotIn("text", wordless)
        self.assertEqual({k: v for k, v in none.items() if k != "id"}, {k: v for k, v in bare.items() if k != "id"})
        for row in got[:-1]:
            self.assertLessEqual(set(row), set(table.VEIL_KEYS), "and never one of the thing's own, whatever it is called")
            self.assertNotIn("Tides", json.dumps(row))
        book = {r["name"]: r for k in ("weapons", "armor") for r in data("compendium/equipment.json")[k]}
        for row, name in ((sword, "Longsword"), (plate, "Plate Armor"), (padded, "Padded Armor"), (shield, "Shield"), (leather, "Leather Armor")):
            with self.subTest(name):
                self.assertEqual((row["base"], row["costCp"], row["weight"]), (name, book[name]["costCp"], book[name]["weight"]))
                for key in ("damage", "properties", "mastery", "ac", "category", "kind"):
                    self.assertEqual(row.get(key), book[name].get(key), key)
        self.assertEqual([(r.get("strength"), r.get("stealth")) for r in (sword, plate, padded, shield, leather)],
                         [(None, None), ("Str 15", "Disadvantage"), (None, "Disadvantage"), (None, None), (None, None)], "the base's and never the thing's")
        self.assertEqual(same, [False])

    def test_a_cover_that_will_not_do(self):
        got = self.rules("""
          const p = (cover, thing = ring) => veil.coverProblems(thing, cover);
          say([p({ name: 'A grey ring', text: '' }), p({ name: 'A grey ring' }), p({ name: '' }), p({ name: '???' }), p({ name: 'x'.repeat(80) }), p({ name: 'x'.repeat(81) }),
            p({ name: 'A ring', text: 'y'.repeat(600) }), p({ name: 'A ring', text: 'y'.repeat(601) }), p({ name: 'A ring', text: 7 }),
            p({ name: 'The RING, of-tides!' }), p({ name: 'A ring', text: 'They call it the ring of tides here.' }), p({ name: 'A ring of tidesong' }),
            p({ name: 'Flame tongue' }, { ...ring, name: 'Longsword +1', magic: 'Flame Tongue' }), p({ name: 'A cord' }, { name: 'Rope', kind: 'gear' }),
            p(null), p({ name: 'Rope' }, { name: 'Rope', kind: 'gear' }), Object.keys(veil.COVER_WORDS)]);""")
        self.assertEqual(got, [[], [], ["name"], ["name"], [], ["name"], [], ["text"], ["text"], ["tells"], ["tells"], [], ["tells"], ["plain"],
                               ["name"], ["plain", "tells"], ["plain", "name", "text", "tells", "worth"]])

    def test_a_look_is_worth_what_the_dm_says(self):
        got = self.rules("""
          const of = (cover, more = {}) => veil.veiledEntry({ ...ring, ...more }, { name: 'A grey ring', ...cover }, equipment, 'u-1').costCp;
          const sword = { base: 'Longsword' };
          say([of({ worthCp: 5000 }), of({}), of({ worthCp: 5000 }, sword), of({}, sword), of({ worthCp: 0 }, sword), of({ worthCp: 1.5 }, sword),
            veil.tidyCover({ name: ' a ', worthCp: 250 }), veil.tidyCover({ name: 'a', worthCp: -1 }), veil.tidyCover({ name: 'a' })]);""")
        base = next(r for r in data("compendium/equipment.json")["weapons"] if r["name"] == "Longsword")["costCp"]
        self.assertEqual(got[:6], [5000, 0, 5000, base, 0, base])
        self.assertEqual(got[6:], [{"name": "a", "text": "", "worthCp": 250}, {"name": "a", "text": ""}, {"name": "a", "text": ""}])

    def test_a_worth_that_will_not_do(self):
        got = self.rules("""
          say([-1, 1.5, 'ten', '250', NaN, 100000001, 250, 0, 100000000, undefined, null].map((worthCp) => veil.coverProblems(ring, { name: 'A grey ring', worthCp })));""")
        self.assertEqual(got, [["worth"]] * 6 + [[]] * 5)

    def test_sold_as_reads_the_newest_sale_of_that_token(self):
        got = self.rules("""
          const { soldAs } = await import(app + 'modes/dm/drawer.js');
          const sale = (veil, price, more = {}) => ({ type: 'sale', payload: { item: 'A grey ring', price, veil, ...more } });
          const rec = { veil: 'u-1' };
          say([soldAs(rec, []), soldAs(rec, null), soldAs(rec, [sale('u-2', '9 GP'), { type: 'sale' }, { type: 'purchase', payload: { veil: 'u-1' } }]),
            soldAs(rec, [sale('u-1', '9 GP', { day: 3 }), sale('u-1', '7 GP', { day: 5, vendor: "Wick's" }), sale('u-2', '1 GP')]), soldAs(rec, [sale('u-1', '9 GP')]),
            soldAs({ veil: null }, [{ type: 'sale', payload: { item: 'Rope', veil: null } }])]);""")
        self.assertEqual(got, [None, None, None, {"price": "7 GP", "day": 5, "vendor": "Wick's"}, {"price": "9 GP", "day": None, "vendor": None}, None])

    def test_said_in_its_place(self):
        got = self.rules("""
          const look = { id: 'a', name: 'A grey ring', kind: 'gear', qty: 2, equipped: true, text: 'Cold.', costCp: 0, note: 'from the well', veil: 'u-1' };
          const rec = { state: 'veiled', veil: 'u-1', cover: { name: 'A grey ring', text: 'Cold.' }, thing: { ...ring, veil: 'u-9', attuned: true, note: 'DM: cursed' } };
          const h = { id: 'ann', inventory: [{ id: 'r', name: 'Rope' }, look, { ...look, id: 'b', veil: 'u-2' }, null, { ...look, id: 'c', qty: 'x', equipped: 'yes', note: undefined }] };
          const was = JSON.stringify(h);
          const { character, said } = veil.sayWhatItIs(h, rec);
          const same = [{ ...rec, state: 'given' }, { ...rec, veil: null }, { ...rec, veil: 'u-7' }, { ...rec, thing: null }, null].map((r) => veil.sayWhatItIs(h, r).character === h);
          rec.thing.effects[0].value = 9;
          say([said, character.inventory, same, JSON.stringify(h) === was, veil.sayWhatItIs({ inventory: 'x' }, rec), veil.sayWhatItIs(character, { ...rec, state: 'known' }).said]);""")
        true = {"name": "Ring of Tides", "kind": "magic", "rarity": "rare", "text": "It pulls at the sea.", "attunement": True,
                "effects": [{"type": "ac_bonus", "value": 1}], "costCp": 500000, "listCp": 500000, "someday": "a field nobody has heard of"}
        self.assertEqual(got[0], ["a", "c"])
        self.assertEqual(got[1][1], {**true, "id": "a", "qty": 2, "equipped": True, "note": "from the well"}, "in its place, and the holder's own note stays")
        self.assertEqual(got[1][4], {**true, "id": "c", "qty": 1, "equipped": False})
        self.assertEqual((got[1][0]["name"], got[1][2]["veil"], got[1][3]), ("Rope", "u-2", None))
        self.assertEqual(got[2:], [[True] * 5, True, {"character": {"inventory": "x"}, "said": []}, []])

    def test_the_line_in_the_story(self):
        got = self.rules("""
          const events = await import(app + 'core/events.js');
          const rec = { cover: { name: 'A grey ring' }, thing: ring };
          say([[12, '3', 2.5, null, undefined].map((day) => veil.itemKnownEvent('ann', rec, { id: 'c', day })), veil.itemKnownEvent(undefined, rec, null),
            events.describe('item_known', { was: 'A grey ring', item: 'Ring of Tides' }), events.describe('item_known', {})]);""")
        line = {"type": "item_known", "characterId": "ann", "payload": {"was": "A grey ring", "item": "Ring of Tides"}}
        self.assertEqual(got[0], [{**line, "payload": {**line["payload"], "day": 12}}, *[line] * 4], "a day that is no whole number is no day")
        self.assertEqual(got[1], {**line, "characterId": None})
        self.assertIn("A grey ring is Ring of Tides", got[2])
        self.assertIsInstance(got[3], str)

    def test_a_look_does_nothing_on_the_sheet(self):
        """Whatever it is called, and whatever an older app left on it."""
        got = self.rules("""
          const items = await import(app + 'core/items.js'); const charges = await import(app + 'core/charges.js');
          const magic = await import(app + 'modes/shop/magic.js'); const { describeItem } = await import(app + 'modes/shop/describe.js');
          const { itemKey } = items;
          const out = {};
          const look = (name) => ({ id: 'i', name, kind: 'gear', qty: 1, equipped: true, veil: 'u-1' });
          const books = await read('compendium/magic-items.json');
          out.counted = books.filter((m) => items.wornEffects({ inventory: [look(m.name)] }).some((w) => w.counted || w.effects.length)).map((m) => m.id);
          out.asks = books.filter((m) => items.needsAttunement(look(m.name))).map((m) => m.id);
          out.charges = books.filter((m) => charges.chargeSpec(look(m.name)) || charges.consumable(look(m.name))).map((m) => m.id);
          const true_ = (m) => ({ ...look(m.name), kind: 'magic', attunement: m.attunement, attuned: true, veil: undefined });
          out.all = [books.filter((m) => items.wornEffects({ inventory: [true_(m)] }).some((w) => w.counted)).length,
            books.filter((m) => charges.chargeSpec(true_(m)) || charges.consumable(true_(m))).length];
          const two = [{ ...true_(books.find((m) => m.id === 'cloak-of-protection')), id: 'real' }, { ...look('Cloak of Protection'), id: 'look' }];
          out.two = items.wornEffects({ inventory: two }).map((w) => [w.from, w.counted]);
          const say_ = (item) => { const d = describeItem(item, { equipment, items: books }); return [...d.facts, d.text]; };
          out.facts = [{ ...look('Cloak of Protection'), kind: 'magic' }, look('Rope'), { ...look('A stiff coat'), base: 'Plate Armor', strength: 'Str 15', stealth: 'Disadvantage' }].map(say_);
          out.true_ = [{ ...look('Cloak of Protection'), kind: 'magic', veil: undefined }, { ...look('Rope'), veil: undefined }].map(say_);
          // A made armour says what its own maker wrote, and an old entry what its base says.
          out.needs = [{ name: 'A', base: 'Plate Armor', strength: 'Str 11' }, { name: 'B', base: 'Plate Armor' }].map((i) => say_(i).filter((f) => /^Needs Str/.test(f)));
          out.recipe = books.filter((m) => magic.unmade({ ...look(m.name), kind: 'magic' }, { equipment, items: books })).length;
          out.recipes = books.filter((m) => magic.unmade(true_(m), { equipment, items: books })).length;
          out.line = items.countedWords({ inventory: two });
          say(out);""")
        self.assertEqual((got["counted"], got["asks"], got["charges"]), ([], [], []))
        self.assertTrue(all(n > 10 for n in got["all"]), "and without the veil they do")
        self.assertEqual(sorted(got["two"]), [[["look"], False], [["real"], True]], "a look beside the true one takes nothing from it")
        cloak, rope, coat = got["facts"]
        self.assertEqual((cloak, rope), (["Nobody has said what this is", "Magic item", ""], ["Nobody has said what this is", ""]))
        self.assertEqual([f[0] for f in got["facts"]], ["Nobody has said what this is"] * 3)
        self.assertNotIn("saving throws", json.dumps(got["facts"]))
        self.assertIn("Needs Str 15", coat)
        self.assertIn("Disadvantage on Stealth", coat)
        self.assertIn("saving throws", got["true_"][0][-1], "and without the veil the book is read")
        self.assertGreater(len(got["true_"][1][-1]) + len(got["true_"][1]), 2)
        self.assertEqual(got["needs"], [["Needs Str 11"], ["Needs Str 15"]])
        self.assertEqual((got["recipe"], got["recipes"] > 10), (0, True))
        self.assertEqual(list(got["line"]), ["real"], "the pack says of the true one that it counts, and of the look nothing")

    def test_older_backups_are_read_and_a_drawer_goes_round_whole(self):
        got = self.rules("""
          globalThis.localStorage = globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
          const t = await import(app + 'core/transfer.js');
          const out = [];
          for (const version of [1, 2, 3, 4, t.BACKUP_VERSION + 1]) {
            const file = t.readFile(JSON.stringify({ format: 'toon-anvil-backup', version, records: { characters: [{ id: 'ann', name: 'Ann', abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 }, classes: [{ class: 'fighter', level: 1 }], inventory: [{ id: 'r', name: 'Rope' }] }],
              ...(version > 2 ? { chests: [{ id: 'c', inventory: [] }] } : {}) }, events: [] }));
            out.push(file.error ? file.error : Object.entries(file.records).filter(([, r]) => r.length).map(([k, r]) => [k, r.length]));
          }
          const rec = { id: 'mk-1', campaignId: 'c', state: 'veiled', thing: ring, cover: { name: 'A grey ring' }, veil: 'u-1' };
          const store = new db.MemoryAdapter(); await store.put('drawer', { ...rec });
          const file = await t.makeBackup(store);
          const into = new db.MemoryAdapter();
          await t.restore(into, await t.planRestore(into, t.readFile(JSON.stringify(file))));
          const { updatedAt, ...back } = await into.get('drawer', 'mk-1');
          say([out, file.version, back, rec]);""")
        self.assertEqual(got[0][:4], [[["characters", 1]], [["characters", 1]], [["characters", 1], ["chests", 1]], [["characters", 1], ["chests", 1]]], got[0][4])
        self.assertIn("newer", got[0][4])
        self.assertEqual((got[1], got[2]), (4, got[3]))


class OnTheScreen(Screens):
    def test_find_does_not_read_the_book_for_a_look(self):
        """A look may bear a real thing's name. "In your pack" says no more of it than the pack does."""
        look = {**LOOK, "name": "Ring of Protection", "text": ""}
        true = {"id": "cloak", "name": "Cloak of Protection", "kind": "magic", "qty": 1, "attunement": True}
        self.keep("characters", {**self.disk("characters", "kim"), "inventory": [look, true]})
        page = self.open("sheet")
        got = page.evaluate("""async () => { const { openFinds } = await import('/ui/find-data.js');
          const finds = openFinds(() => {});
          for (let n = 0; n < 200; n += 1) {
            const mine = finds.finder.of('items').filter((r) => /In your pack/.test(r.about));
            if (mine.length === 2) return mine.map((r) => [r.name, r.text]).sort();
            await new Promise((r) => setTimeout(r, 50));
          }
          return JSON.stringify(finds.finder.of('items')).slice(0, 900); }""")
        self.assertIsInstance(got, list, got)
        self.assertEqual(got[1], ["Ring of Protection", ""])
        self.assertTrue(got[0][1], "and the thing that is known has its words")


class AnOlderStore(Screens):
    def test_a_browser_store_of_the_last_version_opens_with_nothing_lost(self):
        """Version 4 is 3.7.0's to 3.10.0's. It has no drawer in it."""
        page = self.page(role="player", last="far")
        page.goto(f"{self.base}/manifest.webmanifest")
        page.evaluate("""() => new Promise((done, bad) => {
          localStorage.setItem('toonanvil.dataSource', 'local');
          const kinds = ['characters', 'campaigns', 'homebrew', 'npcs', 'pages', 'preps', 'shops', 'maps', 'encounters', 'trades', 'chests',
            'custom-monsters', 'custom-items', 'custom-spells', 'profiles'];
          const req = indexedDB.open('toon-anvil', 4);
          req.onupgradeneeded = () => {
            for (const k of kinds) req.result.createObjectStore(k, { keyPath: 'id' });
            const ev = req.result.createObjectStore('events', { keyPath: 'seq', autoIncrement: true });
            for (const i of ['characterId', 'campaignId', 'ts']) ev.createIndex(i, i);
          };
          req.onsuccess = () => {
            const t = req.result.transaction([...kinds, 'events'], 'readwrite');
            for (const k of kinds) t.objectStore(k).put({ id: 'far', name: `One of ${k}`, inventory: [{ id: 'r', name: 'Rope' }] });
            t.objectStore('events').add({ id: 'e1', type: 'roll', characterId: 'far', campaignId: 'far', ts: '2026-12-01T10:00:00.000Z' });
            t.oncomplete = () => { req.result.close(); done(); }; };
          req.onerror = () => bad(req.error); })""")
        got = page.evaluate("""async () => { const { db, KINDS, initDb } = await import('/core/db.js'); await initDb();
          const names = {}; for (const k of KINDS) names[k] = (await db.list(k)).map((r) => r.name);
          await db.put('drawer', { id: 'mk-1', thing: { name: 'A' } });
          return [db.mode, names, (await db.queryEvents({})).map((e) => e.id), (await db.list('drawer')).map((r) => r.id)]; }""")
        new = ("drawer", "scenes", "rules-dm", "rule-counts", "realms")
        kinds = serve.KINDS - set(new)
        self.assertEqual(got, ["local", {**{k: [f"One of {k}"] for k in kinds}, **{k: [] for k in new}}, ["e1"], ["mk-1"]])

    def test_and_one_from_before_there_were_talks(self):
        """3.11 made the store at 5. It opens at 7 with a place for talks, and all that was in it."""
        page = self.page(role="dm")
        page.goto(f"{self.base}/manifest.webmanifest")
        new = ("scenes", "rules-dm", "rule-counts")
        old = sorted(serve.KINDS - set(new))
        page.evaluate("""(kinds) => new Promise((done, bad) => {
          localStorage.setItem('toonanvil.dataSource', 'local');
          const req = indexedDB.open('toon-anvil', 5);
          req.onupgradeneeded = () => {
            for (const k of kinds) req.result.createObjectStore(k, { keyPath: 'id' });
            const ev = req.result.createObjectStore('events', { keyPath: 'seq', autoIncrement: true });
            for (const i of ['characterId', 'campaignId', 'ts']) ev.createIndex(i, i);
          };
          req.onsuccess = () => {
            const t = req.result.transaction([...kinds, 'events'], 'readwrite');
            for (const k of kinds) t.objectStore(k).put({ id: 'far', name: `One of ${k}` });
            t.objectStore('events').add({ id: 'e1', type: 'roll', characterId: 'far', campaignId: 'far', ts: '2026-12-01T10:00:00.000Z' });
            t.oncomplete = () => { req.result.close(); done(); }; };
          req.onerror = () => bad(req.error); })""", old)
        got = page.evaluate("""async () => { const { db, KINDS, initDb } = await import('/core/db.js'); await initDb();
          const names = {}; for (const k of KINDS) names[k] = (await db.list(k)).map((r) => r.name);
          const { newScene } = await import('/core/scenes.js'); const scene = newScene({ title: 'At the mill' });
          const made = [await db.add('scenes', scene), await db.add('scenes', { ...scene, title: 'Twice' })];
          return [db.mode, names, (await db.queryEvents({})).map((e) => e.id), made.map((m) => [m.made, m.record.title])]; }""")
        self.assertEqual(got, ["local", {**{k: [f"One of {k}"] for k in old}, **{k: [] for k in new}}, ["e1"], [[True, "At the mill"], [False, "At the mill"]]])


if __name__ == "__main__":
    unittest.main()
