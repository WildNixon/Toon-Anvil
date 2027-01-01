"""Each rule that is built, from the press on the DM's page Mechanics to what a player rolls.

The app's own file of rules, one server, the DM's browser and a player's phone
that is open all the while. The dice are told how to fall. What a rule is worth
in numbers is in tests/test_rules_at_play.py; here it is that the page's switch
reaches it, and that the page says what then happens.
"""
from __future__ import annotations

import json
import time
import unittest

from tests._harness import hurt
from tests import _ear as ear
from tests import _phone_pack as pack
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
        # It is on the disk before the page has its answer, and what is chosen until then is dropped with the draft.
        page.wait_for_selector(f".mech-foot button:text-is({json.dumps(turn or 'Change')})", state="detached")
        PLAYED.setdefault(rid, set()).update(settings)

    def laid(self, rid):
        return ((self.disk("campaigns", "c").get("tableRules") or {}).get("set") or {}).get(rid, {})

    def attack(self, kim, name="Longsword"):
        n = len(self.story("attack"))
        kim.evaluate("async () => (await import('/ui/taps.js')).newTap?.('attack')")
        self.ready(kim, name)
        kim.click(".action-sheet .f-main")
        self.came(lambda: len(self.story("attack")), n + 1)
        line = self.story("attack")[-1]["payload"]
        if line.get("waits"):        # the damage is a press of its own
            m = len(self.story("attack_damage"))
            kim.locator(".rc-damage .act:text-is('Roll the damage')").last.click()
            self.came(lambda: len(self.story("attack_damage")), m + 1)
            line = {**line, **self.story("attack_damage")[-1]["payload"]}
        return line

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


class ThePack(Played):
    def test_the_limit_of_attunement(self):
        rings = [{"id": f"i{n}", "name": f"Ring {n}", "qty": 1, "kind": "magic", "attunement": True, "attuned": n < 3} for n in range(4)]
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": rings})
        kim = self.open("pack", token=self.kim)
        self.shows(kim, "3 of 3", ".is-pack")
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "attunement", "Magic items")
        page.fill(".mech-number input", "2")
        self.shows(page, "Kim Ironhand has 3 items attuned, and 2 is the most. Nothing is taken off.", ".mech-dry")
        self.assertIn("Items they may attune to from 3 to 2", self.side(page))
        self.change("attunement", "Magic items", limit=2)
        self.shows(kim, "3 of 2", ".is-pack")
        self.shows(kim, "One more than this table allows. Nothing is taken off.", ".is-pack")
        self.assertEqual([i["attuned"] for i in self.disk("characters", "kim")["inventory"]], [True, True, True, False])
        self.change("attunement", "Magic items", limit=4)
        self.shows(kim, "3 of 4", ".is-pack")
        self.assertNotIn("Nothing is taken off", kim.inner_text(".is-pack"))


    def test_carrying_by_steps(self):
        # Strength 16: 240 pounds is the most, a third is 80 and two thirds are 160.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1, "weight": "3 lb."},
            {"id": "an", "name": "Anvil", "kind": "gear", "qty": 1, "weight": "100 lb."}]})
        kim = self.phone(MID)
        speed = ".h-number:has-text('Speed') strong"
        self.assertEqual(kim.inner_text(speed), "30")
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "carrying-by-steps", "Gear and loads")
        self.shows(page, "Kim Ironhand: Speed from 30 ft to 20 ft; The load from encumbered to slowed", ".mech-dry")
        self.change("carrying-by-steps", "Gear and loads", "Turn it on")
        self.shows(kim, "feet, slowed", "main .hero-vitals")
        self.assertEqual(kim.inner_text(speed), "20")
        hero_page(kim, "defences")
        self.shows(kim, "Carrying by steps: speed -10 feet", "main")
        self.house(kim)
        self.shows(kim, "Lay something down and your Speed is back.", ".house")
        kim.click(".action-sheet button:text-is('Close')")
        hero_page(kim, "defences")
        self.change("carrying-by-steps", "Gear and loads", first="quarter", firstBy=5, second="half", secondBy=10)
        self.shows(kim, "Carrying by steps: speed -5 feet", "main")
        rec = self.disk("characters", "kim")
        rec["inventory"][1]["weight"] = "125 lb."
        self.put("/api/characters/kim?changed=inventory", rec, token=self.dm)
        self.shows(kim, "Carrying by steps: speed -10 feet, and disadvantage on Strength, Dexterity and Constitution rolls", "main")
        self.assertTrue(self.attack(kim)["disadvantage"])
        self.shows(kim, "a heavy load", "#rollcards")
        hero_page(kim, "defences")
        self.change("carrying-by-steps", "Gear and loads", harder=False)
        self.until(kim, "() => { const t = document.querySelector('main').innerText; return t.includes('speed -10 feet') && !t.includes('feet, and disadvantage'); }")
        kim = self.open("pack", token=self.kim)
        self.shows(kim, "Heavily slowed", ".is-pack")
        self.change("carrying-by-steps", "Gear and loads", "Turn it off")
        self.shows(kim, "Encumbered", ".is-pack")


    def chest(self, kim):
        pack.trades(kim)
        self.press(kim, "Party chest")

    def test_the_party_chest_has_a_limit(self):
        # Kim and Ann can each carry 240 pounds, and Kim has 600.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [{"id": "an", "name": "Anvil", "kind": "gear", "qty": 3, "weight": "200 lb."}]})
        self.change("chest-limit", "Gear and loads", "Turn it on")
        kim = self.open("pack", token=self.kim)
        self.chest(kim)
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
        self.chest(kim)
        kim.wait_for_selector(".trade-thing")
        self.assertNotIn("Holds", kim.inner_text(".trade-cols"))


