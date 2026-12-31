"""The second secrets review of 3.5: what a count, a number, the time an answer
takes or a badly typed link told a player. All by hand, on the routes."""
from __future__ import annotations

import http.client
import json
import random
import re
import threading
import time
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import serve, table
from tests.test_link import hero
from tests.test_private import Seated
from tests.test_reveal import page, part
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

VEX = "[Baron Vex](people/npc-baron-vex)"
ILSE = "[Old name](people/npc-ilse)"


def pace() -> float:
    """How much slower this machine is than the one the limit was set on: never under 1, and 3 at most."""
    best = 9.0
    for _ in range(3):
        at = time.perf_counter()
        for i in range(60000):
            len(re.sub("[aeiou]", "-", f"some words {i}"))
        best = min(best, time.perf_counter() - at)
    return min(3.0, max(1.0, best / .065))


SOON = 1.5 * pace()  # seconds, on a machine that is doing other things as well


def world(i, kind, **payload):
    return {"id": f"w{i}", "ts": f"2026-12-24T13:00:{i:02d}.000Z", "type": kind, "cat": "world",
            "campaignId": "camp-x", "payload": payload}


def roll(i):
    return {"id": f"r{i}", "ts": f"2026-12-24T12:00:{i:02d}.000Z", "type": "roll", "characterId": "ann", "payload": {}}


class Base(Seated):
    def file(self, kind="pages", rec=None, **more):
        rec = rec or page(**more)
        self.assertEqual(self.put(f"/api/{kind}/{rec['id']}", rec, token=self.dm).status, 200)

    def log(self, *events, token=None):
        res = self.post("/api/events", list(events), token=token or self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def setUp(self):
        super().setUp()
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False})
        self.sandbox.write_record("npcs", "npc-ilse", {"id": "npc-ilse", "name": "Ilse", "shown": True})

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))


class ASaveThatIsRefused(Base):
    """Nothing of a record is looked at before it is known who may write there."""

    def test_the_file_is_not_opened(self):
        self.sandbox.write_record("npcs", "npc-baron-vex", {"id": "npc-baron-vex", "name": "Baron Vex", "shown": False,
                                                            "want": VEX})
        read = []
        real = serve.read_record

        def reads(path, *a, **kw):
            read.append(path.parent.name)
            return real(path, *a, **kw)
        with mock.patch.object(serve, "read_record", reads), \
                mock.patch.object(serve.Handler, "_is_local", lambda h: False):
            for token, status in ((self.ann, 403), (None, 401)):
                for kind in sorted(table.SHARED_KINDS):
                    said = set()
                    for rid in ("npc-baron-vex", "npc-nobody"):
                        for query in ("", "?changed=want", "?new=1"):
                            res = self.put(f"/api/{kind}/{rid}{query}", {"want": "x " * 50, "_was": {"want": "y"}}, token=token)
                            self.assertEqual(res.status, status)
                            said.add(res.raw)
                        res = self.request("DELETE", f"/api/{kind}/{rid}", token=token)
                        self.assertEqual(res.status, status)
                        said.add(res.raw)
                    self.assertEqual(len(said), 1, "one answer, there or not")
        self.assertEqual([k for k in read if k in table.SHARED_KINDS], [])

    def test_a_hidden_record_is_not_read_to_say_it_is_not_there(self):
        self.file(rec=page("pg-big", False))
        self.file("maps", {"id": "map-big", "name": "Crypt", "shown": False, "pins": []})
        asks = [("npcs", "npc-baron-vex"), ("pages", "pg-big"), ("maps", "map-big")]
        for kind, rid in asks:
            self.get(f"/api/{kind}/{rid}", token=self.ann)            # once after each save it is
        # Never saved again, so whatever is remembered of them stands.
        real, opened = serve.read_record, []

        def reads(path, *a, **kw):
            opened.append(path.stem)
            return real(path, *a, **kw)
        with mock.patch.object(serve, "read_record", reads), mock.patch.object(table, "read_record", reads):
            for kind, rid in asks:
                got, none = (self.get(f"/api/{kind}/{x}", token=self.ann) for x in (rid, "x-none"))
                self.assertEqual((got.status, got.raw), (404, none.raw))
        self.assertEqual([o for o in opened if o in dict(map(reversed, asks))], [])

    def test_somebody_elses_hero_is_not_compared(self):
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "notes": VEX})
        with mock.patch.object(serve, "links_put_back", side_effect=AssertionError("compared")):
            self.assertEqual(self.put("/api/characters/ann", {"notes": "x"}, token=self.bo).status, 403)


