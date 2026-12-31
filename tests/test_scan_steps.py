"""A PDF that is only pictures, on the screens: what to do next stands where it was refused, and doing it ends with a book.

PICTURES=<folder> also leaves a picture of each step.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_pdf_import import own_library
from tests.test_words import Screens, setUpModule, tearDownModule   # noqa: F401  # they open and shut the browser
import page_words
import serve

READY = os.name == "posix" and all(importlib.util.find_spec(m) for m in page_words.NEEDS)
if READY:
    from tests import _scans
CARD = ".scan-steps"


@unittest.skipUnless(READY, "needs the PDF packages, and a system that runs a script as a program")
class NextSteps(Screens):
    def setUp(self):
        super().setUp()
        own_library(self.sandbox)
        serve._pictures.clear()
        serve._sheets_read.clear()
        self.bin = Path(tempfile.mkdtemp(prefix="toon-anvil-test-"))
        self.addCleanup(shutil.rmtree, self.bin, True)
        self.has(True)
        self.addCleanup(page_words.engine.cache_clear)

    def has(self, yes, **more):
        """Does this computer have a program that reads pictures?"""
        env = mock.patch.dict(os.environ, _scans.stand_in(self.bin, **more))
        env.start()
        self.addCleanup(env.stop)
        if not yes:
            no = mock.patch.object(page_words, "_tesseract", side_effect=lambda: None if self.none else str(self.bin / "tesseract"))
            no.start()
            self.addCleanup(no.stop)
            plain = mock.patch.object(page_words.sys, "platform", "linux")
            plain.start()
            self.addCleanup(plain.stop)
        self.none = not yes
        page_words.engine.cache_clear()

    def file(self, body=None, name="kiln.pdf"):
        return {"name": name, "mimeType": "application/pdf", "buffer": body or _scans.scan()}

    def shot(self, page, name):
        if os.environ.get("PICTURES"):
            page.evaluate("(s) => document.querySelector(s)?.scrollIntoView({ block: 'center' })", CARD)
            page.screenshot(path=f"{os.environ['PICTURES']}/{name}.png")

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(page.crashed, [])

    def drop(self, page, file):
        with page.expect_file_chooser() as chosen:
            page.click(".hb-drop")
        chosen.value.set_files(file)

    def workshop(self):
        page = self.open("dm-setup", role="dm")
        return page

    def test_in_the_workshop_one_press_makes_it_a_book(self):
        page = self.workshop()
        self.drop(page, self.file())
        self.shows(page, "There is no text in this PDF that can be read. What to do next", CARD)
        self.shows(page, "Read the pages", CARD)
        self.shows(page, "bring a version with real text", CARD)
        self.fits(page)
        self.shot(page, "workshop-1-steps")
        page.click(f"{CARD} button:text-is('Read the pages')")
        page.wait_for_selector("button[aria-label='Open the review of Path of the Kiln']", timeout=30000)
        self.assertEqual(page.locator(CARD).count(), 0, "nothing is left to do")
        self.shot_all(page, "workshop-2-read")

    def shot_all(self, page, name):
        if os.environ.get("PICTURES"):
            page.screenshot(path=f"{os.environ['PICTURES']}/{name}.png")

    def test_it_says_how_far_it_is_and_can_be_stopped(self):
        page = self.workshop()
        self.drop(page, self.file(_scans.scan(pages=6)))
        page.wait_for_selector(f"{CARD} button:text-is('Read the pages')", timeout=30000)
        self.has(True, seconds=1.5)
        page.click(f"{CARD} button:text-is('Read the pages')")
        self.until(page, "() => /Reading page \\d of 6/.test(document.querySelector('.scan-steps')?.innerText || '')", timeout=30)
        self.shot(page, "workshop-3-reading")
        page.click(f"{CARD} button:text-is('Stop')")
        self.shows(page, "You stopped it.", CARD)
        self.shows(page, "Try it again", CARD)

    def test_without_a_program_it_says_how_to_get_one_and_looks_again(self):
        self.has(False)
        page = self.workshop()
        self.drop(page, self.file())
        self.shows(page, "sudo apt install tesseract-ocr", CARD)
        self.fits(page)
        self.shot(page, "workshop-4-none")
        self.none = False
        page.click(f"{CARD} button:text-is('It is installed, look again')")
        self.shows(page, "It uses Tesseract", CARD)

    def test_the_library_lists_what_needs_a_next_step(self):
        self.request("POST", "/api/shelf", raw=_scans.scan(), headers={"Content-Type": "application/pdf", "X-Filename": "kiln.pdf"}, wait=40)
        self.request("POST", "/api/shelf", raw=b"%PDF-1.4\nnothing", headers={"Content-Type": "application/pdf", "X-Filename": "torn.pdf"}, wait=40)
        page = self.workshop()
        page.click("button:text-is('Open library')")
        self.shows(page, "These need a next step", ".hb-library")
        self.shows(page, "torn.pdf This PDF is damaged", ".scan-list")
        self.shot(page, "library-1-list")
        page.click("button[aria-label='See what to do with kiln.pdf']")
        page.click("[data-scan] button:text-is('Read the pages')")
        self.shows(page, "Path of the Kiln", ".hb-library")
        self.until(page, "() => !/kiln.pdf/.test(document.querySelector('.scan-list')?.innerText || '')", timeout=30)
        page.click("button[aria-label='Take torn.pdf off this list']")
        self.until(page, "() => !document.querySelector('.scan-list')", timeout=20)
        self.assertEqual(page.crashed, [])

    def test_on_bring_in_the_steps_stand_under_the_news(self):
        page = self.page(role="dm")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.set_viewport_size({"width": 1366, "height": 768})
        page.goto(f"{self.base}/#dm-screen")
        page.wait_for_selector("main button:visible")
        page.evaluate("() => import('./modes/dm/screen.js').catch(() => null)")
        self.to_board(page)
        page.set_input_files("[data-book-file]", self.file())
        self.shows(page, "What to do next", CARD)
        self.shot(page, "bringin-1-steps")
        page.click(f"{CARD} button:text-is('Read the pages')")
        self.shows(page, "Path of the Kiln", ".strip")
        self.assertEqual(page.crashed, [])

    def to_board(self, page):
        if not page.locator("[data-book-file]").count():
            page.click("button:has-text('Bring in')")
        page.wait_for_selector("[data-book-file]", state="attached")

    def test_a_player_with_a_photo_of_a_sheet_has_ways_on(self):
        self.has(True, says="nothing\n")
        page = self.open("lobby")
        page.set_input_files(".handin input[type=file]", self.file(name="sheet.pdf"))
        self.shows(page, "sheet.pdf is a picture of a sheet. What to do next", ".handin")
        self.fits(page)
        self.shot(page, "handin-1-steps")
        page.click(".handin button:text-is('Fill it in by hand')")
        self.shows(page, "This could not be read", ".handin")

    def test_a_photo_that_can_be_read_goes_straight_on(self):
        page = self.open("lobby")
        page.set_input_files(".handin input[type=file]", self.file(name="sheet.pdf"))
        self.shows(page, "a program read the words in them", ".handin")


if __name__ == "__main__":
    unittest.main()
