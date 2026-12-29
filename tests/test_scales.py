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

# Each kind of fault that is planted, as the file names it, and what else the probe plays.
KINDS = {"rider": "a die on every hit", "hit": "a bonus to hit", "dmg": "a bonus to damage", "hp": "more hit points", "ac": "a bonus to armour class", "react": "a reaction that lowers damage",
         "blow": "a blow with the bonus action", "resist": "resistances", "save": "a bonus to saves", "cond": "conditions", "lesshit": "a penalty to hit", "lessac": "a penalty to armour class",
         "lessdmg": "a penalty to damage", "lesshp": "fewer hit points"}
MORE = ["sure", "area", "whole", "paid", "halve", "back", "shrug", "fists", "steady", "calm", "free", "pool", "cantrip",
        "ward", "vow", "cheer", "order", "instead", "gift", "mend", "luck", "foil", "spare", "arms", "mail"]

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
        # This held `alike` to `any` while no answer went by it. Since measure 2 the closest are nearer than by chance, and across.js goes by it.
        self.assertEqual(numbers()["campaigns"]["1"]["alike"], numbers()["campaigns"]["1"]["any"], "the first campaign keeps the one band its answers were made with")
        got = rules("""
const { apartOf } = await import(app + 'sim/across.js');
const closest = (sure, next) => ({ sure, like: 0.9, runnersUp: [{ like: next }] });
const all = [closest('clear', 0.5), closest('clear', 0.9), closest('clear', 0.95), closest('tie', 0.89), closest('far', 0.2), closest('unknown', 0.2)];
out.written = all.map((x) => apartOf(x, m.WRITTEN).apart); out.first = all.map((x) => apartOf(x).apart);
const { classWords } = await import(app + 'sim/across.js'); const its = { composite: 0.15, axes: { dDmg: 0.15, dSurv: 0.15, dCtl: 0.15 }, band: 0.11, verdict: 'strong', nearest: true }; out.words = classWords('Lamp', its, 'Rogue');
""")
        self.assertEqual(got["written"], [its["alike"]] + [its["any"]] * 5, "only where one class is clearly the closest, and not where the DM chose another")
        self.assertIn("Four in five standard classes lie no more than 11% from the one most like them by this measure, so look at the class.", got["words"])
        self.assertEqual(set(got["first"]), {numbers()["campaigns"]["1"]["any"]})
        self.assertEqual(its["alike"] < its["any"], told["closest"]["byChance"] < 0.05 and told["closest"]["fourInFive"] < told["fourInFive"])

    def test_what_is_missed_is_in_the_file(self):
        its = numbers()["campaigns"]
        for name, one in its.items():
            with self.subTest(name):
                found = one["proof"]["found"]
                self.assertEqual("missed" in found["counted"], found["biggest"] < 0.80)
                self.assertIn("chosen after the numbers had been seen", found["counted"])
                self.assertIn(f"finds {round(found['biggest'] * 100 + 1e-9)}", one["say"], "the whole share is told, not only the kinder one")
                # What it does not see, by name: whoever shows `say` cannot forget it.
                for kind, share in found["byKind"].items():
                    self.assertEqual(KINDS[kind] in one["say"], share < 0.5, f"{kind}: {share}")
                self.assertEqual(sorted(found["notPlanted"]["ac"]), ["barbarian", "monk", "sorcerer", "wizard"])
                self.assertEqual(found["of"], (14 * 12 - 8) * 3)
                self.assertIn("24 of 504 are left out", found["counted"])
                self.assertEqual(any(m.startswith("the biggest faults found, over everything") for m in one["proof"]["misses"]), found["biggest"] < 0.80, "told as missed, however else it is counted")
        self.assertTrue(its["1"]["kept"])

    def test_the_gifts_to_friends_have_a_row_of_their_own(self):
        its = numbers()["campaigns"]
        self.assertNotIn("friends", its["1"]["proof"], "nobody is helped in the first campaign")
        row = its["written-1"]["proof"]["friends"]
        self.assertEqual((row["of"], row["nothingOf"], len(row["byKind"])), (11 * 12 * 3, 5 * 12 * 3, 11))
        self.assertEqual(any("gifts to friends found" in m for m in its["written-1"]["proof"]["misses"]), row["biggest"] < 0.80)
        self.assertIn(f"gifts to the friends of a hero it finds {round(row['biggest'] * 100 + 1e-9)}", its["written-1"]["say"])
        self.assertEqual("a bonus to saves (" in its["written-1"]["say"].split("What friends get")[-1], 0 < row["byKind"]["save"] < 0.5)


