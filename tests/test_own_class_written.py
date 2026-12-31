"""Classes of the table's own in the written test campaign (TC-05).

They are played as the standard ones are, the bands and the words are those of
that campaign, and no answer or class level of one campaign is read as one of
the other. The classes are made up (test_closest_class.py), or copies of
standard ones under another id, which have to come out as their models do.
"""
from __future__ import annotations

import unittest

from tests.test_balance_own import LOAD as OWN
from tests.test_items import NODE, ask

LOAD = OWN + """
const { createHash } = await import('node:crypto');
// The pins are of what an answer says, and not of the number of its measure: that is looked at by itself.
const m5 = (x) => createHash('md5').update(JSON.stringify(x).replaceAll('"written-1","measure":3', '"written-1","measure":2').replaceAll('cwritten-1m3', 'cwritten-1m2')).digest('hex');
const M = await import(app + 'sim/measured.js'); const own = await import(app + 'sim/ownhero.js');
const { heroOf } = await import(app + 'sim/hero.js'); const { playFitted } = await import(app + 'sim/fitted.js'); const { score } = await import(app + 'sim/tune.js');
const { FULL_CASTER_SLOTS } = await import(app + 'core/rules2024.js');
const campaign = await read('test-campaign.json'); const W = campaign.id;
const magic = { ...book, notCast: campaign.notCast.spells };
const withRules = (t, id, ...of) => (t.features || []).map((x, i) => ({ ...x, id: `${id}-${i}`, effects: of.map((o) => srdEffects[o]?.[x.name]).find(Boolean) || [] }));
// A standard class and its subclass, as somebody would bring them under another name.
const copy = (id, casting) => { const cls = classes.find((c) => c.id === id); const its = cls.subclasses.find((s) => s.id === SIBLING[id]);
  return { cls: { ...cls, id: `my-${id}`, name: `My ${cls.name}`, kind: 'class', custom: true, casting, subclasses: [], features: withRules(cls, 'c', id) },
    sub: { ...its, id: `my-${its.id}`, class: `my-${id}`, kind: 'subclass', features: withRules(its, 's', its.id, id) } }; };
const play = (classId, subclassId, sources, seeds) => { const all = seeds.map((seed) => playFitted({ ...book, sources, classId, subclassId, seed, campaign }).metrics);
  return Object.fromEntries(['hits', 'hurt', 'helps'].map((k) => [k, all.reduce((n, x) => n + x[k], 0) / all.length])); };
const beside = ({ cls, sub: s }, id, seeds) => score(play(cls.id, s.id, { ...withClass(book.sources, cls), homebrew: [s] }, seeds), play(id, SIBLING[id], book.sources, seeds)).composite;
const three = [cut('a', ['1d8']), cut('b', ['1d8']), cut('gold', ['3d8', '3d8', '3d8'])];
const says5 = (x) => [x.own.line, ...x.own.parts].join(' ');
const refused = async (go) => { try { await go(); return 'taken'; } catch (e) { return e.message; } };
"""


def rules(script, timeout=400):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));", timeout)


