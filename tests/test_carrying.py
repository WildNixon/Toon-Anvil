"""Carrying by steps: where a load begins to slow a hero, how much, and who is told."""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask, data
from tests.test_rule_layer import SHEETS

BOOK = {"first": "third", "firstBy": 10, "second": "twothirds", "secondBy": 20, "harder": True}
# Kim has Strength 10, so the most is 150 pounds, and in these tests wears nothing.
LOAD = SHEETS + """
const at = (lb, more = {}) => ({ ...kim, species: 'human', background: null, abilities: { ...kim.abilities, str: 10 }, inventory: [{ id: 'l', name: 'Lead', weight: `${lb} lb.`, qty: 1 }, ...(more.pack || [])], ...more.hero });
const steps = (settings) => by(lay({ 'carrying-by-steps': { on: true, ...(settings ? { settings } : {}) } }));
const is = (h, src) => { const d = derive(h, src); return [d.speeds.walk, d.encumbrance]; };
const hard = (d) => ['str', 'dex', 'con', 'int', 'wis', 'cha'].filter((a) => d.saves[a].disadvantage && d.checks[a].disadvantage);
"""


@unittest.skipUnless(NODE, "needs node")
class TheSteps(unittest.TestCase):
    def test_the_file(self):
        r = next(r for r in data("table-rules.json")["rules"] if r["id"] == "carrying-by-steps")
        self.assertNotIn("waits", r)
        self.assertEqual(r["book"], {"on": False, "settings": BOOK})
        self.assertEqual({s["key"] for s in r["settings"]}, set(BOOK))

    def test_on_the_line_is_not_over_it(self):
        got = ask(LOAD + "say([0, 50, 50.5, 100, 100.5, 150, 150.5].map((n) => is(at(n), steps())))")
        self.assertEqual(got, [[30, "unencumbered"], [30, "unencumbered"], [20, "slowed"], [20, "slowed"],
                               [10, "heavily slowed"], [10, "heavily slowed"], [10, "over capacity"]])

    def test_off_every_word_and_number_is_as_before(self):
        got = ask(LOAD + """const words = (src) => [0, 50, 50.5, 100, 100.5, 150, 150.5].map((n) => is(at(n), src)[1]);
          const loads = [0, 60, 120, 200]; const off = by(lay({ 'carrying-by-steps': { on: false, settings: { firstBy: 20 } } }));
          say([words(bare), loads.every((n) => same(derive(at(n), bare), derive(at(n), off)))])""")
        self.assertEqual(got, [["unencumbered", "unencumbered", "encumbered", "encumbered", "heavily encumbered", "heavily encumbered", "over capacity"], True])

    def test_the_parts_and_the_feet_are_the_tables(self):
        got = ask(LOAD + """const s = steps({ first: 'quarter', firstBy: 5, second: 'half', secondBy: 30 }), t = steps({ first: 'half', second: 'half' }), u = steps({ second: 'threequarters' });
          say([is(at(37.5), s), is(at(38), s), is(at(76), s), is(at(75), t), is(at(76), t), is(at(112), u), is(at(113), u)])""")
        self.assertEqual(got, [[30, "unencumbered"], [25, "slowed"], [0, "heavily slowed"], [30, "unencumbered"], [10, "heavily slowed"], [20, "slowed"], [10, "heavily slowed"]])

    def test_a_third_of_any_most_is_itself(self):
        """A pack of a third to the pound is not over by a bit of a bit."""
        got = ask(LOAD + """say(Array.from({ length: 30 }, (_, i) => i + 1).filter((str) => is({ ...at(str * 5), abilities: { ...kim.abilities, str }, }, steps())[1] !== 'unencumbered'
          || is({ ...at(str * 10), abilities: { ...kim.abilities, str } }, steps())[1] !== 'slowed'))""")
        self.assertEqual(got, [])

    def test_with_what_else_moves_speed(self):
        got = ask(LOAD + """const fx = (...rules) => ({ hero: { effects: [{ id: 'e', name: 'It', rules }] } });
          say([is(at(60, fx({ type: 'speed_times', value: 2 })), steps())[0], is(at(60, { hero: { conditions: ['Grappled'] } }), steps())[0],
            is(at(120, { hero: { exhaustion: 4 } }), steps())[0], is(at(60, { hero: { exhaustion: 1 } }), steps())[0]])""")
        self.assertEqual(got, [40, 0, 0, 15])

    def test_a_large_body_carries_twice(self):
        got = ask(LOAD + "const big = { hero: { effects: [{ id: 'e', name: 'Grown', rules: [{ type: 'carry_size', value: 1 }] }] } }; say([is(at(100, big), steps()), is(at(101, big), steps()), is(at(201, big), steps())])")
        self.assertEqual(got, [[30, "unencumbered"], [20, "slowed"], [10, "heavily slowed"]])

    def test_a_heavy_load_makes_three_abilities_harder(self):
        got = ask(LOAD + """const d = (n, s) => derive(at(n), steps(s)); const x = d(120);
          say([hard(d(60)), hard(x), hard(d(151)), hard(d(120, { harder: false })), hard(derive(at(120), bare)), x.saves.con.tilt.down, x.saves.con.mod - derive(at(120), bare).saves.con.mod,
            x.initiativeDisadvantage, x.checkFor({ skill: 'athletics' }).disadvantage, x.checkFor({ skill: 'perception' }).disadvantage, x.attacks[0].disadvantage, d(120, { harder: false }).speeds.walk])""")
        self.assertEqual(got[:7], [[], ["str", "dex", "con"], ["str", "dex", "con"], [], [], ["a heavy load"], 0])
        self.assertEqual(got[7:], [True, True, False, True, 10])

    def test_armour_without_training_is_one_more_reason_and_not_one_more_die(self):
        got = ask(LOAD + """const plate = { id: 'p', name: 'Plate Armor', kind: 'armor', category: 'Heavy Armor', ac: '18', weight: '65 lb.', qty: 1, equipped: true };
          const w = { ...at(60, { pack: [plate] }), classes: [{ class: 'wizard', level: 3 }] }; const d = derive(w, steps()); say([d.saves.str.tilt.down, d.saves.str.disadvantage, d.saves.con.tilt.down, d.hampered])""")
        self.assertEqual(got, [["armour without training", "a heavy load"], True, ["a heavy load"], ["str", "dex"]])

    def test_laid_down_it_is_gone(self):
        got = ask(LOAD + "const s = steps(); const one = derive(at(60), s).speeds.walk; say([one, derive(at(10), s).speeds.walk, derive({ ...at(60), inventory: [] }, s).speeds.walk])")
        self.assertEqual(got, [20, 30, 30])

    def test_the_page_says_each_number_once(self):
        got = ask(LOAD + """const go = (n, more) => D.whatMoves([{ ...at(n), name: 'Kim' }], by(lay()), steps(more)).flatMap((m) => m.moves.map((x) => [x.name, x.was, x.now]));
          say([go(40), go(60), go(120).map(([n]) => n)])""")
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], [["Speed", 30, 20], ["The load", "encumbered", "slowed"]])
        self.assertEqual(got[2][:2], ["Speed", "The load"])
        self.assertIn("Initiative: Disadvantage", got[2])
        self.assertIn("Constitution saves: Disadvantage", got[2])
        self.assertEqual([n for n in got[2] if "tilt" in n.lower() or "slowed" in n], [])

    def test_gritty_takes_it_along(self):
        gritty = next(s for s in data("table-rules.json")["sets"] if s["id"] == "gritty")["set"]
        got = ask(LOAD + f"say(is(at(60), by(lay({json.dumps(gritty)}))))")
        self.assertEqual(got, [20, "slowed"])


if __name__ == "__main__":
    unittest.main()
