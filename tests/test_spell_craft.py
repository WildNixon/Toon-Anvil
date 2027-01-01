"""Spells the DM makes (World, "Spells").

One spell of each kind is made up here, filled in as the form would, and then
cast by the shipped rules in node. What it leaves on somebody is given to the
page and to the server alike. The reading of pasted words is held to the numbers
of the book. The screens are in tests/test_spell_maker.py.
"""
from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_casting import LOAD
from tests import test_v37_given as v37
from tests.test_items import NODE, ROOT, ask, data

sys.path.insert(0, str(ROOT / "tools"))
import giving  # noqa: E402
import table  # noqa: E402

FORMS = """
const [work, reader, shelf] = await Promise.all(['spellwork', 'spellread', 'spellshelf'].map((n) => import(app + `core/${n}.js`)));
const base = { school: 'Evocation', classes: ['Wizard'], text: 'Words of the table.' };
const FORMS = {
  attack: { name: 'Tin Lance', level: '1', way: 'attack', damage: '2d8', type: 'cold', upDamage: '1d8' },
  half: { name: 'Brass Storm', level: '3', way: 'save', save: 'dex', half: true, damage: '6d6', type: 'thunder', area: '20', upDamage: '1d6' },
  condition: { name: 'Slow Clay', level: '2', way: 'save', save: 'wis', who: 'foe', condition: 'Restrained', ends: 'save', lasts: 'minutes', lastsN: '1', concentration: true, upTargets: '1' },
  heal: { name: 'Warm Soup', level: '1', way: 'sure', heals: '2d4', healsMod: true, upHeals: '2d4', range: 'touch' },
  buff: { name: 'Oak Coat', level: '1', way: 'sure', who: 'friend', ac: '2', die: '1d4', lasts: 'hours', lastsN: '1', targets: '2', upTargets: '1' },
  reaction: { name: 'Not Today', level: '1', time: 'reaction', trigger: 'you are hit by an attack', way: 'sure', who: 'self', ac: '4', ends: 'start', range: 'self', lasts: 'rounds' },
  ritual: { name: 'Count the Doors', level: '1', time: 'minutes', timeN: '1', ritual: true, way: 'words' },
  area: { name: 'Ash Fan', level: '1', way: 'save', save: 'con', half: false, damage: '3d6', type: 'fire', area: '15', shape: 'cone', range: 'self' },
  rays: { name: 'Three Needles', level: '2', way: 'attack', damage: '1d10', type: 'force', rays: '3', upRays: '1' },
  cantrip: { name: 'Cinder', level: '0', way: 'attack', damage: '1d10', type: 'fire', grow: { 5: '2d10', 11: '3d10', 17: '4d10' } },
  words: { name: 'Talk to Stones', level: '2', way: 'words' },
  temp: { name: 'Thick Skin', level: '1', way: 'sure', temp: '1d4+4', upFlat: '5', range: 'self' },
};
const made = Object.fromEntries(Object.entries(FORMS).map(([k, f]) => [k, work.recordOf({ ...work.blankForm(), ...base, ...f }, `own-${k}`)]));
const plan = (rec, slot = rec.level, level = 9) => { const h = hero('wizard', level);
  return sc.planSpell(rec, work.howItWorks(rec, {}), sheet(h), { slotLevel: slot }); };
"""


def craft(script):
    return ask(LOAD + FORMS + script)