class LinksInALongText(Base):
    def save(self, was, now, **more):
        """What is stored, after Ann saves `now` over `was`."""
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "notes": was})
        self.asked = self.put("/api/characters/ann?changed=notes", {"notes": now, **more}, token=self.ann)
        return self.disk("characters", "ann")["notes"]

    def test_no_text_holds_everybody_up(self):
        few = [f"w{i}" for i in range(120)]
        r = random.Random(1)
        mixed = " ".join(r.choice(few) for _ in range(30000))
        ilse = "[Ilse](people/npc-ilse)"
        for name, was, now in (
                ("glued", (ilse + " x ") * 7000, "aIlsea" * 30000),
                ("other order", VEX + " " + " ".join(few * 160), "..." + " " + " ".join(few[::-1] * 160)),
                ("three words", VEX + " a b c" * 9000, " c b a" * 9000 + " ..."),
                ("by lines", VEX + "\n" + "\n".join(few * 160), "\n".join(few[::-1] * 160) + "\n..."),
                ("mixed", mixed[:60000] + VEX + mixed[60000:], mixed[70000:] + " ... " + mixed[:60000]),
                ("many links", " ".join(few) + (VEX + " x ") * 5000, "z " + "... y " * 5000 + "k")):
            with self.subTest(name):
                self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "notes": was})
                took = []

                def go(now=now):
                    c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=100)
                    at = time.monotonic()
                    c.request("PUT", "/api/characters/ann?changed=notes", body=json.dumps({"notes": now}),
                              headers={"X-Toon-Token": self.ann, "Content-Type": "application/json"})
                    took.append((c.getresponse().status, time.monotonic() - at))
                    c.close()
                t = threading.Thread(target=go)
                t.start()
                time.sleep(.05)
                at = time.monotonic()
                self.assertEqual(self.put("/api/npcs/npc-z", {"name": "Z"}, token=self.dm).status, 200)
                waited = time.monotonic() - at
                t.join()
                self.assertEqual(took[0][0], 200)
                self.assertLess(max(took[0][1], waited), SOON)
                kept = self.disk("characters", "ann")["notes"]
                self.assertEqual(kept.count(VEX), was.count(VEX), "not one is lost")

    def test_nor_do_many_texts(self):
        long = "[Ilse](people/npc-ilse) x " * 7000
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "traits": [long]})
        for traits in (["aIlsea"] * 60000, ["Ilse"] * 60000, ["q"] * 90000, [[]] * 200000):
            took = []
            while not took or (min(took) >= SOON and len(took) < 3):     # what is slow by itself is slow each time
                self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "traits": [long]})
                at = time.monotonic()
                res = self.put("/api/characters/ann?changed=traits", {"traits": traits}, token=self.ann)
                took.append(time.monotonic() - at)
            self.assertLess(min(took), SOON, took)
            if traits[0] in ("q", "Ilse"):            # that text was taken out, and that is allowed
                self.assertEqual(res.status, 200)
                self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "traits": [long]})
                continue
            self.assertEqual(res.status, 413)
            self.assertEqual(self.disk("characters", "ann")["traits"], [long])

    def test_many_texts_share_the_time(self):
        few = [f"w{i}" for i in range(3)]
        mine = [{"id": f"i{n}", "note": VEX + " " + " ".join(few * 30) + f" {n}"} for n in range(300)]
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "inventory": mine})
        now = [{"id": f"i{n}", "note": f"{n} " + " ".join(few[::-1] * 30) + " ..."} for n in range(300)]
        at = time.monotonic()
        self.assertEqual(self.put("/api/characters/ann?changed=inventory", {"inventory": now}, token=self.ann).status, 200)
        self.assertLess(time.monotonic() - at, SOON)
        self.assertTrue(all(VEX in i["note"] for i in self.disk("characters", "ann")["inventory"]))

    def test_a_link_goes_only_when_its_word_does(self):
        for was, now, then in (
                (f"One {VEX} two. Three {ILSE} four five six.", "Three Ilse four five six. One ... two.",
                 f"Three {ILSE} four five six. One {VEX} two."),                               # turned round
                (f"Wait... then {VEX} came.", "Wait... then nobody came.", "Wait... then nobody came."),
                (f"Al {VEX}", "All ...", f"All {VEX}"),
                (f"{VEX}{VEX} x", "y ... x", f"y {VEX} x")):
            with self.subTest(now):
                self.assertEqual(self.save(was, now), then)
                self.assertNotIn(b"Vex", self.asked.raw)

    def test_a_line_changed_and_moved_keeps_its_link(self):
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "traits": [f"Hates {VEX} a lot", "Brave"]})
        self.put("/api/characters/ann?changed=traits", {"traits": ["Shy", "Quick", "Hates ... a lot, still"]}, token=self.ann)
        self.assertEqual(self.disk("characters", "ann")["traits"], ["Shy", "Quick", f"Hates {VEX} a lot, still"])

    def test_past_the_bound_nothing_is_lost_or_shown(self):
        was = f"{VEX} " + "a b " * 10
        res = self.save(was, "b a " * 60000 + "...")
        self.assertEqual(self.asked.status, 413)
        self.assertEqual(res, was, "what was there is still there")
        self.assertNotIn(b"Vex", self.asked.raw)
        # Nor can a hero be made that everybody has to wait for.
        for field in ("notes", "more"):
            res = self.put(f"/api/characters/ann?changed={field}", {field: "[x](people/npc-ilse) " * 11000}, token=self.ann)
            self.assertEqual(res.status, 413)
            # And nothing else in it is so big that writing it holds everybody up.
            for much in ("x" * 1_000_001, [[1]] * 190_000):
                at = time.monotonic()
                self.assertEqual(self.put(f"/api/characters/ann?changed={field}", {field: much}, token=self.ann).status, 413)
                self.assertLess(time.monotonic() - at, SOON)
        self.assertEqual(self.disk("characters", "ann")["notes"], was)
        # One the DM wrote so long can still be hit.
        long = VEX + " word" * 50000
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "notes": long})
        self.assertEqual(self.put("/api/characters/ann?changed=hp", {"hp": {"current": 2}}, token=self.ann).status, 200)
        mine = self.get("/api/characters/ann", token=self.ann).body
        self.assertEqual(self.put("/api/characters/ann", mine, token=self.ann).status, 200)
        self.assertEqual(self.disk("characters", "ann")["notes"], long)


