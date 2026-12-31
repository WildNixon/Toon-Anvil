"""Balance all: many subclasses measured in one go, and nothing changed unasked.

The first half asks the shipped modules in node, with invented rules. The second
is the screen with an invented book, where a campaign is as short as a sum, but
for one test that plays real ones beside the button for a single subclass.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ROOT, ask
from tests.test_v36_homebrew import GUARD, GUIDE, PAGE, QUICK, Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

LOAD = """
const b = await import(app + 'homebrew/balance.js');
const r = await import(app + 'homebrew/rules.js');
const { SIBLING } = await import(app + 'sim/tune.js');
const plate = (base, more = {}) => ({ id: 'plate', level: 3, name: 'Frost Plate', text: '', mappingStatus: 'auto',
  suggestions: [{ effect: { type: 'ac_formula', base, ability: 'dex' }, confidence: 0.9, evidence: '' }], ...more });
const words = (n) => ({ id: `w${n}`, level: 6, name: `Words ${n}`, text: 'It rains.', suggestions: [] });
const skill = { id: 's', level: 3, name: 'Knack', text: '', suggestions: [{ effect: { type: 'proficiency', kind: 'skill', values: ['stealth'] }, confidence: 1 }] };
const brew = (id, cls, features) => ({ id, name: id, class: cls, features });
const item = (x, more = {}) => ({ key: b.keyOf(x), id: x.id, name: x.name, brew: x, where: 'saved', from: 'here', ...more });
const at = { featureIndex: 0, effectIndex: 0, path: 'base' };
const answer = (after, applied = [], before = after) => ({ against: 'Champion', before, after, applied, check: applied.length ? { before, after } : null });
const kept = () => { const m = new Map(); return { get: (k) => m.get(k) || null, set: (k, v) => m.set(k, v), size: () => m.size }; };
const out = {};
"""
SAYS = "\nconsole.log(JSON.stringify(out));"


def rules(script):
    return ask(LOAD + script + SAYS)


@unittest.skipUnless(NODE, "node is not installed")
class TheList(unittest.TestCase):
    def test_what_cannot_be_measured_says_why(self):
        got = rules("""
const why = (x) => b.whyNot(x, SIBLING);
out.ok = why(brew('a', 'fighter', [plate(14)]));
out.none = why(brew('a', 'fighter', [words(1), words(2)]));
out.empty = why(brew('a', 'fighter', []));
out.noclass = why(brew('a', null, [plate(14)]));
out.own = why(brew('a', 'tinker', [plate(14)]));
out.skill = why(brew('a', 'rogue', [skill, words(1)]));
""")
        self.assertIsNone(got["ok"])
        self.assertIn("None of its 2 features is mapped", got["none"])
        self.assertIn("no feature", got["empty"])
        self.assertIn("class is not known", got["noclass"])
        self.assertIn("Its class is Tinker", got["own"])
        self.assertIn("no fight shows", got["skill"])

    def test_each_stands_where_it_belongs(self):
        got = rules("""
const g = (features, res) => { const x = item(brew('a', 'fighter', features), { status: 'done', result: res }); return [b.groupOf(x), b.inKeepAll(x)]; };
const moved = answer(0.04, [{ at, from: 14, to: 13 }], 0.39);
const page = plate(14, { text: 'It is 14.' });
out.level = g([plate(14)], answer(0.05));
out.off = g([plate(14)], answer(-0.4));
out.change = g([plate(14), words(1)], moved);
out.thin = g([plate(14), words(1), words(2)], answer(0.05));
out.thinchange = g([plate(14), words(1), words(2)], moved);
out.unseen = g([plate(14)], { ...answer(0), axes: { dDmg: 0, dSurv: 0 } });
out.hand = g([plate(14, { mappingStatus: 'hand', suggestions: [{ effect: { type: 'ac_formula', base: 14 }, guess: { type: 'ac_formula', base: 13 }, on: true, confidence: 1 }] })], moved);
out.elsewhere = g([plate(14, { mappingStatus: 'hand', suggestions: [{ effect: { type: 'ac_formula', base: 14 }, on: true, confidence: 1 }] })], moved);
out.balanced = g([plate(14, { mappingStatus: 'hand', suggestions: [{ effect: { type: 'ac_formula', base: 14, ownNumbers: { base: 16 } }, guess: { type: 'ac_formula', base: 16 }, on: true, confidence: 1 }] })], moved);
out.corrected = g([{ ...page, byHand: { text: true } }], moved);
out.renamed = g([{ ...page, byHand: { name: true } }], moved);
out.typed = g([{ ...page, _key: 'p', _was: { name: 'Frost Plate', level: 3, text: 'It is 11.' } }], moved);
out.untyped = g([{ ...page, _key: 'p', _was: { name: 'Frost', level: 3, text: 'It is 14.' } }], moved);
out.added = [g([{ ...page, _new: 'new1' }], moved), g([{ ...page, byHand: { added: true } }], moved)];
out.round = g([plate(14)], answer(0.3, [{ at, from: 14, to: 13 }, { at, from: 13, to: 14 }]));
out.seen = b.seenWords(brew('a', 'rogue', [plate(14), skill, words(1), words(2)]));
out.words = [0.391, -0.12, 0.001].map(b.offWords);
const axes = { dDmg: 0.1, dSurv: -0.4 };
out.mostly = [b.mostly({ after: 0.9, axes }), b.mostly({ after: 0.05, axes })];
""")
        self.assertEqual(got["level"], ["level", False])
        self.assertEqual(got["off"], ["off", False])
        self.assertEqual(got["change"], ["change", True])
        self.assertEqual(got["thin"], ["thin", False], "little mapped is not called balanced")
        self.assertEqual(got["thinchange"], ["change", False], "and is not in Keep all")
        self.assertEqual(got["unseen"], ["thin", False], "no rule of it was used, so nothing is known")
        self.assertEqual(got["hand"], ["change", False], "a number set by hand is not in Keep all")
        self.assertEqual(got["elsewhere"], ["change", True], "the number is the page's own")
        self.assertEqual(got["balanced"], ["change", True], "the last balance set it, and nobody else")
        self.assertEqual(got["corrected"], ["change", False], "a person put the words right, and the number is read from them")
        self.assertEqual(got["typed"], ["change", False], "on the bench too, before it is saved")
        self.assertEqual((got["renamed"], got["untyped"]), (["change", True], ["change", True]), "another name leaves the number the page's")
        self.assertEqual(got["added"], [["change", False], ["change", False]])
        self.assertEqual(got["round"], ["off", False])
        self.assertEqual(got["seen"], "1 of its 4 features is in the measure. Left out: 2 not mapped and 1 with rules no fight shows.")
        self.assertEqual(got["mostly"], ["Mostly because the hero goes down more often.", None])
        self.assertEqual(got["words"], ["39% over", "12% under", "level"])

    def test_a_spell_no_fight_can_play_is_not_in_the_measure(self):
        got = rules("""
