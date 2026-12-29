"""The written campaign is the one the app measures in: the list, the bench, the printed page and the guide.

What the first campaign said is kept, shown apart, and measured again only when
somebody presses for just that. The screen says how good the measure is.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import tests.test_balance as balance      # not its classes by name, or their tests would run here again
from tests.test_balance import LIST, book_of, plain, plate, sub
from tests.test_balance_campaigns import LOAD
from tests.test_items import NODE, ROOT, ask
from tests.test_scales import numbers
from tests.test_v36_homebrew import GUARD
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

FIRST = {"campaign": 1, "measure": 4}
WRITTEN = {"campaign": "written-1", "measure": 2}


def rules(script, timeout=240):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));", timeout)


@unittest.skipUnless(NODE, "node is not installed")
class TheRun(unittest.TestCase):
    RUN = """
const seen = []; const lane = () => [{ measure: async (br, sib, own, c = null) => { seen.push([br.id, m.idOf(c)]); return { ...(c ? written(0.2) : answer(0.2)), sibling: { a: 1, b: null, c: null } }; }, close() {} }];
const cache = store(); const { SIBLING } = t;
const [a, c] = [item(brew('a', 'fighter', plate)), item(brew('c', 'monk', plate))];
const own = item(brew('o', 'blade', plate), { own: { cls: { id: 'blade', name: 'Blade', primaryAbility: 'Strength' }, subs: [], mark: 'zz' } });
const start = () => b.makeRun({ openLanes: lane, siblings: SIBLING, cache, each: 1000 });
const how = (run) => run.items.map((x) => [x.id, x.status]);
"""

    def test_the_press_for_the_old_ones_leaves_what_was_stopped(self):
        got = rules(self.RUN + """
const four = ['n1', 'n2', 'n3', 'old'].map((id) => item(brew(id, 'fighter', f(id, { type: 'ac_formula', base: 14, ability: 'dex' }))));
cache.set(b.answerKey(four[3]), answer(0.3));
let run; const stops = () => [{ measure: async (br) => { seen.push(br.id); return { ...written(0.2), sibling: { a: 1 } }; }, close() {} }];
run = b.makeRun({ openLanes: stops, siblings: SIBLING, cache, each: 1000, changed: (step) => { if (step === 'step' && seen.length === 1 && run.running && run.items[0].status === 'done') run.stop(); } });
run.add(four, W); await run.start(); out.stopped = how(run);
await run.again(); out.again = how(run); out.of = [run.progress().n, run.progress().of];
await run.start(); out.on = how(run); out.seen = seen;
// Asked for anew while only the old ones are worked off, one of the stopped is no longer left.
const more = start(); more.add([four[1]], 'own-ab1'); more.items[0].putOff = true; more.add([four[1]], 'own-ab1'); out.asked = more.items[0].putOff;
""")
        self.assertEqual(got["stopped"], [["n1", "done"], ["n2", "waits"], ["n3", "waits"], ["old", "old"]])
        self.assertEqual(got["again"], [["n1", "done"], ["n2", "waits"], ["n3", "waits"], ["old", "done"]], "the button speaks of the old ones alone")
        self.assertEqual(got["of"], [2, 4])
        self.assertEqual(got["on"], [[x, "done"] for x in ("n1", "n2", "n3", "old")])
        self.assertEqual(got["seen"], ["n1", "old", "n2", "n3"])
        self.assertFalse(got["asked"])

    def test_an_answer_of_the_first_campaign_waits_for_a_press_of_its_own(self):
        got = rules(self.RUN + """
cache.set(b.answerKey(a), answer(0.3, { back: true })); cache.set(b.answerKey(own), answer(0.3, { own: { judged: true, line: 'Then beside a Rogue.' } }));
const run = start(); run.add([a, c, own], W);
out.first = [how(run), run.progress().of, run.items.map((x) => [b.groupOf(x), b.inKeepAll(x)])];
await run.start();
out.started = [how(run), [...seen]];
out.words = run.items.filter((x) => x.status === 'old').map(b.oldWords);
await run.again();
out.again = [how(run), [...seen], run.items.map((x) => x.result.by.campaign), run.items[0].result.back];
out.kept = [...cache.all.keys()].filter((k) => k.startsWith('c1m4')).length;
const later = start(); later.add([a, c, own], W); out.later = how(later);
""")
        self.assertEqual(got["first"], [[["a", "old"], ["c", "waits"], ["o", "old"]], 1, [["old", False], ["waits", False], ["old", False]]])
        self.assertEqual(got["started"], [[["a", "old"], ["c", "done"], ["o", "old"]], [["c", "written-1"]]], "Balance all measures none of them again")
        self.assertEqual(got["words"], ["Then, against x: 30% over. Within 10% counted as no large difference.", "Then beside a Rogue."])
        self.assertEqual(got["again"][:3], [[["a", "done"], ["c", "done"], ["o", "done"]], [["c", "written-1"], ["a", "written-1"], ["o", "written-1"]], ["written-1"] * 3])
        self.assertTrue(got["again"][3], "who went back to the own numbers has gone back, whatever measured them")
        self.assertEqual(got["kept"], 2, "the old answers stay")
        self.assertEqual(got["later"], [["a", "done"], ["c", "done"], ["o", "done"]])

    def test_an_answer_of_an_older_measure_waits_for_a_press_too(self):
        got = rules(self.RUN + """
