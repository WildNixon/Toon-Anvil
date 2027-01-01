"""What a casting asks before it is paid for (3.10), and the Font of Magic.

The shipped rules are asked in node, as tests/test_items.py does, and each
answer is held to the book's own words or to a number worked out here by hand.
The second half is the G3 collector (tools/g3_collect.mjs), which a gym lane
judges the same rules by: a fault of the app has to reach it as wrong lines.

No browser and no server. The screens are in tests/test_cast_screen.py, the
DM's side in tests/test_asks.py.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_items import NODE, ROOT, ask, data

LOAD = """
const [casting, sorcery, mat, sc, engine, { derive }, events, transfer] = await Promise.all(
  ['casting', 'sorcery', 'materials', 'spellcast', 'engine', 'derive', 'events', 'transfer'].map((n) => import(app + `core/${n}.js`)));
await casting.loadMaterials();
const book = async (n) => read(`compendium/${n}.json`);
const spells = await book('spells');
const sources = { classes: await book('classes'), species: await book('species'), backgrounds: await book('backgrounds'), feats: await book('feats'),
  equipment: await book('equipment'), srdEffects: await read('srd-effects.json'), homebrew: [] };
const { mechanics } = await read('spell-mechanics.json');
const spell = (id) => spells.find((s) => s.id === id);
const hero = (cls, level, more = {}) => ({ id: 'ann', name: 'Ann', classes: cls ? [{ class: cls, level }] : more.classes, hp: { current: 20 },
  abilities: { str: 10, dex: 10, con: 10, int: 18, wis: 18, cha: 18 }, inventory: [{ id: 'pouch', name: 'Component Pouch', qty: 1 }],
  spells: { prepared: spells.map((s) => s.id), known: [] }, ...more });
const sheet = (h) => derive(h, sources);
const cast = (h, id, how = {}, more = {}) => casting.castNow(h, sheet(h), typeof id === 'string' ? spell(id) : id, how, more);
const keys = (got) => got.questions.map((q) => q.key);
const agree = (h, id, how = {}, more = {}) => cast(h, id, how, { ...more, agreed: [...(more.agreed || []), ...keys(cast(h, id, how, more))] });
const points = (h) => sheet(h).resources.find((r) => r.name === 'Sorcery Points')?.current ?? null;
const left = (h) => { const s = sheet(h).spellcasting; return s.slots.map((max, i) => max - (s.slotState[i + 1] || 0)); };
const say = (x) => console.log(JSON.stringify(x));
"""


def rules(script):
    return ask(LOAD + script)


def spells():
    return data("compendium/spells.json")


COUNTED = {"animal-friendship", "banishment", "blindness-deafness", "charm-monster", "charm-person", "command", "enhance-ability",
           "fly", "freedom-of-movement", "gaseous-form", "heroism", "hideous-laughter", "hold-monster", "hold-person", "invisibility", "jump",
           "longstrider", "spider-climb", "bane", "bless", "chain-lightning"}


@unittest.skipUnless(NODE, "node is not installed")
class Concentration(unittest.TestCase):
    """CAST-01."""

    def test_what_needs_it(self):
        got = rules("""say([['hold-person'], ['fireball'], ['identify'], ['comprehend-languages'], ['comprehend-languages', true], ['find-familiar'],
          ['plant-growth'], ['hallow'], ['shield']].map(([id, ritual]) => casting.needsFocus(spell(id), { ritual })));""")
        self.assertEqual(got, [True, False, True, False, True, True, False, True, False])

    def test_it_asks_and_not_now_changes_nothing(self):
        got = rules("""
          const h = hero('wizard', 5, { concentration: 'Bless', concentrationSaves: { due: [{ dc: 10 }] } });
          const was = JSON.stringify(h);
          const first = cast(h, 'hold-person');
          const yes = cast(h, 'hold-person', {}, { agreed: keys(first) });
          say([first.ok, first.reason, first.questions, JSON.stringify(first.hero) === was && JSON.stringify(h) === was, first.events,
            casting.questionWords(first.questions[0], spell('hold-person')),
            yes.ok, yes.hero.concentration, yes.hero.concentrationSaves, yes.events, left(yes.hero)]);""")
        self.assertEqual(got[:3], [False, "ask", [{"kind": "concentration", "key": "concentration:Bless", "on": "Bless", "long": False}]])
        self.assertEqual(got[3:6], [True, [], "You are concentrating on Bless. Casting Hold Person ends it."])
        self.assertEqual(got[6:], [True, "Hold Person", None, [{"type": "concentration_broken", "payload": {"spell": "Bless", "why": "cast", "to": "Hold Person"}}],
                                   [4, 2, 2]])

    def test_a_long_casting_ends_it_and_holds_nothing_new(self):
        got = rules("""
          const h = hero('cleric', 9, { concentration: 'Bless' });
          say([['commune', {}], ['water-walk', { ritual: true }], ['cure-wounds', {}], ['bless', {}]].map(([id, how]) => {
            const asked = cast(h, id, how);
            const got = agree(h, id, how);
            return [asked.questions.filter((q) => q.kind === 'concentration').map((q) => casting.questionWords(q, spell(id))), got.hero.concentration ?? null,
              got.events.map((e) => e.payload.to)];
          }));""")
        long = "You are concentrating on Bless. Casting this takes a minute or more, and ends Bless."
        self.assertEqual(got, [[[long], None, ["Commune"]], [[long], None, ["Water Walk"]], [[], "Bless", []],
                               [["You are concentrating on Bless. Casting it again ends the first one."], "Bless", ["Bless"]]])

    def test_a_time_typed_another_way_is_as_long(self):
        got = rules("""
          const h = hero('cleric', 9, { concentration: 'Bless' });
          say(['10 Minutes', '10minutes', '1 HOUR', '10 minutes', 'Action', '1 minuteman'].map((castingTime) => { const s = { ...spell('cure-wounds'), castingTime };
            return [casting.needsFocus(s), casting.ritualMinutes(s), keys(cast(h, s)).length]; }));""")
        self.assertEqual(got, [[True, 20, 1], [True, 20, 1], [True, 70, 1], [True, 20, 1], [False, 10, 0], [False, 10, 0]])

    def test_a_feature_that_casts_it_as_an_action(self):
        """Pact of the Chain: "as a Magic action". The Ritual and a slot keep the spell's own hour."""
        got = rules("""
          const h = hero('warlock', 3, { concentration: 'Hex', inventory: [{ id: 'i', name: 'Incense', qty: 9, valueGp: 10 }],
            choices: { 'eldritch-invocation-1': 'pact-of-the-chain' } });
          const held = (how) => keys(cast(h, 'find-familiar', how)).includes('concentration:Hex');
          const done = cast(h, 'find-familiar', { free: true }, { agreed: ['material:uses:i'] });
          say([held({ free: true }), held({}), held({ ritual: true }), done.ok, done.hero.concentration]);""")
        self.assertEqual(got, [False, True, True, True, "Hex"])

    def test_another_device_changed_it_meanwhile(self):
        got = rules("""
          const h = hero('wizard', 5, { concentration: 'Bless' });
          const agreed = keys(cast(h, 'fly'));
          say([null, 'Bane', 'Bless'].map((now) => { const g = cast({ ...h, concentration: now }, 'fly', {}, { agreed });
            return [g.ok, keys(g), g.hero.concentration, g.events.length]; }));""")
        self.assertEqual(got, [[True, [], "Fly", 0], [False, ["concentration:Bane"], "Bane", 0], [True, [], "Fly", 1]])


