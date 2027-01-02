"""How a book stands: app/homebrew/stands.js, and its page in the library (book-page.js).

The book is the one with every trap (tests/trap_book.py). All names are our own.
"""
from __future__ import annotations

import json
import unittest

from tests import trap_book
from tests._harness import serve
from tests.test_add_all import FEAT, OnTheScreen as AddAll
from tests.test_balance import plate, sub, book_of
from tests.test_items import NODE, ask
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

RIVER = "While you stand beside a river, each friendly creature within ten paces hears the water whisper your warnings before danger arrives there."
STONE = "Your shoulders harden like granite. Whenever somebody strikes you with a hammer, the handle splinters and the striker stumbles backwards."


@unittest.skipUnless(NODE, "needs node")
class TheCount(unittest.TestCase):
    def js(self, body):
        return ask("const S = await import(app + 'homebrew/stands.js');" + body)

    def lacks(self, row, *saved, kind="subclass"):
        return self.js(f"const row = {json.dumps(row)}; console.log(JSON.stringify({json.dumps(list(saved))}.map((s) => S.notInIt('{kind}', row, s))));")

    def test_whole_and_partly(self):
        book = {"name": "River One", "features": [{"name": "Whisper", "level": 3, "text": RIVER}, {"name": "Granite", "level": 6, "text": STONE}]}
        whole = {"name": "River One", "features": [{"name": "WHISPER", "level": 3, "text": f"<p>{RIVER}</p>"}, {"name": "Granite", "level": 6, "text": STONE}]}
        renamed = {**whole, "features": [whole["features"][0], {"name": "Stone Skin", "level": 6, "text": STONE}]}
        more = {**whole, "features": [*whole["features"], {"name": "Mine", "level": 9, "text": "Added by hand."}]}
        lost = {**whole, "features": whole["features"][:1]}
        moved = {**whole, "features": [whole["features"][0], {"name": "Granite", "level": 10, "text": STONE}]}
        cut = {**whole, "features": [whole["features"][0], {"name": "Granite", "level": 6, "text": STONE[:36]}]}
        got = self.lacks(book, whole, renamed, more, lost, moved, cut)
        self.assertEqual(got[:3], [[], [], []], "a mark, another name and one more are no fault")
        self.assertEqual(got[3], ["A part of the book is not in it: Granite."])
        self.assertEqual(got[4], ["Granite is at level 10, and the book has it at 6."])
        self.assertEqual(len(got[5]), 1)
        self.assertIn("Some of its words are not in it, such as", got[5][0])

    def test_a_creature_is_its_numbers_and_its_parts(self):
        rec = {"name": "Mud Ant", "ac": 12, "hp": 4, "crText": "1/8", "traits": [{"name": "Digger", "text": "It digs."}], "actions": [{"name": "Bite", "text": "Hit: 2 damage."}, {"name": "Spit", "text": "Hit: 1 damage."}]}
        row = {"title": "Mud Ant", "text": "Mud Ant\nArmor Class 12\nHit Points 4\nSaving Throws Perception Challenge Languages Senses", "record": rec}
        got = self.lacks(row, rec, {**rec, "actions": rec["actions"][:1]}, {**rec, "hp": 40}, kind="monster")
        self.assertEqual(got, [[], ["A part of the book is not in it: Spit."], ["Its Hit Points is 40, and the book has 4."]])

    def test_what_a_species_has_in_its_introduction(self):
        row = {"title": "Reedfolk", "text": "", "record": {"traits": [{"name": "Age", "text": "They live a hundred years."}, {"name": "Wet Feet", "text": "You swim."}]}}
        kept = {"traits": [{"name": "Wet Feet", "text": "You swim."}], "text": "**Age.** They live a hundred years."}
        self.assertEqual(self.lacks(row, kept, {**kept, "text": ""}, kind="species"), [[], ["A part of the book is not in it: Age."]])

    def test_the_choices_of_a_class_stand_beside_its_features(self):
        row = {"title": "Reedwright", "text": "", "record": {"features": [{"name": "Knots", "level": 2, "text": "You learn a knot."}, {"name": "Knots", "level": 2, "text": RIVER}]}}
        kept = {"features": [{"name": "Knots", "level": 2, "text": "You learn a knot."}], "options": [{"name": "River Knot", "text": RIVER}]}
        got = self.lacks(row, kept, {**kept, "options": []}, kind="class")
        self.assertEqual((got[0], len(got[1])), ([], 1))

    def test_a_word_cut_at_the_end_of_a_line_is_one_word(self):
        row = {"title": "X", "text": "The shim-\nmering lantern warms seven frightened travellers beneath silver branches."}
        self.assertEqual(self.lacks(row, {"text": "The shimmering lantern warms seven frightened travellers beneath silver branches."}, kind="feat"), [[]])

    def test_the_level_of_a_spell(self):
        row = trap_book.SPELLS[0]
        self.assertEqual(self.lacks(row, row["record"], {**row["record"], "level": 4}, kind="spell"), [[], ["It is level 4, and the book has 1."]])

    def test_uses_that_nothing_counts(self):
        rec = {"kind": "species", "name": "X", "traits": [
            {"name": "Tea", "text": "Once a long rest, you can drink your tea in peace."}, {"name": "Counted", "text": "Twice per short rest you hum.", "effects": [{"type": "resource", "name": "Hum", "max": "2"}]},
            {"name": "Free", "text": "You hum whenever you like."}, {"name": "Turns", "text": "Once per turn you hum."}]}
        self.assertEqual(self.js(f"console.log(JSON.stringify(S.uncounted({json.dumps(rec)})));"), ["Tea"])
        feat = {"kind": "feat", "name": "Steeped", "text": "Once a long rest, you drink.", "rule": {"effects": []}}
        sub = {"kind": "subclass", "name": "Y", "class": "monk", "features": [{"name": "Hum", "level": 3, "text": "As an action, you hum. You can use this twice per long rest.", "effects": []}]}
        raw = {**sub, "kind": "class"}
        self.assertEqual(self.js(f"console.log(JSON.stringify({json.dumps([feat, sub, raw])}.map(S.uncounted)));"), [["Steeped"], [], ["Hum"]],
                         "the sheet makes the counter of a subclass itself, and of nothing else")

    def test_the_steps(self):
        got = self.js("""
const sp = (name, more = {}) => ({ kind: 'spell', name, index: 0, row: { title: name, text: '' }, saved: null, taken: null, why: null, ...more });
const saved = (x) => ({ id: 'x', text: 'You hum.', classes: ['Bard'], ...x });
const show = (book, things) => { const s = S.standing(book, things); return [S.inShort(s), Object.fromEntries(s.map((x) => [x.key, [x.state, x.say, x.rows.map((r) => `${r.name}: ${r.why}`)]]))]; };
console.log(JSON.stringify([
  show({ report: { share: 3 } }, [sp('A'), sp('B')]),
  show({ report: {}, added: { copy: 'x' } }, [sp('A', { saved: saved({ how: { damage: [] } }) }), sp('B', { saved: saved({ text: 'Roll 2d6.', classes: [] }) }), sp('C', { taken: 'The rules have it.' }), sp('D', { why: 'No range.' }), sp('E', { was: true, why: 'It was added, but.' }), sp('F')]),
  show({ report: {}, added: {} }, [sp('A', { saved: saved() })]),
  show({ report: { contents: { listed: 2, same: 1, missed: [{ name: 'Gone', page: 4 }], other: [] } } }, []),
  show({ report: {}, added: {} }, [{ kind: 'subclass', name: 'U', index: 0, row: { features: [] }, saved: { id: 'u', class: 'monk', features: [] }, cannot: 'No fight shows it.', unseen: true }]),
]));""")
        fresh, mixed, good, bare, unseen = got
        self.assertEqual(fresh[0], "Not added yet")
        self.assertEqual({k: v[0] for k, v in fresh[1].items()}, {"read": "done", "back": "not", "names": "done", "library": "not", "works": "not", "balance": "not"})
        self.assertIn("3% of its words are in no list.", fresh[1]["read"][1])
        self.assertEqual({k: v[0] for k, v in mixed[1].items()}, {"read": "done", "back": "you", "names": "you", "library": "you", "works": "you", "balance": "not"})
        self.assertEqual(mixed[1]["back"][1], "2 whole, 0 partly, 1 lost.")
        self.assertEqual(mixed[1]["library"][1:], ["2 of 6 saved. A copy of your library was made first.",
                         ["D: No range.", "E: It was in the library after \"Add all\", and it is not there now.", "F: It was not added yet."]])
        self.assertEqual(mixed[1]["works"][1], "Spells: 1 of 2 with numbers, 1 not understood.")
        self.assertEqual(len(mixed[1]["works"][2]), 1, "one line for one thing")
        self.assertEqual(mixed[0], "5 things need you", "B, C, D, E and F, each once")
        self.assertEqual(good[0], "In good order")
        self.assertEqual(bare[1]["read"][2], ["Gone: The book's own list of contents has it, on page 4, and it was not found."])
        self.assertEqual((unseen[0], unseen[1]["works"][0]), ("In good order", "cannot"), "nobody can mend what no fight shows")


