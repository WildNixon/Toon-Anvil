"""One press for a whole book: app/homebrew/addall.js, and its button in the library.

What one review keeps, this keeps, for each thing in the book. Nothing that is here
is written over, and what needs a person is named with the reason. Every name and
feature here is our own.
"""
from __future__ import annotations

import json
import re
import time
import unittest

from tests import trap_book
from tests._harness import LiveServer, serve
from tests.test_balance import OnTheScreen as Balance, book_of, plain, plate, sub
from tests.test_items import NODE, ask
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

FEAT = {"title": "Lamp Bearer", "page": 7, "chars": 60, "text": "You carry the light. You gain a +1 bonus to initiative rolls."}
KNOWN = {"title": "Alert", "page": 8, "chars": 20, "text": "You are never asleep."}
SPELL = {"title": "Ember Path", "page": 9, "chars": 200, "text": "Ember Path\n1st-level evocation\nCasting Time: 1 action\nRange: 60 feet\nComponents: V, S\nDuration: Instantaneous\n"
         "A line of embers runs to one creature you can see. It must make a Dexterity saving throw. It takes 2d8 fire damage on a failed save, or half as much on a successful one."}


@unittest.skipUnless(NODE, "needs node")
class TheRun(unittest.TestCase):
    def run_of(self, js):
        return ask("const { addAll, saysOf } = await import(app + 'homebrew/addall.js');" + js)

    def test_each_is_kept_and_what_could_not_be_is_named(self):
        got = self.run_of("""
const seen = [];
const say = (did) => (x) => { seen.push(x.name); if (did instanceof Error) throw did; return did; };
const out = await addAll({ subclass: [{ name: 'A' }, { name: 'B' }], class: [{ name: 'C' }], spell: [{ name: 'D' }], feat: [{ name: 'E' }] },
  { class: say('new'), subclass: say('balanced'), spell: say(new Error('Not found in its words: range.')), feat: say('rules') });
console.log(JSON.stringify([seen, out, saysOf(out)]));""")
        self.assertEqual(got[0], ["C", "E", "A", "B", "D"], "a class before its subclasses")
        self.assertEqual(got[1], {"kept": {"class": 1, "subclass": 2}, "balanced": 2, "here": 0, "rules": 1, "read": 0, "lost": False, "untried": 0,
                                  "left": [{"name": "D", "kind": "spell", "why": "Not found in its words: range."}],
                                  "there": ["class|C", "subclass|A", "subclass|B"]})
        self.assertEqual(got[2], "Added: 1 class and 2 subclasses. 2 subclasses have the balanced numbers. "
                                 "1 has the name of something in the rules, and the app keeps its own. 1 needs you.")

    def test_a_server_that_is_gone_ends_it_there(self):
        got = self.run_of("""
let n = 0; const keep = async () => { n += 1; if (n === 2) throw Object.assign(new Error('gone'), { lost: true }); return 'new'; };
const out = await addAll({ feat: [{}, {}, {}] }, { feat: keep }); console.log(JSON.stringify([n, out.untried, out.left.length, saysOf(out)]));""")
        self.assertEqual(got, [2, 2, 0, "Added: 1 feat. Then the server stopped answering, and 2 were not tried. Press it again: nothing is taken twice."])


    def test_one_that_was_kept_can_still_need_somebody(self):
        got = self.run_of("""
const out = await addAll({ spell: [{ title: 'A' }, { title: 'B' }] }, { spell: async (x) => ({ did: 'new', read: x.title === 'A', look: x.title === 'B' ? 'Say how it works.' : '' }) });
console.log(JSON.stringify([out.kept, out.read, out.left, saysOf(out)]));""")
        self.assertEqual(got, [{"spell": 2}, 1, [{"name": "B", "kind": "spell", "why": "Say how it works."}],
                               'Added: 2 spells. The app read the numbers of 1 spell out of its words. Look it over in World, "Spells", where it is marked. 1 needs you.'])