@unittest.skipUnless(NODE, "node is not installed")
class Rituals(unittest.TestCase):
    """CAST-02."""

    def test_every_tagged_spell_and_how_long_it_takes(self):
        got = rules("say(Object.fromEntries(spells.filter((s) => s.ritual).map((s) => [s.id, casting.ritualMinutes(s)])));")
        first = {"Action": 10, "1 minute": 11, "10 minutes": 20, "1 hour": 70}
        self.assertEqual(got, {s["id"]: first[s["castingTime"].removesuffix(" or Ritual")] for s in spells() if s["ritual"]})
        self.assertEqual(len(got), 29)

    def test_who_may(self):
        got = rules("""
          const may = (h, id) => casting.canRitual(sheet(h), spell(id));
          const none = { spells: { prepared: [], known: [] } };
          say([may(hero('wizard', 5), 'detect-magic'), may(hero('wizard', 5, none), 'detect-magic'), may(hero('wizard', 5), 'fireball'),
            may(hero('bard', 5, { spells: { prepared: [], known: ['detect-magic'] } }), 'detect-magic'),
            may(hero('druid', 5, none), 'speak-with-animals'), may(hero('fighter', 5), 'detect-magic')]);""")
        self.assertEqual(got, [True, False, False, True, True, False], "a druid always has Speak with Animals")

    def test_it_spends_no_slot_and_says_the_minutes(self):
        got = rules("""
          const h = hero('wizard', 5, { slotState: { 1: 4, 2: 3, 3: 2 } });
          const got = cast(h, 'detect-magic', { ritual: true }, { turn: 'f|1|ann' });
          const ev = casting.castEvent(got.hero, spell('detect-magic'), got);
          say([cast(h, 'detect-magic').reason, got.ok, got.paid, got.level, got.minutes, left(got.hero), got.hero.slotTurn ?? null, ev, events.describe(ev.type, ev.payload),
            cast(h, 'fireball', { ritual: true }).reason, cast(hero('wizard', 5, { spells: { prepared: [] } }), 'detect-magic', { ritual: true }).reason]);""")
        self.assertEqual(got[:7], ["no slot", True, "ritual", 1, 10, [0, 0, 0], None])
        self.assertEqual(got[7], {"type": "spell_cast", "characterId": "ann", "payload": {"spell": "Detect Magic", "level": 1, "ritual": True, "minutes": 10}})
        self.assertEqual(got[8:], ["Cast Detect Magic as a Ritual, 10 minutes", "ritual", "ritual"])


@unittest.skipUnless(NODE, "node is not installed")
class HowManyTargets(unittest.TestCase):
    """CAST-03."""

    def test_the_spells_that_say_a_number_and_no_other(self):
        got = rules("say(spells.filter((s) => s.level && casting.targetsAt(s, s.level) !== null).map((s) => [s.id, casting.targetsAt(s, s.level), casting.targetsAt(s, s.level + 2)]));")
        base = {"bane": 3, "bless": 3, "chain-lightning": 4}
        self.assertEqual({i: (a, b) for i, a, b in got}, {i: (base.get(i, 1), base.get(i, 1) + 2) for i in COUNTED})

    def test_a_low_slot_and_a_spell_of_ones_own(self):
        got = rules("""say([casting.targetsAt(spell('hold-person'), 1),
          casting.targetsAt({ id: 'mine', level: 3, text: 'x', higherLevel: 'You can target one additional creature for each spell slot level above 3.' }, 5)]);""")
        self.assertEqual(got, [1, 3])

    def test_the_words_beside_the_slot_and_in_the_story(self):
        got = rules("""
          const h = hero('wizard', 9);
          const beside = (id, slotLevel) => casting.castWords(sc.planSpell(spell(id), mechanics[id], sheet(h), { slotLevel }), casting.targetsAt(spell(id), slotLevel));
          const told = (id, level) => casting.castEvent(h, spell(id), agree(h, id, { slot: { level, pact: false } })).payload;
          say([beside('hold-person', 3), beside('fly', 3), beside('fireball', 3), casting.castWords(null, null), told('hold-person', 4), told('fireball', 3)]);""")
        self.assertEqual(got, ["2 targets, WIS save DC 16", "1 target", "8d6 fire, DEX save DC 16", "",
                               {"spell": "Hold Person", "level": 4, "targets": 3}, {"spell": "Fireball", "level": 3}])


