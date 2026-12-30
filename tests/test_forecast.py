"""What a command promises before the dice fall is what the dice then do.

Every attack of every class and every spell the app rolls goes through both the
forecast and the roll. The dice are laid by hand, face by face, so the chance is
counted out from the real roll and not from the sum the forecast used.
"""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask, data

START = """
const acts = await import(app + 'core/heroacts.js');
const casts = await import(app + 'core/spellcast.js');
const fc = await import(app + 'core/forecast.js');
const { derive } = await import(app + 'core/derive.js');
const { makeCharacter } = await import(app + 'sim/campaign.js');
const equipment = await read('compendium/equipment.json');
const sources = { equipment, classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'),
  backgrounds: await read('compendium/backgrounds.json'), species: await read('compendium/species.json'), feats: await read('compendium/feats.json'), homebrew: [] };
const mech = (await read('spell-mechanics.json')).mechanics;
const spells = await read('compendium/spells.json');
const say = (x) => console.log(JSON.stringify(x));
// The d20s as they are laid, and after them every die at its least or its most.
const laid = (faces, most) => { const left = [...faces]; return { die: (sides) => (sides === 20 && left.length ? left.shift() : most ? sides : 1) }; };
const near = (a, b) => Math.abs(a - b) < 1e-9;
const bad = [];
let seen = 0;
const check = (ok, ...what) => { seen += 1; if (!ok && bad.length < 12) bad.push(what); };
const LEANS = [{}, { advantage: true }, { disadvantage: true }, { advantage: true, disadvantage: true }];

/** One attack roll, laid out: `swing(rng, target)` is the real one. */
function held(name, f, swing) {
  const two = fc.leanOf(f.toHit) !== 0;
  for (const ac of [5, 12, 17, 24, 31]) {
    let hits = 0; let all = 0;
    for (let a = 1; a <= 20; a += 1) for (let b = 1; b <= (two ? 20 : 1); b += 1) { all += 1; if (swing(laid(two ? [a, b] : [a], false), ac)) hits += 1; }
    if (!f.toHit.dice.length) check(near(hits / all, fc.landsOn(f.toHit, ac)), name, 'chance on', ac, hits / all, fc.landsOn(f.toHit, ac));
  }
}
"""

ATTACKS = START + """
const names = new Set();
const EVERY = [...equipment.weapons].map((w) => ({ id: w.id, name: w.name, kind: 'weapon', qty: 1, equipped: true }));
for (const cls of sources.classes) for (const level of [1, 5, 11, 20]) {
  const made = makeCharacter(cls.id, null, level, sources);
  for (const inventory of [made.inventory || [], EVERY.slice(0, 12), EVERY.slice(12, 24), EVERY.slice(24)]) {
    const d = derive({ ...made, inventory }, sources);
    for (const atk of d.attacks) names.add(atk.name);
    for (const atk of d.attacks) for (const lean of LEANS) for (const crits of ['double', 'most', 'all', 'none']) {
      const ride = acts.extrasFor(d).filter((x) => x.fits(atk));
      const how = { ...lean, crits, extraDamage: acts.asDamage(atk, ride), flank: level === 5 ? { plus: 2, words: '+2' } : null };
      const f = fc.forecastAttack(atk, d, how);
      const name = `${cls.id} ${level} ${atk.name}`;
      const two = fc.leanOf(f.toHit) !== 0 ? 2 : 1;
      const at = (face, most) => acts.rollAttack(atk, d, { ...how, rng: laid(Array(two).fill(face), most) });
      check(at(10, false).roll.total === 10 + f.toHit.mod, name, 'to hit', at(10, false).roll.total, f.toHit.mod);
      check(at(10, false).total === f.damage.min && at(10, true).total === f.damage.max, name, 'damage', at(10, false).total, at(10, true).total, f.damage);
      check(at(20, false).total === f.crit.min && at(20, true).total === f.crit.max, name, crits, 'crit', at(20, false).total, at(20, true).total, f.crit);
      check(at(f.toHit.critFrom, false).crit && !(f.toHit.critFrom > 2 && at(f.toHit.critFrom - 1, false).crit), name, 'crit from', f.toHit.critFrom);
      if (crits === 'double') held(name, f, (rng, ac) => acts.rollAttack(atk, d, { ...how, rng, target: { ac, name: 'x' } }).hit);
    }
  }
}
say({ seen, bad, names: [...names] });
"""

