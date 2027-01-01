"""A whole class of the table's own: read, put right, saved, played from level 1 to 20, its pools spent and back.

docs/DESIGN-NOT-YETS.md, BREW-H2. The three classes are made up (own_class_pages.py):
one that pays for spells with points, one with a die that grows and no magic, one
that casts as a Paladin with an ability of its own.
"""
from __future__ import annotations

import functools
import json
import os
import unittest

import tests.test_words as words
from tests.doors import hero_page, hub, spell_card
from tests.own_class_pages import LAMPLIGHTER, STOKER, TINKER, level_table
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_own_origins import RULES, AtTheServer as Seats, Origins

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SHOTS = os.environ.get("TOON_SHOTS")       # a folder, to look at the screens

# The reader and the review's record with no page: nothing of them draws until it is asked to.
READER = """
globalThis.document = { addEventListener() {}, querySelectorAll: () => [], querySelector: () => null };
""" + RULES + """
const store = await import(app + 'core/store.js');
compendium.spells = await read('compendium/spells.json');
store.setState({ compendium, homebrew: [], characters: [] });
const { fromMarkdown } = await import(app + 'homebrew/blocks.js');
const { understand } = await import(app + 'homebrew/reader.js');
const { fromJson } = await import(app + 'homebrew/read-json.js');
const own = await import(app + 'homebrew/origin.js');
const cls = await import(app + 'homebrew/class.js');
const bench = (page, file = 'page.md') => own.readOrigin(understand(fromMarkdown(page), { filename: file }).find((r) => r.kind === 'class'));
"""


def run(script, **names):
    return ask(READER + "".join(f"const {k} = {json.dumps(v)};\n" for k, v in names.items()) + script)


@functools.cache
def _records() -> dict:
    return run("say(Object.fromEntries(Object.entries(PAGES).map(([k, p]) => [k, own.finishedOrigin(bench(p))])));",
               PAGES={"tinker": TINKER, "stoker": STOKER, "lamplighter": LAMPLIGHTER})


def record(name: str) -> dict:
    return json.loads(json.dumps(_records()[name]))


def shielded() -> dict:
    """The Tinker with the spells its features give it."""
    rec = record("tinker")
    next(f for f in rec["features"] if f["name"] == "Bright Work")["effects"] = [{"type": "always_prepared_spells", "byLevel": {"1": ["Shield"], "5": ["Fly"]}}]
    return rec


BRASS = {"id": "brass-hand", "kind": "subclass", "name": "Brass Hand", "class": "tinker", "ruleset": "2024", "casting": {"ability": "cha", "points": None},
         "features": [{"id": "brass-grip", "name": "Brass Grip", "level": 3, "text": "Your grip is brass.", "effects": [{"type": "damage_rider", "dice": "coil_die", "trigger": "on_hit"}]}]}
KIM = {**hero("kim", "Kim Ironhand"), "abilities": {"str": 10, "dex": 14, "con": 14, "int": 16, "wis": 10, "cha": 12},
       "inventory": [{"id": "pouch", "name": "Component Pouch", "qty": 1}]}


def kim(level, cls="tinker", subclass=None, **more):
    return {**KIM, "classes": [{"class": cls, "subclass": subclass, "level": level}], **more}


