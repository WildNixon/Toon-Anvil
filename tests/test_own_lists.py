"""A spell for one subclass, a class with a slot table of its own, and points that pay for a spell a player picked.

docs/ACTION-PLAN-PDF-PREP.md, A3 and A5. The classes, the spells and the subclasses are made up for these tests.
"""
from __future__ import annotations

import json
import unittest

from tests import trap_book
from tests.test_own_class import LAMPLIGHTER, run
from tools import giving

ROWS = [[2]] * 2 + [[3, 1]] * 2 + [[0, 4, 2]] * 15 + [[1, 1, 1, 1, 1, 1]]


def brewer(**more):
    """A class that is saved, with a table of slots that no class of the rules has."""
    return {"id": "brewer", "kind": "class", "custom": True, "name": "Brewer", "hitDie": 8, "savingThrows": ["con", "wis"], "columns": [], "features": [], "options": {}, "subclassLevel": 3,
            "casting": {"castsAs": None, "ability": "wis", "points": None, "slots": ROWS},
            "spellList": [{"name": "Bless", "level": 1}, {"name": "Fly", "level": 3}],
            "progression": [["Level", "Cantrips", "Prepared Spells"], *[[str(n), "2", "4"] for n in range(1, 21)]], **more}


def sipper(**more):
    """One that pays with points: at most two for a spell until level 9, and a level 3 spell costs five."""
    return brewer(id="sipper", name="Sipper", columns=[{"key": "sips", "name": "Sips", "kind": "number", "steps": [[1, 6], [9, 20]]}, {"key": "sip_limit", "name": "Sip Limit", "kind": "number", "steps": [[1, 3], [9, 5]]}],
                  casting={"castsAs": None, "ability": "int", "points": {"pool": "Sips", "cost": {"1": 2, "2": 3, "3": 5}, "most": "sip_limit"}},
                  features=[{"level": 1, "name": "Sips", "text": "", "effects": [{"type": "resource", "own": True, "name": "Sips", "max": "sips", "recharge": "long"}]}], **more)


HOUSE = {"id": "copper-circle", "kind": "subclass", "name": "Copper Circle", "class": "druid", "features": [{"level": 3, "name": "Copper", "text": "It is copper.", "effects": []}]}
SETUP = """
const r = await import(app + 'core/rules2024.js');
const acts = await import(app + 'core/heroacts.js');
const cast = await import(app + 'core/spellcast.js');
const { waysOf } = await import(app + 'core/commands.js');
const hero = (classes, more = {}) => ({ id: 'h', name: 'H', abilities: { str: 10, dex: 10, con: 10, int: 16, wis: 14, cha: 10 }, classes, hp: {}, inventory: [], spells: { known: [], prepared: [] }, ...more });
const put = (...homebrew) => { store.setState({ homebrew }); return store.sources(); };
const spellOf = (id) => compendium.spells.find((s) => s.id === id);
"""


def play(body, **names):
    return run(SETUP + body, **names)