@unittest.skipUnless(NODE, "node is not installed")
class Made(unittest.TestCase):
    """What was filled in is what is cast."""

    def test_each_kind_can_be_kept(self):
        got = craft("say(Object.entries(made).map(([k, r]) => [k, work.spellProblems(r)]));")
        self.assertEqual([x for x in got if x[1]], [])

    def test_the_record_is_what_was_filled_in(self):
        got = craft("say([made.half, made.condition.how, made.reaction.castingTime, made.reaction.how.lays, made.ritual, made.cantrip.how.grows]);")
        self.assertEqual(got[0], {
            "id": "own-half", "name": "Brass Storm", "level": 3, "school": "Evocation", "classes": ["Wizard"], "castingTime": "Action",
            "range": "60 feet", "components": "V, S", "material": None, "duration": "Instantaneous", "concentration": False, "ritual": False,
            "text": "Words of the table.", "higherLevel": "The damage increases by 1d6 for each spell slot level above 3.", "cantripUpgrade": None,
            "source": None, "how": {"save": "dex", "half": True, "damage": [{"dice": "6d6", "type": "thunder"}],
                                    "area": {"size": 20, "shape": "sphere"}, "up": {"damage": "1d6"}}, "custom": True})
        self.assertEqual(got[1]["lays"]["time"], {"rounds": 10})
        self.assertEqual(got[1]["lays"]["rules"], [{"type": "condition", "condition": "Restrained"}])
        self.assertEqual(got[2], "Reaction, which you take when you are hit by an attack")
        self.assertEqual(got[3]["time"], {"turn": "start", "of": "giver"})
        self.assertEqual([got[4]["castingTime"], got[4]["ritual"], got[4]["how"]], ["1 minute or Ritual", True, {"words": True}])
        self.assertEqual(got[5], {"dice": [[5, "2d10"], [11, "3d10"], [17, "4d10"]]})

    def test_the_form_opens_a_kept_one_as_it_was(self):
        got = craft("say(Object.entries(made).map(([k, r]) => [k, r, work.recordOf(work.formOf(r), r.id)]));")
        for key, was, again in got:
            with self.subTest(key):
                self.assertEqual(again, was)

    def test_a_range_stays_what_it_was(self):
        """A burst far off, of a spell on the caster: "Self", and not the size of the burst."""
        got = craft("say(['Self', 'Self (20-foot sphere)', 'self', 'Self (5-foot radius)'].map((range) => work.recordOf(work.formOf({ ...made.half, range }), 'x').range));")
        self.assertEqual(got, ["Self", "Self (20-foot sphere)", "self", "Self (5-foot radius)"])

    def test_the_dice_of_a_casting(self):
        """By hand: 2d8 and 1d8 for each level above 1, and so on."""
        got = craft("""const p = (k, ...a) => plan(made[k], ...a);
          say([p('attack', 1), p('attack', 3), p('half', 3), p('half', 5), p('heal', 2), p('area', 1), p('rays', 3), p('cantrip', 0, 4), p('cantrip', 0, 11), p('temp', 3), p('words'), plan(made.rays, 2).times, plan(made.rays, 4).times, plan(made.temp, 3)]);""")
        text = [str(x) for x in got]
        for i, dice in enumerate(["2d8", "4d8", "6d6", "8d6", "4d4", "3d6", "1d10", "1d10", "3d10", "1d4"]):
            with self.subTest(i):
                self.assertIn(dice, text[i])
        self.assertIsNone(got[10])
        self.assertEqual(got[11:13], [3, 5])
        self.assertIn('1d4+14', str(got[13]))
        self.assertEqual([got[2]["half"], got[5]["half"]], [True, False])
        self.assertEqual([got[2]["save"], got[5]["save"]], ["dex", "con"])

    def test_both_kinds_of_damage_are_rolled_and_said(self):
        """Every die in its middle: a d20 is 11, a d6 is 4, a d8 is 5."""
        got = craft("""const two = (way, a, b) => work.recordOf({ ...work.blankForm(), ...base, name: 'Two Coats', way, save: 'con', damage: '1d6', type: a, damage2: '2d8', type2: b }, 'own-two');
          say([['attack', '', ''], ['attack', 'cold', 'fire'], ['save', 'thunder', ''], ['save', 'cold', 'fire']].map(([way, a, b]) => { const p = plan(two(way, a, b));
            const r = sc.rollSpell(p, {}, { rng: { die: (n) => n / 2 + 1 } }); return [sc.planWords(p).replace(/, CON.*/, ''), r.sum, r.line.replace(/, CON.*/, ''), r.rolls[0].extra]; }));""")
        self.assertEqual(got, [
            ["1d6 and 2d8", 14, "14 damage of the type you choose if it hits", "14 damage of the type you choose if it hits"],
            ["1d6 cold and 2d8 fire", 14, "4 cold and 10 fire damage if it hits", "4 cold and 10 fire damage if it hits"],
            ["1d6 thunder and 2d8", 14, "4 thunder damage and 10 damage of the type you choose", "4 thunder damage and 10 damage of the type you choose"],
            ["1d6 cold and 2d8 fire", 14, "4 cold and 10 fire damage", "4 cold and 10 fire damage"]])

    def test_a_casting_takes_its_slot_and_holds_its_concentration(self):
        got = craft("""const h = hero('wizard', 9, { spells: { known: [], prepared: Object.values(made).map((r) => r.id) } });
          const a = cast(h, made.condition), b = cast(h, made.cantrip), c = cast(h, made.ritual, { ritual: true }), d = cast(h, made.half, { level: 5 });
          say([a.ok, a.hero.concentration, left(h), left(a.hero), b.ok, left(b.hero), c.ok, left(c.hero), d.ok, left(d.hero)]);""")
        self.assertEqual(got[:2], [True, "Slow Clay"])
        full = got[2]
        self.assertEqual([x - y for x, y in zip(full, got[3])], [0, 1, 0, 0, 0])
        self.assertEqual([got[4], got[5], got[6], got[7]], [True, full, True, full])
        self.assertEqual(got[8], True)

    def test_how_many_it_reaches(self):
        got = craft("say([casting.targetsAt(made.buff, 1), casting.targetsAt(made.buff, 3), casting.targetsAt(made.condition, 2), casting.targetsAt(made.condition, 4), casting.targetsAt(made.attack, 2)]);")
        self.assertEqual(got, [2, 4, 1, 3, None])

    def test_its_material_is_its_own(self):
        got = craft("""const r = work.recordOf({ ...work.blankForm(), ...base, ...FORMS.words, m: true, material: 'a blue pearl worth 50+ GP', cost: '50', costName: 'pearl', used: true }, 'own-pearl');
          say([work.spellProblems(r), r.materials, cast(hero('wizard', 9), r).questions, mat.materialsFor ? null : null]);""")
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], [{"names": ["pearl"], "gp": 50, "used": True, "stuff": False}])
        self.assertTrue(got[2], "a spell with a price asks for it")

    def test_every_price_of_a_material_stays(self):
        got = craft("""const r = { ...made.words, components: 'V, M', material: 'a pearl worth 100+ GP and a gold bowl worth 50+ GP', materials: [{ names: ['pearl', 'moon pearl'], gp: 100, used: true, stuff: false, gem: true, what: 'one pearl' },
            { names: ['bowl', 'gold bowl'], gp: 50, used: false, stuff: true }] };
          const f = work.formOf(r); const other = work.recordOf({ ...f, costName: 'opal', cost: '90' }, r.id).materials;
          const from = (id) => work.recordOf({ ...reader.copyForm(spell(id), { numbers: mechanics, effects: {}, materials: mat.materialsFor(spell(id)) }), name: 'Mine' }, 'mine');
          const asked = spells.filter((s) => mat.materialsFor(s).length); const parts = (x) => mat.materialsFor(x).map(({ names, gp, used, stuff, gem, n }) => [names, gp, used, Boolean(stuff), gem, n]);
          say([work.spellProblems(r), work.recordOf(f, r.id).materials, r.materials, other, asked.length, asked.filter((s) => JSON.stringify(parts(s)) !== JSON.stringify(parts(from(s.id)))).map((s) => s.id),
            work.recordOf({ ...f, m: false }, r.id).materials ?? null]);""")
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], got[2])
        self.assertEqual(got[3], [{"names": ["opal"], "gp": 90, "used": True, "stuff": False}, got[2][1]])
        self.assertGreater(got[4], 30)
        self.assertEqual(got[5:], [[], None])

    def test_a_box_that_is_not_shown_does_not_count(self):
        """What was typed for one way of landing is not there for another."""
        got = craft("""const how = (more) => { const r = work.recordOf({ ...work.blankForm(), ...base, name: 'Q', ...more }, 'q'); return [r.how, work.spellProblems(r).map((p) => p.say)]; };
          say([how({ way: 'save', heals: '2d8', temp: '1d4', damage: '3d6', type: 'fire', upHeals: '1d8', upFlat: '5' }), how({ way: 'save', heals: '2d8' }), how({ way: 'save', damage: '3d6', rays: '3', upRays: '1' }),
            how({ way: 'sure', heals: '2d8', upDamage: '1d6', damage2: '1d6', rays: '3', upRays: '1', upHeals: '1d8' }), how({ way: 'save', level: '0', damage: '1d6', growRays: { 5: '2', 11: '', 17: '' } }),
            how({ way: 'sure', level: '0', heals: '1d6', grow: { 5: '2d6', 11: '', 17: '' } })]);""")
        self.assertEqual(got, [[{"save": "dex", "half": True, "damage": [{"dice": "3d6", "type": "fire"}]}, []], [{"save": "dex"}, []],
                               [{"save": "dex", "half": True, "damage": [{"dice": "3d6", "type": None}]}, []],
                               [{"healing": {"dice": "2d8", "addsMod": True}, "up": {"healing": "1d8"}}, []],
                               [{"save": "dex", "half": True, "damage": [{"dice": "1d6", "type": None}]}, []], [{"healing": {"dice": "1d6", "addsMod": True}}, []]])

    def test_healing_with_a_save_is_not_kept(self):
        """The form has no box for it, so a pack may not bring it either."""
        got = craft("say(work.spellProblems({ ...made.heal, how: { ...made.heal.how, save: 'con' } }).map((p) => p.at));")
        self.assertEqual(got, ["how"])

    def test_what_a_bigger_slot_adds_to_the_second_kind(self):
        got = craft("""const f = { ...work.blankForm(), ...base, ...FORMS.half, damage2: '2d8', type2: 'cold', upDamage2: '1d8' }; const r = work.recordOf(f, 'q');
          const bad = (more) => work.spellProblems(work.recordOf({ ...f, ...more }, 'q')).map((p) => p.at);
          say([r.how.up, plan(r, 5).also.dice, work.recordOf(work.formOf(r), 'q').how.up, work.sayCast(r).includes('1d6 thunder and 1d8 cold more damage'), bad({ upDamage2: '1d6' }), bad({ upDamage2: 'x' }), bad({}), r.higherLevel]);""")
        self.assertEqual(got[:7], [{"damage": "1d6", "also": "1d8"}, "4d8", {"damage": "1d6", "also": "1d8"}, True, ["up"], ["up"], []])
        self.assertIn("1d8", got[7])

    def test_an_old_record_is_cast_as_its_words(self):
        got = craft("const r = { ...made.attack }; delete r.how; say([work.howItWorks(r, {}), work.isWorkedOut(r), work.spellProblems(r), work.sayCast(r)]);")
        self.assertEqual(got[:3], [None, False, []])
        self.assertIn("cast as its words", got[3])

    def test_the_book_is_answered_by_the_book(self):
        got = craft("say([work.howItWorks(spell('fireball'), mechanics).damage, work.howItWorks(spell('fireball'), null)]);")
        self.assertEqual(got, ["8d6", None])

    def test_what_a_casting_does_is_said(self):
        got = craft("say(Object.fromEntries(Object.entries(made).map(([k, r]) => [k, work.sayCast(r)])));")
        self.assertEqual(got["half"], "It takes a level 3 slot. Everyone in a 20-foot sphere makes a Dexterity save, and in a fight the DM is asked for it. "
                                      "A failed save takes 6d6 thunder damage, a made one half. Each slot level above 3 adds 1d6 more damage.")
        self.assertIn("rolls nothing", got["words"])
        self.assertIn("none as a Ritual", got["ritual"])


