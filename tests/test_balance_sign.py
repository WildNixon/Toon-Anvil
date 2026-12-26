"""The balance score has the right sign: tough counts as strong, a button counts as nothing.

A standard subclass gets one more feature and is measured by the one without it,
with the same dice. Real campaigns to level 20, so the first class takes a while.
What is not held here: that a single point of armour class is seen, and that a
price for an action means anything.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.test_items import NODE, READER, ROOT, ask
from tests.test_v36_homebrew import GUARD, Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

CAMPAIGNS = """
const { runCampaign } = await import(app + 'sim/campaign.js');
const { SIBLING, ...t } = await import(app + 'sim/tune.js');
const c = {}; for (const k of ['classes', 'species', 'backgrounds', 'feats', 'equipment', 'monsters', 'spells']) c[k] = await read(`compendium/${k}.json`);
const { monsters, spells, ...lists } = c;
const srdEffects = await read('srd-effects.json'); const { mechanics } = await read('spell-mechanics.json');
const rules = { monsters, spells, mechanics };
const its = (k) => c.classes.find((x) => x.id === k).subclasses.find((s) => s.id === SIBLING[k]);
const planted = (k, effects) => ({ ...its(k), id: 'planted', class: k, features: [
  ...its(k).features.map((f) => ({ ...f, effects: f.effects?.length ? f.effects : srdEffects[k]?.[f.name] || [] })),
  { id: 'p', name: 'Lamp Dance', level: 3, text: '', effects }] });
const play = (k, brew, seed, maxLevel = 20) => runCampaign({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, classId: k, subclassId: brew.id, seed, maxLevel });
const mean = (list) => Object.fromEntries(Object.keys(list[0]).map((k) => [k, list.reduce((n, m) => n + m[k], 0) / list.length]));
const PLANT = { same: [], resist: [{ type: 'resistance', types: ['bludgeoning', 'piercing', 'slashing'] }], hp2: [{ type: 'hp_bonus', value: '2*level' }],
  idle: [{ type: 'action_option', name: 'Lamp Dance', action: 'bonus' }],
  prone: [{ type: 'action_option', name: 'Lamp Dance', action: 'bonus', save: { ability: 'str', dc: 'spell' }, conditions: ['prone'], forcedMove: 15 }] };
const out = {};
"""


def long(script):
    done = subprocess.run([NODE, "--input-type=module", "-e", READER + CAMPAIGNS + script + "\nconsole.log(JSON.stringify(out));", str(ROOT)],
                          capture_output=True, text=True, encoding="utf-8", timeout=1200)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout)


CLASSES = ["barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger", "rogue", "sorcerer", "warlock", "wizard"]


@unittest.skipUnless(NODE, "node is not installed")
class TheSign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask_for = lambda some: long("""
for (const k of %s) {
  const at = {}; const got = {};
  for (const [name, seeds] of [['same', 4], ['resist', 4], ['hp2', 4], ['idle', 1], ['prone', 1]]) {
    got[name] = Array.from({ length: seeds }, (_, s) => play(k, planted(k, PLANT[name]), s).metrics);
  }
  const { control, cpa, ...plain } = got.same[0];
  for (const name of ['resist', 'hp2', 'idle', 'prone']) at[name] = t.score(mean(got[name]), mean(got.same.slice(0, got[name].length))).composite;
  at.just = ['idle', 'prone'].map((name) => { const { control: a, cpa: b, ...m } = got[name][0]; return JSON.stringify(m) === JSON.stringify(plain); });
  out[k] = at;
}""" % json.dumps(some))  # noqa: E731
        with ThreadPoolExecutor(2) as two:
            cls.got = {k: v for part in two.map(ask_for, (CLASSES[::2], CLASSES[1::2])) for k, v in part.items()}

    def test_a_tough_hero_is_never_weaker_for_it(self):
        self.assertEqual(len(self.got), 12)
        for what in ("resist", "hp2"):
            low = [k for k, v in self.got.items() if v[what] < 0]
            self.assertLessEqual(len(low), 1, f"{what} lowers the number for {low}")

    def test_an_action_without_an_effect_moves_the_number_by_nothing(self):
        for what in ("idle", "prone"):
            self.assertEqual({k: v[what] for k, v in self.got.items()}, dict.fromkeys(CLASSES, 0), what)
        self.assertEqual([k for k, v in self.got.items() if v["just"] != [True, True]], [], "and the fights are the same fights")


@unittest.skipUnless(NODE, "node is not installed")
class TheCampaign(unittest.TestCase):
    # Of the campaign as it was before the falls were counted (103d858). Another number here is another
    # campaign: then CAMPAIGN in app/sim/measured.js moves too, and the bars are measured anew.
    AS_BEFORE = {"fighter": "ef3e9d9db88e139f", "wizard": "ac83743766fe00ef", "monk": "a49c615ef3b353f0"}

    def test_it_plays_to_the_digit_as_before_and_counts_the_falls_beside_it(self):
        got = long("""