@unittest.skipUnless(NODE, "node is not installed")
class Materials(unittest.TestCase):
    """CAST-04."""

    @classmethod
    def setUpClass(cls):
        cls.file = data("compendium/spell-materials.json")["spells"]

    def test_the_file_is_what_each_spell_says(self):
        """The price, and whether it is used up. A spell with a price that the file leaves out is found here too."""
        by_id = {s["id"]: s.get("material") or "" for s in spells()}
        priced = {i for i, m in by_id.items() if "GP" in m}
        self.assertEqual(set(self.file), priced)
        self.assertEqual(len(priced), 56)
        for spell_id, parts in self.file.items():
            words = by_id[spell_id]
            with self.subTest(spell_id):
                self.assertEqual([p["gp"] for p in parts], [int(n.replace(",", "")) for n in re.findall(r"([\d,]+)\+ GP", words)])
                if len(parts) == 1:
                    self.assertEqual(parts[0]["used"], "the spell consumes" in words)
                for p in parts:
                    self.assertTrue(p["names"])
                    self.assertLessEqual(set(p), {"names", "gem", "gp", "used", "stuff", "n", "what"})
        used = {i: [p["used"] for p in parts] for i, parts in self.file.items() if len(parts) > 1}
        self.assertEqual(used, {"astral-projection": [True, True], "clone": [True, False], "legend-lore": [True, False],
                                "secret-chest": [False, False]})

    def test_which_one_goes(self):
        got = rules("""
          const part = (id) => mat.materialsFor(spell(id))[0];
          const find = (id, ...pack) => { const f = mat.findMaterial(pack.map(([name, kind, qty, more]) => ({ name, kind, qty, ...more })), part(id)); return f && [f.index, f.units, f.worth, ...f.more.map((m) => [m.index, m.units])]; };
          const gp = (valueGp) => ({ valueGp });
          say([
            find('revivify', ['Diamond', 'gem', 1, gp(5000)], ['Diamond', 'gem', 1], ['Diamonds', 'gem', 1, gp(300)]),
            find('revivify', ['Diamond', 'gem', 1], ['Diamond', 'gem', 9, gp(299)]),
            find('revivify', ['Diamond Dust', 'gem', 1, gp(900)]),
            find('stoneskin', ['Diamond', 'gem', 1, gp(900)]),
            find('stoneskin', ['Diamond Dust', 'gem', 9, gp(30)]),
            find('stoneskin', ['Diamond Dust', 'gem', 3, gp(30)], ['Powdered Diamond', 'gem', 3, gp(30)]),
            find('revivify', ['Diamond', 'magic', 1, gp(900)], ['Diamond of Seeing', 'gem', 1, { ...gp(900), rarity: 'Rare' }]),
            find('scrying', ['Crystal Ball', 'magic', 1, { costCp: 5000000 }]),
            find('planar-binding', ['Emerald', 'gem', 1, gp(1000)], ['Ruby Dust', 'gem', 1, gp(1000)]),
            find('circle-of-death', ['Black Pearl', 'gem', 1, gp(500)], ['Powder of a crushed black pearl', 'gear', 1, gp(500)]),
            find('identify', ['Pearl', 'gem', 0, gp(100)]),
            find('identify', ['Mother-of-pearl comb', 'gear', 1, { costCp: 10000 }]),
          ]);""")
        self.assertEqual(got, [[2, 1, 30000], [0, 1, None], None, None, [0, 4, 3000], [0, 3, 3000, [1, 1]], None, [0, 1, 5000000], [0, 1, 100000], [1, 1, 50000], None, [0, 1, 10000]])

    PILES = """
      const dust = (id, qty, valueGp, more) => ({ id, name: 'Diamond Dust', kind: 'gem', qty, ...(valueGp ? { valueGp } : {}), ...more });
      const find = (id, pack) => { const f = mat.findMaterial(pack, mat.materialsFor(spell(id))[0]); return f && [f, ...f.more].map((h) => [h.entry.id, h.units, h.worth]); };
    """

    def test_small_heaps_are_added_together(self):
        """Stoneskin: "diamond dust worth 100+ GP". The price is asked of the stuff, not of one pouch of it."""
        got = rules(self.PILES + """
          say([
            [dust('a', 1, 60), dust('b', 1, 50)],
            [dust('a', 1, 40), dust('b', 1, 40), dust('c', 1, 30)],
            [dust('a', 5, 30.5, { qty: 2 }), dust('b', 9, 10)],
            [dust('a', 1, 40), dust('b', 1, 40), dust('c', 1, 90)],
            [dust('dear', 1, 95), dust('small', 3, 10)],
            [dust('a', 1, 40), dust('b', 1, 40)],
            [dust('a', 1, 60), dust('b', 9)],
            [dust('a', 1, 60), dust('b', 0, 60)],
            [dust('a', 1, 60), dust('b', 1, 60), dust('c', 1, 100)],
          ].map((pack) => find('stoneskin', pack)));""")
        self.assertEqual(got[:4], [
            [["a", 1, 6000], ["b", 1, 5000]],
            [["a", 1, 4000], ["b", 1, 4000], ["c", 1, 3000]],
            [["a", 1, 3050], ["b", 7, 1000]],
            [["b", 1, 4000], ["c", 1, 9000]]], "the cheapest first, and nothing goes that could have stayed")
        self.assertEqual(got[4], [["dear", 1, 9500], ["small", 1, 1000]])
        self.assertEqual(got[5], None, "together they are short")
        self.assertEqual(got[6], [["b", 1, None]], "one nobody knows the worth of goes alone, as before, and never in a sum")
        self.assertEqual(got[7], None)
        self.assertEqual(got[8], [["c", 1, 10000]], "one that is enough goes before any sum")

    def test_things_asked_for_by_the_number_in_two_entries(self):
        got = rules("""
          const thing = (id, name, qty, valueGp) => ({ id, name, kind: 'gear', qty, valueGp });
          const lore = mat.materialsFor(spell('legend-lore')).find((p) => p.n === 4);
          const ring = mat.materialsFor(spell('warding-bond'))[0];
          const find = (part, ...pack) => { const f = mat.findMaterial(pack, part); return f && [f, ...f.more].map((h) => [h.entry.id, h.units]); };
          say([find(lore, thing('a', 'Ivory Strips', 3, 50), thing('b', 'Ivory Strip', 2, 60)), find(lore, thing('a', 'Ivory Strips', 3, 50), thing('b', 'Ivory Strip', 5, 49)),
            find(ring, thing('a', 'Platinum Ring', 1, 50), thing('b', 'Platinum Ring', 1, 80)), find(ring, thing('a', 'Platinum Ring', 1, 50))]);""")
        self.assertEqual(got, [[["a", 3], ["b", 1]], None, [["a", 1], ["b", 1]], None])

    def test_one_thing_is_still_one_thing(self):
        """Revivify: "a diamond worth 300+ GP". Two of 150 GP are not one."""
        got = rules(self.PILES + """
          const gem = (id) => ({ id, name: 'Diamond', kind: 'gem', qty: 1, valueGp: 150 });
          say([find('revivify', [gem('a'), gem('b')]), find('revivify', [{ ...gem('a'), qty: 2 }])]);""")
        self.assertEqual(got, [None, None])

    def test_a_look_is_never_part_of_a_sum(self):
        got = rules(self.PILES + """
          const look = { veil: 'u-0123456789abcdef' };
          say([find('stoneskin', [dust('a', 1, 60), dust('b', 1, 60, look)]), find('stoneskin', [dust('a', 1, 60), dust('b', 1, 60)])]);""")
        self.assertEqual(got, [None, [["a", 1, 6000], ["b", 1, 6000]]])

    def test_both_heaps_go_and_both_come_back(self):
        got = rules(self.PILES + """
          const owed = await import(app + 'core/owed.js');
          const h = hero('wizard', 9, { inventory: [dust('a', 1, 30), { id: 'r', name: 'Rope', qty: 1 }, dust('b', 4, 24, { name: 'Powdered Diamond' })] });
          const was = JSON.stringify(h);
          const first = cast(h, 'stoneskin');
          const yes = agree(h, 'stoneskin');
          const took = casting.tookBy(h, yes, {}, sheet(h));
          const ev = casting.castEvent(yes.hero, spell('stoneskin'), yes);
          say([keys(first), casting.questionWords(first.questions[0], spell('stoneskin')), yes.used, yes.hero.inventory.map((e) => [e.id, e.qty]),
            took.things.map((e) => [e.id, e.qty]), JSON.stringify(h) === was, events.describe(ev.type, ev.payload)]);""")
        self.assertEqual(got, [["material:uses:a*1+b*3"], "This uses up: Diamond Dust (30 GP) and 3 x Powdered Diamond (24 GP each).",
                               [{"name": "Diamond Dust", "qty": 1}, {"name": "Powdered Diamond", "qty": 3}], [["r", 1], ["b", 1]],
                               [["a", 1], ["b", 3]], True, "Cast Stoneskin at level 4, using up Diamond Dust and 3 x Powdered Diamond"])

    def test_a_yes_covers_how_much_of_each_heap(self):
        """One unit of a heap went on another device: the same heaps now pay otherwise, and that is asked."""
        got = rules(self.PILES + """
          const h = hero('wizard', 9, { inventory: [dust('a', 2, 20), dust('b', 3, 30)] });
          const agreed = keys(cast(h, 'stoneskin'));
          const at = (...inventory) => { const g = cast({ ...h, inventory }, 'stoneskin', {}, { agreed });
            return [g.ok, g.questions.map((q) => casting.questionWords(q, spell('stoneskin'))), g.used.map((u) => u.qty)]; };
          say([at(...h.inventory), at(dust('a', 1, 20), dust('b', 3, 30))]);""")
        self.assertEqual(got, [[True, [], [2, 2]],
                               [False, ["This uses up: Diamond Dust (20 GP) and 3 x Diamond Dust (30 GP each)."], []]])

    def test_a_heap_without_an_id_comes_back_too(self):
        """An old pack may have entries without one. What is not used up is left as it was."""
        got = rules(self.PILES + """
          const owed = await import(app + 'core/owed.js');
          const run = (...inventory) => {
            const h = hero('wizard', 9, { inventory });
            const was = JSON.stringify(h);
            const yes = agree(h, 'stoneskin');
            const paid = owed.owe(yes.hero, { act: 'x', name: 'Stoneskin', took: casting.tookBy(h, yes, {}, sheet(h)) });
            const back = owed.giveBack(JSON.parse(JSON.stringify(paid)), 'x').hero.inventory;
            const list = (pack) => pack.map((e) => [e.name, e.valueGp ?? null, e.qty]).sort();
            return [list(yes.hero.inventory), list(back), back.filter((e) => e.name === 'Rope').map((e) => 'id' in e), JSON.stringify(h) === was];
          };
          const rope = { name: 'Rope', qty: 1 };
          say([run(dust(undefined, 1, 30), dust(undefined, 4, 24)), run(rope, dust(undefined, 3, 100)), run(dust(undefined, 1, 100), rope)]);""")
        d, r = "Diamond Dust", ["Rope", None, 1]
        self.assertEqual(got, [[[[d, 24, 1]], [[d, 24, 4], [d, 30, 1]], [], True],
                               [[[d, 100, 2], r], [[d, 100, 3], r], [False], True],
                               [[r], [[d, 100, 1], r], [False], True]])

    def test_a_thing_nobody_has_named_yet_is_not_used_up(self):
        """A look called "Pearl" may be shown. Used up, it would be gone and the DM's record would say that somebody has it."""
        got = rules("""
          const veil = { veil: 'u-0123456789abcdef' };
          const find = (id, name, more) => { const f = mat.findMaterial([{ id: 'x', name, kind: 'gem', qty: 1, valueGp: 5000, ...more }], mat.materialsFor(spell(id))[0]); return Boolean(f); };
          const h = (more) => hero('cleric', 9, { inventory: [{ id: 'd', name: 'Diamond', kind: 'gem', qty: 1, valueGp: 5000, ...more }] });
          const paid = agree(h(veil), 'revivify');
          say([['identify', 'Pearl'], ['revivify', 'Diamond'], ['stoneskin', 'Diamond Dust']].map(([id, name]) => [find(id, name, {}), find(id, name, veil)]).concat([
            [keys(cast(h({}), 'revivify')), keys(cast(h(veil), 'revivify'))], [paid.ok, paid.used, paid.hero.inventory.length]]));""")
        self.assertEqual(got, [[True, True], [True, False], [True, False], [["material:uses:d"], ["material:missing:0"]], [True, [], 1]])

    def test_what_a_name_says_it_is_worth(self):
        got = rules("""say([{ name: 'Diamond worth 300 GP' }, { name: 'Ink, 2.5 gp' }, { name: 'Ruby (1,500GP), once 9 GP' }, { name: 'Rope of 30 gpf' },
          { name: 'Agate, 5 GP', costCp: 70 }, { name: 'Agate', valueGp: 2, costCp: 70 }, { name: 'Dust, 0.001 GP' }, { name: 'Coal', valueGp: 0 }].map(mat.worthOf));""")
        self.assertEqual(got, [30000, 250, 150000, None, 70, 200, None, None])

    def test_a_bargain_is_worth_what_the_book_asks(self):
        got = rules("""
          const stock = await import(app + 'modes/shop/stock.js');
          const catalog = await stock.loadCatalog();
          const buy = (name, share) => { const item = catalog.find((i) => i.name === name); return stock.carry(item, Math.round(item.costCp * share)); };
          const inks = [0.5, 1, 1.2].map((share) => buy('Ink', share));
          say([[['Holy Symbol (Amulet)', 'bless'], ['Holy Water', 'protection-from-evil-and-good'], ['Ink', 'illusory-script']].map(([name, id]) => {
              const item = buy(catalog.find((i) => i.name.toLowerCase() === name.toLowerCase())?.name, 0.95);
              const h = hero('cleric', 9, { inventory: [item] });
              const got = agree(h, id);
              return [cast(h, id).questions.map((q) => q.state), got.hero.inventory.length, got.without];
            }), inks.map((i) => [i.costCp, i.listCp ?? null, mat.worthOf(i)])]);""")
        self.assertEqual(got, [[[[], 1, []], [["uses"], 0, []], [["uses"], 0, []]],
                               [[500, 1000, 1000], [1000, None, 1000], [1200, None, 1200]]])

    def test_a_feature_that_needs_no_material(self):
        """Dragon Companion: "without a Material component", from a slot as well as free."""
        got = rules("""
          const ask = (level, how) => cast(hero('', 0, { classes: [{ class: 'sorcerer', subclass: 'draconic-sorcery', level }] }), 'summon-dragon', how);
          say([ask(17, {}), ask(18, {}), ask(18, { pool: 'Free Summon Dragon' })].map((g) => [g.ok, g.paid, keys(g), g.without]));""")
        self.assertEqual(got, [[False, None, ["material:missing:0"], []], [True, "slot", [], []], [True, "pool", [], []]])

    def test_there_it_asks_and_is_used_up(self):
        got = rules("""
          const h = hero('cleric', 9, { inventory: [{ id: 'r', name: 'Rope', qty: 1 }, { id: 'd', name: 'Diamond', kind: 'gem', qty: 3, valueGp: 300 }] });
          const was = JSON.stringify(h);
          const first = cast(h, 'revivify');
          const yes = agree(h, 'revivify');
          const last = agree({ ...h, inventory: [{ id: 'd', name: 'Diamond', kind: 'gem', qty: 1, valueGp: 300 }] }, 'revivify');
          const ev = casting.castEvent(yes.hero, spell('revivify'), yes);
          say([first.ok, keys(first), casting.questionWords(first.questions[0], spell('revivify')), JSON.stringify(first.hero) === was,
            yes.hero.inventory.map((e) => [e.id, e.qty]), last.hero.inventory, ev.payload, events.describe(ev.type, ev.payload), left(h)[2] - left(yes.hero)[2]]);""")
        self.assertEqual(got, [False, ["material:uses:d"], "This uses up: Diamond (300 GP).", True, [["r", 1], ["d", 2]], [],
                               {"spell": "Revivify", "level": 3, "used": [{"name": "Diamond", "qty": 1}]}, "Cast Revivify at level 3, using up Diamond", 1])

    def test_missing_it_warns_and_does_not_refuse(self):
        got = rules("""
          const h = hero('cleric', 9);
          const first = cast(h, 'revivify');
          const yes = agree(h, 'revivify');
          const ev = casting.castEvent(yes.hero, spell('revivify'), yes);
          say([first.reason, keys(first), casting.questionWords(first.questions[0], spell('revivify')), yes.ok, ev.payload, events.describe(ev.type, ev.payload),
            cast(h, 'revivify', { free: true }).reason, cast(hero('wizard', 9), 'find-familiar', { ritual: true }, { agreed: [] }).questions.map((q) => q.kind)]);""")
        self.assertEqual(got[:4], ["ask", ["material:missing:0"], "Revivify asks for a diamond worth 300+ GP, which the spell uses up. There is none in your pack.", True])
        self.assertEqual(got[4:], [{"spell": "Revivify", "level": 3, "without": ["a diamond worth 300+ GP"]},
                                   "Cast Revivify at level 3 without a diamond worth 300+ GP", "ask", ["material"]])

    def test_a_thing_that_is_only_shown(self):
        got = rules("""
          const h = hero('wizard', 9);
          const pearl = { ...h, inventory: [{ id: 'p', name: 'Pearl', kind: 'gem', qty: 1, valueGp: 100 }] };
          const agreed = keys(cast(h, 'identify'));
          const once = cast(h, 'identify', {}, { agreed });
          const kept = cast(h, 'identify', {}, { agreed, remember: true });
          const again = cast(kept.hero, 'identify');
          const shown = cast(pearl, 'identify');
          const gem = { ...h, classes: [{ class: 'cleric', level: 9 }], hasMaterials: ['revivify'] };
          say([agreed, once.hero.hasMaterials ?? null, once.without, kept.hero.hasMaterials, again.ok, again.without, shown.ok, shown.hero.inventory.length, shown.used, kept.without, casting.questionWords(cast(hero('cleric', 11), 'find-the-path').questions[0], spell('find-the-path')),
            keys(cast(gem, 'revivify')), agree(gem, 'revivify', {}, { remember: true }).hero.hasMaterials]);""")
        self.assertEqual(got, [["material:missing:0"], None, ["a pearl worth 100+ GP"], ["identify"], True, [], True, 1, [], [], "Find the Path asks for a set of divination tools, such as cards or runes, worth 100+ GP. There is none in your pack.",
                               ["material:missing:0"], ["revivify"]],
                         "what the spell uses up is always asked about")

    def test_two_parts_are_two_questions(self):
        got = rules("""
          const h = hero('wizard', 17, { inventory: [{ id: 'd', name: 'Diamond', kind: 'gem', qty: 1, valueGp: 1000 }] });
          const got = agree(h, 'clone');
          const lore = (qty) => mat.takeMaterials([{ id: 'i', name: 'Ivory Strips', qty, valueGp: 50 }], mat.materialsFor(spell('legend-lore'))).without;
          say([keys(cast(h, 'clone')), got.used, got.without, got.hero.inventory, lore(4), lore(3)]);""")
        self.assertEqual(got, [["material:uses:d", "material:missing:1"], [{"name": "Diamond", "qty": 1}], ["a sealable vessel worth 2,000+ GP"], [],
                               ["incense worth 250+ GP"], ["incense worth 250+ GP", "four ivory strips worth 50+ GP each"]])

    def test_sold_on_another_device_meanwhile(self):
        got = rules("""
          const h = hero('cleric', 9, { inventory: [{ id: 'd', name: 'Diamond', kind: 'gem', qty: 1, valueGp: 300 }, { id: 'e', name: 'Diamond', kind: 'gem', qty: 1, valueGp: 900 }] });
          const agreed = keys(cast(h, 'revivify'));
          say([h.inventory.slice(1), []].map((inventory) => { const g = cast({ ...h, inventory }, 'revivify', {}, { agreed }); return [g.ok, keys(g), left(g.hero)[2]]; }));""")
        self.assertEqual(got, [[False, ["material:uses:e"], 3], [False, ["material:missing:0"], 3]])

    def test_with_the_file_lost_nothing_is_asked(self):
        """Its own node: the file is read as soon as the module is."""
        got = ask("""
          const was = globalThis.fetch;
          globalThis.fetch = async (u) => { if (String(u).includes('spell-materials')) throw new Error('lost'); return was(u); };
          const mat = await import(app + 'core/materials.js');
          console.log(JSON.stringify([await mat.loadMaterials(), mat.materialsFor({ id: 'revivify', material: 'a diamond' })]));""")
        self.assertEqual(got, [None, []])


