"""The three commands of a phone: what fills them, and that a pin never moves."""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask

START = """
const { derive } = await import(app + 'core/derive.js');
const { makeCharacter } = await import(app + 'sim/campaign.js');
const m = await import(app + 'core/commands.js');
const equipment = await read('compendium/equipment.json');
const sources = { equipment, classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'),
  backgrounds: await read('compendium/backgrounds.json'), species: await read('compendium/species.json'), feats: await read('compendium/feats.json'), homebrew: [] };
const book = await read('compendium/spells.json');
const spellsOf = (ids) => ids.map((id) => book.find((s) => s.id === id));
const weapon = (id) => { const w = equipment.weapons.find((x) => x.id === id); return { id: w.id, name: w.name, kind: 'weapon', qty: 1, equipped: true }; };
const wizard = (used = {}) => derive({ ...makeCharacter('wizard', null, 5, sources), inventory: [weapon('dagger')],
  spells: { known: ['fire-bolt', 'light'], prepared: ['magic-missile', 'shield', 'fireball', 'misty-step'], slotsUsed: {} }, slotState: used }, sources);
const HIS = spellsOf(['fire-bolt', 'light', 'magic-missile', 'shield', 'fireball', 'misty-step']);
const names = (three) => three.map((c) => c && c.name);
const say = (x) => console.log(JSON.stringify(x));
"""


@unittest.skipUnless(NODE, "Node is not installed")
class Commands(unittest.TestCase):
    def test_an_empty_place_is_filled_by_what_the_hero_is(self):
        got = ask(START + """
          const fighter = derive({ ...makeCharacter('fighter', null, 3, sources), inventory: [weapon('longsword'), weapon('dagger')] }, sources);
          const barbarian = derive({ ...makeCharacter('barbarian', null, 3, sources), inventory: [weapon('greataxe')] }, sources);
          say({ wizard: names(m.threeOf(null, wizard(), m.commandsOf(wizard(), HIS))), fighter: names(m.threeOf([], fighter, m.commandsOf(fighter))),
            barbarian: names(m.threeOf([], barbarian, m.commandsOf(barbarian))), nobody: m.threeOf(null, { classes: [] }, []) });""")
        self.assertEqual(got["wizard"][:2], ["Fireball", "Fire Bolt"])
        self.assertEqual(got["fighter"][0], "Longsword")
        self.assertEqual(got["barbarian"][:2], ["Greataxe", "Rage"])
        self.assertEqual(got["nobody"], [None, None, None])

    def test_a_spent_slot_moves_nothing_and_says_why(self):
        got = ask(START + """
          const [fresh, spent] = [wizard(), wizard({ 1: 4, 2: 3, 3: 2 })];
          const of = (d, pins) => m.threeOf(pins, d, m.commandsOf(d, HIS));
          say({ fresh: names(of(fresh)), spent: names(of(spent)), off: of(spent).map((c) => c.off), pinned: names(of(spent, ['', '', 'spell:fireball'])), why: of(spent, ['', '', 'spell:fireball'])[2].off });""")
        self.assertEqual(got["fresh"], got["spent"], "nothing moves when a slot is spent")
        self.assertEqual(got["off"][:2], ["No slot left", None])
        self.assertEqual((got["pinned"][2], got["why"]), ("Fireball", "No slot left"))

    def test_a_pin_keeps_its_place_whatever_happens_to_the_rest(self):
        got = ask(START + """
          const d = wizard();
          const all = m.commandsOf(d, HIS);
          const pins = ['', 'atk:Dagger', 'spell:shield'];
          const before = m.threeOf(pins, d, all);
          const without = m.threeOf(pins, d, all.filter((c) => c.key !== 'spell:shield'));
          say({ before: names(before), mine: before.map((c) => Boolean(c.pinned)), without: names(without), gone: without[2].kind, off: without[2].off,
            twice: new Set(names(before)).size, junk: names(m.threeOf([7, null, { a: 1 }, 'x', 'y'], d, all)), plain: names(m.threeOf(null, d, all)) });""")
        self.assertEqual(got["before"], ["Fireball", "Dagger", "Shield"])
        self.assertEqual(got["mine"], [False, True, True])
        self.assertEqual((got["without"], got["gone"], got["off"]), (got["before"], "gone", "Not ready now"))
        self.assertEqual(got["twice"], 3, "what is pinned is not filled in a second time")
        self.assertEqual(got["junk"], got["plain"], "what is no pin is no pin")

    def test_pinning_moves_only_what_is_asked(self):
        got = ask(START + """
          say([m.pinAt(null, 2, 'a'), m.pinAt(['a', 'b', 'c'], 0, 'c'), m.pinAt(['a', 'b'], 1, null), m.pinAt(['a'], 0, null), m.pinAt(['a', 'b', 'c'], 1, 'b')]);""")
        self.assertEqual(got, [["", "", "a"], ["c", "b"], ["a"], [], ["a", "b", "c"]])

    def test_every_key_is_one_command_and_a_ritual_is_no_way_out_of_empty_slots(self):
        got = ask(START + """
          const d = wizard({ 1: 4, 2: 3, 3: 2 });
          const detect = book.find((s) => s.id === 'detect-magic');
          const out = {};
          for (const cls of sources.classes) for (const level of [1, 5, 20]) {
            const h = derive({ ...makeCharacter(cls.id, null, level, sources), inventory: equipment.weapons.map((w) => weapon(w.id)) }, sources);
            const all = m.commandsOf(h, book.slice(0, 80));
            if (new Set(all.map((c) => c.key)).size !== all.length || all.some((c) => !c.name || !c.ways)) out[`${cls.id} ${level}`] = 'bad';
            const three = m.threeOf(null, h, all);
            if (three.some((c) => !c) || new Set(three.map((c) => c.key)).size !== 3) out[`${cls.id} ${level}`] = names(three);
          }
          say({ out, detect: m.commandsOf({ ...d, spellcasting: { ...d.spellcasting, prepared: [...d.spellcasting.prepared, 'detect-magic'] } }, [detect]).find((c) => c.key === 'spell:detect-magic') });""")
        self.assertEqual(got["out"], {})
        self.assertEqual(got["detect"]["off"], "No slot left")

    def test_the_area_is_read_from_the_spell_s_own_words(self):
        got = ask(START + """
          say(Object.fromEntries(['fireball', 'burning-hands', 'lightning-bolt', 'thunderwave', 'fire-bolt'].map((id) => [id, m.areaOf(book.find((s) => s.id === id))])));""")
        self.assertEqual(got, {"fireball": "Sphere, 20 feet", "burning-hands": "Cone, 15 feet", "lightning-bolt": "Line, 100 feet", "thunderwave": "Cube, 15 feet", "fire-bolt": None})


if __name__ == "__main__":
    unittest.main()