const older = (x) => b.answerKey(x).replace('m2-', 'm1-'); const at = (campaign, measure) => ({ by: { campaign, measure } });
const mine = { ...item(brew('n', 'fighter', plate)) };
cache.set(b.answerKey(a), answer(0.3)); cache.set(older({ ...a, campaign: W }), written(0.07, { ...at(W, 1), band: 0.06, back: true })); cache.set(b.answerKey(c), answer(0.3));
cache.set(older({ ...own, campaign: W }), written(0.2, { ...at(W, 1), own: { judged: true, line: 'Then beside a Rogue.' } }));
cache.set(older({ ...mine, campaign: 'own-ab1' }), written(0.2, at('own-ab1', 1)));
const kept = JSON.stringify([...cache.all]);
const run = start(); run.add([a, c, own, mine], W); await run.start();
out.first = [how(run), run.items.map((x) => x.was?.by || null), [...seen]];
out.words = b.oldWords(run.items[0]);
out.whole = JSON.stringify([...cache.all].slice(0, 5)) === kept;
await run.again(); out.again = [how(run), run.items[0].result.back, run.items.map((x) => x.result.by.measure)];
out.after = JSON.stringify([...cache.all].slice(0, 5)) === kept;
const dms = start(); dms.add([mine], 'own-ab1'); out.dms = how(dms);
""")
        self.assertEqual(got["first"][0], [["a", "old"], ["c", "old"], ["o", "old"], ["n", "done"]])
        self.assertEqual(got["first"][1], [{"campaign": "written-1", "measure": 1}, FIRST, {"campaign": "written-1", "measure": 1}, None], "the newest of the old ones")
        self.assertEqual(got["first"][2], [["n", "written-1"]], "what a campaign of the DM's own said is no old answer of the standard one")
        self.assertEqual(got["words"], "Then, against x: 7% over. Within 6% counted as no large difference.", "by its own band")
        self.assertEqual((got["whole"], got["after"]), (True, True), "the old answers stay as they were")
        self.assertEqual(got["again"], [[[k, "done"] for k in ("a", "c", "o", "n")], True, [2, 2, 2, 2]])
        self.assertEqual(got["dms"], [["n", "old"]])

    def test_one_that_is_asked_for_by_name_is_measured(self):
        got = rules(self.RUN + """
cache.set(b.answerKey(a), answer(0.3));
const run = start(); run.add([a], W); const other = start(); other.add([a], W, true);
out.now = how(other); run.add([a], W, true); out.joined = how(run);
const none = start(); none.add([a]); out.first = none.items[0].status;
""")
        self.assertEqual((got["now"], got["joined"]), ([["a", "waits"]], [["a", "waits"]]))
        self.assertEqual(got["first"], "done", "in the first campaign it is an answer like any other")

    def test_the_time_that_is_left_is_there_from_the_start(self):
        got = rules(self.RUN + """
let at = null; const run = b.makeRun({ openLanes: lane, siblings: SIBLING, cache, each: 90000, changed: () => { at ??= run.progress().left; } });
run.add([a, c], W); await run.start(); out.left = at; out.over = run.progress().left;
""")
        self.assertEqual((got["left"], got["over"]), (180000, None))


@unittest.skipUnless(NODE, "node is not installed")
class TheWords(unittest.TestCase):
    def test_how_good_it_is_comes_out_of_the_proof(self):
        got = rules("""
const g = await import(app + 'sim/scales/how-good.js'); const { judge } = await import(app + 'sim/judge.js');
out.good = g.howGood(W); out.first = g.howGood(null); out.target = g.TARGET; out.bare = [...g.BARE].sort();
// Which standard subclasses do nothing in a fight here, and that no fight sees a push or a step.
const { playFitted } = await import(app + 'sim/fitted.js'); const c = {}; for (const k of ['classes', 'equipment', 'monsters', 'spells']) c[k] = await read(`compendium/${k}.json`);
const { mechanics } = await read('spell-mechanics.json'); const src = { classes: c.classes, equipment: c.equipment, species: [], backgrounds: [], feats: [], srdEffects: await read('srd-effects.json'), homebrew: [] };
const go = (classId, subclassId, homebrew = []) => { const x = playFitted({ classId, subclassId, seed: 2, sources: { ...src, homebrew }, monsters: c.monsters, spells: c.spells, mechanics, campaign }).metrics; return [x.hits, x.hurt, x.helps].join(); };
out.played = Object.entries(t.SIBLING).filter(([cls, sub]) => go(cls, sub) === go(cls, null)).map(([cls]) => cls).sort();
const none = go('fighter', null);
const probe = (e, cls = 'fighter') => { const x = { ...brew('p', cls, f('P', e)) }; return go(cls, 'p', [x]); };
out.push = probe({ type: 'action_option', name: 'P', action: 'bonus', forcedMove: 15, save: { ability: 'str', dc: 'spell' } }) === none;
out.speed = probe({ type: 'speed_bonus', value: 20 }) === none;
out.armour = probe({ type: 'ac_bonus', value: 2 }, 'wizard') === go('wizard', null);
""")
        its = numbers()["campaigns"]["written-1"]
        self.assertEqual(got["good"]["found"], f"We planted faults in the standard subclasses on purpose. It found {its['proof']['found']['biggest'] * 100:.1f}% of the biggest ones. The target was 80%, so the target was missed.")
        self.assertIn("71.5%", got["good"]["found"])
        self.assertEqual(got["good"]["lines"][:2], [got["good"]["found"], its["say"]])
        self.assertIn("lie up to 18% apart", got["good"]["lines"][2])
        self.assertIn(f"gifts to the friends of a hero it finds {round(its['proof']['friends']['biggest'] * 100)}", got["good"]["lines"][1])
        self.assertTrue(any("says nothing about how well the app reads such help" in x for x in got["good"]["missing"]))
        self.assertTrue(any(x.startswith("A bonus to saves counts for little here") for x in got["good"]["missing"]))
        self.assertEqual(got["target"], 0.80)
        self.assertEqual(got["bare"], got["played"], "the row of such a class says so, and these are they")
        self.assertEqual((got["push"], got["speed"], got["armour"]), (True, True, True), "what the fold says is not seen is not seen")
        self.assertIn("64.2%", got["first"]["found"])
        self.assertEqual(got["first"]["missing"], [])
        for words in (*got["good"]["lines"], *got["good"]["missing"]):
            self.assertNotRegex(words, r"\b(sim|metric|composite|deadband|proof|SRD|sibling|seed)\b|undefined|NaN")

    def test_a_subclass_none_of_whose_rules_was_ever_used_is_not_called_level(self):
        """It scored as a hero with no subclass does, and that is inside 5 points of a standard one."""
        got = rules("""
