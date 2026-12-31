"""Balance all, for a subclass of a class of the user's own: it goes by the level
of that class beside the closest standard one, and what no fight can play as
itself is "not judged". Everything here is invented, and the campaigns are real."""
from __future__ import annotations

import unittest

from tests.test_closest_class import LOAD as CLASSES
from tests.test_items import NODE, ask

LOAD = CLASSES + """
const b = await import(app + 'homebrew/balance.js');
const { judge } = await import(app + 'sim/judge.js');
const saved = (x) => ({ kind: 'subclass', ...x });
const item = (x) => { const brew = { ...x, features: x.features.map((g) => ({ ...g, suggestions: g.effects.map((effect) => ({ effect, confidence: 1 })) })) };
  return { key: b.keyOf(brew), id: x.id, name: x.name, brew, where: 'saved', from: 'here' }; };
const kept = () => { const m = new Map(); return { get: (k) => m.get(k) || null, set: (k, v) => m.set(k, v), keys: () => [...m.keys()] }; };
"""
SAYS = "\nconsole.log(JSON.stringify(out));"


def rules(script):
    return ask(LOAD + script + SAYS, timeout=180)     # real campaigns


@unittest.skipUnless(NODE, "node is not installed")
class TheOwnClass(unittest.TestCase):
    def test_it_takes_its_class_and_all_its_subclasses_as_they_were_written(self):
        got = rules("""
const tuned = saved(cut('gold', ['2d6'])); tuned.features[0].effects[0].ownNumbers = { dice: '3d8' };
const home = [blade, tuned, saved(cut('plain', ['1d8'])), { id: 'x', kind: 'subclass', _error: 'broken', class: 'blade' }, { id: 'hero', class: 'fighter', features: [] }];
const list = b.withOwn([item(cut('new', ['1d8'])), item({ ...cut('f', ['1d8']), class: 'fighter' }), item({ ...cut('n', ['1d8']), class: 'nobody' })], home, SIBLING);
const { own } = list[0];
out.subs = own.subs.map((s) => [s.id, s.features[0].effects[0].dice]); out.cls = own.cls.id;
out.others = list.slice(1).map((x) => x.own || null);
out.key = b.answerKey(list[0]) !== b.answerKey(b.withOwn([item(cut('new', ['1d8']))], [{ ...blade, hitDie: 12 }], SIBLING)[0]);
out.why = [b.whyNot(list[0].brew, SIBLING, own), b.whyNot(list[2].brew, SIBLING), b.whyNot(list[0].brew, SIBLING, { cls: { ...blade, primaryAbility: '' } })];
""")
        self.assertEqual((got["cls"], got["subs"]), ("blade", [["gold", "3d8"], ["new", "1d8"], ["plain", "1d8"]]))
        self.assertEqual(got["others"], [None, None])
        self.assertTrue(got["key"], "another class is another answer")
        self.assertIsNone(got["why"][0])
        self.assertIn("Its class is Nobody", got["why"][1])
        self.assertIn("Blade does not say its main ability", got["why"][2])

    def test_the_whole_list_by_the_level_of_the_class(self):
        got = rules("""
const list = [cut('a', ['1d8']), cut('b', ['1d8']), cut('gold', ['3d8', '3d8', '3d8'])];
const horn = { id: 'horn', class: 'caller', name: 'Horn', features: [f(3, 'Loud', 'More.', { type: 'damage_rider', dice: '1d6', trigger: 'on_hit' })] };
const cache = kept(); const calls = [];
const lanes = () => [{ measure: async (brew, level, own) => { calls.push([brew.id, !!level]); return JSON.parse(JSON.stringify(await judge(brew, { sibling: level, own }))); }, close() {} }];
const run = b.makeRun({ openLanes: lanes, siblings: SIBLING, cache });
run.add(b.withOwn([...list, horn].map((x) => item(x)), [blade, caller], SIBLING));
await run.start();
const by = (id) => run.items.find((x) => x.id === id);
out.groups = Object.fromEntries(run.items.map((x) => [x.id, b.groupOf(x)]));
out.calls = calls; out.status = run.items.map((x) => [x.status, x.why]);
const g = by('gold').result; out.gold = [g.against, g.before > 0.1, g.after < g.before, !!g.check, g.applied.length > 0, g.own.line, b.doubtsOf(by('gold')).length >= 0];
out.horn = by('horn').result; out.a = by('a').result.own.parts;
// Kept, and balanced again: the level of the class is still that of the numbers its author wrote.
const { variant } = b.tunedOf(by('gold').brew, g);
const again = await judge(variant, { sibling: null, own: { cls: blade, subs: by('gold').own.subs } });
out.again = [again.before, g.after];
""")
        self.assertEqual(got["status"], [["done", None]] * 4)
        self.assertEqual(got["calls"], [["a", False], ["b", True], ["gold", True], ["horn", False]], "the level of a class is measured once")
        self.assertEqual((got["groups"]["a"], got["groups"]["b"], got["groups"]["horn"]), ("level", "level", "unjudged"))
        self.assertIn(got["groups"]["gold"], ("change", "unsure"))
        self.assertEqual(got["gold"][:5], ["the level of Blade", True, True, True, True])
        self.assertIn("Measured against Rogue (Thief), one of the closest standard classes", got["gold"][5])
        self.assertIn("beside the middle of the 3 subclasses of Blade", " ".join(got["a"]))
        horn = got["horn"]
        self.assertEqual((horn["own"]["judged"], horn["before"], horn["applied"]), (False, None, []))
        self.assertIn("Not judged against", horn["own"]["line"])
        self.assertAlmostEqual(got["again"][0], got["again"][1])

    def test_the_only_subclass_is_not_judged_by_itself(self):
        got = rules("""
const [x] = b.withOwn([item(cut('a', ['3d8']))], [blade], SIBLING);
const result = await judge({ ...x.brew, features: x.brew.features.map((g) => ({ ...g, effects: g.suggestions.map((s) => s.effect) })) }, { own: x.own });
out.group = b.groupOf({ ...x, status: 'done', result }); out.says = result.own.parts.join(' '); out.applied = result.applied;
""")
        self.assertEqual((got["group"], got["applied"]), ("unjudged", []))
        self.assertIn("nothing to be balanced against", got["says"])

    def test_a_saved_subclass_with_the_siblings_id_is_not_the_sibling(self):
        got = rules("""
const mine = { ...cut('a', ['1d8']), class: 'fighter' };
const trap = { id: 'champion', class: 'fighter', name: 'Trap', features: [f(3, 'Huge', '', { type: 'damage_rider', dice: '3d8', trigger: 'on_hit' })] };
const go = async (homebrew) => (await tune({ ...book, sources: { ...book.sources, homebrew }, brew: mine, seeds: 1, maxRounds: 0, maxLevel: 3 })).sibling;
out.same = JSON.stringify(await go([mine])) === JSON.stringify(await go([mine, trap]));
""")
        self.assertTrue(got["same"])


if __name__ == "__main__":
    unittest.main()
