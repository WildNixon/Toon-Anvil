"""The scales of the balance (app/sim/scales, tools/scales.mjs): the form of one, the numbers of the
subclass scale, and the test that says when they are stale."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_items import NODE, ROOT, ask

NUMBERS = ROOT / "app" / "sim" / "scales" / "subclass-numbers.js"
TOOL = "tools/scales.mjs"
LOAD = """
const x = await import(app + 'sim/scales/index.js'); const m = await import(app + 'sim/measured.js'); const t = await import(app + 'sim/tune.js');
const plain = (more) => x.asScale({ id: 'lamp', v: 1, for: ['lamp'], measures: 'Light', fights: false, can: () => null, measure: () => ({}), mayJudge: () => ({ over: true, under: true }), line: null, ...more });
const says = (f) => { try { f(); return null; } catch (e) { return e.message; } };
const out = {};
"""


def rules(script, timeout=240):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));", timeout)


def numbers():
    """The file is JSON behind a few lines of words."""
    text = NUMBERS.read_text(encoding="utf-8")
    return json.loads(text[text.index("export default ") + len("export default "):].rstrip().rstrip(";"))


@unittest.skipUnless(NODE, "node is not installed")
class TheForm(unittest.TestCase):
    def test_without_a_line_there_is_no_word_and_no_offer(self):
        got = rules("""
const far = { claimed: 0, measured: 9 };
const mute = plain();
out.word = [x.wordOf(mute, far), x.offerOf(mute, {}, far)];
out.refused = says(() => plain({ offer: () => ({ to: 1 }) }));
out.unsaid = says(() => plain({ line: undefined }));
out.less = says(() => plain({ mayJudge: undefined }));
""")
        self.assertEqual(got["word"], [None, None])
        self.assertIn("may offer no change", got["refused"])
        self.assertIn("does not say its line", got["unsaid"])
        self.assertIn("mayJudge", got["less"])

    def test_the_word_goes_by_the_line_and_by_what_it_may_judge(self):
        got = rules("""
const steps = plain({ line: [[0, 1], [8, 3]], offer: (thing, a) => ({ to: a.claimed }) });
const at = (claimed, measured) => x.wordOf(steps, { claimed, measured });
out.steps = [at(2, 3), at(2, 3.1), at(2, 0), at(8, 11), at(8, 12), at(2, NaN)];
const oneWay = plain({ line: 1, mayJudge: () => ({ over: true, under: false }) });
out.oneWay = [5, 0, -5].map((measured) => x.wordOf(oneWay, { measured }));
out.offers = [[2, 9], [2, 2]].map(([claimed, measured]) => x.offerOf(steps, {}, { claimed, measured }));
""")
        self.assertEqual(got["steps"], ["level", "over", "under", "level", "over", None])
        self.assertEqual(got["oneWay"], ["over", "level", None])
        self.assertEqual(got["offers"], [{"to": 2}, None], "nothing is offered for what is level")

    def test_the_subclass_says_the_words_the_balance_says(self):
        got = rules("""
const s = await x.scaleFor('subclass'); out.other = await x.scaleFor('item');
const answer = (n, band, left = [], judged = true) => ({ claimed: 0, measured: n, atLeast: left.length > 0, seen: { sure: judged }, result: { after: n, band, left } });
const same = [];
for (const band of [undefined, 0.05]) for (const n of [-0.3, -0.07, -0.05, 0, 0.05, 0.07, 0.3]) for (const left of [[], [{ name: 'q' }]]) {
  const old = t.wordOf(n, left, m.bandOf({ band })); const now = x.wordOf(s, answer(n, band, left)); if (now !== (old === 'atleast' ? null : old)) same.push([n, band, old, now]); }
