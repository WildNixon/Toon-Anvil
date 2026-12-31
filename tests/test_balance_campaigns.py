"""Every answer says which test campaign it came from, and two campaigns are never read as one.

The first and the written campaign have a band, a measure number and a list of
what they weigh of their own. What a device keeps goes by the mark in its key.
The last tests are in a browser, with a campaign as short as a sum.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_balance as balance      # not its classes by name, or their tests would run here again
from tests.test_balance import LIST, book_of, plate, sub
from tests.test_items import NODE, ROOT, ask
from tests.test_v36_homebrew import GUIDE, QUICK, Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

LOAD = """
const b = await import(app + 'homebrew/balance.js'); const r = await import(app + 'homebrew/rules.js');
const x = await import(app + 'sim/executable.js'); const t = await import(app + 'sim/tune.js'); const m = await import(app + 'sim/measured.js');
const campaign = await read('test-campaign.json'); const W = campaign.id;
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects, suggestions: effects.map((effect) => ({ effect, confidence: 1 })) });
const brew = (id, cls, ...features) => ({ id, name: id, class: cls, kind: 'subclass', features });
const plate = f('Frost Plate', { type: 'ac_formula', base: 14, ability: 'dex' });
const act = (name, more) => f(name, { type: 'action_option', name, action: 'bonus', ...more });
const fear = act('Lamp Scare', { save: { ability: 'wis', dc: 'spell' }, conditions: ['frightened'] });
const push = act('Lamp Push', { save: { ability: 'str', dc: 'spell' }, forcedMove: 15 });
const item = (brew, more = {}) => ({ key: b.keyOf(brew), id: brew.id, name: brew.name, brew, where: 'saved', from: 'here', ...more });
const first = { campaign: 1, measure: 4 }; const second = { campaign: W, measure: 3 };
const answer = (after, more = {}) => ({ against: 'x', before: after, after, applied: [], left: [], axes: { dDmg: after, dSurv: after }, check: null, by: first, ...more });
const written = (after, more = {}) => answer(after, { by: second, band: 0.05, axes: { dDmg: after, dSurv: after, dCtl: after }, ...more });
const store = () => { const all = new Map(); return { all, get: (k) => all.get(k) || null, set: (k, v) => all.set(k, v) }; };
const { MEASURED_BY } = m;
const out = {};
"""


def rules(script, timeout=240):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));", timeout)


@unittest.skipUnless(NODE, "node is not installed")
class TheMark(unittest.TestCase):
    def test_each_campaign_has_a_mark_and_a_measure_of_its_own(self):
        got = rules("""
out.keys = [null, 1, W, campaign, 'own-ab1m4'].map((c) => b.answerKey({ key: 'k', campaign: c }));
out.measure = m.MEASURE_VERSION;
out.by = [m.byOf(null), m.byOf(campaign)];
try { m.markOf({ id: 'The Secret Of The Mill' }); } catch (e) { out.unknown = e.message; }
const row = (k) => [k, answer(0)];
out.kept = b.currentRows([row('c1m4-a-b-9'), row('cwritten-1m3-a-b-9'), row('cown-ab1m4m3-a-b-9'), row('a-b-9'), row('c1m3-a-b-9'), row('cwritten-1m0-a'), row('cwritten-0m1-a'), row('c1m4'), ['c1m4-x', null], null]).map(([k]) => k);
out.none = [b.currentRows(null), b.currentRows({})];
""")
        self.assertEqual(got["keys"], ["c1m4-k", "c1m4-k", "cwritten-1m3-k", "cwritten-1m3-k", "cown-ab1m4m3-k"])
        self.assertEqual(got["measure"], 4, "one number for the store, the notice and 'plays like': raising it throws all three away")
        self.assertEqual(got["by"], [{"campaign": 1, "measure": 4}, {"campaign": "written-1", "measure": 3}])
        self.assertIn("no known id", got["unknown"])
        self.assertEqual(got["kept"], ["c1m4-a-b-9", "cwritten-1m3-a-b-9", "cown-ab1m4m3-a-b-9"])
        self.assertEqual(got["none"], [[], []])

    def test_when_it_is_full_the_other_campaign_goes_first(self):
        got = rules("""
