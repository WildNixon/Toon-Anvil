"""What a subclass is worth in a talk (app/sim/social-worth.js), and where it is said.

The first half plays the talks in node with invented features. The second is the
list of "Balance all" and the bench, with an invented book. The number of the fights
is never touched by any of it.
"""
from __future__ import annotations

import unittest

import tests.test_balance as balance
from tests.test_balance import LIST, book_of, plate, sub
from tests.test_items import NODE, ask
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

LOAD = """
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.document = { addEventListener() {}, querySelectorAll: () => [], querySelector: () => null };
const w = await import(app + 'sim/social-worth.js'); const { SIBLING } = await import(app + 'sim/tune.js');
const { acceptSuggestions, suggestAll } = await import(app + 'homebrew/mapping.js');
const rules = { ...await read('social.json'), ...await read('social-dm.json') }; const grows = (await read('test-campaign.json')).hero;
const classes = await read('compendium/classes.json');
const sources = { classes, species: [], backgrounds: [], feats: [], equipment: await read('compendium/equipment.json'), srdEffects: await read('srd-effects.json'), homebrew: [] };
const brew = (cls, ...texts) => acceptSuggestions(suggestAll({ id: 'sub-t', kind: 'subclass', name: 'T', class: cls,
  features: texts.map((text, i) => ({ id: `f${i}`, name: `Gift ${i}`, level: 3, text })) }, {}));
const ask = async (cls, ...texts) => { const x = await w.socialWorth(brew(cls, ...texts), { sources, sibling: SIBLING[cls], grows, rules });
  return { ...x, size: w.sizeOf(x), say: w.worthWords(x) }; };
const out = {};
"""
SKILLS = "You gain proficiency in the Persuasion and Insight skills."
TILT = "You have Advantage on Charisma (Persuasion) checks."


