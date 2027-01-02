"""Where the rules of a table meet what came beside them: spells the DM made,
classes of the table's own, and the casts and lines of a fight.

Each half has tests of its own. Here is only what neither could see alone.
"""
from __future__ import annotations

import unittest

from tests import test_fails
from tests.test_asks import HOLD
from tests.test_items import NODE
from tests.test_own_class import kim, record, run
from tests.test_own_class_holds import FIGHT
from tests.test_own_origins import Origins
from tests.test_rules_at_play import DICE
from tests.test_spell_craft import craft
from tests.test_v37_fight import FALLS, HIGH, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

# craft() and run() have a say() of their own, and craft() a book().
LAID = DICE.replace("const say = (x) => console.log(JSON.stringify(x));", "").replace("const book", "const rulebook").replace("joinRules(book", "joinRules(rulebook")
LANCE = """const lance = work.recordOf({ ...work.blankForm(), ...base, name: 'Two Coats', way: 'attack', damage: '1d6', type: 'cold', damage2: '2d8', type2: 'fire' }, 'own-two');
"""


@unittest.skipUnless(NODE, "node is not installed")
class ASpellTheDmMade(unittest.TestCase):
    def test_its_critical_hit_is_the_tables(self):
        """A 20 on the d20, then every die a 2. By hand: 1d6 and 2d8."""
        got = craft(LAID + LANCE + """const fall = (crits) => sc.rollSpell(plan(lance), {}, { crits, rng: falls(20, 2) });
          say([undefined, ...['double', 'most', 'all'].map((damage) => T.settingsOf(lay({ 'critical-hits': { settings: { damage } } }), 'critical-hits').damage)].map((c) => [fall(c).sum, fall(c).rolls[0].extra]));""")
        self.assertEqual(got, [[4 + 8, "4 cold and 8 fire damage"], [4 + 8, "4 cold and 8 fire damage"],
                               [6 + 2 + 16 + 4, "8 cold and 20 fire damage"], [4 + 8, "4 cold and 8 fire damage"]])

    def test_both_kinds_of_its_damage_reach_the_fight(self):
        """The DM's line lays each kind on the foe by itself, and one of them may be resisted."""
        got = craft(LAID + LANCE + """const F = await import(app + 'core/fight.js');
          const res = sc.rollSpell(plan(lance), {}, { crits: 'most', rng: falls(20, 2) });
          const ev = { id: 'e1', type: 'spell_cast', ts: new Date().toISOString(), fightId: 'f', characterId: 'kim', payload: { spell: lance.name, hits: res.hits } };
          say(F.openHits([ev], { started: true, fightId: 'f' }).map((h) => [h.crit, h.parts]));""")
        self.assertEqual(got, [[True, [{"amount": 8, "type": "cold"}, {"amount": 20, "type": "fire"}]]])

    def test_a_smite_after_a_critical_hit_names_no_way_to_count_it(self):
        """How the dice of a critical hit count is the table's to say, and not this line's."""
        got = craft("say(plan(spells.find((s) => s.name === 'Divine Smite')).note);")
        self.assertNotIn("once more", got)
        self.assertIn("critical hit", got)


