"""What a foe has so often a day is counted, and its spells have buttons (PU-32).

The stat blocks are the book's own. The first class asks the shipped modules in
node, the second is the DM's desk with a phone beside it.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_items import NODE, ask
from tests.test_v37_fight import DM, FALLS, HIGH, KIM, LOW, Table, shoot

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

READ = """
const f = await import(app + 'core/foemagic.js');
const all = async (file, key) => { const x = await read('compendium/' + file + '.json'); return x[key] || x; };
const [monsters, spells, { mechanics }] = [await all('monsters', 'monsters'), await all('spells', 'spells'), await read('spell-mechanics.json')];
const foe = (name) => monsters.find((m) => m.name === name);
const spell = (id) => spells.find((s) => s.id === id);
const casts = (name) => f.castsOf(foe(name)).map((one) => ({ ...one, work: f.workOf(one, foe(name), f.spellNamed(one.name, spells), mechanics) }));
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class WhatTheStatBlockSays(unittest.TestCase):
    def test_what_it_has_so_often_a_day(self):
        got = ask(READ + """
const day = (name) => f.dayUses(foe(name)).map((x) => [x.name, x.max, x.lair]);
const lich = foe('Lich');
console.log(JSON.stringify({ dragon: day('Adult Red Dragon'), mage: day('Mage'), hag: day('Night Hag'), ogre: day('Ogre'),
  left: [undefined, { 'Legendary Resistance': 4 }, { 'Legendary Resistance': -1 }].map((used) => f.resists({ used }, lich).left),
  none: f.resists({}, foe('Ogre')),
  odd: ['Recharge 5-6', 'Costs 2 Actions', null, '3/Day, or 4/Day in Lair', '1/Day; Requires Soul Bag'].map((x) => f.perDay(x)) }));""")
        self.assertEqual(got["dragon"], [["Legendary Resistance", 3, 1]])
        self.assertEqual(got["mage"], [["Misty Step", 3, 0], ["Protective Magic", 3, 0]])
        self.assertEqual((got["hag"], got["ogre"], got["none"]), ([["Nightmare Haunting", 1, 0]], [], None))
        self.assertEqual(got["left"], [4, 0, 5])
        self.assertEqual(got["odd"], [None, None, None, {"max": 3, "lair": 1}, {"max": 1, "lair": 0}])

    def test_a_recharge_with_a_long_dash_counts_as_well(self):
        got = ask("""const f = await import(app + 'core/fight.js');
console.log(JSON.stringify(f.recharges({ actions: ['5-6', '5\u20136', '6'].map((n) => ({ name: `Gust (Recharge ${n})`, text: '' })) }).map((r) => r.min)));""")
        self.assertEqual(got, [5, 5, 6])

    def test_every_spell_a_monster_names_is_found(self):
        got = ask(READ + """
const lost = [];
for (const m of monsters) for (const one of f.castsOf(m)) if (!f.spellNamed(one.name, spells)) lost.push([m.name, one.name]);
const short = (list) => list.map((x) => [x.from, x.name, x.work.kind, x.work.level, x.work.save || x.work.plan?.toHit || null, x.use?.max || 0]);
const lich = casts('Lich');
const by = (name) => lich.find((x) => x.name === name);
console.log(JSON.stringify({ lost, count: lich.length, ball: [by('Fireball').work.plan.dice, by('Fireball').work.dc, by('Fireball').work.half],
  chain: by('Chain Lightning').use, gaze: short([by('Fear')]), knife: short(casts('Adult Silver Dragon').filter((x) => x.name === 'Ice Knife')),
  missile: short(casts('Night Hag').filter((x) => x.name === 'Magic Missile')), devil: casts('Pit Fiend').map((x) => [x.name, x.recharge, x.work.level]),
  charm: short(casts('Succubus')), none: f.castsOf(foe('Black Pudding')).length }));""")
        self.assertEqual(got["lost"], [])
        self.assertEqual((got["count"], got["ball"]), (18, ["10d6", 20, True]))
        self.assertEqual(got["chain"], {"key": "spell:Chain Lightning", "name": "Chain Lightning", "max": 1, "lair": 0})
        self.assertEqual(got["gaze"], [["Frightening Gaze", "Fear", "save", 3, "wis", 0]])
        self.assertEqual(got["knife"], [[None, "Ice Knife", "attack", 1, 11, 0]])
        self.assertEqual(got["missile"], [[None, "Magic Missile", "sure", 4, None, 0]])
        self.assertEqual(got["devil"], [["Fireball", "Hellfire Spellcasting", 5], ["Hold Monster", "Hellfire Spellcasting", 7], ["Wall of Fire", "Hellfire Spellcasting", 4]])
        self.assertEqual((got["charm"], got["none"]), ([["Charm", "Dominate Person", "save", 8, "wis", 0]], 0))

    def test_what_the_words_of_a_spell_leave_on_who_fails(self):
        got = ask(READ + """
const said = (id) => { const p = f.spellPuts(spell(id)); return p && [p.names.join(' '), p.ends && `${p.ends.at} ${p.ends.whose} ${p.ends.turns}`]; };
console.log(JSON.stringify(Object.fromEntries(['hold-person', 'charm-person', 'color-spray', 'sunbeam', 'hideous-laughter', 'hypnotic-pattern', 'grease', 'banishment',
  'sleep', 'fireball', 'slow', 'command', 'eyebite', 'mind-spike'].map((id) => [id, said(id)]))));""")
        minute = "end self 10"
        self.assertEqual(got, {
            "hold-person": ["Paralyzed", minute], "charm-person": ["Charmed", None], "color-spray": ["Blinded", "end source 1"],
            "sunbeam": ["Blinded", "start source 1"], "hideous-laughter": ["Prone Incapacitated", minute], "hypnotic-pattern": ["Charmed Incapacitated", minute],
            "grease": ["Prone", None], "banishment": ["Incapacitated", minute], "sleep": ["Incapacitated", "end self 1"],
            "fireball": None, "slow": None, "command": None, "eyebite": None, "mind-spike": None})