@unittest.skipUnless(NODE, "node is not installed")
class TheProbe(unittest.TestCase):
    """What only a homebrew subclass brings is played by no standard hero."""

    def test_it_plays_every_kind_of_rule_and_sees_each(self):
        for name, one in numbers()["campaigns"].items():
            probe = one["probe"]
            self.assertEqual(sum(" " not in k for k in probe), 12)
            kinds = {re.sub(r"\d$", "", k.split()[1]) for k in probe if " " in k}
            self.assertLessEqual({*KINDS, *MORE}, kinds)
            if name != "1":      # in the first one a condition does nothing, and no reaction resists
                self.assertEqual([k for k in probe if " " in k and probe[k] == probe[k.split()[0]]], [], "it was planted and no fight shows it, so it guards nothing")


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
out.end = s.verdict(good); out.met = s.verdict({{ ...good, found: {{ biggest: 0.8, withoutCasterWeapons: 0.86 }} }});
const all = {{ ...good, found: {{ biggest: 0.8, withoutCasterWeapons: 0.86 }} }}; const kind = {{ biggest: 0.9, order: 0.9, wrong: 0, nothing: 0 }};
out.friends = [kind, {{ ...kind, biggest: 0.79 }}, {{ biggest: 0.1, order: 0.1, wrong: 0.1, nothing: 0.1 }}].map((friends) => s.allMissed({{ ...all, friends }}).length); out.writes = s.missed({{ ...all, friends: {{ ...kind, biggest: 0.1 }} }}).length;
console.log(JSON.stringify(out));""", 120)
        self.assertEqual(got["good"], [])
        self.assertEqual(len(got["found"]), 1)
        self.assertIn("the biggest faults found: 79%, and the bar is at least 80%", got["found"][0])
        self.assertEqual(got["two"], 2)
        # The one way of counting that was chosen after the numbers had been seen never makes it "met".
        self.assertNotIn("Every bar is met", got["end"])
        self.assertIn("MISSED: the biggest faults found, over everything that was planted: 70%, and the bar is at least 80%", got["end"])
        self.assertIn("chosen after the numbers had been seen, so the bar stays missed", got["end"])
        self.assertEqual(got["met"], "Every bar is met.")
        self.assertEqual((got["friends"], got["writes"]), ([0, 1, 4], 0), "a bar of the friends is told, and no band hangs on it")
        self.assertEqual((got["near"], got["far"]), ([0.07, 0.01, 66], [0.07, 0.07]), "112 of 132 lie within 7 steps, and 102 within 6")

    def test_the_numbers_are_those_the_engine_plays(self):
        """All twelve standard heroes, in both campaigns. Red: run the maker, read its proof, and say in the
        changelog what moved. An answer that somebody may have kept is a measure more (app/sim/measured.js)."""
        done = subprocess.run([NODE, str(ROOT / TOOL)], capture_output=True, text=True, encoding="utf-8", timeout=240)
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout[-2000:])

    def in_a_copy(self, change, *args):
        """What the check says of a copy of the app in which one file is changed."""
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)
            shutil.copytree(ROOT / "app", copy / "app", ignore=shutil.ignore_patterns("fonts", "assets", "icons"))
            (copy / "tools").mkdir()
            shutil.copy(ROOT / TOOL, copy / TOOL)
            change(copy / "app")
            done = subprocess.run([NODE, str(copy / TOOL), *args], capture_output=True, text=True, encoding="utf-8", timeout=240)
            self.assertEqual(done.stderr, "")
            if args:
                self.assertEqual((copy / "app/sim/scales/subclass-numbers.js").read_bytes(), NUMBERS.read_bytes(), "nothing was written")
            return done.returncode, done.stdout

    def swapped(self, name, old, new):
        def change(app):
            text = (app / name).read_text(encoding="utf-8")
            self.assertIn(old, text)
            (app / name).write_bytes(text.replace(old, new, 1).encode("utf-8"))
        return change

    def test_it_runs_when_its_folder_is_reached_through_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "linked"
            try:
                link.symlink_to(ROOT, target_is_directory=True)
            except OSError:
                self.skipTest("this computer lets nobody make a link")
            done = subprocess.run([NODE, str(link / TOOL), "no-such-scale"], capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertNotEqual((done.returncode, done.stdout + done.stderr), (0, ""), "it did nothing, and did not say so")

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

    def test_a_rule_that_only_homebrew_has_is_seen_when_it_is_played_otherwise(self):
        """None of these moves a standard hero, and no other test was red for the first three."""
        for what, old, new in (("fighter react3", "less = throwDice(diceOf(does.dice), rng)", "less = 2 * throwDice(diceOf(does.dice), rng)"),
                               ("fighter blow3", "hurt(f, a.expectedDamage,", "hurt(f, 2 * a.expectedDamage,"),
                               ("fighter sure", "rng.float() < 0.65;", "rng.float() < 0.9;"),
                               ("fighter halve", "half ? Math.floor(a / 2) : a", "half ? Math.floor(a / 3) : a")):
            with self.subTest(what):
                code, said = self.in_a_copy(self.swapped("sim/written.js", old, new))
                self.assertEqual(code, 1)
                self.assertIn(what, said)

    def test_it_does_not_write_a_moved_campaign_under_the_same_measure(self):
        """The check would be green again, and old answers would stand beside new ones under one mark."""
        change = self.swapped("sim/written.js", "hurt(f, a.expectedDamage,", "hurt(f, 2 * a.expectedDamage,")
        code, said = self.in_a_copy(change, "subclass", "--write", "--campaign", "written-1")
        self.assertEqual(code, 1)
        self.assertIn("is still measure 2", said)
        self.assertNotIn("--same-measure", said, "the app measures in it, so answers of it are kept")
        code, said = self.in_a_copy(change, "subclass", "--write", "--campaign", "written-1", "--same-measure")
        self.assertEqual(code, 1, "and there is no way round")
        self.assertIn("is still measure 2", said)
        self.assertIn("nothing was written", said)
        code, said = self.in_a_copy(self.swapped("sim/campaign.js", "encounters: 8 }", "encounters: 7 }"), "subclass", "--write", "--campaign", "1", "--same-measure")
        self.assertEqual(code, 1)
        self.assertIn("is still measure 4", said)
        self.assertNotIn("--same-measure", said, "answers of the first one are kept")

    def test_the_files_are_kept_for_offline(self):
        shell = (ROOT / "app" / "sw.js").read_text(encoding="utf-8")
        for name in ("index", "subclass", "subclass-numbers"):
            self.assertIn(f"'./sim/scales/{name}.js'", shell)


if __name__ == "__main__":
    unittest.main()