@unittest.skipUnless(NODE, "node is not installed")
class OneSlotATurn(unittest.TestCase):
    """CAST-05."""

    def test_the_second_slot_asks_and_a_yes_does_not_cover_the_third(self):
        got = rules("""
          const turn = 'f1|1|ann';
          let h = hero('wizard', 9);
          const first = cast(h, 'fireball', {}, { turn });
          const second = cast(first.hero, 'misty-step', {}, { turn });
          const yes = cast(first.hero, 'misty-step', {}, { turn, agreed: keys(second) });
          const third = cast(yes.hero, 'shield', {}, { turn, agreed: keys(second) });
          say([first.ok, first.hero.slotTurn, second.reason, second.questions, second.hero === first.hero, casting.questionWords(second.questions[0], spell('misty-step')),
            yes.ok, yes.hero.slotTurn.spells, third.reason, keys(third), casting.questionWords(third.questions[0], spell('shield'))]);""")
        self.assertEqual(got[:2], [True, {"turn": "f1|1|ann", "spells": ["Fireball"]}])
        self.assertEqual(got[2:6], ["ask", [{"kind": "slot", "key": "slot:f1|1|ann:1", "spells": ["Fireball"]}], True,
                                    "You cast Fireball with a slot this turn. The 2024 rule is one spell slot a turn."])
        self.assertEqual(got[6:], [True, ["Fireball", "Misty Step"], "ask", ["slot:f1|1|ann:2"],
                                   "You cast Fireball and Misty Step with slots this turn. The 2024 rule is one spell slot a turn."])

    def test_what_does_not_count(self):
        got = rules("""
          const turn = 'f1|1|ann';
          const h = cast(hero('wizard', 9), 'fireball', {}, { turn }).hero;
          const asks = (id, how, at = turn) => keys(cast(h, id, how, { turn: at })).length;
          say([asks('fire-bolt'), asks('misty-step', { free: true }), asks('detect-magic', { ritual: true }), asks('shield', {}, 'f1|1|orc'), asks('shield', {}, 'f1|2|ann'),
            asks('shield', {}, null), asks('shield'), cast(h, 'shield', {}, { turn: null }).hero.slotTurn, cast(h, 'misty-step', { free: true }, { turn }).hero.slotTurn]);""")
        kept = {"turn": "f1|1|ann", "spells": ["Fireball"]}
        self.assertEqual(got, [0, 0, 0, 0, 0, 0, 1, kept, kept])

    def test_pact_magic_counts_and_the_slip_of_a_thumb_does_not(self):
        got = rules("""
          const turn = 'f1|1|ann';
          const w = hero('warlock', 5);
          const one = cast(w, 'hellish-rebuke', { pact: true }, { turn });
          const back = casting.giveSlotBack(one.hero);
          const z = cast(hero('wizard', 5), 'fireball', {}, { turn }).hero;
          const zBack = casting.giveSlotBack(z, 3);
          say([one.paid, keys(cast(one.hero, 'misty-step', { pact: true }, { turn })).length, back.pactUsed, keys(cast(back, 'misty-step', { pact: true }, { turn })).length,
            left(z), left(zBack), keys(cast(zBack, 'shield', {}, { turn })).length, 'slotTurn' in casting.giveSlotBack(hero('wizard', 5), 1)]);""")
        self.assertEqual(got, ["pact", 1, 0, 0, [4, 3, 1], [4, 3, 2], 0, False])

    def test_every_question_comes_at_once(self):
        got = rules("""
          const h = hero('cleric', 9, { concentration: 'Bless', slotTurn: { turn: 't', spells: ['Aid'] } });
          const got = cast(h, 'raise-dead', {}, { turn: 't' });
          const part = cast(h, 'raise-dead', {}, { turn: 't', agreed: ['slot:t:1'] });
          say([got.questions.map((q) => q.kind), part.reason, keys(part), agree(h, 'raise-dead', {}, { turn: 't' }).ok]);""")
        self.assertEqual(got, [["concentration", "slot", "material"], "ask", ["concentration:Bless", "material:missing:0"], True])

    def test_a_refusal_comes_before_any_question(self):
        got = rules("""
          const h = hero('wizard', 5, { concentration: 'Bless', slotState: { 1: 4, 2: 3, 3: 2 } });
          say([cast(h, 'fly'), cast(h, 'fly', { pool: 'No such thing' })].map((g) => [g.ok, g.reason, g.questions, g.hero === h || JSON.stringify(g.hero) === JSON.stringify(h)]));""")
        self.assertEqual(got, [[False, "no slot", [], True], [False, "pool", [], True]])


