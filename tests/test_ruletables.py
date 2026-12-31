"""The tables that rules of the table are rolled on: what the file holds, what a
DM writes, a pile that remembers, and the offers in a fight, with a phone that
is open all the while. Nothing happens to anybody before the DM presses.
"""
from __future__ import annotations

import json
import re
import unittest

from tests._harness import table  # noqa: F401  (puts tools/ on the path)
from tests.test_items import NODE, ask, data
from tests.test_v37_fight import FALLS, Table, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)
from tools import giving

TABLES = data("rule-tables.json")["tables"]
RULES = {r["id"]: r for r in data("table-rules.json")["rules"]}
SPAN = re.compile(r"[1-9]d(4|6|8|10|12|20)(\*\d+)?\Z")


class TheFile(unittest.TestCase):
    def test_every_rule_with_a_table_has_one_and_no_other(self):
        want = {i for i, r in RULES.items() if "dm:table" in r.get("hooks", [])} - {"no-putting-back", "random-tables"}      # one says how to draw, the other holds the DM's own
        self.assertEqual({t["rule"] for t in TABLES}, want)
        self.assertEqual(len({t["id"] for t in TABLES}), len(TABLES))

    def test_every_line_can_be_rolled_and_given(self):
        """What a line lays is what the server takes from a DM, with the longest its die can say."""
        for t in TABLES:
            tos = [r["to"] for r in t["rows"]]
            self.assertEqual(tos, sorted(set(tos)), t["id"])
            for r in t["rows"]:
                with self.subTest(f"{t['id']} {r['to']}"):
                    self.assertLess(len(r["says"]), 200)
                    self.assertNotRegex(r["says"], r"[;!–—]| - ")
                    self.assertEqual("down" in r, bool(t.get("pile")))
                    if "hurt" in r:
                        self.assertIn(r["hurt"]["type"], giving.DAMAGE)
                        self.assertRegex(r["hurt"]["dice"], r"\A\dd\d+\Z")
                    if "lay" in r:
                        lay = r["lay"]
                        kept = giving.own_effect(lay)
                        self.assertEqual(kept["rules"], lay["rules"])
                        self.assertTrue(lay["rules"] or lay.get("says"))
                        time = dict(lay["time"])
                        for k in ("rounds", "minutes"):
                            if isinstance(time.get(k), str):
                                self.assertRegex(time[k], SPAN)
                                n, sides, times = re.match(r"(\d)d(\d+)(?:\*(\d+))?", time[k]).groups()
                                time[k] = int(n) * int(sides) * int(times or 1)
                        self.assertEqual(giving.plain_time(time), time)


@unittest.skipUnless(NODE, "needs node")
class Rolling(unittest.TestCase):
    def test_the_die_and_the_line(self):
        got = ask("""const T = await import(app + 'core/ruletables.js');
          const t = { rows: [{ to: 2, says: 'a' }, { to: 3, says: 'b' }, { to: 6, says: 'c' }] };
          const at = (x) => { const r = T.rollOn(t, { float: () => x }); return [r.total, r.i, r.dice]; };
          const falls = { d: (n) => n, float: () => 0.99, int: (a, b) => b };
          console.log(JSON.stringify([at(0), at(0.34), at(0.999), [0, 1, 2].map((i) => T.spanSays(t, i)),
            T.stillIn(t, [1]), T.stillIn(t, undefined), T.timeOf({ rest: 'long' }), typeof T.timeOf({ minutes: '1d4*60' }).minutes, T.timeOf({ minutes: '1d4*60' }).minutes % 60]))""")
        self.assertEqual(got, [[1, 0, "1d6"], [3, 1, "1d6"], [6, 2, "1d6"], ["1 to 2", "3", "4 to 6"], [0, 2], [0, 1, 2], {"rest": "long"}, "number", 0])

    def test_what_a_dm_types(self):
        got = ask("""const T = await import(app + 'core/ruletables.js'); const r = (s, o) => { const x = T.rowsFrom(s, o); return x.wrong ? 'wrong' : x.rows.map((y) => [y.to, y.says, ...(y.down ? [y.down] : [])]); };
          const back = T.textOf({ rows: T.rowsFrom('1-3 a\\n4 b').rows });
          console.log(JSON.stringify([r('a\\n\\n b '), r('1-3 a\\n4. b\\n5 to 6: c'), r('3 wolves\\n12 bandits'), r('1. a\\n3. b'), r('one'), r(''), r('up / down\\nx', { pile: true }), r('up / down\\nx'), back,
            T.textOf({ rows: T.rowsFrom('a / b\\nc', { pile: true }).rows }), r('1-6 a\\n7-10 b')]))""")
        self.assertEqual(got, [[[1, "a"], [2, "b"]], [[3, "a"], [4, "b"], [6, "c"]], [[1, "3 wolves"], [2, "12 bandits"]], "wrong", "wrong", "wrong",
                               [[1, "up", "down"], [2, "x"]], [[1, "up / down"], [2, "x"]], "1-3 a\n4 b", "a / b\nc", [[6, "a"], [10, "b"]]])