class OneSubclass(unittest.TestCase):
    LASH = {"id": "lash", "name": "Lash", "level": 1, "custom": True, "classes": ["Cleric: Life Domain"]}
    SONG = {"id": "song", "name": "Song", "level": 1, "custom": True, "classes": ["Druid: Copper Circle"]}

    def test_it_is_offered_to_that_subclass_and_to_nobody_else(self):
        got = play("""const s = put(HOUSE);
            const ask = (c, spell) => { const ch = hero([c], { spells: { known: [], prepared: [spell.id] } });
              const p = r.spellbookProblems(ch, s.classes, [spell], [], s.homebrew);
              return [r.onLists(spell, p.spellLists), p.wrongClass.length, r.spellReach(ch, s.classes, spell, s.homebrew)]; };
            say([ask({ class: 'cleric', subclass: 'life-domain', level: 5 }, LASH), ask({ class: 'cleric', subclass: 'other-domain', level: 5 }, LASH), ask({ class: 'cleric', level: 2 }, LASH),
              ask({ class: 'wizard', subclass: 'life-domain', level: 5 }, LASH), ask({ class: 'druid', subclass: 'copper-circle', level: 5 }, SONG), ask({ class: 'druid', subclass: 'circle-of-the-land', level: 5 }, SONG)]);""",
                   LASH=self.LASH, SONG=self.SONG, HOUSE=HOUSE)
        yes, no = [True, 0, 3], [False, 1, 0]
        self.assertEqual(got, [yes, no, no, no, yes, no])

    def test_a_subclass_that_was_renamed_keeps_its_spells(self):
        got = play("""const s = put({ ...HOUSE, name: 'Brass Circle' });
            const names = r.listNames({ class: 'druid', subclass: 'copper-circle', level: 5 }, s.classes.find((c) => c.id === 'druid'), s.homebrew);
            say([names, r.namesList(SONG, names), r.namesList({ classes: ['druid :  brass circle'] }, names), r.namesList({ classes: ['Druid'] }, names), r.namesList({ classes: ['Circle'] }, names)]);""", SONG=self.SONG, HOUSE=HOUSE)
        self.assertTrue(play("say(r.namesList({ classes: ['Druid: Café Circle'] }, ['Druid: Brass Circle', 'Druid: caf-circle']));"), "an id has no accents")
        self.assertEqual(got, [["Druid", "Druid: Brass Circle", "Druid: copper-circle"], True, True, True, False])

    def test_it_is_cast_with_the_numbers_of_its_class(self):
        got = play("""const s = put(HOUSE);
            const d = derive(hero([{ class: 'wizard', level: 3 }, { class: 'druid', subclass: 'copper-circle', level: 3 }], { spells: { known: [], prepared: ['song'] } }), s);
            say([acts.castingFor(d, SONG).name, acts.castingFor(d, { ...SONG, classes: ['Wizard'] }).name]);""", SONG=self.SONG, HOUSE=HOUSE)
        self.assertEqual(got, ["Druid", "Wizard"])

    def test_a_class_of_the_tables_own_is_named_by_a_spell_too(self):
        got = play("""const s = put(BREWER);
            const ch = hero([{ class: 'brewer', level: 3 }], { spells: { known: [], prepared: ['mash'] } });
            const ask = (spell) => [r.spellbookProblems(ch, s.classes, [spell], [], []).wrongClass.length, r.spellReach(ch, s.classes, spell, [])];
            say([ask({ id: 'mash', name: 'Mash', level: 2, custom: true, classes: ['Brewer'] }), ask({ id: 'mash', name: 'Mash', level: 2, custom: true, classes: ['Wizard'] }), ask({ id: 'mash', name: 'Mash', level: 2, custom: true, classes: [] })]);""", BREWER=brewer())
        self.assertEqual(got, [[0, 2], [1, 0], [0, 2]])

    def test_how_a_book_writes_it(self):
        got = run("""const { plainClasses } = await import(app + 'homebrew/spell-in.js');
            const subs = [{ class: 'Druid', name: 'Copper Circle' }, { class: 'Cleric', name: 'Life Domain' }, { class: 'Kettler', name: 'The Spout' }];
            say(['Copper Circle', 'the Copper Circle', 'Druid: Copper Circle', 'Druid (Copper Circle)', 'Druids (copper circle)', 'Copper Circle Druid', 'Kettler: Spout', 'Wizard: Copper Circle', 'Tin Circle', 'Druids', 'Cleric: Tin Domain']
              .map((n) => { const { classes, odd } = plainClasses([n], ['Druid', 'Cleric', 'Wizard', 'Kettler'], subs); return classes[0] || odd; }));""")
        its = "Druid: Copper Circle"
        self.assertEqual(got, [its] * 6 + ["Kettler: The Spout", ["Wizard: Copper Circle"], ["Tin Circle"], "Druid", ["Cleric: Tin Domain"]])


    def test_a_cantrip_for_a_subclass_is_one_of_its_class(self):
        got = play("say([['Cleric'], ['Cleric: Life Domain'], ['Druid: Copper Circle'], 'Cleric', null].map((classes) => r.ofClass({ classes }, 'Cleric')).concat(r.namesList({ classes: 'Wizard' }, ['Wizard'])));")
        self.assertEqual(got, [True, True, False, True, False, True])

    def test_names_in_other_letters(self):
        got = play("""const { plainClasses } = await import(app + 'homebrew/spell-in.js'); const subs = [{ class: 'Druid', name: 'Луна' }, { class: 'Druid', name: 'Солнце' }];
            say([r.namesList({ classes: ['Druid: Солнце'] }, ['Druid: Луна']), r.namesList({ classes: ['Druid: ЛУНА'] }, ['Druid: Луна']), plainClasses(['Жрец', 'луна'], ['Druid'], subs)]);""")
        self.assertEqual(got, [False, True, {"classes": ["Druid: Луна"], "odd": ["Жрец"]}])


