"""No player learns of a foe before the DM rolls initiative.

The first half asks the server by hand, as a curious player would: the fight
itself, the change feed, the Story, a list for a backup and the doors that take
the name of a row. The second half drives a desk and two phones.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_cards as cards
from tests._harness import Sandbox, table
from tests.test_cards import AtTheTable
from tests.test_private import Seated

setUpModule, tearDownModule = cards.setUpModule, cards.tearDownModule

AT = "/api/encounters/current"
DM = {"id": "p-dm", "role": "dm", "characterIds": []}
ANN = {"id": "p-ann", "role": "player", "characterIds": ["ann"]}


def hero(rid, who, name, **more):
    return {"id": rid, "kind": "pc", "characterId": who, "side": "ally", "name": name, "level": 3, "ac": 15, "hp": 20, "hpMax": 20,
            "temp": 0, "init": None, "initMod": 2, "conditions": [], "notes": "", **more}


def foe(rid, name, **more):
    return {"id": rid, "kind": "monster", "monsterId": "zorg", "side": "enemy", "name": name, "ac": 13, "hp": 9, "hpMax": 9, "temp": 0,
            "init": None, "initMod": 1, "conditions": ["Prone"], "notes": "SECRETNOTE", "xp": 50, "tell": "SECRETTELL",
            "x": .4, "y": .5, "picture": "SECRETPIC", **more}


def lined(*rows, **more):
    return {"id": "current", "name": "SECRETNAME", "round": 0, "turn": 0, "started": False, "showMonsterHp": True, "fightId": None,
            "edit": 7, "by": "desk", "gone": [], "timers": [], "call": None, "notes": None, "updatedAt": "2026-12-27T10:00:00Z",
            "combatants": list(rows), **more}


FULL = lined(
    foe("c1", "Zorg 1"), foe("c2", "Zorg 2", hp=2), hero("c3", "ann", "Ann", x=.1, y=.2, initBy="player", init=14),
    foe("c4", "Zorg 3", side="ally"), {**foe("c5", "Zorg Prime"), "kind": "custom", "side": "ally"}, hero("c6", "bo", "Bo"),
    timers=[{"id": "t9", "on": "c3", "name": "Zorg grip", "at": "end", "whose": "c1", "turns": 2}, {"id": "t8", "on": "c1", "name": "Dodging", "at": "never"}],
    call={"id": "s-1", "ability": "dex", "dc": 13, "label": "Zorg breath", "showDc": False, "targets": ["c1", "c3", "c6"],
          "answers": {"c1": {"total": 9}, "c6": {"total": 12, "nat": 10, "by": "player", "pass": False}}},
    effects={"c1": [{"id": "e1", "name": "Zorgmark", "from": {"hero": "ann", "name": "Ann"}, "time": {}, "rules": []}]},
    casts={"e": 1}, asked=["e"], heard=["h"], struck=["s"], early=["y"], mystery="zorg")
TELLS = re.compile(r"zorg|secret|monster|enemy|\bc\d\b|desk|updatedAt|edit|showMonsterHp", re.I)


class TheRecord(unittest.TestCase):
    """redact_encounter, as a function."""

    def setUp(self):
        self.sb = Sandbox().__enter__()
        self.addCleanup(self.sb.__exit__, None, None, None)

    def test_only_the_heroes_are_in_it(self):
        out = table.redact_encounter(FULL, ANN)
        self.assertEqual([c["name"] for c in out["combatants"]], ["Ann", "Bo"])
        self.assertEqual((out["started"], out["round"], out["turn"]), (False, 0, 0))
        self.assertIsNone(TELLS.search(json.dumps(out)), out)
        ann = out["combatants"][0]
        self.assertEqual((ann["characterId"], ann["init"], ann["initBy"], ann["hp"], ann["x"]), ("ann", 14, "player", 20, .1))

    def test_a_save_that_is_asked_reaches_the_heroes_and_names_nobody(self):
        call = table.redact_encounter(FULL, ANN)["call"]
        rows = {c["name"]: c["id"] for c in table.redact_encounter(FULL, ANN)["combatants"]}
        self.assertEqual((call["id"], call["ability"], call["targets"]), ("s-1", "dex", [rows["Ann"], rows["Bo"]]))
        self.assertEqual(call["answers"], {rows["Bo"]: {"total": 12, "nat": 10, "by": "player"}})
        self.assertNotIn("dc", call)
        only = {**FULL, "call": {**FULL["call"], "targets": ["c1"], "answers": {}}}
        self.assertNotIn("call", table.redact_encounter(only, ANN))

    def test_without_a_hero_there_is_no_fight_at_all(self):
        for rows in ((), (foe("c1", "Zorg"),), (foe("c1", "Zorg", side="ally"),), (hero("c1", "zorg", "Zorg", side="enemy"),), ("odd",)):
            self.assertIsNone(table.redact_encounter(lined(*rows), ANN), rows)
        self.assertIsNone(table.redact_encounter({"id": "current"}, ANN))

    def test_the_dm_and_a_game_without_a_table_have_all_of_it(self):
        for who in (DM, None):
            self.assertEqual(table.redact_encounter(FULL, who), FULL)

    def test_once_it_began_everybody_is_there_and_what_was_hidden_stays_so(self):
        self.sb.write_record("maps", "m-secret", {"id": "m-secret", "shown": False})
        rows = [foe("c1", "Zorg 1", mapId="m-secret"), hero("c3", "ann", "Ann")]
        out = table.redact_encounter(lined(*rows, started=True, round=1, fightId="f-1", showMonsterHp=False), ANN)
        self.assertEqual([c["id"] for c in out["combatants"]], ["c1", "c3"])
        zorg = out["combatants"][0]
        self.assertEqual((zorg["band"], zorg["hpHidden"]), ("unhurt", True))
        for key in ("hp", "hpMax", "xp", "x", "y", "mapId"):
            self.assertNotIn(key, zorg)


class AtTheDoors(Seated):
    """Every way to the server that a phone has."""

    def line_up(self, *rows, **more):
        res = self.put(AT, lined(*rows, **more), token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def news(self, token, since):
        got = self.get(f"/api/changes?since={since}", token=token).body
        return got["rev"], [(c["kind"], c["id"]) for c in got["changes"]]

    def test_the_fight_the_list_and_the_look_as_a_player(self):
        self.line_up(foe("c1", "Zorg"))
        self.assertEqual(self.get(AT, token=self.ann).status, 404)
        self.assertEqual(self.get("/api/encounters", token=self.ann).body, [])
        self.assertEqual(self.get(AT, token=self.dm).body["combatants"][0]["name"], "Zorg")
        self.sandbox.write_record("encounters", "current", FULL)
        for path, token in ((AT, self.ann), (f"{AT}?as=p-ann", self.dm), (f"{AT}?whole=1", self.ann), ("/api/encounters?whole=1", self.ann), (AT, None)):
            raw = self.get(path, token=token).raw.decode()
            self.assertIn("Bo", raw, path)
            self.assertIsNone(TELLS.search(raw), (path, raw))
        self.assertEqual(len(self.get(AT, token=self.dm).body["combatants"]), 6, "the DM's second device")

    def test_the_change_feed_does_not_count_the_foes(self):
        self.line_up(hero("c1", "ann", "Ann"))
        rev, _ = self.news(self.ann, 0)
        for n in range(1, 4):
            self.line_up(hero("c1", "ann", "Ann", hp=20 - n), *(foe(f"c{i + 1}", f"Zorg {i}") for i in range(1, n + 1)))
        now, seen = self.news(self.ann, rev)
        self.assertEqual({k for k, _ in seen}, {"pages"}, "as every save of a hidden page is")
        self.assertEqual({i for _, i in seen}, {None})
        _, mine = self.news(self.dm, rev)
        self.assertEqual(mine, [("encounters", "current")] * 3, "the DM's second device hears of each")
        # A hero added is news, and so is the start.
        self.line_up(hero("c1", "ann", "Ann"), hero("c9", "bo", "Bo"), foe("c2", "Zorg 1"))
        now, seen = self.news(self.ann, now)
        self.assertEqual(seen, [("encounters", "current")])
        self.line_up(hero("c1", "ann", "Ann"), hero("c9", "bo", "Bo"), foe("c2", "Zorg 1"), started=True, round=1, fightId="f-1")
        now, seen = self.news(self.ann, now)
        self.assertEqual(seen, [("encounters", "current")])
        self.assertEqual([c["name"] for c in self.get(AT, token=self.ann).body["combatants"]], ["Ann", "Bo", "Zorg 1"])

    def test_the_next_fight_is_hidden_again_and_so_is_putting_it_away(self):
        self.line_up(foe("c1", "Zorg"), started=True, round=1, fightId="f-1")
        rev, _ = self.news(self.ann, 0)
        self.assertEqual(self.delete(AT, token=self.dm).status, 200)
        rev, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("encounters", "current")], "that it is over is said")
        self.line_up(foe("c2", "Zorg Prime"))
        self.assertEqual(self.get(AT, token=self.ann).status, 404)
        self.assertEqual(self.delete(AT, token=self.dm).status, 200)
        _, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("pages", None)] * 2)

    def test_the_story_names_nobody_before_the_start(self):
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), {**foe("c3", "Quill"), "kind": "custom", "side": "ally"})
        rev, _ = self.news(self.ann, 0)

        def say(kind, payload, who=None, token=self.dm, **more):
            res = self.post("/api/events", {"id": f"e-{kind}-{len(str(payload))}", "type": kind, "characterId": who, "payload": payload, **more}, token=token)
            self.assertEqual(res.status, 200, res.raw)
        say("damage_dealt", {"target": "Zorg 1", "amount": 4, "via": "stage"})
        say("damage_taken", {"target": "Quill", "amount": 4, "via": "stage"})
        say("kill", {"name": "Zorg 1", "target": "Zorg 1"}, "ann")
        say("concentration_broken", {"spell": "Hold Person"})
        say("effect_given", {"name": "Bane", "to": ["Ann", "Zorg 1"]}, "ann")
        _, seen = self.news(self.ann, rev)
        self.assertEqual(seen, [("pages", None)] * 5)
        self.assertEqual(self.get("/api/events", token=self.ann).body, [])
        self.assertEqual(self.get("/api/events?as=p-everybody", token=self.dm).body, [], "what a recap is drafted from")
        self.assertEqual(len(self.get("/api/events", token=self.dm).body), 5)
        # What the heroes do goes on being said, and so does what the DM tells of a person of that name.
        say("damage_taken", {"target": "Ann", "amount": 3, "via": "dm"}, "ann")
        say("initiative", {"total": 14}, "ann", self.ann)
        say("npc_met", {"name": "Quill"}, "ann")
        self.assertEqual([e["type"] for e in self.get("/api/events", token=self.ann).body], ["damage_taken", "initiative", "npc_met"])
        # The desk's fight starts a moment before the record says so.
        say("damage_dealt", {"target": "Zorg 1", "amount": 4}, None, fightId="f-1")
        self.assertEqual(self.get("/api/events", token=self.ann).body[-1]["type"], "damage_dealt")

    def test_a_player_can_neither_mark_a_line_nor_ask_with_one(self):
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"))
        for name in ("Zorg 1", "Nobody"):
            self.post("/api/events", {"id": f"e-{name}", "type": "damage_dealt", "characterId": "ann", "unmet": True,
                                      "payload": {"target": name, "amount": 1}}, token=self.ann)
        self.assertEqual([e["payload"]["target"] for e in self.get("/api/events", token=self.ann).body], ["Zorg 1", "Nobody"])

    def test_a_row_that_is_not_known_yet_is_one_that_is_not_there(self):
        for who, name in (("ann", "Ann"), ("bo", "Bo")):
            self.sandbox.write_record("characters", who, {"id": who, "name": name, "hp": {"current": 5, "max": 20}, "inventory": [], "effects": [],
                                                          "classes": [{"class": "cleric", "level": 3}]})
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"), {**foe("c3", "Quill"), "kind": "custom", "side": "ally"})

        def ask(row, n, **more):
            return self.post("/api/give", {"act": f"act-{row}-{n}", "by": "ann", "to": [{"row": row}], **more}, token=self.ann)
        for n, more in enumerate(({"do": "give", "key": "bless"}, {"do": "heal", "amount": 3})):
            none = ask("c77", n, **more)
            for row in ("c2", "c3"):
                got = ask(row, n, **more)
                self.assertEqual((got.status, got.raw), (none.status, none.raw), (row, more))
                self.assertEqual(got.status, 404)
        lift = [self.post("/api/give", {"act": f"act-lift-{r}", "do": "end", "on": {"row": r}, "effect": "e"}, token=self.ann) for r in ("c2", "c77")]
        self.assertEqual((lift[0].status, lift[0].raw), (lift[1].status, lift[1].raw))

    def test_what_a_foe_lays_on_a_hero_before_the_start_does_not_say_who(self):
        self.sandbox.write_record("characters", "ann", {"id": "ann", "name": "Ann", "hp": {"current": 5, "max": 20}, "effects": []})
        self.line_up(hero("c1", "ann", "Ann"), foe("c2", "Zorg 1"))
        res = self.post("/api/give", {"act": "act-dm-1", "do": "give", "by": "c2", "to": [{"hero": "ann"}],
                                      "own": {"name": "Hex", "says": "", "rules": []}, "time": {}}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        raw = self.get("/api/characters/ann", token=self.ann).raw + self.get("/api/events", token=self.ann).raw
        self.assertIn(b"Hex", raw)
        self.assertNotIn(b"Zorg", raw)
        self.assertNotIn(b'"c2"', raw)


class OnTheScreens(AtTheTable):
    WAITS = "The DM has not rolled initiative yet"
    TOLD = "Players do not see the foes yet"

    def rows(self, page):
        return page.locator(".order .c-who strong").all_inner_texts()

    def how_many(self):
        there = (self.sandbox.data / "encounters/current.json").exists()
        return len(self.disk("encounters", "current")["combatants"]) if there else 0

    def line_up(self, *rows, **more):
        res = self.request("PUT", AT, {**lined(*rows), **more}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def test_from_the_line_up_to_the_start_and_to_the_next_one(self):
        self.keep("custom-monsters", {"id": "zorg", "name": "Zorg", "ac": 13, "hp": 9, "cr": "1/4", "xp": 50, "abilities": {}, "actions": []})
        desk = self.open("dm-stage", role="dm", token=self.dm)
        kim, bo = self.open("table", token=self.kim), self.open("now", token=self.bo)
        add = desk.get_by_label("Monster name")
        add.wait_for()
        self.assertEqual(desk.get_by_text(self.TOLD).count(), 0, "nobody is lined up")

        def bring(n):
            desk.get_by_label("How many").first.fill(str(n))
            add.fill("Zorg")
            desk.click(".builder-found button:has-text('Zorg')")
        bring(2)
        desk.get_by_text(self.TOLD).wait_for()
        self.came(self.how_many, 2)
        kim.wait_for_timeout(900)
        for page in (kim, bo):
            self.assertNotIn("Zorg", page.locator("body").inner_text())
            self.assertNotIn("initiative yet", page.locator("body").inner_text())
        self.shows(kim, "No fight running", "main")
        desk.click("button:text-is('+ Kim Ironhand')")
        self.shows(kim, self.WAITS, "main")
        kim.click("[data-door='lined']")
        self.shows(kim, self.WAITS, ".action-sheet")
        self.assertEqual(self.rows(kim), ["Kim Ironhand - you"])
        self.assertIn("You can roll your own initiative now", kim.locator(".action-sheet").inner_text())
        said = kim.locator("body").inner_text()
        for words in ("Zorg", "enemy", "1 in the fight", "3 in the fight"):
            self.assertNotIn(words, said)
        kim.click(".action-sheet .sheet-act")
        self.assertIsNone(kim.query_selector(".moment-fight"))
        self.assertIn("players do not see this one yet", desk.locator("main .order").inner_text())
        self.assertNotIn("players see:", desk.locator("main .order").inner_text())
        # Their own roll, before the start, still gets to the desk.
        self.request("POST", "/api/events", {"id": "e-i", "type": "initiative", "characterId": "kim", "payload": {"total": 19}}, token=self.kim)
        self.came(lambda: [c.get("init") for c in self.disk("encounters", "current")["combatants"] if c["kind"] == "pc"], [19])

        desk.click("button:text-is('Roll initiative & start')")
        for page in (kim, bo):
            page.wait_for_selector(".moment-fight")
            self.assertIn("Zorg \u00d72", page.locator(".moment-fight").inner_text())
        self.until(kim, "() => location.hash === '#fight' && document.querySelectorAll('.room-one.is-foe').length === 2")
        self.assertEqual(desk.get_by_text(self.TOLD).count(), 0)

        desk.click("button:text-is('Clear')")
        self.shows(kim, "The fight is over.", "main")
        bring(3)
        self.came(self.how_many, 3)
        kim.wait_for_timeout(900)
        for page in (kim, bo):
            self.assertNotIn("Zorg", page.locator("body").inner_text())

    def test_looking_as_a_player_shows_what_the_player_sees(self):
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"))
        desk = self.open("dm-stage", role="dm", token=self.dm)
        self.shows(desk, "Zorg 1", "main")
        desk.click("[data-keep='look-as']")
        seen = desk.frame_locator(".look-as iframe").locator("main")
        seen.get_by_text(self.WAITS).first.wait_for()
        self.assertNotIn("Zorg", seen.inner_text())

    def test_a_save_asked_before_the_start_is_not_asked_again_after_it(self):
        call = {"id": "s-1", "ability": "dex", "dc": 13, "label": "Zorg breath", "showDc": False, "targets": ["c1", "c2"], "answers": {}}
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"), call=call)
        kim = self.open("pack", token=self.kim)
        kim.wait_for_selector(".card-up .save-ask")
        self.assertNotIn("Zorg", kim.locator("body").inner_text())
        kim.locator(".card-up input").fill("14")
        kim.click(".card-up button:text-is('Send')")
        gone = "() => ![...document.querySelectorAll('.save-ask input')].some((n) => n.getClientRects().length)"
        self.until(kim, gone)
        self.line_up(foe("c1", "Zorg 1"), hero("c2", "kim", "Kim Ironhand"), call=call, started=True, round=1, fightId="f-1")
        self.until(kim, "() => document.querySelector('.room-order')")
        kim.wait_for_timeout(400)
        self.assertTrue(kim.evaluate(gone))
        self.assertIn("sent to the DM", kim.locator("main").inner_text())


if __name__ == "__main__":
    unittest.main()