const all = new Map([['c1m4-a', 1], ['c1m4-b', 2], ['cwritten-1m3-a', 3], ['cwritten-1m3-b', 4]]);
const now = (key, chosen) => { const c = new Map(all); b.keepRow(c, key, 9, 4, chosen); return [...c.keys()]; };
out.first = now('c1m4-c', null); out.written = now('cwritten-1m3-c', W); out.odd = now('c1m4-c', W);
const one = new Map([['cwritten-1m3-a', 1], ['cwritten-1m3-b', 1]]); b.keepRow(one, 'c1m4-a', 9, 2, W); out.last = [...one.keys()];
""")
        self.assertEqual(got["first"], ["c1m4-a", "c1m4-b", "cwritten-1m3-b", "c1m4-c"])
        self.assertEqual(got["written"], ["c1m4-b", "cwritten-1m3-a", "cwritten-1m3-b", "cwritten-1m3-c"])
        self.assertEqual(got["odd"], ["c1m4-b", "cwritten-1m3-a", "cwritten-1m3-b", "c1m4-c"])
        self.assertEqual(got["last"], ["cwritten-1m3-b", "c1m4-a"], "what was measured just now is not what goes")

    def test_an_older_measure_of_the_written_campaign_is_kept(self):
        """From measure 3 on this is what a device holds: it is shown as old, and nobody has to measure it again."""
        got = rules("""
const row = (k) => [k, answer(0)];
out.kept = b.currentRows(['cwritten-1m2-a-b-9', 'cwritten-1m3-a-b-9', 'cwritten-1m4-a-b-9', 'cown-ab1m2-a-b-9', 'c1m3-a-b-9', 'cwritten-0m1-a'].map(row)).map(([k]) => k);
const all = new Map([['cown-ab1m3-a', 1], ['cwritten-1m3-a', 2], ['cwritten-1m2-a', 3], ['cwritten-1m2-b', 4]]);
const now = (key, chosen, most) => { const c = new Map(all); b.keepRow(c, key, 9, most, chosen); return [...c.keys()]; };
out.full = now('cwritten-1m3-c', W, 4); out.fuller = now('cwritten-1m3-c', W, 2); out.first = now('c1m4-c', null, 4);
out.old = b.oldAnswers([...all.keys(), 'c1m4-a', 'c1m4-c'].map((k) => [k, written(0)]), W).map(([k]) => k);
out.names = [first, second, { campaign: W, measure: 2 }, undefined].map(m.oldNameOf);
""")
        self.assertEqual(got["kept"], ["cwritten-1m2-a-b-9", "cwritten-1m3-a-b-9", "cown-ab1m2-a-b-9"])
        self.assertEqual(got["full"], ["cown-ab1m3-a", "cwritten-1m3-a", "cwritten-1m2-b", "cwritten-1m3-c"], "the oldest of an older measure goes first")
        self.assertEqual(got["fuller"], ["cwritten-1m3-a", "cwritten-1m3-c"], "and then what is of another campaign")
        self.assertEqual(got["first"], ["cown-ab1m3-a", "cwritten-1m3-a", "cwritten-1m2-b", "c1m4-c"])
        self.assertEqual(got["old"], ["cwritten-1m2-b", "c1m4-c"], "one with an answer of today is no news")
        self.assertEqual(got["names"], ["the first test campaign", "the standard test campaign", "the standard test campaign, measure 2", "the first test campaign"])

    def test_what_was_balanced_says_the_campaign_and_never_its_name(self):
        got = rules("""
