"""Applying a save is one act: the fight, every sheet and the Story, or nothing
(tools/landing.py, SAVE-1 in docs/DESIGN-NOT-YETS.md).

First the door alone, on a real server. Then the DM's own screen: a page loaded
again in the middle, an answer that was lost, a sheet that was changed meanwhile.

Run: python3 -m unittest tests.test_landing
"""
from __future__ import annotations

import copy
import json
from unittest import mock

import tests.test_v37_crew as crew
import tests.test_words as words
from tests._harness import LiveServer, serve, table
from tests.test_asks import wizard
from tests.test_link import hero
from tests.test_v37_fight import FALLS, LOW

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FIGHT = {"id": "current", "fightId": "f-1", "started": True, "round": 1, "turn": 0, "edit": 4, "by": "c-dm", "newer": "kept",
         "combatants": [{"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim"}, {"id": "c2", "kind": "pc", "characterId": "ann", "name": "Ann"},
                        {"id": "c3", "kind": "monster", "name": "Ogre", "hp": 68, "hpMax": 68}],
         "call": {"id": "call-1", "targets": ["c1", "c2", "c3"], "answers": {}}, "asked": []}


def line(n, who, amount=10, **more):
    return {"id": f"e-{n:016d}", "ts": "2026-12-24T10:00:00.000Z", "type": "damage_taken", "cat": "combat", "v": 2, "characterId": who, "actor": None,
            "summary": f"{who} took {amount}", "tags": [], "payload": {"target": who, "amount": amount, "via": "dm"}, **more}