@unittest.skipUnless(NODE, "node is not installed")
class TheHero(unittest.TestCase):
    def test_a_copy_of_a_standard_class_comes_out_as_its_model(self):
        got = rules("""
out.same = [beside(copy('wizard', { castsAs: 'wizard', ability: 'int', points: null }), 'wizard', [0, 1]), beside(copy('rogue', null), 'rogue', [0, 1])];
""")
        self.assertEqual(got["same"], [0, 0])

    def test_magic_paid_with_points_is_worth_about_what_it_is_with_slots(self):
        """The same slots, turned into a pool of as many points. When points were not saved for the hard fights
        such a copy came out 27 and 34 points over its model."""
        got = rules("""
const byPoints = (id, ability) => { const one = copy(id, { castsAs: null, ability, points: { pool: 'Sparks', cost: 'level', most: 'top' } });
  const at = (f) => Array.from({ length: 20 }, (_, i) => [i + 1, f(FULL_CASTER_SLOTS[i + 1])]);
  one.cls.columns = [{ key: 'top', name: 'Top', kind: 'number', steps: at((r) => r.length) }, { key: 'sparks', name: 'Sparks', kind: 'number', steps: at((r) => r.reduce((n, x, i) => n + x * (i + 1), 0)) }];
  const byLevel = {}; for (const s of one.cls.spellList) if (s.level !== null) (byLevel[Math.max(1, 2 * s.level - 1)] ??= []).push(s.name);
  one.cls.features.push(f(1, 'Sparks', 'Sparks.', { type: 'resource', own: true, name: 'Sparks', max: 'sparks', recharge: 'long' }), f(1, 'Book', 'Spells.', spellsAt(byLevel)));
  return one; };
out.off = [['wizard', 'int'], ['sorcerer', 'cha']].map(([id, ab]) => beside(byPoints(id, ab), id, [0, 1, 2]));
""")
        for off in got["off"]:
            self.assertLess(abs(off), 0.10)

    def test_a_shield_goes_by_one_rule_for_all(self):
        got = rules("""
const hand = (c) => heroOf({ ...book, classId: c.id, subclassId: null, campaign, sources: withClass(book.sources, c) }).character.inventory;
out.rule = classes.filter((c) => own.takesShield(c, null, heroOf({ ...book, classId: c.id, subclassId: null, campaign, sources: book.sources }).character.inventory.find((i) => i.kind === 'weapon'))).map((c) => c.id).sort();
out.listed = [...campaign.hero.shield].sort();
const carries = (c) => hand(c).some((i) => i.name === 'Shield');
out.mine = [carries({ ...caller, armorTraining: 'Light and Medium armor and Shields' }), carries(caller), carries({ ...blade, primaryAbility: 'Strength', armorTraining: 'All armor, shields', weaponProficiencies: 'All weapons' })];
""")
        self.assertEqual(got["rule"], got["listed"], "the twelve carry what this rule says")
        self.assertEqual(got["mine"], [True, False, False], "trained; not trained; both hands on a Greatsword")

    def test_it_gets_its_increases_at_the_levels_it_names(self):
        got = rules("""
const rows = (...at) => [['Level', 'Class Features'], ...Array.from({ length: 20 }, (_, i) => [String(i + 1), at.includes(i + 1) ? 'Ability Score Improvement' : '-'])];
const all = (cls, level) => { const h = heroOf({ ...book, classId: cls.id, subclassId: null, campaign, sources: withClass(book.sources, cls) }); h.to(level); return Object.values(h.character.abilities).reduce((n, x) => n + x, 0); };
const odd = { ...blade, progression: rows(3, 7, 9) };
out.odd = [2, 3, 6, 7, 8, 9, 18].map((l) => all(odd, l) - all(odd, 1)); out.none = [3, 4, 16].map((l) => all(blade, l) - all(blade, 1));
""")
        self.assertEqual(got["odd"], [0, 2, 2, 4, 4, 6, 6])
        self.assertEqual(got["none"], [0, 2, 8], "one that names none has them where the campaign says")

    def test_one_that_says_no_training_breaks_no_rule(self):
        got = rules("""
for (const [k, c] of Object.entries({ mute: { ...blade, armorTraining: '', weaponProficiencies: '' }, odd: { ...blade, armorTraining: 'Whatever it finds', weaponProficiencies: 'Nets', progression: [] }, tinker, caller })) {
  const run = playFitted({ ...book, sources: withClass(book.sources, c), classId: c.id, subclassId: null, seed: 1, campaign });
  out[k] = [run.violations.length, run.reachedLevel, run.metrics.hits > 0]; }
""")
        self.assertEqual(got, {k: [0, 20, True] for k in ("mute", "odd", "tinker", "caller")})


