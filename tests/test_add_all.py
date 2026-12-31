"""One press for a whole book: app/homebrew/addall.js, and its button in the library.

What one review keeps, this keeps, for each thing in the book. Nothing that is here
is written over, and what needs a person is named with the reason. Every name and
feature here is our own.
"""
from __future__ import annotations

import unittest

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
        self.assertEqual(got[1], {"kept": {"class": 1, "subclass": 2}, "balanced": 2, "here": 0, "rules": 1, "lost": False, "untried": 0,
                                  "left": [{"name": "D", "kind": "spell", "why": "Not found in its words: range."}]})
        self.assertEqual(got[2], "Added: 1 class and 2 subclasses. 2 subclasses have the balanced numbers. "
                                 "1 has the name of something in the rules, and the app keeps its own. 1 needs you.")

    def test_a_server_that_is_gone_ends_it_there(self):
        got = self.run_of("""
let n = 0; const keep = async () => { n += 1; if (n === 2) throw Object.assign(new Error('gone'), { lost: true }); return 'new'; };
const out = await addAll({ feat: [{}, {}, {}] }, { feat: keep }); console.log(JSON.stringify([n, out.untried, out.left.length, saysOf(out)]));""")
        self.assertEqual(got, [2, 2, 0, "Added: 1 feat. Then the server stopped answering, and 2 were not tried. Press it again: nothing is taken twice."])


class OnTheScreen(Balance):
    """The bench of the balance tests, with a book that holds more than subclasses. Its own tests are not run twice."""

    def book(self, page, other):
        books = self.books

        def listing(r):
            r.fulfill(json={"inboxDir": "inbox", "accepts": [".pdf"], "inbox": [], "corpus": [], "justSplit": [], "news": "x", "reading": [], "documents": [
                {"document": d, "contents": {"subclasses": len(s)}, "other": {k: [{f: x[f] for f in ("title", "page", "chars")} for x in v] for k, v in other.items()},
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