@unittest.skipUnless(NODE, "needs node")
class ASpellOnItsWay(unittest.TestCase):
    """app/homebrew/spell-in.js, with the spells of the book that has every trap."""

    def test_the_names_of_classes(self):
        got = ask("""const { plainClasses } = await import(app + 'homebrew/spell-in.js');
const known = ['Wizard', 'Druid', 'Sorcerer', 'Boss'];
console.log(JSON.stringify([['Wizards', 'druids', 'Wizard'], ['the Sorcerers', 'Copper Circle'], ['Boss'], ['Glass'], [' '], undefined].map((c) => plainClasses(c, known))));""")
        self.assertEqual([(x["classes"], x["odd"]) for x in got], [(["Wizard", "Druid"], []), (["Sorcerer"], ["Copper Circle"]), (["Boss"], []), ([], ["Glass"]), ([], []), ([], [])])

    def test_its_numbers_are_read_and_marked(self):
        got = ask("""const { spellForLibrary } = await import(app + 'homebrew/spell-in.js');
const rows = %s;
console.log(JSON.stringify(rows.map((b) => spellForLibrary({ ...b.record, source: { document: 'K', page: b.page } }, b.missing, ['Wizard']))));""" % json.dumps(trap_book.SPELLS))
        self.assertEqual([x["works"] for x in got], ["numbers", "numbers", "numbers", "words", "unsure"])
        rolls = ask("""const { spellForLibrary } = await import(app + 'homebrew/spell-in.js');
console.log(JSON.stringify(['It makes a Dexterity save or sulks.', 'A Dexterity saving\\nthrow decides if it sulks.', 'Make an attack roll with your spoon.', 'You save a seat.'].map((text) => spellForLibrary({ name: 'X', level: 1, text }, [], ['Wizard']).works)));""")
        self.assertEqual(rolls[3], "words")
        self.assertNotIn("words", rolls[:3], "a roll in its words is read, or it is named")
        first = got[0]["record"]
        self.assertEqual((first["how"]["save"], first["how"]["damage"], first["source"], first["classes"]), ("dex", [{"dice": "3d6", "type": "fire"}], "K, page 11", ["Wizard"]))
        self.assertIn("how", first["look"])
        for plain in got[3:]:
            self.assertNotIn("how", plain["record"])
            self.assertNotIn("look", plain["record"])

    def test_the_free_spells_come_out_with_their_own_numbers(self):
        """The app knows the dice of these. What the reading makes of their words has to agree, or nearly always."""
        right, of = ask("""const { spellForLibrary } = await import(app + 'homebrew/spell-in.js');
const load = async (f) => JSON.parse(await readFile(fileURLToPath(app + f), 'utf8'));
const { mechanics } = await load('data/spell-mechanics.json'); const spells = await load('data/compendium/spells.json'); let right = 0; let of = 0;
for (const s of spells.spells || spells) { const m = mechanics[s.id]; const { record, works } = spellForLibrary({ ...s }, [], ['Wizard']);
  if (!m?.executable || works !== 'numbers') continue;
  of += 1; if ((m.damage || '') === (record.how.damage?.[0]?.dice || '') && (m.save?.ability || '') === (record.how.save || '')) right += 1; }
console.log(JSON.stringify([right, of]));""")
        self.assertGreater(of, 140)
        self.assertGreater(right / of, 0.94)