class ALinkInALink(Base):
    HID = ("Vex", "npc-", "](")

    def reads(self, text):
        self.file(shown=True, parts=[part("pt-a", text, "party")])
        return self.get("/api/pages/pg-x", token=self.ann).body["parts"][0]["text"]

    def test_nothing_of_either(self):
        for text, then in (
                ("A [see [Ilse](people/npc-ilse) now](people/npc-baron-vex) b", "A ... b"),
                ("A [see [Baron Vex](people/npc-baron-vex) now](people/npc-ilse) b", "A ... b"),
                ("[a [b [c](people/npc-baron-vex)](pages/x)](people/npc-baron-vex)!", "...!"),
                ("[Baron [the old] Vex](people/npc-baron-vex)", "..."),
                ("[[Baron Vex]](people/npc-baron-vex)", "..."),
                (f"[{ILSE}]", "[Ilse]"),
                (f"[see {VEX} now", "[see ... now"),
                (f"{ILSE}] and [x] {ILSE}", "Ilse] and [x] Ilse"),
                ("Hello.\nBaron Vex](people/npc-baron-vex) b", "Hello.\n... b"),
                ("[Baron\nVex](people/npc-baron-vex) b", "... b"),
                ('[Baron Vex](people/npc-baron-vex "the baron") b', "... b"),
                ("[Baron Vex]( People/npc-baron-vex) b", "... b"),
                ("[Baron Vex](people/npc-baron-vex b", "... b"),
                ("[Baron Vex](people/[Ilse](people/npc-ilse)", "..."),
                ("[a](https://b.c/d) [ ] [x] (people/ab)", "[a](https://b.c/d) [ ] [x] (people/ab)")):
            with self.subTest(text):
                got = self.reads(text)
                self.assertEqual(got, then)
                if "https" not in text:
                    self.assertFalse([h for h in self.HID if h in got])

    def test_a_player_cannot_put_one_round_the_dms(self):
        self.sandbox.write_record("characters", "ann", {**hero("ann", "Ann"), "notes": f"Owes {VEX} money"})
        for now in ("Owes [x ...](people/npc-ilse) money", "Owes [... money", "Owes [[...] money"):
            res = self.put("/api/characters/ann?changed=notes", {"notes": now}, token=self.ann)
            self.assertNotIn(b"Vex", res.raw)
            self.assertNotIn(b"baron", res.raw)
            self.assertIn(VEX, self.disk("characters", "ann")["notes"])

    def test_it_stays_quick(self):
        for text in ("[" * 200000 + "](people/a)", "](people/a)" * 200000, "[" + "a" * 100000 + "](people/a)" * 9000,
                     "[a](people/" * 18000, "[a](people/a" * 18000, "[" * 100000 + "](people/a)" * 9000,
                     "](" + " " * 200000, "[a](" * 50000):
            at = time.monotonic()
            table.without_links(text, {"role": "player", "characterIds": []}, {})
            self.assertLess(time.monotonic() - at, SOON, text[:20])

    def test_a_long_name_is_not_sent_for_every_link(self):
        self.sandbox.write_record("characters", "bo", hero("bo", "B" * 5000))
        self.assertLessEqual(len(self.reads("[b](heroes/bo) " * 10)), 2100)