SPELLS = START + """
const kinds = {};
for (const cls of sources.classes) for (const level of [1, 5, 11, 20]) {
  const d = derive(makeCharacter(cls.id, null, level, sources), sources);
  if (!d.spellcasting) continue;
  for (const spell of spells) for (let slot = spell.level; slot <= (spell.level ? 9 : 0); slot += 1) {
    const plan = casts.planSpell(spell, mech[spell.id], d, { slotLevel: slot });
    const f = fc.forecastSpell(plan, d);
    if (!plan) { check(f.kind === 'none' && !f.damage, spell.name, 'nothing is promised'); continue; }
    kinds[plan.kind] = (kinds[plan.kind] || 0) + 1;
    const name = `${cls.id} ${level} ${spell.name} at ${slot}`;
    if (plan.kind === 'attack') {
      for (const lean of LEANS) for (const crits of ['double', 'most']) {
        const g = fc.forecastSpell(plan, d, { ...lean, crits });
        const two = fc.leanOf(g.toHit) !== 0 ? 2 : 1;
        const at = (face, most) => casts.rollSpell({ ...plan, times: 1, then: null }, d, { ...lean, crits, rng: laid(Array(two).fill(face), most) });
        check(at(10, false).rolls[0].total === 10 + g.toHit.mod, name, 'to hit');
        check(at(10, false).sum === g.damage.min && at(10, true).sum === g.damage.max, name, 'damage', at(10, true).sum, g.damage);
        check(at(20, false).sum === g.crit.min && at(20, true).sum === g.crit.max, name, 'crit', at(20, true).sum, g.crit);
      }
    } else if (plan.dice) {
      const at = (most) => casts.rollSpell({ ...plan, then: null }, d, { rng: laid([], most) }).sum;
      check(at(false) === f.damage.min && at(true) === f.damage.max, name, f.kind, at(false), at(true), f.damage);
    } else check(f.damage === null, name, 'no damage');
    if (plan.save) check(f.save === plan.save && f.dc === plan.dc && f.half === Boolean(plan.half), name, 'the save');
    if (plan.then) check(f.then?.damage && f.then.dc === plan.then.dc, name, 'what comes after');
    check(f.times === plan.times, name, 'how many');
  }
}
say({ seen, bad, kinds });
"""


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class ForecastIsTheRoll(unittest.TestCase):
    def test_every_attack(self):
        got = ask(ATTACKS)
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["seen"], 15000)
        weapons = {w["name"] for w in data("compendium/equipment.json")["weapons"]}
        self.assertEqual(weapons - set(got["names"]), set(), "a weapon nobody swung")

    def test_every_spell(self):
        got = ask(SPELLS)
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["seen"], 5000)
        for kind in ("attack", "save", "auto", "healing", "temp"):
            self.assertIn(kind, got["kinds"])

    def test_dice_that_others_add(self):
        """Bless on the d20: every face of every die, laid by hand."""
        got = ask(START + """
const atk = { name: 'Mace', attackBonus: 4, damage: '1d6', damageBonus: 2, damageTypes: ['bludgeoning'],
  dice: [{ from: 'Bless', dice: '1d4' }, { from: 'Bane', dice: '1d6', less: true }] };
const d = { name: 'A', critRange: 19 };
const out = [];
for (const ac of [2, 11, 16, 25, 40]) {
  let hits = 0;
  for (let a = 1; a <= 20; a += 1) for (let b = 1; b <= 4; b += 1) for (let c = 1; c <= 6; c += 1) {
    const left = [a, b, c, 1];
    if (acts.rollAttack(atk, d, { target: { ac }, rng: { die: () => left.shift() ?? 1 } }).hit) hits += 1;
  }
  out.push([hits / 480, fc.landsOn(fc.forecastAttack(atk, d).toHit, ac)]);
}
say(out);""")
        for counted, promised in got:
            self.assertAlmostEqual(counted, promised, delta=1e-9)

    def test_what_a_table_shows_of_a_chance(self):
        got = ask(START + """
say({ numbers: fc.shown(0.6512, 8, 'numbers'), words: [0.9, 0.65, 0.5, 0.35, 0.1].map((p) => fc.shown(p, 8, 'words')),
  hidden: fc.shown(0.65, 8, 'hidden'), said: [fc.oddsSay(fc.shown(0.65, 8, 'numbers')), fc.oddsSay({ word: 'Even' }), fc.oddsSay(null)] });""")
        self.assertEqual(got["numbers"], {"p": 0.65, "need": 8})
        self.assertEqual([x["word"] for x in got["words"]], ["Likely", "Likely", "Even", "Unlikely", "Unlikely"])
        self.assertTrue(all(list(x) == ["word"] for x in got["words"]), "a word carries no figure")
        self.assertIsNone(got["hidden"])
        self.assertEqual(got["said"], [{"big": "65%", "small": "likely, 8 or more on the die"}, {"big": "Even", "small": ""}, None])


if __name__ == "__main__":
    unittest.main()
