"""Small faults of single screens, each seen once in a picture."""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests._harness import serve
from tests.test_link import hero
from tests.test_pdf_import import own_library
from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401
import split_pdf

SHOTS = os.environ.get("SHOTS")


class Seen(Screens):
    def picture(self, page, name):
        if SHOTS:
            page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))

    def test_analyse_is_whole_beside_a_long_class_name(self):
        own_library(self.sandbox)
        book = serve.EXTRACTED / "Lantern-Folk"
        book.mkdir()
        subs = [{"name": f"Order of the {n} Wick", "class": "lamplighter", "nameSource": "heading", "features": 3, "pages": [2, 12]} for n in ("Brass", "Extraordinarily Long")]
        (book / "subclasses.json").write_text(json.dumps(subs), encoding="utf-8")
        (book / "_report.json").write_text(json.dumps({"file": "Lantern Folk.pdf", "splitter": split_pdf.VERSION, "pages": 12, "written": {"subclasses": 2}, "subclasses": subs}), encoding="utf-8")
        page = self.open("dm-setup", role="dm")
        for width in (360, 390, 1280):
            page.set_viewport_size({"width": width, "height": 844})
            if width == 360:
                self.press(page, "Open library")
                page.click("span:text-is('Lantern-Folk')")
            page.wait_for_selector("button:text-is('Analyse')")
            got = page.evaluate("""() => [...document.querySelectorAll('button')].filter((b) => b.textContent === 'Analyse').map((b) => {
              const row = b.parentElement, box = row.parentElement.getBoundingClientRect(), name = [...row.children].find((n) => n.textContent.startsWith('Order'));
              return [b.getBoundingClientRect().right <= box.right + 0.5, name.getBoundingClientRect().width >= Math.min(110, name.scrollWidth), row.scrollWidth <= row.clientWidth]; })""")
            self.assertEqual(got, [[True, True, True]] * 2, width)
            page.locator("button:text-is('Analyse')").first.scroll_into_view_if_needed()
            self.picture(page, f"library-{width}")

    def test_with_no_campaign_the_book_and_the_story_say_nothing_empty(self):
        (self.sandbox.data / "campaigns/c.json").unlink()
        page = self.open("dm-book", role="dm")
        page.wait_for_selector(".book-found")
        self.assertNotRegex(page.inner_text("main"), r"\bnull\b")
        page.goto(f"{self.base}/#dm-story")
        self.shows(page, "Nothing on the record yet", "main")
        self.assertEqual(page.evaluate("() => [...document.querySelectorAll('main .panel')].filter((p) => !p.innerText.trim()).length"), 0)

    def test_the_switch_for_recaps_stands_under_its_heading(self):
        page = self.open("settings", role="dm")
        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.wait_for_selector("[data-act='recap-away']")
            got = page.evaluate("""() => { const flip = document.querySelector("[data-act='recap-away']"), head = flip.parentElement.querySelector('strong');
              return [flip.getBoundingClientRect().top >= head.getBoundingClientRect().bottom, flip.getBoundingClientRect().left - head.getBoundingClientRect().left < 2]; }""")
            self.assertEqual(got, [True, True], width)

    def test_an_old_human_is_asked_which_skill_is_the_human_one(self):
        """Older versions kept it among the class skills. Nothing is too many: one of them has another name now."""
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier", "skills": ["Perception", "Insight", "Athletics", "Intimidation", "Survival"]})
        page = self.open("build")
        page.wait_for_selector("[data-choice=skills]")
        self.shows(page, "3 of 2 class skills chosen. One of them is your \"Skill from Human\". Choose there which one.", "[data-choice=skills]")
        self.assertNotIn("Take back", page.inner_text("[data-choice=skills]"))
        self.assertEqual(page.locator(".points-said.is-bad").count(), 0)
        page.select_option("[aria-label='Skill from Human']", "survival")
        self.shows(page, "2 of 2 class skills chosen. The rest is locked.", "[data-choice=skills]")
        self.assertEqual(len(self.disk("characters", "kim")["skills"]), 5, "nothing is taken away")

    def test_and_one_with_more_than_that_is_told_to_take_one_back(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "skills": ["Perception", "Insight", "Athletics", "Survival"]})
        page = self.open("build")
        self.shows(page, "4 of 2 class skills chosen. One of them is your \"Skill from Human\". Choose there which one. Take back what is too many.", "[data-choice=skills]")


if __name__ == "__main__":
    unittest.main()