const { campaignOf } = await import(app + 'sim/owncampaign.js'); const monsters = await read('compendium/monsters.json');
const mine = campaignOf({ name: 'The Secret Of The Mill', fights: [{ name: 'The Traitor', level: 5, foes: [{ id: 'ogre', count: 2 }] }], monsters, base: campaign }).campaign;
const a = brew('a', 'fighter', plate); const applied = [{ at: { featureIndex: 0, effectIndex: 0, path: 'base' }, from: 14, to: 12 }];
const kept = (by) => r.finished(r.withBalance(a, b.tunedOf(a, answer(0.4, { applied, by }))));
out.by = [kept(first), kept(second), kept({ ...m.byOf(mine), name: mine.name })].map((k) => k.balancedBy);
out.id = mine.id;
out.silent = JSON.stringify(kept(m.byOf(mine))).match(/Secret|Traitor|Mill/);
// By default, as the bench asks: the first campaign.
out.plain = r.withBalance(a, { applied, variant: b.tunedOf(a, answer(0.4, { applied })).variant }).balancedBy;
const old = (by) => { const k = kept(first); return { ...k, balancedBy: by }; };
const [none, three, now, wr, own] = [undefined, { campaign: 1, measure: 3 }, first, second, m.byOf(mine)].map(old);
out.now = [none, three, now, wr, own].map((k) => r.isOldBalance(k));
out.later = [none, three, now, wr, own].map((k) => r.isOldBalance(k, W));
out.unknown = r.isOldBalance(old({ campaign: 'written-0', measure: 9 }));
out.unmoved = r.isOldBalance(brew('a', 'fighter', plate), W);
""")
        self.assertEqual(got["by"], [{"campaign": 1, "measure": 4}, {"campaign": "written-1", "measure": 3}, {"campaign": got["id"], "measure": 3}])
        self.assertRegex(got["id"], r"^own-[a-z0-9]+$")
        self.assertIsNone(got["silent"])
        self.assertEqual(got["plain"], {"campaign": 1, "measure": 4})
        self.assertEqual(got["now"], [True, True, False, False, False], "measure 3 of the written campaign is not under 4")
        self.assertEqual(got["later"], [True, True, True, False, False], "with the written one as the standard, what the first balanced is asked about")
        self.assertTrue(got["unknown"], "a campaign that is not here any more")
        self.assertFalse(got["unmoved"])


@unittest.skipUnless(NODE, "node is not installed")
class TheRun(unittest.TestCase):
    def test_a_neighbour_of_one_campaign_is_never_used_in_the_other(self):
        got = rules("""
const seen = [];
const lane = { measure: async (br, sibling, own, c = null) => { const id = m.idOf(c); seen.push([br.id, id, sibling?.a || null]); return { ...(c ? written(0) : answer(0)), sibling: { a: `${br.class} of ${id}`, b: null, c: null } }; }, close() {} };
const cache = store(); const { SIBLING } = t;
const run = b.makeRun({ openLanes: () => [lane], siblings: SIBLING, cache });
const [one, two] = [brew('a', 'fighter', plate), brew('b', 'fighter', plate)].map((x) => item(x));
const own = item(brew('c', 'blade', plate), { own: { cls: { id: 'blade', name: 'Blade', primaryAbility: 'Strength' }, subs: [], mark: 'zz' } });
run.add([one, two]); run.add([one, two, one, own], W);
await run.start();
Object.assign(out, { seen, keys: [...cache.all.keys()].map((k) => k.split('-').slice(0, k.startsWith('c1') ? 1 : 2).join('-')), items: run.items.map((i) => [i.id, m.idOf(i.campaign)]) });
const again = b.makeRun({ openLanes: () => [lane], siblings: SIBLING, cache });
again.add([one], W); again.add([one]);
out.again = again.items.map((i) => [i.status, i.result.by.campaign]);
""")
        self.assertEqual(got["items"], [["a", 1], ["b", 1], ["a", "written-1"], ["b", "written-1"], ["c", "written-1"]], "a class of the user's own goes along")
        self.assertEqual(got["seen"], [["a", 1, None], ["b", 1, "fighter of 1"], ["a", "written-1", None], ["b", "written-1", "fighter of written-1"], ["c", "written-1", None]])
        self.assertEqual(sorted(got["keys"]), ["c1m4"] * 2 + ["cwritten-1m3"] * 3, "one brew measured in both is two answers")
        self.assertEqual(got["again"], [["done", "written-1"], ["done", 1]])

    def test_all_three_ways_of_a_lane_hand_the_campaign_on(self):
        got = rules("""