out.same = same;
out.unplayed = [0.4, -0.4].map((n) => x.wordOf(s, answer(n, 0.05, [], false)));
out.can = [s.can({ class: 'fighter' }), typeof s.can({ class: 'tinker' }), s.can({ class: 'tinker' }, { own: {} })];
const [classes, campaign] = [await read('compendium/classes.json'), await read('test-campaign.json')];
const brew = { id: 'a', name: 'A', kind: 'subclass', class: 'fighter', features: [{ id: 'p', name: 'P', level: 3, text: '', effects: [{ type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' }] }] };
const a = await s.measure(brew, { campaign: { ...campaign, id: 'own-a1', levels: [{ level: 5, days: [{ kind: 'own', name: 'A', steps: [{ fight: 'F', foes: [['ogre', 2]] }] }] }] } });
out.parts = a.parts.map((p) => p.id); out.around = a.low < a.measured && a.measured < a.high; out.band = x.lineAt(s, a); out.whole = a.result.after === a.measured;
""")
        self.assertEqual((got["other"], got["same"], got["unplayed"]), (None, [], [None, None]))
        self.assertEqual(got["can"], [None, "string", None])
        self.assertEqual((got["parts"], got["around"], got["band"], got["whole"]), (["dDmg", "dSurv", "dCtl"], True, 0.05, True))


@unittest.skipUnless(NODE, "node is not installed")
class TheNumbers(unittest.TestCase):
    """app/sim/scales/subclass-numbers.js, the one place for a band."""

    def test_the_bands_are_the_ones_that_are_used_and_stand_nowhere_else(self):
        got = rules("""
const a = await import(app + 'sim/across.js');
out.first = [m.rulesFor(null), t.HOW.band, a.SUBCLASS_BAND, a.CLASS_BAND]; out.written = [m.rulesFor(m.WRITTEN), t.HOW_WRITTEN.band, t.HOW_WRITTEN.deadband]; out.own = m.rulesFor('own-ab1');
""")
        its = numbers()["campaigns"]
        keys = ("measure", "band", "deadband", "any", "alike")
        first, written = ({k: its[c][k] for k in keys} for c in ("1", "written-1"))
        self.assertEqual(got["first"], [first, first["band"], first["band"], first["any"]])
        self.assertEqual(got["written"], [written, written["band"], written["deadband"]])
        self.assertEqual(got["own"], written, "a campaign of the DM's own goes by the written one")
        self.assertEqual((first["band"], first["deadband"], first["any"], first["alike"]), (0.10, 0.02, 0.45, 0.45), "the first campaign keeps the bands its kept answers were made with")
        self.assertEqual((written["band"], written["deadband"]), (0.05, 0.005), "5 points are the user's choice")
        for path in (*(ROOT / "app" / "sim").glob("*.js"), ROOT / "app/sim/scales/index.js", ROOT / "app/sim/scales/subclass.js"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?i)\b\w*(?:band|deadband|alike|any)\s*[=:]\s*0?\.\d", path.name)
        self.assertNotRegex(json.dumps(json.loads((ROOT / "sim" / "bars.json").read_text(encoding="utf-8"))), r'"balanceBand"')

    def test_the_bands_between_classes_are_what_the_proof_says(self):
        its = numbers()["campaigns"]["written-1"]
        told = its["proof"]["between"]
        self.assertEqual((told["pairs"], told["comparisons"], told["closest"]["comparisons"]), (66, 132, 12))
        self.assertGreaterEqual(told["dice"], 36)
        self.assertLess(0, its["any"] - told["fourInFive"] + 0.0006)
        self.assertLess(its["any"] - told["fourInFive"], 0.0106, "the next whole point")
        self.assertLessEqual(its["alike"], its["any"])
        self.assertEqual(its["alike"] < its["any"], told["closest"]["byChance"] < 0.05 and told["closest"]["fourInFive"] < told["fourInFive"])

    def test_what_is_missed_is_in_the_file(self):
        its = numbers()["campaigns"]
        for name, one in its.items():
            with self.subTest(name):
                found = one["proof"]["found"]
                self.assertEqual("missed" in found["counted"], found["biggest"] < 0.80)
                self.assertIn("chosen after the numbers had been seen", found["counted"])
                self.assertIn(f"finds {round(found['biggest'] * 100 + 1e-9)}", one["say"], "the whole share is told, not only the kinder one")
        self.assertEqual(its["written-1"]["proof"]["misses"], [])
        self.assertTrue(its["1"]["kept"])


@unittest.skipUnless(NODE, "node is not installed")
class TheMaker(unittest.TestCase):
    """tools/scales.mjs"""

    def test_it_refuses_when_a_bar_is_missed_and_says_which(self):
        got = ask(f"""
const s = await import(pathToFileURL(process.argv[1] + '/{TOOL}').href);
const good = {{ found: {{ biggest: 0.7, withoutCasterWeapons: 0.86 }}, order: 0.9, wrong: 0, nothing: 0, dice: {{ outside: 0.01 }}, word: 0.04 }};
const out = {{ good: s.missed(good), found: s.missed({{ ...good, found: {{ biggest: 0.9, withoutCasterWeapons: 0.79 }} }}), two: s.missed({{ ...good, order: 0.8, wrong: 0.03 }}).length }};
// Twelve classes on a line, each closest to the one beside it; and the same with neighbours that are no nearer.
const ids = Array.from({{ length: 12 }}, (_, i) => i); const off = (a, b) => (a - b) / 100;
const near = s.between(ids, off, (a) => (a ? a - 1 : 1), 36); const far = s.between(ids, off, (a) => (a + 6) % 12, 36);
out.near = [near.any, near.alike, near.proof.pairs]; out.far = [far.any, far.alike];
console.log(JSON.stringify(out));""", 120)
        self.assertEqual(got["good"], [])
        self.assertEqual(len(got["found"]), 1)
        self.assertIn("the biggest faults found: 79%, and the bar is at least 80%", got["found"][0])
        self.assertEqual(got["two"], 2)
        self.assertEqual((got["near"], got["far"]), ([0.07, 0.01, 66], [0.07, 0.07]), "112 of 132 lie within 7 steps, and 102 within 6")

    def test_the_numbers_are_those_the_engine_plays(self):
        """All twelve standard heroes, in both campaigns. Red: run the maker, read its proof, and say in the
        changelog what moved. An answer that somebody may have kept is a measure more (app/sim/measured.js)."""
        done = subprocess.run([NODE, str(ROOT / TOOL)], capture_output=True, text=True, encoding="utf-8", timeout=240)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout[-2000:])

    def in_a_copy(self, change):
        """What the check says of a copy of the app in which one file is changed."""
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)
            shutil.copytree(ROOT / "app", copy / "app", ignore=shutil.ignore_patterns("fonts", "assets", "icons"))
            (copy / "tools").mkdir()
            shutil.copy(ROOT / TOOL, copy / TOOL)
            change(copy / "app")
            done = subprocess.run([NODE, str(copy / TOOL)], capture_output=True, text=True, encoding="utf-8", timeout=240)
            self.assertEqual(done.stderr, "")
            return done.returncode, done.stdout

    def swapped(self, name, old, new):
        def change(app):
            text = (app / name).read_text(encoding="utf-8")
            self.assertIn(old, text)
            (app / name).write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        return change

    def test_a_number_changed_by_hand_is_red(self):
        code, said = self.in_a_copy(self.swapped("sim/scales/subclass-numbers.js", '"band": 0.05', '"band": 0.06'))
        self.assertEqual(code, 1)
        self.assertIn("changed by hand", said)

    def test_an_attack_that_hits_harder_is_red_and_a_comment_is_not(self):
        def harder(app):
            path = app / "data/compendium/monsters.json"
            beasts = json.loads(path.read_text(encoding="utf-8"))
            ogre = next(b for b in beasts if b["id"] == "ogre")
            ogre["actions"][0]["text"] = re.sub(r"\+\d+", "+19", ogre["actions"][0]["text"], count=1)
            path.write_text(json.dumps(beasts), encoding="utf-8")
        code, said = self.in_a_copy(harder)
        self.assertEqual(code, 1)
        self.assertIn("Campaign written-1", said)
        self.assertIn("node tools/scales.mjs subclass --write", said)
        self.assertEqual(self.in_a_copy(self.swapped("sim/written.js", "/** What was read once is kept", "/** Another comment. What was read once is kept"))[0], 0)

    def test_the_files_are_kept_for_offline(self):
        shell = (ROOT / "app" / "sw.js").read_text(encoding="utf-8")
        for name in ("index", "subclass", "subclass-numbers"):
            self.assertIn(f"'./sim/scales/{name}.js'", shell)


if __name__ == "__main__":
    unittest.main()
