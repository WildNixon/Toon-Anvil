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


def made(p):
    from tests.test_pdf_things import read as read_key
    return read_key(p.key())


def named(got, kind):
    return [x.get("title") or x.get("name") for x in got["files"].get(kind, [])]


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class OneClassBooks(unittest.TestCase):
    """How real books of one class are set. Every page here is made up."""
    maxDiff = None

    def sheet(self, seed, **more):
        from tests.pdf_kinds import Sheet
        return Sheet(seed, **{"size": 10, "edge": 60, **more})

    def features(self, p, rows, size=13, says="Starting at {} level, you learn a new way. "):
        from tests.pdfs import nth
        for name, level in rows:
            p.title(name, size)
            p.text((says.format(nth(level)) if level else "") + p.w.rule())

    def test_titles_that_end_in_subclass_and_options_in_two_ranks(self):          # LIB-46, LIB-51
        from tests import pdf_kinds
        p = self.sheet(401, cols=2, size=9.5)
        pdf_kinds.whole_class(p, "Gutter Sage", True)
        p.text("You also learn two wick tricks of your choice, and later one refinement of a trick that you know.")
        p.title("Subclasses", 26)
        for name, rows in (("Reed Walker", [("Soft Step", 3), ("Low Bridge", 6), ("Far Bank", 10)]), ("Kiln Warden", [("Warm Brick", 3), ("Slow Fire", 6), ("Ash Coat", 10)])):
            p.title(f"{name} Subclass", 20)
            p.text(p.w.prose(2))
            self.features(p, rows, 12, "At {} level, you learn a new way. ")
        p.title("Wick Tricks & Refinements", 26)
        p.text(p.w.prose(2))
        for base, needs, more in (("Long Wick", "3rd level", ("Braided Wick", "Twin Wick")), ("Cold Flame", "None", ("Blue Flame", "Still Flame", "Last Flame")),
                                  ("Quiet Smoke", "7th level", ())):
            p.title(base, 12)
            p.italic(f"Base Trick, Prerequisite: {needs}")
            p.text(p.w.rule())
            if more:
                p.title(f"{base} Refinements", 10)
            for name in more:
                p.title(name, 10.5)
                p.italic(f"Prerequisite: {base}")
                p.text(p.w.rule())
        got = made(p)
        self.assertEqual(named(got, "class"), ["Gutter Sage"])
        self.assertEqual([(s["name"], s["class"], [f["level"] for f in s["features"]]) for s in got["files"]["subclasses"]],
                         [("Reed Walker", "gutter sage", [3, 6, 10]), ("Kiln Warden", "gutter sage", [3, 6, 10])])
        self.assertEqual([(x["title"], x["of"], x["class"]) for x in got["files"]["class_options"]], [
            ("Long Wick", "Wick Tricks & Refinements", "gutter sage"), ("Braided Wick", "Long Wick", "gutter sage"), ("Twin Wick", "Long Wick", "gutter sage"),
            ("Cold Flame", "Wick Tricks & Refinements", "gutter sage"), ("Blue Flame", "Cold Flame", "gutter sage"), ("Still Flame", "Cold Flame", "gutter sage"),
            ("Last Flame", "Cold Flame", "gutter sage"), ("Quiet Smoke", "Wick Tricks & Refinements", "gutter sage")])
        self.assertNotIn("Braided Wick", got["files"]["class_options"][0]["text"])

    def one_size(self, p, name="Gutter Sage"):
        """A class whose own title is as large as the titles around it, under the title of the whole PDF."""
        from tests.pdfs import nth
        p.title(f"Weir Pages: The {name} Class and Other Trades", 20)
        p.text("Set down by nobody at all.")
        p.title(name, 19)
        p.text(p.w.prose(3))
        p.title("Keepers of the Drains", 19)
        p.text(p.w.prose(2))
        p.title(f"{name} Class", 19)
        by = {1: "Lamp Oil, Order", 2: "Gifts", 3: "Steady Flame", 5: "Bright Hour", 9: "Carry the Dark"}
        p.rows([("Level", "Bonus", "Features", "Gifts"), *((nth(n), f"+{2 + (n - 1) // 4}", by.get(n, "\u2014"), str(n // 2)) for n in range(1, 21))], (0, 50, 100, 300))
        p.title("Class Features", 15)
        p.text(f"As a {name.lower()}, you gain the following class features:")
        p.title("Hit Points", 13)
        p.field("Hit Dice:", "d8, or what Lamp Oil makes of it")
        p.field("Hit Points at 1st Level:", "8 + your Constitution modifier")
        p.title("Proficiencies", 13)
        p.field("Armor:", "None")
        p.field("Saving Throws:", "Wisdom, Charisma")
        p.field("Skills:", "Choose two from Insight, Medicine and Stealth")
        self.features(p, [("Lamp Oil", 1), ("Steady Flame", 3), ("Bright Hour", 5), ("Carry the Dark", 9)])
        p.title("Gifts", 13)
        p.text("Starting at 2nd level, and at every even level after it, you may take one gift from the list of order gifts. " + p.w.rule())

    def test_a_class_named_by_its_own_title_and_a_table_set_larger_than_a_subclass(self):   # LIB-51
        p = self.sheet(402)
        self.one_size(p)
        p.title("Orders", 19)
        p.text("You choose an order when you take your first level in this class.")
        p.title("Brass Order", 15)
        self.features(p, [("Warm Hands", 1), ("Snuff", 3), ("Second Lamp", 20)])
        p.title("Green Order", 15)
        self.features(p, [("Odd Colour", 1)])
        p.title("Improved Sage Casting", 16)
        p.text("Spell Slots per Spell Level")
        p.rows([("Level", "Known", "1st", "2nd"), *((str(n), str(n + 1), "2", str(n // 3)) for n in (3, 5, 7, 9, 11))], (0, 60, 120, 180))
        self.features(p, [("False Dawn", 20)])
        p.title("Slate Order", 15)
        self.features(p, [("Chalk Mark", 1), ("Wipe Clean", 6), ("Hard Copy", 20)])
        got = made(p)
        self.assertEqual(named(got, "class"), ["Gutter Sage"])
        self.assertEqual([(s["name"], s["class"], [f["name"] for f in s["features"]]) for s in got["files"]["subclasses"]], [
            ("Brass Order", "gutter sage", ["Warm Hands", "Snuff", "Second Lamp"]), ("Green Order", "gutter sage", ["Odd Colour", "False Dawn"]),
            ("Slate Order", "gutter sage", ["Chalk Mark", "Wipe Clean", "Hard Copy"])])
        self.assertIn("Spell Slots per Spell Level", str(got["files"]["subclasses"][1]))

    def test_a_list_whose_entries_ask_for_something_is_no_subclass(self):         # LIB-46
        p = self.sheet(403)
        self.one_size(p)
        p.title("Orders", 19)
        p.text("You choose an order when you take your first level in this class.")
        for name, rows in (("Brass Order", [("Warm Hands", 1), ("Snuff", 3), ("Second Lamp", 20)]), ("Slate Order", [("Chalk Mark", 1), ("Wipe Clean", 3), ("Hard Copy", 20)])):
            p.title(name, 15)
            self.features(p, rows)
        p.title("Order Gifts", 19)
        gifts = (("A Night to Learn", "Brass Order"), ("Deep Lamp (Level 1)", None), ("Deep Lamp (Level 2)", "Deep Lamp (Level 1)"), ("Open Hand", None),
                 ("Slow Reader", "Slate Order, 10th level in gutter sage"), ("Walk Unseen", "Carry the Dark class feature"))
        for name, needs in gifts:
            p.title(name, 15)
            if needs:
                p.text(f"Prerequisite: {needs}")
            p.text(p.w.rule())
        got = made(p)
        self.assertEqual(named(got, "subclasses"), ["Brass Order", "Slate Order"])
        self.assertEqual([(x["title"], x["of"], x["class"]) for x in got["files"]["class_options"]], [(n, "Order Gifts", "gutter sage") for n, _ in gifts])

    def test_pages_that_carry_a_class_on_past_its_last_level(self):               # LIB-44
        from tests.pdfs import nth
        p = self.sheet(404, cols=2, size=9.5)
        p.title("Later Levels", 30, wide=True)
        want = []
        for cls, small, rows in (("Bard", False, [("Every Tune", 21), ("Better Scores", 21), ("Long Echo", 22), ("Last Verse", 25)]),
                                 ("Monk", True, [("Open Road", 21), ("Better Scores", 21), ("Still Water", 24), ("Empty Bowl", 25)])):
            p.next_page()
            p.title(f"Far {cls}", 25)
            if small:
                p.title(f"The {cls}", 12)
            by = {}
            for name, level in rows:
                by[level] = f"{by[level]}, {name}" if level in by else name
            p.rows([("Level", "Bonus", "Features", "Tunes"), *((nth(n), "+7", by.get(n, "\u2014"), str(n - 10)) for n in range(21, 26))], (0, 40, 80, 215))
            want.append((f"Far {cls}", f"Far {cls}", cls.lower(), 21))
            for name, level in rows:
                p.title(name, 16)
                p.text(f"{'When you reach' if level == 21 else 'Beginning at'} {nth(level)} level, you learn a new way. " + p.w.rule())
                want.append((name, f"Far {cls}", cls.lower(), level))
            p.title("Learning the Last Way", 16)
            p.text(p.w.prose(2))
        p.next_page()
        p.title("Far Foes", 25)
        p.text("Few creatures can stand against such heroes. Their saving throws and skills are beyond the common measure. " + p.w.prose(2))
        p.title("Hard Fights", 12)
        p.rows([("Party Level", "Easy", "Hard", "Deadly"), *((str(n), f"CR {n + 5}", f"CR {n + 7}", f"CR {n + 9}") for n in range(21, 31))], (0, 70, 120, 170))
        got = made(p)
        self.assertEqual([(x["title"], x["of"], x["class"], x["level"]) for x in got["files"]["class_options"]], want)
        self.assertEqual((named(got, "subclasses"), named(got, "class")), ([], []))
        self.assertIn("Learning the Last Way", got["files"]["class_options"][4]["text"])
        for page in (got["files"]["class_options"][0], got["files"]["class_options"][5]):      # the table stays with the title of its page
            self.assertIn("| Level | Bonus | Features | Tunes |", page["text"])

    def test_a_class_alone_without_its_table_and_a_hit_die_copied_from_another(self):       # LIB-16
        p = self.sheet(405, size=11)
        p.title("Gutter Sage", 26)
        p.title("Class Features", 20)
        p.text("As a gutter sage, you gain the following class features.")
        p.title("Hit Points", 15)
        p.field("Hit Dice:", "1d8 per rogue level")
        p.field("Hit Points at 1st Level:", "8 + your Constitution modifier")
        p.title("Proficiencies", 14)
        p.field("Armor:", "Light armor")
        p.field("Saving Throws:", "Dexterity, Charisma")
        p.field("Skills:", "Choose four from Insight, Medicine and Stealth")
        p.title("Spellcasting", 18)
        p.text("You have learned to bend the lamp light. See the bard spell list for the spells you can learn. " + p.w.prose(2))
        p.title("Cantrips", 15)
        p.text("You know two cantrips of your choice from the bard spell list.")
        self.features(p, [("Lamp Oil", 1), ("Steady Flame", 2), ("Bright Hour", 3), ("Carry the Dark", 5), ("Unspilled", 9)], 16)
        got = made(p)
        self.assertEqual((named(got, "class"), named(got, "subclasses")), (["Gutter Sage"], []))
        c = got["files"]["class"][0]
        self.assertEqual((c["record"]["hitDie"], c["missing"]), ("d8", ["the table of levels"]))
        for name in ("Spellcasting", "Bright Hour", "Unspilled"):
            self.assertIn(name, c["text"])

    def test_levels_as_titles_are_no_subclasses(self):                            # LIB-16
        p = self.sheet(406, cols=2, size=9)
        p.title("Old Marrow:", 24)
        p.title("Class Features", 24)
        rows = {"ONE": [("Lamp Oil", 0)], "TWO": [("Steady Flame", 2), ("Song of the Drain", 2)], "THREE": [("Bright Hour", 3), ("Mantle of Soot", 3)],
                "FOUR": [("Better Scores", 0)], "FIVE": [("Carry the Dark", 5), ("Brighter Oil", 0)], "SIX": [("Unspilled", 6), ("Mantle of Ash", 6)]}
        for word, feats in rows.items():
            p.title(f"LEVEL {word}", 20)
            self.features(p, feats, 15)
        got = made(p)
        self.assertEqual(named(got, "subclasses"), [])
        self.assertRegex(got["say"], r"^Nothing found in 1 page\. The titles here are levels")
        self.assertIn("Mantle of Soot", str(got["files"]))

    def test_a_list_of_names_is_said_to_be_one(self):                             # LIB-42
        p = self.sheet(407)
        p.text("Every order in print, and where to find it.")
        lists = {"Bard": ("College of Reeds", "College of Soot", "College of Tin"), "Cleric": ("Drain Domain", "Lamp Domain", "Weir Domain", "Wick Domain"),
                 "Monk": ("Way of the Kiln", "Way of the Ferry/Barge")}
        for cls, names in lists.items():
            p.title(f"Open: {cls}", 10)
            for i, name in enumerate(names):
                p.words([(f"{name}{'*' if i == 1 else ''} ({'MB' if i % 2 else 'Marsh Book'} p.{9 + 7 * i})", p.font)])
            p.y -= 8
        got = made(p)
        self.assertEqual(named(got, "subclasses"), [])
        self.assertEqual(got["say"], "Nothing found in 1 page. This is a list of 9 names of subclasses that says where each is printed, with nothing under them, so there is nothing to file.")

    def test_a_spell_whose_level_line_looks_like_a_title_is_no_subclass(self):    # LIB-17
        from tests.pdfs import BOTH
        p = self.sheet(408, size=8.5)
        p.title("Appendix: New Spells", 24)
        for name, line in (("Soot Halo", "8th-level abjuration"), ("Kiln Brand", "5th-level evocation"), ("Wall of Slate", "5th-level evocation")):
            p.title(name, 18)
            p.words([(line, BOTH)])
            p.y -= 4
            for label, text in (("Casting Time", "1 action"), ("Range", "Touch"), ("Components", "V, S"), ("Duration:", "Concentration, up to 1 minute.")):
                p.field(label, text)
            p.y -= 4
            p.text(p.w.rule(), p.w.rule())
        got = made(p)
        self.assertEqual((named(got, "spell"), named(got, "subclasses")), (["Soot Halo", "Kiln Brand", "Wall of Slate"], []))


class TableOfLevels(unittest.TestCase):
    """Which table of a class's text is its table of levels."""

    @staticmethod
    def table(levels, *columns):
        head = "| Level | " + " | ".join(name for name, _ in columns) + " |"
        return "\n".join([head, "|" + "---|" * (len(columns) + 1), *("| " + " | ".join([f"{n}th", *(cell(n) for _, cell in columns)]) + " |" for n in levels)])

    def test_a_class_that_goes_on_past_the_twentieth_level_keeps_its_table(self):
        import pdf_class
        text = "Words.\n\n" + self.table(range(1, 31), ("Bonus", lambda n: f"+{2 + (n - 1) // 4}"), ("Features", lambda n: "Weir Sense"))
        self.assertEqual([r["level"] for r in pdf_class._progression(text)], list(range(1, 31)))

    def test_a_table_that_begins_past_the_twentieth_level_is_none_of_a_class(self):
        import pdf_class
        text = "Words.\n\n" + self.table(range(21, 31), ("Foes", lambda n: str(n * 3)), ("Coin", lambda n: f"{n}00 gp"))
        self.assertEqual(pdf_class._progression(text), [])

    def test_the_table_that_names_the_features_comes_before_a_longer_one_of_slots(self):
        import pdf_class
        own = self.table(range(1, 11), ("Bonus", lambda n: f"+{2 + (n - 1) // 4}"), ("Features", lambda n: "Weir Sense" if n % 2 else "\u2014"))
        slots = self.table(range(1, 21), ("1st", lambda n: "4"), ("2nd", lambda n: "3" if n > 2 else "\u2014"))
        for text in (f"{own}\n\nWords between.\n\n{slots}", f"{slots}\n\nWords between.\n\n{own}"):
            got = pdf_class._progression(text)
            self.assertEqual(len(got), 10)
            self.assertIn("Features", got[0]["cells"])