class TheDoor(LiveServer):
    def setUp(self):
        super().setUp()
        for hid in ("kim", "ann"):
            self.sandbox.write_record("characters", hid, hero(hid, hid.title()))
        self.sandbox.write_record("encounters", "current", FIGHT)
        got = self.open_table("DM")
        self.dm = got["token"]
        got = self.join(got["code"], "Kim")
        self.kim = got["token"]
        table.set_owner(got["profile"]["id"], "kim")
        # The table's own opening may have written in it.
        self.sandbox.write_record("encounters", "current", FIGHT)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def story(self):
        path = self.sandbox.data / "events.jsonl"
        return [e for e in map(json.loads, path.read_text(encoding="utf-8").splitlines() if path.exists() else []) if e["type"] in ("damage_taken", "concentration_broken")]

    def hp(self):
        return [self.disk("characters", h)["hp"]["current"] for h in ("kim", "ann")]

    def body(self, act="a-one-press", fight=True, **more):
        was = self.disk("encounters", "current")
        ogre = [{**c, "hp": 58} if c["id"] == "c3" else c for c in was["combatants"]]
        now = {**was, "combatants": ogre, "call": None, "edit": was["edit"] + 1}
        keys = ["combatants", "call", "edit"]
        heroes = []
        for hid in ("kim", "ann"):
            rec = self.disk("characters", hid)
            left = {**rec["hp"], "current": rec["hp"]["current"] - 10}
            heroes.append({"id": hid, "record": {**rec, "hp": left}, "changed": ["hp"], "was": {"hp": rec["hp"]}})
        return {"act": act, **({"fight": {"record": now, "changed": keys, "was": {k: was[k] for k in keys}}} if fight else {}),
                "heroes": heroes, "lines": [line(1, "kim"), line(2, "ann")], **more}

    def land(self, body=None, token="dm"):
        return self.post("/api/land", body or self.body(), token=self.dm if token == "dm" else token)

    def files(self):
        return {str(p): p.read_bytes() for kind in ("characters", "encounters", "acts") for p in (self.sandbox.data / kind).glob("*.json")}

    def nothing(self, body, status, token="dm"):
        before, told = self.files(), len(self.story())
        res = self.land(body, token)
        self.assertEqual(res.status, status, res.raw[:300])
        self.assertEqual((self.files(), len(self.story())), (before, told))
        return res.body

    def test_the_fight_the_sheets_and_the_story_at_once(self):
        res = self.land()
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(self.hp(), [18, 18])
        fight = self.disk("encounters", "current")
        self.assertEqual((fight["call"], fight["combatants"][2]["hp"], fight["edit"], fight["newer"]), (None, 58, 5, "kept"))
        self.assertEqual([(e["id"], e["characterId"], e["fightId"]) for e in self.story()], [("e-0000000000000001", "kim", "f-1"), ("e-0000000000000002", "ann", "f-1")])
        self.assertEqual((res.body["fight"]["edit"], res.body["heroes"]["ann"]["hp"]["current"]), (5, 18))
        act = json.loads(next((self.sandbox.data / "acts").glob("a-one-press.json")).read_text(encoding="utf-8"))
        self.assertEqual(sorted(act), ["answer", "at", "id", "who"], "no hero is left in it")

    def test_only_the_dm(self):
        self.assertEqual(self.nothing(self.body(), 403, self.kim), {"error": "only the DM applies a save"})
        self.assertTrue(self.nothing(self.body(), 401, None)["needsJoin"])

    def test_what_changed_since_writes_nothing(self):
        body = self.body()
        ann = self.disk("characters", "ann")
        self.sandbox.write_record("characters", "ann", {**ann, "hp": {**ann["hp"], "current": 25}})
        said = self.nothing(body, 409)
        self.assertEqual((list(said["moved"]), said["moved"]["heroes"]["ann"]["hp"]["current"]), (["heroes"], 25))
        body = self.body()
        self.sandbox.write_record("encounters", "current", {**FIGHT, "edit": 9})
        self.assertEqual(self.nothing(body, 409)["moved"], {"fight": {**FIGHT, "edit": 9}})

    def test_the_same_press_again_is_one_blow(self):
        body = self.body()
        self.land(body)
        res = self.land(body)
        self.assertEqual((res.status, res.body["again"], res.body["fight"]["edit"], res.body["heroes"]["kim"]["hp"]["current"]), (200, True, 5, 18))
        self.assertEqual((self.hp(), len(self.story())), ([18, 18], 2))

    def test_a_stop_half_way_is_finished(self):
        class Killed(BaseException):
            pass

        def dies(*_):
            raise Killed
        body = self.body()
        with mock.patch.object(serve, "append_events", dies):
            self.land(body)
        self.assertEqual(self.story(), [])
        serve.finish_acts()
        self.assertEqual((self.hp(), [e["id"] for e in self.story()]), ([18, 18], ["e-0000000000000001", "e-0000000000000002"]))
        self.assertTrue(self.land(body).body["again"])
        self.assertEqual((self.hp(), len(self.story())), ([18, 18], 2))

    def test_a_full_disk_hurts_nobody(self):
        body = self.body()
        with mock.patch.object(serve, "append_events", mock.Mock(side_effect=OSError(28, "full"))):
            self.nothing(body, 500)
        self.assertEqual(self.land(body).status, 200)

    def test_a_sheet_that_is_lost_is_named(self):
        body = self.body()
        (self.sandbox.data / "characters" / "ann.json").write_text("{half", encoding="utf-8")
        self.assertEqual(self.nothing(body, 409)["lost"], ["ann"])
        body["heroes"][1]["id"] = "nobody"
        self.assertEqual(self.nothing(body, 409)["lost"], ["nobody"])
        self.assertFalse((self.sandbox.data / "characters" / "nobody.json").exists())

    def test_what_is_refused(self):
        good = self.body()
        for why, change in {
            "a path for an act": {"act": "../characters/kim"}, "the server's own act": {"act": "settle-0123456789abcdef"}, "no act": {"act": None},
            "no fight at a table": {"fight": None}, "a fight that is none": {"fight": {"record": {}}}, "no list": {"heroes": {}},
            "one hero twice": {"heroes": [good["heroes"][0]] * 2}, "forty and one": {"heroes": [{**good["heroes"][0], "id": f"h{n}"} for n in range(41)]},
            "too many lines": {"lines": [line(n, "kim") for n in range(201)]}, "a line of the world": {"lines": [line(1, "kim", type="clock_advanced")]},
            "a line for some": {"lines": [{**line(1, "kim"), "for": "dm"}]}, "an id of its own": {"lines": [line(1, "kim", id="kim-0")]},
            "hit points that are words": {"heroes": [{**good["heroes"][0], "record": {**good["heroes"][0]["record"], "hp": "none"}}]},
        }.items():
            with self.subTest(why):
                self.nothing({**copy.deepcopy(good), **change}, 400)
        for name in ("party", "../campaigns/c"):
            self.nothing({**good, "heroes": [{**good["heroes"][0], "id": name}]}, 409)

    def test_a_line_or_a_fight_of_no_kind_is_answered(self):
        for odd in ([], {}, [None], 5):
            body = self.body()
            body["lines"][0]["type"] = odd
            self.nothing(body, 400)
        rows = FIGHT["combatants"]
        for key, odd in (("combatants", -1), ("combatants", [5]), ("combatants", {}), ("timers", 7), ("timers", "x"),
                         ("combatants", [{**rows[0], "id": []}]), ("combatants", [{**rows[2], "hp": "x"}]), ("combatants", [{**rows[2], "hpMax": [1]}])):
            body = self.body()
            body["fight"]["record"][key] = odd
            body["fight"]["changed"] = sorted({*body["fight"]["changed"], key})
            body["fight"]["was"].setdefault(key, None)
            with self.subTest(key, odd=odd):
                self.nothing(body, 400)
                before = self.files()
                res = self.request("PUT", "/api/encounters/current", {**FIGHT, key: odd}, token=self.dm)
                self.assertEqual((res.status, self.files() == before), (400, True), res.raw)

    def test_a_fight_of_a_campaign_that_is_put_away_stops_nobodys_save(self):
        """No screen writes a campaign into the fight, but a record from elsewhere may have one."""
        kim = self.disk("characters", "kim")
        self.sandbox.write_record("campaigns", "old", {"name": "Old", "life": {"putAwayAt": "2026-12-30T00:00:00Z"}})
        self.sandbox.write_record("encounters", "current", {**FIGHT, "campaignId": "old"})
        with mock.patch.object(serve.giving, "settle_all", lambda heroes, fight, *_: ({}, {**fight, "edit": 5}, [])):
            res = self.request("PUT", "/api/characters/kim?changed=concentration", {**kim, "concentration": "Bless"}, token=self.kim)
        self.assertEqual((res.status, self.disk("characters", "kim")["concentration"]), (200, "Bless"), res.raw)
        self.assertEqual(self.disk("encounters", "current")["edit"], 4)

    def test_the_same_act_of_another_seat(self):
        acts = self.sandbox.data / "acts"
        acts.mkdir(exist_ok=True)
        (acts / "a-one-press.json").write_text(json.dumps({"id": "a-one-press", "who": "p-other", "at": 0, "answer": {"ok": True}}), encoding="utf-8")
        self.assertIn("somebody else", self.nothing(self.body(), 409)["error"])

    def test_with_no_table_it_is_the_sheets_and_the_story(self):
        self.post("/api/table/close", {}, token=self.dm)
        (self.sandbox.data / "encounters" / "current.json").unlink(missing_ok=True)
        with_fight = {"record": FIGHT, "changed": ["call"], "was": {}}
        body = {"act": "a-at-home-1", "heroes": [], "lines": []}
        self.nothing({**body, "fight": with_fight}, 400, None)
        self.sandbox.write_record("encounters", "current", FIGHT)
        body = self.body(fight=False)
        (self.sandbox.data / "encounters" / "current.json").unlink()
        self.assertEqual(self.land(body, None).status, 200)
        self.assertEqual((self.hp(), len(self.story())), ([18, 18], 2))
        self.assertFalse((self.sandbox.data / "encounters" / "current.json").exists())
        with mock.patch.object(serve.Handler, "_is_local", lambda h: False):
            self.nothing({**body, "act": "a-from-a-phone"}, 403, None)

    def holds(self, **more):
        """Kim holds Bane, and whoever fails gets it with the blow."""
        kim = self.disk("characters", "kim")
        self.sandbox.write_record("characters", "kim", {**kim, "concentration": "Bane", "concentrationId": "b-1"})
        return {"act": "act-the-cast", "key": "bane", "by": "kim", "held": "Bane", "to": [{"row": "c2"}, {"row": "c3"}], **more}

    def has(self):
        fight = self.disk("encounters", "current")
        return ([e["name"] for e in self.disk("characters", "ann").get("effects") or []], [e["name"] for e in (fight.get("effects") or {}).get("c3", [])])

    def test_the_spell_comes_with_the_blow(self):
        lay = self.holds()
        body = self.body(lay=lay)
        res = self.land(body)
        self.assertEqual((res.status, res.body["lay"]), (200, {"ok": True, "name": "Bane", "to": ["Ann", "Ogre"]}), res.raw)
        self.assertEqual((self.hp(), self.has()), ([18, 18], (["Bane"], ["Bane"])))
        self.assertEqual((res.body["fight"]["effects"]["c3"][0]["name"], res.body["heroes"]["ann"]["effects"][0]["name"]), ("Bane", "Bane"))
        fight = self.disk("encounters", "current")
        self.assertEqual((fight["call"], fight["edit"], fight["combatants"][2]["hp"]), (None, 5, 58))
        self.assertEqual(self.disk("characters", "ann")["effects"][0]["hold"], {"by": "hero:kim", "id": "b-1", "spell": "Bane"})
        # The same press again, and the caster's own page with the same cast: nothing more.
        again = self.land(body)
        self.assertEqual((again.body["again"], again.body["lay"]["ok"], self.hp(), self.has()), (True, True, [18, 18], (["Bane"], ["Bane"])))
        res = self.post("/api/give", {"act": "act-the-cast", "do": "give", "key": "bane", "by": "kim", "to": [{"row": "c1"}]}, token=self.kim)
        self.assertEqual((res.status, self.disk("characters", "kim").get("effects") or []), (409, []), res.raw)

    def test_a_stop_half_way_brings_the_spell_too(self):
        class Killed(BaseException):
            pass

        def dies(*_):
            raise Killed
        body = self.body(lay=self.holds())
        with mock.patch.object(serve, "append_events", dies):
            self.land(body)
        serve.finish_acts()
        self.assertEqual((self.hp(), self.has()), ([18, 18], (["Bane"], ["Bane"])))
        self.assertTrue(self.land(body).body["lay"]["ok"])
        self.assertTrue((self.sandbox.data / "acts" / "act-the-cast.json").exists())

    def test_a_full_disk_lays_nothing(self):
        body = self.body(lay=self.holds())
        with mock.patch.object(serve, "append_events", mock.Mock(side_effect=OSError(28, "full"))):
            self.nothing(body, 500)
        self.assertEqual(self.has(), ([], []))
        self.assertTrue(self.land(body).body["lay"]["ok"])

    def test_a_spell_that_cannot_be_laid_stops_no_blow(self):
        for n, (why, change, words) in enumerate((("let go of", {"held": "Hold Person"}, "Kim is not concentrating on it"), ("no such spell", {"key": "nothing"}, "No effect"),
                                                  ("nobody there", {"to": [{"row": "c9"}]}, "not here any more"), ("a caster who is gone", {"by": "nobody"}, "not here"))):
            with self.subTest(why):
                before = self.hp()
                lay = self.holds(**change, act=f"act-the-cast-{n}")
                self.sandbox.write_record("encounters", "current", FIGHT)
                res = self.land(self.body(act=f"a-one-press-{n}", lay=lay))
                self.assertEqual(res.status, 200, res.raw)
                self.assertIn(words, res.body["lay"]["error"])
                self.assertEqual((self.hp(), self.has()), ([n - 10 for n in before], ([], [])))
                self.assertFalse((self.sandbox.data / "acts" / f"act-the-cast-{n}.json").exists(), "it may still be given")

    def test_a_spell_of_no_kind_is_refused(self):
        good = self.holds()
        for odd in (5, [], {**good, "act": None}, {**good, "act": "x"}, {**good, "act": "../characters/kim"}, {**good, "act": "settle-0123456789abcdef"},
                    {**good, "to": "c3"}, {**good, "own": {"name": "Mine", "rules": []}}, {**good, "held": 7}):
            with self.subTest(odd):
                before = self.hp()
                res = self.land(self.body(act=f"a-none-{abs(hash(str(odd)))}", lay=odd))
                self.assertEqual((res.status, res.body["lay"]), (200, {"error": "That is not a spell to lay."}), res.raw)
                self.assertEqual((self.hp(), self.has()), ([n - 10 for n in before], ([], [])), "the act of a cast comes from a phone, and stops no blow")
                self.sandbox.write_record("encounters", "current", FIGHT)
        for odd in ({**good, "level": []}, {**good, "key": {}}, {**good, "by": []}):
            with self.subTest(odd):
                self.assertLess(self.land(self.body(act=f"a-odd-{len(str(odd))}", lay=odd)).status, 500)
                self.sandbox.write_record("encounters", "current", FIGHT)

    def test_a_spell_by_the_name_of_the_blow_is_none(self):
        """Two names that differ by a capital are one file on many a disk."""
        for n, name in enumerate(("a-one-press-0", "A-One-Press-1")):
            with self.subTest(name):
                res = self.land(self.body(act=f"a-one-press-{n}", lay=self.holds(act=name)))
                self.assertEqual((res.status, res.body["lay"], self.has()), (200, {"error": "That is not a spell to lay."}, ([], [])), res.raw)
                self.sandbox.write_record("encounters", "current", FIGHT)

    def test_a_cast_whose_file_nobody_can_read_stops_no_blow(self):
        lay = self.holds()
        (self.sandbox.data / "acts").mkdir(exist_ok=True)
        (self.sandbox.data / "acts/act-the-cast.json").write_bytes(b"\xff\xfe\x00broken")
        before = self.hp()
        res = self.land(self.body(lay=lay))
        self.assertEqual((res.status, res.body["lay"]), (200, {"error": "That was already given."}), res.raw)
        self.assertEqual((self.hp(), self.has()), ([n - 10 for n in before], ([], [])))

    def test_with_no_table_the_spell_is_on_the_sheets(self):
        body = self.body(fight=False, lay=self.holds(to=[{"hero": "ann"}], fight=FIGHT))
        body["heroes"] = self.body()["heroes"]
        self.post("/api/table/close", {}, token=self.dm)
        res = self.land(body, None)
        self.assertEqual((res.status, res.body["lay"]["ok"], self.hp()), (200, True, [18, 18]), res.raw)
        effect, = self.disk("characters", "ann")["effects"]
        self.assertEqual((effect["name"], effect["ends"]["fight"], effect["hold"]["by"]), ("Bane", "f-1", "hero:kim"))

    def test_what_a_fallen_hero_held_is_over(self):
        kim = self.disk("characters", "kim")
        self.sandbox.write_record("characters", "kim", {**kim, "concentration": "Bane", "concentrationId": "b-1"})
        given = self.post("/api/give", {"act": "act-00000001", "do": "give", "key": "bane", "by": "kim", "to": [{"row": "c3"}], "time": {"rounds": 10}}, token=self.dm)
        self.assertEqual(given.status, 200, given.raw)
        self.assertTrue(self.disk("encounters", "current")["effects"]["c3"])
        body, rec = self.body(), self.disk("characters", "kim")
        body["heroes"][0] = {"id": "kim", "record": {**rec, "hp": {**rec["hp"], "current": 0}, "concentration": None, "concentrationId": None},
                             "changed": ["hp", "concentration", "concentrationId"], "was": {k: rec[k] for k in ("hp", "concentration", "concentrationId")}}
        res = self.land(body)
        self.assertEqual(res.status, 200, res.raw)
        self.assertFalse((self.disk("encounters", "current").get("effects") or {}).get("c3"))
        self.assertFalse((res.body["fight"].get("effects") or {}).get("c3"), "and the screen is told so")


