"""What a foe has to be hit with is the DM's to tell.

The number is taken off at the server, on every road to a phone: the fight, the
list of fights, the looks of a seat, and the Story. A switch beside the one for
hit points sends it, and it is off until the DM presses it.
"""
from __future__ import annotations

import json
import unittest

import tests.test_cards as cards
from tests._harness import table
from tests.test_cards import AtTheTable
from tests.test_foes_hidden import ANN, AT, DM, foe, hero, lined
from tests.test_private import Seated

setUpModule, tearDownModule = cards.setUpModule, cards.tearDownModule

ROWS = (hero("c1", "ann", "Ann", ac=15), hero("c2", "bo", "Bo", ac=16, side="enemy"),
        foe("c3", "Zorg", ac=87, conditions=[]), {**foe("c4", "Quill", ac=86, conditions=[]), "kind": "custom", "side": "ally"})


def running(**more):
    return lined(*ROWS, **{"started": True, "round": 1, "fightId": "f-1", "showMonsterHp": False, **more})


class TheRecord(unittest.TestCase):
    def worth(self, fight, who):
        return {c["name"]: c.get("ac") for c in table.redact_encounter(fight, who)["combatants"]}

    def test_no_word_from_the_dm_is_a_no(self):
        for more in ({}, {"showMonsterAc": False}, {"showMonsterAc": None}, {"showMonsterAc": "no"}, {"showMonsterHp": True}):
            with self.subTest(more):
                self.assertEqual(self.worth(running(**more), ANN), {"Ann": 15, "Bo": None, "Zorg": None, "Quill": None})
                self.assertNotIn("zorg", {c.get("monsterId") for c in table.redact_encounter(running(**more), ANN)["combatants"]})

    def test_a_hero_among_the_foes_is_read_by_their_own_player(self):
        self.assertEqual(self.worth(running(), {**ANN, "characterIds": ["bo"]})["Bo"], 16)

    def test_the_dm_shows_it_and_the_hit_points_stay_hidden(self):
        fight = running(showMonsterAc=True)
        self.assertEqual(self.worth(fight, ANN), {"Ann": 15, "Bo": 16, "Zorg": 87, "Quill": 86})
        self.assertNotIn("hp", table.redact_encounter(fight, ANN)["combatants"][2])
        self.assertEqual(table.redact_encounter(running(), DM), running())
        self.assertEqual(table.redact_encounter(running(), None), running(), "with no table there is nobody to hide it from")

    def test_the_story_says_it_hit_and_not_what_it_had_to_reach(self):
        line = {"type": "attack", "characterId": "ann", "payload": {"weapon": "Mace", "total": 88, "ac": 87, "hit": True}}
        for who in (ANN, {**ANN, "characterIds": []}, {"id": None, "role": "unseated", "characterIds": []}):
            self.assertEqual(table.redact_events([line], who)[0]["payload"], {"weapon": "Mace", "total": 88, "hit": True})
        self.assertEqual(table.redact_events([line], DM), [line])