@unittest.skipUnless(NODE, "node is not installed")
class Stops(unittest.TestCase):
    def test_what_stops_it_is_said(self):
        got = craft("""const bad = (k, more) => work.spellProblems(work.recordOf({ ...work.blankForm(), ...base, ...FORMS[k], ...more }, 'x')).map((p) => p.at);
          say([bad('attack', { name: ' ' }), bad('attack', { level: '' }), bad('attack', { school: '' }), bad('attack', { damage: 'lots' }), bad('attack', { damage: '' }),
            bad('attack', { upDamage: '1d6' }), bad('reaction', { trigger: '' }), bad('buff', { ac: '900' }), bad('condition', { lasts: 'now', concentration: true }),
            bad('attack', { m: true }), bad('attack', { text: '' }), bad('rays', { rays: '40' }), bad('heal', { damage: '1d6' }), bad('buff', { ac: '', die: '' }), bad('attack', { area: '3' }),
            bad('attack', { v: false, s: false }), bad('attack', { feet: '' })]);""")
        want = ["name", "level", "school", "damage", "damage", "up", "time", "lays", "duration", "components", "text", "targets", "how", "lays", "area", "components", "range"]
        for i, at in enumerate(want):
            with self.subTest(i=i, at=at):
                self.assertIn(at, got[i])