DOOR = "**/api/land"


class AtTheDesk(crew.Fight):
    def setUp(self):
        super().setUp()
        self.dm_page.evaluate(crew.LOW)
        self.fight(self.dm_page, ("Ogre", 1))
        self.full = self.ogre()

    def ogre(self):
        return self.shared()["combatants"][2]["hp"]

    def hps(self):
        return self.hp("kim"), self.hp("ann")

    def lose(self, how, times=3):
        """The next `times` tries: 'answer' is written and nobody hears of it, 'request' never arrives."""
        left = [times]

        def go(route):
            if left[0]:
                left[0] -= 1
                if how == "answer":
                    route.fetch()
                return route.abort()
            return route.fallback()
        self.dm_page.route(DOOR, go)

    def hold(self):
        held, stay = [], [True]
        self.dm_page.route(DOOR, lambda r: held.append(r) if stay[0] else r.fallback())

        def let_go():
            stay[0] = False
            for r in held:
                r.continue_()
        return held, let_go

    def all_hurt(self, blows=1):
        self.came(self.hps, (28 - 10 * blows,) * 2)
        self.came(lambda: self.shared().get("call"), None)
        self.assertEqual(self.ogre(), self.full - 10 * blows)
        # The Story is the last file of the act to be written.
        self.came(lambda: sorted(e["characterId"] for e in self.story("damage_taken")), ["ann"] * blows + ["kim"] * blows)
        self.came(lambda: len(self.story("damage_dealt")), blows)

    def test_a_page_loaded_again_just_after_hurts_everybody_or_nobody(self):
        dm = self.dm_page
        for arrives in (False, True):
            with self.subTest(arrives=arrives):
                self.ask() if not arrives else None
                sent = []

                def go(route, _request, arrives=arrives, sent=sent):
                    if arrives and not sent:
                        route.fetch()
                    sent.append(1)
                    route.abort()
                dm.route(DOOR, go)
                # What the old way saved after the fight never leaves the page either.
                dm.route("**/api/characters/*", lambda r, _q, sent=sent: r.fallback() if r.request.method == "GET" else (sent.append(1), r.abort()))
                dm.click(crew.APPLY)
                self.came(lambda sent=sent: len(sent) > 0, True)
                dm.reload()
                dm.wait_for_selector(".combatant")
                dm.unroute(DOOR)
                dm.unroute("**/api/characters/*")
                if arrives:
                    self.all_hurt()
                    self.assertEqual(dm.locator(crew.APPLY).count(), 0)
                else:
                    self.shows(dm, "Apply to 3", ".call-open")
                    self.assertEqual((self.hps(), self.ogre(), self.story("damage_taken")), ((28, 28), self.full, []))

    def test_an_answer_that_was_lost_is_no_second_blow(self):
        self.ask()
        self.lose("answer")
        self.dm_page.click(crew.APPLY)
        self.told(self.dm_page, "it is not known yet whether this was applied")
        self.all_hurt()
        self.until(self.dm_page, "() => !document.querySelector('.call-open')")
        self.dm_page.wait_for_timeout(1500)
        self.all_hurt()

    def test_one_answer_of_three_is_enough(self):
        self.ask()
        self.lose("answer", 1)
        self.dm_page.click(crew.APPLY)
        self.all_hurt()
        self.assertFalse(self.dm_page.evaluate("() => window.said.some((t) => t.includes('not known'))"))

    def test_what_never_arrived_can_be_pressed_again(self):
        self.ask()
        self.lose("request")
        self.dm_page.click(crew.APPLY)
        self.told(self.dm_page, "it is not known yet whether this was applied")
        self.shows(self.dm_page, "Apply to 3", ".call-open")
        self.dm_page.wait_for_timeout(500)
        self.assertIn("not known yet", self.dm_page.inner_text("#toast"))        # no other word took its place
        self.assertEqual((self.hps(), self.ogre()), ((28, 28), self.full))
        self.dm_page.click(crew.APPLY)
        self.all_hurt()

    def test_a_potion_and_the_next_turn_meanwhile_are_kept(self):
        dm = self.dm_page
        self.ask()
        held, let_go = self.hold()
        turn = self.shared()["turn"]
        dm.click(crew.APPLY)
        self.came(lambda: len(held), 1)
        ann = self.disk("characters", "ann")
        self.assertEqual(self.put("/api/characters/ann?changed=hp", {**ann, "hp": {**ann["hp"], "current": 25}}, token=self.ann).status, 200)
        self.press(dm, "Next turn")
        dm.wait_for_timeout(400)
        self.assertEqual(self.shared()["turn"], turn, "the save is the one write that is out")
        let_go()
        self.came(self.hps, (18, 15))
        self.came(lambda: (self.shared().get("call"), self.shared()["turn"]), (None, turn + 1))
        self.assertEqual((self.ogre(), len(self.story("damage_taken"))), (self.full - 10, 2))
        self.assertEqual(dm.crashed, [])

    def test_a_total_that_comes_in_meanwhile_stays_asked(self):
        dm = self.dm_page
        self.ask(failed=("Kim Ironhand",))
        held, let_go = self.hold()
        dm.click(crew.APPLY)
        self.came(lambda: len(held), 1)
        call = self.shared()["call"]
        self.assertEqual(self.post("/api/events", [{"id": "ev-ann-1", "type": "save_rolled", "characterId": "ann", "fightId": self.shared()["fightId"],
                                                   "payload": {"call": call["id"], "total": 3, "nat": 3, "by": "player", "who": "Ann"}}], token=self.ann).status, 200)
        dm.wait_for_timeout(800)
        let_go()
        self.shows(dm, "Apply to 1", ".call-open")
        self.came(self.hps, (18, 28))
        dm.click(crew.APPLY)
        self.all_hurt()

    def test_the_condition_comes_with_the_blow(self):
        dm = self.dm_page
        self.press(dm, "Call for a save")
        self.press(dm, "Everyone", ".call-form")
        dm.fill("[data-keep^='call:dc']", "15")
        dm.fill("[data-keep^='call:damage']", "10")
        dm.select_option("[data-keep^='call:cond']", "Prone")
        dm.select_option("[data-keep^='call:ends']", label="end of their next turn")
        dm.click(".call-form button:text-matches('^Ask')")
        for who in ("Kim Ironhand", "Ann Ashdown"):
            dm.click(f".call-open li:has-text('{who}') button:text-is('Failed')")
        sent = []
        # Nothing but the one act leaves the page.
        dm.route("**/api/characters/*", lambda r: r.fallback() if r.request.method == "GET" else r.abort())
        dm.route("**/api/events", lambda r: r.fallback() if r.request.method == "GET" else r.abort())
        dm.route(DOOR, lambda r: (sent.append(r.request.post_data_json), r.fallback()))
        dm.click(crew.APPLY)
        self.all_hurt()
        self.assertEqual((self.on("kim"), self.on("ann"), len(sent)), (["Prone"], ["Prone"], 1))
        self.assertEqual(sorted(t["name"] for t in self.shared()["timers"]), ["Prone"] * 3)
        self.assertEqual(len(self.story("condition_gained")), 2)
        self.told(dm, "Prone: 3")

    def test_another_window_was_first(self):
        dm = self.dm_page
        self.ask()
        held, let_go = self.hold()
        dm.click(crew.APPLY)
        self.came(lambda: len(held), 1)
        now = self.shared()
        self.assertEqual(self.put("/api/encounters/current", {**now, "round": 7, "edit": now["edit"] + 1, "by": "other"}, token=self.dm).status, 200)
        let_go()
        self.told(dm, "Nothing was applied from here")
        self.shows(dm, "Apply to 3", ".call-open")
        self.assertEqual((self.hps(), self.ogre(), self.shared()["round"]), ((28, 28), self.full, 7))