class CountedLines(Base):
    def setUp(self):
        super().setUp()
        self.file(rec=page("q", False, [part("a", "x")], kind="quest", state="open", told=["state"], name="Find Vex"))
        self.file("campaigns", {"id": "camp-x", "name": "X", "clocks": [
            {"id": "c1", "label": "The ritual", "public": False}, {"id": "c2", "label": "Rain", "public": True}],
            "factions": [{"id": "f1", "name": "The Hand", "public": False}],
            "regions": [{"id": "g1", "name": "The Fen", "shown": False}]})
        self.log(roll(1), roll(2))

    HIDDEN = (world(1, "quest_state", questId="q", state="done"), world(2, "clock_effect", clockId="c1"),
              world(3, "clock_advanced", clockId="c1"), world(4, "faction_standing", factionId="f1"),
              world(5, "section_filed", name="x"), {**world(6, "traded"), "characterId": "bo"},
              world(7, "social_turn", text="x"), world(8, "play_marked", on=True), world(9, "deed_passed", deed="slayer"),
              world(13, "price_changed", regionId="g1", name="The Fen", value=1.2))

    RULES = tuple(world(n, kind, rule="own-aaaa") for n, kind in ((10, "rule_changed"), (11, "rule_step"), (12, "rule_roll")))

    def ids(self, query, token):
        got = self.get(f"/api/events?{query}", token=token).body
        return [e["id"] for e in (got["events"] if isinstance(got, dict) else got)]

    def test_a_hidden_line_is_not_counted(self):
        self.assertEqual({ev["type"] for ev in (*self.HIDDEN, *self.RULES)}, {
            t for t in table.WORLD_TYPES if table.for_some({"type": t})}, "every kind that can be hidden is tried")
        asks = ("limit=1", "limit=2", "limit=0", "cursor=", "limit=1&type=roll," + ",".join(e["type"] for e in self.HIDDEN),
                "limit=1&since=2026-12-24T00:00:00Z", "limit=1&campaign=camp-x")
        before = {(a, t): self.ids(a, t) for a in asks for t in (self.ann, None)}
        self.assertEqual(before["limit=1", self.ann], ["r2"])
        for ev in (*self.HIDDEN, *self.RULES):
            self.log(ev)
            self.assertEqual({(a, t): self.ids(a, t) for a, t in before}, before, ev["type"])
            self.assertEqual(self.ids("limit=1", self.dm), [ev["id"]])
        self.log(world(9, "clock_advanced", clockId="c2"))
        self.assertEqual(self.ids("limit=2", self.ann), ["r2", "w9"])

    def news(self, act, token):
        since = self.get("/api/changes?since=0", token=token).body["rev"]
        act()
        got = self.get(f"/api/changes?since={since}", token=token).body
        self.assertNotIn("about", json.dumps(got))
        return [{k: v for k, v in c.items() if k not in ("rev", "at")} for c in got["changes"]]

    def test_the_notice_is_that_of_any_hidden_page(self):
        def typed():
            self.file(rec=page("q2", False))
        for token in (self.ann, None):
            hidden = self.news(typed, token)
            self.assertEqual(hidden, [{"kind": "pages", "id": None, "by": None}])
            for ev in self.HIDDEN:
                self.assertEqual(self.news(lambda ev=ev: self.log(ev), token), hidden, ev["type"])
            for ev in self.RULES:       # beside a save of the DM's own, of which nothing is said either
                self.assertEqual(self.news(lambda ev=ev: self.log(ev), token), [], ev["type"])
        for ev in (*self.HIDDEN, *self.RULES):
            self.assertEqual([c["kind"] for c in self.news(lambda ev=ev: self.log(ev), self.dm)], ["events"],
                             "the DM's screens look at the log")
        self.assertEqual([c["kind"] for c in self.news(
            lambda: self.log(world(8, "clock_advanced", clockId="c2")), self.ann)], ["events"])
        self.assertEqual([c["kind"] for c in self.news(lambda: self.log(self.HIDDEN[0], roll(3)), self.ann)], ["events"])