class WhatIsCounted(Played):
    """The counts a DM makes are in tests/test_trackers_played.py. These two are ready."""

    def sheet(self, kim):
        return kim.evaluate("""async () => { const d = (await import('/core/store.js')).getState().derived;
            const w = d.attacks.find((a) => a.name === 'Longsword'); return [w?.attackBonus ?? null, w?.damageBonus ?? null, d.ac]; }""")

    def test_wear_and_repair(self):
        ear.fill(self.sandbox, "breaks")
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1},
            {"id": "cm", "name": "Chain Mail", "kind": "armor", "category": "Heavy Armor", "ac": "16", "equipped": True, "qty": 1}]})
        kim = self.open("pack", token=self.kim)
        kim.wait_for_selector(".p-thing")
        pack.thing(kim, "Longsword")
        self.assertEqual(kim.locator(".item-marks").count(), 0)
        hit, harm, ac = self.sheet(kim)
        self.change("wear", "Gear and loads", "Turn it on")
        more = "button[aria-label='Longsword: one mark more']"
        kim.wait_for_selector(more)
        for n in (1, 2):
            kim.evaluate("async () => (await import('/ui/taps.js')).newTap('wear:ls:1')")
            kim.click(more)
            self.shows(kim, f"{n} of 3 marks, \u2212{n} to attack rolls", ".action-sheet .p-own")
            self.shows(kim, f"{n} of 3 marks, \u2212{n} to attack rolls", ".p-thing.is-on")
        pack.thing(kim, "Chain Mail")
        kim.click("button[aria-label='Chain Mail: one mark more']")
        self.shows(kim, "1 of 3 marks, \u22121 to Armor Class", ".action-sheet .p-own")
        self.assertEqual(self.sheet(kim), [hit - 2, harm, ac - 1])
        self.shows(self.mech(), "Kim Ironhand: Armor Class from", ".mech-side")
        self.change("wear", "Gear and loads", most=2, weapon="both", armor="none", end="broken")
        self.shows(kim, "2 of 2 marks, of no use until it is mended", ".p-thing.is-on")
        self.assertEqual(self.sheet(kim), [None, None, ac])
        pack.thing(kim, "Longsword")
        ear.listen(kim)
        kim.click("button[aria-label='Longsword: mend one']")
        self.shows(kim, "1 of 2 marks, \u22121 to attack rolls, \u22121 to damage", ".p-thing.is-on")
        self.assertEqual(self.sheet(kim), [hit - 1, harm - 1, ac])
        self.assertEqual(ear.heard(kim), [], "mended is not broken")
        kim.evaluate("async () => (await import('/ui/taps.js')).newTap('wear:ls:1')")
        kim.click("button[aria-label='Longsword: one mark more']")
        self.shows(kim, "2 of 2 marks, of no use until it is mended", ".p-thing.is-on")
        self.assertEqual(ear.heard(kim), ["breaks"])
        kim.evaluate("async () => (await import('/ui/taps.js')).newTap('wear:ls:-1')")
        kim.click("button[aria-label='Longsword: mend one']")
        self.shows(kim, "1 of 2 marks, \u22121 to attack rolls, \u22121 to damage", ".p-thing.is-on")
        self.change("wear", "Gear and loads", "Turn it off")
        self.until(kim, "() => !document.querySelector('.item-marks') && !document.querySelector('.item-worn')")
        self.assertEqual(self.sheet(kim), [hit, harm, ac])
        self.assertEqual(self.disk("characters", "kim")["inventory"][0]["marks"], {"wear": 1}, "what is on it stays")

    def test_luck_points(self):
        kim = self.phone()
        door = "[data-door='features']"
        was = int(kim.inner_text(door).split(" to spend")[0].split()[-1])
        self.change("luck-points", "Minds, souls and standing", "Turn it on", most=2, back="short")
        self.shows(kim, f"{was + 2} of {was + 2} to spend", door)
        hero_page(kim, "features")
        self.shows(kim, "Action, luck and fate points", "main")
        ear.fill(self.sandbox, "spend-point")
        kim.evaluate("async () => (await import('/core/sfx.js')).packIs(await (await fetch('/api/sounds', { headers: (await import('/core/db.js')).authHeaders() })).json().then((r) => r.sounds))")
        ear.listen(kim)
        kim.click("main .stone-line:has-text('Action, luck and fate points') button >> nth=0")
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {"rule:luck-points": 1})
        self.shows(kim, "roll once more, or have a foe roll once more", "body")
        self.assertEqual(ear.heard(kim), ["spend-point"])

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