class AtTheDoors(Seated):
    def test_every_road_to_a_phone(self):
        self.assertEqual(self.put(AT, running(), token=self.dm).status, 200)
        self.post("/api/events", {"id": "e-1", "type": "attack", "characterId": "ann", "payload": {"total": 9, "ac": 87}}, token=self.dm)
        roads = [(path, token) for path in (AT, f"{AT}?whole=1", "/api/encounters", "/api/encounters?whole=1", "/api/events", "/api/changes?since=0")
                 for token in (self.ann, None)] + [(f"{AT}?as=p-ann", self.dm), (f"{AT}?as=p-everybody", self.dm)]
        for path, token in roads:
            raw = self.get(path, token=token).raw.decode()
            self.assertNotRegex(raw, r"\b8[67]\b", (path, token))
        self.assertIn('87', self.get(AT, token=self.dm).raw.decode())
        # A refused save answers with what is stored.
        for method, body in ((self.put, running()), (self.delete, None)):
            self.assertNotRegex((method(AT, body, token=self.ann) if body else method(AT, token=self.ann)).raw.decode(), r"\b8[67]\b")

    def test_a_monster_of_the_dms_own(self):
        king = {"id": "zorg", "name": "Zorg", "ac": 87, "acText": "", "acNote": "87 with a shield", "hp": 40, "cr": 1, "crText": "1"}
        self.sandbox.write_record("custom-monsters", "zorg", king)
        fight = lined(*ROWS[:2], {**foe("c3", "Zorg", ac=87, conditions=[]), "monsterId": "zorg"}, started=True, round=1, fightId="f-1", showMonsterHp=False)
        own = lambda: [m.get("name") for m in self.get("/api/custom-monsters", token=self.ann).body]
        for shown in (False, True):
            self.assertEqual(self.put(AT, {**fight, "showMonsterAc": shown}, token=self.dm).status, 200)
            for path in ("/api/custom-monsters", "/api/custom-monsters/zorg"):
                for token in (self.ann, None):
                    self.assertNotRegex(self.get(path, token=token).raw.decode(), r"\b87\b", (path, shown))
        self.assertEqual((own(), self.get(AT, token=self.ann).body["combatants"][2].get("ac")), (["Zorg"], 87))
        self.assertEqual(self.get("/api/custom-monsters/zorg", token=self.dm).body["acNote"], "87 with a shield")
        self.assertEqual(self.get("/api/custom-monsters/zorg", token=self.dm).body["ac"], 87)
        # Kept back, with the switch on and the odds in full: the fight says the number the DM shows, and which monster it is nobody is told.
        self.sandbox.write_record("custom-monsters", "zorg", {**king, "dmOnly": True})
        self.sandbox.write_record("campaigns", "c", {"id": "c", "name": "C", "active": True, "day": 1, "tableRules": {"set": {"odds": {"settings": {"show": "numbers"}}}}})
        self.assertEqual(own(), [])
        self.assertEqual(self.get("/api/custom-monsters/zorg", token=self.ann).status, 404)
        row = self.get(AT, token=self.ann).body["combatants"][2]
        self.assertEqual((row["ac"], "monsterId" in row, "hp" in row), (87, False, False))

    def test_an_older_page_of_the_dm_does_not_turn_the_switch(self):
        self.assertEqual(self.put(AT, running(showMonsterAc=True), token=self.dm).status, 200)
        self.assertEqual(self.get(AT, token=self.ann).body["combatants"][2]["ac"], 87)
        self.assertEqual(self.put(AT, running(), token=self.dm).status, 200)
        self.assertNotIn("ac", self.get(AT, token=self.ann).body["combatants"][2], "a page without the field")


class OnTheScreens(AtTheTable):
    def test_the_switch_works_on_an_open_phone_both_ways(self):
        fight = lined(hero("c1", "kim", "Kim Ironhand"), foe("c3", "Zorg", ac=17, conditions=[]), started=True, round=1, fightId="f-1", edit=1)
        fight = {k: v for k, v in fight.items() if k not in ("by",)}
        self.assertEqual(self.request("PUT", AT, fight, token=self.dm).status, 200)
        kim = self.open("fight", token=self.kim)
        # On a phone the order with its numbers is behind the round, and a tap on a foe says the rest.
        sheet = ".action-sheet"
        row = f"{sheet} .order .combatant:nth-child(3)"
        kim.click(".f-round")
        self.shows(kim, "AC ?", row)
        self.shows(kim, "The DM keeps the Armor Class of foes hidden", sheet)
        self.shows(kim, "AC 1", f"{sheet} .order .combatant:nth-child(2)")
        dm = self.open("dm-stage", token=self.dm)
        self.press(dm, "Enemy AC: hidden")
        self.shows(kim, "AC 17", row)
        self.assertNotIn("Armor Class of foes", kim.inner_text(sheet))
        self.assertTrue(json.loads((self.sandbox.data / "encounters" / "current.json").read_text(encoding="utf-8"))["showMonsterAc"])
        kim.click(f"{sheet} .sheet-x")
        kim.click("main .is-foes button")
        self.shows(kim, "Armor Class 17.", "main .room-closer")
        self.press(dm, "Enemy AC: shown")
        kim.wait_for_function("() => !document.querySelector('main').innerText.includes('17')")
        kim.click(".f-round")
        self.shows(kim, "AC ?", row)
        self.assertNotIn("17", kim.evaluate("async () => JSON.stringify((await (await import('/core/db.js')).db.get('encounters', 'current')).combatants[1])"))
        self.assertEqual((kim.crashed, dm.crashed), ([], []))


if __name__ == "__main__":
    unittest.main()