class OwnSlots(unittest.TestCase):
    def test_the_sheet_has_the_slots_of_its_table(self):
        got = play("""const s = put(BREWER);
            const at = (...c) => { const d = derive(hero(c), s); return [d.spellcasting?.slots, d.spellcasting?.ability]; };
            say([at({ class: 'brewer', level: 1 }), at({ class: 'brewer', level: 3 }), at({ class: 'brewer', level: 9 }), at({ class: 'brewer', level: 20 }), at({ class: 'brewer', level: 3 }, { class: 'wizard', level: 3 })]);""", BREWER=brewer())
        self.assertEqual(got, [[[2], "wis"], [[3, 1], "wis"], [[0, 4, 2], "wis"], [[1] * 6, "wis"], [[7, 3], "wis"]], "beside a wizard of level 3 (4 and 2) they are added")

    def test_the_table_goes_before_the_class_it_borrows_from(self):
        mine = brewer(casting={"castsAs": "wizard", "ability": None, "points": None, "slots": ROWS})
        got = play("""const s = put(BREWER); const d = derive(hero([{ class: 'brewer', level: 9 }]), s);
            say([d.spellcasting.slots, d.spellcasting.ability, r.spellReach(hero([{ class: 'brewer', level: 9 }]), s.classes, spellOf('fly')), r.spellReach(hero([{ class: 'brewer', level: 3 }]), s.classes, spellOf('fly')),
              r.spellSlotsFor([{ class: 'brewer', level: 3 }, { class: 'fighter', level: 3 }], s.classes), r.spellSlotsFor([{ class: 'brewer', level: 3 }, { class: 'wizard', level: 1 }], s.classes),
              r.spellSlotsFor([{ class: 'brewer', level: 20 }, { class: 'wizard', level: 1 }], s.classes).length]);""", BREWER=mine)
        self.assertEqual(got, [[0, 4, 2], "int", 3, 2, [3, 1], [4, 3], 9], "beside a fighter its own, beside a wizard the two are levels 3 and 1 of one")

    def test_a_broken_table_breaks_no_sheet(self):
        got = play("""say([null, 'x', [], [1, 2], [['a', -1, 2.5, 3, 1e9]], { 0: [1] }].map((slots) => { const s = put({ ...BREWER, casting: { castsAs: 'paladin', slots } });
            return derive(hero([{ class: 'brewer', level: 1 }]), s).spellcasting?.slots ?? null; }));""", BREWER=brewer())
        self.assertEqual(got, [[2], [2], [2], [2], [0, 0, 0, 3], [2]])

    def test_one_slot_is_spent_and_a_long_rest_brings_it_back(self):
        got = play("""const { rest } = { rest: (await import(app + 'core/engine.js')).longRest };
            const s = put(BREWER); const h = hero([{ class: 'brewer', level: 3 }], { spells: { known: [], prepared: ['bless'] } });
            const pay = cast.payFor(h, derive(h, s), spellOf('bless'));
            const after = { ...h, ...pay.patch }; const d = derive(after, s);
            const none = { ...h, slotState: { 1: 3, 2: 1 } };
            say([pay.level, d.spellcasting.slotState, cast.payFor(none, derive(none, s), spellOf('bless')).error]);""", BREWER=brewer())
        self.assertEqual(got[0], 1)
        self.assertEqual(got[1], {"1": 1})
        self.assertEqual(got[2], "No slot high enough is left")

    def test_the_page_keeps_its_table_and_the_dm_can_change_it(self):
        got = run("""const o = bench(PAGE); const rec = own.finishedOrigin(o);
            const again = own.openOrigin ? own.openOrigin(rec) : null;
            o.cast.slots = '1: 2\\n3: 4, 2'; const changed = own.finishedOrigin(o).casting.slots;
            o.cast.slots = null; const lent = own.finishedOrigin(o).casting;
            say([rec.casting.slots?.length, rec.casting.slots?.slice(0, 3), again && own.finishedOrigin(again).casting, rec.casting, changed.slice(0, 4), lent, cls.slotsSaid('1: 2\\nmany: 3').wrong, cls.slotsSaid('21: 2').wrong]);""", PAGE=LAMPLIGHTER)
        self.assertEqual(got[0], 20)
        self.assertEqual(got[1][0], [], "its page has no slot at level 1, where the Paladin has two")
        if got[2] is not None:
            self.assertEqual(got[2], got[3])
        self.assertEqual(got[4], [[2], [2], [4, 2], [4, 2]])
        self.assertNotIn("slots", got[5])
        self.assertEqual(got[6:], ["many: 3", "21: 2"])

    def test_a_slot_table_that_stands_apart(self):
        page = "# Kettler\n\n**Hit Die:** d8 per Kettler level\n\n**Saving Throws:** Constitution and Wisdom\n\n## Kettler Spell Slots\n\n| Level | 1st | 2nd |\n|---|---|---|\n| 1 | 2 | - |\n| 2 | 3 | - |\n| 4 | 3 | 1 |\n\n## Level 1: First Boil\n\nYou can pour a cup."
        got = run("say(((o) => [own.finishedOrigin(o).casting.slots.slice(0, 5), o._warn])(bench(PAGE)));", PAGE=page)
        self.assertEqual(got[0], [[2], [3], [3], [3, 1], [3, 1]])
        self.assertIn("The page's are used", got[1][0])
        self.assertIn("The page says nothing for levels 3, 5", got[1][0])

    def test_a_slot_table_in_plain_text(self):
        got = run("say(((o) => own.finishedOrigin(o).casting)(own.readOrigin({ kind: 'class', name: 'Kettler', _row: ROW })));", ROW=trap_book.CLASSES[0])
        self.assertEqual(got["slots"][:4], [[2], [3], [3, 1], [3, 1]])
        none = {"title": "Kettler", "text": "Kettler\nHit Die: d8 per Kettler level\nLevel 1: First Boil\nAt level 1st you pour 2 cups, and at level 2 you pour 3."}
        self.assertNotIn("slots", run("say(((o) => own.finishedOrigin(o).casting)(own.readOrigin({ kind: 'class', name: 'Kettler', _row: ROW })));", ROW=none))

    def test_the_table_of_a_subclass_is_not_the_class_s(self):
        page = ("# Kettler\n\n**Hit Die:** d10 per Kettler level\n\n**Saving Throws:** Strength and Constitution\n\n## Level 1: First Boil\n\nYou can pour a cup.\n\n"
                "## Kettle Knight\n\n| Kettler Level | 1st | 2nd |\n|---|---|---|\n| 3 | 2 | - |\n| 4 | 3 | - |\n| 7 | 4 | 2 |\n")
        for text in (page, page.replace("## Level 1: First Boil", "## First Boil")):
            self.assertEqual(run("say(own.finishedOrigin(bench(PAGE)).casting);", PAGE=text), {"castsAs": None, "ability": None, "points": None})

    def test_nothing_is_asked_for_before_the_first_slot(self):
        got = play("const s = put(own.finishedOrigin(bench(PAGE))); say([1, 2].map((level) => [r.spellBudget(s.classes.find((c) => c.id === 'lamplighter'), level).prepared, r.spellReach(hero([{ class: 'lamplighter', level }]), s.classes, spellOf('bless'))]));", PAGE=LAMPLIGHTER)
        self.assertEqual(got[0], [0, 0])
        self.assertGreater(got[1][0], 0)
        self.assertEqual(got[1][1], 1)

    def test_one_that_borrows_from_nobody_stays_so(self):
        mine = brewer()
        got = run("const o = own.openOrigin(C); const c = own.finishedOrigin(o); say([c.casting, c.spellList.map((s) => s.name), cls.classWarns(o)]);", C=mine)
        self.assertEqual([got[0], got[1]], [mine["casting"], ["Bless", "Fly"]])
        self.assertIn("borrows nothing", " ".join(got[2]))
        self.assertNotIn("nothing says how many", " ".join(got[2]))
        got = run("const s = await import(app + 'core/rules2024.js'); const at = (c) => s.spellBudget(own.finishedOrigin(own.openOrigin(c)), 5); const bare = { ...C, progression: [] }; say([at(C), at(bare), cls.classWarns(own.openOrigin(bare)).some((w) => /nothing says how many/.test(w))]);", C=mine)
        self.assertEqual(got, [{"cantrips": 2, "prepared": 4}, None, True])

    def test_a_pool_that_a_subclass_makes_bigger_pays_for_more(self):
        more = {"id": "deep-cup", "kind": "subclass", "name": "Deep Cup", "class": "sipper", "features": [{"id": "d", "level": 3, "name": "Deep", "text": "It is deep.", "effects": [{"type": "resource", "name": "Sips", "max": 9, "replaces": True, "recharge": "long"}]}]}
        base = sipper()
        base["casting"]["points"] |= {"cost": "level", "most": None}
        base["features"][0]["effects"][0]["max"] = 2
        got = play("const s = put(C, B); const h = hero([{ class: 'sipper', subclass: 'deep-cup', level: 9 }], { spells: { known: [], prepared: ['fly'] } }); const d = derive(h, s); say([d.resources.find((x) => x.name === 'Sips').max, cast.pointsLack(d, spellOf('fly')), r.spellReach(h, s.classes, spellOf('fly'), s.homebrew) >= 3]);", C=base, B=more)
        self.assertEqual(got, [9, None, True])

    def test_the_server_lets_them_cast_as_high_as_their_table(self):
        mine = brewer(casting={"castsAs": "wizard", "slots": [[2, 1, 1, 1]] * 20})
        giver = {"classes": [{"class": "brewer", "level": 3}]}
        self.assertEqual(giving.cast_as_high_as(giver, lambda i: mine if i == "brewer" else None), (4, 4))
        self.assertEqual(giving.cast_as_high_as(giver, lambda i: None), (2, 2))
        for bad in (None, "x", [1], [["a", True, -2]] * 20, {"2": 1}):
            self.assertEqual(giving.cast_as_high_as(giver, lambda i, b=bad: {"kind": "class", "casting": {"slots": b}}), (2, 2))