class WhatIsSaid(Played):
    def test_better_and_worse_passes(self):
        """The desk and the phone say it of a check with a DC that was told, and of no save."""
        self.change("degrees", "The table", "Turn it on", price=2, well=5)
        kim = self.open("now", token=self.kim)

        def asked(call, total, **more):
            pay = {"call": call, "skill": "stealth", "tool": None, "ability": "", "save": None, "said": True, "dc": 15, "group": False, **more}
            self.assertEqual(self.post("/api/events", [{"id": f"{call}.kim", "type": "check_called", "characterId": "kim", "payload": pay}], token=self.dm).status, 200)
            kim.wait_for_selector(".check-ask input")
            kim.fill(".check-ask input", str(total))
            kim.click(".check-ask button:text-is('Send')")
        for n, (total, words) in enumerate(((13, "13, failed by a little: it can pass at a price."), (12, "12, failed."), (19, "19, made it."), (20, "20, made it well."))):
            asked(f"chk-00000000000{n}", total)
            self.shows(kim, words, ".check-said")
            self.post("/api/events", [{"id": f"chk-00000000000{n}.kim.end", "type": "check_closed", "characterId": "kim", "payload": {"call": f"chk-00000000000{n}"}}], token=self.dm)
            kim.wait_for_selector(".check-said", state="detached")
        asked("chk-000000000009", 14, skill=None, save="con")
        self.shows(kim, "14, failed.", ".check-said")

    def test_hard_ground(self):
        """The leap stands with Speed, for everybody, until the table does without."""
        kim = self.phone()
        read = "async () => { const s = (await import('/core/store.js')).getState(); return (await import('/core/rules2024.js')).leapSays(s.derived); }"
        leap = kim.evaluate(read)
        self.assertRegex(leap, r"^Jump: \d+ feet long, \d+ feet high\.")
        kim.click("[data-keep='hero:who']")
        self.shows(kim, leap, ".f-sheet")
        self.change("hard-ground", "Journey and world", "Turn it off")
        self.until(kim, "(w) => !document.body.innerText.includes(w)", leap)
        pack.shut(kim)
        self.house(kim)
        self.shows(kim, "Hard ground costs nothing more", ".house")