class AnEmptyHandout(Base):
    def test_a_part_without_words_shows_no_name(self):
        for blank in ("", "  ", "\n\t", "\u00a0", "\ufeff "):
            self.file(rec=page("h", True, [part("a", blank, "party"), part("b", "letter", ["ann"])],
                               kind="handout", name="The traitor letter"))
            self.file(rec=page("l", True, [part("a", "[x](pages/h)", "party")], name="Lore"))
            for token in (self.bo, None):
                self.assertNotIn(b"traitor", self.get("/api/pages", token=token).raw)
                self.assertNotIn(b"traitor", self.get("/api/pages?light=1", token=token).raw)
                self.assertEqual(self.get("/api/pages/h", token=token).status, 404)
            self.assertEqual(self.get("/api/pages/l", token=self.bo).body["parts"][0]["text"], "...")
            self.assertEqual(self.get("/api/pages/l", token=self.ann).body["parts"][0]["text"], "The traitor letter")
        self.file(rec=page("h", True, [part("a", "", "party")], kind="handout", name="A face", picture="data:image/png;base64,iVBORw0KGgo=",
                           pictureWho="party"))
        self.assertEqual(self.get("/api/pages/h", token=self.bo).body["name"], "A face", "a picture is enough")


class InTheBrowser(Screens):
    def test_the_same_rules(self):
        self.keep("pages", page("pg-1", True, [part("a", "Rain", "party")]))
        screen = self.open("lobby", role="dm")
        got = screen.evaluate("""async () => {
          const { asReader } = await import('/core/quests.js'); const { asKind } = await import('/core/reveal.js');
          const { log } = await import('/core/events.js');
          const letter = { id: 'p', kind: 'handout', name: 'Letter', shown: true,
            parts: [{ id: 'a', text: ' \\n', who: 'party' }, { id: 'b', text: 'B', who: ['ann'] }] };
          const to = (shown) => asKind({ ...letter, shown }, 'lore').shown;
          const ids = [(await log('roll', {})).id, (await log('roll', {})).id];
          return { bo: asReader(letter, 'bo'), ann: asReader(letter, 'ann')?.name, all: to(true), two: to(['ann', 'bo']),
            one: to(['ann']) ?? 'as it was', none: to(false) ?? 'as it was', ids };
        }""")
        ids = got.pop("ids")
        self.assertEqual(got, {"bo": None, "ann": "Letter", "all": ["ann"], "two": ["ann"], "one": "as it was", "none": "as it was"})
        for i in ids:
            self.assertRegex(i, r"\Ae-[0-9]{16}\Z", "a number would say how many lines were written between two")
        self.assertNotEqual(*ids)

    def test_a_player_has_the_maps_in_the_dms_order(self):
        for rid, order, made in (("map-a", 9, "T1"), ("map-b", 4, "T3"), ("map-c", 6, "T2")):
            self.keep("maps", {"id": rid, "name": rid, "campaignId": CAMPAIGN["id"], "shown": True, "order": order,
                               "createdAt": made, "pins": []})
        ask = """async (id) => (await (await import('/core/campaign.js')).listMaps({ id })).map((m) => [m.id, m.order ?? null])"""
        dm = self.open_table("DM")
        kim = self.open("table", token=self.join(dm["code"], "Kim")["token"])
        self.until(kim, "async () => (await import('/core/session.js')).me()?.role === 'player'")
        self.assertEqual(kim.evaluate(ask, CAMPAIGN["id"]), [["map-b", None], ["map-c", None], ["map-a", None]])
        desk = self.open("lobby", role="dm", token=dm["token"])
        self.assertEqual(desk.evaluate(ask, CAMPAIGN["id"]), [["map-b", 4], ["map-c", 6], ["map-a", 9]])


