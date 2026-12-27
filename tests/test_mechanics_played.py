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
        kim.click(f"button[aria-label='Roll {name}']")
        self.came(lambda: len(self.story("attack")), n + 1)
        return self.story("attack")[-1]["payload"]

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
        self.assertEqual(kim.locator("input[aria-label='Flanking']").count(), 0)
        self.change("flanking", "Fighting", "Turn it on", gives="plus1")
        box = kim.locator("main input[aria-label='Flanking']").first
        box.wait_for(state="attached")
        kim.evaluate("() => document.querySelector(\"main input[aria-label='Flanking']\").click()")
        one = self.attack(kim)
        self.assertEqual((one["flank"], one["total"]), ("+1", plain["total"] + 1))
        kim.click("button:text-is('House rules at this table (1)')")
        self.shows(kim, "What flanking gives: +1 to hit. Tick Flanking beside your extra dice", ".house")
        kim.click(".action-sheet button:text-is('Close')")
        self.change("flanking", "Fighting", gives="adv")
        self.shows(kim, "Flanking", "main")
        self.until(kim, "() => [...document.querySelectorAll('main .panel')].some((p) => p.innerText.includes('Advantage'))")
        two = self.attack(kim)
        self.assertEqual((two["flank"], two["total"]), ("Advantage", plain["total"]))
        self.change("flanking", "Fighting", "Turn it off")
        self.until(kim, "() => !document.querySelector(\"main input[aria-label='Flanking']\")")
        self.assertNotIn("flank", self.attack(kim))

    def test_opportunity_attacks(self):
        kim = self.phone()
        self.change("opportunity-attacks", "Fighting", "Turn it off")
        said = RULES["opportunity-attacks"]
        self.assertIn(f'"{said["offName"]}"', said["offSays"], "the DM is told what the players read")
        kim.click("button:text-is('House rules at this table (1)')")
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
        kim.fill("main [data-keep='check:dc']", "30")
        self.shows(kim, "5%", "main .skills")
        kim.click("main button.skill:has-text('Arcana')")
        self.shows(kim, "At this table a 20 on the die always makes it.", "#rollcards")
        self.change("natural-rolls", "Fighting", checks=False)
        self.until(kim, "() => !document.querySelector('main .skills').innerText.includes('5%')")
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
        self.shows(kim, "The table allows 1 short rest a day.", "main")
        kim.locator("main button:text-is('Short rest')").first.click()
        self.shows(kim, "A short rest takes a night at this table.")
        kim.click("button:text-is('Take the rest')")
        self.shows(kim, "You have taken it.", "main")
        kim.locator("main button:text-is('Long rest')").first.click()
        for words in ("A long rest takes a week at this table.", "A long rest needs a safe place here. Ask the DM if this is one.", "gives no hit points back here"):
            self.shows(kim, words)
        kim.click("button:text-is('Take the rest')")
        self.came(lambda: len(self.story("rest_long")), 1)
        self.came(lambda: self.disk("characters", "kim")["exhaustion"], 1)
        now = self.disk("characters", "kim")
        # Half of three is one: it came back, and was spent for what the die gave.
        self.assertEqual((now["hitDice"]["spent"], now["hp"]["current"]), ({"fighter": 3}, 4 + 6 + 2))


