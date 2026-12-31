"""The second look at the parts of a book that no list took: what it says, and what the DM makes of it.

Every text here is invented.
"""
from __future__ import annotations

import json
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import serve
from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import leftovers  # noqa: E402
import leftovers_train  # noqa: E402

TOLD = leftovers.TOLD


def part(title, text, page, evidence=TOLD):
    return {"title": title, "text": text, "page": page, "chars": len(text), "untitled": not title, "kind": "unclassified", "confidence": 0.0, "evidence": evidence}


SPELL = part("Gull's Errand", "You whistle, and a gull made of fog comes to a point you can see within range. Each creature within 10 feet of the gull must make a Wisdom saving throw. "
             "On a failed save, a target takes 3d8 psychic damage and can't take reactions until the spell ends. On a successful save it takes half as much damage.", 4)
ITEM = part("Harbour Lantern", "This brass lantern has 5 charges. While holding it, you can use an action to expend 1 charge and light every wet stone within 60 feet of you. "
            "The lantern regains 1d4 + 1 expended charges daily at dawn.", 6)
FEATURE = part("Salt in the Blood", "Starting at 6th level, you have resistance to cold damage. In addition, when you make a saving throw, you can add your Wisdom modifier to the roll. "
               "You can use this feature a number of times equal to your proficiency bonus, and you regain all expended uses when you finish a long rest.", 9)
STORY = part("The Net Loft", "Three fishermen mend their nets here and talk of the lights on the reef. The eldest knows who paid for the new boat, but he wants his daughter's ring back before he says a word. "
             "A ladder leads up to the room where the smugglers sleep.", 2)