@unittest.skipUnless(NODE, "node is not installed")
class FromThePage(unittest.TestCase):
    """What the reader finds, and what the saver writes."""

    def test_the_facts_of_the_three(self):
        got = {k: record(k) for k in ("tinker", "stoker", "lamplighter")}
        self.assertEqual([(r["id"], r["hitDie"], r["savingThrows"], r["subclassLevel"], r["kind"], r["custom"], r["sourceFile"]) for r in got.values()],
                         [("tinker", 6, ["con", "int"], 3, "class", True, "page.md"), ("stoker", 12, ["str", "con"], 3, "class", True, "page.md"),
                          ("lamplighter", 8, ["dex", "int"], 3, "class", True, "page.md")])
        self.assertEqual(got["tinker"]["skillChoices"], "Choose 2: Arcana, History, Investigation, or Sleight of Hand")
        self.assertEqual((got["stoker"]["skillChoices"], got["stoker"]["armorTraining"], got["stoker"]["toolProficiencies"]),
                         ("Choose 2: Athletics, Intimidation, or Survival", "Light and Medium armor and Shields", "Smith's Tools"))
        self.assertEqual([f["name"] for f in got["tinker"]["features"]], ["Coils", "Bright Work", "Knacks", "Warm Hands", "Great Engine"])
        self.assertNotIn('"_', json.dumps(got))

    def test_the_columns_and_what_they_are_for(self):
        t = record("tinker")
        self.assertEqual([(c["key"], c["kind"], c["steps"]) for c in t["columns"]],
                         [("coil_limit", "number", [[1, 1], [3, 2], [5, 3], [9, 5]]), ("coil_die", "die", [[1, "1d4"], [5, "1d6"], [11, "1d8"]]),
                          ("knacks_known", "number", [[2, 2], [5, 3], [9, 4]])])
        self.assertEqual(t["features"][0]["effects"], [{"type": "resource", "own": True, "name": "Coils", "max": "classlevel", "recharge": "short", "most": "coil_limit", "die": "coil_die"}])
        self.assertEqual(t["casting"], {"castsAs": None, "ability": "int", "points": {"pool": "Coils", "cost": "level", "most": "coil_limit"}})
        self.assertEqual(record("stoker")["features"][0]["effects"], [{"type": "resource", "own": True, "name": "Embers", "max": "embers", "recharge": "long", "die": "ember_die"}])
        self.assertEqual(record("stoker")["casting"], {"castsAs": None, "ability": None, "points": None})

    def test_the_list_to_choose_from(self):
        t = record("tinker")
        self.assertEqual([(e["name"], e["cost"], e["level"], e["repeatable"]) for e in t["options"]["knacks"]],
                         [("Oiled Gears", "", 1, False), ("Hiss", "2 coils", 5, False), ("Second Glance", "", 1, True), ("Soft Landing", "", 1, False)])
        self.assertEqual(t["features"][2]["effects"], [{"type": "choice", "key": "own:tinker:knacks", "name": "Knack", "from": "class options", "class": "tinker",
                                                        "list": "knacks", "count": [[2, 2], [5, 3], [9, 4]], "swap": True}])

    def test_the_one_that_casts_as_a_paladin(self):
        rec = record("lamplighter")
        slots = rec["casting"].pop("slots")
        self.assertEqual(rec["casting"], {"castsAs": "paladin", "ability": "int", "points": None})
        self.assertEqual([len(slots), slots[0]], [20, []], "its own table, which has nothing at level 1")
        self.assertGreater(len(rec["spellList"]), 20)
        got = run("""const o = bench(PAGE); say(cls.classWarns(o));""", PAGE=LAMPLIGHTER)
        self.assertEqual(got, ["Spell slots: at level 1 the page has none, and the Paladin has 2 of level 1. The page's are used. Look at them under \"Magic\".",
                               "It has spell slots of its own. How many spells it prepares is the Paladin's where its table does not say it. Its spell list is the Paladin's, and it casts with Intelligence. "
                               "Beside another class with slots it counts as a Paladin, and never has fewer than its own table gives."])

    def test_opened_again_it_is_the_same_and_an_export_comes_back(self):
        for name in ("tinker", "stoker", "lamplighter"):
            got = run("""const again = own.finishedOrigin(own.openOrigin(R)); const { results } = fromJson(JSON.stringify(R), {});
              const back = own.finishedOrigin(own.readOrigin(results[0])); say([again, back, own.originTouched(own.openOrigin(R)), results[0].kind]);""", R=record(name))
            with self.subTest(name):
                self.assertEqual(got[0], record(name))
                self.assertEqual(got[1], record(name))
                self.assertEqual(got[2:], [False, "class"])

    def test_a_file_from_elsewhere_is_made_sound(self):
        bad = {"kind": "class", "name": "Fogger", "hitDie": 7, "savingThrows": ["int", "luck"], "columns": [{"key": "level", "name": "Fog", "kind": "number", "steps": [[1, 2], "x"]}],
               "casting": {"castsAs": "warlock"}, "features": [{"level": 1, "name": "Mist", "text": "Wet.", "effects": [{"type": "resource"}, {"type": "resistance", "types": ["cold"]}, {"type": "choice"}]}, None],
               "options": {"wisps": [{"name": "Small"}, 4]}}
        got = run("""const o = own.readOrigin(fromJson(JSON.stringify(R), {}).results[0]); say([own.finishedOrigin(o), cls.classWarns(o), own.originLacks(o, { classes: compendium.classes }, [], []).say]);""", R=bad)
        rec, warns, lack = got
        self.assertEqual((rec["hitDie"], rec["savingThrows"], rec["casting"]["castsAs"], rec["features"][0]["effects"]), (None, ["int"], None, [{"type": "resistance", "types": ["cold"]}]))
        self.assertEqual(rec["columns"][0]["steps"], [[1, 2]])
        self.assertNotEqual(rec["columns"][0]["key"], "level")
        self.assertIn('Pact Magic, the Warlock\'s way, cannot be borrowed. It is set to "It does not cast".', warns)
        self.assertEqual(lack, "Choose the hit die.")

    def test_a_page_that_a_book_was_copied_into(self):
        """Facts in one paragraph, a pool from level 2, entries with no heading over them, and features of a subclass in between."""
        page = STOKER.split("## Class Features")[0] + """## Class Features

Hit Points Hit Dice: 1d8 per Stoker level Hit Points at 1st Level: 8

Proficiencies Armor: Light armor Weapons: Simple weapons Tools: Smith's Tools

Saving Throws: Strength, Wisdom Skills: Choose two from Athletics, Nature

""" + level_table({1: "Warm Up", 2: "Cinder Dice", 3: "Ash Path", 5: "Great Flame (6th level)", 7: "Ash Path feature"},
                          [("Cinder Dice", [(n, n) for n in range(2, 21)]), ("Cinder Die", [(2, "d4"), (9, "d6")]), ("Glows", [(2, 1), (8, 2)])]) + """

## Warm Up

At 1st level, you are never cold.

## Cinder Dice

Starting at 2nd level, you can spend a Cinder Die on a blow. You regain all Cinder Dice when you finish a short or long rest.

## Great Flames

At 5th level, your flame is great.

## Soot Cloak

At 3rd level, soot covers you.

## Glow of Glass

You shine.

## Glow of Rain

You shine in the rain.

## Glow of Tin

Prerequisite: 5th level Stoker You shine like tin.
"""
        got = run("""const o = bench(PAGE); const r = own.finishedOrigin(o); say([r, o._left.map((f) => f.name), cls.classWarns(o)]);""", PAGE=page)
        rec, left, warns = got
        self.assertEqual((rec["hitDie"], rec["savingThrows"], rec["skillChoices"], rec["armorTraining"], rec["weaponProficiencies"], rec["toolProficiencies"]),
                         (8, ["str", "wis"], "Choose 2: Athletics or Nature", "Light armor", "Simple weapons", "Smith's Tools"))
        self.assertEqual([(f["level"], f["name"]) for f in rec["features"]][:3], [(1, "Warm Up"), (2, "Cinder Dice"), (5, "Great Flames")])
        self.assertEqual(rec["features"][1]["effects"], [{"type": "resource", "own": True, "name": "Cinder Dice", "max": "cinder_dice", "recharge": "short", "die": "cinder_die"}])
        self.assertEqual([(e["name"], e["level"], e["text"]) for e in rec["options"]["glows"]],
                         [("Glow of Glass", 1, "You shine."), ("Glow of Rain", 1, "You shine in the rain."), ("Glow of Tin", 5, "You shine like tin.")])
        self.assertEqual(left, ["Soot Cloak"])
        self.assertIn("The table names what was not found on the page: Ash Path at level 3.", warns)

    def test_what_stops_a_save(self):
        got = run("""const lack = (change) => { const o = bench(PAGE); change(o); return own.originLacks(o, { classes: compendium.classes }, [], [])?.say || null; };
          say([lack(() => {}), lack((o) => { o.hitDie = null; }), lack((o) => { o.savingThrows = ['int']; }), lack((o) => { o.name = 'Fighter'; }),
            lack((o) => { o.columns[1].name = 'Coil Limit'; o.columns[1].key = null; o.columns[0].key = null; }), lack((o) => { o.cast.pool = ''; }), lack((o) => { o.cast.ability = ''; }),
            lack((o) => { o.pools[0].max = 'pb + zeal'; }), lack((o) => { o.spells = 'Fly'; }), lack((o) => { o.lists[0].name = ''; })]);""", PAGE=TINKER)
        self.assertEqual(got, [None, "Choose the hit die.", "Choose two saving throws.", "The rules have a Fighter already. Give yours another name.",
                               "Two columns have the same short name. Call one of them something else.", "The pool that pays for spells is not in the list of what it can spend.",
                               "Choose the ability it casts with.", 'Coils: "zeal" is not a word it knows. Use level, pb, coil_limit, knacks_known, or str, dex, con, int, wis, cha.',
                               'In the spell list, "Fly" does not begin with a level, such as 3: Fly.', "One list has no name yet."])

    def test_a_subclass_page_does_not_bring_the_pool_again(self):
        """The mapper made a new pool for every cost it did not know."""
        page = "# Brass Hand\n\n*Tinker subclass*\n\n### Level 3: Brass Grip\n\nYou can expend 1 Coil to hold on to anything. You hold it until you let go.\n"
        script = """store.setState({ homebrew: H });
          const [r] = understand(fromMarkdown(PAGE), { filename: 'b.md' }); const { suggestAll } = await import(app + 'homebrew/mapping.js');
          const b = suggestAll(r.brew); say([b.class, b.features.map((f) => f.level), b.features.flatMap((f) => f.suggestions).filter((s) => s.effect.type === 'resource').map((s) => s.effect.name)]);"""
        self.assertEqual(run(script, PAGE=page, H=[record("tinker")]), ["tinker", [3], []])