globalThis.self = { postMessage: (x) => said.push(x) }; const said = [];
const { openLanes, pageLane } = await import(app + 'homebrew/balance-lanes.js');
await import(app + 'homebrew/balance-worker.js');
const b1 = b.keyOf && r.finished(brew('p', 'fighter', f('Edge', { type: 'damage_rider', dice: '1d4', damageType: 'force', trigger: 'on_hit' })));
// Asked for a campaign nobody has, each way says so by its name: so it came through. No campaign is played.
const ask = async (lane) => { try { await lane.measure(b1, null, null, 'written-0'); return 'played'; } catch (e) { return e.message; } };
out.page = await ask(pageLane());
await self.onmessage({ data: { brew: b1, sibling: null, own: null, campaign: 'written-0' } });
out.worker = said.at(-1).error;
const posted = [];
globalThis.Worker = class { constructor() { setTimeout(() => this.onmessage({ data: { ready: true } }), 5); } postMessage(x) { posted.push(x.campaign); if (Worker.breaks) this.onerror({}); else this.onmessage({ data: { result: 'ok' } }); } terminate() {} };
out.lane = await ask(openLanes()[0]); Worker.breaks = true;
out.broke = await ask(openLanes()[0]);
globalThis.Worker = class { constructor() { throw new Error('none'); } };
out.none = await ask(openLanes()[0]); out.posted = posted;
""")
        no = 'There is no test campaign "written-0" here.'
        self.assertEqual({k: got[k] for k in ("page", "worker", "broke", "none")}, dict.fromkeys(("page", "worker", "broke", "none"), no))
        self.assertEqual((got["lane"], got["posted"]), ("played", ["written-0", "written-0"]))

    def test_the_same_brew_judged_in_both(self):
        got = rules("""
const { judge } = await import(app + 'sim/judge.js');
const b1 = r.finished(brew('p', 'fighter', f('Edge', { type: 'damage_rider', dice: '3d8', damageType: 'force', trigger: 'on_hit', oncePerTurn: true })));
const [one, two] = [await judge(b1), await judge(b1, { campaign: W })];
out.by = [one.by, two.by]; out.band = [one.band ?? null, two.band]; out.axes = [one, two].map((a) => Object.keys(a.axes));
out.word = [one, two].map((a) => a.before > 0.05); out.ends = Math.abs(two.after) <= two.band;
const no = async (o) => { try { await judge(b1, o); return 'played'; } catch (e) { return e.message; } };
out.crossed = [await no({ campaign: W, sibling: one.sibling }), await no({ sibling: two.sibling })];
out.own = await no({ campaign: { ...campaign, id: 'own-a1' }, own: { cls: { id: 'x' }, subs: [] } });
""", 900)
        self.assertEqual(got["by"], [{"campaign": 1, "measure": 4}, {"campaign": "written-1", "measure": 3}])
        self.assertEqual(got["band"], [None, 0.05], "an answer of the first is as it was before there was another")
        self.assertEqual(got["axes"], [["dDmg", "dSurv"], ["dDmg", "dSurv", "dCtl"]])
        self.assertEqual((got["word"], got["ends"]), ([True, True], True))
        for said in got["crossed"]:
            self.assertIn("another test campaign", said)
        self.assertIn("not measured in a campaign of your own", got["own"])


@unittest.skipUnless(NODE, "node is not installed")
class TheWords(unittest.TestCase):
    def test_the_band_is_that_of_the_answer(self):
        got = rules("""
const a = brew('a', 'fighter', plate);
const group = (res, c = null) => b.groupOf({ ...item(a, { campaign: c }), status: 'done', result: res });
out.seven = [group(answer(0.07)), group(written(0.07), W), group(answer(-0.07)), group(written(-0.07), W)];
out.floor = [group(answer(-0.07, { left: [{ name: 'q' }] })), group(written(-0.07, { left: [{ name: 'q' }] }), W)];
// A row kept before there was a band, and one from before `by` as well.
const { by, ...bare } = answer(0.07);
out.kept = [answer(0.099), answer(0.101), bare].map((res) => group(res));
const check = (before, after) => ({ check: { before, after } });
out.sure = [b.isConfirmed(answer(0.08, check(0.08, 0.02))), b.isConfirmed(written(0.08, check(0.08, 0.02))), b.isConfirmed(answer(0.3, check(0.3, 0.29))), b.isConfirmed(written(0.3, check(0.3, 0.29))), b.isConfirmed(written(0.3, check(0.3, 0.297)))];
out.off = [b.isStillOff(answer(0.07)), b.isStillOff(written(0.07)), b.isStillOff(written(0.01, check(0.2, 0.06)))];
out.mostly = [b.mostly(answer(0.07)), b.mostly(written(0.07))];
out.word = [0.05, 0.10].map((band) => t.wordOf(0.07, [], band));
out.how = [t.HOW.band, t.HOW_WRITTEN.band, m.bandOf(undefined), m.bandOf({ band: 0.05 })];
""")
        self.assertEqual(got["seven"], ["level", "off", "level", "off"])
        self.assertEqual(got["floor"], ["level", "atleast"])
        self.assertEqual(got["kept"], ["level", "off", "level"], "a row without a band has the 10 points of the first campaign")
        self.assertEqual(got["sure"], [False, True, False, True, False])
        self.assertEqual(got["off"], [False, True, True])
        self.assertEqual(got["mostly"][0], None)
        self.assertIsNotNone(got["mostly"][1])
        self.assertEqual((got["word"], got["how"]), (["over", "level"], [0.10, 0.05, 0.10, 0.05]))

    def test_the_third_part_has_its_words(self):
        got = rules("""
