"""Rules that the table plays and the app only says: the form for one, the ready
ones that others are made from, and what a check and a leap come to (P5 of
docs/ACTION-PLAN-MECHANICS.md).

First in node, on every row of the file. Then one server, the DM's page and a phone.
"""
from __future__ import annotations

import json
import unittest

import serve
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_mechanics_played import Played
from tests.test_tablerules import DESK
from tests.test_v37_fight import setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)
from tests._harness import ROOT

FILE = json.loads((ROOT / "app/data/table-rules.json").read_text(encoding="utf-8"))
MAKES = {r["id"]: r for r in FILE["rules"] if r.get("makes")}
IN_WORDS = {i for i, r in MAKES.items() if r["makes"].get("kind") == "words"}
SIDE = ".mech-side"
DESK = DESK.replace("json: async () => ruled", "json: async () => book")      # the shipped rules, not the little file of that test
FORM = "const F = await import(app + 'modes/dm/rule-form.js');\n"


@unittest.skipUnless(NODE, "needs node")
class EveryReadyOne(unittest.TestCase):
    def test_each_is_a_rule_as_it_stands(self):
        """Opened, named and made, with nothing else typed: it is saved whole, in its own family, and may be secret when it moves no number."""
        got = ask(DESK + FORM + """
          const out = {};
          for (const r of desk.book.rules.filter((x) => x.makes && x.makes.on !== 'item')) {
            const d = F.draftOf({ ...r.makes, like: r.id }); const bare = F.wrongWith(d); d.name ||= 'Mine'; const wrong = F.wrongWith(d);
            const rec = { ...F.recordFrom(d), id: `own-${String(Object.keys(out).length).padStart(6, '0')}` };
            desk = await D.saveOwn(desk, rec, { on: true, secret: d.secret }); const at = desk.rules.get(rec.id); const kept = D.recordOf(desk, rec.id);
            out[r.id] = { bare, wrong, on: at.state.on, secret: Boolean(at.secret), family: kept.family, like: kept.like, says: kept.says, hush: 'hush' in kept, kind: kept.kind };
          }
          say(out);""")
        self.assertGreater(len(got), 40)
        for rid, r in got.items():
            made = MAKES[rid]["makes"]
            with self.subTest(rid):
                self.assertIn(r["bare"], (None, "Give it a name first."))
                self.assertEqual((r["wrong"], r["on"], r["secret"], r["like"], r["hush"]), (None, True, bool(made.get("hush")), rid, False))
                self.assertEqual(r["says"], made.get("says", ""), "nothing of it is cut")
                if rid in IN_WORDS:
                    self.assertEqual((r["kind"], r["family"]), ("words", MAKES[rid]["family"]))

    def test_the_words_are_plain_and_enough_to_play_by(self):
        self.assertGreaterEqual(len(IN_WORDS), 37)
        for rid in IN_WORDS:
            text = MAKES[rid]["makes"]["says"]
            with self.subTest(rid):
                self.assertNotRegex(text, r"[—–;]| - |!")
                self.assertTrue(80 < len(text) <= 600 and text.endswith("."), len(text))

    def test_a_page_of_words_is_kept_and_a_count_is_short(self):
        got = ask(DESK + FORM + """const long = 'word '.repeat(900);
          const make = async (id, record) => { desk = await D.saveOwn(desk, { id, name: 'A', ...record }, { on: true }); return D.recordOf(desk, id).says.length; };
          say([await make('own-aaaa', { kind: 'words', says: long }), await make('own-bbbb', { kind: 'tracker', range: [0, 3], says: long }),
            T.playerView(desk.campaign, desk.book).own.map((r) => r.says.length)])""")
        self.assertEqual(got, [3000, 600, [3000, 600]])

    def test_what_a_check_comes_to(self):
        got = ask(DESK + """const laid = (settings, on = true) => T.joinRules(desk.book, { v: 1, seen: 5, set: { degrees: { on, settings } }, own: [] });
          const of = (rules, total, dc, passed = total >= dc, nat = null, naturals = false) => T.degreeOf(rules, passed, { total, nat }, dc, naturals);
          const r = laid({ price: 2, well: 5 });
          say([[12, 13, 14, 15, 19, 20].map((n) => of(r, n, 15)), of(laid({ price: 0, well: 0 }), 14, 15), of(laid({ price: 0, well: 0 }), 30, 15), of(laid({}, false), 14, 15), of(null, 14, 15),
            // A 1 that fails by itself is no near miss, and a 20 that passed under the DC is no great one.
            of(r, 16, 15, false, 1, true), of(r, 14, 15, false, 1, true), of(r, 12, 15, true, 20, true), of(r, 14, null, false)])""")
        self.assertEqual(got, [[None, "price", "price", None, None, "well"], None, None, None, None, None, None, None, None])

    def test_what_a_title_most_likely_means(self):
        got = ask(DESK + """const B = await import(app + 'core/bookrules.js');
          say(['Flanking', 'Variant: Flanking', 'Optional Rule: Flanking Attacks', 'Encumbrance', 'Sudden Madness', 'New Condition: Frostbound', 'Crafting Magic Bells',
            'General Rules', 'The Toll of the Reed Ferry', '', null].map((t) => B.looksLike(t, desk.rules.list)?.id ?? null))""")
        self.assertEqual(got, ["flanking", "flanking", "flanking", "carrying-by-steps", "madness", None, None, None, None, None, None])

    def test_the_name_of_a_rule_and_the_words_for_the_form(self):
        got = ask(DESK + """const B = await import(app + 'core/bookrules.js');
          const rows = [{ title: 'Tolls', page: 3 }, { title: 'Tolls', page: 3 }, { title: 'TOLLS!', page: 4 }];
          say([B.keysOf('reed', rows), B.wordsFor('**One.** Two is here.  Three goes on and on', 24), B.wordsFor('a'.repeat(50), 24).length, B.wordsFor('a'.repeat(23) + '\\u{1F514}'.repeat(5), 24).length,
            B.booksWithRules({ categories: { a: [{ document: 'reed', name: 'Reed.pdf', written: { rule: 2 } }, { document: 'x', name: 'X', written: { spell: 2 } }], b: [{ document: null, written: { rule: 1 } }] } }), B.booksWithRules(null)])""")
        self.assertEqual(got, [["reed|3|tolls", "reed|3|tolls|2", "reed|4|tolls"], "One. Two is here.", 24, 23, [{"book": "reed", "name": "Reed", "n": 2}], []])

    def test_what_is_said_of_one_switches_nothing(self):
        got = ask(DESK + """const before = JSON.stringify([desk.campaign.tableRules, desk.rules.list.map((r) => r.state)]);
          desk = await D.sayOfBook(desk, 'reed|3|tolls', { did: 'app', rule: 'flanking', book: 'reed', title: 'Tolls' });
          const said = D.saidOfBook(desk, 'reed|3|tolls'); const same = before === JSON.stringify([desk.campaign.tableRules, desk.rules.list.map((r) => r.state)]);
          desk = await D.saveOwn(desk, { id: 'own-aaaa', name: 'Tolls', kind: 'words', says: 'x' }); desk = await D.sayOfBook(desk, 'k', { did: 'own', rule: 'own-aaaa' });
          const made = D.saidOfBook(desk, 'k'); desk = await D.removeOwn(desk, 'own-aaaa'); const gone = D.saidOfBook(desk, 'k');
          desk = await D.sayOfBook(desk, 'reed|3|tolls', null);
          say([said.rule, same, made.did, gone, D.saidOfBook(desk, 'reed|3|tolls'), (await lines()).length, D.saidOfBook(desk, 'toString')])""")
        self.assertEqual(got[:5] + got[6:], ["flanking", True, "own", None, None, None])

    def test_how_far_a_leap_goes(self):
        got = ask("""const R = await import(app + 'core/rules2024.js'); const d = (str, walk = 30) => ({ speeds: { walk }, abilities: { str }, mods: { str: R.abilityMod(str) } });
          console.log(JSON.stringify([R.leapOf(d(15)), R.leapOf(d(3)), R.leapOf(d(1)), R.leapOf(d(15, 0)), R.leapSays(d(15, 0))]))""")
        self.assertEqual(got, [{"far": 15, "high": 5}, {"far": 3, "high": 0}, {"far": 1, "high": 0}, None, None])