@unittest.skipUnless(NODE, "node is not installed")
class TheScore(unittest.TestCase):
    def test_it_plays_talks_as_the_band_does(self):
        """The same number for every way of asking is a party of the band, whose wins were worked out on paper."""
        got = ask(LOAD + """
        const { EXACT, PARTIES } = await import(app + 'sim/social.js');
        const own = (mod) => ({ mod, up: [], down: [], dice: [] });
        for (const [id, p] of Object.entries(PARTIES)) out[id] = [w.winsWith(Object.fromEntries(Object.keys(rules.approaches).map((a) => [a, own(a === 'probe' ? p.probe : p.ask)])), rules, 6000), EXACT[id].probe];
        console.log(JSON.stringify(out));""")
        self.assertEqual(len(got), 4)
        for name, (played, exact) in got.items():
            self.assertAlmostEqual(played, exact, delta=2.5, msg=name)

    def test_what_helps_in_a_talk_and_what_does_not(self):
        got = ask(LOAD + f"""
        out.skills = await ask('fighter', {SKILLS!r}); out.tilt = await ask('fighter', {TILT!r});
        out.expert = await ask('fighter', 'You gain Expertise in the Persuasion skill.');
        out.pick = await ask('fighter', 'You gain proficiency in one of the following skills of your choice: Deception, Insight, or Persuasion.');
        out.one = await ask('fighter', 'You gain proficiency in the Persuasion skill.');
        out.fight = await ask('fighter', 'Your weapon attacks deal an extra 1d6 fire damage.');
        out.unread = await ask('fighter', 'You learn to tell when somebody is lying.', {SKILLS!r});
        out.again = await ask('fighter', {SKILLS!r});
        console.log(JSON.stringify(out));""")
        for name in ("skills", "tilt", "expert", "pick"):
            self.assertGreater(got[name]["gain"], 10, name)
            self.assertIn("In talks: a hero", got[name]["say"]["words"])
        self.assertAlmostEqual(got["one"]["gain"], got["one"]["training"], delta=0.001, msg="training in Persuasion is worth just that")
        self.assertAlmostEqual(got["pick"]["gain"], got["one"]["gain"], delta=0.001, msg="a player who is to talk picks Persuasion")
        self.assertEqual((got["skills"]["hero"], got["expert"]["hero"]), ("fresh", "trained"), "Expertise needs a skill to be in")
        self.assertEqual((got["fight"]["gain"], got["fight"]["left"], got["fight"]["size"]), (0, [], "none"))
        self.assertIn("nothing in it changes a roll", got["fight"]["say"]["words"])
        self.assertEqual(got["unread"]["left"], ["Gift 0"], "what the app could not read is named, and the other is not")
        self.assertAlmostEqual(got["unread"]["gain"], got["skills"]["gain"], delta=0.001)
        self.assertEqual(got["again"], got["skills"], "the same dice every time")

    def test_what_the_phone_lays_on_a_roll_counts_and_what_it_asks_about_does_not(self):
        got = ask(LOAD + """
        out.plus = await ask('fighter', 'When you make a Charisma (Persuasion) check, you gain a +2 bonus to the check.');
        out.die = await ask('fighter', 'When you make a Charisma (Persuasion) check, you can add 1d4 to the check.');
        out.low = await ask('fighter', 'When you make a Charisma (Persuasion) check, you can treat a roll of 9 or lower on the d20 as a 10.');
        out.boats = await ask('fighter', 'You have advantage on Charisma checks related to boats and those who own them.');
        console.log(JSON.stringify(out));""")
        for name in ("plus", "die", "low"):
            self.assertGreater(got[name]["gain"], 4, name)
            self.assertEqual((got[name]["left"], got[name]["sometimes"]), ([], []), name)
        self.assertEqual((got["boats"]["gain"], got["boats"]["sometimes"], got["boats"]["left"]), (0, ["Gift 0"], []))
        self.assertIn("Gift 0 is offered beside a roll for the player to tick", got["boats"]["say"]["words"])

    def test_the_picks_of_the_class_are_not_the_subclass(self):
        """A bard who gains any skill could put the Expertise of the class into it. That is the bard's, not the gift's."""
        got = ask(LOAD + """
        out.threat = await ask('bard', 'You gain proficiency in the Intimidation skill.'); out.much = await ask('bard', 'You have advantage on Charisma checks.');
        console.log(JSON.stringify(out));""")
        self.assertLess(got["threat"]["gain"], got["threat"]["training"], "one way of five is less than three")
        self.assertEqual(got["threat"]["sibling"]["name"], "College of Lore")
        self.assertGreater(got["threat"]["sibling"]["gain"], 5, "three skills of your choice")
        self.assertEqual(got["much"]["size"], "lot")
        self.assertTrue(got["much"]["say"]["warn"])
        self.assertIn("College of Lore gives +", got["much"]["say"]["words"])

    def test_one_of_a_class_of_your_own(self):
        got = ask(LOAD + f"""
        const cls = {{ ...structuredClone(classes.find((c) => c.id === 'sorcerer')), id: 'my-talker', name: 'Talker', custom: true, subclasses: [], features: [] }};
        const x = {{ ...brew('sorcerer', {TILT!r}), class: 'my-talker' }};
        out.x = await w.socialWorth(x, {{ sources, own: cls, grows, rules }});
        console.log(JSON.stringify(out));""")
        self.assertGreater(got["x"]["gain"], 10)
        self.assertIsNone(got["x"]["sibling"])

    def test_words_by_size(self):
        got = ask(LOAD + """
        const x = (gain, more = {}) => ({ gain, before: 40, after: 40 + gain, hero: 'fresh', training: 20, sibling: null, left: [], levels: [{ level: 5, before: 40, after: 40 + gain }], ...more });
        for (const [k, v] of Object.entries({ none: x(0), small: x(2), some: x(20), lot: x(31), beside: x(31, { sibling: { name: 'Lore', gain: 30 } }), worse: x(-12) })) out[k] = [w.sizeOf(v), w.worthWords(v).words, w.worthWords(v).warn];
        console.log(JSON.stringify(out));""")
        self.assertEqual([got[k][0] for k in ("none", "small", "some", "lot", "beside", "worse")], ["none", "small", "some", "lot", "some", "worse"])
        self.assertEqual([k for k in got if got[k][2]], ["lot", "worse"])
        self.assertIn("wins 71 of 100 with it, and 40 without (+31). That is a lot", got["lot"][1])
        self.assertIn("(-12). It makes them worse", got["worse"][1])