const say = (axes, make) => b.mostly(make(0.3, { axes }));
out.helps = [say({ dDmg: 0.1, dSurv: 0.1, dCtl: 0.7 }, written), say({ dDmg: 0.1, dSurv: 0.1, dCtl: -0.7 }, written)];
out.hurt = [say({ dDmg: 0.1, dSurv: 0.7, dCtl: 0.1 }, written), say({ dDmg: 0.1, dSurv: -0.7, dCtl: 0.1 }, written), say({ dDmg: 0.1, dSurv: 0.7 }, answer)];
""")
        self.assertEqual(got["helps"], ["Mostly because it keeps more harm off its friends.", "Mostly because it keeps less harm off its friends."])
        self.assertEqual(got["hurt"], ["Mostly because the hero takes less harm.", "Mostly because the hero takes more harm.", "Mostly because the hero goes down less often."])

    def test_each_campaign_is_asked_what_it_weighs(self):
        got = rules("""
const book = { spells: await read('compendium/spells.json'), mechanics: (await read('spell-mechanics.json')).mechanics, notCast: campaign.notCast.spells };
b.useSpells(book);
const gives = (name, ...spells) => f(name, { type: 'always_prepared_spells', byLevel: { 3: spells } });
const both = (...features) => [null, W].map((c) => { const left = t.leftOut(brew('a', 'fighter', ...features), { classes: [] }, book, c); return [x.notWeighedWords(left), t.wordOf(-0.3, left)]; });
out.fear = both(fear); out.push = both(push); out.both = both(act('Lamp Shove', { expectedDamage: 7, forcedMove: 10 }));
out.area = both(act('Reed Burst', { expectedDamage: 9, aoe: true })); out.heals = both(gives('Warm Hand', 'Cure Wounds')); out.turn = both(act('Reed Blow', { action: 'magic', expectedDamage: 9 }));
out.charm = both(act('Reed Song', { conditions: ['Charmed'] })); out.words = both(f('Reed Heart'));
out.counts = [fear, push, gives('Warm Hand', 'Cure Wounds')].map((one) => [null, W].map((c) => b.countsOf(brew('a', 'fighter', one), c).counted));
out.why = [null, W].map((c) => b.whyNot(brew('a', 'fighter', fear), t.SIBLING, null, c));
out.seen = [null, W].map((c) => b.seenWords(brew('a', 'fighter', fear), c));
const paid = f('Hollow Gaze', { type: 'action_option', name: 'Hollow Gaze', action: 'bonus', cost: { resource: 'Lamp', amount: 1 }, conditions: ['frightened'] });
out.knobs = [null, W].map((c) => t.findKnobs({ features: [paid] }, undefined, c).length);
""")
        quiet = ["", "under"]
        self.assertEqual(got["fear"], [["Not weighed: Lamp Scare. No fight shows what it does.", "atleast"], quiet])
        self.assertEqual(got["push"], [["Not weighed: Lamp Push. No fight shows what it does.", "atleast"]] * 2)
        self.assertEqual(got["charm"], [["Not weighed: Reed Song. No fight shows what it does.", "atleast"]] * 2)
        self.assertEqual(got["words"], [["Not weighed: Reed Heart. It has no rule yet, only words.", "atleast"]] * 2)
        self.assertEqual(got["both"][1], ["Weighed only in part: Lamp Shove. No fight shows that a foe is moved, nor what every condition does.", "atleast"])
        for what in ("area", "heals", "turn"):
            self.assertEqual((got[what][0][1], got[what][1]), ("atleast", quiet), what)
        self.assertEqual(got["counts"], [[0, 1], [0, 0], [0, 1]])
        self.assertEqual(got["why"], ["Not weighed: Lamp Scare. No fight shows what it does.", None])
        self.assertEqual([s[:3] for s in got["seen"]], ["0 o", "Its"])
        self.assertEqual(got["knobs"], [0, 1])

    def test_a_neighbour_of_another_campaign_is_refused(self):
        got = rules("""