@unittest.skipUnless(NODE, "node is not installed")
class OnTheSheet(unittest.TestCase):
    """What derive() and the acts make of the records the page gave."""

    def test_the_tinker_at_every_level(self):
        got = run("""say(Array.from({ length: 20 }, (_, i) => { const d = sheet({ ...K, classes: [{ class: 'tinker', level: i + 1 }] }, C);
          const p = d.resources.find((r) => r.name === 'Coils'); return [d.hp.max, p.max, p.most, p.die, p.recharge, d.choices.filter((c) => c.key.startsWith('own:tinker:knacks')).length]; }));""",
                  K=KIM, C=record("tinker"))
        most = lambda n: 5 if n >= 9 else 3 if n >= 5 else 2 if n >= 3 else 1
        self.assertEqual(got, [[8 + 6 * (n - 1), n, most(n), "1d8" if n >= 11 else "1d6" if n >= 5 else "1d4", "short", 4 if n >= 9 else 3 if n >= 5 else 2 if n >= 2 else 0]
                               for n in range(1, 21)])

    def test_the_stokers_die_and_no_magic(self):
        got = run("""const at = (level) => sheet({ ...K, classes: [{ class: 'stoker', level }] }, C);
          say([1, 5, 11, 17].map((l) => { const p = at(l).resources[0]; return [p.max, p.die, p.recharge]; }).concat([at(5).spellcasting, at(5).choices.filter((c) => c.key.startsWith('feat:stoker')).length, at(5).resistances.length]));""",
                  K=KIM, C=record("stoker"))
        self.assertEqual(got, [[2, "1d6", "long"], [2, "1d8", "long"], [3, "1d10", "long"], [4, "1d12", "long"], None, 1, 1])

    def test_slots_of_a_paladin_and_the_ability_of_its_own(self):
        got = run("""const at = (...classes) => sheet({ ...K, classes }, C).spellcasting;
          const pal = (level) => sheet({ ...K, classes: [{ class: 'paladin', level }] }).spellcasting.slots;
          say([Array.from({ length: 20 }, (_, i) => JSON.stringify(sheet({ ...K, classes: [{ class: 'lamplighter', level: i + 1 }] }, { ...C, casting: { ...C.casting, slots: undefined } }).spellcasting.slots) === JSON.stringify(pal(i + 1))).every(Boolean),
            [1, 2, 5, 20].every((level) => JSON.stringify(at({ class: 'lamplighter', level }).slots) === JSON.stringify(C.casting.slots[level - 1])),
            at({ class: 'lamplighter', level: 5 }).ability, at({ class: 'lamplighter', level: 5 }).saveDc, at({ class: 'lamplighter', level: 4 }, { class: 'wizard', level: 3 }).slots]);""",
                  K=KIM, C=record("lamplighter"))
        self.assertEqual(got, [True, True, "int", 14, [4, 3, 2]])

    def test_a_subclass_of_ones_own(self):
        got = run("""const at = (level, sub) => sheet({ ...K, classes: [{ class: 'tinker', level, subclass: sub }] }, C, B);
          const has = (d) => d.features.some((f) => f.name === 'Brass Grip'); const dc = (d) => d.saveDcs.find((x) => x.class === 'tinker');
          const { extrasFor } = await import(app + 'core/heroacts.js');
          say([has(at(2, 'brass-hand')), has(at(3, 'brass-hand')), dc(at(3, 'brass-hand')).ability, dc(at(3, null)).ability, extrasFor(at(5, 'brass-hand')).map((x) => x.dice)]);""",
                  K=KIM, C=shielded(), B=BRASS)
        self.assertEqual(got, [False, True, "cha", "int", ["1d6"]])

    def test_a_spell_is_paid_with_points(self):
        got = run("""const pay = await import(app + 'core/spellcast.js');
          const d = (level, spent = 0) => sheet({ ...K, classes: [{ class: 'tinker', level }], resourceState: spent ? { Coils: level - spent } : {} }, C);
          const [shield, fly] = ['Shield', 'Fly'].map((n) => compendium.spells.find((s) => s.name === n));
          const words = (x, s, l) => pay.pointsLack(x, s, l)?.say ?? pay.pointsLack(x, s, l) ?? null;
          say([words(d(5), fly, 3), words(d(5, 3), fly, 3), words(d(5), fly, 4), words(d(1), shield, 1), pay.pointChoices(d(5), shield).length, pay.pointChoices(d(9), fly).length]);""", K=KIM, C=shielded())
        self.assertEqual(got, [None, "Not enough Coils: it costs 3 and you have 2", "At your level a spell may take 3 at most, and it costs 4", None, 1, 3])

    def test_undo_gives_back_just_what_was_paid(self):
        got = run("""const { castNow, tookBy } = await import(app + 'core/casting.js'); const { giveBack } = await import(app + 'core/owed.js');
          const h = { ...K, classes: [{ class: 'tinker', level: 9 }], resourceState: { Coils: 6 } }; const d = sheet(h, C); const how = { pool: 'Coils', level: 4 };
          const done = castNow(h, d, compendium.spells.find((s) => s.name === 'Fly'), how); const took = tookBy(h, done, how, d);
          const back = giveBack({ ...done.hero, toGive: [{ act: 'a', took, name: 'Fly' }] }, 'a');
          const poor = castNow({ ...h, resourceState: { Coils: 1 } }, sheet({ ...h, resourceState: { Coils: 1 } }, C), compendium.spells.find((s) => s.name === 'Fly'), { pool: 'Coils', level: 3 });
          say([done.ok, done.n, done.hero.resourceState.Coils, took.n, back.hero.resourceState.Coils, poor.ok, poor.say]);""", K=KIM, C=shielded())
        self.assertEqual(got, [True, 4, 2, 4, 6, False, "Not enough Coils: it costs 3 and you have 1"])

    def test_a_high_spell_once_a_long_rest_and_a_fighting_style(self):
        got = run("""const o = bench(PAGE); o.great[6] = '11'; o.style = '2'; o.spells = 'Cantrips: Light\\n6: Disintegrate, Sunbeam'; const C = own.finishedOrigin(o);
          const at = (level, choices = {}) => sheet({ ...K, choices, classes: [{ class: 'tinker', level }] }, C);
          const slot = (d, key) => d.choices.find((c) => c.key.startsWith(key)); const d = at(11, { 'own:tinker:great-6': 'disintegrate', 'fighting-style-tinker': 'defense' });
          const again = own.finishedOrigin(own.openOrigin(C));
          say([slot(at(10), 'own:tinker:great-6') || null, slot(d, 'own:tinker:great-6').options.map((x) => x.label), d.resources.find((r) => r.name === 'Great spell 6')?.max,
            d.grantedSpells.filter((s) => s.pool).map((s) => [s.name, s.pool]), slot(at(1), 'fighting-style') || null, slot(d, 'fighting-style-tinker').value, JSON.stringify(again) === JSON.stringify(C)]);""", K=KIM, PAGE=TINKER)
        self.assertEqual(got, [None, ["Disintegrate (level 6)", "Sunbeam (level 6)"], 1, [["Disintegrate", "Great spell 6"]], None, "defense", True])

    def test_the_rests(self):
        got = run("""const eng = await import(app + 'core/engine.js');
          const back = (rest, id, C, left) => { const h = { ...K, classes: [{ class: id, level: 5 }], resourceState: left }; return eng[rest](h, sheet({ ...h, hp: { current: 9 } }, C)).patch.resourceState || {}; };
          say([back('shortRest', 'tinker', T, { Coils: 0 }), back('shortRest', 'stoker', S, { Embers: 0 }), back('longRest', 'stoker', S, { Embers: 0 })]);""",
                  K=KIM, T=record("tinker"), S=record("stoker"))
        self.assertEqual((got[0].get("Coils", 5), got[1]["Embers"], got[2].get("Embers", 2)), (5, 0, 2))

    def test_level_up_says_what_changes_and_asks_for_the_subclass(self):
        got = run("""const up = await import(app + 'core/levelup.js');
          const h = (level, more = {}) => ({ ...K, ...more, classes: [{ class: 'tinker', level }] }); const s = sources({ compendium, homebrew: [C, B] });
          const c = up.levelChanges(derive(h(4), s), derive(h(5), s)); say([JSON.stringify(c), JSON.stringify(up.openQuestions(h(3), derive(h(3), s), { ...s, homebrew: [B] })), JSON.stringify(up.openQuestions(h(2), derive(h(2), s), { ...s, homebrew: [B] }))]);""",
                  K=KIM, C=record("tinker"), B=BRASS)
        self.assertRegex(got[0], r"Coil Die.*d4.*d6")
        self.assertIn("Knack", got[0])
        self.assertRegex(got[1], r"(?i)subclass")
        self.assertNotRegex(got[2], r"(?i)subclass")

    def test_a_broken_class_or_none_never_throws(self):
        got = run("""const h = { ...K, classes: [{ class: 'tinker', level: 9, subclass: 'brass-hand' }] };
          const bad = [{ ...C, columns: null }, { ...C, columns: [{ key: 'coil_die', name: 'x', kind: 'die' }], options: null }, { ...C, features: 'no' }, { ...C, casting: { castsAs: 'warlock', points: 4 } }, { ...C, hitDie: 'big', savingThrows: null, progression: null }];
          say([...bad.map((b) => sheet(h, b, B).hp.max > 0), sheet(h).hp.max > 0, notHere(h, compendium, [B]).map((g) => g.id)]);""", K=KIM, C=record("tinker"), B=BRASS)
        self.assertEqual(got, [True] * 6 + [["tinker"]])


    def test_a_class_with_a_broken_part_still_gives_a_sheet(self):
        """Every field of the record, down to a rule of a feature, with something else in it than was meant."""
        got = run("""const junk = [7, [7], ['x'], [null], [[1]], {}, true, null, 'x', [[1, 2], 7]];
          const paths = (x, at = []) => (x && typeof x === 'object' ? Object.entries(x).flatMap(([k, v]) => [[...at, k], ...paths(v, [...at, k])]) : []);
          const put = (x, [k, ...rest], v) => { const y = Array.isArray(x) ? [...x] : { ...x }; y[k] = rest.length ? put(x[k], rest, v) : v; return y; };
          const bad = []; let n = 0;
          for (const level of [9, 20]) {
            const h = { ...K, classes: [{ class: 'tinker', level }], choices: { 'own:tinker:knacks': 'hum' }, spells: { prepared: ['Fire Bolt'], known: [] } };
            for (const p of paths(C)) for (const [i, j] of junk.entries()) {
              n += 1;
              try { sheet(h, put(C, p, j)); } catch (e) { if (bad.length < 12) bad.push(`${p.join('.')} = #${i} at ${level}: ${String(e.stack).split('\\n').slice(0, 2).join(' | ')}`); }
            }
          }
          say([n > 2000, bad]);""", K=KIM, C=record("tinker"))
        self.assertFalse(got[1], "\n".join(got[1]))
        self.assertTrue(got[0])


    def test_lists_that_are_null_are_as_good_as_none(self):
        got = run("""const s = sources({ compendium, homebrew: [C] }); const h = { ...K, classes: [{ class: 'tinker', level: 5 }] };
          const { castingOf } = await import(app + 'core/rules2024.js');
          say([derive(h, { ...s, homebrew: null }).hp.max > 0, derive({ ...K, classes: [{ class: 'fighter', level: 5 }] }, { ...s, classes: null }).hp.max > 0,
            castingOf(h.classes[0], null, null).as]);""", K=KIM, C=record("tinker"))
        self.assertEqual(got, [True, True, "tinker"])

    def test_no_skill_ticked_is_any_skill(self):
        got = run("""const o = bench(PAGE); o.skills = { n: 2, from: [] }; const none = own.finishedOrigin(o).skillChoices;
          o.skills = { n: 2, from: ['Arcana'] }; say([none, own.finishedOrigin(o).skillChoices]);""", PAGE=TINKER)
        self.assertEqual(got, ["Choose any 2 skills", "Choose 2: Arcana"])


    def test_a_spell_that_is_kept_back_is_said(self):
        got = run("""const o = bench(PAGE); o.spells = '1: Tin Lance, Shield, Old Lance, Zap\\n3: Fly';
          const made = [{ id: 'a', name: 'Tin Lance', level: 1 }, { id: 'called-b', name: 'Old Lance', sameAs: 'Tin Lance' }, { id: 'f', name: 'Fly', dmOnly: true }];
          const about = (rows) => cls.classWarns(o, rows).filter((w) => /spells:|see/.test(w));
          const out = [about(made), about(made.map((r) => (r.id === 'f' ? r : { ...r, dmOnly: true })))];
          o.spells = ''; o.features[1].suggestions.push({ accepted: true, effect: { type: 'always_prepared_spells', byLevel: { 5: ['Tin Lance'] } } });
          say([...out, about([{ ...made[0], dmOnly: true }])]);""", PAGE=TINKER)
        odd = "Not in the app's spells: Zap. They work once they are among your own spells."
        self.assertEqual(got, [[odd], [odd, "The players do not see Tin Lance and Old Lance yet, so what they are sent of this class does not name them. Show the spells to the players when it is time."],
                               ["The players do not see Tin Lance yet, so what they are sent of this class does not name it. Show the spell to the players when it is time."]])