class OnATable(Played):
    def test_each_rule_that_has_a_table_is_turned_on(self):
        """What a roll on it does is in tests/test_ruletables.py."""
        families = {f["id"]: f["name"] for f in data("table-rules.json")["families"]}
        moved = {"fumbles": {"who": "heroes"}, "lingering-injuries": {"crit": False, "down": False}, "wild-magic": {"chance": "each"}, "no-putting-back": {"reversed": True}}
        mine = [r for r in RULES.values() if "dm:table" in r.get("hooks", []) and not r.get("waits")]
        self.assertEqual(len(mine), 14)
        for r in mine:
            with self.subTest(r["id"]):
                self.change(r["id"], families[r["family"]], "Turn it off" if r["book"]["on"] else "Turn it on", **moved.get(r["id"], {}))
        self.assertEqual(self.page_.crashed, [])

    def test_a_rule_pressed_while_another_is_saved_waits_for_it(self):
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "chases", "Journey and world")
        # The answers come, and are held back until the test lets them go.
        page.evaluate("""() => { const own = window.fetch; const held = new Promise((r) => { window.letGo = r; });
          window.fetch = async (...a) => { const answer = await own(...a); await held; return answer; }; }""")
        self.foot(page, "Turn it on")
        self.came(lambda: self.laid("chases").get("on"), True)
        self.rule(page, "first-meeting")
        turn = page.locator(".mech-foot button:text-is('Turn it on')")
        self.assertTrue(turn.is_disabled(), "it looks ready and would do nothing")
        page.evaluate("() => window.letGo()")
        self.foot(page, "Turn it on")
        self.came(lambda: self.laid("first-meeting").get("on"), True)
        self.assertEqual(page.crashed, [])


class WhileItIsSaved(Played):
    def test_what_is_chosen_before_the_answer_is_kept(self):
        page = self.mech()
        self.change("natural-rolls", "Fighting", "Turn it on")
        box = lambda s: f".mech-setting:has(legend:has-text({json.dumps(next(x['says'] for x in RULES['natural-rolls']['settings'] if x['key'] == s))})) [role=switch]"
        held = []
        page.route("**/api/campaigns/c*", lambda r: held.append(r) if r.request.method != "GET" and not held else r.continue_())
        page.click(box("checks"))
        self.foot(page, "Change")
        end = time.monotonic() + 15       # as long as every other wait here has
        while not held and time.monotonic() < end:
            page.wait_for_timeout(50)
        self.assertEqual(len(held), 1, "the first change is on its way. Under the rule stands: " + page.inner_text(".mech-foot"))
        page.click(box("saves"))
        held[0].continue_()
        self.came(lambda: self.laid("natural-rolls")["settings"].get("checks"), False)
        self.until(page, "() => [...document.querySelectorAll('.mech-foot button')].some((b) => b.innerText.trim() === 'Change' && !b.disabled)")
        self.foot(page, "Change")
        self.came(lambda: self.laid("natural-rolls")["settings"], {"checks": False, "saves": False})
        self.until(page, "() => ![...document.querySelectorAll('.mech-foot button')].some((b) => b.innerText.trim() === 'Change')")
        self.assertEqual(page.crashed, [])


class Clinging(Played):
    def test_each_rule_of_what_clings_to_a_hero_is_turned_on(self):
        """What its presses do is in tests/test_afflictions.py."""
        families = {f["id"]: f["name"] for f in data("table-rules.json")["families"]}
        moved = {"too-much-remedy": {"doses": 2, "dc": 15}, "slots-drained": {"which": "low", "die": False}}
        mine = [r for r in RULES.values() if "dm:cling" in r.get("hooks", []) and not r.get("waits")]
        self.assertEqual(len(mine), 10)
        for r in mine:
            with self.subTest(r["id"]):
                self.change(r["id"], families[r["family"]], "Turn it on", **moved.get(r["id"], {}))
        self.assertEqual(self.page_.crashed, [])


