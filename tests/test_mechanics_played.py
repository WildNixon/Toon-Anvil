"""Each rule that is built, from the press on the DM's page Mechanics to what a player rolls.

The app's own file of rules, one server, the DM's browser and a player's phone
that is open all the while. The dice are told how to fall. What a rule is worth
in numbers is in tests/test_rules_at_play.py; here it is that the page's switch
reaches it, and that the page says what then happens.
"""
from __future__ import annotations

import json
import unittest

from tests._harness import hurt
from tests.doors import hero_page, hub
from tests.test_items import data
from tests.test_link import hero
from tests.test_mechanics import Desk
from tests.test_v37_fight import FALLS, MID, Table, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

RULES = {r["id"]: r for r in data("table-rules.json")["rules"]}
PLAYED = {}           # rule -> the settings a test here has moved
# The first die of a roll falls on its best side, and each one after it on a 1.
FIRST_BEST = """() => { crypto.getRandomValues = (a) => { a.fill(0); a[0] = 2 ** (8 * a.BYTES_PER_ELEMENT) - 1; return a; }; }"""


class Played(Table):
    rule, tap, foot, side = Desk.rule, Desk.tap, Desk.foot, Desk.side

    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1}]})
        self.page_ = None

    def mech(self):
        if not self.page_:
            self.page_ = self.open("dm-mechanics", role="dm", token=self.dm)
            self.page_.set_viewport_size({"width": 1200, "height": 900})
        return self.page_

    def phone(self, dice=None):
        kim = self.open("sheet", token=self.kim)
        kim.evaluate(FALLS, dice) if isinstance(dice, float) else kim.evaluate(dice or "() => 0")
        return kim

    def change(self, rid, family, turn=None, **settings):
        """As a DM does it: the family, the rule, what is chosen, and the button under it."""
        page = self.mech()
        if not page.locator(f".mech-tabs button[aria-selected=true]:text-is('All rules')").count():
            page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, rid, family)
        for key, value in settings.items():
            s = next(s for s in RULES[rid]["settings"] if s["key"] == key)
            box = f".mech-setting:has(legend:has-text({json.dumps(s['says'])}))"
            if s["kind"] == "number":
                page.fill(f"{box} input", str(value))
            elif s["kind"] == "switch":
                page.click(f"{box} [role=switch]")
            else:
                page.click(f"{box} label:has-text({json.dumps(next(o['says'] for o in s['options'] if o['v'] == value))})")
        self.foot(page, turn or "Change")
        self.came(lambda: {k: self.laid(rid).get("settings", {}).get(k) for k in settings}, settings)
        if turn:
            self.came(lambda: self.laid(rid).get("on"), turn == "Turn it on")
        PLAYED.setdefault(rid, set()).update(settings)

    def laid(self, rid):
        return ((self.disk("campaigns", "c").get("tableRules") or {}).get("set") or {}).get(rid, {})

    def attack(self, kim, name="Longsword"):
        n = len(self.story("attack"))
        kim.evaluate("async () => (await import('/ui/taps.js')).newTap?.('attack')")
        self.ready(kim, name)
        kim.click(".action-sheet .f-main")
        self.came(lambda: len(self.story("attack")), n + 1)
        return self.story("attack")[-1]["payload"]

    def ready(self, kim, name="Longsword"):
        """The sheet of an attack, where what changes it stands."""
        if not kim.locator(".action-sheet .f-main").count():
            if not kim.locator("main .f-row.attack").count():
                hero_page(kim, "attacks")
            kim.click(f"button[aria-label='Roll {name}']")
            kim.wait_for_selector(".action-sheet .f-main")

    def house(self, kim):
        """What the players read of the rules, from the first screen of the Hero."""
        if kim.locator(".action-sheet").count():
            kim.click(".action-sheet button:text-is('Back')")
        hub(kim)
        kim.click("button:text-is('House rules at this table (1)')")

    def ask(self, dm, ability="Dex", dc="15"):
        if ability:
            self.press(dm, "Call for a save")
            dm.click(f".call-form button.pick:text-is('{ability}')")
            dm.fill("[data-keep^='call:dc']", dc)
            dm.fill("[data-keep^='call:damage']", "")
            dm.click(".call-picks button:text-is('Every hero and ally')")
        dm.click(".call-form button:text-matches('^Ask ')")

    def hit(self, kim, n):
        kim.evaluate("async () => (await import('/ui/taps.js')).newTap('hp:kim:damage')")
        hurt(kim, n)


