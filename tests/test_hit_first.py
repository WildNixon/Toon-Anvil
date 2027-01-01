"""The hit first, then the damage: two presses, on a phone and on the DM's screen."""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask

CORE = """const T = await import(app + 'core/twostep.js'), F = await import(app + 'core/fight.js'), E = await import(app + 'core/engine.js'), L = await import(app + 'core/tablerules.js');
  const say = (x) => console.log(JSON.stringify(x)); const fight = { started: true, fightId: 'f', struck: [] }; const ts = new Date().toISOString();
  const die = (face) => ({ die: (s) => (s === 20 ? face : 3) }); const blow = (face) => E.resolveAttack({ name: 'Sword', attackBonus: 5, damage: '1d8', damageBonus: 3, damageTypes: ['slashing'] }, { rng: die(face) });
  const ev = (id, type, payload, who = 'h') => ({ id, type, ts, fightId: 'f', characterId: who, payload });"""


@unittest.skipUnless(NODE, "needs node")
class TwoSteps(unittest.TestCase):
    def test_the_damage_is_not_in_the_first_line(self):
        got = ask(CORE + """const a = blow(12), one = blow(1), crit = blow(20);
          say([T.holdBlow(a.events).map((x) => x.payload), T.holdBlow(one.events)[0].payload.waits ?? null, T.holdBlow(crit.events).map((x) => x.payload.damage ?? null),
            T.typedParts(a.damageParts, 9), T.hitFirst(null)])""")
        self.assertTrue(got[0][0]["waits"])
        self.assertEqual(got[0][0]["total"], 17)
        self.assertNotIn("damage", got[0][0])
        self.assertNotIn("parts", got[0][0])
        self.assertEqual(got[1:], [None, [None, None], [{"amount": 9, "type": "slashing"}], True])

    def test_the_dm_hears_the_roll_then_the_damage_or_the_miss(self):
        got = ask(CORE + """const a = blow(12); const first = ev('a', 'attack', T.holdBlow(a.events)[0].payload);
          const second = ev('b', 'attack_damage', T.blowPayload('Sword', 'a', 0, a.damageParts)); const missed = ev('c', 'attack_damage', T.blowPayload('Sword', 'a', 0, null));
          const show = (list) => F.openHits(list, fight).map((h) => [h.id, h.total, Boolean(h.waits), h.parts]);
          const ray = T.holdHits({ line: 'x', hits: [{ total: 15, nat: 9, crit: false, parts: [{ amount: 4, type: 'fire' }] }, { total: 8, nat: 2, crit: false, parts: [{ amount: 6, type: 'fire' }] }] });
          const cast = ev('s', 'spell_cast', { spell: 'Scorching Ray', hits: ray.hits });
          say([show([first]), show([first, second]), show([first, missed]), show([first, { ...second, characterId: 'other' }]), ray.line,
            show([cast, ev('d', 'attack_damage', T.blowPayload('Ray', 's', 1, [{ amount: 6, type: 'fire' }]))])])""")
        self.assertEqual(got[0], [["a", 17, True, []]])
        self.assertEqual(got[1], [["a", 17, False, [{"amount": 6, "type": "slashing"}]]])
        self.assertEqual(got[2], [])
        self.assertEqual(got[3], got[0], "somebody else's word does not count")
        self.assertEqual(got[4], "15 to hit, 8 to hit")
        self.assertEqual(got[5], [["s:0", 15, True, []], ["s:1", 8, False, [{"amount": 6, "type": "fire"}]]])


if __name__ == "__main__":
    unittest.main()