@unittest.skipUnless(NODE, "node is not installed")
class Lays(unittest.TestCase):
    """What it leaves on somebody: the page and the server read one record alike."""

    def cases(self):
        made = craft("say(made);")
        out = list(made.values())
        good = made["buff"]
        for change in ({"value": 11}, {"value": True}, {"value": "2"}, {"value": 1.5}):
            r = copy.deepcopy(good)
            r["how"]["lays"]["rules"][0].update(change)
            out.append(r)
        for lays in ({"who": "all"}, {"time": {"rounds": 0}}, {"time": {"rounds": 5, "minutes": 5}}, {"time": {"rest": "long"}}, {"time": None}, {"rules": []},
                     {"rules": "x"}, {"rules": [{"type": "max_hp"}]}, {"rules": [None]}, {"says": "x" * 401}, {"rules": [{"type": "condition", "condition": "Exhaustion"}]},
                     *({"rules": [{"type": "save_bonus", "value": 2, **of}]} for of in ({}, {"abilities": ["dex"]}, {"abilities": []}, {"abilities": ["luck"]}, {"abilities": "dex"}, {"abilities": ["str"] * 7})),
                     {"rules": [{"type": "resistance", "types": ["fire", "cold"]}]}, {"rules": [{"type": "speed_times", "value": 0.5}]},
                     {"rules": [{"type": "ac_bonus", "value": 1}] * 13}):
            r = copy.deepcopy(good)
            r["how"]["lays"].update(lays)
            out.append(r)
        for how in ({"targets": 0}, {"targets": 61}, {"up": {"targets": 11}}, {"words": True}, {"lays": None}):
            r = copy.deepcopy(good)
            r["how"].update(how)
            out.append(r)
        out += [{**good, "level": None}, {**good, "level": 10}, {**good, "name": "x" * 61}, {**good, "name": "  Two   words "}, {**good, "concentration": True}, {**good, "how": None},
                {k: v for k, v in good.items() if k != "how"}]
        return out

    def test_the_page_and_the_server_agree(self):
        import json
        cases = self.cases()
        page = craft(f"say({json.dumps(cases)}.map((r) => work.effectOf(r)));")
        self.assertGreater(sum(1 for x in page if x), 6)
        self.assertGreater(sum(1 for x in page if not x), 15)
        for case, seen in zip(cases, page):
            with self.subTest(name=case.get("name"), how=case.get("how")):
                mine = giving.spell_effect(case)
                self.assertEqual(mine, seen)

    def test_the_server_reads_them_from_the_disk_and_again_when_one_changes(self):
        import json
        made = craft("say(made);")
        was = table.TABLE
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "custom-spells").mkdir()
            try:
                table.TABLE = home / "table"
                file = home / "custom-spells" / "own-buff.json"
                self.assertNotIn("spell:own-buff", giving.catalogue())
                file.write_text(json.dumps(made["buff"]), encoding="utf-8")
                (home / "custom-spells" / "broken.json").write_text("{", encoding="utf-8")
                self.assertEqual(giving.catalogue()["spell:own-buff"]["name"], "Oak Coat")
                self.assertIn("spell:bless" if "spell:bless" in giving._list else next(iter(giving._list)), giving.catalogue())
                file.write_text(json.dumps({**made["buff"], "name": "Oak Coat the Second"}), encoding="utf-8")
                self.assertEqual(giving.catalogue()["spell:own-buff"]["name"], "Oak Coat the Second")
                file.unlink()
                self.assertNotIn("spell:own-buff", giving.catalogue())
            finally:
                table.TABLE = was