class TheServersPart(LiveServer):
    """/api/shelf/adding, and tools/adding.py behind it."""

    def setUp(self):
        super().setUp()
        self.sandbox._rebind(serve, "EXTRACTED", self.sandbox.dir / "library" / "extracted")
        self.book = serve.EXTRACTED / "Kettle"
        self.book.mkdir(parents=True)
        for kept in (serve.adding._now, serve.adding._began):
            kept.clear()
            self.addCleanup(kept.clear)

    def adding(self, **body):
        return self.post("/api/shelf/adding", body)

    def copies(self):
        root = self.sandbox.data / "copies"
        return sorted(p.name for p in root.iterdir() if p.name.startswith("before ")) if root.exists() else []

    def test_a_copy_is_made_first_and_named_for_the_day_and_the_book(self):
        self.sandbox.write_record("homebrew", "mine", {"id": "mine", "v": 1})
        self.sandbox.write_record("custom-spells", "glow", {"id": "glow"})
        self.sandbox.write_record("characters", "bo", {"id": "bo"})
        got = self.adding(act="begin", document="Kettle").body
        self.assertRegex(got["copy"], r"^data/copies/before \d{4}-\d\d-\d\d \d{6} Kettle$")
        self.assertEqual(got["copied"], 2)
        place = self.sandbox.dir / got["copy"]
        self.assertEqual(json.loads((place / "homebrew" / "mine.json").read_text()), {"id": "mine", "v": 1})
        self.assertEqual(sorted(p.name for p in place.iterdir()), ["custom-spells", "homebrew"])
        # The daily copies and their tidying do not take it for one of theirs.
        self.assertEqual(serve.copy_files(self.sandbox.data), [])
        serve.tidy_copies(self.sandbox.data)
        self.assertEqual(len(self.copies()), 1)

    def test_the_newest_copies_stay_and_nothing_else_is_touched(self):
        root = self.sandbox.data / "copies"
        for name in [f"before 2020-01-{d:02} 101010 Old" for d in range(1, 15)] + ["before my holiday", "2020-01-01", "damaged"]:
            (root / name).mkdir(parents=True)
        self.adding(act="begin", document="Kettle")
        left = self.copies()
        self.assertEqual(len([n for n in left if n.startswith("before 2")]), serve.adding.KEPT)
        self.assertIn("before my holiday", left)
        self.assertNotIn("before 2020-01-01 101010 Old", left)
        self.assertTrue((root / "2020-01-01").exists() and (root / "damaged").exists())

    def test_a_second_one_waits_and_is_told_why(self):
        one = self.adding(act="begin", document="Kettle").body
        two = self.adding(act="begin", document="Kettle")
        self.assertEqual(two.status, 409)
        self.assertIn('"Kettle" is being added now, in another tab', two.body["error"])
        self.assertEqual(len(self.copies()), 1, "one that is refused makes no copy")
        self.adding(act="end", document="Kettle", key="not-mine")
        self.assertEqual(self.adding(act="begin", document="Kettle").status, 409, "only who has the turn gives it back")
        self.adding(act="end", document="Kettle", key=one["key"])
        self.assertEqual(self.adding(act="begin", document="Kettle").status, 200)

    def test_a_tab_that_died_does_not_hold_it_for_ever(self):
        one = self.adding(act="begin", document="Kettle").body
        self.assertIs(self.adding(act="going", key=one["key"]).body["ok"], True)
        serve.adding._now["seen"] = time.monotonic() - serve.adding.GONE - 1
        two = self.adding(act="begin", document="Kettle")
        self.assertEqual(two.status, 200)
        self.assertIs(self.adding(act="going", key=one["key"]).body["ok"], False)

    def test_no_copy_no_start(self):
        (self.sandbox.data / "copies").write_text("a file stands where the folder should be")
        got = self.adding(act="begin", document="Kettle")
        self.assertEqual(got.status, 500)
        self.assertIn("nothing was added", got.body["error"])
        (self.sandbox.data / "copies").unlink()
        self.assertEqual(self.adding(act="begin", document="Kettle").status, 200, "the turn was given back")

    def test_the_report_stays_with_the_book(self):
        key = self.adding(act="begin", document="Kettle").body["key"]
        self.adding(act="end", document="Kettle", key=key, report={"say": "Added: 1 feat.", "left": [{"name": "A", "kind": "spell", "why": "w" * 999, "x": 1}, 7], "copy": "data/copies/x", "kept": ["feat|A", 7], "more": 1})
        (self.book / "_report.json").write_text("{}")                    # a report that says nothing does not stop the list
        kept = serve.adding.last(self.book)
        self.assertEqual((kept["say"], kept["copy"], kept["unmeasured"]), ("Added: 1 feat.", "data/copies/x", False))
        self.assertEqual(kept["left"], [{"name": "A", "kind": "spell", "why": "w" * 400}])
        self.assertEqual(kept["kept"], ["feat|A", ""])
        self.assertNotIn("more", kept)
        [row] = [d for d in self.get("/api/library").body["documents"] if d["document"] == "Kettle"]
        self.assertEqual(row["added"]["say"], "Added: 1 feat.")
        self.assertEqual(row["contents"], {}, "it is no part of what the book holds")
        # Nothing to say: what was there stays.
        self.adding(act="end", document="Kettle", key="", report=None)
        self.assertEqual(serve.adding.last(self.book)["say"], "Added: 1 feat.")

    def test_an_older_tab_does_not_write_over_a_newer_report(self):
        old = self.adding(act="begin", document="Kettle").body["key"]
        serve.adding._now["seen"] = time.monotonic() - serve.adding.GONE - 1
        new = self.adding(act="begin", document="Kettle").body["key"]
        self.assertIs(self.adding(act="end", document="Kettle", key=new, report={"say": "The new one."}).body["kept"], True)
        self.assertIs(self.adding(act="end", document="Kettle", key=old, report={"say": "The old one."}).body["kept"], False)
        self.assertEqual(serve.adding.last(self.book)["say"], "The new one.")

    def test_a_page_goes_on_from_the_turn_it_could_not_give_back(self):
        one = self.adding(act="begin", document="Kettle").body["key"]
        self.assertEqual(self.adding(act="begin", document="Kettle", key="guess").status, 409)
        self.assertEqual(self.adding(act="begin", document="Kettle", key=one).status, 200)

    def test_a_copy_that_took_too_long_is_no_start(self):
        whole = serve.adding.copy_of

        def slow(*a):
            serve.adding._now["key"] = "another"
            return whole(*a)
        self.sandbox._rebind(serve.adding, "copy_of", slow)
        self.assertEqual(self.adding(act="begin", document="Kettle").status, 409)

    def test_the_copy_just_made_stays_when_the_clock_was_wrong(self):
        root = self.sandbox.data / "copies"
        for d in range(1, 15):
            (root / f"before 2099-01-{d:02} 101010 Old").mkdir(parents=True)
        (root / ".new-cut-off").mkdir()
        got = self.adding(act="begin", document="Kettle").body
        self.assertTrue((self.sandbox.dir / got["copy"]).is_dir())
        self.assertEqual(len(self.copies()), serve.adding.KEPT)
        self.assertFalse((root / ".new-cut-off").exists(), "half a copy of a run that was cut off")

    def test_what_is_refused(self):
        for body, status in (({"act": "begin", "document": "Nobody"}, 404), ({"act": "begin", "document": "../Kettle"}, 400), ({"act": "begin"}, 400), ({"act": "dance", "document": "Kettle"}, 400), ([1], 400)):
            with self.subTest(body):
                self.assertEqual(self.post("/api/shelf/adding", body).status, status)
        self.assertEqual(self.copies(), [])
        dm = self.open_table()
        bo = self.join(dm["code"], "Bo")
        self.assertEqual(self.adding(act="begin", document="Kettle").status, 401)
        self.assertEqual(self.post("/api/shelf/adding", {"act": "begin", "document": "Kettle"}, token=bo["token"]).status, 403)
        self.assertEqual(self.post("/api/shelf/adding", {"act": "begin", "document": "Kettle"}, token=dm["token"]).status, 200)