@unittest.skipUnless(NODE, "node is not installed")
class AClassThatIsNotHere(unittest.TestCase):
    """A Stoker on a screen without the Stoker: its die is not known, whatever the table's rests are."""

    HERO = kim(10, "stoker", hp={"max": 95, "current": 80, "temp": 0}, hitDice={"spent": {"stoker": 6}})

    def test_the_rests_of_the_table_spend_none_of_its_dice(self):
        got = run(FIGHT + """const s = sources({ compendium, homebrew: [] }); const d = derive(H, s);
          const night = (rest, dice) => { const r = eng.longRest(H, d, { rest, dice }); return [r.patch.hp.current, r.patch.hitDice.spent, r.patch.hitDice.remaining, r.rolled.length]; };
          say([night({ hitPoints: 'none', hitDice: 'none' }, { stoker: 3 }), night({ hitPoints: 'none', hitDice: 'half' }, { stoker: 3 }), night({ hitPoints: 'none', hitDice: 'all' }, { stoker: 3 }),
            eng.suggestHitDice({ ...d, hitDice: { pools: eng.nightDice(d, { hitDice: 'half' }) } })]);""", H=self.HERO)
        self.assertEqual(got, [[80, {"stoker": 6}, 4, 0], [80, {"stoker": 1}, 9, 0], [80, {}, 10, 0], {}])

    def test_with_the_class_they_are_spent(self):
        got = run(FIGHT + """const s = sources({ compendium, homebrew: [C] }); const d = derive(H, s);
          const r = eng.longRest(H, d, { rest: { hitPoints: 'none', hitDice: 'none' }, dice: { stoker: 1 }, rng: { die: () => 1 } });
          say([r.rolled.length, r.patch.hitDice.spent, r.patch.hp.current > 80]);""", H=self.HERO, C=record("stoker"))
        self.assertEqual(got, [1, {"stoker": 7}, True])

    def test_dying_at_once_goes_by_the_maximum_that_was_saved(self):
        """80 hit points of 95: 174 leaves 94 over and 175 leaves 95."""
        got = run(FIGHT + LAID + """const { strikeHero } = await import(app + 'modes/dm/runner.js');
          const tableRules = lay({ 'instant-death': { on: true } }); const s = { ...sources({ compendium, homebrew: [] }), tableRules };
          say([174, 175].map((n) => { const o = strikeHero(H, s, -n); return [Boolean(o.res.killed), o.hero.deathSaves?.failures || 0]; }));""", H=self.HERO)
        self.assertEqual(got, [[False, 0], [True, 3]])


@unittest.skipUnless(NODE, "node is not installed")
class TheStore(unittest.TestCase):
    def test_a_sheet_is_worked_out_with_the_own_class_and_the_rules_at_once(self):
        got = run(LAID + """const tableRules = lay({}); store.setState({ homebrew: [C], tableRules });
          const s = store.sources(); say([s.classes.some((c) => c.id === 'stoker'), s.tableRules === tableRules, s.homebrew.length]);""", C=record("stoker"))
        self.assertEqual(got, [True, True, 1])

    def test_a_backup_holds_both_and_says_its_number(self):
        got = run("""const t = await import(app + 'core/transfer.js');
          const records = { characters: [H], homebrew: [C], 'custom-spells': [{ id: 'own-a', name: 'Tin Lance', level: 1 }],
            campaigns: [{ id: 'camp', name: 'Camp', tableRules: { v: 1, seen: 2, set: { flanking: { on: true } }, own: [] } }], 'rules-dm': [{ id: 'camp', hidden: { set: {}, own: [] } }] };
          const back = t.readFile(JSON.stringify({ format: t.BACKUP_FORMAT, version: 6, records, events: [] }), compendium.classes.map((c) => c.id));
          say([t.BACKUP_VERSION, back.error ?? null, back.warnings ?? null, Object.keys(back.records).sort()]);""", H=AClassThatIsNotHere.HERO, C=record("stoker"))
        self.assertEqual(got, [8, None, None, ["campaigns", "characters", "custom-spells", "homebrew", "rules-dm"]])


@unittest.skipUnless(NODE, "node is not installed")
class ACastBeforeTheFight(unittest.TestCase):
    def test_a_twenty_that_saves_is_not_among_those_who_failed(self):
        """What the desk says became of a spell goes by who made it at this table."""
        got = run(LAID + """const F = await import(app + 'core/fight.js');
          const ask = { spellId: 'hold-person', save: 'wis', dc: 25, half: false, damage: [] };
          const fight = { fightId: 'f', started: true, early: ['e1'], asked: [], combatants: ['Ogre', 'Ghoul', 'Rat'].map((n) => ({ id: n, name: n, kind: 'monster', side: 'enemy', hp: 9, hpMax: 9 })) };
          const [open] = F.openAsks([{ id: 'e1', type: 'spell_cast', characterId: 'kim', fightId: null, payload: { spell: 'Hold Person', ask } }], fight);
          const rules = lay({ 'natural-rolls': { on: true } });
          const land = (naturals) => { const call = F.newCall({ ability: 'wis', dc: 25, targets: ['Ogre', 'Ghoul', 'Rat'], from: { event: 'e1' }, naturals });
            F.answerCall(call, 'Ogre', { total: 20, nat: 20 }); F.answerCall(call, 'Ghoul', { total: 26, nat: 1 }); F.answerCall(call, 'Rat', { total: 25, nat: 15 });
            const done = F.settleCall(call, fight.combatants, {}); return F.landCall({ ...fight, call }, done, {}).fight.casts.e1.failed; };
          say([open.early, land(T.byFace(rules, 'save')), land(T.byFace(lay({}), 'save'))]);""")
        self.assertEqual(got, [True, ["Ghoul"], ["Ogre"]])