class Numbers(unittest.TestCase):
    def test_what_it_says(self):
        for row, want in ((SPELL, "spell"), (ITEM, "item"), (FEATURE, "feature"), (STORY, None)):
            self.assertEqual(leftovers.looks_like(row["text"], row["title"]), want, row["title"])

    def test_the_exam(self):
        """180 texts of another hand that nothing was learned from. The bar was set before they were read."""
        rows = json.loads(leftovers_train.EXAM.read_text(encoding="utf-8"))
        learned = {t for _, t in json.loads(leftovers_train.TEXTS.read_text(encoding="utf-8"))}
        self.assertFalse(learned & {t for _, t in rows})
        got = leftovers_train.grade([(k, leftovers.chances(leftovers.words_of(t))) for k, t in rows])[leftovers._load()["sure"]]
        self.assertGreaterEqual(got["right"], 0.95, got)
        self.assertGreaterEqual(got["told"], 0.5, got)
        self.assertLessEqual(got["wrongly"], 3, got)

    def test_the_exam_for_parts_that_are_filed(self):
        rows = json.loads(leftovers_train.EXAM.read_text(encoding="utf-8"))
        got = leftovers_train.second([(k, leftovers.chances(leftovers.words_of(t))) for k, t in rows])[leftovers._load()["surer"]]
        self.assertEqual(got["things"], 100)
        self.assertLessEqual(got["alarms"], 2, got)
        self.assertGreaterEqual(got["flagged"], 0.4, got)
        self.assertGreaterEqual(got["named"], 0.95, got)

    def joined(self, kinds, how=" ", seed=7):
        """Parts with two things under made names, as the reader leaves them when names are printed like the text."""
        rows = json.loads((ROOT / "tests" / "leftovers_joined.json").read_text(encoding="utf-8"))
        pick = random.Random(seed)
        for a in kinds:
            for b in kinds:
                two = [(a, "Pilgrim Buckle"), (b, "Echo of the Third Garden")]
                yield [k for k, _ in two], "\n\n".join(n + how + pick.choice([t for k2, t in rows if k2 == k]) for k, n in two)

    def test_things_that_run_together(self):
        """35 texts that were written after the rules for names, and read once. The bar was set before."""
        found = right = said = one = all_ = 0
        for seed in range(6):
            for kinds, text in self.joined(("spell", "item", "feature", "rule"), seed=seed):
                got = leftovers.things_in(text)
                said += len(got)
                right += sum(t["looks"] == kinds[t["at"]] for t in got)
                found += sum(any(t["at"] == i and t["looks"] == k for t in got) for i, k in enumerate(kinds))
                one += not got and not leftovers.several(text)
                all_ += 1
        self.assertGreaterEqual(found / (2 * all_), 0.6)
        self.assertGreaterEqual(right / said, 0.95)
        self.assertLessEqual(one / all_, 0.05)

    def test_a_whole_thing_is_not_cut_up(self):
        whole = cut = 0
        for _, _, text in leftovers_train.free_rules():
            text = text.replace("_", "")
            if "\n\n" in text and not text.startswith(("Level", "Armor")):
                whole += 1
                cut += bool(leftovers.things_in(text))
        self.assertGreater(whole, 500)
        self.assertLessEqual(cut / whole, 0.02)

    def test_names_that_are_none(self):
        self.assertIsNone(leftovers.name_over("The old mill stands empty."))
        self.assertIsNone(leftovers.name_over("At Higher Levels. The damage increases by 1d6."))
        self.assertEqual(leftovers.name_over("Crooked Kettle For the duration, it boils."), ("Crooked Kettle", "plain"))
        self.assertEqual(leftovers.name_over("Echo of the Garden. You hear it."), ("Echo of the Garden", "stop"))
        self.assertEqual(leftovers.things_in(SPELL["title"] + " " + SPELL["text"]), [], "one thing is not several")
        self.assertEqual(leftovers.things_in(None), [])

    def test_a_part_in_the_wrong_list(self):
        says = leftovers.reads_otherwise
        self.assertEqual([says("spell", ITEM["text"]), says("feat", ITEM["text"]), says("magic_item", ITEM["text"])], ["item", "item", None])
        self.assertIsNone(says("equipment", ITEM["text"]), "a list it knows nothing of")

    def test_few_words_say_nothing(self):
        for text in ("", None, "Each creature must make a saving throw.", "???"):
            self.assertIsNone(leftovers.looks_like(text))

    def test_its_own_name_is_no_clue(self):
        self.assertEqual(leftovers.words_of("The Bell (small) rings. A bell-jar.", "Bell (small)")[:3], ["the", "thing", "rings"])
        self.assertEqual(leftovers.words_of("Take 14 (4d6 + 2) DAM-\nage"), ["take", "#", "#d#", "+", "#", "damage"])

    def test_only_what_no_list_has_is_looked_at(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "unclassified.json"
            rows = [SPELL, {**SPELL, "evidence": "a list of contents"}, {**SPELL, "evidence": "another game"}, STORY, "no part", {}]
            path.write_text(json.dumps(rows), encoding="utf-8")
            before = path.read_bytes()
            self.assertEqual(leftovers.looks(path, rows), ["spell", None, None, None, None, None])
            self.assertEqual(path.read_bytes(), before)

    def test_worked_out_once_until_the_book_is_read_again(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "unclassified.json"
            path.write_text(json.dumps([SPELL]), encoding="utf-8")
            leftovers.looks(path, [SPELL])
            with mock.patch.object(leftovers, "looks_like", side_effect=AssertionError("again")):
                self.assertEqual(leftovers.looks(path, [SPELL]), ["spell"])
            path.write_text(json.dumps([ITEM, STORY]), encoding="utf-8")
            self.assertEqual(leftovers.looks(path, [ITEM, STORY]), ["item", None])

    def test_without_its_numbers_the_list_still_comes(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(leftovers, "_model", None), mock.patch.object(leftovers, "NUMBERS", Path(d) / "gone.json"):
            path = Path(d) / "unclassified.json"
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(leftovers.looks(path, [SPELL, STORY]), [None, None])

    def test_a_big_book_takes_no_time_to_speak_of(self):
        rows = [{**SPELL, "text": f"{SPELL['text']} {i}"} for i in range(1500)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "unclassified.json"
            path.write_text("[]", encoding="utf-8")
            start = time.process_time()
            leftovers.looks(path, rows)
            self.assertLess(time.process_time() - start, 5)


class InTheWorkshop(Screens):
    def setUp(self):
        super().setUp()
        extracted = self.sandbox.data.parent / "extracted"
        self.book = extracted / "Fog_Harbour"
        self.book.mkdir(parents=True)
        moved = mock.patch.object(serve, "EXTRACTED", extracted)
        moved.start()
        self.addCleanup(moved.stop)
        (self.book / "unclassified.json").write_text(json.dumps([STORY, SPELL, ITEM, FEATURE]), encoding="utf-8")
        (self.book / "feat.json").write_text(json.dumps([{**FEATURE, "title": "Tide Sense"}, {**ITEM, "title": "Ferry Bell"}]), encoding="utf-8")
        (self.book / "_report.json").write_text(json.dumps({"file": "Fog Harbour.pdf", "pages": 12, "splitter": 99}), encoding="utf-8")

    def shown(self):
        page = self.open("dm-setup", role="dm")
        page.click("text=Open library")
        page.click("text=Fog_Harbour")
        page.wait_for_selector("[data-looks]")
        page.set_default_timeout(6000)
        return page

    def test_the_guesses_stand_first_and_a_no_stays(self):
        page = self.shown()
        self.assertEqual(page.eval_on_selector_all("[data-looks]", "all => all.map((n) => n.dataset.looks)"), ["item", "spell", "item", "feature"])
        self.assertIn("3 of them look like something you can use", page.inner_text("main"))
        self.assertNotIn("looks like", page.locator("div", has_text="The Net Loft").last.inner_text())
        page.click("[aria-label=\"Gull's Errand is not a spell\"]")
        page.wait_for_function("document.querySelectorAll('[data-looks]').length === 3")
        page.reload()
        page.click("text=Open library")
        page.click("text=Fog_Harbour")
        page.wait_for_selector("[data-looks]")
        self.assertEqual(page.locator("[data-looks]").count(), 3)
        self.assertEqual(page.crashed, [])

    def test_one_in_the_wrong_list_is_marked_and_put_right(self):
        page = self.shown()
        self.assertIn("1 to look at", page.inner_text("main"))
        row = page.locator("[data-looks]").first
        self.assertIn("filed as a feat, reads like a magic item", row.inner_text())
        self.assertIn("One of these reads like something else", page.inner_text("main"))
        before = (self.book / "feat.json").read_bytes()
        page.click("[aria-label='Make a magic item of Ferry Bell']")
        page.click("[aria-label='Save Ferry Bell']")
        page.wait_for_selector("text=It is in your library")
        self.assertEqual(self.disk("custom-items", "ferry-bell")["text"], ITEM["text"])
        self.assertEqual((self.book / "feat.json").read_bytes(), before)
        page.click("[aria-label='Ferry Bell is a feat, as it is filed']")
        page.wait_for_function("document.querySelectorAll('[data-looks]').length === 3")
        self.assertNotIn("to look at", page.inner_text("main"))
        self.assertEqual(page.crashed, [])

    def test_an_item_is_kept_when_it_is_saved_and_not_before(self):
        page = self.shown()
        page.click("[aria-label='Make a magic item of Harbour Lantern']")
        page.wait_for_selector(".hb-words-form")
        self.assertEqual(page.input_value(".hb-words-form textarea"), ITEM["text"])
        self.assertIn("Not found: kind, rarity", page.inner_text(".hb-found"))
        self.assertFalse(list((self.sandbox.data / "custom-items").glob("*.json")))
        page.fill(".hb-words-form input >> nth=1", "Wondrous item")
        page.fill(".hb-words-form input >> nth=2", "Rare")
        page.click("[aria-label='Save Harbour Lantern']")
        page.wait_for_selector("text=It is in your library")
        kept = self.disk("custom-items", "harbour-lantern")
        self.assertEqual((kept["text"], kept["rarity"], kept["source"]), (ITEM["text"], "Rare", {"document": "Fog_Harbour", "page": 6}))
        self.assertEqual(page.crashed, [])

    def test_a_spell_opens_in_the_maker_with_all_its_words(self):
        page = self.shown()
        page.click("[aria-label=\"Make a spell of Gull's Errand\"]")
        page.wait_for_function("(t) => [...document.querySelectorAll('main textarea')].some((n) => n.value === t)", arg=SPELL["text"])
        self.assertTrue(page.evaluate("[...document.querySelectorAll('main input')].some((n) => n.value === \"Gull's Errand\")"))
        self.assertEqual(page.crashed, [])

    def test_each_thing_in_one_part_has_its_own_row(self):
        text = "\n\n".join([STORY["text"], *(f"{r['title']} {r['text']}" for r in (SPELL, ITEM, FEATURE)), "Grey Toll You pay it twice."])
        (self.book / "unclassified.json").write_text(json.dumps([part("Odds and Ends", text, 3)]), encoding="utf-8")
        page = self.shown()
        self.assertIn("3 things stand in it", page.inner_text("main"))
        self.assertIn("One more name stands in it", page.inner_text("main"))
        page.click("[aria-label='Make a magic item of Harbour Lantern']")
        page.wait_for_selector(".hb-words-form")
        self.assertEqual(page.input_value(".hb-words-form textarea"), ITEM["text"], "its own words, and no others")
        page.click("[aria-label='Open Salt in the Blood as a feat']")
        page.wait_for_selector(".hb-origin")
        self.assertIn("Salt in the Blood", page.inner_text(".hb-origin"))
        self.assertNotIn("gull", page.inner_text(".hb-origin").lower())
        page.click("[aria-label=\"Gull's Errand is not a spell\"]")
        page.wait_for_selector("text=2 things stand in it")
        self.assertEqual(page.crashed, [])

    def test_a_feature_opens_as_a_feat_or_in_a_subclass(self):
        page = self.shown()
        page.click("[aria-label='Open Salt in the Blood as a feat']")
        page.wait_for_selector(".hb-origin")
        self.assertIn("Salt in the Blood", page.inner_text(".hb-origin"))
        page.click("[aria-label='Open Salt in the Blood as a feature of a subclass']")
        page.wait_for_selector(".hb-review")
        self.assertIn("Salt in the Blood", page.inner_text(".hb-review"))
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