@unittest.skipUnless(NODE, "node is not installed")
class FontOfMagic(unittest.TestCase):
    """CAST-06."""

    def test_each_rate_and_the_least_level(self):
        got = rules("""
          const at = (level) => { const h = hero('sorcerer', level); const d = sheet(h);
            return [1, 2, 3, 4, 5, 6].map((lvl) => { const g = sorcery.slotFromPoints(h, d, lvl); return g.ok ? level - points(g.hero) : g.reason; }); };
          say([1, 2, 3, 5, 7, 9].map(at));""")
        self.assertEqual(got, [["no points"] * 6, [2, *["level"] * 5], [2, 3, *["level"] * 4], [2, 3, 5, *["level"] * 3], [2, 3, 5, 6, "level", "level"],
                               [2, 3, 5, 6, 7, "level"]])

    def test_the_hero_level_does_not_help(self):
        got = rules("""const h = hero(null, 0, { classes: [{ class: 'sorcerer', level: 3 }, { class: 'fighter', level: 5 }] });
          say([3, 2].map((l) => sorcery.slotFromPoints(h, sheet(h), l).reason));""")
        self.assertEqual(got, ["level", None])

    def test_a_slot_becomes_points(self):
        got = rules("""
          const up = (h, level, how) => { const g = sorcery.pointsFromSlot(h, sheet(h), level, how); return [g.ok, g.reason, g.gained, g.lost, points(g.hero), left(g.hero)]; };
          const h = (n, more = {}) => hero('sorcerer', 5, { resourceState: { 'Sorcery Points': n }, ...more });
          say([up(h(1), 2), up(h(4), 3), up(h(5), 1), up(h(0, { slotState: { 1: 4 } }), 1), up(h(0), 4), up(hero('sorcerer', 1), 1)]);""")
        self.assertEqual(got, [[True, None, 2, 0, 3, [4, 2, 2]], [True, None, 1, 2, 5, [4, 3, 1]], [False, "full", 0, 0, 5, [4, 3, 2]],
                               [False, "no slot", 0, 0, 0, [0, 3, 2]], [False, "no slot", 0, 0, 0, [4, 3, 2]], [False, "no points", 0, 0, None, [2]]])

    def test_a_pact_slot_too(self):
        got = rules("""
          const h = hero(null, 0, { classes: [{ class: 'sorcerer', level: 5 }, { class: 'warlock', level: 3 }], resourceState: { 'Sorcery Points': 0 } });
          const g = sorcery.pointsFromSlot(h, sheet(h), 2, { pact: true });
          const ev = sorcery.fontEvent(g.hero, g);
          say([points(g.hero), g.hero.pactUsed, left(g.hero), ev.payload, events.describe(ev.type, ev.payload), sorcery.pointsFromSlot(h, sheet(h), 1, { pact: true }).reason]);""")
        self.assertEqual(got, [2, 1, [4, 3, 2], {"from": "slot", "level": 2, "points": 2, "pact": True}, "Turned a level 2 pact slot into 2 Sorcery Points", "no slot"])

    def test_a_made_slot_is_one_more_and_a_long_rest_takes_it(self):
        got = rules("""
          const h = hero('sorcerer', 5);
          const g = sorcery.slotFromPoints(h, sheet(h), 3);
          const spent = [1, 2, 3].reduce((x) => cast(x, 'fireball', { slot: { level: 3, pact: false } }).hero, g.hero);
          const none = cast(spent, 'fireball', { slot: { level: 3, pact: false } }).reason;
          const rested = { ...spent, ...engine.longRest(spent, sheet(spent)).patch };
          const short = engine.shortRest ? engine.shortRest(g.hero, sheet(g.hero)).patch || {} : {};
          say([left(h), left(g.hero), sheet(g.hero).spellcasting.made, left(spent), none, left(rested), sheet(rested).spellcasting.made, 'madeSlots' in short,
            left(hero('sorcerer', 5)), 'madeSlots' in engine.longRest(h, sheet(h)).patch]);""")
        self.assertEqual(got, [[4, 3, 2], [4, 3, 3], {"3": 1}, [4, 3, 0], "no slot", [4, 3, 2], {}, False, [4, 3, 2], False],
                         "and the shared table is as it was")

    def test_only_a_sound_number_is_counted(self):
        got = rules("""say([{ 2: 1.5 }, { 2: '1' }, { 6: 1 }, { 2: -1 }, { 2: 2 }, 'x', null].map((madeSlots) => left(hero('sorcerer', 5, { madeSlots }))));""")
        self.assertEqual(got, [[4, 3, 2]] * 4 + [[4, 5, 2]] + [[4, 3, 2]] * 2)

    def test_what_the_sheet_offers_and_the_story_says(self):
        got = rules("""
          const h = hero('sorcerer', 3, { resourceState: { 'Sorcery Points': 2 } });
          const offers = sorcery.fontOffers(h, sheet(h));
          const ev = (o) => { const e = sorcery.fontEvent(h, o); return [e.type, e.characterId, e.payload, events.describe(e.type, e.payload)]; };
          say([offers.map((o) => [o.do, o.level, o.ok, o.reason, o.gained, o.lost, o.cost]), ev(offers[0]), ev(offers[2]), sorcery.fontOffers(hero('wizard', 5), sheet(hero('wizard', 5))),
            events.EVENT_TYPES.magic_converted]);""")
        self.assertEqual(got[0], [["to points", 1, True, None, 1, 0, None], ["to points", 2, True, None, 1, 1, None], ["to slot", 1, True, None, 0, 0, 2],
                                  ["to slot", 2, False, "points", 0, 0, 3], *[["to slot", n, False, "level", 0, 0, c] for n, c in ((3, 5), (4, 6), (5, 7))]])
        self.assertEqual(got[1], ["magic_converted", "ann", {"from": "slot", "level": 1, "points": 1}, "Turned a level 1 slot into 1 Sorcery Point"])
        self.assertEqual(got[2], ["magic_converted", "ann", {"from": "points", "level": 1, "points": 2}, "Made a level 1 slot for 2 Sorcery Points"])
        self.assertEqual(got[3:], [[], {"cat": "combat", "label": "Turned magic about"}])

    def test_a_damaged_hero_file_is_said(self):
        got = rules("""
          const h = { ...transfer.blankHero('ch-1'), classes: [{ class: 'sorcerer', level: 3 }] };
          const more = (x) => transfer.heroProblems({ ...h, ...x }).filter((w) => !transfer.heroProblems(h).includes(w));
          say([{ madeSlots: { 1: 1 }, slotTurn: { turn: 't', spells: [] }, hasMaterials: ['identify'] }, { madeSlots: [1] }, { slotTurn: 'x' }, { hasMaterials: 'x' }].map(more));""")
        self.assertEqual([len(x) for x in got], [0, 1, 1, 1], got)