class OnTheDesk(test_fails.TheDesk):
    """The DM's screen, with a phone at the table."""

    def lay(self, rules):
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)

    def test_flanking_and_the_captain_both_stand_in_the_line(self):
        self.lay({"flanking": {"on": True, "settings": {"gives": "adv"}}})
        dm = self.desk()
        dm.evaluate(FALLS, HIGH)
        self.fight(dm, ("Hobgoblin Captain", 1), ("Ogre", 1))
        self.to(dm, "Ogre")
        dm.click(test_fails.NEAR)
        dm.evaluate("() => document.querySelector(\"input[aria-label='Ogre flanks']\").click()")
        self.until(dm, "() => document.querySelector(\"input[aria-label='Ogre flanks']\")?.checked")
        self.assertEqual(dm.get_attribute(test_fails.NEAR, "aria-pressed"), "true")
        self.assertIn("by the rules: advantage (Aura of Authority)", dm.inner_text("select[aria-label='How Ogre rolls']"))
        self.assertEqual(dm.crashed, [])

    def test_a_cast_waits_in_a_fight_that_a_waiting_rule_changes_first(self):
        """The rule is laid down before the dice fall, and the spell cast before them is still asked for."""
        self.put("/api/rules-dm/c", {"id": "c", "wait": {"initiative": {"fightId": "gone", "to": {"settings": {"rolls": "sides"}}}}}, token=self.dm)
        self.lay({})
        dm = self.desk()
        self.cast("Hold Person", HOLD)
        self.heard(dm)
        self.press(dm, "Everyone")
        self.foe(dm, "Goblin Warrior", 2)
        self.press(dm, "Roll initiative & start")
        self.shows(dm, "Kim Ironhand cast Hold Person before the fight", ".cast-call")
        self.came(lambda: (self.sandbox.data / "encounters/current.json").exists() and self.shared().get("early"), ["e-1"])
        self.assertEqual(len({c["init"] for c in self.shared()["combatants"] if c["kind"] == "monster"}), 1)
        self.assertEqual(self.disk("campaigns", "c")["tableRules"]["set"]["initiative"]["settings"]["rolls"], "sides")
        self.assertEqual(dm.crashed, [])


# What it borrows from is run in its own file.
for _name in [n for n in dir(test_fails.TheDesk) if n.startswith("test_")]:
    setattr(OnTheDesk, _name, None)


class OnTheSheet(Origins):
    def test_a_dry_night_without_the_class_asks_for_no_dice(self):
        self.keep("characters", kim(10, "stoker", hp={"max": 95, "current": 80, "temp": 0}))
        self.keep("campaigns", {"id": "c", "name": "Camp", "active": True, "day": 1,
                                "tableRules": {"v": 1, "seen": 2, "set": {"rests": {"settings": {"hitPoints": "none"}}}, "own": []}})
        page = self.open("sheet")
        self.shows(page, "This hero's class, stoker, is not among the rules here.", ".not-here")
        page.click("[data-door='rest']")
        page.locator(".action-sheet button:text-is('Long rest')").first.click()
        self.shows(page, "A long rest gives no hit points back here.")
        self.assertNotIn("You can spend Hit Dice", page.locator("body").inner_text())
        page.locator(".sheet-act:text-is('Take the rest')").click()
        self.shows(page, "Long rest taken")
        self.assertEqual(self.kim()["hp"]["current"], 80)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