@unittest.skipUnless(NODE, "node is not installed")
class TheAnswer(unittest.TestCase):
    def test_who_can_be_judged_goes_by_what_the_campaign_plays(self):
        got = rules("""
const healer = { ...tinker, options: {}, features: [f(1, 'Sparks', 'You have Sparks.', { type: 'resource', name: 'Sparks', max: 'classLevel', recharge: 'short' }), f(1, 'Warmth', 'You mend.', spellsAt({ 1: ['Cure Wounds'] }))] };
const scare = f(1, 'Glare', 'It fears you.', { type: 'action_option', name: 'Glare', action: 'bonus', save: { ability: 'wis', dc: 'spell' }, conditions: ['frightened'] });
const ask = (c, s) => [null, campaign].map((x) => { const j = judging(c, s, 'wizard', x ? magic : book, x); return [j.judged, j.why, j.left.itself.map((l) => l.name)]; });
out.healer = ask(healer, sub('brass', '1d4')); out.scare = ask(tinker, { id: 's', class: 'tinker', name: 's', features: [scare] });
out.stone = ask({ ...healer, features: [healer.features[0], f(1, 'Stone', 'x', spellsAt({ 1: ['Meld into Stone'] }))] }, sub('brass', '1d4'))[1][1];
out.caller = ask(caller, { id: 'h', class: 'caller', name: 'h', features: [f(3, 'Loud', 'More.', { type: 'damage_rider', dice: '1d6', trigger: 'on_hit' })] })[1];
""")
        self.assertEqual([x[0] for x in got["healer"]], [False, True], "healing is played in the written one")
        self.assertEqual([x[0] for x in got["scare"]], [True, True])
        self.assertEqual([x[2] for x in got["scare"]], [["Glare"], []], "and so is a condition")
        self.assertIn("magic", got["stone"], "a spell its file leaves out is no magic to go by")
        self.assertEqual((got["caller"][0], got["caller"][1][:2]), (False, ["pool", "others"]), "what friends do for it is played in neither")

    def test_it_is_judged_by_the_bands_and_the_parts_of_the_written_campaign(self):
        got = rules("""
const how = { cls: blade, subs: three };
const a = await judge(three[0], { own: how, campaign: W }); const gold = await judge(three[2], { own: how, campaign: W, sibling: a.sibling });
const first = await judge(three[0], { own: how });
out.by = [a.by, gold.by, first.by]; out.band = [a.band, gold.band, first.band ?? null]; out.axes = Object.keys(a.axes);
out.mark = [a.sibling.mark, gold.sibling.mark, first.sibling.mark ?? null]; out.level = a.after; out.words = says5(a); out.first = says5(first);
out.gold = [gold.before, gold.after, gold.applied.length, Math.abs(gold.check.after) < Math.abs(gold.check.before)];
out.groups = [a, gold].map((result, i) => b.groupOf({ ...item(three[i * 2]), status: 'done', campaign: W, result }));
// The level of a class is of one campaign, and of one measure of it.
const level = (s) => ({ own: how, sibling: s }); const old = { ...a.sibling, mark: 'cwritten-1m2' };
out.crossed = [await refused(() => judge(three[1], level(a.sibling))), await refused(() => judge(three[1], { ...level(first.sibling), campaign: W })), await refused(() => judge(three[1], { ...level(old), campaign: W }))];
out.again = [await refused(() => judge(three[1], level(first.sibling))), await refused(() => judge(three[1], { ...level(a.sibling), campaign: campaign }))];
out.mine = await refused(() => judge(three[0], { own: how, campaign: { ...campaign, id: 'own-ab1' } }));
out.pins = [m5(first), m5(await judge(three[2], { own: how })), m5(a), m5(gold)];
""")
        written, first = {"campaign": "written-1", "measure": 3}, {"campaign": 1, "measure": 4}
        self.assertEqual((got["by"], got["band"]), ([written, written, first], [0.05, 0.05, None]))
        self.assertEqual(got["axes"], ["dDmg", "dSurv", "dCtl"])
        self.assertEqual(got["mark"], ["cwritten-1m3", "cwritten-1m3", None])
        self.assertEqual(got["level"], 0)
        self.assertIn("standard classes lie up to 18% apart", got["words"])
        self.assertIn("help for its friends", got["words"])
        self.assertNotIn("but not in", got["words"], "nine in ten level pairs of standard classes have a part further apart than that")
        self.assertIn("up to 45% apart", got["first"])
        self.assertGreater(got["gold"][0], 0.05)
        self.assertLess(got["gold"][1], got["gold"][0])
        self.assertGreater(got["gold"][2], 0)
        self.assertTrue(got["gold"][3], "with dice the search did not see too")
        self.assertEqual(got["groups"], ["level", "change"])
        for said in got["crossed"]:
            self.assertIn("another test campaign", said)
        self.assertEqual(got["again"], ["taken", "taken"])
        self.assertIn("not measured in a campaign of your own", got["mine"])
        self.assertEqual(got["pins"][:2], PINNED_FIRST, "kept answers of the first campaign would say something else now")
        self.assertEqual(got["pins"][2:], PINNED_WRITTEN, "and so would those of the written one: a measure more (app/sim/measured.js)")

    def test_seven_points_are_off_here_and_level_there(self):
        got = rules("""
out.seven = [undefined, 0.05].map((band) => b.groupOf({ ...item(three[0]), status: 'done', result: { own: { judged: true, hold: null }, before: 0.07, after: 0.07, axes: { dDmg: 0.07 }, applied: [], left: [], ...(band ? { band } : {}) } }));
""")
        self.assertEqual(got["seven"], ["level", "off"])