class NumbersInAList(Base):
    def test_the_order_of_the_maps(self):
        for rid, order in (("map-a", 5), ("map-b", 3), ("map-c", 0), ("map-d", None)):
            self.file("maps", {"id": rid, "name": rid, "campaignId": "camp-x", "shown": rid != "map-b", "pins": [],
                               "createdAt": "T", **({} if order is None else {"order": order})})
        for path in ("/api/maps?light=1", "/api/maps", "/api/maps/map-a"):
            for token in (self.ann, None):
                got = self.get(path, token=token)
                self.assertNotIn(b'"order"', got.raw)
                if isinstance(got.body, list):
                    self.assertEqual([m["id"] for m in got.body], ["map-d", "map-c", "map-a"])
            self.assertIn(b'"order"', self.get(path, token=self.dm).raw)

    def test_the_order_of_a_page(self):
        self.file(shown=True, parts=[part("a", "x", "party")], order=7)
        self.assertNotIn(b'"order"', self.get("/api/pages", token=self.ann).raw)


class TenSuggestions(Base):
    def one(self, i, text="t"):
        return {"id": f"s{i}", "ts": "2026-12-24T12:03:00.000Z", "type": "suggestion", "characterId": "ann",
                "payload": {"text": text}}

    def send(self, *evs):
        return self.post("/api/events", list(evs), token=self.ann).status

    def there(self):
        got = self.get("/api/events?limit=0&type=suggestion", token=self.dm).body
        return [e["payload"]["text"] for e in got]

    def test_what_was_sent_is_not_changed(self):
        self.assertEqual(self.send(self.one(1)), 200)
        self.assertEqual(self.send(self.one(1, "other words")), 409)
        self.assertEqual(self.send(self.one(1)), 200, "word for word is the reply that was lost")
        self.assertEqual(self.send(self.one(2, "a"), self.one(2, "b")), 409)
        self.assertEqual(self.there(), ["t"], "and it is not written twice")
        self.log({"id": "an", "ts": "2026-12-24T12:04:00.000Z", "type": "suggestion_answered", "characterId": "ann",
                  "payload": {"id": "s1", "ts": self.one(1)["ts"], "as": "kept"}})
        self.assertEqual(self.send(self.one(1, "other words")), 409, "nor after it was answered")
        self.assertEqual(self.there(), ["t"])

    def test_ten_at_once_is_ten(self):
        got = []
        go = threading.Barrier(14)

        def send(i):
            go.wait()
            got.append(self.send(self.one(i % 12, f"t{i}")))
        all_ = [threading.Thread(target=send, args=(i,)) for i in range(14)]
        for t in all_:
            t.start()
        for t in all_:
            t.join()
        self.assertEqual((len(got), got.count(200)), (14, 10), got)
        self.assertEqual(len(self.there()), 10)


del Seated, Base, Screens          # so that nothing of theirs runs twice


if __name__ == "__main__":
    unittest.main()