const m = await import(app + 'homebrew/mapping.js');
const spells = await read('compendium/spells.json'); const { mechanics } = await read('spell-mechanics.json');
const said = (name, text) => ({ id: name, level: 3, name, text, suggestions: m.suggestForFeature({ name, text, level: 3 }) });
const gives = (name) => said(`Gift of ${name}`, `You always have the ${name} spell prepared.`);
const rider = { id: 'r', level: 3, name: 'Edge', text: '', suggestions: [{ effect: { type: 'damage_rider', dice: '1d8', trigger: 'on_hit' }, confidence: 1 }] };
const thin = brew('a', 'ranger', [rider, said('Glow', 'You learn the Light cantrip.'), gives('Comprehend Languages'), gives('Knock')]);
const good = brew('b', 'ranger', [rider, gives('Burning Hands'), gives('Knock')]);
const only = brew('c', 'ranger', [gives('Knock')]);
out.types = thin.features.slice(1).map((f) => f.suggestions.map((s) => s.effect.type).join());
const g = (x, res) => { const it = item(x, { status: 'done', result: res }); return [b.groupOf(it), b.inKeepAll(it)]; };
b.useSpells({ spells, mechanics });
out.thin = [g(thin, answer(0.05)), b.seenWords(thin), g(thin, answer(0.04, [{ at: { ...at, path: 'dice' }, from: '1d8', to: '1d6' }], 0.39))];
out.good = [g(good, answer(0.05)), b.seenWords(good)];
out.why = b.whyNot(only, SIBLING);
""")
        self.assertEqual(got["types"], ["always_prepared_spells"] * 3, "the mapper reads them, and that is what makes it hard")
        self.assertEqual(got["thin"], [["thin", False], "1 of its 4 features is in the measure. Left out: 3 with rules no fight shows.", ["change", False]])
        self.assertEqual(got["good"], [["level", False], "2 of its 3 features are in the measure. Left out: 1 with rules no fight shows."])
        self.assertIn("only to rules no fight shows", got["why"])

    def test_one_left_as_it_is_on_purpose_has_a_place_of_its_own(self):
        got = rules("""
const own = (hold) => ({ judged: true, hold, line: '', why: [], parts: [] });
out.at = ['words', 'whole', 'split', 'alone', null].map((hold) => b.groupOf(item(brew('a', 'blade', [plate(14)]), { status: 'done', result: { ...answer(-0.3), own: own(hold) } })));
""")
        self.assertEqual(got["at"], ["held", "held", "held", "unjudged", "off"])

    def test_a_change_the_wrong_way_or_one_the_dice_made_is_not_in_keep_all(self):
        got = rules("""
const strike = { id: 'fist', level: 3, name: 'Fist', text: '', suggestions: [
  { effect: { type: 'unarmed_strike', die: '1d8' }, confidence: 1 }, { effect: { type: 'action_option', name: 'X', cost: { amount: 2 } }, confidence: 1 }] };
const g = (path, from, to, before, after, check = { before, after }) => {
  const x = item(brew('a', 'monk', [path === 'base' ? plate(from) : strike]), { status: 'done',
    result: { ...answer(after, [{ at: { featureIndex: 0, effectIndex: path === 'cost.amount' ? 1 : 0, path }, from, to }], before), check } });
  return [b.groupOf(x), b.inKeepAll(x), b.groupOf(x) === 'change' ? b.doubtsOf(x).join(' ') : ''];
};
out.right = [g('base', 14, 13, 0.3, 0.04), g('base', 14, 15, -0.3, 0.04), g('die', '1d8', '1d6', 0.3, 0.04), g('cost.amount', 2, 3, 0.3, 0.04), g('cost.amount', 2, 1, -0.3, 0)];
out.wrong = [g('base', 14, 15, 0.3, 0.04), g('base', 14, 13, -0.3, 0.04), g('die', '1d12', '2d6', 0.3, 0.04), g('cost.amount', 2, 1, 0.3, 0.04), g('cost.amount', 2, 3, -0.3, 0)];
out.far = [g('base', 13, 14, -1.88, -1.79), g('base', 14, 13, 0.3, 0.04, { before: 0.3, after: 0.2 })];
out.luck = [g('base', 14, 15, 0.195, 0.02, { before: -0.19, after: -0.32 }), g('base', 14, 13, 0.2, 0.02, { before: 0.05, after: 0.01 }), g('base', 14, 13, 0.3, 0.02, { before: 0.3, after: 0.3 }), g('base', 14, 13, 0.3, 0.02, null)];
""")
        for x in got["right"]:
            self.assertEqual(x, ["change", True, ""])
        for x, words in zip(got["wrong"], ("stronger", "weaker", "stronger", "stronger", "weaker")):
            self.assertEqual(x[:2], ["change", False])
            self.assertIn(words, x[2])
        for x in got["far"]:
            self.assertEqual(x[:2], ["change", False])
            self.assertIn("still not level", x[2])
        self.assertEqual([x[:2] for x in got["luck"]], [["unsure", False]] * 4)

    def test_kept_numbers_have_the_own_one_beside_them(self):
        got = rules("""
const x = brew('a', 'fighter', [plate(14)]);
const res = answer(0.01, [{ at, from: 14, to: 13 }, { at, from: 13, to: 12 }], 0.4);
out.changes = b.changesOf(x, res);
const done = r.finished(r.withBalance(x, b.tunedOf(x, res)));
out.saved = done.features[0].effects[0];
out.back = r.withOwnNumbers(done).features[0].effects[0].base;
out.untouched = x.features[0].suggestions[0].effect.base;
""")
        self.assertEqual(got["changes"], [{"feature": "Frost Plate", "what": "the armour class starts at", "from": 14, "to": 12, "hand": False}])
        self.assertEqual((got["saved"]["base"], got["saved"]["ownNumbers"]), (12, {"base": 14}))
        self.assertEqual((got["back"], got["untouched"]), (14, 14))

    def test_only_a_book_that_is_new_is_asked_about(self):
        got = rules("""
const d = (document, n = 1) => ({ document, subclasses: Array(n).fill({}) });
const names = (x) => [x.news.map((y) => y.document), x.seen];
out.asked = names(b.newBooks(null, [d('old'), d('open'), d('said')], ['said'], { open: false, said: true }));
out.first = names(b.newBooks(null, [d('old'), d('now')], ['now']));
out.file = names(b.newBooks(null, [d('old'), { ...d('My-Book'), source: 'My Book.pdf' }], ['My Book.pdf']));
out.later = names(b.newBooks(['old', 'gone'], [d('old'), d('new'), d('maps', 0)]));
""")
        self.assertEqual(got["first"], [["now"], ["old"]])
        self.assertEqual(got["file"], [["My-Book"], ["old"]], "the server names the file, and not the folder")
        self.assertEqual(got["later"], [["new"], ["old", "maps"]], "and it is news until the card is answered")
        self.assertEqual(got["asked"], [["open"], ["old", "said"]])


@unittest.skipUnless(NODE, "node is not installed")
class TheRun(unittest.TestCase):
    LANES = """
