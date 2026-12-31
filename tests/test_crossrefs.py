"""What a book says of another part of itself can be pressed. The books here are invented."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_v361_adventure as adventure
import tests.test_words as words
from tests.test_v361_adventure import MILL, Mill, part, text

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


ROOT = Path(__file__).resolve().parents[1]


def node_module(code):
    head = "globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} }; globalThis.document ??= { addEventListener() {} }; globalThis.window ??= { addEventListener() {}, location: {} };"
    done = subprocess.run(["node", "--input-type=module", "-e", head + code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert not done.returncode, done.stderr
    return json.loads(done.stdout)


def page(pid, name, depth, *texts):
    return {"id": pid, "name": name, "depth": depth, "parts": [{"id": f"{pid}-{i}", "who": "dm", "text": t} for i, t in enumerate(texts)]}


FINDS = "**Mill Finds**\n\n| d6 | Find |\n| --- | --- |\n| 1 | A key |"
BOOK = [
    page("root", "The Drowned Mill", 0),
    page("c1", "Chapter 1: The Mill", 1, "It begins."), page("yard", "1. The Yard", 2, "Mud."), page("wheel", "2. The Great Wheel", 2, FINDS), page("r1", "Random Encounters", 2, "Rats."),
    page("c2", "Chapter 2: The Eel Tunnels", 1, "Wet."), page("gate", "1. The Gate", 2, "Iron."), page("pool", "2. The Pool", 2, "Deep."), page("r2", "Random Encounters", 2, "Eels."),
    page("deep", "2B. The Lower Pool", 2, "Deeper."), page("poison", "Poisons", 2, "Three of them."),
    page("a", "Appendix A: Folk of the Weir", 1, "Many."),
]


@unittest.skipUnless(shutil.which("node"), "needs node")
class TheFinder(unittest.TestCase):
    """Asked from "The Gate", in chapter 2, unless it says otherwise."""

    def ask(self, said, at="gate", book=BOOK):
        out = node_module(f"""
          const {{ crossrefs }} = await import('./app/core/crossrefs.js');
          const book = {json.dumps(book)}, said = {json.dumps(said)};
          console.log(JSON.stringify(crossrefs(book).find(said, {json.dumps(at)}).map((r) => [said.slice(r.start, r.end), r.to.page, r.to.title || null])));""")
        return [tuple(x) for x in out]

    def test_by_number_the_nearest_is_meant(self):
        self.assertEqual(self.ask("They flee to area 2."), [("area 2", "pool", None)])
        self.assertEqual(self.ask("They flee to area 2.", "yard"), [("area 2", "wheel", None)])
        self.assertEqual(self.ask("See area 2 in chapter 1."), [("area 2", "wheel", None), ("chapter 1", "c1", None)])
        self.assertEqual(self.ask("It leads to areas 2 and 2B."), [("areas 2", "pool", None), ("2B", "deep", None)])
        self.assertEqual(self.ask("See Chapter Two and appendix A."), [("Chapter Two", "c2", None), ("appendix A", "a", None)])

    def test_a_number_after_one_area_is_a_count(self):
        self.assertEqual(self.ask("In area 1, 2 guards wait.", "wheel"), [("area 1", "yard", None)])
        self.assertEqual(self.ask("From area 1 and 2 others came.", "wheel"), [("area 1", "yard", None)])
        self.assertEqual(self.ask("Go to area 1 or 2.", "poison"), [("area 1", "gate", None), ("2", "pool", None)])
        self.assertEqual(self.ask("For the most part one guard sleeps. They act one after another."), [])
        self.assertEqual(self.ask("See chapter 1 and 2 of the Dungeon Master's Guide."), [])
        self.assertEqual(self.ask("From area 1 and 2 in chapter 2 they come.", "wheel"), [("area 1", "gate", None), ("chapter 2", "c2", None)])

    def test_two_as_near_are_no_link(self):
        self.assertEqual(self.ask("They flee to area 2.", "a"), [])

    def test_what_is_no_number_of_a_part(self):
        for said in ("The area 2 feet wide is wet.", "Roll d20 Encounter 2-4 rats.", "They encounter 2 eels.", "a part 2 miles long", "area 9", "an area", "chapter 7"):
            self.assertEqual(self.ask(said), [], said)

    def test_another_book_is_not_this_one(self):
        for said in ("See chapter 1 of the Dungeon Master's Guide.", 'the table in chapter 2, "Classes," of the Player\u2019s Handbook', '"Poisons" in chapter 2 of the Dungeon Master\u2019s Guide',
                     "Monster Manual, chapter 1", "chapter 2 of Songs of the Weir"):
            self.assertEqual(self.ask(said), [], said)

    def test_by_name(self):
        self.assertEqual(self.ask("Roll on the Mill Finds table."), [("Mill Finds", "wheel", "Mill Finds")])
        self.assertEqual(self.ask('It is a poison (see "Poisons").'), [("Poisons", "poison", None)])
        self.assertEqual(self.ask("the Poisons section"), [("Poisons", "poison", None)])
        self.assertEqual(self.ask("Poisons are sold here, and random encounters are rare."), [])
        self.assertEqual(self.ask("They fled into the Eel Tunnels."), [("Eel Tunnels", "c2", None)])
        self.assertEqual(self.ask("Use Random Encounters here."), [("Random Encounters", "r2", None)])

    def test_a_part_is_no_link_to_itself_and_a_heading_none(self):
        self.assertEqual(self.ask("The Great Wheel turns in area 2.", "wheel"), [])
        self.assertEqual(self.ask("Great Wheel"), [])
        self.assertEqual(self.ask("THE GREAT WHEEL turns."), [])

    def test_once_in_a_paragraph(self):
        self.assertEqual(len(self.ask("From area 2 to area 2, and back to area 2.")), 1)

    def test_the_list_of_contents_is_not_the_chapter(self):
        book = [BOOK[0], page("toc", "Chapter 2: The Eel Tunnels", 1, "12"), *BOOK[1:5], {**BOOK[5], "parts": [{"id": "x", "who": "dm", "text": "Wet stone. " * 40}]}, *BOOK[6:]]
        self.assertEqual(self.ask("See chapter 2.", "yard", book), [("chapter 2", "c2", None)])

    def test_a_long_book_is_quick(self):
        out = node_module("""
          const { crossrefs } = await import('./app/core/crossrefs.js');
          const words = 'The Old Mill of the Weir stands by area 7 and the Eel Gate, see Chapter 3 '.repeat(120);
          const book = [{ id: 'r', name: 'B', depth: 0, parts: [] }, ...Array.from({ length: 600 }, (_, i) => ({ id: `p${i}`, name: i % 30 ? `${i % 30}. The Old Hall ${i}` : `Chapter ${i / 30 + 1}: Hall`, depth: i % 30 ? 2 : 1, parts: [{ id: 'x', who: 'dm', text: words }] }))];
          const from = Date.now(); const x = crossrefs(book); let n = 0;
          for (const p of book) for (const part of p.parts) n += x.find(part.text, p.id).length;
          console.log(JSON.stringify([n, Date.now() - from]));""")
        self.assertGreater(out[0], 600)
        self.assertLess(out[1], 12000)


YARD, WHEEL = adventure.YARD, adventure.WHEEL
SAYS = {**MILL, "sections.json": [
    *[s for s in MILL["sections.json"] if s["id"] not in (YARD, WHEEL)][:3],
    part(YARD, "1. The Traitor's Yard", 3, text("The bell rings in area 2. For what lies in the straw, roll on the Mill Finds table. See chapter 5 of the Dungeon Master's Guide."), parent="part-1-the-mill"),
    part(WHEEL, "2. The Wheel", 4, text("Ellison Marsh is here.\n\n" + "It turns. " * 400), text("| d6 | Find |\n| --- | --- |\n| 1 | A key from area 1 |", "table", title="Mill Finds"), parent="part-1-the-mill"),
    MILL["sections.json"][-1]]}


class OnTheScreen(Mill):
    def setUp(self):
        super().setUp()
        self.shelve(SAYS)

    def yard(self):
        page_ = self.brought()
        page_.locator(".adv-contents").get_by_role("button", name="1. The Traitor's Yard").click()
        page_.locator(".link-view .ref", has_text="area 2").wait_for()
        return page_

    def shot(self, page_, name):
        if os.environ.get("PICTURES"):
            page_.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def head(self, page_, name):
        page_.locator(".book-pane h3", has_text=name).wait_for()

    def test_in_the_world_book_there_and_back(self):
        before = None
        page_ = self.yard()
        before = self.all("pages")
        self.assertEqual(page_.locator(".link-view .ref[data-goes]").all_inner_texts(), ["area 2", "Mill Finds"])
        self.shot(page_, "refs-book")
        page_.locator(".ref", has_text="Mill Finds").click()
        self.head(page_, "2. The Wheel")
        page_.locator(".ref-spot").wait_for()
        self.assertEqual(page_.locator(".ref-spot").inner_text(), "Mill Finds")
        self.assertTrue(page_.evaluate("() => { const r = document.querySelector('.ref-spot').getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight; }"))
        self.shot(page_, "refs-table")
        back = page_.get_by_role("button", name="Back to 1. The Traitor's Yard")
        self.assertTrue(back.evaluate("(b) => { const r = b.getBoundingClientRect(); return document.elementFromPoint(r.x + 5, r.y + r.height / 2) === b; }"), "the way back is in sight")
        # A cell of the table speaks of the yard. From there back twice.
        page_.locator(".prose-table .ref", has_text="area 1").click()
        self.head(page_, "1. The Traitor's Yard")
        page_.get_by_role("button", name="Back to 2. The Wheel").click()
        self.head(page_, "2. The Wheel")
        page_.get_by_role("button", name="Back to 1. The Traitor's Yard").click()
        self.head(page_, "1. The Traitor's Yard")
        self.assertEqual(page_.get_by_role("button", name="Back to").count(), 0)
        self.assertEqual(self.all("pages"), before, "nothing of it is saved")
        self.assertEqual(page_.crashed, [])

    def test_the_words_can_still_be_changed(self):
        page_ = self.yard()
        page_.locator(".link-view").first.locator("p").first.click(position={"x": 2, "y": 4})
        field = page_.locator(".book-pane textarea").first
        self.assertTrue(field.evaluate("(f) => f === document.activeElement"))
        self.assertIn("The bell rings in area 2.", field.input_value())
        self.assertNotIn("](", field.input_value().split("For what")[0])

    def test_on_the_screen_of_the_dm_the_scene_stays(self):
        page_ = self.yard()
        page_.evaluate("() => { location.hash = '#dm-screen/campaign'; }")
        page_.wait_for_selector("[data-keep='scr:scene']")
        page_.select_option("[data-keep='scr:scene']", label=next(x for x in page_.locator("[data-keep='scr:scene'] option").all_inner_texts() if "Yard" in x))
        page_.locator("main .ref[data-goes]", has_text="area 2").first.click()
        read = page_.locator(".ref-read")
        read.locator("h4", has_text="2. The Wheel").wait_for()
        self.shot(page_, "refs-screen")
        read.locator(".ref", has_text="area 1").click()
        read.locator("h4", has_text="1. The Traitor's Yard").wait_for()
        read.get_by_role("button", name="Back to 2. The Wheel").click()
        read.locator("h4", has_text="2. The Wheel").wait_for()
        self.assertIn("#dm-screen", page_.url)
        read.get_by_role("button", name="Open it in the World book").click()
        self.head(page_, "2. The Wheel")
        self.assertEqual(page_.locator(".sheet-backdrop").count(), 0)
        self.assertEqual(page_.crashed, [])


if __name__ == "__main__":
    unittest.main()