const { judge } = await import(app + 'sim/judge.js');
b.useSpells({ spells: await read('compendium/spells.json'), mechanics: (await read('spell-mechanics.json')).mechanics, notCast: campaign.notCast.spells });
const says = async (br) => { const result = await judge(br, { campaign: W }); const it = { ...item(br), status: 'done', campaign: W, result }; return [b.groupOf(it), b.thinWords(it), b.seenWords(br, W, result.idle), result.idle ?? null, b.offWords(result.after, result.left)]; };
const ac = (base, more = {}) => f(`Hide ${base}`, { type: 'ac_formula', base, ability: 'dex', ...more });
const tough = f('Bark', { type: 'hp_bonus', value: 'level' });
out.heal = await says(brew('q', 'fighter', f('Hum', { type: 'friend_help', gives: 'heal', amount: 5, to: 1, when: 'hurt' })));
out.low = await says(brew('q', 'fighter', ac(5)));
out.high = await says(brew('q', 'fighter', ac(17)));
out.cleric = await says(brew('q', 'cleric', ac(15)));
out.half = await says(brew('q', 'fighter', ac(5), tough));
out.third = await says(brew('q', 'fighter', ac(5), ac(6), tough));
out.named = await says(brew('q', 'fighter', { ...ac(5), name: 'Greatsword' }));
out.rare = (await judge(brew('q', 'fighter', f('Awake', { type: 'condition_immunity', conditions: ['unconscious'] })), { campaign: W })).idle ?? null;
out.twice = (await judge(brew('q', 'fighter', f('One', { type: 'hp_bonus', value: 'level' }), f('Two', { type: 'save_bonus', value: 6 })), { campaign: W })).idle ?? null;
""", 500)
        for name in ("low", "high", "cleric"):
            group, thin, seen, idle, _ = got[name]
            self.assertEqual((group, idle), ("thin", [0]), name)
            self.assertIn("just as its class does without it", thin, name)
            self.assertEqual(seen, "0 of its 1 features are in the measure. Left out: 1 that changed nothing in any fight.")
        self.assertEqual(got["heal"][0], "thin", "and a rule that no fight plays")
        self.assertEqual((got["named"][0], got["named"][3]), ("thin", [0]), "a weapon of that name was swung, the rule did nothing")
        self.assertIsNone(got["rare"], "it counted in some of the fights, though not in the first 300 fights")
        self.assertIsNone(got["twice"])
        self.assertEqual(got["half"][2:4], ["1 of its 2 features is in the measure. Left out: 1 that changed nothing in any fight.", [0]])
        self.assertEqual((got["third"][0], got["third"][3]), ("thin", [0, 1]), "less than half of it is left")

    def test_near_the_band_a_number_says_on_which_side_it_is(self):
        got = rules("out.say = [0.049, 0.0501, 0.052, 0.05, 0.08, -0.0512, 0.003].map((n) => b.offWords(n, [], 0.05)); out.plain = b.offWords(0.052);")
        self.assertEqual(got["say"], ["4.9% over", "5.01% over", "5.2% over", "5% over", "8% over", "5.1% under", "level"])
        self.assertEqual(got["plain"], "5% over")

    def test_a_saved_one_says_that_a_new_rule_was_found(self):
        """Saved before there was help for friends: the app said that no fight shows what it does."""
        got = rules("""
const old = (hand) => ({ id: 'q', name: 'Q', class: 'fighter', kind: 'subclass', features: [{ id: 'a', name: 'Barked Order', level: 3, effects: [{ type: 'action_option', name: 'Barked Order', action: 'bonus', cost: null }], ...(hand ? { mappingStatus: 'hand' } : {}),
  text: 'As a Bonus Action, one ally within 30 feet of you can use its Reaction to make one weapon attack.' }] });
const why = (one) => b.whyNot(one, t.SIBLING, null, W);
out.why = why(r.reopen(old(false))); out.hand = why(r.reopen(old(true)));
const ticked = r.reopen(old(false)); for (const s of ticked.features[0].suggestions) s.on = true; out.ticked = why(ticked);
""")
        self.assertEqual(got["why"], "A new rule was found for Barked Order: help for friends. Open it and tick it.")
        self.assertNotIn("new rule", got["hand"])
        self.assertIsNone(got["ticked"])

    def test_a_gift_to_the_weapons_of_a_caster_is_not_called_balanced(self):
        got = rules("""