const seen = []; let gate = null;
const lanes = (n) => () => Array.from({ length: n }, () => { let no; let shut = false; return {
  async measure(x, sibling) { if (shut) throw new Error(b.STOPPED); seen.push([x.id, sibling ? sibling.a : null]);
    await Promise.race([new Promise((_, bad) => { no = bad; }), gate || new Promise((ok) => setTimeout(ok, 1))]);
    if (x.id === 'bad') throw new Error('a die with no sides');
    return { ...answer(0.05), sibling: { a: x.class, b: null } }; },
  close() { shut = true; no?.(new Error(b.STOPPED)); } }; });
const few = (list) => list.map(([id, cls]) => item(brew(id, cls, [plate(14)])));
"""

    def test_each_sibling_is_measured_once_with_two_lanes(self):
        got = rules(self.LANES + """
const run = b.makeRun({ openLanes: lanes(2), siblings: SIBLING, cache: kept() });
run.add(few([['a', 'fighter'], ['b', 'fighter'], ['c', 'monk'], ['d', 'fighter'], ['bad', 'monk'], ['e', 'monk'], ['x', 'tinker']]));
await run.start();
out.seen = seen; out.is = run.items.map((x) => x.status); out.why = run.items[4].why; out.p = run.progress();
""")
        self.assertEqual(sorted(x[0] for x in got["seen"]), ["a", "b", "bad", "c", "d", "e"])
        self.assertEqual(sorted(x[0] for x in got["seen"] if x[1] is None), ["a", "c"], "one of each class brings the sibling")
        self.assertEqual(got["is"], ["done", "done", "done", "done", "failed", "done", "cannot"])
        self.assertIn("a die with no sides", got["why"])
        self.assertEqual((got["p"]["n"], got["p"]["of"]), (6, 6))

    def test_stopped_it_keeps_what_is_done_and_goes_on_from_there(self):
        got = rules(self.LANES + """
const cache = kept();
const run = b.makeRun({ openLanes: lanes(1), siblings: SIBLING, cache, changed: () => { if (run.items[1]?.status === 'done' && !out.stopped) { out.stopped = true; run.stop(); } } });
run.add(few([['a', 'fighter'], ['b', 'fighter'], ['c', 'fighter'], ['d', 'fighter']]));
await run.start();
out.half = [run.items.map((x) => x.status), run.running, cache.size()];
await run.start();
out.whole = run.items.map((x) => x.status);
out.seen = seen.map((x) => x[0]);
// Another list, with one whose rules have changed since.
const again = b.makeRun({ openLanes: lanes(1), siblings: SIBLING, cache });
const [a, d] = few([['a', 'fighter'], ['d', 'fighter']]);
again.add([a, item(brew('d', 'fighter', [plate(15)]))]);
out.known = again.items.map((x) => x.status);
""")
        self.assertEqual(got["half"], [["done", "done", "waits", "waits"], False, 2])
        self.assertEqual(got["whole"], ["done"] * 4)
        self.assertEqual(got["seen"], ["a", "b", "c", "d"], "none is measured twice")
        self.assertEqual(got["known"], ["done", "waits"])

    def test_rules_that_move_under_the_measure_give_no_answer(self):
        got = rules(self.LANES + """
const cache = kept();
const list = few([['a', 'fighter'], ['b', 'fighter'], ['c', 'fighter']]);
const turn = (x) => { x.brew.features[0].suggestions[0].effect.base = 17; };
const run = b.makeRun({ openLanes: lanes(1), siblings: SIBLING, cache, changed: () => { if (run.items[0].status === 'runs') { turn(run.items[0]); turn(run.items[2]); } } });
run.add(list);
await run.start();
out.is = run.items.map((x) => x.status); out.why = run.items[2].why; out.kept = [cache.size(), Boolean(cache.get(b.answerKey(list[1])))]; out.seen = seen.map((x) => x[0]);
""")
        self.assertEqual(got["is"], ["failed", "done", "failed"])
        self.assertIn("It was changed", got["why"])
        self.assertEqual((got["kept"], got["seen"]), ([1, True], ["a", "b"]), "nothing is remembered under the old rules")

    def test_stopped_in_the_middle_of_one(self):
        got = rules(self.LANES + """
gate = new Promise(() => {});
const run = b.makeRun({ openLanes: lanes(2), siblings: SIBLING, cache: kept() });
run.add(few([['a', 'fighter'], ['b', 'fighter'], ['c', 'monk']]));
const over = run.start();
await new Promise((ok) => setTimeout(ok, 5));
out.now = run.progress().now;
run.stop();
await over;
out.is = run.items.map((x) => x.status);
gate = null;
await run.start();
out.after = run.items.map((x) => x.status);
""")
        self.assertEqual(got, {"now": ["a", "c"], "is": ["waits"] * 3, "after": ["done"] * 3})

    def test_a_lane_that_cannot_run_leaves_its_work_to_the_other(self):
        got = rules(self.LANES + """
const shut = { measure: async () => { throw new Error(b.CLOSED); }, close() {} };
const run = b.makeRun({ openLanes: () => [shut, ...lanes(1)()], siblings: SIBLING, cache: kept() });
run.add(few([['a', 'fighter'], ['b', 'fighter'], ['c', 'monk']]));
await run.start();
out.is = run.items.map((x) => x.status);
""")
        self.assertEqual(got["is"], ["done"] * 3)


@unittest.skipUnless(NODE, "node is not installed")
class TheCampaign(unittest.TestCase):
    def test_a_sheet_that_is_kept_is_the_sheet_that_would_be_made(self):
        got = ask("""
const { sheetsOf, makeCharacter } = await import(app + 'sim/campaign.js');
const { derive } = await import(app + 'core/derive.js');
const book = (n) => read(`compendium/${n}.json`);
const sources = { classes: await book('classes'), species: await book('species'), backgrounds: await book('backgrounds'), feats: await book('feats'),
  equipment: await book('equipment'), srdEffects: await read('srd-effects.json'), homebrew: [] };