@unittest.skipUnless(NODE, "node is not installed")
class WhatTheDmIsAsked(unittest.TestCase):
    """CAST-07, the caster's half."""

    ASK = """
      const asked = (cls, level, id, slotLevel = spell(id).level) => { const h = hero(cls, level); const d = sheet(h);
        const plan = sc.planSpell(spell(id), mechanics[id], d, { slotLevel });
        const res = plan && sc.rollSpell(plan, d, { rng: { die: (n) => n } });
        return casting.askOf(spell(id), mechanics[id], plan, res, { d, targets: casting.targetsAt(spell(id), slotLevel) }); };
    """

    def test_the_save_the_dc_and_the_damage_by_kind(self):
        got = rules(self.ASK + """say([asked('wizard', 5, 'fireball', 3), asked('druid', 9, 'ice-storm', 5), asked('wizard', 9, 'ice-knife'), asked('wizard', 5, 'hold-person', 3)]);""")
        fire = {"spellId": "fireball", "save": "dex", "dc": 15, "half": True, "damage": [{"amount": 48, "type": "fire"}]}
        self.assertEqual(got[0], fire)
        self.assertEqual(got[1]["damage"], [{"amount": 30, "type": "bludgeoning"}, {"amount": 24, "type": "cold"}])
        self.assertEqual(got[2], {"spellId": "ice-knife", "save": "dex", "dc": 16, "half": False, "damage": [{"amount": 12, "type": "cold"}]},
                         "its first hit is no save's")
        self.assertEqual(got[3], {"spellId": "hold-person", "save": "wis", "dc": 15, "half": False, "damage": [], "targets": 2})

    def test_the_seventeen_nobody_rolls_for_ask_too(self):
        got = rules(self.ASK + """say(['calm-emotions', 'confusion', 'counterspell', 'enlarge-reduce', 'faerie-fire', 'gust-of-wind', 'hideous-laughter', 'levitate',
          'polymorph', 'ray-of-enfeeblement', 'resilient-sphere', 'reverse-gravity', 'slow', 'true-polymorph', 'enthrall', 'animal-messenger', 'scrying', 'magic-missile', 'fire-bolt', 'haste', 'bless'].map((id) => {
            const cls = spell(id).classes[0].toLowerCase(); const a = asked(cls, 17, id); return a && a.save + a.dc + a.damage.length; }));""")
        self.assertEqual(got[:17], [f"{a}180" for a in ("cha", "wis", "con", "con", "dex", "str", "wis", "con", "wis", "con", "dex", "dex", "wis", "wis", "wis", "cha", "wis")])
        self.assertEqual(got[17:], [None] * 4)

    def test_the_players_words(self):
        got = rules("""const a = { save: 'wis', dc: 15, targets: 2 };
          say([casting.askWords(a, { fight: true }), casting.askWords(a), casting.askWords({ save: 'dex', dc: 12, targets: 1 }), casting.askWords({ save: 'dex', dc: 12 }), casting.askWords(null)]);""")
        self.assertEqual(got, ["The DM is asked: WIS save DC 15, 2 targets.", "Tell the DM: WIS save DC 15, 2 targets.", "Tell the DM: DEX save DC 12, 1 target.",
                               "Tell the DM: DEX save DC 12.", None])