class WhatAPhoneIsSent(unittest.TestCase):
    def test_what_a_foe_has_used_is_the_dms(self):
        fight = {"id": "current", "started": True, "combatants": [
            {"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim"},
            {"id": "c2", "kind": "monster", "name": "Lich", "hp": 9, "hpMax": 9, "used": {"Legendary Resistance": 2, "spell:Fear": 1}}]}
        self.assertNotIn("used", json.dumps(table.redact_encounter(fight, KIM)))
        self.assertIn("used", json.dumps(table.redact_encounter(fight, DM)))


class TheDesk(Table):
    def of(self, name):
        return next(c for c in self.shared()["combatants"] if c["name"] == name)

    def used(self, name):
        return self.of(name).get("used")

    def up(self, dm, who):
        """Its turn, and what it can do stands in its line."""
        for _ in range(4):
            if f"{who}'s turn" in dm.inner_text(".fight-now"):
                return
            self.press(dm, "Next turn")
            dm.wait_for_timeout(150)
        self.fail(f"{who} never came up")

    def test_legendary_resistance_is_one_press_and_is_kept(self):
        dm = self.desk()
        dm.evaluate(FALLS, LOW)
        self.fight(dm, ("Adult Red Dragon", 1), ("Ogre", 1))
        phone = self.open("now", token=self.kim)
        self.press(dm, "Call for a save")
        dm.click(".call-ability button:text-is('Wis')")
        dm.click(".call-picks button:text-is('Every foe')")
        dm.fill("[data-keep^='call:dc']", "25")
        dm.click(".call-form button:text-is('Ask 2')")
        line = dm.locator(".call-open li:has-text('Adult Red Dragon')")
        self.assertNotIn("Yours to settle: Legendary Resistance", line.inner_text())
        self.assertEqual(dm.locator(".call-open li:has-text('Ogre') button:has-text('Legendary Resistance')").count(), 0)
        shoot(dm, "legendary-resistance", ".call-open")
        line.locator("button:text-is('Legendary Resistance, 3 left')").click()
        self.sees(line, "Legendary Resistance: made it")
        self.came(lambda: self.used("Adult Red Dragon"), {"Legendary Resistance": 1})
        # Turned over, it has its use back. And used after all.
        line.locator("button:text-is('Fails after all')").click()
        self.came(lambda: self.used("Adult Red Dragon"), {"Legendary Resistance": 0})
        line.locator("button:text-is('Legendary Resistance, 3 left')").click()
        self.came(lambda: self.used("Adult Red Dragon"), {"Legendary Resistance": 1})
        dm.reload()
        row = self.line(dm, "Adult Red Dragon")
        row.locator("[aria-label='2 of 3 left: Legendary Resistance']").wait_for()
        dm.click(".call-open button.act:text-matches('^(Apply|Done)')")
        # By hand, down to none: then there is no button, and it says why.
        for left in (1, 0):
            row.locator("button[aria-label='Adult Red Dragon uses Legendary Resistance']").click()
            row.locator(f"[aria-label='{left} of 3 left: Legendary Resistance']").wait_for()
        dm.evaluate(FALLS, LOW)
        self.press(dm, "Call for a save")
        dm.click(".call-picks button:text-is('Every foe')")
        dm.fill("[data-keep^='call:dc']", "25")
        dm.click(".call-form button:text-is('Ask 2')")
        self.sees(line, "Its Legendary Resistance is used up")
        self.assertEqual(line.locator("button:has-text('Legendary Resistance')").count(), 0)
        phone.wait_for_timeout(300)
        self.assertNotIn("Legendary", phone.inner_text("body"))
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_one_more_in_its_lair(self):
        dm = self.desk()
        self.fight(dm, ("Adult Red Dragon", 1))
        row = self.line(dm, "Adult Red Dragon")
        row.locator("button:text-is('In its lair, one more')").click()
        row.locator("[aria-label='4 of 3 left: Legendary Resistance']").wait_for()
        self.assertEqual(row.locator("button:text-is('In its lair, one more')").count(), 0)
        self.came(lambda: self.used("Adult Red Dragon"), {"Legendary Resistance": -1})

    def test_the_spells_of_a_foe_have_buttons(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Lich", 1))
        self.up(dm, "Lich")
        spells = dm.locator(".acts-spells")
        spells.wait_for()
        shoot(dm, "foe-spells", ".acts")
        ball = spells.locator("button[aria-label='Chain Lightning: ask for the save']")
        self.assertIn("1 left today", ball.inner_text())
        ball.click()
        self.shows(dm, "A save against Chain Lightning", ".call-form")
        self.assertEqual(dm.input_value("[data-keep^='call:dc']"), "20")
        self.assertGreater(int(dm.input_value("[data-keep^='call:damage']")), 40)
        # Nothing is spent by looking.
        dm.click(".call-form button:text-is('Cancel')")
        self.assertIsNone(self.used("Lich"))
        ball.click()
        dm.click(".call-who button:text-is('Kim Ironhand')")
        dm.click(".call-form button:text-is('Ask 1')")
        self.came(lambda: self.used("Lich"), {"spell:Chain Lightning": 1})
        dm.click(".call-open button:text-is('Drop it')")
        self.sees(spells.locator("button[aria-label^='Chain Lightning']"), "none left today")
        # What a failure does is filled in, and the spell is what it concentrates on.
        spells.locator("button[aria-label='Frightening Gaze: Fear: ask for the save']").click()
        self.assertTrue(dm.locator(".call-form label:has-text('Whoever fails has Fear from Lich: Frightened') input").is_checked())
        dm.click(".call-who button:text-is('Kim Ironhand')")
        dm.click(".call-form button:text-is('Ask 1')")
        self.came(lambda: self.of("Lich")["concentrating"], "Fear")
        dm.click(".call-open button:text-is('Drop it')")
        # One that is its words is said and counted.
        spells.locator("summary:text-is('Its other spells')").click()
        spells.locator("button[aria-label='Plane Shift: say it is cast']").click()
        self.came(lambda: self.used("Lich"), {"spell:Chain Lightning": 1, "spell:Plane Shift": 1})
        self.line(dm, "Lich").locator("button[aria-label='Give Lich a casting of Plane Shift back']").click()
        self.came(lambda: self.used("Lich"), {"spell:Chain Lightning": 1, "spell:Plane Shift": 0})
        self.assertEqual(dm.crashed, [])

    def test_a_spell_that_attacks_is_rolled(self):
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Adult Red Dragon", 1))
        self.up(dm, "Adult Red Dragon")
        dm.click("button[aria-label='Who Adult Red Dragon attacks']")
        dm.click(".action-sheet button:has-text('Kim Ironhand')")
        dm.click("button[aria-label='Fiery Rays: Scorching Ray: roll the attack']")
        dm.wait_for_function("() => document.querySelectorAll('.swings .swing').length === 3")
        self.shows(dm, "Scorching Ray", ".swings")
        # The roll first: each that hits has its damage behind a press of its own.
        self.assertEqual(dm.locator(".swings button:has-text('to Kim Ironhand')").count(), 0)
        for _ in range(3):
            dm.locator(".swings button:has-text('Roll the damage')").first.click()
        self.assertEqual(dm.locator(".swings button:has-text('to Kim Ironhand')").count(), 3)
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