class OnTheScreen(Balance):
    """The bench of the balance tests, with a book that holds more than subclasses. Its own tests are not run twice."""

    def setUp(self):
        super().setUp()
        self.sandbox._rebind(serve, "EXTRACTED", self.sandbox.dir / "library" / "extracted")
        for name in ("Rime Almanac", trap_book.NAME):
            (serve.EXTRACTED / name).mkdir(parents=True)
        for kept in (serve.adding._now, serve.adding._began):
            kept.clear()
            self.addCleanup(kept.clear)

    def trapped(self, **other):
        page = self.bench(books={trap_book.NAME: []})
        self.book(page, {**trap_book.OTHER, **other})
        self.library(page)
        return page

    TRAPS = f"button[data-add-all='{trap_book.NAME}']"

    def spells(self):
        return sorted(p.stem for p in (self.sandbox.data / "custom-spells").glob("*.json"))

    def test_the_book_with_every_trap(self):
        page = self.trapped()
        page.click(f".hb-library span:text-is('{trap_book.NAME}')")
        self.shows(page, "2 spells are for no class that is here", ".hb-library")
        page.click(self.TRAPS)
        self.shows(page, "2 spells of this book are for no class that is here", ".action-sheet")
        self.assertEqual((self.spells(), self.homebrew()), ([], []), "nothing is taken before the answer")
        page.click(".action-sheet button:has-text('Leave them for me')")
        self.shows(page, "3 spells", ".hb-added")
        self.assertEqual(self.spells(), ["lid-rattle", "spout-riddle", "steam-lash"])
        steam, lid = self.disk("custom-spells", "steam-lash"), self.disk("custom-spells", "lid-rattle")
        self.assertEqual((steam["classes"], lid["classes"]), (["Wizard", "Druid"], ["Sorcerer"]))
        self.assertEqual(steam["how"]["damage"], [{"dice": "3d6", "type": "fire"}])
        self.assertIn("how", steam["look"])
        self.assertNotIn("how", self.disk("custom-spells", "spout-riddle"))
        self.shows(page, "The app read the numbers of 2 spells out of their words", ".hb-added")
        page.click("summary:has-text('What needs you')")
        said = page.locator("[data-keep^='added:']").inner_text()
        for words in ("Kettle Song (spell): The book says it is for Copper Circle, and no class or subclass here has that name. It was not added.", "Warm Hands (spell): The book does not say which class",
                      "Lid Rattle (spell): The book says it is for Copper Circle, and no class or subclass here has that name. It was added for Sorcerer.", "Spout Riddle (spell): It was added, but its words ask for a roll"):
            self.assertIn(words, said)
        copy = re.search(r"data/copies/before \S+ \d+ Kettle Almanac", page.locator(".hb-library").inner_text())
        self.assertTrue(copy and (self.sandbox.dir / copy[0]).is_dir(), "the page says where the copy is, and it is there")
        self.assertIn("steeped-at-5th", self.homebrew())
        self.assertEqual(serve.adding.last(serve.EXTRACTED / trap_book.NAME)["say"][:6], "Added:")
        self.assertIsNone(serve.adding.running())
        # Pressed again, and for everybody now: the two that were left are taken, and none of the others.
        page.click(self.TRAPS)
        page.click(".action-sheet button:has-text('For everybody')")
        self.shows(page, "Added: 2 spells.", ".hb-added")
        self.assertEqual(self.disk("custom-spells", "kettle-song")["classes"], [])
        self.until(page, "() => !document.querySelector('[data-nobodys]')")
        # The third time there is nothing to ask.
        page.click(self.TRAPS)
        self.shows(page, "Nothing new was added.", ".hb-added")
        self.assertEqual(page.crashed, [])

    def test_a_spell_nobody_was_asked_about_is_not_everybodys(self):
        """Its class is in the book, and cannot be added. The answer was for the others."""
        broken = [{"title": "Kettler", "page": 20, "chars": 20, "text": "Kettler\nThey boil."}]
        page = self.trapped(**{"class": broken, "spell": [*trap_book.SPELLS, trap_book.spell("Kettle Oath", ["Kettlers"], trap_book.BURN, 16)]})
        page.click(self.TRAPS)
        self.shows(page, "2 spells of this book", ".action-sheet")
        page.click(".action-sheet button:has-text('For everybody')")
        self.shows(page, "5 spells", ".hb-added")
        self.assertNotIn("kettle-oath", self.spells())
        page.click("summary:has-text('What needs you')")
        self.shows(page, "Kettle Oath (spell): The book says it is for Kettlers", ".hb-library")

    def test_the_line_over_the_spells_and_its_button_ask_as_well(self):
        page = self.trapped()
        page.click(f".hb-library span:text-is('{trap_book.NAME}')")
        page.click("[data-keep-spells]")
        page.click(".action-sheet button:has-text('Leave them for me')")
        self.shows(page, "3 spells kept.", ".hb-library")
        self.shows(page, "they were left out: Copper Circle (Lid Rattle)", ".hb-library")
        self.assertEqual(self.disk("custom-spells", "lid-rattle")["classes"], ["Sorcerer"])
        self.assertEqual(self.spells(), ["lid-rattle", "spout-riddle", "steam-lash"])
        page.click("[data-keep-spells]")
        page.click(".action-sheet button:has-text('For everybody')")
        self.shows(page, "2 spells kept.", ".hb-library")
        self.until(page, "() => !document.querySelector('[data-nobodys]')")
        self.assertEqual(page.crashed, [])

    def test_a_page_that_lost_its_turn_stops(self):
        page = self.trapped()
        page.click(self.TRAPS)
        page.wait_for_selector(".action-sheet")
        # The page is put away the moment its turn begins.
        page.evaluate("() => { const add = window.addEventListener.bind(window); window.addEventListener = (k, f, o) => { add(k, f, o); if (k === 'pagehide') f(); }; }")
        page.click(".action-sheet button:has-text('Leave them for me')")
        self.shows(page, "It stopped halfway, because this page was away for too long.", ".hb-added")
        self.assertEqual(self.spells(), [])

    def test_called_off_nothing_is_taken(self):
        page = self.trapped()
        page.click(self.TRAPS)
        page.click(".action-sheet button:has-text('Cancel')")
        self.until(page, "() => !document.querySelector('.hb-added') && !document.querySelector('[data-add-all]').disabled")
        self.assertEqual((self.spells(), self.homebrew(), (self.sandbox.data / "copies").exists()), ([], [], False))

    def test_a_second_tab_is_told_why_it_waits(self):
        page = self.bench(books={"Rime Almanac": []})
        self.book(page, {"feat": [FEAT]})
        self.library(page)
        serve.adding._now.update(key="other", document="Kettle Almanac", seen=time.monotonic())
        page.click(self.ADD)
        self.shows(page, '"Kettle Almanac" is being added now, in another tab', ".hb-added")
        self.assertEqual(self.homebrew(), [])
        serve.adding._now.clear()
        page.click(self.ADD)
        self.shows(page, "Added: 1 feat.", ".hb-added")

    def test_what_came_of_it_is_there_on_the_next_visit(self):
        page = self.bench(books={"Rime Almanac": []})
        self.kept = {"at": 1767225600000, "say": "Added: 1 feat. 1 needs you.", "left": [{"name": "Odd One", "kind": "spell", "why": "No class."}], "copy": "data/copies/before x"}
        self.book(page, {"feat": [FEAT]})
        self.library(page)
        self.shows(page, '"Add all" on ', ".hb-added")
        self.shows(page, "Added: 1 feat. 1 needs you.", ".hb-added")
        self.shows(page, "data/copies/before x", ".hb-library")
        page.click("summary:has-text('What needs you (1)')")
        self.shows(page, "Odd One (spell): No class.", ".hb-library")

    kept = None

    def book(self, page, other):
        books = self.books

        def listing(r):
            r.fulfill(json={"inboxDir": "inbox", "accepts": [".pdf"], "inbox": [], "corpus": [], "justSplit": [], "news": "x", "reading": [], "documents": [
                {"document": d, "added": self.kept, "contents": {"subclasses": len(s)},
                 "other": {k: [{**{f: x[f] for f in ("title", "page", "chars")}, **({"classes": x["record"]["classes"]} if "record" in x else {})} for x in v] for k, v in other.items()},
                 "subclasses": [{"name": x["name"], "class": x["class"], "features": len(x["features"]), "pages": x["pages"], "nameSource": "text"} for x in s]} for d, s in books.items()]})
        page.route("**/api/library*", listing)
        for kind, rows in other.items():
            page.route(f"**/library/extracted/*/{kind}.json", (lambda rows: lambda r: r.fulfill(json=rows))(rows))

    ADD = "button[data-add-all='Rime Almanac']"

    def test_a_whole_book_in_one_press_and_nothing_twice(self):
        page = self.bench(books={"Rime Almanac": book_of(sub("Hot One", "fighter", plate(14)), sub("Silent One", "monk", plain(1)), sub("Cog One", "tinker", plate(14)))})
        self.book(page, {"feat": [FEAT, KNOWN], "spell": [SPELL]})
        self.library(page)
        page.click(self.ADD)
        page.click(".action-sheet button:has-text('For everybody')")          # its spell says no class
        self.shows(page, "Added: 1 feat, 2 subclasses and 1 spell.", ".hb-added")
        self.shows(page, "1 has the name of something in the rules", ".hb-added")
        self.assertEqual(self.homebrew(), ["hot-one", "lamp-bearer", "silent-one"])
        self.assertEqual([p.stem for p in (self.sandbox.data / "custom-spells").glob("*.json")], ["ember-path"])
        # The rule its words give is ticked, as in the review. The one for a class nobody has is named.
        [rule] = self.disk("homebrew", "hot-one")["features"][0]["effects"]
        self.assertEqual(rule["base"], 14)
        page.click("summary:has-text('What needs you (1)')")
        self.shows(page, "Cog One (subclass): Choose the class of Cog One first", ".hb-library")
        # Again: all of it is here.
        page.click(self.ADD)
        self.shows(page, "Nothing new was added. 4 were here already", ".hb-added")
        self.assertEqual(page.crashed, [])

    def test_one_that_was_balanced_comes_with_its_new_numbers(self):
        page = self.bench(books={"Rime Almanac": book_of(sub("Hot One", "fighter", plate(14)), sub("Level One", "fighter", plate(12)))})
        self.library(page)
        self.all_in(page)
        page.click(self.ADD)
        self.shows(page, "Added: 2 subclasses. 1 subclass has the balanced numbers.", ".hb-added")
        [rule] = self.disk("homebrew", "hot-one")["features"][0]["effects"]
        self.assertEqual((rule["base"], rule["ownNumbers"]), (12, {"base": 14}))

    def test_a_button_that_was_read_wrong_is_left_off(self):
        spray = {"id": "spray", "level": 3, "name": "Salt Spray", "effects": [], "mappingStatus": "unmapped",
                 "text": "As a bonus action, each creature within 10 feet of you must make a Dexterity saving throw (DC 8 + your proficiency bonus + your Wisdom modifier) "
                         "or be blinded until the end of its next turn."}
        self.keep("homebrew", {"id": "salt-one", "kind": "subclass", "name": "Salt One", "class": "monk", "ruleset": "2024", "features": [spray]})
        page = self.bench(books={})
        self.shows(page, "1/1 features live", ".hb-row")
        page.click("button[aria-label='Edit Salt One']")
        page.click(".hb-feature > summary")
        self.shows(page, "A button on the sheet, read from its words", ".hb-feature")
        self.shows(page, "DEX save", ".hb-made")
        page.uncheck(".hb-made input")
        self.press(page, "Save changes", ".hb-review")
        self.came(lambda: self.disk("homebrew", "salt-one")["features"][0].get("cards"), False)
        self.shows(page, "0/1 features live", ".hb-row")
        self.assertEqual(page.crashed, [])


for name in dir(Balance):
    if name.startswith("test_") and name not in OnTheScreen.__dict__:
        setattr(OnTheScreen, name, None)
del Balance


if __name__ == "__main__":
    unittest.main()