@unittest.skipUnless(NODE, "node is not installed")
class Reading(unittest.TestCase):
    def test_the_words_are_read_as_the_books_were(self):
        """readMechanics() is tools/spell_extract.py in the page."""
        import spell_extract
        spells = data("compendium/spells.json")
        page = craft("say(spells.map((s) => reader.readMechanics(s)));")
        for s, mine in zip(spells, page):
            want = spell_extract.extract(s)
            want = want if isinstance(want, dict) else vars(want)
            import json
            want = json.loads(json.dumps(want))
            for key, value in mine.items():
                if key in want:
                    with self.subTest(spell=s["id"], key=key):
                        self.assertEqual(value, want[key])

    def test_a_block_of_2024(self):
        got = craft("""const { form, look } = reader.readSpell(`Copper Rain
Level 3 Evocation (Sorcerer, Wizard)
Casting Time: Action
Range: 120 feet
Components: V, S, M (a copper
penny)
Duration: Instantaneous

Hot metal falls in a 20-foot-radius Sphere. Each creature there makes a Dexterity saving
throw, taking 7d6 Fire damage on a failed save or half as much damage on a successful one.

Using a Higher-Level Spell Slot. The damage increases by 1d6 for each spell slot level above 3.`);
          const r = work.recordOf(form, 'x'); say([r, look, work.spellProblems(r)]);""")
        r, look, wrong = got
        self.assertEqual(wrong, [])
        self.assertEqual([r["name"], r["level"], r["school"], r["classes"], r["range"], r["components"], r["material"]],
                         ["Copper Rain", 3, "Evocation", ["Sorcerer", "Wizard"], "120 feet", "V, S, M", "a copper penny"])
        self.assertEqual(r["how"], {"save": "dex", "half": True, "damage": [{"dice": "7d6", "type": "fire"}], "area": {"size": 20, "shape": "sphere"}, "up": {"damage": "1d6"}})
        self.assertTrue(r["text"].startswith("Hot metal") and "saving throw" in r["text"])
        self.assertIn("how", look)
        self.assertEqual(r["look"], look)

    def test_a_block_of_2014(self):
        got = craft("""const { form } = reader.readSpell(`Moss Bed
2nd-level conjuration (ritual)
Casting Time: 1 action
Range: Touch
Components: V, S
Duration: Concentration, up to 1 hour
The ground is soft.

At Higher Levels. It is softer.`);
          const r = work.recordOf(form, 'x'); say([r, work.spellProblems(r)]);""")
        r, wrong = got
        self.assertEqual(wrong, [])
        self.assertEqual([r["level"], r["school"], r["ritual"], r["concentration"], r["duration"], r["text"], r["higherLevel"], r["how"]],
                         [2, "Conjuration", True, True, "Concentration, up to 1 hour", "The ground is soft.", "It is softer.", {"words": True}])

    def test_what_a_spell_that_is_over_at_once_leaves_behind(self):
        got = craft("""const f = { ...work.blankForm(), ...base, ...FORMS.condition, lasts: 'now', concentration: false };
          const at = (ends) => { const r = work.recordOf({ ...f, ends }, 'x'); return [work.spellProblems(r).map((p) => p.at), r.how.lays.time]; };
          say(['spell', 'save', 'minute', 'hour', 'day', 'end'].map(at));""")
        self.assertEqual(got, [[["lays"], {}], [[], {"rounds": 10}], [[], {"rounds": 10}], [[], {"minutes": 60}], [[], {"minutes": 1440}], [[], {"turn": "end", "of": "giver"}]])

    def test_a_copy_of_a_book_spell_casts_as_the_book_does(self):
        """Every spell, at its own level and two above. Where the book's entry has
        nothing to roll and what it lays is known, the copy may ask for the save."""
        got = craft("""const fx = (await read('effects.json')).effects; const d = sheet(hero('wizard', 9)); const out = [];
          const pick = (p) => p && { kind: p.kind, times: p.times, dice: p.dice, type: p.type, also: p.also ? [p.also.dice, p.also.type] : null, save: p.save, half: p.half };
          for (const s of spells) { const f = reader.copyForm(s, { numbers: mechanics, effects: fx, materials: mat.materialsFor(s) }); f.name = 'Mine';
            const r = work.recordOf(f, 'mine'); const wrong = work.spellProblems(r).map((p) => p.say);
            for (const slot of new Set([s.level, s.level && Math.min(9, s.level + 2)])) { const a = pick(sc.planSpell(s, mechanics[s.id], d, { slotLevel: slot })), b = pick(plan(r, slot));
              if (wrong.length || (JSON.stringify(a) !== JSON.stringify(b) && !(a === null && b.save && !b.dice))) out.push([s.id, slot, a, b, wrong]); } }
          say([out, spells.length]);""")
        self.assertEqual(got, [[], 339])

    def test_pasted_words_keep_the_half(self):
        got = craft("""const block = (s) => `${s.name}\\nLevel ${s.level || 1} ${s.school} (Wizard)\\nCasting Time: ${s.castingTime}\\nRange: ${s.range}\\nComponents: V, S\\nDuration: ${s.duration.split('\\n')[0]}\\n\\n${s.text}`;
          const d = sheet(hero('wizard', 9));
          const lost = spells.filter((s) => { const p = sc.planSpell(s, mechanics[s.id], d, {}); return p?.kind === 'save' && p.dice && p.half; }).filter((s) => !reader.readSpell(block(s)).form.half).map((s) => s.id);
          const old = reader.readSpell('Grey Wave\\n3rd-level evocation\\nCasting Time: 1 action\\nRange: 60 feet\\nComponents: V, S\\nDuration: Instantaneous\\nEach creature makes a Dexterity saving throw. It takes 8d6 cold damage on a failed save. On a successful save, the creature takes half as much damage and is not moved.').form.half;
          const none = reader.readSpell('Grey Wave\\n3rd-level evocation\\nCasting Time: 1 action\\nRange: 60 feet\\nComponents: V, S\\nDuration: Instantaneous\\nEach creature makes a Dexterity saving throw or takes 8d6 cold damage.').form.half;
          say([lost, old, none]);""")
        self.assertEqual(got, [[], True, False])

    def test_a_cantrip_of_2014_grows(self):
        got = craft("""const head = 'Tin Ray\\nEvocation cantrip\\nCasting Time: 1 action\\nRange: 60 feet\\nComponents: V, S\\nDuration: Instantaneous\\n';
          const r = work.recordOf(reader.readSpell(head + "Make a ranged spell attack. On a hit, it takes 1d10 fire damage.\\nThis spell's damage increases by 1d10 when you reach 5th level (2d10), 11th level (3d10),\\nand 17th level (4d10). It lights the way.").form, 'x');
          say([r.how, r.text, r.cantripUpgrade, [4, 5, 17].map((lv) => plan(r, 0, lv).dice)]);""")
        self.assertEqual(got[0]["grows"], {"dice": [[5, "2d10"], [11, "3d10"], [17, "4d10"]]})
        self.assertEqual(got[1], "Make a ranged spell attack. On a hit, it takes 1d10 fire damage. It lights the way.")
        self.assertTrue(got[2].startswith("This spell's damage increases by 1d10"))
        self.assertEqual(got[3], ["1d10", "2d10", "4d10"])


BREW = [
    {"id": "b1", "name": "Circle of Moss", "features": [{"effects": [{"type": "always_prepared_spells", "byLevel": {"3": ["Moss Bed", "Fireball"], "5": ["Oak Coat"]}}]}]},
    {"id": "b2", "name": "Oath of Tin", "features": [{"effects": [{"type": "always_prepared_spells", "byLevel": {"3": ["Moss\u00a0Bed", "Old Fire"]}}]}]},
    {"id": "b3", "name": "No table", "features": []},
]