# A strong back and no magic. Nobody has the pool "Grit".
HAULER = """
const hauler = { id: 'hauler', kind: 'class', custom: true, name: 'Hauler', primaryAbility: 'Strength', hitDie: 10, savingThrows: ['str', 'con'], armorTraining: 'Light and Medium armor',
  weaponProficiencies: 'Simple and Martial weapons', subclasses: [], spellList: [], casting: null, features: [f(1, 'Heave', 'More.', { type: 'damage_rider', dice: '1d4', trigger: 'on_hit' }), f(5, 'Extra Attack', 'You attack twice.')] };
const of = (id, ...features) => ({ id, class: 'hauler', name: id, features });
const fire = spellsAt({ 3: ['Burning Hands'], 5: ['Fireball'] });
const blow = (more) => ({ type: 'action_option', name: 'Slam', action: 'bonus', expectedDamage: 20, save: { ability: 'dex', dc: 'spell' }, ...more });
const embers = of('embers', f(3, 'Embers', 'Fire.', fire)); const slam = (id) => of(id, f(3, 'Slam', 'A blow.', blow({ cost: { resource: 'Grit', amount: 1 } })));
const works = of('works', f(3, 'Works', 'More.', { type: 'damage_rider', dice: '2d6', trigger: 'on_hit' }));
const all = async (cls, list, campaign = W) => { b.useSpells(magic); let sibling = null; const got = {}; for (const s of list) { const { sibling: next, ...result } = await judge(s, { own: { cls, subs: list }, campaign, sibling }); sibling = next;
  got[s.id] = { group: b.groupOf({ ...item(s), status: 'done', campaign, result }), applied: result.applied.length, before: result.before, said: result.own.notJudged, keep: b.inKeepAll({ ...item(s), status: 'done', campaign, result }) }; }
  return { got, level: sibling }; };
"""