class AtTheTable(Table):
    def lay(self, rules, hidden=None):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 6, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)
        if hidden:
            self.keep("rules-dm", {"id": "c", "hidden": {"set": hidden, "own": []}})

    def screen(self, tab):
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.evaluate("(t) => { location.hash = `#dm-screen/${t}`; }", tab)
        dm.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        return dm

    def fighting(self):
        dm = self.desk()
        dm.wait_for_function("async () => (await import('/core/store.js')).getState().tableRules")
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("() => { location.hash = '#dm-screen/combat'; }")
        dm.wait_for_selector("main [data-rendered='dm-screen'] .desk-side")
        return dm

    def rolled(self):
        return [e["payload"] for e in self.story("rule_roll")]

    def test_a_players_natural_1_is_offered_and_given_by_a_press(self):
        self.lay({"fumbles": {"on": True, "settings": {"who": "heroes"}}})
        dm = self.fighting()
        fight = dm.evaluate("async () => (await import('/modes/dm/runner.js')).state.fightId")
        for n in (1, 2):
            self.assertEqual(self.post("/api/events", {"id": "nat-1", "type": "fumble", "characterId": "kim", "campaignId": "c", "fightId": fight, "payload": {"on": "Longsword"}}, token=self.kim).status, 200)
        self.shows(dm, "Kim Ironhand rolled a natural 1 with Longsword: Fumbles.", "main")
        self.assertEqual(self.rolled(), [])
        dm.evaluate(FALLS, 0.32)                     # a 7 on the d20
        dm.click("[data-press^='moment|'] button:text-is('Roll on the table')")
        self.shows(dm, "Off balance. The next one to strike back has an easier time.", ".table-came")
        self.came(lambda: [(p["total"], p["dice"], p["hero"], p["rule"]) for p in self.rolled()], [(7, "1d20", "kim", "fumbles")])
        self.assertFalse(self.disk("characters", "kim").get("effects"), "nothing before the press")
        dm.click(".table-came button:has-text('Give Kim Ironhand')")
        self.came(lambda: [(e["name"], e["rules"]) for e in self.disk("characters", "kim").get("effects", [])], [("Off balance", [{"type": "ac_bonus", "value": -2}])])
        self.shows(dm, "Kim Ironhand has it: Off balance", ".table-came")
        # The phone is sent the number of a rule it was shown, and none of the words.
        seen = [e for e in self.get("/api/events", token=self.kim).body if e["type"] == "rule_roll"]
        self.assertEqual([(e["payload"]["total"], "says" in e["payload"]) for e in seen], [(7, False)])
        dm.click(".table-came button:text-is('Put it away')")
        dm.wait_for_selector(".table-came", state="detached")
        self.assertEqual(dm.locator("[data-press^='moment|']").count(), 0, "it is asked once")
        self.assertEqual(dm.crashed, [])

    def test_a_screen_that_was_left_and_opened_again_still_says_it_by_itself(self):
        """The ear for the DM's other screens heard it first, and the Screen drew nothing."""
        self.lay({"fumbles": {"on": True}})
        self.fighting().close()
        dm = self.screen("combat")
        for place in ("dm-mechanics", "dm-screen/combat"):
            dm.evaluate("(h) => { location.hash = '#' + h; }", place)
            dm.wait_for_selector(f"main [data-rendered='{place.split('/')[0]}'] button:visible")
        self.shows(dm, "Kim Ironhand's turn", ".desk-middle")
        fight = dm.evaluate("async () => (await import('/modes/dm/runner.js')).state.fightId")
        for i, on in (("nat-1", "Longsword"), ("nat-2", "Dagger")):
            self.assertEqual(self.post("/api/events", {"id": i, "type": "fumble", "characterId": "kim", "campaignId": "c", "fightId": fight, "payload": {"on": on}}, token=self.kim).status, 200)
            self.shows(dm, f"rolled a natural 1 with {on}", ".desk-middle")

    def test_a_great_wound_is_offered_once_and_a_secret_writes_nothing(self):
        self.lay({}, hidden={"lingering-injuries": {"on": True, "settings": {"crit": True, "down": True}}})
        dm = self.fighting()
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); const kim = r.state.combatants.find((c) => c.characterId === 'kim');
          await r.blow(kim.id, -kim.hp); r.critLanded(kim); r.critLanded(r.state.combatants.find((c) => c.side === 'enemy')); }""")
        dm.evaluate("() => { location.hash = '#dm-screen/talk'; }")          # it waits beside every tab
        self.shows(dm, "Kim Ironhand fell to a critical hit: Injuries that stay.", ".desk-waits")
        self.assertEqual(dm.locator("[data-press^='moment|']").count(), 1)
        dm.evaluate(FALLS, 0.77)                     # a 16
        dm.click("[data-press^='moment|'] button:text-is('Roll on the table')")
        self.shows(dm, "The fighting hand is hurt.", ".desk-waits .table-came")
        dm.click(".table-came button:has-text('Give Kim Ironhand')")
        self.came(lambda: [e["name"] for e in self.disk("characters", "kim").get("effects", [])], ["Hurt hand"])
        self.assertEqual(self.rolled(), [])
        self.assertNotIn(b"Injuries that stay", self.get("/api/events", token=self.kim).raw)
        self.assertEqual(dm.crashed, [])

    def test_a_spell_may_surge_and_one_that_was_taken_back_does_not(self):
        self.lay({"wild-magic": {"on": True, "settings": {"chance": "each"}}, "gamble-on-a-spell": {"on": True}})
        dm = self.fighting()
        fight = dm.evaluate("async () => (await import('/modes/dm/runner.js')).state.fightId")
        cast = lambda i, level, **more: self.assertEqual(self.post("/api/events", {"id": i, "type": "spell_cast", "characterId": "ann", "campaignId": "c", "fightId": fight,
                                                         "payload": {"spell": f"Spell {i}", "level": level, **more}}, token=self.ann).status, 200)
        cast("free", 0)
        cast("rite", 1, ritual=True, minutes=10)
        cast("slot", 1)
        self.shows(dm, "Ann Ashdown cast Spell slot, and it surges: Wild magic.", "main")
        self.shows(dm, "Ann Ashdown cast Spell slot: A gamble on your own spell.", "main")
        self.assertEqual(dm.locator("[data-press^='moment|']").count(), 2)
        dm.evaluate(FALLS, 0.37)                     # an 8: sparks, and the die says 3
        dm.click("[aria-label='Wild magic, Ann Ashdown'] button:text-is('Roll on the table')")
        self.shows(dm, "Sparks jump back at the caster.", ".table-came")
        was = self.disk("characters", "ann")["hp"]["current"]
        dm.click(".table-came button:has-text('3 lightning damage to Ann Ashdown')")
        self.came(lambda: self.disk("characters", "ann")["hp"]["current"], was - 3)
        dm.click("button[aria-label='Not this time, Ann Ashdown']")
        self.until(dm, "() => !document.querySelector(\"[data-press^='moment|']\")")
        self.assertEqual(dm.crashed, [])

    def test_a_deck_remembers_and_a_table_of_ones_own(self):
        self.lay({"no-putting-back": {"on": True, "settings": {"reversed": False}}})
        dm = self.open("dm-mechanics", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.click(".mech-tabs button:text-is('All rules')")
        dm.click(".mech-family > summary:has(.mech-name:text-is('The table'))")
        dm.click(".mech-row[data-rule='random-tables']")
        dm.click("button:text-is('Write a table of your own')")
        dm.click("button:text-is('Keep the table')")
        self.shows(dm, "Give the table a name.", ".table-form")
        dm.fill("[data-keep='tab:name']", "SECRETDECK")
        dm.fill("[data-keep='tab:text']", "A red door\nA blue door")
        dm.check("[data-keep='tab:pile']")
        dm.click("button:text-is('Keep the table')")
        self.came(lambda: [(t["name"], t.get("pile"), [r["says"] for r in t["rows"]]) for t in self.disk("rules-dm", "c")["tables"]], [("SECRETDECK", True, ["A red door", "A blue door"])])
        self.shows(dm, "SECRETDECK", ".mech-side")
        dm = self.screen("campaign")
        draw = "button[aria-label='Draw: SECRETDECK']"
        for n in (1, 2):
            dm.click(draw)
            self.came(lambda: len(next(iter(self.disk("rules-dm", "c")["drawn"].values()))), n)
            self.until(dm, "(n) => document.querySelectorAll('.table-came').length === n", n)
        said = dm.locator(".table-came .table-says").all_inner_texts()
        self.assertEqual(sorted(said), ["A blue door", "A red door"], "no card came twice")
        dm.click(draw)
        self.told(dm, "The pile is empty. Shuffle it first.")
        self.assertEqual(len(self.rolled()), 2)
        dm.click("button[aria-label='Shuffle SECRETDECK']")
        self.shows(dm, "SECRETDECK: 2 of 2 left.", "main")
        for path in ("campaigns/c", "campaigns", "rules-dm", "events", "sync"):
            raw = self.get(f"/api/{path}", token=self.kim).raw
            for word in (b"SECRETDECK", b"red door", b"blue door"):
                self.assertNotIn(word, raw, path)
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