const out = { looks: 0, wrong: [] };
for (const [cls, sub] of [['barbarian', 'path-of-the-berserker'], ['cleric', 'life-domain'], ['warlock', 'fiend-patron'], ['monk', 'warrior-of-the-open-hand']]) {
  const look = sheetsOf(sources);
  const ch = makeCharacter(cls, sub, 1, sources);
  for (const level of [1, 5, 11]) {
    ch.classes[0].level = level;
    // Hurt, healed, worn out and over the top: twice each, so that the second is a kept one.
    for (const more of [{}, { exhaustion: 2 }, { slotState: { 1: 1 } }, { resourceState: { Rage: { current: 0 } } }, { deathSaves: { successes: 1, failures: 2 } }]) {
      for (const hp of [{ current: 9, temp: 0 }, { current: 0, temp: 0 }, { current: 3, temp: 7 }, { current: 999, temp: 0 }, { current: -4, temp: 1 }]) {
        const now = { ...ch, ...more, hp: { ...ch.hp, ...hp } };
        out.looks += 1;
        if (JSON.stringify(look(now)) !== JSON.stringify(derive(now, sources))) out.wrong.push([cls, level, more, hp]);
      }
    }
  }
}
console.log(JSON.stringify(out));
""")
        self.assertEqual((got["wrong"], got["looks"]), ([], 300))

    def test_with_a_breath_after_each_and_a_known_sibling_it_is_the_same(self):
        got = rules("""