# -- the collector ------------------------------------------------------------

LINES = ("concentration", "rituals", "targets", "materials", "turns", "points", "asks", "settled", "server")
SPOILS = {"concentration": {"concentration"}, "ritual": {"rituals"}, "targets": {"targets"}, "materials": {"materials"}, "turn": {"turns"},
          "points": {"points"}, "ask": {"asks", "settled", "server"}}
CAST, SORC, MATS, FIGHT, TABLE = "app/core/casting.js", "app/core/sorcery.js", "app/core/materials.js", "app/core/fight.js", "tools/table.py"
# The DM's half came to the tree by another hand: until it is there its lines say so.
JOINED = "landCall" in (ROOT / FIGHT).read_text(encoding="utf-8")
DMS = {"turns", "settled", "server"}
ASKED = {
    CAST: ("castNow", "canRitual", "targetsAt", "castWords", "castEvent", "askOf", "giveSlotBack"), SORC: ("pointsFromSlot", "slotFromPoints", "fontEvent"),
    "app/core/spellcast.js": ("planSpell", "rollSpell"), "app/core/engine.js": ("longRest", "pactLeft"), "app/core/events.js": ("describe",),
}
THE_DMS = ("turnKeyOf", "openAsks", "callFrom", "newCall", "decideCall", "foeEdge", "saveMod", "leftToDm", "rollCall", "settleCall", "landCall", "answerCall", "parseDefences")


def scratch(into: Path) -> Path:
    """The parts of the tree the command reads. The books are linked, not copied."""
    for path in (ROOT / "app").rglob("*.js"):
        to = into / path.relative_to(ROOT)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, to)
    (into / "app" / "data").symlink_to(ROOT / "app" / "data")
    (into / "tools").mkdir()
    for path in [*(ROOT / "tools").glob("*.py"), *(ROOT / "tools").glob("*.json"), ROOT / "tools" / "g3_collect.mjs", ROOT / "serve.py", ROOT / "VERSION"]:
        shutil.copy(path, into / path.relative_to(ROOT))
    return into


def collect(tree: Path, run: Path | None, **env) -> subprocess.CompletedProcess:
    whole = {k: v for k, v in os.environ.items() if k not in ("G3_BREAK", "GYM_RUN_DIR")}
    if run is not None:
        whole["GYM_RUN_DIR"] = str(run)
    return subprocess.run([NODE, str(tree / "tools" / "g3_collect.mjs")], cwd=tree, env={**whole, **env}, capture_output=True, text=True, encoding="utf-8", timeout=120)


