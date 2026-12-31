"""The shelf's book detector. Pure and deterministic, per its own docstring."""
from __future__ import annotations

import contextlib
import io
import errno
import tempfile
import unittest
from unittest import mock

from tests._harness import ROOT   # noqa: F401  (puts tools/ on the path)
import extras
import shelf


def pages(*texts, start=1):
    return [(start + i, t) for i, t in enumerate(texts)]


class FilenameRules(unittest.TestCase):
    def test_first_stage_is_the_filename(self):
        for name, want in (("DDAL07-01 A City on the Edge.pdf", "adventures"),
                           ("Plane_Shift_Zendikar.pdf", "settings"),
                           ("Monster Manual.pdf", "bestiaries"),
                           ("Tome of Beasts 2.pdf", "bestiaries"),
                           ("UA_Waterborne.pdf", "options"),
                           ("Unearthed Arcana Bastions.pdf", "options"),
                           ("Players Companion.pdf", "options")):
            cat, conf, why = shelf.detect_book(name, "")
            self.assertEqual(cat, want, name)
            self.assertGreaterEqual(conf, 0.85)
            self.assertTrue(why and "filename" in why[0])

    def test_filename_rule_beats_the_text(self):
        text = "gazetteer the world of the pantheon geography " * 3
        cat, _, _ = shelf.detect_book("Monster Manual.pdf", text)
        self.assertEqual(cat, "bestiaries")


class ContentScoring(unittest.TestCase):
    def test_a_setting_reads_as_a_setting(self):
        text = ("Gazetteer. The world of Ur is old. The pantheon has nine deities. "
                "Its people and their cultures span three nations. Geography.")
        cat, conf, why = shelf.detect_book("book.pdf", text)
        self.assertEqual(cat, "settings")
        self.assertGreater(conf, 0.4)
        self.assertTrue(any("gazetteer" in w for w in why))

    def test_an_adventure_reads_as_an_adventure(self):
        text = ("An adventure for characters of 3rd to 5th level. Read aloud the "
                "boxed text. A one-shot with three encounters. Adventurers League.")
        cat, _, _ = shelf.detect_book("book.pdf", text)
        self.assertEqual(cat, "adventures")

    def test_tabs_for_spaces_do_not_hide_a_phrase(self):
        # Some PDFs encode every space as a tab.
        text = "A\tRat\tQueens\tadventure\tfor\t3rd-level\tcharacters.\tread\taloud\tboxed\ttext"
        cat, _, _ = shelf.detect_book("book.pdf", text)
        self.assertEqual(cat, "adventures")

    def test_honest_unsorted_beats_a_confident_guess(self):
        cat, conf, why = shelf.detect_book("book.pdf", "Some notes about a game.")
        self.assertEqual(cat, "unsorted")
        self.assertEqual(conf, 0.0)
        self.assertTrue(why and "needs >=" in why[0])

    def test_a_tie_is_unsorted(self):
        text = "gazetteer pantheon read-aloud adventure for"
        cat, _, _ = shelf.detect_book("book.pdf", text)
        self.assertEqual(cat, "unsorted")

    def test_signal_counts_saturate(self):
        # A keyword counts at most five times, so a book that says "feats"
        # two hundred times scores exactly like one that says it five times.
        five = shelf.detect_book("book.pdf", "feats " * 5)
        stuffed = shelf.detect_book("book.pdf", "feats " * 200)
        self.assertEqual(five, stuffed)
        self.assertTrue(any("x5" in w for w in stuffed[2]), stuffed[2])


class BestiaryGate(unittest.TestCase):
    STATBLOCK = "Armor Class 12 Hit Points 22 Challenge 1 (200 XP)"

    def test_statblock_density_is_a_bestiary(self):
        cover = pages("Cover", "Contents", "Intro", "Intro", "Intro", "Intro")
        body = pages(*([self.STATBLOCK] * 4), start=7)
        cat, conf, why = shelf.detect_book("book.pdf", cover + body)
        self.assertEqual(cat, "bestiaries")
        self.assertEqual(conf, 0.80)
        self.assertIn("statblock density", why[0])

    def test_cover_matter_does_not_count_as_a_mid_page(self):
        # Four statblock pages, but all before page 7.
        cat, _, _ = shelf.detect_book("book.pdf", pages(*([self.STATBLOCK] * 4)))
        self.assertNotEqual(cat, "bestiaries")

    def test_a_module_with_a_monster_appendix_stays_an_adventure(self):
        adventure = ("An adventure for characters of 1st level. Read aloud. "
                     "Boxed text. Adventurers League. one-shot")
        body = pages(adventure, adventure, "x", "x", "x", "x")
        body += pages(*([self.STATBLOCK] * 4), start=7)
        cat, _, _ = shelf.detect_book("book.pdf", body)
        self.assertEqual(cat, "adventures")


class PageShapes(unittest.TestCase):
    def test_accepts_a_string_a_list_or_pairs(self):
        self.assertEqual(shelf._norm_pages("a"), [(1, "a")])
        self.assertEqual(shelf._norm_pages(["a", "b"]), [(1, "a"), (2, "b")])
        self.assertEqual(shelf._norm_pages([(9, "a"), [10, "b"]]), [(9, "a"), (10, "b")])


@unittest.skipIf(extras.missing((*extras.READ_PDF, *extras.WRITE_PDF)),
                 "it files a real PDF, and the PDF packages are not installed")
class SelfTest(unittest.TestCase):
    def test_thirteen_real_books_and_a_shelf(self):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = shelf.run_selftest()
        self.assertEqual(code, 0, said.getvalue())
        self.assertGreaterEqual(said.getvalue().count("  ok "), 40)


class TheLockOnWindows(unittest.TestCase):
    """Two servers over one folder. The real thing is in tests/test_big_books.py; here the system's part is played."""

    class System:
        LK_NBLCK = 2

        def __init__(self, *answers):
            self.answers, self.asked = list(answers), 0

        def locking(self, fd, mode, size):
            self.asked += 1
            code = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            if code:
                raise OSError(code, "no")

    def wait(self, system, seconds=60.0):
        with tempfile.TemporaryFile() as fh, mock.patch.object(shelf, "LOCK_WAIT", seconds):
            shelf._wait_for(fh, system)
        return system.asked

    def test_it_waits_as_long_as_the_other_has_it(self):
        self.assertEqual(self.wait(self.System(*[errno.EACCES] * 30, 0)), 31)

    def test_a_server_that_hangs_does_not_hold_this_one_for_good(self):
        with self.assertRaises(OSError):
            self.wait(self.System(errno.EACCES), seconds=0.05)

    def test_a_disk_that_knows_no_locks_says_so_at_once(self):
        system = self.System(errno.EINVAL)
        with self.assertRaises(OSError):
            self.wait(system)
        self.assertEqual(system.asked, 1)


if __name__ == "__main__":
    unittest.main()