const { judge } = await import(app + 'sim/judge.js');
const day = (id, foes) => ({ ...campaign, id, levels: [{ level: 3, days: [{ kind: 'own', name: 'A', steps: [{ fight: 'F', foes }] }] }] });
const [one, two] = [day('own-a1', [['ogre', 1]]), day('own-b2', [['wolf', 3]])];
const it = { ...brew('x', 'fighter', f('Edge', { type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' })) };
const from = async (c, sibling = null) => (await judge(it, { campaign: c, sibling })).sibling;
const refused = async (c, sibling) => { try { await from(c, sibling); return 'taken'; } catch (e) { return /another test campaign/.test(e.message) ? 'refused' : e.message; } };
const [a, b2, w] = [await from(one), await from(two), await from(W)];
const { by, ...bare } = a;
out.got = [await refused(two, a), await refused(one, b2), await refused(one, w), await refused(W, a), await refused(null, a), await refused(one, bare), await refused(one, a), await refused(W, w)];
// The same campaign, and an older measure of it.
const older = (s) => ({ ...s, by: { ...s.by, measure: s.by.measure - 1 } });
out.older = [await refused(W, older(w)), await refused(one, older(a))];
""")
        self.assertEqual(got["got"], ["refused"] * 6 + ["taken"] * 2)
        self.assertEqual(got["older"], ["refused"] * 2)

    def test_the_bench_does_not_take_the_list_of_uncast_spells_away(self):
        got = rules("""
const book = { spells: await read('compendium/spells.json'), mechanics: (await read('spell-mechanics.json')).mechanics };
const stone = brew('a', 'cleric', f('Stone', { type: 'always_prepared_spells', byLevel: { 3: ['Meld into Stone'] } }));
const say = () => [b.countsOf(stone, W).counted, Boolean(b.whyNot(stone, t.SIBLING, null, W))];
b.useSpells({ ...book, notCast: campaign.notCast.spells }); out.list = say();
b.useSpells(book); out.bench = say();
b.useSpells({ ...book, notCast: campaign.notCast.spells }); out.again = say();
""")
        self.assertEqual(got, {k: [0, True] for k in ("list", "bench", "again")})

    def test_the_search_makes_nothing_stronger_while_its_campaign_does_not_weigh_all(self):
        got = rules("""
const c = {}; for (const k of ['classes', 'equipment', 'monsters', 'spells']) c[k] = await read(`compendium/${k}.json`);
const { mechanics } = await read('spell-mechanics.json');
const edge = f('Edge', { type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' }, { type: 'hp_bonus', value: '-3*level' });
const go = async (how, more) => { const br = { ...brew('weak', 'fighter', edge, more), id: 'weak' };
  const g = await t.tune({ brew: br, sources: { classes: c.classes, equipment: c.equipment, species: [], backgrounds: [], feats: [], srdEffects: await read('srd-effects.json'), homebrew: [br] }, monsters: c.monsters, spells: c.spells, mechanics, seeds: 2, maxRounds: 1, ...how });
  return [g.baselineScore.composite < -0.05, /not weighed/.test(g.reason), g.applied.length]; };
out.first = await go({ maxLevel: 5 }, fear);
const wr = { campaign, band: 0.05, deadband: 0.005, stride: true, maxLevel: 5 };
out.fear = await go(wr, act('Lamp Scare', { conditions: ['frightened'], save: { ability: 'wis', dc: 1 } }));
out.push = await go(wr, push);
""")
        self.assertEqual(got["first"], [True, True, 0])
        self.assertEqual(got["fear"][:2], [True, False], "the written campaign weighs it, so a number may move")
        self.assertEqual(got["push"], [True, True, 0])

    def test_no_band_is_typed_where_the_list_is_made(self):
        for path in sorted((ROOT / "app" / "homebrew").glob("*.js")):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"\b(BAND|band)\s*[=:]\s*0?\.\d|[<>]=?\s*-?(BAND\b|0?\.(05|10?)\b)|\b(10|5)\s?% (no|band)|plusmn;(10|5)%", path.name)


KEPT = "toonanvil.balanced"


@unittest.skipUnless(NODE, "node is not installed")
class OnTheDevice(Bench):
    bench_ = balance.OnTheScreen.bench
    all_in, done, library = balance.OnTheScreen.all_in, balance.OnTheScreen.done, balance.OnTheScreen.library

    def rows(self, page):
        self.until(page, "() => (JSON.parse(localStorage.getItem('toonanvil.balanced') || 'null')?.rows || []).length > 0")
        page.wait_for_timeout(400)
        return dict(json.loads(page.evaluate("(k) => localStorage.getItem(k)", KEPT))["rows"])

    def opened(self):
        """As before the written campaign was the standard: what is measured first is of the first one."""
        self.shelf = self.sandbox.dir / "library"
        page = self.bench_({"Rime Almanac": book_of(sub("Hot One", "fighter", plate(14)), sub("Level One", "fighter", plate(12)))})
        page.context.unroute("**/sim/campaign.js")
        page.context.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=QUICK))
        page.context.route("**/sim/playguide.js", lambda r: r.fulfill(content_type="text/javascript", body=GUIDE))
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        self.switch(page, None)
        return page

    def again(self, page):
        """What only the first campaign has seen waits for a press of its own."""
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.press(page, "Measure these 2 again", LIST)
        self.done(page)

    def switch(self, page, campaign):
        page.evaluate("async (c) => (await import('/homebrew/balance-ui.js')).measureIn(c)", campaign)

    def test_a_store_of_the_release_before_is_whole_after_the_version_moves(self):
        page = self.opened()
        self.all_in(page)
        self.rows(page)
        # As the release before wrote it: with the version of the app, and no band in a row.
        page.evaluate("""(k) => { const had = JSON.parse(localStorage.getItem(k)); const rows = had.rows.map(([key, r]) => { const { band, ...bare } = r; return [key, { ...bare, against: 'the one kept before' }]; });
          localStorage.setItem(k, JSON.stringify({ version: '0.0.1', measure: 4, rows: [...rows, ['nomark-1-9', rows[0][1]]] })); }""", KEPT)
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        self.switch(page, None)
        self.all_in(page)
        self.assertIn("Against the one kept before", page.inner_text(LIST), "it was not measured again")
        self.assertEqual(page.crashed, [])
        # The next answer that is kept writes the store anew: the marked ones stay, and what has no mark goes.
        self.switch(page, "written-1")
        self.again(page)
        self.until(page, "() => JSON.parse(localStorage.getItem('toonanvil.balanced')).rows.length === 4")
        rows = self.rows(page)
        self.assertEqual(sorted(k.split("m")[0] for k in rows), ["c1", "c1", "cwritten-1", "cwritten-1"])

    def test_a_run_in_one_a_switch_and_a_run_in_the_other_leave_both_whole(self):
        page = self.opened()
        self.all_in(page)
        first = self.rows(page)
        self.assertEqual({r["by"]["campaign"] for r in first.values()}, {1})
        self.switch(page, "written-1")
        self.again(page)
        self.until(page, "() => JSON.parse(localStorage.getItem('toonanvil.balanced')).rows.length === 4")
        both = self.rows(page)
        self.assertEqual({k: both[k] for k in first}, first)
        self.assertEqual({(r["by"]["campaign"], r.get("band")) for k, r in both.items() if k not in first}, {("written-1", 0.05)})
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        self.all_in(page)
        self.assertEqual(self.rows(page), both, "after a reload both are known, and nothing was lost")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