class InTheReview(Origins):
    def tinker(self, page):
        self.drop(page, ("tinker.md", TINKER))
        self.shows(page, "Tinker is a whole class. Look it over before it is saved.", ".hb-report")
        self.press(page, "Open the review")
        return self.origin(page, "Tinker")

    def fold(self, box, words):
        one = box.locator("details.hb-feature", has=box.page.locator(f"summary strong:text-is('{words}')")).last
        if not one.evaluate("(n) => n.open"):
            one.locator("> summary").click()
        return one

    def test_from_the_page_through_the_review_to_build(self):
        page = self.bench()
        box = self.tinker(page)
        self.assertEqual([box.get_by_label(n, exact=True).first.input_value() for n in ("Name", "Hit die", "Its subclass is chosen at level", "How it casts", "It casts with")],
                         ["Tinker", "6", "3", "points", "int"])
        self.assertEqual(box.locator(".hb-part h4").all_text_contents(), ["Features", "Numbers by level", "What it can spend", "Lists to choose from", "Magic"])
        self.assertIn("Used for the most Coils at once", self.fold(box, "Coil Limit").inner_text())
        limit = self.fold(box, "Coil Limit").get_by_label("Coil Limit, level 17", exact=True)
        limit.fill("6")
        limit.blur()
        self.shows(page, "6 from level 17, 5 from level 18", ".hb-origin")
        for level in (18, 19, 20):
            self.fold(box, "Coil Limit").get_by_label(f"Coil Limit, level {level}", exact=True).fill("6")
        work = self.fold(box, "Bright Work")
        work.locator("button:text-is('Add a rule')").click()
        page.locator(".rule-kinds button", has_text="Spells that are always prepared").first.click()
        form = page.locator(".rule-form")
        self.assertTrue(form.count())
        form.locator("button:text-is('Cancel')").click()
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Tinker is saved. Build has it under Class.")
        kept = self.disk("homebrew", "tinker")
        self.assertEqual(kept["columns"][0]["steps"], [[1, 1], [3, 2], [5, 3], [9, 5], [17, 6]])
        self.assertEqual({k: v for k, v in kept.items() if k not in ("updatedAt", "columns", "sourceFile", "version")},
                         {k: v for k, v in record("tinker").items() if k not in ("columns", "sourceFile")})
        self.assertIn("d6 \u00b7 5 features", page.locator(".hb-row").inner_text())
        self.assertEqual(page.crashed, [])

    def test_its_own_spell_slots_are_written_line_by_line(self):
        page = self.bench()
        self.drop(page, ("lamplighter.md", LAMPLIGHTER))
        self.press(page, "Open the review")
        box = self.origin(page, "Lamplighter")
        which = box.get_by_label("Its spell slots are", exact=True)
        self.assertEqual(which.input_value(), "own", "the page has a table of its own")
        lines = box.get_by_label("Its own spell slots", exact=False).last
        lines.fill("1: 2\nmany: 3")
        lines.blur()
        self.press(page, "Save", ".hb-origin")
        self.told(page, 'In its spell slots, "many: 3" is no level with its slots')
        lines = box.get_by_label("Its own spell slots", exact=False).last
        lines.fill("1: 2\n3: 4, 2")
        lines.blur()
        if SHOTS:
            for wide in (1366, 360):
                page.set_viewport_size({"width": wide, "height": 768})
                lines.scroll_into_view_if_needed()
                page.screenshot(path=f"{SHOTS}/slots-{wide}.png")
        page.set_viewport_size({"width": 360, "height": 740})
        self.assertLessEqual(page.evaluate("() => { const b = document.querySelector('.hb-origin'); return b.scrollWidth - b.clientWidth; }"), 1)
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Lamplighter is saved.")
        self.assertEqual(self.disk("homebrew", "lamplighter")["casting"]["slots"][:4], [[2], [2], [4, 2], [4, 2]])
        self.assertEqual(page.crashed, [])

    def test_the_review_knows_which_spells_are_kept_back(self):
        self.keep("custom-spells", {"id": "tin-lance", "name": "Tin Lance", "level": 1, "dmOnly": True, "custom": True})
        self.keep("homebrew", {**record("tinker"), "spellList": [{"name": "Tin Lance", "level": 1}]})
        page = self.bench()
        page.locator(".hb-row button:text-is('Edit')").click()
        self.shows(page, "The players do not see Tin Lance yet", ".hb-origin")
        self.assertNotIn("Not in the app's spells", page.locator(".hb-origin").inner_text())
        self.assertEqual(page.crashed, [])

    def test_what_the_table_does_not_name_is_kept_beside_it(self):
        page = self.bench()
        self.drop(page, ("tinker.md", TINKER.replace("## Knacks\n", "## Path of Brass\n\nYou love brass.\n\n### Level 3: Brass Skin\n\nYou have resistance to acid damage.\n\n## Knacks\n")))
        self.press(page, "Open the review")
        self.origin(page, "Tinker")
        page.locator(".hb-left summary", has_text="not taken in").click()
        page.click("button[aria-label='Take in Brass Skin']")
        self.assertEqual(page.locator("button[aria-label='Take in Brass Skin']").count(), 0)
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Tinker is saved.")
        self.assertIn(("Brass Skin", 3, [{"type": "resistance", "types": ["acid"]}]), [(f["name"], f["level"], f["effects"]) for f in self.disk("homebrew", "tinker")["features"]])
        self.assertEqual(page.crashed, [])

    def test_a_rule_may_name_the_die_of_the_class(self):
        page = self.bench()
        box = self.tinker(page)
        self.fold(box, "Great Engine").locator("button:text-is('Add a rule')").click()
        page.locator(".rule-kinds button", has_text="Extra damage").first.click()
        form = page.locator(".rule-form")
        dice = form.get_by_label("Dice", exact=False).first
        dice.fill("2 coil_die")
        dice.blur()
        form.locator(".btnrow button.act").first.click()
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Tinker is saved.")
        self.assertEqual(self.disk("homebrew", "tinker")["features"][-1]["effects"][0]["dice"], "2 coil_die")

    def test_what_is_missing_is_said_and_gets_the_cursor(self):
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A whole class")
        page.fill(".hb-origin .hb-name", "Fogger")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Choose the hit die.")
        box = page.locator(".hb-origin")
        self.until(page, "() => document.activeElement.dataset.keep?.endsWith(':hitDie')")
        box.get_by_label("Hit die").select_option("8")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Choose two saving throws.")
        box.get_by_label("Saving throw 1").select_option("wis")
        box.get_by_label("Saving throw 2").select_option("cha")
        self.press(page, "Add something to spend", ".hb-origin")
        self.until(page, "() => document.activeElement.dataset.keep?.endsWith(':name')")
        page.keyboard.type("Fog")
        box.get_by_label("How it casts").select_option("as")
        box.get_by_label("It casts as").select_option("cleric")
        self.shows(page, "It casts as a Cleric: its slots, its spell list and Wisdom are the Cleric's.", ".hb-origin")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Fogger is saved.")
        kept = self.disk("homebrew", "fogger")
        self.assertEqual((kept["hitDie"], kept["savingThrows"], kept["casting"]["castsAs"], [(f["name"], [e["name"] for e in f["effects"]]) for f in kept["features"]]),
                         (8, ["wis", "cha"], "cleric", [("Fog", ["Fog"])]))
        self.assertIn("Prepared Spells", kept["progression"][0])
        self.assertEqual(page.crashed, [])

    def test_a_subclass_for_it_with_an_ability_of_its_own(self):
        self.keep("homebrew", shielded())
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A subclass")
        box = page.locator(".hb-review")
        box.locator(".hb-name").fill("Brass Hand")
        box.locator(".hb-class").select_option(label="Tinker (homebrew)")
        box.get_by_label("It casts with").select_option("cha")
        self.assertEqual(box.locator("summary .lvl").first.text_content(), "L3")
        box.locator("[data-keep$=':name']").last.fill("Brass Grip")
        self.press(page, "Save to library", ".hb-review")
        path = self.sandbox.data / "homebrew" / "brass-hand.json"
        self.came(path.exists, True)
        self.came(lambda: self.disk("homebrew", "brass-hand").get("casting"), {"ability": "cha", "points": None})
        self.assertEqual(self.disk("homebrew", "brass-hand")["class"], "tinker")

    def test_export_remove_and_import(self):
        self.keep("homebrew", record("tinker"))
        self.keep("characters", kim(3))
        page = self.bench()
        with page.expect_download() as down:
            page.locator(".hb-row button:text-is('Export')").click()
        text = open(down.value.path(), encoding="utf-8").read()
        page.locator(".hb-row button:text-is('Remove')").click()
        self.shows(page, "Kim Ironhand", ".hb-leave")
        page.locator(".hb-leave button").first.click()
        self.came(lambda: (self.sandbox.data / "homebrew" / "tinker.json").exists(), False)
        self.drop(page, ("tinker.json", text))
        self.press(page, "Open the review")
        self.origin(page, "Tinker")
        self.press(page, "Save", ".hb-origin")
        self.told(page, "Tinker is saved.")
        drop = lambda r: {k: v for k, v in r.items() if k not in ("updatedAt", "sourceFile", "version")}
        self.assertEqual(drop(self.disk("homebrew", "tinker")), drop(record("tinker")))