const { judge } = await import(app + 'sim/judge.js');
const edge = f('Cold Edge', { type: 'damage_rider', dice: '3d8', damageType: 'cold', trigger: 'on_hit' }); const tough = (name) => f(name, { type: 'hp_bonus', value: 'level' });
const says = async (br, given = null, more = {}) => { const result = given || await judge(br, { campaign: W }); const it = { ...item(br), ...more, status: 'done', campaign: W, result }; return { after: result.after, group: b.groupOf(it), says: [b.thinWords(it), ...b.cautionsOf(it)].join(' '), keep: b.inKeepAll(it), doubts: b.doubtsOf(it).join(' ') }; };
for (const c of ['cleric', 'wizard', 'druid', 'sorcerer', 'warlock']) out[c] = await says(brew('q', c, edge));
const level = written(0.02);
out.fighter = await says(brew('q', 'fighter', edge), level); out.half = await says(brew('q', 'druid', edge, tough('Bark')), level); out.few = await says(brew('q', 'druid', edge, tough('Bark'), f('Sap')), level);
out.over = await says(brew('q', 'druid', edge), written(0.2)); out.none = await says(brew('q', 'druid', tough('Bark')), level);
out.others = Object.fromEntries([{ type: 'attack_bonus', value: 2 }, { type: 'damage_bonus', value: 2 }, { type: 'extra_attacks', value: 2 }, { type: 'crit_range', range: 18 }, { type: 'unarmed_strike', die: '1d8' }, { type: 'ability_substitution', replace: 'str', with: 'wis', scope: ['attack'] }].map((e) => [e.type, b.cautionsOf({ ...item(brew('q', 'druid', f('It', e))), campaign: W, result: level }).length]));
out.lean = [['weapon attack rolls'], ['Dexterity saves']].map(([on]) => b.cautionsOf({ ...item(brew('q', 'druid', f('It', { type: 'advantage_rule', mode: 'advantage', on }))), campaign: W, result: level }).length);
out.bare = await says(brew('q', 'rogue', tough('Hide')), level); out.first = b.cautionsOf({ ...item(brew('q', 'wizard', edge)), result: answer(0.02) });
const up = { ...written(-0.09), after: 0, applied: [{ at: { featureIndex: 0, effectIndex: 0, path: 'dice' }, from: '3d8', to: '4d8' }], check: { before: -0.09, after: 0 } };
out.up = await says(brew('q', 'druid', edge, tough('Bark')), up);
const cls = (more) => ({ cls: { id: 'blade', name: 'Blade', custom: true, primaryAbility: 'Wisdom', spellList: [{ name: 'Fire Bolt' }], ...more }, subs: [] }); const mine = { ...level, own: { judged: true, hold: null } };
out.own = [{ castsAs: 'cleric' }, {}].map((more) => b.cautionsOf({ ...item(brew('q', 'blade', edge), { own: cls(more) }), campaign: W, result: mine }).length);
""", 500)
        for cls in ("cleric", "wizard", "druid", "sorcerer", "warlock"):
            self.assertEqual(got[cls]["group"], "thin", (cls, got[cls]))
            self.assertIn("Cold Edge changes attacks with a weapon, and that is hardly seen here: a spellcaster casts spells in these fights. This does not say that it is balanced.", got[cls]["says"])
        self.assertIn("stood beside a hero with no subclass, and this does not say that it is balanced.", got["wizard"]["says"])
        for cls in ("cleric", "druid"):      # what the Life Domain does for its friends is played since measure 2
            self.assertNotIn("no subclass", got[cls]["says"])
        self.assertEqual((got["fighter"]["group"], got["fighter"]["says"]), ("level", ""))
        self.assertEqual((got["half"]["group"], got["few"]["group"]), ("level", "thin"), "when that is most of what it has")
        self.assertIn("Cold Edge changes attacks", got["half"]["says"])
        self.assertEqual(got["over"]["group"], "off", "one that came out strong was seen")
        self.assertNotIn("balanced", got["over"]["says"])
        self.assertEqual(got["none"]["says"], "")
        self.assertEqual(set(got["others"].values()), {1})
        self.assertEqual(got["lean"], [1, 0])
        self.assertEqual(got["bare"]["group"], "level")
        self.assertIn("no subclass, and this does not say", got["bare"]["says"])
        self.assertEqual(got["first"], [], "the first campaign says what it always said")
        self.assertEqual((got["up"]["group"], got["up"]["keep"]), ("change", False))
        self.assertIn("the change may only make up for that", got["up"]["doubts"])
        self.assertEqual(got["own"], [1, 0])

    def test_a_strong_one_beside_a_hero_with_no_subclass_is_not_cut_by_keep_all(self):
        got = rules("""
const cut = { ...written(0.3), after: 0.01, applied: [{ at: { featureIndex: 0, effectIndex: 0, path: 'dice' }, from: '3d8', to: '1d8' }], check: { before: 0.3, after: 0.01 } };
const up = { ...written(-0.3), after: -0.01, applied: [{ at: { featureIndex: 0, effectIndex: 0, path: 'dice' }, from: '3d8', to: '4d8' }], check: { before: -0.3, after: -0.01 } };
const edge = f('Cold Edge', { type: 'damage_rider', dice: '3d8', damageType: 'cold', trigger: 'on_hit' });
const row = (c, result, campaign = W) => { const it = { ...item(brew('q', c, edge)), status: 'done', campaign, result }; return [b.groupOf(it), b.inKeepAll(it), b.doubtsOf(it).join(' ')]; };
for (const c of ['rogue', 'monk', 'fighter']) out[c] = row(c, cut);
out.weak = row('rogue', up); out.first = row('rogue', { ...cut, by: null }, null);
""")
        why = "It stood beside a hero with no subclass, so nobody can say that it is too strong."
        self.assertEqual((got["rogue"], got["monk"]), (["change", False, why],) * 2, "it stays in the list, to be taken one by one")
        self.assertEqual((got["fighter"], got["weak"]), (["change", True, ""],) * 2)
        self.assertEqual(got["first"][1:], [True, ""], "the first campaign goes on as it did")

    def test_whoever_asks_what_is_old_says_which_measure_is_the_standard(self):
        got = rules("out.is = m.STANDARD; out.names = [first, second, undefined, { campaign: 'own-a1', measure: 1 }].map(m.nameOf); out.by = m.namedBy(second);")
        self.assertEqual(got, {"is": "written-1", "names": ["the first test campaign", "the standard test campaign", "the first test campaign", "your own test campaign"],
                               "by": "the standard test campaign (written-1, measure 2)"})
        calls = [(p.name, c) for p in sorted((ROOT / "app/homebrew").glob("*.js")) for c in re.findall(r"(?<!function )isOldBalance\(([^)]*)\)", p.read_text(encoding="utf-8"))]
        self.assertGreaterEqual(len(calls), 5)
        for name, args in calls:
            self.assertRegex(args, r", STANDARD$", name)

    def test_the_guide_reads_the_written_campaign(self):
        got = rules("""
const { buildGuide } = await import(app + 'sim/playguide.js'); const c = {}; for (const k of ['classes', 'equipment', 'monsters', 'spells']) c[k] = await read(`compendium/${k}.json`);
const { mechanics } = await read('spell-mechanics.json');
const its = r.finished(brew('glow', 'fighter', f('Edge', { type: 'damage_rider', dice: '3d8', damageType: 'force', trigger: 'on_hit', oncePerTurn: true }),
  f('Reed Gaze', { type: 'resource', name: 'Reeds', max: 4, recharge: 'long' }, { type: 'action_option', name: 'Reed Gaze', action: 'bonus', cost: { resource: 'Reeds', amount: 1 }, save: { ability: 'wis', dc: 'spell' }, conditions: ['stunned'] }),
  f('Reed Calm', { type: 'condition_immunity', conditions: ['Charmed'] })));