class InTheFight(Played):
    def test_flanking(self):
        kim = self.phone(MID)
        plain = self.attack(kim)
        self.ready(kim)
        self.assertEqual(kim.locator("input[aria-label='Flanking']").count(), 0)
        self.change("flanking", "Fighting", "Turn it on", gives="plus1")
        # It comes into the sheet that is open already.
        kim.locator(".action-sheet input[aria-label='Flanking']").check()
        one = self.attack(kim)
        self.assertEqual((one["flank"], one["total"]), ("+1", plain["total"] + 1))
        self.house(kim)
        self.shows(kim, "What flanking gives: +1 to hit. Tick Flanking beside your extra dice", ".house")
        kim.click(".action-sheet button:text-is('Close')")
        self.change("flanking", "Fighting", gives="adv")
        self.ready(kim)
        self.until(kim, "() => /Flanking[^]*Advantage/.test(document.querySelector('.action-sheet .extra:has([aria-label=Flanking])')?.innerText || '')")
        two = self.attack(kim)
        self.assertEqual((two["flank"], two["total"]), ("Advantage", plain["total"]))
        self.change("flanking", "Fighting", "Turn it off")
        self.ready(kim)
        self.until(kim, "() => !document.querySelector(\".action-sheet input[aria-label='Flanking']\")")
        self.assertNotIn("flank", self.attack(kim))

    def test_opportunity_attacks(self):
        kim = self.phone()
        self.change("opportunity-attacks", "Fighting", "Turn it off")
        said = RULES["opportunity-attacks"]
        self.assertIn(f'"{said["offName"]}"', said["offSays"], "the DM is told what the players read")
        self.house(kim)
        self.shows(kim, said["offName"], ".house")

    def test_who_begins(self):
        kim = self.phone()
        self.change("initiative", "Fighting", rolls="sides", ties="foes")
        self.shows(kim, "one roll a side", "main")
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.press(dm, "Everyone")
        self.foe(dm, "Goblin Warrior", 2)
        self.press(dm, "Roll initiative & start")
        self.came(lambda: [(c["init"], c["kind"]) for c in (self.shared()["combatants"] if (self.sandbox.data / "encounters/current.json").exists() else [])],
                  [(11, "monster")] * 2 + [(11, "pc")] * 2)

    def test_a_critical_hit(self):
        self.change("critical-hits", "Fighting", damage="most", plainBelow=5)
        kim = self.phone(FIRST_BEST)
        bonus = kim.evaluate("async () => (await import('/core/store.js')).getState().derived.attacks.find((a) => a.name === 'Longsword').damageBonus")
        self.assertEqual(self.damage(self.attack(kim)), 8 + 1 + bonus)
        self.change("critical-hits", "Fighting", damage="all")
        kim = self.phone(FIRST_BEST)
        self.assertEqual(self.damage(self.attack(kim)), 1 + 1 + 2 * bonus)
        # Kim is of level 3: a foe's 20 is a plain hit.
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        dm.evaluate(FALLS, 0.99)
        row = self.line(dm, "Goblin Warrior")
        row.locator("button:text-is('Choose a target')").click()
        dm.click(".action-sheet button:has-text('Kim Ironhand, AC')")
        self.shows(dm, "to hit, about", ".acts-list")
        row.locator(".acts-list button.ghost").first.click()
        self.shows(dm, "a natural 20, and a plain hit against a hero of that level", ".swings")

    def damage(self, line):
        self.assertTrue(line["crit"], line)
        return line["damage"] if "damage" in line else sum(p["amount"] for p in line["parts"])

    def test_a_natural_twenty_and_a_one(self):
        kim = self.phone(0.99)
        self.change("natural-rolls", "Fighting", "Turn it on")
        self.assertEqual(self.laid("natural-rolls")["settings"], {"checks": True, "saves": True}, "turned on, it does something")
        hero_page(kim, "checks")
        kim.click("main [data-keep='skill:arcana']")
        kim.fill("[data-keep='check:dc']", "30")
        self.shows(kim, "5%", ".action-sheet .f-odds")
        kim.click(".action-sheet .f-main")
        self.shows(kim, "At this table a 20 on the die always makes it.", "#rollcards")
        self.change("natural-rolls", "Fighting", checks=False)
        self.until(kim, "async () => !(await import('/core/tablerules.js')).byFace((await import('/core/store.js')).getState().tableRules, 'check')")
        kim.click("main [data-keep='skill:arcana']")
        kim.fill("[data-keep='check:dc']", "30")
        self.assertNotIn("5%", kim.inner_text(".action-sheet"))
        self.shows(kim, "0%", ".action-sheet .f-odds")
        kim.click(".action-sheet button:text-is('Back')")
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        self.ask(dm, dc="30")
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        self.came(lambda: next((a["pass"] for a in ((self.shared().get("call") or {}).get("answers") or {}).values() if a.get("nat") == 20), None), True)
        PLAYED["natural-rolls"].add("saves")

    def test_system_shock(self):
        self.change("system-shock", "Dying and healing", "Turn it on", dc=18)
        kim = self.phone(MID)
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        row = self.line(dm, "Kim Ironhand")
        row.locator("input[type=number], input[inputmode=numeric]").first.fill("15")
        row.locator("button:text-is('Hit')").click()
        self.shows(dm, "took 15 in one blow, half their hit points or more: system shock, Constitution DC 18.")
        self.press(dm, "Ask for the save")
        self.ask(dm, ability=None)
        self.shows(kim, "Constitution save", ".save-ask")
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        self.came(lambda: [a["pass"] for a in ((self.shared().get("call") or {}).get("answers") or {}).values()], [False])