class AtTheTable(Played):
    def own(self):
        return (self.disk("campaigns", "c").get("tableRules") or {}).get("own") or []

    def make(self, page, rid, family):
        if not page.locator(".mech-tabs button[aria-selected=true]:text-is('All rules')").count():
            page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, rid, family)
        self.tap(page, f"{SIDE} button:text-is('Make one')")

    def read(self, kim):
        kim.evaluate("async () => { (await import('/modes/sheet/houserules.js')).openHouseRules(); }")
        kim.wait_for_selector(".house")

    def test_one_of_the_ready_ones_is_changed_and_played(self):
        page, kim = self.mech(), self.phone()
        self.make(page, "object-handling", "The table")
        self.assertEqual(page.input_value("[data-keep='form:name']"), "Handling things on a turn")
        self.assertIn("one small thing for nothing", page.input_value("[data-keep='form:says']"))
        self.assertEqual(page.locator(".mech-form [aria-label='It goes from 0 to']").count(), 0)
        page.fill("[data-keep='form:says']", "Two small things for nothing on your turn.")
        self.shows(page, "Players read it on their page", ".mech-dry")
        shoot(page, "words-form")
        self.foot(page, "Make it and turn it on")
        self.came(lambda: [(r["name"], r["like"], r["kind"], r["family"]) for r in self.own()], [("Handling things on a turn", "object-handling", "words", "table")])
        self.read(kim)
        self.shows(kim, "Two small things for nothing on your turn.", ".house")
        # Changed, it is changed for them. Turned off, it goes.
        self.tap(page, f"{SIDE} button:text-is('Change it')")
        page.fill("[data-keep='form:says']", "Three of them.")
        self.foot(page, "Save the change")
        self.shows(kim, "Three of them.", ".house")
        self.foot(page, "Turn it off")
        self.until(kim, "() => !document.querySelector('.house').innerText.includes('Three of them.')")
        self.assertEqual(page.crashed + kim.crashed, [])

    def test_a_rule_of_ones_own_for_one_hero(self):
        page, kim = self.mech(), self.phone()
        page.click(".mech-top button:text-is('Write a rule')")
        self.shows(page, "Give it a name first.", ".mech-dry")
        page.fill("[data-keep='form:name']", "A debt")
        self.shows(page, "Say in a few words what the table does.", ".mech-dry")
        page.fill("[data-keep='form:says']", "The ferryman may ask one thing.")
        self.foot(page, "Make it and turn it on")
        page.wait_for_selector(f"{SIDE} h3:text-is('A debt')")
        page.locator(f"{SIDE} .mech-part:has(h4:text-is('For whom')) label:has-text('Ann')").click()
        self.foot(page, "Change")
        self.read(kim)
        self.shows(kim, "The ferryman may ask one thing. Not for", ".house")

    def test_what_only_the_dm_shall_see_starts_so_and_is_sent_to_nobody(self):
        page, kim = self.mech(), self.phone()
        self.make(page, "foretelling", "Journey and world")
        self.assertTrue(page.is_checked("[data-keep='form:secret:true']"))
        page.fill("[data-keep='form:name']", "The drowned bell")
        self.foot(page, "Make it and turn it on")
        page.wait_for_selector(f"{SIDE} h3:text-is('The drowned bell')")
        for path in ("/api/campaigns", "/api/events"):
            self.assertNotIn(b"drowned bell", self.get(path, token=self.kim).raw)
        self.assertEqual(self.own(), [])
        self.assertEqual(kim.crashed + page.crashed, [])

    def test_a_blessing_is_given_by_one_press(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page, kim = self.mech(), self.phone()
        saves = "async () => (await import('/core/store.js')).getState().derived.saves.wis.mod"
        was = kim.evaluate(saves)
        self.make(page, "supernatural-gifts", "Minds, souls and standing")
        page.fill("[data-keep='form:name']", "The river's favor")
        self.foot(page, "Make it and turn it on")
        self.tap(page, "button[aria-label=\"The river's favor, Kim Ironhand, one more\"]")
        self.until(kim, f"async () => (await ({saves})()) === {was + 1}")

    def test_the_page_on_a_phone(self):
        page = self.mech()
        page.set_viewport_size({"width": 360, "height": 740})
        page.click(".mech-top button:text-is('Write a rule')")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
        shoot(page, "words-form-360")


RULES = [{"title": "Variant: Flanking", "page": 12, "text": "**Two sides.** Friends on two sides of a reed giant have the better of it.", "record": {"sort": "variant"}},
         {"title": "The Toll of the Ferry", "page": 14, "text": "The ferryman asks a bell for each head. " + "He counts them twice. " * 200, "record": {"sort": "new"}},
         {"title": "Mudluck", "page": 15, "text": "Mudluck goes from 0 to 6. It rises when somebody falls in.", "record": {"sort": "score"}}]


class FromYourBooks(Played):
    """A book on the shelf with three rules in it, all invented."""

    def setUp(self):
        super().setUp()
        top = self.sandbox.dir / "library"
        book = top / "extracted" / "Reed Almanac"
        book.mkdir(parents=True)
        (book / "rule.json").write_text(json.dumps(RULES), encoding="utf-8")
        (book / "_report.json").write_text(json.dumps({"written": {"rule": 3}}), encoding="utf-8")
        for name, at in (("EXTRACTED", top / "extracted"), ("MANIFEST", top / "_manifest.json")):
            setattr(serve, name, at)                  # the sandbox puts back what was there first
        serve.MANIFEST.write_text(json.dumps({"processed": {"h1": {"file": "Reed Almanac.pdf", "category": "options", "outputDir": str(book)}}}), encoding="utf-8")

    def own(self):
        return (self.disk("campaigns", "c").get("tableRules") or {}).get("own") or []

    def said(self):
        return {k: (x["did"], x.get("rule")) for k, x in (self.disk("rules-dm", "c") or {}).get("books", {}).items()} if self.sandbox.data.joinpath("rules-dm", "c.json").exists() else {}

    def book(self, title=None):
        page = self.mech()
        page.click(".mech-tabs button:text-is('From your books')")
        page.wait_for_selector(".mech-book .mech-row")
        if title:
            self.tap(page, f".mech-book .mech-row:has(.mech-title:text-is('{title}'))")
        return page

    def test_it_is_the_apps_own_and_nothing_is_switched(self):
        page = self.book()
        self.shows(page, "3 to look at", ".mech-book")
        self.shows(page, "This book brings 3 rules of its own. A book switches nothing on.", ".mech-book")
        shoot(page, "books-list")
        self.book("Variant: Flanking")
        self.shows(page, "Friends on two sides of a reed giant", SIDE)
        self.assertNotIn("**", page.inner_text(SIDE))
        shoot(page, "books-rule")
        self.foot(page, "It is the app's Flanking")
        self.came(self.said, {"Reed Almanac|12|variant flanking": ("app", "flanking")})
        self.assertEqual((self.laid("flanking"), self.own()), ({}, []))
        self.shows(page, "2 to look at", ".mech-book")
        self.foot(page, "Open Flanking")
        self.shows(page, "Your book may say something else", SIDE)
        page.click(f"{SIDE} button:has-text('Read \"Variant: Flanking\" in')")
        self.shows(page, "You said that this is Flanking", SIDE)
        self.foot(page, "Decide again")
        self.came(self.said, {})
        self.assertEqual(page.crashed, [])

    def test_it_is_kept_as_a_rule_of_its_own_and_a_player_reads_no_book_in_it(self):
        page, kim = self.book("The Toll of the Ferry"), self.phone()
        self.shows(page, "No rule of the app has this name.", SIDE)
        self.foot(page, "Keep as its own rule")
        self.assertEqual(page.input_value("[data-keep='form:name']"), "The Toll of the Ferry")
        text = page.input_value("[data-keep='form:says']")
        self.assertTrue(2900 < len(text) <= 3000 and text.endswith("twice."), len(text))
        self.foot(page, "Never mind")                       # back to the book's page, with nothing made
        self.shows(page, "What the book says", SIDE)
        self.foot(page, "Keep as its own rule")
        self.foot(page, "Make it, leave it off")
        self.came(lambda: [(r["name"], r["source"]) for r in self.own()], [("The Toll of the Ferry", {"from": "book"})])
        rid = self.own()[0]["id"]
        self.came(self.said, {"Reed Almanac|14|the toll of the ferry": ("own", rid)})
        self.assertIs(self.laid(rid)["on"], False)
        for path in ("/api/campaigns", "/api/rules-dm", "/api/events"):
            self.assertNotIn(b"Reed Almanac", self.get(path, token=self.kim).raw, path)
        # A second time there is nothing to make: the first is opened.
        self.book("The Toll of the Ferry")
        self.assertEqual(page.locator(f"{SIDE} button:text-is('Keep as its own rule')").count(), 0)
        self.foot(page, "Open The Toll of the Ferry")
        self.assertEqual(page.locator(f"{SIDE} h3").inner_text(), "The Toll of the Ferry")
        self.assertEqual(page.crashed + kim.crashed, [])

    def test_a_score_can_be_a_count_and_one_is_no_rule(self):
        page = self.book("Mudluck")
        self.foot(page, "Make it a count")
        self.assertEqual(page.input_value("[aria-label='It goes from 0 to']"), "10")
        self.foot(page, "Make it and turn it on")
        self.came(lambda: [r["kind"] for r in self.own()], ["tracker"])
        self.book("Variant: Flanking")
        self.foot(page, "Not a rule")
        self.came(lambda: sorted(did for did, _ in self.said().values()), ["not", "own"])
        page.reload()
        self.book()
        self.shows(page, "1 to look at", ".mech-book")

    def test_what_was_opened_while_a_rule_is_made_stays_open(self):
        page = self.book("Mudluck")
        self.foot(page, "Make it a count")
        # The answers come, and are held back until the test lets them go.
        page.evaluate("""() => { const own = window.fetch; const held = new Promise((r) => { window.letGo = r; });
          window.fetch = async (...a) => { const answer = await own(...a); await held; return answer; }; }""")
        self.foot(page, "Make it and turn it on")
        self.came(lambda: [r["kind"] for r in self.own()], ["tracker"])
        self.book("Variant: Flanking")
        page.evaluate("() => window.letGo()")
        self.came(lambda: [did for did, _ in self.said().values()], ["own"])
        page.wait_for_selector(".mech-foot button:text-is('Not a rule'):enabled")
        self.foot(page, "Not a rule")
        self.came(lambda: sorted(did for did, _ in self.said().values()), ["not", "own"])
        # Nothing of the form is left over: the count that was made is there, and no second one half done.
        self.assertEqual((len(self.own()), page.crashed), (1, []))

    def test_a_player_reads_nothing_of_a_book(self):
        self.assertIn(self.get("/library/extracted/Reed%20Almanac/rule.json", token=self.kim).status, (401, 403))

    def test_a_book_that_could_not_be_read_is_read_at_the_next_press(self):
        page, away = self.mech(), [1]
        page.route("**/library/extracted/**", lambda r: r.fulfill(status=500, json={"error": "The disk is busy."}) if away else r.fallback())
        page.click(".mech-tabs button:text-is('From your books')")
        self.shows(page, "The disk is busy.", ".mech-book")
        away.clear()
        page.click(".mech-book button:text-is('Try again')")
        page.wait_for_selector(".mech-book .mech-row")
        self.assertEqual(page.locator(".mech-book .mech-row").count(), 3)

    def test_a_rule_that_was_taken_away_is_to_be_looked_at_again(self):
        gone = {"did": "own", "rule": "own-gonegone", "book": "Reed Almanac", "title": "Mudluck", "page": 15}
        self.sandbox.write_record("rules-dm", "c", {"id": "c", "books": {"Reed Almanac|15|mudluck": gone, "Reed Almanac|99|moved": {**gone, "did": "not"}}})
        self.shows(self.book(), "3 to look at", ".mech-book")

    def test_a_book_that_was_read_again_shows_its_new_words(self):
        page = self.book("Mudluck")
        (serve.EXTRACTED / "Reed Almanac" / "rule.json").write_text(json.dumps([*RULES[:2], {**RULES[2], "text": "Mudluck goes from 0 to 9."}]), encoding="utf-8")
        page.evaluate("() => { location.hash = '#dm-deck'; }")
        page.wait_for_selector("main [data-rendered='dm-deck']")
        page.evaluate("() => { location.hash = '#dm-mechanics'; }")
        self.shows(page, "Mudluck goes from 0 to 9.", SIDE)

    def test_on_a_phone(self):
        self.mech().set_viewport_size({"width": 360, "height": 740})
        page = self.book("The Toll of the Ferry")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
        shoot(page, "books-rule-360")


if __name__ == "__main__":
    unittest.main()