CAST = {"id": "e-1", "type": "spell_cast", "characterId": "kim", "ts": "2099-01-01T00:00:00.000Z", "payload": {
    "spell": "Hold Person", "level": 2, "act": "act-0001", "ask": {"spellId": "hold-person", "save": "wis", "dc": 13, "half": False, "damage": [], "targets": 1}}}


class WithNoTable(crew.Fight):
    """The fight is on this one screen, and the heroes are the server's."""
    def setUp(self):
        words.Screens.setUp(self)
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.dm = None
        self.dm_page = self.desk()
        self.dm_page.evaluate(crew.LOW)

    def test_the_answer_is_lost_and_it_is_pressed_again(self):
        dm = self.dm_page
        self.press(dm, "Everyone")
        self.press(dm, "Roll initiative & start")
        self.ask()
        left = [3]

        def lose(route):
            if not left[0]:
                return route.fallback()
            left[0] -= 1
            route.fetch()
            return route.abort()
        dm.route(DOOR, lose)
        dm.click(crew.APPLY)
        self.told(dm, "Press Apply again. Nobody is hurt twice.")
        self.came(lambda: (self.hp("kim"), self.hp("ann")), (18, 18))
        dm.click(crew.APPLY)
        self.until(dm, "() => !document.querySelector('.call-open')")
        dm.wait_for_timeout(400)
        self.assertEqual((self.hp("kim"), self.hp("ann"), len(self.story("damage_taken"))), (18, 18, 2))
        self.assertIn("18", self.line(dm, "Kim Ironhand").first.inner_text())

    def test_a_lost_answer_leaves_no_foe_without_the_spell(self):
        """The heroes are the server's and the foes are here: the second press lays on both what the first one could not say."""
        self.keep("characters", wizard(concentration="Hold Person", concentrationId="h-1", toGive=[{"act": "act-0001", "name": "Hold Person", "key": "hold-person", "held": "h-1"}]))
        dm = self.dm_page
        dm.reload()
        self.shows(dm, "Everyone")
        dm.evaluate(FALLS, LOW)
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          const all = await (await fetch('/data/compendium/monsters.json')).json(); const list = all.monsters || all;
          r.addMonsters(list.find((m) => m.name === 'Bandit'), 1); }""")
        self.press(dm, "Everyone")
        self.press(dm, "Roll initiative & start")
        self.assertEqual(self.post("/api/events", CAST).status // 100, 2)
        self.press(dm, "Ask for the save")
        dm.fill("[data-keep^='call:damage']", "4")
        for who in ("Ann Ashdown", "Bandit"):
            if dm.get_attribute(f".call-who button:text-is('{who}')", "aria-pressed") != "true":
                dm.click(f".call-who button:text-is('{who}')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click(".call-open button[aria-label='Ann Ashdown failed']")
        left = [3]

        def lose(route):
            if not left[0]:
                return route.fallback()
            left[0] -= 1
            route.fetch()
            return route.abort()
        dm.route(DOOR, lose)
        dm.click(crew.APPLY)
        self.shows(dm, "Press Apply again. Nobody is hurt twice.", "#toast")
        self.came(lambda: [e["name"] for e in self.disk("characters", "ann").get("effects") or []], ["Hold Person"])
        self.until(dm, "async () => (await import('/core/store.js')).getState().characters.find((c) => c.id === 'ann').effects?.length === 1")
        dm.click(crew.APPLY)
        self.until(dm, "() => !document.querySelector('.call-open')")
        self.came(lambda: dm.evaluate("""async () => { const { state: s } = await import('/modes/dm/runner.js'); const c = s.combatants.find((x) => x.name === 'Bandit');
          return [c.hpMax - c.hp, (s.effects?.[c.id] || []).map((e) => e.name)]; }"""), [4, ["Hold Person"]])
        self.assertEqual([e["name"] for e in self.disk("characters", "ann")["effects"]], ["Hold Person"])
        self.assertEqual(dm.crashed, [])

    def test_a_foes_spell_is_on_the_sheet_and_on_the_row(self):
        dm = self.dm_page
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          const all = await (await fetch('/data/compendium/monsters.json')).json(); const list = all.monsters || all;
          for (const n of ['Lich', 'Ogre']) r.addMonsters(list.find((m) => m.name === n), 1); }""")
        self.press(dm, "Everyone")
        self.press(dm, "Roll initiative & start")
        for _ in range(6):
            if "Lich's turn" in dm.inner_text(".fight-now"):
                break
            self.press(dm, "Next turn")
            dm.wait_for_timeout(200)
        dm.click(".acts-spells button[aria-label='Frightening Gaze: Fear: ask for the save']")
        for who in ("Ann Ashdown", "Ogre"):
            dm.click(f".call-who button:text-is('{who}')")
        dm.click(".call-form button:text-is('Ask 2')")
        dm.click(".call-open li:has-text('Ann Ashdown') button:text-is('Failed')")
        gave = []
        dm.route("**/api/give", lambda r: (gave.append((r.request.post_data_json or {}).get("do")), r.fallback()))
        dm.locator(".call-open button.act:text-matches('^(Apply|Done)')").click()
        dm.wait_for_selector(".call-open", state="detached")
        self.came(lambda: [e["name"] for e in self.disk("characters", "ann").get("effects") or []], ["Fear"])
        self.came(lambda: dm.evaluate("""async () => { const { state: s } = await import('/modes/dm/runner.js');
          return (s.effects?.[s.combatants.find((c) => c.name === 'Ogre').id] || []).map((e) => e.name); }"""), ["Fear"])
        self.assertNotIn("give", gave)
        self.assertEqual(dm.crashed, [])