const { tune, HOW } = await import(app + 'sim/tune.js');
const { judge } = await import(app + 'sim/judge.js');
const x = { id: 'hot', name: 'Hot', class: 'fighter', features: [{ id: 'p', level: 3, name: 'P', effects: [{ type: 'damage_rider', dice: '2d10', damageType: 'Cold', trigger: 'on_hit' }] }] };
let breaths = 0;
const one = await judge(x, { pause: async () => { breaths += 1; } });
const two = await judge(x, { sibling: one.sibling });
out.same = JSON.stringify(one) === JSON.stringify({ ...two, sibling: { ...two.sibling } });
out.breaths = breaths; out.check = one.check; out.against = one.against; out.how = HOW;
""")
        self.assertEqual((got["same"], got["against"], got["how"]), (True, "Champion", {"band": 0.1, "seeds": 6, "maxRounds": 4, "check": 12}))
        self.assertEqual(sorted(got["check"]), ["after", "before"], "what moved is played again with other dice")
        self.assertGreaterEqual(got["breaths"], 12)


def book_of(*subs, name="Rime Almanac"):
    return [{"kind": "subclass", "ruleset": "2024", "source": {"document": name}, "pages": [1, 2], **s} for s in subs]


def plate(ac):
    return {"id": "plate", "level": 3, "name": "Frost Plate", "mappingStatus": "unmapped", "effects": [],
            "text": f"While you aren't wearing armor, your base AC equals {ac} + your Dexterity modifier."}


def plain(n):
    return {"id": f"oath-{n}", "level": 3 + n, "name": f"Old Oath {n}", "mappingStatus": "unmapped", "effects": [], "text": "You swore to the storm, and it listens."}


def sub(name, cls, *features):
    return {"id": name.lower().replace(" ", "-"), "name": name, "class": cls, "features": list(features)}


ALMANAC = book_of(sub("Hot One", "fighter", plate(14)), sub("Level One", "fighter", plate(12), plain(1)),
                  sub("Thin One", "fighter", plate(14), plain(1), plain(2), plain(3)), sub("Silent One", "fighter", plain(1)),
                  sub("Cog One", "tinker", plate(14)), sub("Warm One", "monk", plate(13)))
CARD = ".hb-offer"
LIST = ".hb-balance"


class OnTheScreen(Bench):
    def setUp(self):
        super().setUp()
        self.shelf = self.sandbox.dir / "library"

    def bench(self, books=None, real=False, slow=None, **kw):
        page = self.page(role="dm", last="kim", **kw)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        books = {"Rime Almanac": ALMANAC} if books is None else books
        self.books, self.fresh, self.asked = dict(books), [], []
        page.route("**/api/library*", lambda r: self.asked.append(r.request.url.partition("?")[2]) or r.fulfill(json={
            "inboxDir": "inbox", "accepts": [".pdf"], "inbox": [], "corpus": [], "justSplit": self.fresh, "news": f"run-{len(self.asked)}", "reading": [],
            "documents": [{"document": d, "contents": {"subclasses": len(s), "monster": 2}, "other": {}, "subclasses": [
                {"name": x["name"], "class": x["class"], "features": len(x["features"]), "pages": x["pages"], "nameSource": "text"} for x in s]}
                for d, s in self.books.items()]}))
        page.route("**/library/extracted/*/subclasses.json", lambda r: r.fulfill(
            json=self.books[r.request.url.split("/")[-2].replace("%20", " ")]))
        if not real:
            # A hair over its sibling, as a rule that is used always is.
            body = QUICK.replace("* 0.35)", "* 0.35 + (brew ? 0.01 : 0))")
            if slow:
                body = body.replace("const brew =", f"const end = Date.now() + {slow}; while (Date.now() < end) ;\n  const brew =")
            page.context.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=body))
            page.context.route("**/sim/playguide.js", lambda r: r.fulfill(content_type="text/javascript", body=GUIDE))
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector(".hb-drop")
        page.evaluate("""() => { window.said = []; new MutationObserver(() => { const t = document.querySelector('#toast');
          if (t && !t.hidden) window.said.push(t.innerText.trim()); }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        return page

    def library(self, page):
        self.press(page, "Open library")
        self.shows(page, "From your PDFs", ".hb-library")

    def all_in(self, page, title="Rime Almanac"):
        page.click(f"button[aria-label='Balance all in {title}']")
        self.done(page)

    def done(self, page):
        self.until(page, "() => /Measured: (\\d+) of \\1/.test(document.querySelector('.hb-balance')?.innerText || '')", timeout=60)

    def section(self, page, title):
        fold = page.locator(f"{LIST} details", has=page.locator(f"summary:has-text('{title}')"))
        if not fold.count():
            return ""
        if not fold.evaluate("(n) => n.open"):
            fold.locator("> summary").click()
        return fold.inner_text()

    def homebrew(self):
        folder = self.sandbox.data / "homebrew"
        return sorted(p.stem for p in folder.glob("*.json")) if folder.exists() else []

    def test_a_book_is_measured_and_nothing_is_changed_until_it_is_kept(self):
        page = self.bench()
        self.library(page)
        self.all_in(page)
        said = self.section(page, "Would change")
        for words in ("Would change (3)", "Hot One", "the armour class starts at 14, would be 12", "% over before", "Against Champion",
                      "Thin One", "1 of its 4 features is in the measure. Left out: 3 not mapped.", "Warm One"):
            self.assertIn(words, said)
        self.assertIn("Level One", self.section(page, "No large difference seen (1)"))
        cannot = self.section(page, "Cannot be measured (2)")
        self.assertIn("nothing to measure", cannot)
        self.assertIn("Its class is Tinker", cannot)
        self.assertEqual(self.homebrew(), [], "nothing is saved by the measure")
        # The monk stood beside a hero with no subclass: Keep all leaves it, says why, and it can be taken by itself.
        self.assertIn("Not in Keep all. It stood beside a hero with no subclass, so nobody can say that it is too strong.", said)
        self.press(page, "Keep all 1", LIST)
        self.told(page, "One subclass is saved with the balanced numbers")
        self.assertEqual(self.homebrew(), ["hot-one"])
        page.click("button[aria-label='Keep: Warm One']")
        self.told(page, "Warm One is saved with the balanced numbers")
        self.came(self.homebrew, ["hot-one", "warm-one"])
        [rule] = self.disk("homebrew", "hot-one")["features"][0]["effects"]
        self.assertEqual((rule["base"], rule["ownNumbers"]), (12, {"base": 14}))
        # One by one: the thin one, and back again.
        page.click("button[aria-label='Keep: Thin One']")
        self.told(page, "Thin One is saved with the balanced numbers")
        page.click("button[aria-label='Go back to your own numbers: Hot One']")
        self.came(lambda: self.disk("homebrew", "hot-one")["features"][0]["effects"][0]["base"], 14)
        page.wait_for_selector("button[aria-label='Keep: Hot One']")
        self.assertNotRegex(page.inner_text(LIST), r"undefined|\[object|\bnull\b|\u2014|NaN")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)

    def test_a_book_for_a_class_of_your_own_says_what_it_was_measured_by(self):
        def rider(name, dice):
            return {"id": name.lower().replace(" ", "-"), "level": 3, "name": name, "mappingStatus": "unmapped", "effects": [],
                    "text": f"When you hit a creature with a weapon attack, the target takes an extra {dice} fire damage."}
        self.keep("homebrew", {"id": "tinker", "kind": "class", "name": "Tinker", "custom": True, "primaryAbility": "Dexterity", "hitDie": 8,
                               "savingThrows": ["dex", "int"], "armorTraining": "Light armor", "weaponProficiencies": "Simple and Martial weapons",
                               "casting": None, "spellList": [], "subclasses": [], "features": [
                                   {"id": "edge", "level": 1, "name": "Edge", "text": "More.", "effects": [{"type": "damage_rider", "dice": "1d6", "trigger": "on_hit"}]},
                                   {"id": "extra-attack", "level": 5, "name": "Extra Attack", "text": "You attack twice.", "effects": []}]})
        page = self.bench({"Cog Almanac": book_of(sub("Cog One", "tinker", rider("Hot Cog", "1d8")), sub("Cog Two", "tinker", rider("Warm Cog", "1d8")),
                                                  sub("Cog Three", "tinker", rider("Mute Cog", "1d4"), plain(1), plain(2)), name="Cog Almanac")}, real=True)
        self.library(page)
        self.all_in(page, "Cog Almanac")
        level = self.section(page, "No large difference seen (2)")
        self.assertIn("Cog One", level)
        self.assertRegex(level, r"Measured against \w+ \(.*standard class")
        self.assertIn("beside the middle of the 2 subclasses of Tinker that can be measured", level)
        said = self.section(page, "Not judged (1)")
        self.assertIn("Cog Three", said)
        self.assertRegex(said, r"Not judged against \w+ \(")
        self.assertNotRegex(said, "weaker|stronger|under|over ")
        self.assertNotRegex(page.inner_text(LIST), r"undefined|\[object|\bnull\b|NaN")
        # And the button of a single one says the same: it stands beside the others of its book.
        page.click("button[aria-label='Open: Cog One']")
        self.press(page, "Measure + auto-balance", ".hb-review")
        self.until(page, "() => /Measured against/.test(document.querySelector('.hb-review')?.innerText || '')", timeout=90)
        said = page.inner_text(".hb-review")
        self.assertIn("beside the middle of the 2 subclasses of Tinker that can be measured", said)
        self.assertIn("No large difference was seen", said)
        self.assertNotRegex(said, "Outside the band|nothing to be balanced against|no baseline comparison")
        self.assertEqual(page.crashed, [])

    def test_one_that_is_held_on_purpose_does_not_say_that_nothing_helped(self):
        def rider(name, dice):
            return {"id": name.lower().replace(" ", "-"), "level": 3, "name": name, "mappingStatus": "unmapped", "effects": [],
                    "text": f"When you hit a creature with a weapon attack, the target takes an extra {dice} fire damage."}
        self.keep("homebrew", {"id": "tinker", "kind": "class", "name": "Tinker", "custom": True, "primaryAbility": "Dexterity", "hitDie": 8,
                               "savingThrows": ["dex", "int"], "armorTraining": "Light armor", "weaponProficiencies": "Simple and Martial weapons",
                               "casting": None, "spellList": [], "subclasses": [], "features": [
                                   {"id": "edge", "level": 1, "name": "Edge", "text": "More.", "effects": [{"type": "damage_rider", "dice": "1d6", "trigger": "on_hit"}]},
                                   {"id": "extra-attack", "level": 5, "name": "Extra Attack", "text": "You attack twice.", "effects": []}]})
        weak = sub("Cog Weak", "tinker", rider("Dull Cog", "1d4"), rider("Dim Cog", "1d4"), plain(1))
        page = self.bench({"Cog Almanac": book_of(weak, *[sub(f"Cog {n}", "tinker", rider(f"Hot {n}", "3d8"), rider(f"Warm {n}", "3d8")) for n in ("One", "Two")], name="Cog Almanac")}, real=True)
        self.library(page)
        self.all_in(page, "Cog Almanac")
        said = self.section(page, "Not level, and left as it is on purpose (1)")
        self.assertIn("Cog Weak", said)
        self.assertIn("no number is made stronger", said)
        page.click("button[aria-label='Open: Cog Weak']")
        self.press(page, "Measure + auto-balance", ".hb-review")
        self.until(page, "() => /Measured against/.test(document.querySelector('.hb-review')?.innerText || '')", timeout=90)
        said = page.inner_text(".hb-review")
        self.assertIn("no number is made stronger", said)
        self.assertNotRegex(said, "No change of a number|no baseline comparison")

    def test_the_button_asks_for_the_class_first(self):
        page = self.bench({"Odd Almanac": book_of(sub("Lost One", "artificer", plate(14)))}, real=True)
        self.library(page)
        page.evaluate("""async (rec) => { const { fromBook } = await import('/homebrew/door.js'); const ui = await import('/homebrew/homebrew-ui.js');
          window.why = []; for (const cls of ['artificer', null]) await ui.analyse(fromBook({ ...rec, class: cls })).catch((e) => window.why.push(e.message)); }""", self.books["Odd Almanac"][0])
        why = page.evaluate("() => window.why")
        self.assertEqual(why, ["Choose the class first. Its class is Artificer, and the rules of the app have no subclass of that class to measure it against.",
                               "Choose the class first. Without it nobody can play it."])
        page.click("button[aria-label='Balance all in Odd Almanac']")
        page.wait_for_selector(f"{LIST} summary:has-text('Cannot be measured (1)')")
        self.section(page, "Cannot be measured (1)")
        page.click("button[aria-label='Open: Lost One']")
        self.press(page, "Measure balance & playstyle", ".hb-review")
        self.told(page, "Choose the class first.")
        self.assertNotIn("null", page.inner_text(".hb-review").lower())
        self.assertNotIn("failed", " ".join(page.evaluate("() => window.said")))

    def test_the_saved_ones_and_a_number_set_by_hand(self):
        hand = json.loads(json.dumps(GUARD).replace('"base": 13', '"base": 14'))
        hand["features"][0]["mappingStatus"] = "hand"
        self.keep("homebrew", hand)
        self.keep("homebrew", {**json.loads(json.dumps(hand)), "id": "calm-guard", "name": "Calm Guard",
                               "features": [{**hand["features"][0], "mappingStatus": "auto", "text": hand["features"][0]["text"].replace("13", "14")}]})
        page = self.bench()
        self.all_in(page, "your homebrew")
        said = self.section(page, "Would change")
        self.assertEqual(said.count("you set this one yourself"), 1)
        self.press(page, "Keep all 1", LIST)
        self.told(page, "One subclass is saved with the balanced numbers")
        self.assertEqual(self.disk("homebrew", "calm-guard")["features"][0]["effects"][0]["base"], 12)
        self.assertEqual(self.disk("homebrew", "storm-guard")["features"][0]["effects"][0]["base"], 14)
        # Changed on another screen since it was measured: it is not written over.
        other = self.disk("homebrew", "storm-guard")
        other["features"][0]["effects"][0]["base"] = 17
        self.assertEqual(self.put("/api/homebrew/storm-guard", other).status, 200)
        page.wait_for_timeout(500)
        page.click("button[aria-label='Keep: Storm Guard']")
        page.wait_for_function("() => /changed after it was measured|Another screen changed it/.test(document.querySelector('.hb-balance').innerText)")
        self.assertEqual(self.disk("homebrew", "storm-guard")["features"][0]["effects"][0]["base"], 17)

    def guards(self, page, *names):
        """Invented pages dropped together: they lie on the bench, and nothing is saved."""
        page.evaluate("""(pages) => { const dt = new DataTransfer(); for (const [n, html] of pages) dt.items.add(new File([html], `${n}.html`, { type: 'text/html' }));
          document.querySelector('.hb-drop').dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }""",
                      [[n, PAGE.replace("Storm Guard", n).replace("equals 13", "equals 14")] for n in names])
        self.until(page, f"() => document.querySelectorAll('.hb-review').length === {len(names)}")
        page.crashed.clear()        # the harness's own scripts, refused in the page's sandbox

    def on_bench(self, page, name, feature):
        fold = page.locator(".hb-review", has=page.locator(f"h3:text-is('{name}')")).locator(".hb-feature", has=page.locator(f"summary strong:text-is('{feature}')"))
        if not fold.evaluate("(n) => n.open"):
            fold.locator("> summary").click()
        return fold

    def test_the_bench_is_worked_on_while_the_list_stands(self):
        page = self.bench()
        self.guards(page, "Alpha Guard", "Beta Guard")
        self.press(page, "Balance them now", CARD)
        self.done(page)
        self.on_bench(page, "Alpha Guard", "Frost Plate").locator("input[type=checkbox]").first.uncheck()
        page.wait_for_timeout(200)
        beta = self.on_bench(page, "Beta Guard", "Frost Plate")
        beta.get_by_text("Change name, level or text").click()
        beta.get_by_role("button", name="Remove Frost Plate").click()
        page.wait_for_timeout(200)
        self.assertEqual(page.crashed, [])
        self.assertEqual((page.locator(".hb-review").count(), page.locator(LIST).count()), (2, 1))
        self.assertIn("Your homebrew", page.inner_text("main"))
        self.assertIn("Alpha Guard", self.section(page, "Would change (2)"))
        page.click("button[aria-label='Keep: Alpha Guard']")
        self.shows(page, "It was changed after it was measured. Balance it again.", LIST)
        self.assertEqual(self.homebrew(), [])

    def test_a_page_changed_while_the_list_is_worked_off(self):
        page = self.bench(slow=60)
        self.guards(page, "Alpha Guard", "Beta Guard", "Gamma Guard")
        self.press(page, "Balance them now", CARD)
        page.wait_for_selector(".hb-progress")
        gamma = self.on_bench(page, "Gamma Guard", "Frost Plate")
        gamma.get_by_text("Change", exact=True).click()
        page.fill(".rule-form input[type=number]", "17")
        self.press(page, "Use this rule")
        self.done(page)
        gamma.get_by_text("Take back the change").click()
        self.assertEqual(self.section(page, "Would change (3)").count("14, would be 12"), 3)
        page.click("button[aria-label='Keep: Gamma Guard']")
        self.told(page, "Gamma Guard is saved with the balanced numbers")
        self.assertEqual(self.disk("homebrew", "gamma-guard")["features"][0]["effects"][0]["base"], 12)

    def test_a_book_read_again_since_is_not_kept_as_it_was(self):
        page = self.bench()
        self.library(page)
        self.all_in(page)
        warm = ALMANAC[5]
        self.books["Rime Almanac"] = [{**ALMANAC[0], "features": [plate(16), plain(1)]},
                                      {**warm, "features": [{**plate(13), "text": plate(13)["text"] + " It is cold."}]}]
        self.section(page, "Would change")
        page.click("button[aria-label='Keep: Hot One']")
        self.shows(page, "It was changed after it was measured", LIST)
        page.click("button[aria-label='Keep: Warm One']")
        self.until(page, "() => (document.querySelector('.hb-balance').innerText.match(/It was changed after it was measured/g) || []).length === 2")
        page.click("button[aria-label='Keep: Thin One']")
        self.shows(page, "It is no longer in the book", LIST)
        self.assertEqual(self.homebrew(), [])

    def hold(self, page, button):
        """The mouse goes down on this button and stays down. The list may be drawn anew, and longer, between
        looking where the button is and pressing: then something else is under the mouse, which slips off it,
        and looks again. Once it is down on the right one, nothing is tried a second time."""
        page.evaluate("""() => { window.held ??= (document.addEventListener('pointerdown', (e) => { window.held = e.target.closest('button') || document.body; }, true), document.body); }""")
        for _ in range(20):
            page.mouse.move(*page.evaluate("""(q) => { const b = document.querySelector(q); b.scrollIntoView({ block: 'center' });
              const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", button))
            page.mouse.down()
            if page.evaluate("(q) => window.held.matches(q)", button):
                return
            page.mouse.move(0, 0)
            page.mouse.up()
        self.fail(f"the mouse never got hold of {button}")

    # What became of a press, for when it is lost: that was seen once, on a busy computer, and nobody knows why.
    PRESSES = """() => { window.pressed = []; let held = null;
      const say = (...x) => window.pressed.push([Math.round(performance.now()), ...x].join(' '));
      const name = (n) => { const b = n?.closest?.('button'); return b ? `${b.getAttribute('aria-label') || b.innerText}${b.disabled ? ' (off)' : ''}` : n?.className || n?.tagName || 'the window'; };
      for (const k of ['pointerdown', 'pointerup', 'pointercancel', 'click', 'blur']) window.addEventListener(k, (e) => {
        if (k === 'pointerup') say('held is', held?.isConnected ? 'there' : 'gone');
        say(k, name(e.target)); if (k === 'pointerdown') held = e.target; }, true);
      new MutationObserver(() => { const t = document.querySelector('#toast')?.innerText; if (t && t !== window.lastToast) say('toast', window.lastToast = t); })
        .observe(document.body, { subtree: true, childList: true, characterData: true }); }"""

    def test_a_press_is_not_lost_when_a_player_joins_meanwhile(self):
        """The whole page is drawn anew when the table changes, and the list beside the button had grown."""
        self.host()
        many = book_of(*[sub(f"Number {i:02}", ("fighter", "monk", "rogue")[i % 3], plate(14)) for i in range(40)])
        page = self.bench(books={"Rime Almanac": many}, slow=10, token=self.dm)
        self.library(page)
        page.evaluate(self.PRESSES)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.until(page, "() => document.querySelectorAll('.hb-balance [data-balanced]').length > 5", timeout=60)
        self.hold(page, "button[aria-label='Keep: Number 00']")
        self.seat("Ann")
        page.wait_for_timeout(900)
        page.mouse.up()
        try:
            self.came(lambda: len(self.homebrew()), 1)
        except AssertionError as err:
            raise AssertionError("\n".join([str(err), *page.evaluate("() => window.pressed.slice(-30)")])) from None
        self.shows(page, "Ann", "main")
        self.assertEqual(page.crashed, [])

    def test_a_press_is_not_lost_while_the_list_grows(self):
        many = book_of(*[sub(f"Number {i:02}", ("fighter", "monk", "rogue")[i % 3], plate(14)) for i in range(40)])
        page = self.bench(books={"Rime Almanac": many}, slow=10)
        self.library(page)
        page.evaluate(self.PRESSES)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.until(page, "() => document.querySelectorAll('.hb-balance [data-balanced]').length > 5", timeout=60)
        for i in range(5):
            self.hold(page, f"button[aria-label='Keep: Number {i:02}']")
            page.wait_for_timeout(400)       # a few are measured meanwhile
            page.mouse.up()
            try:
                self.came(lambda n=i + 1: len(self.homebrew()), i + 1)
            except AssertionError as err:
                row = page.locator("[data-balanced]", has_text=f"Number {i:02}").first.inner_text()
                raise AssertionError("\n".join([str(err), *page.evaluate("() => window.pressed.slice(-30)"), row])) from None
        self.assertRegex(page.inner_text(".hb-progress"), r"^\s*\d+ of 40", "it was still at work")
        self.hold(page, ".hb-progress button")
        page.mouse.up()

    def test_a_change_the_dice_made_is_not_offered(self):
        page = self.bench()
        # Over on the first dice, and level on those it is played again with.
        body = QUICK.replace("{ classId, subclassId, sources }", "{ classId, subclassId, sources, seed }").replace("* 0.35)", "* (classId === 'monk' && seed >= 2000 ? 0.01 : 0.35) + (brew ? 0.01 : 0))")
        page.context.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=body))
        self.library(page)
        self.all_in(page)
        said = self.section(page, "Not sure, so no change is offered (1)")
        for words in ("Warm One", "the armour class starts at 12 and not 13 looked better", "12% over", "it was 1% over before and level after", "nothing is offered"):
            self.assertIn(words, said)
        self.assertEqual(page.locator("button[aria-label='Keep: Warm One']").count(), 0)
        said = self.section(page, "Would change (2)")
        self.assertIn("Played again with other dice: 24% over before, level after.", said)
        self.assertIn("Not in Keep all. Less than half of it was measured", said)
        self.shows(page, "Keep all 1", LIST)

    def test_gone_back_or_with_no_server(self):
        page = self.bench(books={"Rime Almanac": ALMANAC[:-1] + book_of(sub("Warm One", "fighter", plate(13)))})
        self.library(page)
        self.all_in(page)
        self.cut(page)
        self.press(page, "Keep all 2", LIST)
        self.told(page, "The server is not answering. 0 of 2 are saved, and 1 was not tried. Press Keep all again.")
        self.mend(page)
        self.press(page, "Keep all 2", LIST)
        self.told(page, "2 subclasses are saved")
        self.section(page, "Would change")
        page.click("button[aria-label='Go back to your own numbers: Hot One']")
        self.shows(page, "You went back to your own numbers.", LIST)
        self.assertRegex(page.inner_text(LIST), r"Keep all\n")
        # Another list on another day knows it too, and one by one it can still be kept.
        self.press(page, "Close", LIST)
        self.all_in(page)
        self.assertIn("You went back to your own numbers.", self.section(page, "Would change"))
        page.click("button[aria-label='Keep: Hot One']")
        self.told(page, "Hot One is saved with the balanced numbers")

    def test_two_new_books_make_one_list(self):
        page = self.bench(books={"Old Almanac": ALMANAC})
        self.library(page)
        # Nothing in the first can be measured, so its part of the list is done at once.
        self.books.update({"Still Almanac": book_of(sub("Silent One", "fighter", plain(1))), "Rime Almanac": ALMANAC[:2]})
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.press(page, "Balance them now", CARD)
        self.done(page)
        self.shows(page, "Balance: Still Almanac and Rime Almanac", LIST)
        self.assertIn("Silent One", self.section(page, "Cannot be measured (1)"))
        self.assertIn("Hot One", self.section(page, "Would change (1)"))

    def test_the_card_asks_once_and_begins_nothing(self):
        page = self.bench(books={"Old Almanac": ALMANAC})
        self.library(page)
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(CARD).count(), 0, "a shelf that was there is no news")
        self.books["Rime Almanac"] = ALMANAC
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.shows(page, "Read: Rime Almanac", CARD)
        self.shows(page, "Found: 6 subclasses and 2 monsters.", CARD)
        self.assertEqual(page.locator(LIST).count(), 0)
        page.reload()                 # nobody answered, so it asks again
        self.library(page)
        self.shows(page, "Read: Rime Almanac", CARD)
        self.press(page, "Not now", CARD)
        page.reload()
        self.library(page)
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(CARD).count(), 0, "said once")
        # Always: the next one is measured by itself, and nothing is kept.
        self.books["Third Almanac"] = [{**x, "source": {"document": "Third Almanac"}} for x in ALMANAC]
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.shows(page, "Read: Third Almanac", CARD)
        page.check(f"{CARD} input")
        self.press(page, "Balance them now", CARD)
        self.done(page)
        self.books["Fourth Almanac"] = ALMANAC[:1]
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.shows(page, "Balance: Fourth Almanac", LIST)
        self.done(page)
        self.assertEqual((page.locator(CARD).count(), self.homebrew()), (0, []))
        self.assertEqual(page.crashed, [])

    def test_each_tab_asks_for_what_it_has_not_heard_of(self):
        page = self.bench()
        self.library(page)
        self.press(page, "Hide library")
        self.library(page)
        page.reload()
        self.library(page)
        self.assertEqual(self.asked, ["", "news=run-1", "news=run-2"])

    def test_an_upload_is_asked_about_and_a_known_book_is_not(self):
        page = self.bench(books={})
        answer = {"ok": True, "alreadyKnown": False, "name": "rime.pdf", "document": "Rime Almanac", "slug": "rime", "category": "options",
                  "say": "It is read.", "kinds": [{"kind": "monster", "count": 2}], "subclasses": [
                      {"id": x["id"], "name": x["name"], "class": x["class"], "features": 1, "index": i, "url": "/library/extracted/Rime Almanac/subclasses.json"}
                      for i, x in enumerate(ALMANAC)]}
        page.route("**/api/shelf", lambda r: r.fulfill(json=answer))
        drop = """() => { const dt = new DataTransfer(); dt.items.add(new File(['%PDF-'], 'rime.pdf', { type: 'application/pdf' }));
          document.querySelector('.hb-drop').dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }"""
        self.books["Rime Almanac"] = ALMANAC
        page.evaluate(drop)
        self.shows(page, "Read: Rime Almanac", CARD)
        self.press(page, "Balance them now", CARD)
        self.done(page)
        # Answered before the shelf was ever listed: the list does not ask again.
        self.fresh.append("Rime Almanac")
        self.library(page)
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(CARD).count(), 0)
        answer["alreadyKnown"] = True
        page.evaluate(drop)
        self.shows(page, "It is read.", ".hb-report")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(CARD).count(), 0)

    def test_it_goes_on_elsewhere_stops_and_goes_on_again(self):
        many = book_of(*[sub(f"Number {i}", ("fighter", "monk", "rogue")[i % 3], plate(12)) for i in range(12)])
        page = self.bench(books={"Rime Almanac": many}, slow=25)
        jobs = []
        page.on("worker", lambda w: jobs.append(w.url))
        self.library(page)
        page.click("button[aria-label='Balance all in Rime Almanac']")
        self.until(page, "() => /[3-9] of 12/.test(document.querySelector('.hb-progress')?.innerText || '')", timeout=30)
        self.hold(page, ".hb-progress button")
        page.mouse.up()
        self.shows(page, "Stopped at", LIST)
        n = page.locator(f"{LIST} [data-balanced]").count()
        self.assertGreaterEqual(n, 3)
        self.assertTrue(jobs and all(u.endswith("/homebrew/balance-worker.js") for u in jobs), "it ran beside the page")
        self.press(page, "Go on", LIST)
        page.evaluate("() => { location.hash = '#dm-world'; }")
        page.wait_for_selector("main [data-rendered='dm-world']")
        self.told(page, "Measured: Rime Almanac")
        page.evaluate("() => { location.hash = '#dm-setup'; }")
        self.shows(page, "Measured: 12 of 12", LIST)
        # A new page knows what was measured.
        page.reload()
        self.library(page)
        jobs.clear()
        self.all_in(page)
        self.assertEqual(jobs, [])

    def test_what_was_measured_is_kept_when_the_page_goes_at_once(self):
        """It was written a fifth of a second after the last answer, and every answer began that anew: a page that
        was left in time had nothing. So test_it_goes_on_elsewhere... was red now and then, on a busy machine."""
        many = book_of(*[sub(f"Number {i}", ("fighter", "monk", "rogue")[i % 3], plate(12)) for i in range(6)])
        page = self.bench(books={"Rime Almanac": many}, slow=2)
        self.library(page)
        # Left the moment the last one is there: asked in the page itself, for a word from here takes too long.
        page.evaluate("""() => { window.first = true; new MutationObserver((_, me) => { if (!/Measured: 6 of 6/.test(document.querySelector('.hb-balance')?.innerText || '')) return;
          me.disconnect(); location.reload(); }).observe(document.body, { childList: true, subtree: true, characterData: true }); }""")
        page.click("button[aria-label='Balance all in Rime Almanac']")
        page.wait_for_function("() => !window.first && document.querySelector('.hb-drop')", timeout=60000)
        self.assertEqual(page.evaluate("() => (JSON.parse(localStorage.getItem('toonanvil.balanced'))?.rows || []).length"), 6)

    def test_with_no_workers_it_runs_on_the_page(self):
        page = self.bench()
        page.evaluate("() => { window.Worker = class { constructor() { throw new Error('none here'); } }; }")
        self.library(page)
        self.all_in(page)
        self.assertIn("Hot One", self.section(page, "Would change (3)"))

    def test_the_button_for_one_and_the_list_say_the_same_with_real_campaigns(self):
        page = self.bench(real=True)
        one = {"id": "cold-hand", "name": "Cold Hand", "class": "fighter", "ruleset": "2024", "kind": "subclass", "features": [
            {"id": "grip", "level": 3, "name": "Grip", "suggestions": [{"on": True, "confidence": 1, "effect": {
                "type": "damage_rider", "dice": "3d8", "damageType": "cold", "trigger": "on_hit"}}]}]}
        got = page.evaluate("""async (one) => {
          const [ui, { acceptSuggestions }, lanes] = await Promise.all([import('/homebrew/homebrew-ui.js'), import('/homebrew/mapping.js'), import('/homebrew/balance-lanes.js')]);
          const [lane] = lanes.openLanes();
          const mine = await lane.measure(acceptSuggestions(one), null, null, 'written-1');
          lane.close();
          const { analysis, tuned } = await ui.analyse(one, { autoBalance: true });
          return { by: [analysis.by, analysis.band, mine.by, mine.band], a: [analysis.composite, analysis.sibling.name, (tuned?.applied || []).map((x) => [x.from, x.to, x.at, x.compositeAfter])], again: analysis.again, check: mine.check,
            b: [mine.before, mine.against, mine.applied.map((x) => [x.from, x.to, x.at]), mine.after] }; }""", one)
        a, b = got["a"], got["b"]
        self.assertEqual(got["by"], [{"campaign": "written-1", "measure": 3}, 0.05] * 2)
        self.assertEqual((a[0], a[1], [x[:3] for x in a[2]]), (b[0], b[1], b[2]))
        self.assertEqual(a[2][-1][3] if a[2] else a[0], b[3])
        off = lambda n: f"{abs(n) * 100:.0f}% {'over' if n > 0 else 'under'}" if round(abs(n) * 100) else "level"  # noqa: E731
        self.assertIn(f"Played again with other dice: {off(got['check']['before'])} before, {off(got['check']['after'])} after.", got["again"])
        self.assertTrue(b[2], "a case in which a number moves says more")
        print(f"\nCold Hand: off by {b[0]:.3f}, moved {b[2]}, then {b[3]:.3f}")


if __name__ == "__main__":
    unittest.main()