@unittest.skipUnless(NODE, "node is not installed")
class Shelf(unittest.TestCase):
    def shelf(self, script):
        import json
        return craft(f"const brew = {json.dumps(BREW)}; const all = [...spells, made.buff];" + script)

    def test_what_is_missing_and_who_names_it(self):
        got = self.shelf("say(shelf.missingSpells(brew, all, [made.buff]));")
        self.assertEqual(got, [{"name": "Moss Bed", "by": [{"id": "b1", "name": "Circle of Moss"}, {"id": "b2", "name": "Oath of Tin"}], "count": 2},
                               {"name": "Old Fire", "by": [{"id": "b2", "name": "Oath of Tin"}], "count": 1}])

    def test_another_name_is_kept_and_used(self):
        got = self.shelf("""const { record } = shelf.otherName('Old Fire', 'fireball', all); const rec = [made.buff, record];
          const now = shelf.withNames(brew, rec);
          say([record, shelf.missingSpells(brew, all, rec).map((m) => m.name), now[1].features[0].effects[0].byLevel, now[0] === brew[0], shelf.withNames(now, rec) === now,
            brew[1].features[0].effects[0].byLevel['3'][1], shelf.withNames(brew, [made.buff]) === brew,
            shelf.otherName('Old Fire', 'Nothing Such', all).say, shelf.otherName('Bless', 'Fireball', all).say, shelf.otherName('Bark', 'Oak Coat', [{ ...made.buff, dmOnly: true }]).record.dmOnly]);""")
        self.assertEqual(got[0], {"id": "called-old-fire", "name": "Old Fire", "sameAs": "Fireball", "custom": True})
        self.assertEqual(got[1], ["Moss Bed"])
        self.assertIn("Fireball", got[2]["3"])
        self.assertEqual(got[3:7], [True, True, "Old Fire", True])
        self.assertTrue(got[7] and got[8])
        self.assertTrue(got[9])

    def test_other_names_never_go_round(self):
        """withNames() gives the same list back when there is nothing left to change: the page watches it."""
        got = self.shelf("""const name = (a, b) => ({ id: `called-${a}`, name: a, sameAs: b, custom: true });
          const twice = (...names) => { const one = shelf.withNames(brew, names, all); return [one === brew, shelf.withNames(one, names, all) === one, one[1].features[0].effects[0].byLevel['3'].join()]; };
          say([twice(name('Moss Bed', 'Moss Bed')), twice(name('Old Fire', 'Moss Bed'), name('Moss Bed', 'Old Fire')), twice(name('Old Fire', 'Older Fire'), name('Older Fire', 'Fireball'))]);""")
        self.assertEqual([g[:2] for g in got], [[True, True], [True, True], [False, True]])
        self.assertIn("Fireball", got[2][2])

    def test_a_spell_of_its_own_name_comes_before_another_name(self):
        got = self.shelf("""const names = [{ id: 'called-fireball', name: 'Fireball', sameAs: 'Oak Coat', custom: true }, { id: 'called-moss-bed', name: 'Moss Bed', sameAs: 'Bless', custom: true }];
          const bed = { ...made.words, id: 'moss-bed', name: 'Moss Bed' };
          const at = (r, books) => shelf.withNames(brew, r, books)[0].features[0].effects[0].byLevel['3'];
          say([at(names, all), at([...names, bed], [...all, bed])]);""")
        self.assertEqual(got, [["Bless", "Fireball"], ["Moss Bed", "Fireball"]])

    def test_a_name_that_is_corrected_or_forgotten_is_so_at_once(self):
        got = self.shelf("""const as = (to) => [{ id: 'called-old-fire', name: 'Old Fire', sameAs: to, custom: true }]; const at = (b) => b[1].features[0].effects[0].byLevel['3'][1];
          const one = shelf.withNames(brew, as('Fireball'), all), two = shelf.withNames(one, as('Burning Hands'), all), none = shelf.withNames(two, [], all);
          say([at(one), at(two), at(none), shelf.withNames(none, [], all) === none, none[1] === brew[1]]);""")
        self.assertEqual(got, ["Fireball", "Burning Hands", "Old Fire", True, True])

    def test_one_that_is_left_out_is_asked_for_no_more(self):
        got = self.shelf("""const gone = shelf.leaveOut('Old Fire', all).record; const rec = [made.buff, gone];
          const now = shelf.withNames(brew, rec, all); const at = (b) => b[1].features[0].effects[0].byLevel['3'];
          const fire = { ...made.words, id: 'old-fire', name: 'Old Fire' };
          say([gone, shelf.isName(gone), shelf.missingSpells(brew, all, rec).map((m) => m.name), at(now), shelf.withNames(now, rec, all) === now, now[0] === brew[0], at(brew),
            at(shelf.withNames(now, [], all)), at(shelf.withNames(brew, [...rec, fire], [...all, fire])), shelf.leftOut(rec), shelf.leaveOut('Fireball', all).say, shelf.leaveOut(' ', all).say]);""")
        self.assertEqual(got[0], {"id": "called-old-fire", "name": "Old Fire", "sameAs": "Old Fire", "leftOut": True, "custom": True})
        self.assertEqual(got[1:3], [True, ["Moss Bed"]])
        self.assertNotIn("Old Fire", got[3])
        self.assertEqual(len(got[3]), 1)
        self.assertEqual(got[4:6], [True, True])
        for still in got[6:9]:
            self.assertIn("Old Fire", still, "nothing is saved, it can be asked for again, and a spell of that name comes first")
        self.assertEqual(got[9], ["Old Fire"])
        self.assertTrue(got[10] and got[11])

    def test_one_that_is_left_out_goes_along_in_a_pack(self):
        got = self.shelf("""const gone = shelf.leaveOut('Old Fire', all).record; const { rows } = shelf.readPack(JSON.stringify(shelf.packFile([made.attack, gone])));
          const look = (own, r = rows) => shelf.lookAtPack(r, { books: spells, own }).map((x) => [x.state, x.record.leftOut === true]);
          say([look([]), look([gone]), look([{ id: 'called-old-fire', name: 'Old Fire', sameAs: 'Fireball', custom: true }]), look([], [{ ...gone, name: 'Fireball' }, { ...gone, evil: 1 }])]);""")
        self.assertEqual(got, [[["new", False], ["new", True]], [["new", False], ["same", True]], [["new", False], ["differs", True]], [["no", False], ["new", True]]])

    def test_whether_it_comes_again_is_kept_only_where_it_can(self):
        got = self.shelf("""const f = { ...work.blankForm(), ...base, ...FORMS.half, lasts: 'minutes', lastsN: '1' };
          const how = (more) => work.recordOf({ ...f, ...more }).how;
          const yes = work.recordOf({ ...f, again: 'yes' });
          say([how({ again: 'yes' }).again, how({ again: 'no' }).again, 'again' in how({}), 'again' in how({ again: 'yes', lasts: 'now' }), 'again' in how({ again: 'yes', damage: '' }),
            work.formOf(yes).again, work.formOf(work.recordOf({ ...f, again: 'no' })).again, work.formOf(work.recordOf(f)).again,
            work.spellProblems(yes).length, work.spellProblems({ ...yes, how: { ...yes.how, again: 'yes' } }).map((p) => p.at), work.mechanicsOf(yes).damage]);""")
        self.assertEqual(got, [True, False, False, False, False, "yes", "no", "", 0, ["how"], "6d6"])

    def test_a_cantrip_whose_rays_grow_starts_with_its_first(self):
        got = self.shelf("""const blast = spells.find((s) => s.id === 'eldritch-blast');
          const how = work.howFrom(mechanics[blast.id]);
          say([how.rays ?? 1, how.grows.rays, work.mechanicsOf({ ...blast, how }).beamsByLevel]);""")
        self.assertEqual(got, [1, [[5, 2], [11, 3], [17, 4]], [[1, 1], [5, 2], [11, 3], [17, 4]]])

    def test_a_spell_a_reader_of_pdfs_found_fills_the_form_from_its_record(self):
        got = self.shelf("""const rec = { id: 'salt-ward', name: 'Salt Ward', level: 3, school: 'Abjuration', classes: ['Cleric', 'Ranger'], castingTime: 'Action', range: '60 feet',
            components: 'V, S, M', material: 'a diamond worth 300+ GP, which the spell consumes', duration: 'Concentration, up to 1 minute', concentration: true, ritual: false,
            text: 'Each creature in a 20-foot-radius Sphere makes a Constitution saving throw, taking 4d8 Cold damage on a failed save or half as much damage on a successful one.',
            higherLevel: 'The damage increases by 1d8 for each spell slot level above 3.', cantripUpgrade: null, source: { document: 'weir', page: 7 }, custom: true };
          const f = reader.recordForm(rec, ['classes', 'school']);
          const back = work.recordOf(f);
          const bare = reader.recordForm({ ...rec, text: '' });
          say([[f.name, f.level, f.school, f.classes, f.material, f.cost, f.used, f.source, f.lasts, f.concentration], [f.way, f.save, f.half, f.damage, f.type, f.area, f.upDamage],
            f.look, work.spellProblems(back), back.how, [bare.way, bare.look], reader.recordForm({ ...rec, how: { words: true } }).look,
            reader.sourceLine('A book'), reader.sourceLine(null)]);""")
        self.assertEqual(got[0], ["Salt Ward", "3", "Abjuration", ["Cleric", "Ranger"], "a diamond worth 300+ GP, which the spell consumes", "300", True, "weir, page 7", "minutes", True])
        self.assertEqual(got[1], ["save", "con", True, "4d8", "cold", "20", "1d8"])
        self.assertEqual((got[2], got[3]), (["classes", "school", "how", "up"], []))
        self.assertEqual(got[4], {"save": "con", "half": True, "damage": [{"dice": "4d8", "type": "cold"}], "area": {"size": 20, "shape": "sphere"}, "up": {"damage": "1d8"}})
        self.assertEqual(got[5:], [["", ["how"]], [], "A book", ""])

    def test_a_pack_goes_out_and_comes_in(self):
        got = self.shelf("""const text = JSON.stringify(shelf.packFile([made.attack, made.half, made.buff]));
          const back = shelf.readPack(text);
          const own = [made.attack, { ...made.half, text: 'Mine says this.' }];
          say([back.rows.length, shelf.lookAtPack(back.rows, { books: spells, own }).map((r) => [r.record.id, r.state]),
            transfer.readFile(text).error ?? null, shelf.readPack('{').error, shelf.readPack('[]').error]);""")
        self.assertEqual(got[0], 3)
        self.assertEqual(got[1], [["own-attack", "same"], ["own-half", "differs"], ["own-buff", "new"]])
        self.assertIsNone(got[2])
        self.assertTrue(got[3] and got[4])

    def test_what_a_pack_may_not_bring(self):
        got = self.shelf("""const rows = [{ ...made.attack, name: 'Fireball' }, made.attack, { ...made.attack, id: 'twice' }, { ...made.buff, level: 12 }, { name: '' },
            { ...made.rays, id: '../up' }, { ...made.heal, id: 'fireball' }, { ...made.area, evil: 1 }, { name: 'Else', sameAs: 'Nowhere' }];
          say(shelf.lookAtPack(rows, { books: spells, own: [] }).map((r) => [r.state, r.record.id, 'evil' in r.record]));""")
        self.assertEqual([g[0] for g in got], ["no", "new", "no", "no", "no", "new", "new", "new", "no"])
        self.assertEqual([got[5][1], got[6][1]], ["three-needles", "warm-soup"])
        self.assertFalse(got[7][2])

    def test_two_of_one_id_in_a_pack_are_both_kept(self):
        got = self.shelf("""const same = (r) => ({ ...r, id: 'same' });
          say(shelf.lookAtPack([same(made.buff), same(made.area), same(made.heal), { ...made.temp, id: 'warm-soup' }, { ...made.rays, id: 'oak-coat' }], { books: spells, own: [] }).map((r) => [r.state, r.record.id]));""")
        self.assertEqual([g[0] for g in got], ["new"] * 5)
        self.assertEqual(len({g[1] for g in got}), 5, got)

    def test_other_names_in_a_pack(self):
        got = self.shelf("""const n = (name, sameAs) => ({ id: 'z', name, sameAs });
          const own = [made.area, { id: 'called-old-soup', name: 'Old Soup', sameAs: 'Bless', custom: true }];
          const rows = [n('Fireball', 'Oak Coat'), n('Y', 'Y'), n('Oak Coat', 'Oak Coat'), n('Ash Fan', 'Bless'), n('Oak Coat', 'Bless'), n('Bark', 'Oak Coat'), n('Bark', 'Bless'), n('Twelve', 'Too High'),
            { ...made.buff, dmOnly: true }, { ...made.heal, name: 'Old Soup' }, { ...made.half, name: 'Too High', level: 12 }];
          say(shelf.lookAtPack(rows, { books: spells, own }).map((r) => [r.state, r.record.dmOnly === true, r.say, r.note || '']));""")
        self.assertEqual([g[0] for g in got], ["no", "no", "no", "no", "no", "new", "no", "no", "new", "new", "no"])
        self.assertTrue(got[5][1], "the name of a spell the players do not see is kept from them too")
        self.assertIn("players", got[8][3])
        self.assertIn("Bless", got[9][3])

    def test_a_pack_does_not_hide_or_show_what_is_there(self):
        got = self.shelf("""const look = (r, had) => { const [x] = shelf.lookAtPack([r], { books: spells, own: [had] }); return [x.state, x.record.dmOnly === true, x.note || '']; };
          const changed = { ...made.half, text: 'Other words.' };
          say([look({ ...changed, dmOnly: true }, made.half), look(changed, { ...made.half, dmOnly: true }), look({ ...made.half, dmOnly: true }, made.half)]);""")
        self.assertEqual([g[:2] for g in got], [["differs", False], ["differs", True], ["same", False]])
        self.assertTrue(got[0][2] and got[1][2])

    def test_a_record_that_would_break_the_form(self):
        """What a pack brings can be opened by "Change", or it is not taken."""
        got = self.shelf("""const bad = [{ look: 5 }, { look: ['how', 'evil', 7] }, { look: 'how' }, { source: { a: 1 } }, { material: { a: 1 } }, { how: { ...made.attack.how, summons: 4 } },
            { how: { ...made.buff.how, lays: { ...made.buff.how.lays, says: { a: 1 } } } }, { materials: [{ names: ['x'], gp: 1, what: {} }], components: 'V, M', material: 'x' }];
          say(bad.map((more) => { const [x] = shelf.lookAtPack([{ ...made.attack, ...more }], { books: spells, own: [] }); if (x.state !== 'no') work.recordOf(work.formOf(x.record)); return [x.state, x.record.look ?? null]; }).concat([work.formOf({ ...made.attack, look: 5 }).look]));""")
        self.assertEqual([g[0] for g in got[:8]], ["new", "new", "new", "no", "no", "no", "no", "no"])
        self.assertEqual([g[1] for g in got[:3]], [None, ["how"], None])
        self.assertEqual(got[8], [])