for (const [k, seed] of [['fighter', 0], ['wizard', 1], ['monk', 2]]) {
  const r = runCampaign({ ...rules, sources: { ...lists, srdEffects, homebrew: [] }, classId: k, subclassId: SIBLING[k], seed });
  const { falls, fallRate, wipes, downed, encounters } = r.metrics;
  out[k] = { falls, fallRate, wipes, downed, encounters, by: r.campaign, levels: r.perLevel.reduce((n, l) => n + l.falls, 0) };
  delete r.campaign; delete r.metrics.falls; delete r.metrics.fallRate; r.perLevel.forEach((l) => { delete l.falls; });
  out[k].text = JSON.stringify(r);
}""")
        for k, r in got.items():
            with self.subTest(hero=k):
                self.assertEqual(hashlib.sha256(r["text"].encode()).hexdigest()[:16], self.AS_BEFORE[k])
                self.assertGreater(r["falls"], r["downed"], "counted before the allies pick the hero up")
                self.assertGreaterEqual(r["falls"], r["wipes"])
                self.assertLessEqual(r["falls"], r["encounters"], "once a fight")
                self.assertEqual((r["falls"], r["by"]), (r["levels"], 1))
                self.assertAlmostEqual(r["fallRate"], r["falls"] / r["encounters"], 4)


@unittest.skipUnless(NODE, "node is not installed")
class TheWord(unittest.TestCase):
    def test_with_something_not_weighed_it_is_never_under(self):
        got = ask("""
const b = await import(app + 'homebrew/balance.js'); const x = await import(app + 'sim/executable.js'); const { wordOf } = await import(app + 'sim/tune.js');
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects, suggestions: effects.map((effect) => ({ effect, confidence: 1 })) });
const plate = f('Frost Plate', { type: 'ac_formula', base: 13, ability: 'dex' });
const hum = f('Quiet Step', { type: 'action_option', name: 'Quiet Step', action: 'bonus' });
const blow = f('Lamp Strike', { type: 'action_option', name: 'Lamp Strike', action: 'bonus', expectedDamage: 7 });
const push = f('Lamp Push', { type: 'action_option', name: 'Lamp Push', action: 'bonus', expectedDamage: 7, forcedMove: 10 });
const words = f('Lamp Word', { type: 'reaction_option', trigger: 'other', response: { kind: 'other' } });
const halve = f('Lamp Ward', { type: 'reaction_option', trigger: 'takes_damage', response: { kind: 'reduce_damage', halve: true } });
const brew = (...features) => ({ id: 'a', name: 'a', class: 'fighter', features });
const left = x.notWeighed(brew(plate, hum, blow, push, words, halve));
const out = { left, says: x.notWeighedWords(left), one: x.notWeighedWords(left.slice(0, 1)), none: x.notWeighedWords([]), beside: x.notWeighed(brew(plate, hum), brew(hum)) };
out.words = [[-0.3, []], [-0.3, left], [0.3, left], [-0.05, left]].map(([n, l]) => wordOf(n, l));
const at = (after, l) => b.groupOf({ status: 'done', brew: brew(plate, hum), result: { after, before: after, applied: [], axes: { dDmg: after, dSurv: after }, left: l } });
out.groups = [at(-0.3, []), at(-0.3, left), at(0.3, left), at(-0.05, left)];
out.say = [b.offWords(-0.3, left), b.offWords(0.3, left), b.offWords(-0.3)];
console.log(JSON.stringify(out));""")
        self.assertEqual(got["left"], [{"name": "Quiet Step", "more": False}, {"name": "Lamp Push", "more": True}, {"name": "Lamp Word", "more": False}])
        self.assertEqual(got["says"], "Not weighed: Quiet Step, Lamp Push beyond its damage, Lamp Word. No fight shows what they do.")
        self.assertEqual((got["one"], got["none"]), ("Not weighed: Quiet Step. No fight shows what it does.", ""))
        self.assertEqual(got["beside"], [], "what its neighbour has too is no difference")
        self.assertEqual(got["words"], ["under", "atleast", "over", "level"])
        self.assertEqual(got["groups"], ["off", "atleast", "off", "level"])
        self.assertEqual(got["say"], ["at least level (30% under without what is not weighed)", "30% over", "30% under"])

    def test_no_number_is_made_stronger_to_make_up_for_what_is_not_weighed(self):
        got = long("""