class PointsForAPickedSpell(unittest.TestCase):
    def test_a_spell_they_picked_is_paid_with_points(self):
        got = play("""const s = put(SIPPER); const h = hero([{ class: 'sipper', level: 3 }], { spells: { known: [], prepared: ['bless'] } });
            const d = derive(h, s); const bless = spellOf('bless');
            const pay = cast.payFor(h, d, bless, waysOf(d, bless)[0].how);
            say([cast.pointChoices(d, bless), waysOf(d, bless).map((w) => w.words), pay.patch.resourceState, acts.castingFor(d, bless).ability, cast.pointsOf(d, spellOf('fly')),
              r.spellReach(h, s.classes, spellOf('fly')), r.spellReach({ ...h, classes: [{ class: 'sipper', level: 9 }] }, s.classes, spellOf('fly')), d.spellcasting.slots]);""", SIPPER=sipper())
        self.assertEqual(got, [[{"level": 1, "n": 2}, {"level": 2, "n": 3}], ["Level 1, 2 points", "Level 2, 3 points"], {"Sips": 4}, "int", None, 2, 3, []])

    def test_no_spell_is_offered_that_no_points_can_pay(self):
        got = play("""const reach = (points, more = {}, level = 1) => { const s = put({ ...SIPPER, ...more, casting: { ...SIPPER.casting, points: { ...SIPPER.casting.points, ...points } } }); return r.spellReach(hero([{ class: 'sipper', level }]), s.classes, spellOf('fly')); };
            say([reach({ most: 'late', cost: 'level' }, { columns: [{ key: 'late', name: 'Late', kind: 'number', steps: [[2, 3]] }] }), reach({ most: null }), reach({ most: null, cost: 'level' }), reach({ most: 2, cost: 'level' })]);""", SIPPER=sipper())
        self.assertEqual(got, [0, 3, 9, 2], "none yet, by the price list, no limit that the class knows of, by the limit")

    def test_a_hero_with_both_pays_as_the_class_it_is_cast_with(self):
        got = play("""const s = put(SIPPER); const at = (wis, more = {}) => { const h = hero([{ class: 'cleric', level: 5 }, { class: 'sipper', level: 3 }], { spells: { known: [], prepared: ['bless'] }, ...more });
              h.abilities.wis = wis; const d = derive(h, s); const bless = spellOf('bless'); return [acts.castingFor(d, bless).name, cast.paidFirst(d, bless), waysOf(d, bless)[0].words]; };
            say([at(20), at(8), at(8, { resourceState: { Sips: 0 } }), at(20, { slotState: { 1: 4, 2: 3, 3: 2 } })]);""", SIPPER=sipper())
        self.assertEqual(got, [["Cleric", "slot", "Level 1"], ["Sipper", "points", "Level 1, 2 points"], ["Sipper", "slot", "Level 1"], ["Cleric", "points", "Level 1, 2 points"]])

    def test_one_that_is_anybodys_or_names_the_class(self):
        got = play("""const s = put(SIPPER); const of = (classes, more = []) => { const spell = { id: 'mash', name: 'Mash', level: 1, custom: true, classes };
              const d = derive(hero([{ class: 'sipper', level: 3 }, ...more], { spells: { known: [], prepared: ['mash'] } }), s); return waysOf(d, spell).map((w) => w.words); };
            say([of([]), of(['Sipper']), of(['Wizard'], [{ class: 'wizard', level: 1 }])]);""", SIPPER=sipper())
        self.assertEqual(got, [["Level 1, 2 points"], ["Level 1, 2 points"], ["Level 1"]])


if __name__ == "__main__":
    unittest.main()