class ThePage(AddAll):
    def open(self, page, name):
        page.click(f".hb-library span:text-is('{name}')")
        self.counted(page)

    def counted(self, page):
        page.wait_for_selector(".hb-stands[aria-busy='false'] ol")

    def step(self, page, key):
        li = page.locator(f".hb-stands [data-step='{key}']")
        fold = li.locator("details")
        if fold.count() and not fold.evaluate("(d) => d.open"):
            fold.locator("summary").click()
        return li.get_attribute("data-state"), li.inner_text()

    def add(self, page, name, answer=None):
        page.click(f"button[data-add-all='{name}']")
        if answer:
            page.click(f".action-sheet button:has-text('{answer}')")
        self.shows(page, "Added:", ".hb-added")
        self.until(page, "() => document.querySelector('.hb-stands [data-step=library] .hb-stands-say')?.innerText.match(/^[1-9]/)")
        self.counted(page)

    def test_the_book_with_every_trap(self):
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.assertEqual([self.step(page, k)[0] for k in ("back", "library", "works")], ["not", "not", "not"])
        self.add(page, trap_book.NAME, "Leave them for me")
        self.assertIn("5 whole, 0 partly, 0 lost.", self.step(page, "back")[1])
        names = self.step(page, "names")
        self.assertEqual(names[0], "you")
        self.assertIn("Alert (feat): The rules have one of this name.", names[1])
        there = self.step(page, "library")[1]
        self.assertIn("5 of 8 saved.", there)
        self.assertIn("Kettle Song (spell): The book says it is for Copper Circle", there)
        works = self.step(page, "works")
        self.assertEqual(works[0], "you")
        for words in ("Spells: 2 of 3 with numbers, 1 not understood.", "2 were read by the app and nobody has looked them over yet.", "Classes: 0 of 1 say their main ability.",
                      "Spout Riddle (spell): Its words ask for a roll", "Kettler (class): It does not say its main ability", "Steeped at 5th (feat): Can be used only so often, and nothing counts it"):
            self.assertIn(words, works[1])
        # It leads to the thing itself.
        page.click(".hb-stands button[aria-label='Open Kettler']")
        page.wait_for_selector(".hb-review")
        self.assertEqual(page.crashed, [])

    def test_a_spell_for_one_subclass(self):
        circle = {"id": "copper-circle", "kind": "subclass", "name": "Copper Circle", "class": "druid", "ruleset": "2024", "features": [{"id": "c", "level": 3, "name": "Copper", "text": "It is copper.", "effects": []}]}
        folder = self.sandbox.data / "homebrew"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "copper-circle.json").write_text(json.dumps(circle), encoding="utf-8")
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.add(page, trap_book.NAME, "Leave them for me")
        self.assertEqual(self.disk("custom-spells", "kettle-song")["classes"], ["Druid: Copper Circle"])
        self.assertEqual(self.disk("custom-spells", "lid-rattle")["classes"], ["Sorcerer", "Druid: Copper Circle"])
        self.assertNotIn("nobody can choose it", self.step(page, "works")[1])
        # The circle is taken out again: the spell is for nobody now, and the page says so.
        (folder / "copper-circle.json").unlink()
        page.reload()
        self.library(page)
        self.open(page, trap_book.NAME)
        said = self.step(page, "works")[1]
        self.assertIn("Kettle Song (spell): It is for Druid: Copper Circle, and no class or subclass here has that name, so nobody can choose it.", said)
        self.assertNotIn("Lid Rattle (spell): It is for", said)
        self.assertEqual(page.crashed, [])

    def test_what_was_lost_afterwards_is_found(self):
        page = self.bench(books={"Rime Almanac": book_of(sub("Hot One", "fighter", plate(14)))})
        self.book(page, {"feat": [FEAT]})
        self.library(page)
        self.open(page, "Rime Almanac")
        self.add(page, "Rime Almanac")
        self.assertIn("2 whole, 0 partly, 0 lost.", self.step(page, "back")[1])
        rec = self.disk("homebrew", "hot-one")
        rec["features"] = rec["features"][1:]
        self.keep("homebrew", rec)
        (self.sandbox.data / "homebrew" / "lamp-bearer.json").unlink()
        self.kept = serve.adding.last(serve.EXTRACTED / "Rime Almanac")
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        self.open(page, "Rime Almanac")
        state, said = self.step(page, "back")
        self.assertEqual(state, "you")
        self.assertIn("0 whole, 1 partly, 1 lost.", said)
        self.assertIn("Hot One (subclass): ", said)
        self.assertIn("Lamp Bearer (feat): It was in the library after", said)

    def test_one_of_this_name_from_another_book(self):
        self.keep("custom-spells", {"id": "steam-lash", "name": "Steam Lash", "level": 1, "text": "Mine.", "source": "Other Book, page 2", "custom": True})
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.assertIn('Steam Lash (spell): The library has one of this name already, from "Other Book, page 2".', self.step(page, "names")[1])
        self.assertEqual(self.step(page, "back")[0], "not")

    def test_one_that_says_nothing_of_where_it_is_from_is_somebodys_own(self):
        self.keep("custom-spells", {"id": "steam-lash", "name": "Steam Lash", "level": 3, "text": "Mine.", "custom": True})
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.assertIn("The library has one of this name already, and it does not say where it is from.", self.step(page, "names")[1])
        self.assertEqual(self.step(page, "back")[0], "not")

    def test_open_shows_the_saved_spell_and_not_the_one_of_the_book(self):
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.add(page, trap_book.NAME, "For everybody")
        rec = self.disk("custom-spells", "spout-riddle")
        self.keep("custom-spells", {**rec, "text": rec["text"] + " Changed by hand."})
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.library(page)
        self.open(page, trap_book.NAME)
        self.step(page, "works")
        page.click(".hb-stands button[aria-label='Open Spout Riddle']")
        self.until(page, "() => [...document.querySelectorAll('textarea')].some((t) => t.value.includes('Changed by hand.'))")

    def test_read_again_with_more_in_it(self):
        """What the last "Add all" never saw is not lost: it was not added yet. An older report says nothing of what it kept."""
        self.kept = {"at": 1767225600000, "say": "Added: 1 feat.", "left": [], "copy": ""}
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.assertEqual(self.step(page, "back")[0], "not")
        self.assertIn("It was not added yet.", self.step(page, "library")[1])

    def test_a_book_that_was_read_again_is_counted_again(self):
        page = self.trapped()
        self.open(page, trap_book.NAME)
        self.assertIn("8 things in", self.step(page, "read")[1])
        self.book(page, {"feat": trap_book.FEATS})
        self.press(page, "Hide library")
        self.press(page, "Open library")
        self.until(page, "() => document.querySelector('.hb-stands [data-step=read]')?.innerText.includes('2 things in 1 list')")

    def test_the_end_of_the_count_leaves_the_rest_of_the_page(self):
        page = self.trapped()
        held = []
        page.route("**/_report.json", lambda r: held.append(r))  # a list.append of its own is refused by some Playwrights
        page.click(f".hb-library span:text-is('{trap_book.NAME}')")
        page.wait_for_selector(".hb-stands[aria-busy='true']")
        page.evaluate("() => { window.was = [...document.querySelectorAll('main button')].filter((b) => !b.closest('.hb-stands')); }")
        for _ in range(50):
            if held:
                break
            page.wait_for_timeout(100)
        held[0].continue_()
        self.counted(page)
        self.assertEqual(page.evaluate("() => [was.length > 3, was.every((b) => b.isConnected)]"), [True, True])

    def test_a_count_that_failed_can_be_asked_for_again(self):
        page = self.trapped()
        page.route("**/feat.json", lambda r: r.abort())
        page.click(f".hb-library span:text-is('{trap_book.NAME}')")
        page.wait_for_selector(".hb-stands:has-text('It could not be counted')")
        page.unroute("**/feat.json")
        page.click(".hb-stands button:text-is('Count again')")
        self.counted(page)

    def test_it_is_not_counted_at_every_thing_that_is_added(self):
        page = self.trapped()
        self.open(page, trap_book.NAME)
        asked = []
        page.on("request", lambda r: asked.append(r.url) if r.url.endswith("_report.json") else None)
        self.add(page, trap_book.NAME, "For everybody")
        self.until(page, "() => /copy of your library/.test(document.querySelector('.hb-stands').innerText)")
        self.counted(page)
        self.assertLessEqual(len(asked), 3, "seven things were added")

    def test_it_fits_a_phone(self):
        page = self.trapped()
        page.set_viewport_size({"width": 360, "height": 740})
        self.open(page, trap_book.NAME)
        self.assertLessEqual(page.evaluate("() => { const b = document.querySelector('.hb-stands'); return b.scrollWidth - b.clientWidth; }"), 1)


for name in dir(AddAll):
    if name.startswith("test_") and name not in ThePage.__dict__:
        setattr(ThePage, name, None)
del AddAll


if __name__ == "__main__":
    unittest.main()