class Building(Played):
    def test_one_class_each(self):
        """What Build does with it is in tests/test_second_class.py. Here a phone sends one all the same."""
        families = {f["id"]: f["name"] for f in data("table-rules.json")["families"]}
        two = [{"class": "fighter", "subclass": None, "level": 3}, {"class": "rogue", "subclass": None, "level": 1}]
        send = lambda: self.put("/api/characters/kim", {**self.disk("characters", "kim"), "classes": two}, token=self.kim)
        self.change("second-class", families["building"], "Turn it off")
        self.post("/api/table/forge", {"open": True}, token=self.dm)
        got = send()
        self.assertEqual(got.status, 403)
        self.assertIn("one class each", got.body["error"])
        self.change("second-class", families["building"], "Turn it on")
        self.assertEqual(send().status, 200)
        self.assertEqual(self.page_.crashed, [])


class ThePresses(Played):
    """What each press then does is in tests/test_presses.py and tests/test_dangers.py.
    Here the switch reaches the phone and the fight that are open already."""

    FAMILIES = {f["id"]: f["name"] for f in data("table-rules.json")["families"]}

    def turn(self, rid, **moved):
        """The other way from how the table has it, and is it on now? This table is
        older than these rules, so each is off until the DM has said so."""
        rule = RULES[rid]
        on = not self.laid(rid).get("on", False)
        self.change(rid, self.FAMILIES[rule["family"]], "Turn it on" if on else "Turn it off", **(moved if on else {}))
        return on

    def mine(self, hook):
        return [r["id"] for r in RULES.values() if hook in r.get("hooks", []) and not r.get("waits")]

    def test_the_ticks_on_one_attack(self):
        bow = {"id": "lb", "name": "Longbow", "kind": "weapon", "category": "Martial Ranged Weapons", "damage": "1d8 piercing", "properties": "Ammunition (Range 150/600; Arrow), Heavy, Two-Handed", "equipped": True, "qty": 1}
        rec = self.disk("characters", "kim")
        self.keep("characters", {**rec, "inventory": [*rec["inventory"], bow]})
        kim = self.phone(MID)
        ticks = {"into-melee": ["Into a fight"], "called-shots": ["Called shot"], "aim-first": ["I did not aim"], "light": ["I cannot see it", "It cannot see me"], "underwater": ["Under water"]}
        self.assertEqual({r["id"] for r in RULES.values() if any(h.startswith("roll:attack") for h in r.get("hooks", [])) and not r.get("waits") and r["id"] != "flanking"} - set(ticks), set())
        costs = {"into-melee": {"costs": "minus4"}, "called-shots": {"costs": "minus2"}}
        plain = self.attack(kim, "Longbow")["total"]
        self.ready(kim, "Longbow")
        there = "(names) => names.every((n) => document.querySelector(`.action-sheet input[aria-label='${n}']`))"
        gone = "(names) => names.every((n) => !document.querySelector(`.action-sheet input[aria-label='${n}']`))"
        for rid, names in ticks.items():
            with self.subTest(rid):
                for _ in range(2):
                    on = self.turn(rid, **costs.get(rid, {}))
                    self.until(kim, there if on else gone, names)
                if not on:
                    self.turn(rid)
                    self.until(kim, there, names)
        # And what was chosen on the page is what is rolled.
        more = ".action-sheet .extras-more"
        if kim.locator(f"{more}:not([open])").count():
            kim.click(f"{more} > summary")
        kim.check(".action-sheet input[aria-label='Into a fight']")
        kim.check(".action-sheet input[aria-label='Called shot']")
        got = self.attack(kim, "Longbow")
        self.assertEqual((got["ticks"], got["total"]), (["into-melee", "called-shots"], plain - 6))
        self.assertEqual(self.page_.crashed, [])

    def test_the_presses_on_a_line_of_the_fight(self):
        dm = self.desk()
        self.press(dm, "Everyone")
        self.foe(dm, "Goblin Warrior")
        shown = {"surprise": "button[aria-label='Kim Ironhand is surprised']", "cover": "select[aria-label='Cover of Kim Ironhand']", "luck-on-loan": "button[aria-label='Luck on loan: Kim Ironhand']",
                 "armor-against-one": "select[aria-label^='Armor of Kim Ironhand']", "grapple-shove": "button[aria-label='Goblin Warrior grapples somebody']", "knock-out": "button[aria-label^='Goblin Warrior is knocked out']"}
        self.assertEqual(set(self.mine("dm:mark")), set(shown))
        for rid, box in shown.items():
            with self.subTest(rid):
                if rid == "grapple-shove":
                    self.press(dm, "Roll initiative & start")
                    self.came(lambda: self.shared()["started"], True)
                if rid == "knock-out":
                    dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); await r.blow(r.state.combatants.find((c) => c.kind !== 'pc').id, -99, null, {}); }""")
                for _ in range(2):
                    on = self.turn(rid)
                    self.until(dm, "([box, on]) => Boolean(document.querySelector(box)) === on", [box, on])
        self.assertEqual((dm.crashed, self.page_.crashed), ([], []))

    def test_each_rule_of_what_may_happen_to_somebody(self):
        named = {d["rule"]: d["name"] for d in data("dangers.json")["dangers"]}
        mine = self.mine("dm:danger")
        self.assertEqual(set(mine), set(named), "a rule with nothing to press, or something to press by no rule")
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.evaluate("() => { location.hash = '#dm-screen/campaign'; }")
        for rid in mine:
            with self.subTest(rid):
                on = self.turn(rid, **({"most": 30} if rid == "falling" else {}))
                self.until(dm, "([name, on]) => [...document.querySelectorAll(\"[data-keep='danger:what'] option\")].some((o) => o.textContent === name) === on", [named[rid], on])
        self.assertEqual((dm.crashed, self.page_.crashed), ([], []))

    def test_the_hit_first(self):
        kim = self.phone(FIRST_BEST)
        self.attack(kim)
        self.assertTrue(self.story("attack")[-1]["payload"]["waits"])
        # Who tells them if it hits: tests/test_hit_first.py plays both ways in a fight.
        self.change("hit-first", "Fighting", says="dm")
        self.attack(self.phone(FIRST_BEST))
        self.assertEqual(self.story("hit_told"), [])
        self.change("hit-first", "Fighting", "Turn it off")
        kim = self.phone(FIRST_BEST)
        both = self.attack(kim)
        self.assertNotIn("waits", both)
        self.assertGreater(both["damage"], 0)

    def test_ready(self):
        kim = self.open("now", token=self.kim)
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        kim.wait_for_selector("[data-keep='ready:ask']")
        self.change("ready", "Fighting", "Turn it off")
        kim.wait_for_selector("[data-keep='ready:ask']", state="detached")

    def test_what_a_spell_needs(self):
        kim = self.phone()
        gear = lambda: kim.evaluate("async () => (await import('/core/store.js')).getState().derived.castGear.how")          # noqa: E731
        self.assertEqual(gear(), "ask")
        self.change("casting-needs", self.FAMILIES["magic"], how="shut")
        self.came(gear, "shut")
        self.change("casting-needs", self.FAMILIES["magic"], "Turn it off")
        self.came(gear, "off")

    def test_taking_10(self):
        dm = self.open("dm-screen", role="dm", token=self.dm)
        fold = "[data-keep='party:check']"
        dm.click(f"{fold} > summary")
        dm.select_option(f"{fold} [data-keep='party:check:what']", "s:stealth")
        dm.fill(f"{fold} [data-keep='party:check:dc']", "15")
        for _ in range(2):
            on = self.turn("take-ten")
            self.until(dm, "(on) => Boolean(document.querySelector('[data-take=kim]')) === on", on)
        self.assertEqual((dm.crashed, self.page_.crashed), ([], []))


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