class TheRest(Played):
    def test_dying(self):
        kim = self.phone(0.68)                    # a 14, and 12 with the exhaustion: enough for the book
        self.change("dying", "Dying and healing", dc=15, keep="long", exhaustion=1)
        self.hit(kim, 28)
        self.shows(kim, "At this table a death save needs 15.", "main")
        self.came(lambda: self.disk("characters", "kim").get("exhaustion"), 1)
        kim.click("main button:text-matches('^Death save')")
        self.came(lambda: self.disk("characters", "kim").get("deathSaves"), {"successes": 0, "failures": 1, "keep": "long"})
        hurt(kim, 9, "Heal")
        hero_page(kim, "defences")
        self.shows(kim, "1 failed death save still counts, until a long rest.", "main")
        self.assertEqual(self.disk("characters", "kim")["deathSaves"]["failures"], 1)

    def dead(self):
        kim = self.disk("characters", "kim")
        return kim["hp"]["current"], (kim.get("deathSaves") or {}).get("failures", 0)

    def test_instant_death(self):
        kim = self.phone()
        self.hit(kim, 60)
        self.came(self.dead, (0, 0))
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.mech()
        self.shows(page, "New to your table", ".mech-list")
        self.change("instant-death", "Dying and healing", "Turn it on")
        kim = self.phone()
        self.hit(kim, 55)
        self.shows(kim, "Death save", "main")
        self.came(self.dead, (0, 0))                                 # one short of it
        self.keep("characters", hero("kim", "Kim Ironhand"))
        kim = self.phone()
        self.hit(kim, 56)
        self.told(kim, "dies at once")
        self.shows(kim, "Fallen.", "main")
        self.came(self.dead, (0, 3))

    def test_rests(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand", hp=4), "exhaustion": 3, "hitDice": {"spent": {"fighter": 3}, "remaining": 0}})
        kim = self.phone(MID)
        self.change("rests", "Rest", hitPoints="none", hitDice="half", exhaustion=2, shortRests=1, length="slow", safe=True)
        kim.click("[data-door='rest']")
        self.shows(kim, "The table allows 1 short rest a day.", ".action-sheet")
        kim.click(".action-sheet button:text-is('Short rest')")
        self.shows(kim, "A short rest takes a night at this table.")
        kim.click("button:text-is('Take the rest')")
        if not kim.locator(".action-sheet .hero-rests").count():
            kim.click("[data-door='rest']")
        self.shows(kim, "You have taken it.", ".action-sheet")
        kim.click(".action-sheet button:text-is('Long rest')")
        for words in ("A long rest takes a week at this table.", "A long rest needs a safe place here. Ask the DM if this is one.", "gives no hit points back here"):
            self.shows(kim, words)
        kim.click("button:text-is('Take the rest')")
        self.came(lambda: len(self.story("rest_long")), 1)
        self.came(lambda: self.disk("characters", "kim")["exhaustion"], 1)
        now = self.disk("characters", "kim")
        # Half of three is one: it came back, and was spent for what the die gave.
        self.assertEqual((now["hitDice"]["spent"], now["hp"]["current"]), ({"fighter": 3}, 4 + 6 + 2))


class WhatPlayersSee(Played):
    def test_the_odds(self):
        """What is then sent is in tests/test_odds.py. Here: the DM reads what it costs, and the players what they get."""
        kim = self.phone()
        dm = self.mech()
        dm.click(".mech-tabs button:text-is('All rules')")
        self.rule(dm, "odds", "The table")
        self.shows(dm, "Numbers let players work out a foe's Armor Class and saves.", ".mech-setting")
        self.change("odds", "The table", show="words")
        self.house(kim)
        self.shows(kim, "Players see: Words: Likely, Even or Unlikely", ".house")


class ZNothingLeftOut(unittest.TestCase):
    """Last in the file, so that every test before it has run."""

    def test_every_switch_that_can_be_pressed_was_played(self):
        if len(PLAYED) < 9:
            self.skipTest("only some of this file was run")
        press = {r["id"]: {s["key"] for s in r.get("settings", []) if not s.get("waits")} for r in RULES.values()
                 if not r.get("waits") and not r.get("kept") and r.get("lock") != "always" and not r.get("switchWaits")}
        press = {rid: keys for rid, keys in press.items() if keys or not RULES[rid].get("lock")}
        self.assertEqual(PLAYED, press)


if __name__ == "__main__":
    unittest.main()