def gift(text, name="Silver Tongue"):
    return {"id": name.lower().replace(" ", "-"), "level": 3, "name": name, "mappingStatus": "unmapped", "effects": [], "text": text}


@unittest.skipUnless(NODE, "node is not installed")
class OnTheScreen(balance.Bench):
    bench_ = balance.OnTheScreen.bench
    all_in, done, library, section, homebrew = (getattr(balance.OnTheScreen, k) for k in ("all_in", "done", "library", "section", "homebrew"))

    def opened(self, *subs, **kw):
        self.shelf = self.sandbox.dir / "library"
        return self.bench_({"Rime Almanac": book_of(*subs)}, **kw)

    def said(self, page, name):
        row = page.locator(f"{LIST} [data-balanced]", has_text=name)
        self.until(page, "(n) => [...document.querySelectorAll('.hb-balance [data-balanced]')].some((r) => r.textContent.includes(n) && r.querySelector('.hb-talk'))", arg=name)
        return row.locator(".hb-talk").text_content()

    def test_the_list_says_it_beside_the_number_of_the_fights(self):
        page = self.opened(sub("Hot One", "fighter", plate(14)), sub("Hot Talker", "fighter", plate(14), gift(SKILLS)), sub("Mere Talker", "fighter", gift(TILT)))
        self.library(page)
        self.all_in(page)
        self.assertIn("nothing in it changes a roll", self.said(page, "Hot One"))
        self.assertRegex(self.said(page, "Hot Talker"), r"wins \d+ of 100 with it, and \d+ without \(\+\d+\)")
        self.assertRegex(self.said(page, "Mere Talker"), r"\(\+\d+\)", "one that no fight can show has a score all the same")
        rows = page.evaluate("() => JSON.parse(localStorage.getItem('toonanvil.balanced') || '{\"rows\":[]}').rows")
        self.assertNotIn("talk", str(rows).lower(), "the kept answers of the fights are as they were")
        self.assertEqual(self.homebrew(), [], "nothing is saved")
        self.assertEqual(page.crashed, [])

    def test_who_has_no_rules_of_a_talk_is_told_so(self):
        page = self.page(role="dm", last="kim")
        page.route("**/data/social-dm.json", lambda r: r.fulfill(status=403, body="no"))
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector(".hb-drop")
        got = page.evaluate("""async (f) => { const { talkScore } = await import('/homebrew/talk-score.js'); return talkScore({ id: 'x', name: 'X', kind: 'subclass', class: 'fighter', features: [f] }); }""", gift(SKILLS))
        self.assertIn("only the DM has them", got["words"])

    def test_the_bench_says_the_same(self):
        page = self.opened(sub("Hot Talker", "fighter", plate(14), gift(SKILLS)), real=True)
        got = page.evaluate("""async (rec) => { const { fromBook } = await import('/homebrew/door.js'); const ui = await import('/homebrew/homebrew-ui.js'); const { talkScore } = await import('/homebrew/talk-score.js'); const { stage } = await import('/homebrew/rules.js');
          const brew = stage(fromBook(rec), null); const { talk, analysis } = await ui.analyse(brew, { seeds: 2 }); return [talk, analysis.talk, await talkScore(brew)]; }""", self.books["Rime Almanac"][0])
        self.assertRegex(got[0]["words"], r"\(\+\d+\)")
        self.assertEqual((got[0]["words"], got[0]), (got[1], got[2]))


if __name__ == "__main__":
    unittest.main()