const cfg = { brew: its, sources: { classes: c.classes, equipment: c.equipment, species: [], backgrounds: [], feats: [], srdEffects: await read('srd-effects.json'), homebrew: [] }, monsters: c.monsters, spells: c.spells, mechanics, seeds: 2, maxLevel: 12 };
const g = buildGuide({ ...cfg, campaign }); out.by = g.by; out.says = [...g.combat, ...g.comparative].map((x) => `${x.headline}: ${x.detail}`); out.limits = g.limits; out.inert = g.execution.inert;
// Laid beside the reference subclasses it goes by the campaign those were played in.
const { AXES } = await import(app + 'sim/vectors.js'); const stats = Object.fromEntries(AXES.map((k) => [k, { mean: 0, sd: 1 }]));
const corpus = { axes: AXES, stats, vectors: [{ id: 'q', name: 'Q', class: 'monk', vec: AXES.map(() => 0) }] };
out.like = buildGuide({ ...cfg, campaign, seeds: 1, maxLevel: 3, corpus }).comparative.at(-1).headline;
""")
        self.assertEqual(got["by"], WRITTEN)
        said = "\n".join(got["says"])
        self.assertNotRegex(said, r"NaN|undefined|Infinity|Reeds: [^\n]*never spent it")
        self.assertRegex(said, r"Your biggest power spike is level \d+: Damage per action goes from [\d.]+ to [\d.]+")
        self.assertRegex(said, r"Reeds: 4 at level 10.*Simulation spends about 0\.\d*[1-9]\d* per encounter")
        self.assertRegex(said, r"help for its friends more\. Measured in the standard test campaign\. Composite \+\d+%, which is outside the ±5% band")
        self.assertEqual(got["inert"], {"condition_immunity": 1}, "a condition is played here, and no foe charms")
        self.assertIn("no foe in these fights lays that condition", " ".join(got["limits"]))
        self.assertNotEqual(got["like"], "Positioning unavailable")

    def test_the_printed_page_says_the_same(self):
        got = rules("""
const { emitHtml } = await import(app + 'homebrew/emit-html.js'); const g = await import(app + 'sim/scales/how-good.js');
const its = r.finished(brew('glow', 'monk', plate));
const analysis = { composite: 0.07, axes: { dDmg: 0.1, dSurv: 0.08, dCtl: 0.03 }, sibling: { name: 'Open Hand' }, inBand: false, word: 'over', left: [], changes: [], by: second, band: 0.05, metricVersion: m.namedBy(second), thin: '', cautions: [g.bareWords('Open Hand')] };
const text = (html) => html.slice(html.indexOf('<body>')).replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
out.over = text(emitHtml({ brew: its, analysis }));
out.unjudged = text(emitHtml({ brew: its, across: { judged: false, by: second, line: 'Not judged against Cleric (Life Domain).', why: [], parts: [], notJudged: 'Reed Call helps others.' } }));
out.good = g.howGood(W); out.plain = text(emitHtml({ brew: its }));
const near = { ...analysis, composite: 0.02, inBand: true, word: 'level' };
out.level = text(emitHtml({ brew: its, analysis: { ...near, cautions: [g.bareWords('Open Hand', false)] } })); out.sure = text(emitHtml({ brew: its, analysis: { ...near, cautions: [] } }));
""")
        over = got["over"]
        for words in ("in the standard test campaign, from level 1 to 20", "outside the &plusmn;5% band", "Help for friends +3%", "it may look stronger than it is", "the standard test campaign (written-1, measure 2)",
                      "How good this measure is", got["good"]["found"], *got["good"]["missing"]):
            self.assertIn(words, over)
        for words in ("Not judged", "Reed Call helps others.", "this does not mean that it is weak, or strong", got["good"]["found"]):
            self.assertIn(words, got["unjudged"])
        self.assertIn("stood beside a hero with no subclass, and this does not say that it is balanced.", got["level"])
        self.assertNotIn("No changes were needed", got["level"])
        self.assertIn("Nothing was changed.", got["level"])
        self.assertIn("No changes were needed", got["sure"])
        self.assertNotIn("How good this measure is", got["plain"], "nothing was measured, so nothing is said of the measure")

    def test_the_printed_page_calls_no_help_for_friends_live_and_a_dead_subclass_not_balanced(self):
        got = rules("""