class ThePack(Played):
    def test_the_limit_of_attunement(self):
        rings = [{"id": f"i{n}", "name": f"Ring {n}", "qty": 1, "kind": "magic", "attunement": True, "attuned": n < 3} for n in range(4)]
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": rings})
        kim = self.open("pack", token=self.kim)
        self.shows(kim, "3 of 3", ".pack-top")
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "attunement", "Magic items")
        page.fill(".mech-number input", "2")
        self.shows(page, "Kim Ironhand has 3 items attuned, and 2 is the most. Nothing is taken off.", ".mech-dry")
        self.assertIn("Items they may attune to from 3 to 2", self.side(page))
        self.change("attunement", "Magic items", limit=2)
        self.shows(kim, "3 of 2", ".pack-top")
        self.shows(kim, "One more than this table allows. Nothing is taken off.", ".pack-top")
        self.assertEqual([i["attuned"] for i in self.disk("characters", "kim")["inventory"]], [True, True, True, False])
        self.change("attunement", "Magic items", limit=4)
        self.shows(kim, "3 of 4", ".pack-top")
        self.assertNotIn("Nothing is taken off", kim.inner_text(".pack-top"))


    def test_carrying_by_steps(self):
        # Strength 16: 240 pounds is the most, a third is 80 and two thirds are 160.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1, "weight": "3 lb."},
            {"id": "an", "name": "Anvil", "kind": "gear", "qty": 1, "weight": "100 lb."}]})
        kim = self.phone(MID)
        self.shows(kim, "Speed", "main")
        self.assertEqual(kim.inner_text("main .is-speed .v"), "30")
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "carrying-by-steps", "Gear and loads")
        self.shows(page, "Kim Ironhand: Speed from 30 ft to 20 ft; The load from encumbered to slowed", ".mech-dry")
        self.change("carrying-by-steps", "Gear and loads", "Turn it on")
        self.shows(kim, "Carrying by steps: speed -10 feet", "main")
        self.assertEqual(kim.inner_text("main .is-speed .v"), "20")
        kim.click("button:text-is('House rules at this table (1)')")
        self.shows(kim, "Lay something down and your Speed is back.", ".house")
        kim.click(".action-sheet button:text-is('Close')")
        self.change("carrying-by-steps", "Gear and loads", first="quarter", firstBy=5, second="half", secondBy=10)
        self.shows(kim, "Carrying by steps: speed -5 feet", "main")
        rec = self.disk("characters", "kim")
        rec["inventory"][1]["weight"] = "125 lb."
        self.put("/api/characters/kim?changed=inventory", rec, token=self.dm)
        self.shows(kim, "Carrying by steps: speed -10 feet, and disadvantage on Strength, Dexterity and Constitution rolls", "main")
        self.assertTrue(self.attack(kim)["disadvantage"])
        self.shows(kim, "a heavy load", "#rollcards")
        self.change("carrying-by-steps", "Gear and loads", harder=False)
        self.until(kim, "() => { const t = document.querySelector('main').innerText; return t.includes('speed -10 feet') && !t.includes('feet, and disadvantage'); }")
        kim = self.open("pack", token=self.kim)
        self.shows(kim, "Heavily slowed", ".pack-top")
        self.change("carrying-by-steps", "Gear and loads", "Turn it off")
        self.shows(kim, "Encumbered", ".pack-top")


    def test_the_party_chest_has_a_limit(self):
        # Kim and Ann can each carry 240 pounds, and Kim has 600.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [{"id": "an", "name": "Anvil", "kind": "gear", "qty": 3, "weight": "200 lb."}]})
        self.change("chest-limit", "Gear and loads", "Turn it on")
        kim = self.open("pack", token=self.kim)
        self.press(kim, "Party chest")
        self.shows(kim, "Holds 0 of 240 lb.", ".trade-cols")
        kim.click(".trade-thing label:has-text('Anvil')")
        go = kim.locator(".action-sheet button.sheet-act").first
        kim.fill("[aria-label='How many Anvil']", "3")
        self.shows(kim, "The party chest would hold 600 lb, and all heroes together can still carry 480 lb. The DM can still put it in.", ".trade-sum")
        self.assertTrue(go.is_disabled())
        kim.fill("[aria-label='How many Anvil']", "1")               # 200 in it, and Ann's 240 are free
        self.until(kim, "() => !document.querySelector('.trade-sum').innerText.includes('would hold')")
        self.assertFalse(go.is_disabled())
        kim.click(".action-sheet button:text-is('Close')")
        self.change("chest-limit", "Gear and loads", "Turn it off")
        self.until(kim, "async () => !(await import('/core/store.js')).sources().tableRules.get('chest-limit').state.on")
        self.press(kim, "Party chest")
        kim.wait_for_selector(".trade-thing")
        self.assertNotIn("Holds", kim.inner_text(".trade-cols"))