const { tune } = t;
const weak = (more) => ({ id: 'weak', name: 'Weak', class: 'fighter', features: [
  { id: 'a', name: 'Frail', level: 3, text: '', effects: [{ type: 'hp_bonus', value: '-3*level' }, { type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' }] }, ...more] });
const idle = { id: 'p', name: 'Lamp Dance', level: 3, text: '', effects: PLANT.idle };
const go = async (brew) => { const r = await tune({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, brew, seeds: 1, maxRounds: 1, maxLevel: 8,
  measured: { mine: { stDpr: 5, fallRate: 0.6 }, sibling: { stDpr: 10, fallRate: 0.3 } } }); return [r.history.length, r.applied.length, r.reason, r.left, r.by]; };
out.idle = await go(weak([idle]));
""")
        self.assertEqual(got["idle"][:2], [1, 0], "not one campaign was played for it")
        self.assertIn("not weighed", got["idle"][2])
        self.assertEqual(got["idle"][3], [{"name": "Lamp Dance", "more": False}])
        self.assertEqual(got["idle"][4], {"campaign": 1, "measure": 4}, "the answer says where it came from")

    def test_the_bars_are_the_ones_that_are_used(self):
        bars = json.loads((ROOT / "sim" / "bars.json").read_text(encoding="utf-8"))
        got = ask("""
const t = await import(app + 'sim/tune.js'); const m = await import(app + 'sim/measured.js'); const b = await import(app + 'homebrew/balance.js'); const v = await import(app + 'sim/vectors.js');
const s = t.score({ stDpr: 12, fallRate: 0.25, wipeRate: 1, cpa: 9 }, { stDpr: 10, fallRate: 0.5, wipeRate: 0, cpa: 0 });
console.log(JSON.stringify({ fall: t.FALL_SCALE, band: [t.HOW.band, b.BAND], by: [m.CAMPAIGN, m.MEASURE_VERSION, v.MEASURE_VERSION], s, key: b.answerKey({ key: 'k' }), axes: v.AXES }));""")
        self.assertEqual((bars["version"], bars["fallRateScale"], [bars["balanceBand"]] * 2), (3, got["fall"], got["band"]))
        self.assertEqual([bars["campaign"], bars["measure"], bars["measure"]], got["by"])
        self.assertFalse({"wipeRateScale", "controlScale"} & set(bars))
        self.assertAlmostEqual(got["s"]["composite"], 0.6)
        self.assertEqual(list(got["s"]["axes"]), ["dDmg", "dSurv"], "neither wipes nor buttons")
        self.assertEqual(got["key"], "c1m4-k", "a second campaign can stand beside this one")
        self.assertNotIn("wipeRate", got["axes"])


def balanced(id, name, by=None, hand=False):
    brew = json.loads(json.dumps(GUARD))
    brew.update(id=id, name=name, **({"balancedBy": by} if by else {}))
    if not hand:
        brew["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
    return brew


class TheNotice(Bench):
    OLD = ".hb-old"

    def setUp(self):
        super().setUp()
        for brew in (balanced("reed-guard", "Reed Guard"), balanced("moss-guard", "Moss Guard", {"campaign": 1, "measure": 3}),
                     balanced("dawn-guard", "Dawn Guard", {"campaign": 1, "measure": 4}), balanced("plain-guard", "Plain Guard", hand=True)):
            self.keep("homebrew", brew)
        self.was = self.all_of()

    def all_of(self):
        return {i: self.disk("homebrew", i) for i in ("reed-guard", "moss-guard", "dawn-guard", "plain-guard")}

    def test_it_names_the_right_ones_once_and_changes_none(self):
        page = self.bench()
        page.wait_for_selector(self.OLD)
        said = page.inner_text(self.OLD)
        self.assertIn("These 2 were balanced by a measure that counted toughness the wrong way round and took any button for strength", said)
        self.assertIn("Reed Guard", said)
        self.assertIn("Moss Guard", said)
        self.assertNotRegex(said, "Dawn|Plain")
        self.assertEqual(self.all_of(), self.was)
        self.press(page, "Leave the numbers as they are")
        page.wait_for_selector(self.OLD, state="detached")
        page.reload()
        page.wait_for_selector(".hb-row[data-brew='reed-guard']")
        self.assertEqual(page.locator(self.OLD).count(), 0, "said once")
        self.assertEqual(self.all_of(), self.was)
        # The own numbers are as near as before.
        row = page.locator(".hb-row[data-brew='reed-guard']")
        row.locator("summary").click()
        row.get_by_text("Go back to your own numbers", exact=True).click()
        self.came(lambda: self.disk("homebrew", "reed-guard")["features"][0]["effects"][0]["base"], 14)

    def test_balanced_again_it_is_measured_and_kept_only_when_asked(self):
        page = self.bench()
        self.quick(page)
        page.wait_for_selector(self.OLD)
        self.press(page, "Balance them again")
        self.until(page, "() => /Measured: 2 of 2/.test(document.querySelector('.hb-balance')?.innerText || '')", timeout=60)
        self.assertEqual(self.all_of(), self.was, "nothing is moved unasked")
        self.assertEqual(page.locator(self.OLD).count(), 0)
        self.assertNotIn("Dawn Guard", page.inner_text(".hb-balance"))
        # What is kept from now on says which measure moved it.
        self.keep("homebrew", {**self.HOT, "id": "hot-guard", "name": "Hot Guard"})
        page.reload()
        page.wait_for_selector("button[aria-label='Edit Hot Guard']")
        page.click("button[aria-label='Edit Hot Guard']")
        page.wait_for_selector(".hb-review")
        self.press(page, "Measure + auto-balance")
        self.shows(page, "These are not in use yet", ".hb-review")
        self.press(page, "Keep this version")
        self.came(lambda: self.disk("homebrew", "hot-guard").get("balancedBy"), {"campaign": 1, "measure": 4})
        page.wait_for_selector(".hb-review", state="detached")
        self.assertEqual(page.locator(self.OLD).count(), 0)
        row = page.locator(".hb-row[data-brew='hot-guard']")
        row.locator("summary").click()
        row.get_by_text("Go back to your own numbers", exact=True).click()
        self.came(lambda: self.disk("homebrew", "hot-guard")["features"][0]["effects"][0], self.HOT["features"][0]["effects"][0])
        self.assertNotIn("balancedBy", self.disk("homebrew", "hot-guard"))


if __name__ == "__main__":
    unittest.main()