def read(run: Path) -> dict:
    return {n: [json.loads(line) for line in (run / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()] for n in LINES}


def differs(a: dict, b: dict) -> set:
    return {n for n in LINES if a[n] != b[n]}


@unittest.skipUnless(NODE, "node is not installed")
class Collector(unittest.TestCase):
    """tools/g3_collect.mjs against foundry-gym/contracts/G3-artifacts.md. What is right is the lane's to say."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="g3-collect-")
        cls.addClassCleanup(tmp.cleanup)
        cls.top = Path(tmp.name)
        cls.tree = scratch(cls.top / "tree")
        cls.done = collect(cls.tree, cls.folder("sound"))
        if cls.done.returncode:
            raise AssertionError(f"the command does not run on this tree: {cls.done.stderr[-2000:]}")
        cls.sound = read(cls.top / "sound")

    @classmethod
    def folder(cls, name) -> Path:
        shutil.rmtree(cls.top / name, ignore_errors=True)
        (cls.top / name).mkdir()
        return cls.top / name

    def run_with(self, *changes) -> dict:
        """What is written when the app is another: each change is (file, function, what takes its place, or None for nothing)."""
        was = {}
        try:
            for rel, name, body in changes:
                path = self.tree / rel
                text = path.read_text(encoding="utf-8")
                was.setdefault(path, text)
                if rel.endswith(".py"):
                    self.assertIn(f"def {name}(", text)
                    text += f"\n\nreal_{name} = {name}\n\n\n{body}\n"
                else:
                    text, n = re.subn(rf"^export (function|const) {name}\b", rf"\1 real_{name}", text, flags=re.M)
                    self.assertEqual(n, 1, f"{rel} has no {name} of its own")
                    text = re.sub(rf"(?<!real_)(?<![.\w'`/]){name}\(", f"real_{name}(", text) if body is None else f"{text}\nexport {body}\n"
                path.write_text(text, encoding="utf-8")
            run = self.folder("changed")
            got = collect(self.tree, run)
            self.assertEqual(got.returncode, 0, got.stderr[-1500:])
            rows = read(run)
        finally:
            for path, text in was.items():
                path.write_text(text, encoding="utf-8")
        for name in LINES:
            self.assertEqual([r["id"] for r in rows[name]], [r["id"] for r in self.sound[name]], f"{name}: a line is missing")
        return rows

    def test_a_sound_run_writes_every_file_and_no_fault(self):
        self.assertEqual({p.name for p in (self.top / "sound").iterdir()}, {f"{n}.jsonl" for n in LINES} | {"manifest.json"})
        said = json.loads((self.top / "sound" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((said["contract"], said["break"], said["version"]), ("G3", None, (ROOT / "VERSION").read_text(encoding="utf-8").strip()))
        self.assertEqual(said["rows"], {f"{n}.jsonl": len(self.sound[n]) for n in LINES})
        faults = {n for n in LINES for r in self.sound[n] if "app_error" in r}
        self.assertLessEqual(faults, set() if JOINED else DMS)

    def test_every_line_has_the_fields_the_contract_names(self):
        fields = {
            "concentration": "held spell ritual changed asked no_changed asked_again holds ended", "rituals": "hero spell prepared slots_left can ok slots_spent level minutes event words",
            "targets": "spell slot_level count words event_targets", "materials": "spell pack has ritual free sold question item question_again ok pack_after used without",
            "turns": "hero steps", "points": "classes points_before slots_spent pact_spent steps", "asks": "hero spell slot_level dice ask",
            "settled": "ask started same_fight record_fight answered foes open open_after events", "server": "about who given answer",
        }
        foe = set("row name monster conditions hp hp_max ticked said in_aura mod mode fails passes faces total saved landed healed stays hp_after leaves".split())
        for name in LINES:
            for r in self.sound[name]:
                self.assertEqual(set(r) - {"app_error"}, {"id", *fields[name].split()}, f"{name} {r['id']}")
        for r in self.sound["settled"]:
            self.assertEqual([set(f) for f in r["foes"]], [foe] * len(r["foes"]))
        for r in self.sound["points"]:
            for s in r["steps"]:
                self.assertEqual("by_pact" in s, s["do"] == "to points")
                self.assertLessEqual({"ok", "reason", "points", "slots", "pact", "event"}, set(s))
        # A number written 15.0 is still written so: read by another hand it would be 15.
        self.assertIn('"dc": 15.0', (self.top / "sound" / "server.jsonl").read_text(encoding="utf-8"))

    def test_two_runs_write_the_same_bytes_and_only_in_the_run_folder(self):
        def there():
            return {str(p.relative_to(self.tree)) for p in self.tree.rglob("*") if "data" not in p.parts}
        before = there()
        again = self.folder("again")
        self.assertEqual(collect(self.tree, again).returncode, 0)
        for n in LINES:
            self.assertEqual((self.top / "sound" / f"{n}.jsonl").read_bytes(), (again / f"{n}.jsonl").read_bytes(), n)
        self.assertEqual(there(), before)

    def test_each_break_spoils_its_own_files_and_no_other(self):
        dms = set() if JOINED else DMS
        for word, files in SPOILS.items():
            with self.subTest(word):
                run = self.folder(f"break-{word}")
                self.assertEqual(collect(self.tree, run, G3_BREAK=word).returncode, 0)
                self.assertEqual(json.loads((run / "manifest.json").read_text(encoding="utf-8"))["break"], word)
                rows = read(run)
                self.assertEqual(differs(rows, self.sound) - dms, files - dms)
                self.assertEqual([len(rows[n]) for n in LINES], [len(self.sound[n]) for n in LINES])

    def test_what_stops_it_writes_nothing(self):
        for what, run, env, says in (("no folder is named", None, {}, "GYM_RUN_DIR"), ("the folder is not there", self.top / "nowhere", {}, "GYM_RUN_DIR"),
                                     ("a word it does not know", self.folder("stop"), {"G3_BREAK": "turns"}, "turns")):
            with self.subTest(what):
                got = collect(self.tree, run, **env)
                self.assertEqual((got.returncode, says in got.stderr), (2, True), got.stderr)
                self.assertFalse(run and run.exists() and any(run.iterdir()))
        self.assertFalse((self.top / "nowhere").exists())

    def test_a_fault_of_the_app_shows_in_its_file(self):
        """Each rule taken away alone, and the lines that then differ."""
        now = "function castNow(h, d, s, how, more = {}) { "
        faults = [
            ("nothing is ever asked", {"concentration", "materials", "turns"}, CAST, "castNow",
             now + "const g = real_castNow(h, d, s, how, more); return g.reason === 'ask' ? real_castNow(h, d, s, how, { ...more, agreed: g.questions.map((q) => q.key) }) : g; }"),
            ("a Ritual takes no longer", {"rituals"}, CAST, "ritualMinutes", "const ritualMinutes = (s) => real_ritualMinutes(s) - 10;"),
            ("a bigger slot reaches no more", {"targets", "asks", "settled"}, CAST, "targetsAt", "const targetsAt = (s) => real_targetsAt(s, s.level);"),
            ("any pearl will do", {"materials"}, MATS, "findMaterial", "const findMaterial = (pack, part) => real_findMaterial(pack, { ...part, gp: 0 });"),
            ("a made slot costs what it did in 2014", {"points"}, SORC, "MADE", "const MADE = Object.fromEntries(Object.entries(real_MADE).map(([k, v]) => [k, { ...v, cost: v.cost + 1 }]));"),
            ("a slot gives its level and more", {"points"}, SORC, "pointsFromSlot", "const pointsFromSlot = (h, d, level, how) => real_pointsFromSlot(h, d, level + 1, how);"),
            ("no spell asks the DM", {"asks", "settled", "server"}, CAST, "askOf", "const askOf = () => null;"),
        ]
        for what, files, rel, name, body in faults:
            with self.subTest(what):
                path = self.tree / rel
                text = path.read_text(encoding="utf-8")
                # A function its own module asks is put in front of every asker there, not only at the door.
                inner = re.sub(rf"^export (function|const) {name}\b", rf"\1 real_{name}", text, flags=re.M)
                self.assertNotEqual(inner, text)
                try:
                    path.write_text(inner + f"\nexport {body}\n", encoding="utf-8")
                    run = self.folder("fault")
                    got = collect(self.tree, run)
                finally:
                    path.write_text(text, encoding="utf-8")
                self.assertEqual(got.returncode, 0, got.stderr[-800:])
                missing = set() if JOINED else DMS
                self.assertEqual(differs(read(run), self.sound) - missing, files - missing)

    def test_no_function_that_throws_or_is_not_there_stops_the_run(self):
        asked = [(rel, name) for rel, names in ASKED.items() for name in names] + ([(FIGHT, n) for n in THE_DMS] if JOINED else [])
        for rel, name in asked:
            for what, body in (("throws", f"function {name}() {{ throw new Error('broken here'); }}"), ("gives nothing", f"function {name}() {{}}"), ("is not there", None)):
                if body is None and name not in (ASKED.get(rel) or THE_DMS)[:1]:
                    continue                # a module with a name missing cannot be read at all: once for each is enough
                with self.subTest(f"{name}() {what}"):
                    rows = self.run_with((rel, name, body))
                    faults = [r for n in LINES for r in rows[n] if "app_error" in r]
                    self.assertTrue(faults, "somebody has to say so")
                    if what == "throws" and (JOINED or name != "giveSlotBack"):    # its lines stop at turnKeyOf() until then
                        self.assertTrue(any("broken here" in r["app_error"] for r in faults))

    def test_a_script_has_its_answers_up_to_the_step_that_threw(self):
        rows = self.run_with((SORC, "slotFromPoints", "function slotFromPoints() { throw new Error('no font'); }"))
        cut = [r for r in rows["points"] if "app_error" in r and r["steps"][0]["do"] == "to points" and len(r["steps"]) > 1]
        self.assertTrue(cut)
        for r in cut:
            first = next(i for i, s in enumerate(r["steps"]) if s["do"] == "to slot")
            self.assertEqual([s["ok"] is None for s in r["steps"]], [i >= first for i in range(len(r["steps"]))])

    @unittest.skipUnless(JOINED, "the DM's half is not in this tree yet")
    def test_a_player_who_is_told_too_much_shows(self):
        rows = self.run_with((TABLE, "redact_encounter", "def redact_encounter(record, profile):\n    return {**real_redact_encounter(record, profile), 'asked': record['asked']}"))
        self.assertEqual(differs(rows, self.sound), {"server"})


if __name__ == "__main__":
    unittest.main()