class AtTheTable(Origins):
    CLASS = "select[aria-label='Class']"

    def test_chosen_in_build_with_its_subclass_and_its_knacks(self):
        self.keep("homebrew", shielded())
        self.keep("homebrew", BRASS)
        self.keep("characters", KIM)
        page = self.open("build")
        self.pick(page, self.CLASS, "Tinker (homebrew)")
        self.came(lambda: self.kim()["classes"][0]["class"], "tinker")
        self.pick(page, "select[aria-label='Subclass']", "Brass Hand (homebrew)")
        self.came(lambda: self.kim()["classes"][0]["subclass"], "brass-hand")
        page.wait_for_selector("[data-choice='own:tinker:knacks-1']")
        page.locator("details.gallery > summary").click()
        self.shows(page, "Coil Limit 2, Coil Die d4", ".gallery-cards")
        knack = page.locator("[data-choice='own:tinker:knacks-1'] select")
        self.assertNotIn("Hiss", " ".join(knack.locator("option:not([disabled])").all_text_contents()))
        knack.select_option(label="Oiled Gears")
        self.came(lambda: (self.kim().get("choices") or {}).get("own:tinker:knacks-1"), "oiled-gears")
        self.assertEqual(page.crashed, [])

    def test_the_sheet_shows_the_numbers_and_spends_by_the_handful(self):
        self.keep("homebrew", shielded())
        self.keep("characters", kim(5))
        page = self.open("sheet")
        page.click("[data-keep='hero:who']")
        self.shows(page, "Coil Limit 3", ".action-sheet")
        self.shows(page, "Coil Die d6", ".action-sheet")
        page.click(".sheet-x")
        hero_page(page, "features")
        self.shows(page, "3 at once", "main")
        page.locator(".stone-line .gem-row").first.click()
        self.shows(page, "Spend Coils: how many?")
        page.locator("button", has_text="2 (2d6)").click()
        self.came(lambda: (self.kim().get("resourceState") or {}).get("Coils"), 3)
        self.shows(page, "on 2d6")
        page.click("button[aria-label='Give back one: Coils']")
        self.came(lambda: (self.kim().get("resourceState") or {}).get("Coils"), 4)
        hub(page)
        page.click("[data-door='rest']")
        page.click(".action-sheet button:text-is('Short rest')")
        self.came(lambda: (self.kim().get("resourceState") or {}).get("Coils", 5), 5)
        self.assertEqual(page.crashed, [])

    def test_a_players_phone_gets_the_class_and_casts_with_points(self):
        self.keep("homebrew", shielded())
        self.keep("characters", kim(5))
        self.host()
        token = self.seat("Kim", "kim")
        page = self.open("sheet", token=token)
        page.set_viewport_size({"width": 390, "height": 844})
        hero_page(page, "features")
        self.shows(page, "Coils", "main")
        hero_page(page, "spells")
        spell_card(page, "Shield")
        self.assertEqual(page.inner_text(".action-sheet .f-main"), "Cast at level 1, 1 die")
        page.click(".sheet-x")
        spell_card(page, "Fly")
        self.press(page, "Cast at level 3, 3 dice", ".action-sheet")
        page.locator("button:text-is('Give it')").click()
        self.came(lambda: (self.kim().get("resourceState") or {}).get("Coils"), 2)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        self.assertEqual(page.crashed, [])

    def test_a_phone_learns_of_a_spell_of_the_class_once_it_is_shown(self):
        self.keep("homebrew", {**record("tinker"), "spellList": [{"name": "Shield", "level": 1}, {"name": "Tin Lance", "level": 1}]})
        lance = {"id": "tin-lance", "name": "Tin Lance", "level": 1, "school": "Evocation", "classes": [], "text": "Tin.", "custom": True}
        self.keep("custom-spells", {**lance, "dmOnly": True})
        self.keep("characters", kim(5))
        self.host()
        page = self.open("sheet", token=self.seat("Kim", "kim"))
        hero_page(page, "features")
        self.shows(page, "Coils", "main")
        names = "async () => (await import('/core/store.js')).getState().homebrew[0].spellList.map((s) => s.name)"
        self.assertEqual(page.evaluate(names), ["Shield"])
        self.assertEqual(self.put("/api/custom-spells/tin-lance", lance, token=self.dm).status, 200)
        self.came(lambda: page.evaluate(names), ["Shield", "Tin Lance"])
        self.assertEqual(page.crashed, [])

    def test_the_phone_without_the_class_says_so_and_writes_nothing(self):
        self.keep("characters", kim(5, hp={"max": 32, "current": 20, "temp": 0}, resourceState={"Coils": 1}))
        page = self.open("sheet")
        self.shows(page, "This hero's class, tinker, is not among the rules here.", ".not-here")
        page.wait_for_timeout(400)
        self.assertEqual((self.kim()["hp"], self.kim()["resourceState"]), ({"max": 32, "current": 20, "temp": 0}, {"Coils": 1}))