@unittest.skipUnless(NODE, "node is not installed")
class WhatIsNeverPlayed(unittest.TestCase):
    """A rule nobody can pay for does nothing in a fight, and that is not "balanced already"."""

    def test_spells_without_a_slot_and_a_blow_without_its_pool_are_not_level(self):
        got = rules(HAULER + """
const trio = await all(hauler, [embers, slam('slam'), works]);
out.groups = Object.fromEntries(Object.entries(trio.got).map(([k, x]) => [k, x.group])); out.works = [trio.got.works.applied, trio.got.works.keep]; out.by = trio.level.by;
out.said = [trio.got.embers.said, trio.got.slam.said];
out.none = Object.values((await all(hauler, ['x', 'y', 'z'].map(slam))).got).map((x) => x.group);
""")
        self.assertEqual(got["groups"], {"embers": "unjudged", "slam": "unjudged", "works": "unjudged"}, "one that works, alone, has nothing to be balanced against")
        self.assertEqual(got["works"], [0, False], "it was cut to the level of two that do nothing, and offered to Keep all")
        self.assertEqual(got["by"], ["works"])
        self.assertIn("Embers has a price this hero can never pay", got["said"][0])
        self.assertIn("Slam has a price this hero can never pay", got["said"][1])
        self.assertEqual(got["none"], ["unjudged"] * 3)

    def test_the_level_of_a_class_is_made_of_those_that_do_something(self):
        got = rules(HAULER + """
const pair = [of('one', f(3, 'One', 'More.', { type: 'damage_rider', dice: '2d6', trigger: 'on_hit' })), of('two', f(3, 'Two', 'More.', { type: 'damage_rider', dice: '2d6', trigger: 'on_hit' }))];
const { got: x, level } = await all(hauler, [...pair, embers, slam('slam')]);
out.groups = Object.values(x).map((y) => y.group); out.by = level.by; out.off = x.one.before;
""")
        self.assertEqual(got, {"groups": ["level", "level", "unjudged", "unjudged"], "by": ["one", "two"], "off": 0})

    def test_who_can_pay_is_judged(self):
        got = rules(HAULER + """
const grit = f(3, 'Grit', 'You have Grit.', { type: 'resource', name: 'Grit', max: 'classLevel', recharge: 'long' }); const none = f(3, 'Grit', 'You have Grit.', { type: 'resource', name: 'Grit', max: '0', recharge: 'long' });
const ask = (cls, s) => judging(cls, s, 'fighter', magic, campaign).judged;
const caster = (casting, more = {}) => ({ ...hauler, id: 'hauler', casting, ...more });
out.pool = [ask(hauler, of('a', grit, slam('q').features[0])), ask(hauler, of('a', none, slam('q').features[0]))];
out.slots = ask(caster({ castsAs: 'paladin', ability: 'cha', points: null }, { spellList: [{ name: 'Cure Wounds', level: 1 }] }), embers);
out.will = ask(hauler, of('a', f(3, 'Spark', 'Fire.', spellsAt({ 3: ['Fire Bolt'] })))); out.free = ask(hauler, of('a', f(3, 'Spark', 'Fire.', { ...fire, atWill: true })));
""")
        self.assertEqual(got, {"pool": [True, False], "slots": True, "will": True, "free": True})

    def test_what_plays_every_fight_as_the_bare_class_is_not_judged(self):
        """The rule can be paid for and is of a kind that is played, and yet no fight of this hero ever uses it."""
        got = rules(HAULER + """
const plain = (id) => of(id, f(3, 'Plain Eye', 'You score a Critical Hit on a 20.', { type: 'crit_range', range: 20 }));
const { got: x, level } = await all(hauler, [plain('plain'), works, { ...works, id: 'also', name: 'also' }]);
out.groups = Object.values(x).map((y) => y.group); out.said = x.plain.said; out.by = level.by;
const two = await all(hauler, [plain('plain'), works]); out.two = Object.values(two.got).map((y) => y.group); out.one = (await all(hauler, [plain('plain')])).got.plain.said;
""")
        self.assertEqual(got["groups"], ["unjudged", "level", "level"])
        self.assertEqual(got["by"], ["works", "also"])
        self.assertEqual(got["two"], ["unjudged"] * 2)
        for said in (got["said"], got["one"]):
            self.assertIn("no rule of it was ever used", said)

    def test_spells_paid_from_a_pool_of_their_own_are_in_the_measure(self):
        got = rules(HAULER + """
const soot = of('soot', f(3, 'Soot', 'You have Soot.', { type: 'resource', name: 'Soot', max: 'classLevel', recharge: 'long' }), f(3, 'Embers', 'Fire.', { ...fire, pool: 'Soot' }));
const run = playFitted({ ...book, sources: { ...withClass(book.sources, hauler), homebrew: [soot] }, classId: 'hauler', subclassId: 'soot', seed: 1, campaign });
out.cast = run.coverage.spells.Fireball > 0;
const j = judging(hauler, soot, 'fighter', magic, campaign); out.judged = [j.judged, j.words]; b.useSpells(magic); out.counts = b.countsOf(item(soot).brew, W).counted;
out.left = own.unweighed(soot, null, magic, campaign);
""")
        self.assertEqual(got, {"cast": True, "judged": [True, ""], "counts": 2, "left": []})

    def test_whoever_is_not_judged_hears_why(self):
        got = rules(HAULER + """
const grants = (name) => of('a', f(3, name, 'Fire.', { ...fire, atWill: true }));
out.named = (await judge(grants('Spellcasting'), { own: { cls: hauler, subs: [] }, campaign: W })).own.notJudged; out.other = judging(hauler, grants('Bookish'), 'fighter', magic, campaign).judged;
const twice = { ...hauler, features: [hauler.features[0], f(5, 'Two Hands', 'You can attack twice instead of once.')] };
out.twice = (await judge(works, { own: { cls: twice, subs: [] }, campaign: W })).own.notJudged;
""")
        self.assertIn("Nothing of the subclass by itself is in the measure.", got["named"])
        self.assertTrue(got["other"])
        self.assertIn("Its second attack is only in words", got["twice"])

    def test_the_first_campaign_says_what_it_said(self):
        got = rules(HAULER + """
const x = await all(hauler, [embers, slam('slam'), works], null); out.groups = Object.values(x.got).map((y) => y.group); out.hash = m5(x);
""")
        self.assertEqual(got, {"groups": FIRST_NEVER[0], "hash": FIRST_NEVER[1]}, "its kept answers stand, this fault with them")