const { emitHtml } = await import(app + 'homebrew/emit-html.js');
const its = r.finished(brew('glow', 'fighter', f('Hum', { type: 'friend_help', gives: 'ac', amount: 1, to: 'all', when: 'always' }), plate));
const text = (html) => html.slice(html.indexOf('<body>')).replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
const say = (composite, more = {}) => text(emitHtml({ brew: its, analysis: { composite, axes: { dDmg: 0.1, dSurv: 0.08, dCtl: 0.03 }, sibling: { name: 'Champion' }, inBand: Math.abs(composite) <= 0.05, word: Math.abs(composite) <= 0.05 ? 'level' : 'over', left: [], changes: [], by: second, band: 0.05, thin: '', cautions: [], ...more } }));
const low = brew('q', 'fighter', f('Hide', { type: 'ac_formula', base: 5, ability: 'dex' }));
const thin = b.thinWords({ ...item(low), campaign: W, result: { ...written(-0.049), idle: [0] } });
out.near = say(0.052); out.level = say(0.049); out.dead = say(-0.049, { thin });
""")
        self.assertNotIn("friend_help", got["near"])
        self.assertIn("Help for friends: played in the test fights, not on the sheet", got["near"])
        self.assertIn("1 live mechanic:", got["near"], "the armour is on the sheet")
        self.assertIn("Composite +5.2%", got["near"])
        self.assertIn("Composite +4.9%", got["level"])
        self.assertIn("Too little was measured to say", got["dead"])
        for words in ("No changes were needed", "No large difference seen"):
            self.assertNotIn(words, got["dead"])


OLD_ROW = {"against": "Champion", "before": 0.35, "after": 0.35, "axes": {"dDmg": 0.7, "dSurv": 0}, "check": None, "applied": [], "left": [], "by": FIRST}
# Made up: an answer of measure 1 of the standard campaign, which no version that went out ever gave.
OLDER_ROW = {**OLD_ROW, "before": 0.2, "after": 0.2, "axes": {"dDmg": 0.4, "dSurv": 0.1, "dCtl": 0.1}, "band": 0.06, "by": {"campaign": "written-1", "measure": 1}}


@unittest.skipUnless(NODE, "node is not installed")
class OnTheScreen(balance.Bench):
    bench_ = balance.OnTheScreen.bench
    all_in, done, library, section, homebrew = (getattr(balance.OnTheScreen, k) for k in ("all_in", "done", "library", "section", "homebrew"))
    BOOK = {"Rime Almanac": book_of(sub("Hot One", "fighter", plate(14)), sub("Level One", "fighter", plate(12)), sub("New One", "fighter", plate(13)))}

    def opened(self, books=None, old=(), width=None, older=(), **kw):
        self.shelf = self.sandbox.dir / "library"
        page = self.bench_(books or self.BOOK, **kw)
        if width:
            page.set_viewport_size({"width": width, "height": 780})
        if old or older:
            self.before(page, old, older=older)
        return page

    def before(self, page, names, title="Rime Almanac", older=()):
        """As this device stood with the release before: these were measured in the first campaign, and `older` in measure 1 of the standard one."""
        page.evaluate("""async (list) => { const b = await import('/homebrew/balance.js'); const { fromBook } = await import('/homebrew/door.js'); const { stage } = await import('/homebrew/rules.js');
          const rows = list.map(([rec, row]) => { const { _from, ...brew } = stage(structuredClone(fromBook(rec)), null); const key = b.answerKey({ key: b.keyOf(brew) }); return [row.band ? key.replace('c1m4-', 'cwritten-1m1-') : key, row]; });
          localStorage.setItem('toonanvil.balanced', JSON.stringify({ measure: 4, rows })); }""",
                      [[x, OLDER_ROW if x["name"] in older else OLD_ROW] for x in self.books[title] if x["name"] in (*names, *older)])
        page.reload()
        page.wait_for_selector(".hb-drop")

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), page.viewport_size["width"])
        for where in (LIST, ".hb-old"):
            if page.locator(where).count():
                small = page.evaluate("""(q) => [...document.querySelectorAll(`${q} button, ${q} summary`)].filter((n) => n.offsetParent && n.getBoundingClientRect().height < 44).map((n) => n.innerText)""", where)
                self.assertEqual(small, [], "big enough for a thumb")
                self.assertNotRegex(page.inner_text(where), r"undefined|\[object|\bnull\b|\u2014|NaN")

    def test_old_answers_stand_apart_and_wait_for_a_press(self):
        page = self.opened(old=("Hot One", "Level One"), width=360)
        was = page.evaluate("() => localStorage.getItem('toonanvil.balanced')")
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.shows(page, "Measured: 1 of 1", LIST)
        self.assertIn("New One", self.section(page, "Would change (1)"))
        self.shows(page, "2 were measured before, in the first test campaign. That was another measure, so do not compare the numbers.", LIST)
        fold = page.locator(".hb-before details")
        self.assertFalse(fold.evaluate("(n) => n.open"), "folded")
        fold.locator("summary").click()
        said = fold.inner_text()
        for words in ("Measured in the first test campaign (2)", "Hot One", "Level One", "Old measure", "Then, against Champion: 35% over. Within 10% counted as no large difference."):
            self.assertIn(words, said)
        self.assertEqual(fold.locator("button:has-text('Keep')").count(), 0, "nothing is offered for them")
        self.shows(page, "Keep all 1", LIST)
        self.fits(page)
        kept = dict(json.loads(was)["rows"])
        self.press(page, "Measure these 2 again", LIST)
        self.done(page)
        self.shows(page, "Measured: 3 of 3", LIST)
        self.assertEqual(page.locator(".hb-before").count(), 0)
        self.assertIn("Hot One", self.section(page, "Would change (2)"))
        self.assertIn("Level One", self.section(page, "No large difference seen (1)"))
        self.until(page, "() => JSON.parse(localStorage.getItem('toonanvil.balanced')).rows.length === 5")
        rows = dict(json.loads(page.evaluate("() => localStorage.getItem('toonanvil.balanced')"))["rows"])
        self.assertEqual({k: rows[k] for k in kept}, kept, "the old answers are kept as they were")
        self.assertEqual(self.homebrew(), [], "and nothing was saved")
        self.assertEqual(page.crashed, [])

    def test_answers_of_an_older_measure_are_kept_folded_and_named(self):
        page = self.opened(old=("Hot One",), older=("Level One",), width=360)
        said = page.inner_text(".hb-old")
        self.assertIn("Your old answers come from the first test campaign and the standard test campaign, measure 1.", said)
        self.assertIn("Before, dice made up the fights", said)
        self.fits(page)
        was = dict(json.loads(page.evaluate("() => localStorage.getItem('toonanvil.balanced')"))["rows"])
        jobs = []
        page.on("worker", lambda w: jobs.append(w.url))
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.shows(page, "Measured: 1 of 1", LIST)
        self.shows(page, "2 were measured before: 1 in the first test campaign and 1 in the standard test campaign, measure 1. Those were other measures, so do not compare the numbers.", LIST)
        folds = page.locator(".hb-before details")
        self.assertEqual([folds.nth(i).locator("summary").inner_text() for i in range(folds.count())], ["Measured in the first test campaign (1)", "Measured in the standard test campaign, measure 1 (1)"])
        self.assertEqual([folds.nth(i).evaluate("(n) => n.open") for i in range(2)], [False, False], "folded")
        folds.nth(1).locator("summary").click()
        self.assertIn("Then, against Champion: 20% over. Within 6% counted as no large difference.", folds.nth(1).inner_text())
        self.assertIn("Level One", folds.nth(1).inner_text())
        self.assertNotIn("Hot One", folds.nth(1).inner_text())
        self.assertEqual(page.locator(".hb-before button:has-text('Keep')").count(), 0)
        self.fits(page)
        self.until(page, "() => JSON.parse(localStorage.getItem('toonanvil.balanced')).rows.length === 3")
        self.press(page, "Measure these 2 again", LIST)
        self.done(page)
        self.shows(page, "Measured: 3 of 3", LIST)
        self.assertEqual(page.locator(".hb-before").count(), 0)
        self.until(page, "() => JSON.parse(localStorage.getItem('toonanvil.balanced')).rows.length === 5")
        rows = dict(json.loads(page.evaluate("() => localStorage.getItem('toonanvil.balanced')"))["rows"])
        self.assertEqual({k: rows[k] for k in was}, was, "both are kept as they were")
        self.assertEqual(page.crashed, [])

    def test_the_notice_of_a_raise_alone_does_not_speak_of_other_fights(self):
        page = self.opened(older=("Hot One",), width=360)
        self.shows(page, "Balance is measured in a new way.", ".hb-old")
        said = page.inner_text(".hb-old")
        for words in ("The adventures are the same, and what counts in them is worked out anew.", "more than 5 points", "it had to be more than 6 points", "do not compare an old number with a new one",
                      "Your old answers come from the standard test campaign, measure 1.", "What to do: nothing"):
            self.assertIn(words, said)
        self.assertNotIn("dice made up the fights", said)
        self.fits(page)
        self.press(page, "I have read it")
        page.wait_for_selector(".hb-old", state="detached")

    def test_a_saved_one_that_an_older_measure_of_the_same_fights_balanced(self):
        guard = json.loads(json.dumps(GUARD))
        guard.update(balancedBy={"campaign": "written-1", "measure": 1})
        guard["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
        self.keep("homebrew", guard)
        page = self.opened()
        self.shows(page, "This one still has a number that the old measure changed: Storm Guard. It stays as it is until you keep another.", ".hb-old")
        said = page.inner_text(".hb-old")
        self.assertIn("The adventures are the same", said)
        self.assertNotIn("dice made up the fights", said)
        self.assertNotIn("wrong way round", said)
        self.assertEqual(self.disk("homebrew", "storm-guard"), guard, "nothing is moved unasked")

    def test_the_notice_goes_when_nothing_old_is_left(self):
        page = self.opened(old=("Hot One", "Level One"))
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.shows(page, "Measured: 1 of 1", LIST)
        self.assertEqual(page.locator(".hb-old").count(), 1, "two are left")
        self.press(page, "Measure these 2 again", LIST)
        self.shows(page, "Measured: 3 of 3", LIST)
        page.wait_for_selector(".hb-old", state="detached", timeout=5000)
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.shows(page, "Your homebrew", "main")
        self.assertEqual(page.locator(".hb-old").count(), 0)

    def test_a_weapon_gift_on_a_wizard_is_called_balanced_nowhere(self):
        """It was a cleric. Since measure 2 the Life Domain helps its friends in a fight, so a cleric no longer stands beside a hero with no subclass."""
        edge = {"id": "edge", "level": 3, "name": "Cold Edge", "mappingStatus": "unmapped", "effects": [], "text": "When you hit a creature with a weapon attack, the target takes an extra 3d8 cold damage."}
        page = self.opened({"Rime Almanac": book_of(sub("Rime Priest", "wizard", edge))}, real=True, width=360)
        self.library(page)
        self.all_in(page)
        hardly = "Cold Edge changes attacks with a weapon, and that is hardly seen here"
        beside = "stood beside a hero with no subclass, and this does not say that it is balanced."
        listed = self.section(page, "Too little was measured to say (1)")
        self.assertIn(hardly, listed)
        self.assertIn(beside, listed)
        self.fits(page)
        page.click("button[aria-label='Open: Rime Priest']")
        self.press(page, "Measure balance & playstyle", ".hb-review")
        self.until(page, "() => /sets of dice/.test(document.querySelector('.hb-review')?.innerText || '')", timeout=90)
        bench = page.inner_text(".hb-review")
        for words in ("Too little was measured to say", hardly, beside):
            self.assertIn(words, bench)
        self.assertEqual(page.locator(".hb-review .chip.ok", has_text="%").count(), 0, "no green badge")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 360)
        with page.expect_download() as got:
            self.press(page, "Subclass page (HTML)", ".hb-review")
        html = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", Path(got.value.path()).read_text(encoding="utf-8")))
        self.assertNotIn("No changes were needed", html)
        self.assertGreaterEqual(html.count(hardly), 2, "in the verdict and in the guide")
        self.assertGreaterEqual(html.count(beside), 2)
        self.assertEqual(page.crashed, [])

    def test_when_all_is_old_nothing_runs_by_itself(self):
        page = self.opened(old=("Hot One", "Level One", "New One"))
        jobs = []
        page.on("worker", lambda w: jobs.append(w.url))
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.shows(page, "3 were measured before", LIST)
        page.wait_for_timeout(400)
        self.assertEqual((jobs, page.locator(".hb-progress").count()), ([], 0))

    def test_the_change_is_told_once(self):
        page = self.opened(old=("Hot One",), width=360)
        notice = page.locator(".hb-old")
        self.shows(page, "Balance is measured in a new way.", ".hb-old")
        said = notice.inner_text()
        for words in ("a difference counts when it is more than 5 points", "it had to be more than 10 points", "do not compare an old number with a new one", "What to do: nothing", "Press Balance all"):
            self.assertIn(words, said)
        self.assertEqual(notice.count(), 1)
        self.fits(page)
        self.press(page, "I have read it")
        page.wait_for_selector(".hb-old", state="detached")
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.shows(page, "Your homebrew", "main")
        self.assertEqual(notice.count(), 0, "once")

    def test_who_never_measured_is_told_nothing(self):
        page = self.opened()
        self.shows(page, "Your homebrew", "main")
        self.assertEqual(page.locator(".hb-old").count(), 0)
        self.library(page)
        self.all_in(page)
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.shows(page, "Your homebrew", "main")
        self.assertEqual(page.locator(".hb-old").count(), 0, "an answer of the standard campaign is no news")

    def test_a_saved_one_that_the_first_campaign_balanced(self):
        """It has the numbers the first campaign gave it. The one notice names it, and a press measures it from its author's."""
        guard = json.loads(json.dumps(GUARD))
        guard.update(balancedBy=FIRST)
        guard["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
        self.keep("homebrew", guard)
        page = self.opened()
        self.shows(page, "This one still has a number that the old measure changed: Storm Guard. It stays as it is until you keep another.", ".hb-old")
        self.assertNotIn("wrong way round", page.inner_text(".hb-old"), "that was the measure before")
        page.wait_for_selector(".hb-row[data-brew='storm-guard'] .chip.warn:text-is('Changed by an older measure')")
        self.press(page, "Balance it again")
        self.done(page)
        self.assertIn("Measured with your own number.", self.section(page, "Would change (1)"))
        self.assertEqual(self.disk("homebrew", "storm-guard"), guard, "nothing is moved unasked")
        page.click("button[aria-label='Keep: Storm Guard']")
        self.came(lambda: self.disk("homebrew", "storm-guard").get("balancedBy"), WRITTEN)
        page.reload()
        page.wait_for_selector(".hb-row[data-brew='storm-guard'] .chip:text-is('Numbers changed')")
        self.assertEqual(page.locator(".hb-old").count(), 0)

    def test_the_list_the_bench_and_the_page_say_the_same(self):
        edge = {"id": "edge", "level": 3, "name": "Cold Edge", "mappingStatus": "unmapped", "effects": [], "text": "When you hit a creature with a weapon attack, the target takes an extra 3d8 cold damage."}
        page = self.opened({"Rime Almanac": book_of(sub("Cold One", "fighter", edge), sub("Warm One", "rogue", {**edge, "text": edge["text"].replace("cold", "fire")}))}, real=True, width=360)
        self.library(page)
        self.all_in(page)
        folds = page.locator(f"{LIST} > details:not([open]) > summary")
        while folds.count():
            folds.first.click()
        said = page.locator(f"{LIST} [data-balanced]", has_text="Cold One").inner_text()
        over = re.search(r"Against Champion: (\d+)% over", said)
        self.assertTrue(over, said)
        self.assertRegex(page.locator(f"{LIST} [data-balanced]", has_text="Warm One").inner_text(), "it may look stronger than it is")
        listed = page.inner_text(LIST)
        for words in ("the harm it keeps off its friends", "Within 5 points no large difference was seen", "71.5%", "The target was 80%, so the target was missed", "There is no map."):
            self.assertIn(words, listed)
        self.fits(page)
        page.click("button[aria-label='Open: Cold One']")
        self.press(page, "Measure balance & playstyle", ".hb-review")
        self.until(page, "() => /sets of dice/.test(document.querySelector('.hb-review')?.innerText || '')", timeout=90)
        bench = page.inner_text(".hb-review")
        for words in (f"+{over[1]}%", "Outside the band", "against Champion · the standard test campaign, with 12 sets of dice", "help for its friends"):
            self.assertIn(words, bench)
        page.locator(".hb-review .hb-howgood summary").click()
        self.shows(page, "It found 71.5% of the biggest ones.", ".hb-review")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 360)
        with page.expect_download() as got:
            self.press(page, "Subclass page (HTML)", ".hb-review")
        html = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", Path(got.value.path()).read_text(encoding="utf-8")))
        for words in (f"Composite +{over[1]}%", "outside the &plusmn;5% band", "in the standard test campaign", "Against Champion, the SRD subclass for your class", f"Composite +{over[1]}%, which is outside the ±5% band", "It found 71.5% of the biggest ones."):
            self.assertIn(words, html)
        self.assertNotIn("test campaign 1", html)
        self.assertEqual(page.crashed, [])

    def test_a_class_for_its_friends_is_not_judged_and_says_why(self):
        """Such as one that gives orders: what it does, its friends do, and no fight plays that. It is not called weak."""
        gives = {"id": "g", "level": 3, "name": "Loud Order", "mappingStatus": "unmapped", "effects": [], "text": "As a Bonus Action you shout, and one ally who can hear you makes an attack."}
        self.keep("homebrew", {"id": "caller", "kind": "class", "name": "Caller", "custom": True, "primaryAbility": "Strength", "hitDie": 10, "savingThrows": ["str", "cha"], "armorTraining": "All armor",
                               "weaponProficiencies": "Simple and Martial weapons", "casting": None, "spellList": [], "subclasses": [], "measuredAgainst": "cleric", "features": [
                                   {"id": f"o{n}", "level": n, "name": f"Order {n}", "text": "An ally of your choice moves and strikes at once.", "effects": []} for n in (1, 2, 5, 6)]})
        page = self.opened({"Rime Almanac": book_of(sub("Horn One", "caller", gives, {**plate(14), "id": "p"}), sub("Horn Two", "caller", gives, {**plate(13), "id": "p"}))}, real=True, width=360)
        self.library(page)
        self.all_in(page)
        said = self.section(page, "Not judged (2)")
        self.assertIn("Not judged against Cleric (Life Domain), the class you chose", said)
        self.assertRegex(said, r"Order 1.* help others, and no rule of theirs that these fights play says what they get")
        self.assertIn("So nothing is said of it: this does not mean that it is weak, or strong.", said)
        self.assertNotRegex(said, r"% (under|over|weaker|stronger)")
        self.fits(page)
        page.click("button[aria-label='Open: Horn One']")
        self.press(page, "Measure balance & playstyle", ".hb-review")
        self.until(page, "() => /Not judged against/.test(document.querySelector('.hb-review')?.innerText || '')", timeout=90)
        bench = page.inner_text(".hb-review")
        self.assertIn("this does not mean that it is weak, or strong", bench)
        self.assertRegex(bench, "help others")
        with page.expect_download() as got:
            self.press(page, "Subclass page (HTML)", ".hb-review")
        html = Path(got.value.path()).read_text(encoding="utf-8")
        self.assertIn("Not judged against Cleric (Life Domain)", html)
        self.assertRegex(html, "help others")

    def test_how_long_it_takes_goes_by_this_device(self):
        page = self.opened(old=("Hot One", "Level One"))
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.shows(page, "This takes less than a minute.", ".hb-before")
        page.evaluate("() => localStorage.setItem('toonanvil.balanceEach', JSON.stringify({ mark: 'cwritten-1m2', ms: 600000 }))")
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        lanes = page.evaluate("async () => (await import('/homebrew/balance-lanes.js')).lanesHere()")
        self.shows(page, f"This takes about {round(20 / lanes)} minutes on this device.", ".hb-before")


if __name__ == "__main__":
    unittest.main()