class AtTheServer(Seats):
    test_help_with_a_skill_or_a_tool_an_own_feat_gives = test_an_own_species_rule_counts_in_the_bound = None

    def test_a_player_cannot_save_one(self):
        dm, token = self.seats(kim(5))
        got = self.put("/api/homebrew/tinker", record("tinker"), token=token)
        self.assertEqual((got.status, "only the DM can change homebrew" in got.body["error"]), (403, True))
        self.assertEqual(self.put("/api/homebrew/tinker", record("tinker"), token=dm).status, 200)
        self.assertEqual(self.get("/api/homebrew", token=token).body[0]["columns"], record("tinker")["columns"])

    def test_a_spell_that_is_kept_back_is_named_to_no_player(self):
        """In the class's list, in what a feature gives, in the table of a subclass: by its name and by its other one."""
        dirge, table_ = "Dirge of the Drowned King", {"3": ["Fly", "dirge of the drowned  king"], "5": ["Old Dirge"], "7": []}
        rec = {**record("tinker"), "spellList": [{"name": "Shield", "level": 1}, {"name": dirge, "level": 3}, {"name": "Tin Song", "level": 1}, {"name": "Fly", "level": 3}]}
        rec["features"][1]["effects"] = [{"type": "always_prepared_spells", "byLevel": table_}]
        rec["options"]["knacks"][0]["effects"] = [{"type": "always_prepared_spells", "byLevel": {"1": [dirge]}}]
        sub = {**BRASS, "spellTable": {"byLevel": table_, "source": "table"}}
        self.sandbox.write_record("homebrew", "tinker", rec)
        self.sandbox.write_record("homebrew", "brass-hand", sub)
        # Fly is in the book, and Tin Song is shown to the players: neither name is a secret.
        spells = {"spell-dirge": {"name": dirge, "level": 3, "dmOnly": True}, "called-old": {"name": "Old Dirge", "sameAs": dirge}, "fly-own": {"name": "Fly", "level": 3, "dmOnly": True},
                  "tin-song": {"name": "Tin Song", "level": 1}, "tin-song-2": {"name": "Tin Song", "level": 2, "dmOnly": True}}
        for sid, spell in spells.items():
            self.sandbox.write_record("custom-spells", sid, {"id": sid, **spell})
        dm, token = self.seats(kim(5))
        for seat, more in ((token, ""), (None, ""), ("nonsense", ""), (token, "?whole=1"), (token, "?light=1"), (dm, "?as=kim")):
            for path in ("/api/homebrew", "/api/homebrew/tinker", "/api/homebrew/brass-hand"):
                got = self.get(path + more, token=seat)
                self.assertEqual(got.status, 200)
                self.assertNotIn(b"dirge", got.raw.lower(), (path, more))
        told = self.get("/api/homebrew/tinker", token=token).body
        self.assertEqual([s["name"] for s in told["spellList"]], ["Shield", "Tin Song", "Fly"])
        self.assertEqual(told["features"][1]["effects"][0]["byLevel"], {"3": ["Fly"], "7": []})
        self.assertEqual({k: v for k, v in told.items() if k not in ("spellList", "features", "options")}, {k: v for k, v in rec.items() if k not in ("spellList", "features", "options")})
        self.assertEqual(self.get("/api/homebrew/tinker", token=dm).body, rec)
        # A file that nobody can read may be one that is kept back: it is named after its spell.
        self.sandbox.write_record("custom-spells", "tin-song", {"id": "tin-song", "name": "Tin Song", "level": 1, "dmOnly": True})
        (self.sandbox.data / "custom-spells" / "dirge-of-the-drowned-king.json").write_text("{", encoding="utf-8")
        (self.sandbox.data / "custom-spells" / "spell-dirge.json").unlink()
        self.assertEqual([s["name"] for s in self.get("/api/homebrew/tinker", token=token).body["spellList"]], ["Shield", "Fly"])
        # Shown, it is there.
        (self.sandbox.data / "custom-spells" / "dirge-of-the-drowned-king.json").unlink()
        self.assertEqual(self.put("/api/custom-spells/spell-dirge", {"id": "spell-dirge", **spells["spell-dirge"], "dmOnly": False}, token=dm).status, 200)
        self.assertIn(dirge, [s["name"] for s in self.get("/api/homebrew/tinker", token=token).body["spellList"]])


if __name__ == "__main__":
    unittest.main()