@unittest.skipUnless(NODE, "node is not installed")
class TheRun(unittest.TestCase):
    def test_an_old_answer_is_told_apart_and_stays(self):
        got = rules("""
const cache = kept(); const calls = [];
const lanes = () => [{ measure: async (brew, level, own, c = null) => { calls.push([brew.id, M.idOf(c), level?.a || null]); return { against: 'x', before: 0, after: 0, axes: {}, applied: [], left: [], own: { judged: true, hold: null }, by: M.byOf(c), sibling: { a: `level in ${M.idOf(c)}`, mark: 'as it was given', b: null, c: null } }; }, close() {} }];
const run = b.makeRun({ openLanes: lanes, siblings: SIBLING, cache }); const list = b.withOwn(three.slice(0, 2).map(item), [blade], SIBLING);
run.add(list); await run.start(); const before = JSON.stringify(cache.keys().map((k) => [k, cache.get(k)]));
run.add(list, W); await run.start(); out.unasked = calls.length;
run.add(list, W, true); await run.start();
out.calls = calls; out.marks = cache.keys().map((k) => k.replace(/^(c1|cwritten-1)(m\\d+)-.*/, '$1$2')); out.kept = b.currentRows(cache.keys().map((k) => [k, cache.get(k)])).length;
out.whole = JSON.stringify(cache.keys().slice(0, 2).map((k) => [k, cache.get(k)])) === before;
// In a campaign of the DM's own it is measured in the written one, and says so.
const mine = { ...campaign, id: 'own-ab1' }; const other = b.makeRun({ openLanes: lanes, siblings: SIBLING, cache: kept() });
other.add([...list, item({ ...cut('f', ['1d8']), class: 'fighter' })], mine); await other.start();
out.mine = other.items.map((x) => [x.id, x.result.by.campaign]);
""")
        self.assertEqual(got["unasked"], 2, "what has an answer of the first is measured again only when somebody pressed for that")
        self.assertEqual(got["calls"][:4], [["a", 1, None], ["b", 1, "level in 1"], ["a", "written-1", None], ["b", "written-1", "level in written-1"]])
        self.assertEqual((got["marks"], got["kept"], got["whole"]), (["c1m4"] * 2 + ["cwritten-1m3"] * 2, 4, True))
        self.assertEqual(got["mine"], [["a", "written-1"], ["b", "written-1"], ["f", "own-ab1"]])


PINNED_FIRST = ["4a96c76978cf7418f3b249c0f3ee61ed", "4e0d58602fa2515f58b0070d736dd0c6"]
# The three that never fire, in the first campaign, taken from commit ee2edf1.
FIRST_NEVER = [["level", "level", "off"], "599df71d3827a7aa6b319468c8a71981"]
# Moved with measure 2: see PINNED_WRITTEN in test_written_campaign.py. The sentence about the class has 18% now for 19%.
PINNED_WRITTEN = ["b8e5d432dc909ac88cffcefb81b25712", "0e85e05f881091ecaab29d94dc4d2f97"]

if __name__ == "__main__":
    unittest.main()