class WhatIsCounted(Played):
    """The counts a DM makes are in tests/test_trackers_played.py. These two are ready."""

    def sheet(self, kim):
        return kim.evaluate("""async () => { const d = (await import('/core/store.js')).getState().derived;
            const w = d.attacks.find((a) => a.name === 'Longsword'); return [w?.attackBonus ?? null, w?.damageBonus ?? null, d.ac]; }""")

    def test_wear_and_repair(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1},
            {"id": "cm", "name": "Chain Mail", "kind": "armor", "category": "Heavy Armor", "ac": "16", "equipped": True, "qty": 1}]})
        kim = self.open("pack", token=self.kim)
        kim.wait_for_selector(".item")
        self.assertEqual(kim.locator(".item-marks").count(), 0)
        hit, harm, ac = self.sheet(kim)
        self.change("wear", "Gear and loads", "Turn it on")
        more = "button[aria-label='Longsword: one mark more']"
        kim.wait_for_selector(more)
        for n in (1, 2):
            kim.evaluate("async () => (await import('/ui/taps.js')).newTap('wear:ls:1')")
            kim.click(more)
            self.shows(kim, f"{n} of 3 marks, \u2212{n} to attack rolls", ".item")
        kim.click("button[aria-label='Chain Mail: one mark more']")
        self.shows(kim, "1 of 3 marks, \u22121 to Armor Class", ".panel")
        self.assertEqual(self.sheet(kim), [hit - 2, harm, ac - 1])
        self.shows(self.mech(), "Kim Ironhand: Armor Class from", ".mech-side")
        self.change("wear", "Gear and loads", most=2, weapon="both", armor="none", end="broken")
        self.shows(kim, "2 of 2 marks, of no use until it is mended", ".item")
        self.assertEqual(self.sheet(kim), [None, None, ac])
        kim.click("button[aria-label='Longsword: mend one']")
        self.shows(kim, "1 of 2 marks, \u22121 to attack rolls, \u22121 to damage", ".item")
        self.assertEqual(self.sheet(kim), [hit - 1, harm - 1, ac])
        self.change("wear", "Gear and loads", "Turn it off")
        self.until(kim, "() => !document.querySelector('.item-marks') && !document.querySelector('.item-worn')")
        self.assertEqual(self.sheet(kim), [hit, harm, ac])
        self.assertEqual(self.disk("characters", "kim")["inventory"][0]["marks"], {"wear": 1}, "what is on it stays")

    def test_luck_points(self):
        kim = self.phone()
        self.change("luck-points", "Minds, souls and standing", "Turn it on", most=2, back="short")
        self.shows(kim, "Action, luck and fate points", "main")
        kim.click("main .stone-line:has-text('Action, luck and fate points') button >> nth=0")
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {"rule:luck-points": 1})
        self.shows(kim, "roll once more, or have a foe roll once more", "body")


class ZNothingLeftOut(unittest.TestCase):
    """Last in the file, so that every test before it has run."""

    def test_every_switch_that_can_be_pressed_was_played(self):
        if len(PLAYED) < 9:
            self.skipTest("only some of this file was run")
        press = {r["id"]: {s["key"] for s in r.get("settings", []) if not s.get("waits")} for r in RULES.values()
                 if not r.get("waits") and not r.get("kept") and not r.get("makes") and r.get("lock") != "always" and not r.get("switchWaits")}
        press = {rid: keys for rid, keys in press.items() if keys or not RULES[rid].get("lock")}
        self.assertEqual(PLAYED, press)


if __name__ == "__main__":
    unittest.main()
