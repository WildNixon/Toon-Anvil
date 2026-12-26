"""A book of whole classes: each subclass under its class, and the rest where it belongs."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tests.test_pdf_import import Shelf, flat, inbox_done, serve, wrong_with
import extras
import shelf
import split_pdf

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


def read(data, name="trades.pdf"):
    with tempfile.TemporaryDirectory() as td:
        pdf, out = Path(td) / name, Path(td) / "out"
        pdf.write_bytes(data)
        report = split_pdf.split(pdf, out)
        return report, {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json")}


def letter(ch, x, size=14.0, font="AAAAAA+MrCaps", y=100.0, wide=0.6):
    return {"text": ch, "fontname": font, "size": size, "x0": x, "x1": x + wide * size, "top": y - size, "bottom": y}


def spelled(word, font, x=0.0, dx=0.0, dy=0.0, private=True):
    return [letter(chr(0xF000 + ord(c)) if private else c, x + dx + i * 8.4, font=font, y=100 + dy) for i, c in enumerate(word)]


class Letters(unittest.TestCase):
    def put_right(self, chars):
        import pdf_layout
        pdf_layout.plain_letters(chars)
        return "".join(c["text"] for c in chars)

    def test_a_title_in_private_codes_is_read(self):
        self.assertEqual(self.put_right(spelled("Lantern", "A+MrCaps") + spelled("caf\u00e9", "A+MrCaps", x=90)), "Lanterncaf\u00e9")

    def test_a_shadow_is_one_title(self):
        chars = spelled("Hollow", "A+MrCaps") + spelled("Hollow", "A+MrCaps", dx=0.7, dy=0.7)
        self.assertEqual(self.put_right(chars), "Hollow")
        self.assertTrue(all(c["twice"] for c in chars))
        # Straight under its letter it may hang lower.
        self.assertEqual(self.put_right(spelled("Actions", "Sans", private=False) + spelled("Actions", "Sans", dy=2.5, private=False)), "Actions")

    def test_a_font_of_symbols_is_left_alone(self):
        for font in ("A+Wingdings-Regular", "ABCDEF+SymbolMT"):
            word = spelled("Lantern", font)
            was = [c["text"] for c in word]
            self.assertEqual(self.put_right(word), "".join(was), font)
        # Bullets of a font with no telling name spell nothing.
        dots = [letter("\uf0b7", 0, font="A+Odd", y=100 + 20 * i) for i in range(9)] + [letter("\uf06c", 0, font="A+Odd", y=400 + 20 * i) for i in range(9)]
        was = "".join(c["text"] for c in dots)
        self.assertEqual(self.put_right(dots), was)


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class WholeClasses(unittest.TestCase):
    def wholly_right(self, data, want):
        report, files = read(data)
        self.assertEqual("\n".join(wrong_with(files.get("subclasses", []), want["subclasses"])), "")
        self.assertEqual([c["title"] for c in files["class"]], [t[0] for t in pdfs.TRADES])
        self.assertEqual([(x["title"], x["class"], flat(x["text"])) for x in files["class_options"]], [(t, c, flat(x)) for t, c, x in want["options"]])
        self.assertEqual([(x["title"], flat(x["text"])) for x in files["feat"]], [(t, flat(x)) for t, x in want["feats"]])
        for s in files["subclasses"]:
            self.assertEqual(s["pages"][0], want["pages"][s["name"]], s["name"])
        return report, files

    def test_with_nothing_but_the_pages_themselves(self):
        report, files = self.wholly_right(*pdfs.whole_classes(plain=True))
        self.assertIsNone(report["contents"])
        self.assertIn("8 subclasses", report["say"])
        self.assertIn("3 whole classes; 7 class options; 3 feats", report["say"])
        # What stands before the subclasses is the class, and it is not lost.
        self.assertIn("Second Wind of Work", files["class"][1]["text"])
        self.assertNotIn("Clockhand", files["class"][1]["text"])

    def test_with_a_page_of_contents(self):
        report, _ = self.wholly_right(*pdfs.whole_classes(contents=True, plain=True))
        self.assertEqual([report["contents"][k] for k in ("listed", "same", "missed", "extra", "other")], [8, 8, [], [], []])

    def test_with_the_outline_of_the_pdf(self):
        report, _ = self.wholly_right(*pdfs.whole_classes(outline=True, plain=True))
        self.assertEqual([report["contents"][k] for k in ("listed", "same", "missed", "extra", "other")], [8, 8, [], [], []])

    def test_a_browser_s_book_with_private_titles_and_paper_under_it(self):
        report, _ = self.wholly_right(*pdfs.whole_classes(contents=True, paper=True))
        self.assertEqual((report["ocr"], report["scanned"]), (False, 0))
        self.assertNotIn("scanned", report["say"])

    def test_a_creature_among_the_features_ends_where_its_box_ends(self):
        data, want = pdfs.whole_classes(plain=True, hen=True)
        _, files = read(data)
        self.assertEqual([m["title"] for m in files["monster"]], ["Clockwork Hen"])
        text = files["monster"][0]["text"]
        self.assertIn("\nHit Points 7 (2d4 + 2)\n", text)
        self.assertTrue(text.rstrip().endswith("Hit: 1 piercing damage."), text)
        got = files["subclasses"]
        self.assertEqual([s["name"] for s in got], [s["name"] for s in want["subclasses"]])
        at = [s["name"] for s in got].index("Clockhand")
        self.assertEqual([f["name"] for f in got[at]["features"]], ["Wound Spring", "Second Tick", "Escapement", "Noon"])
        self.assertEqual("\n".join(wrong_with(got[:at] + got[at + 1:], want["subclasses"][:at] + want["subclasses"][at + 1:])), "")

    def test_classes_in_the_words_of_the_new_rules(self):
        """"Core Weaver Traits" and "Weaver Class Features" are the class, and "Weaver Subclasses" is no subclass, wherever it stands."""
        for how in ({}, {"same": True}, {"one": True}, {"at_end": True}, {"same": True, "at_end": True}):
            with self.subTest(**how):
                data, want = pdfs.new_classes(**how)
                _, files = read(data)
                self.assertEqual([(s["name"], s["class"], [f["name"] for f in s["features"]]) for s in files["subclasses"]], want)
                self.assertEqual([[f["level"] for f in s["features"]] for s in files["subclasses"]], [[3, 6, 11, 17]] * len(want))
                self.assertEqual([c["title"] for c in files["class"]], ["Weaver", "Miller", "Smith", *(["Cooper"] if how.get("one") else [])])
                for c in files["class"]:
                    self.assertIn("Extra Attack", c["text"])
                    self.assertNotIn("Threaded Step", c["text"])

    def test_compare_says_what_is_missing_what_is_extra_and_what_is_elsewhere(self):
        data, _ = pdfs.whole_classes(contents=True, plain=True, leave_out=("Glass Eater",), wrong=[("Way of the Lost Page", "Way of Tin")])
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "trades.pdf"
            pdf.write_bytes(data)
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["split_pdf.py", "--compare", str(pdf)]), mock.patch.object(split_pdf, "OUT_ROOT", Path(td) / "library"), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(split_pdf.main(), 0)
            self.assertFalse((Path(td) / "library").exists())       # it looks, and changes nothing
        said = out.getvalue()
        self.assertIn("The contents list 8 subclasses. 7 found under the class it is listed under.", said)
        self.assertRegex(said, r"Listed, but not found: 1\n    Way of the Lost Page, monk \(page \d+\)")
        self.assertRegex(said, r"Found, but not listed: 1\n    Glass Eater, tinker \(page \d+\)")

    def test_compare_of_what_was_filed_under_another_class(self):
        import pdf_chapters
        contents = [{"title": t, "page": n, "depth": d} for n, (t, d) in enumerate([("Monk", 0), ("Way of the Loom", 1), ("The Bard", 0), ("College of Chalck", 1), ("Class Features", 1)])]
        subs = [{"name": "Way of the Loom", "class": "bard", "pages": [4, 5]}, {"name": "College of Chalk", "class": "bard", "pages": [9, 9]}]
        got = pdf_chapters.compare(contents, subs)
        self.assertEqual(got, {"listed": 2, "same": 1, "missed": [], "extra": [], "other": [{"name": "Way of the Loom", "class": "bard", "page": 4, "listed": "monk"}]})
        self.assertIsNone(pdf_chapters.compare([], subs))


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Pages(unittest.TestCase):
    def test_a_title_that_many_pages_begin_with_is_no_running_head(self):
        data, want = pdfs.titles_at_the_head()
        self.assertEqual("\n".join(wrong_with(read(data)[1]["subclasses"], want)), "")

    def test_a_short_cell_at_the_middle_of_a_tall_one_is_of_its_row(self):
        data, want, rows = pdfs.two_tables()
        got = read(data)[1]["subclasses"][0]
        self.assertEqual([f["name"] for f in got["features"]], [t for t, _, _ in want["features"]])
        for n, text in rows:
            self.assertRegex(got["features"][0]["text"], rf"(?m)^\| {n} \| {text} \|$")
        self.assertNotIn("edge of the paper", got["extractionWarning"] or "")

    def test_words_that_run_off_the_paper_are_told(self):
        data, _, _ = pdfs.two_tables(cut=True)
        self.assertIn("On page 1 some words run off the edge of the paper", read(data)[1]["subclasses"][0]["extractionWarning"])


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class ReadAgain(Shelf):
    def test_a_book_of_the_reader_before_is_read_again_and_what_a_person_did_stays(self):
        data, want = pdfs.whole_classes(plain=True)
        got = self.drop(data, "Small Trades.pdf").body
        folder = serve.EXTRACTED / got["document"]
        subs = json.loads((folder / "subclasses.json").read_text(encoding="utf-8"))
        self.assertEqual({s["source"]["document"] for s in subs}, {folder.name}, "by it the app tells this book's from another's")
        self.assertEqual(len({s["id"] for s in subs}), len(subs))
        digest = next(iter(shelf.read_manifest(serve._shelf_paths())["processed"]))
        self.assertEqual(self.post("/api/shelf/refile", {"hash": digest, "category": "unsorted"}).status, 200)

        # As the reader before this one left it: a wrong name, which somebody then put right by hand.
        report = json.loads((folder / "_report.json").read_text(encoding="utf-8"))
        report["splitter"] = 2
        report["subclasses"] = report["subclasses"][:1]
        (folder / "_report.json").write_text(json.dumps(report), encoding="utf-8")
        mine = json.dumps([{"id": "x", "name": "Put right by hand", "class": "monk", "features": []}])
        (folder / "subclasses.json").write_text(mine, encoding="utf-8")
        (folder / "notes.txt").write_text("page 4 is the good one", encoding="utf-8")
        later = time.time() + 60
        os.utime(folder / "subclasses.json", (later, later))

        # Opening one of its files is what reads a book again.
        now = self.get(quote(f"/library/extracted/{got['document']}/subclasses.json")).body
        inbox_done()
        self.assertEqual("\n".join(wrong_with(now, want["subclasses"])), "")
        self.assertEqual(shelf.report_of(folder)["splitter"], split_pdf.VERSION)
        self.assertEqual((folder / "before" / "subclasses.json").read_text(encoding="utf-8"), mine)
        self.assertEqual((folder / "notes.txt").read_text(encoding="utf-8"), "page 4 is the good one")
        entry = shelf.read_manifest(serve._shelf_paths())["processed"][digest]
        self.assertEqual((entry["category"], entry["evidence"], entry["outputDir"]), ("unsorted", ["refiled by hand"], str(folder)))
        self.assertTrue(Path(entry["shelfPath"]).is_file())
        self.assertFalse(self.get("/api/library").body["documents"][0]["stale"])


if __name__ == "__main__":
    unittest.main()