COAT = {"id": "oak-coat", "name": "Oak Coat", "level": 1, "school": "Abjuration", "classes": [], "castingTime": "Action", "range": "Touch", "components": "V",
        "material": None, "duration": "1 hour", "concentration": False, "ritual": False, "text": "Bark.", "custom": True,
        "how": {"targets": 2, "up": {"targets": 1},
                "lays": {"who": "friend", "ends": "spell", "time": {"minutes": 60}, "says": "+2 AC.", "rules": [{"type": "ac_bonus", "value": 2}]}}}


class AtTheTable(v37.Table):
    """The server itself: who gets a made spell to see, and what it lays on somebody."""

    def test_one_that_is_kept_back_is_not_there_for_a_player(self):
        ann = self.seats["ann"]
        self.sandbox.write_record("custom-spells", "oak-coat", {**COAT, "dmOnly": True})
        self.assertEqual(self.call("GET", "/api/custom-spells", token=ann), (200, []))
        self.assertEqual(self.call("GET", "/api/custom-spells/oak-coat", token=ann)[0], 404)
        self.assertEqual([r["id"] for r in self.call("GET", "/api/custom-spells", token=self.dm)[1]], ["oak-coat"])
        self.give("ann", "spell:oak-coat", "bob", want=404)
        self.assertEqual(self.on("bob"), [])

    def test_the_name_of_one_that_is_kept_back_tells_a_player_nothing(self):
        """Concentrating on a name is the player's to write. Its key and its time are not theirs to be told."""
        held = {**COAT, "concentration": True, "duration": "Concentration, up to 1 hour"}
        self.sandbox.write_record("custom-spells", "oak-coat", {**held, "dmOnly": True})
        self.change("ann", concentration="Oak Coat", concentrationId="g-1", concentrationClock=None)
        self.assertNotIn("concentrationClock", self.disk("characters", "ann"))
        self.assertNotIn("spell:oak-coat", self.call("GET", "/api/characters/ann", token=self.seats["ann"])[1].__repr__())
        # One that everybody sees keeps its clock, and one the DM laid from this hero keeps it too.
        self.sandbox.write_record("custom-spells", "oak-coat", held)
        self.change("ann", concentration="Oak Coat", concentrationId="g-2", concentrationClock=None)
        self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["key"], "spell:oak-coat")
        self.sandbox.write_record("custom-spells", "oak-coat", {**held, "dmOnly": True})
        self.change("ann", concentration="Oak Coat", concentrationId="g-3", concentrationClock=None)
        self.assertNotIn("concentrationClock", self.disk("characters", "ann"))
        self.give("ann", "spell:oak-coat", "bob", token=self.dm, level=1)
        self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["key"], "spell:oak-coat")
        self.change("ann", inspiration=True)
        self.assertEqual(self.disk("characters", "ann")["concentrationClock"]["key"], "spell:oak-coat")

    def test_a_player_makes_none(self):
        ann = self.seats["ann"]
        self.assertEqual(self.call("PUT", "/api/custom-spells/oak-coat", COAT, ann)[0], 403)
        self.assertEqual(self.call("PUT", "/api/custom-spells/oak-coat", COAT, self.dm)[0], 200)
        self.assertEqual(self.call("PUT", "/api/custom-spells/oak-coat", {**COAT, "name": "Mine"}, ann)[0], 403)
        self.assertEqual(self.call("DELETE", "/api/custom-spells/oak-coat", token=ann)[0], 403)

    def test_what_it_lays_is_given_and_counted(self):
        self.sandbox.write_record("custom-spells", "oak-coat", COAT)
        self.fight()
        self.give("ann", "spell:oak-coat", "bob", "cid", level=1)
        self.assertEqual((self.on("bob"), self.on("cid")), (["Oak Coat"], ["Oak Coat"]))
        one = self.disk("characters", "bob")["effects"][0]
        self.assertEqual((one["rules"], one["from"]["hero"]), ([{"type": "ac_bonus", "value": 2}], "ann"))
        self.assertGreaterEqual(self.call("POST", "/api/give", {"act": "act-too-many", "do": "give", "key": "spell:oak-coat", "by": "ann", "level": 1,
                                "to": [{"hero": h} for h in ("ann", "bob", "cid")]}, self.seats["ann"])[0], 400)


if __name__ == "__main__":
    unittest.main()
