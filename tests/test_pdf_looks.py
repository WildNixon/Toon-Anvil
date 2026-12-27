"""What a book draws beside its letters, and what stands where a reader would not look for it.

Each book here is invented and small, and shows one thing: a dot, a shaded table,
a box, a title in an odd place. Every sentence that is looked for is made up."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tests.test_pdf_classes import read
from tests.test_pdf_import import wrong_with
import extras

if not extras.missing(extras.WRITE_PDF):
    from tests.pdfs import BOLD, ITALIC, SANS, SANS_BOLD, Press, _picture, nth, prose, set_out, subclass

ROAD = ("Path of the Kiln", ["Baked Skin", "Glaze", "Crackle", "Fired Heart"])
REED = ("Path of the Reed", ["Bend Low", "Hollow Song", "River Root", "Green Again"])
OWN = [("Steady Hands", 1), ("Salt Sense", 2), ("Long Stride", 5), ("Old Trick", 11)]


def road(p, name=ROAD[0], cls="barbarian", names=ROAD[1], levels=(3, 6, 10, 14), first=None, start="At {}, you learn something new.", seed=3, title=20):
    """One subclass; `first` draws something under its first feature."""
    s = subclass(name, cls, list(zip(names, levels)), paras=1, start=start, seed=seed)
    set_out(p, {**s, "features": s["features"][:1]}, title, 13)
    if first:
        first(p)
    for feat, _, text in s["features"][1:]:
        p.head(feat, 13)
        for t in text:
            p.para(t)
    return s


def shaded(p, rows, widths, x=0, title=None, tall=1):
    """A table as a browser prints it: each second row a tint, cell by cell."""
    p.y -= 6
    if title:
        p.y -= 12
        p.c.setFont(BOLD, 11)
        p.c.drawString(p.x + x, p.y, title)
        p.y -= 4
    for i, row in enumerate(rows):
        cells = [c if isinstance(c, list) else [c] for c in row]
        height = 6 + 11 * max(map(len, cells))
        p.y -= height
        at = p.x + x
        for w, lines in zip(widths, cells):
            if i % 2:
                p.c.setFillGray(0.87)
                p.c.rect(at, p.y, w, height, stroke=0, fill=1)
                p.c.setFillGray(0)
            p.c.setFont(BOLD if i == 0 else SANS, 9)
            for k, t in enumerate(lines):
                p.c.drawString(at + 4, p.y + (height + 11 * len(lines)) / 2 - 9 - 11 * k, t)
            at += w
    p.y -= 10


def box(p, height, grey=0.93, shadow=True):
    """A side box, with the shadow a browser lays under it. Returns where the text goes on under it."""
    p.room(height + 20)
    p.y -= 8
    if shadow:
        p.c.setFillGray(0.7)
        p.c.rect(p.x - 7, p.y - height - 7, p.width + 14, height + 14, stroke=0, fill=1)
    p.c.setFillGray(grey)
    p.c.rect(p.x - 4, p.y - height, p.width + 8, height, stroke=0, fill=1)
    p.c.setFillGray(0)
    return p.y - height - 14


def feats(p, titles, size=12):
    for title, level in titles:
        p.head(title, size)
        p.para(f"At {nth(level)} level, you learn something of it. {prose(p.rand, 1)}")


def whole(p, name="Mariner", own=OWN, subs=(ROAD, REED), levels=(3, 6, 10, 14), over="Mariner Path", size=26, sub=16, leveled=True):
    """One whole class, its table of levels and its subclasses."""
    p.head(name, size, wide=True)
    p.para("They are known from the coast to the hills.")
    p.table([("Level", "Features"), *[(nth(n), ", ".join([t for t, k in own if k == n] + ([over] if n in levels else [])) or "-") for n in range(1, 21)]], at=(0, 50))
    p.head("Hit Points", 12)
    p.para(f"Hit Dice: 1d8 per {name.lower()} level")
    p.para("Hit Points at 1st Level: 8 + your Constitution modifier")
    p.head("Proficiencies", 12)
    p.para("Saving Throws: Wisdom, Charisma")
    p.para("Skills: Choose two from Insight and Medicine")
    feats(p, own)
    p.head(over, 12)
    p.para(f"At {nth(levels[0])} level, you choose one of these. It grants you features at {nth(levels[0])} level, and again at "
           f"{nth(levels[1])}, {nth(levels[2])}, and {nth(levels[3])} level.")
    for title, names in subs:
        p.head(title, sub)
        p.para("They keep the old way.")
        feats(p, list(zip(names, levels)))


def names(record):
    return [f["name"] for f in record["features"]]


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Lines(unittest.TestCase):
    def one(self, p):
        got = read(p.done())[1]["subclasses"]
        self.assertEqual(len(got), 1, [s["name"] for s in got])
        return got[0]

    def test_a_sentence_that_many_pages_begin_with_is_no_running_head(self):
        p = Press(size=11, footer="#")
        for i, title in enumerate(("Kiln", "Reed", "Salt", "Tar", "Mud", "Ash")):
            road(p, f"Path of {title}", names=[f"{title} {w}" for w in ("Start", "Turn", "Hold", "Crown")], seed=i,
                 first=lambda p: (p.para(prose(p.rand, 9)), p.para("There are two ways to use the fire, and you must choose one of"), p.next_page(), p.para("the following two when you finish a rest."), p.para("Both are hot.")))
            for _ in range(9):
                p.para(prose(p.rand, 5))                # so that it stands on fewer than half of the pages
            p.next_page()
        got = read(p.done())[1]["subclasses"]
        self.assertEqual([len(s["features"]) for s in got], [4] * 6)
        for s in got:
            self.assertIn("choose one of the following two when you finish a rest.", s["features"][0]["text"])

    def test_a_chapter_s_name_over_page_after_page_is_a_running_head(self):
        p = Press(size=10, footer="#", edge=50)
        places = ["Marsh", "Kiln", "Reed", "Salt", "Tar", "Mud", "Ash", "Moss"]
        turn = p.next_page

        def head():
            p.y = p.page[1] - 52
            p.c.setFont(BOLD, 14)
            p.c.drawString(p.x, p.y, f"{places[min(7, (p.number - 1) // 4)]} Roads")
            p.y -= 3
        p.next_page = lambda: (turn(), head())
        head()
        want = [subclass(f"Path of {a}", "barbarian", [(f"{a} {w}", n) for w, n in zip(("Start", "Turn", "Hold", "Crown"), (3, 6, 10, 14))], paras=16, seed=i)
                for i, a in enumerate(places)]
        for s in want:
            set_out(p, s, 20, 13)
        got = read(p.done())[1]["subclasses"]
        self.assertEqual([(s["name"], names(s)) for s in got], [(s["name"], [t for t, _, _ in s["features"]]) for s in want])
        for s, w in zip(got, want):
            self.assertEqual([re.sub(r"\s+", " ", f["text"]) for f in s["features"]], [" ".join(text) for _, _, text in w["features"]])

    def test_dots_that_are_drawn_are_a_list(self):
        def dots(p):
            p.para("You choose one of these:")
            for t in ("Your hands grow warm, and what you hold does not burn while you hold it, not even dry straw (or hay)", "You may sleep in the ashes", "Smoke tells you who made it"):
                p.c.circle(p.x + 8, p.y - 0.62 * p.size - 1, 1.5, stroke=0, fill=1)
                p.words([(t, p.font)], indent=16)
        p = Press(cols=2, size=10)
        road(p, first=dots)
        self.assertIn("\n\n- Your hands grow warm, and what you hold does not burn while you hold it, not even dry straw (or hay)\n\n- You may sleep in the ashes\n\n- Smoke tells you who made it",
                      self.one(p)["features"][0]["text"])

    def test_two_lists_of_names_side_by_side_are_read_one_after_the_other(self):
        left, right = ["Amber Fog", "Blue Kettle", "Cold Iron", "Deep Hum of Stones", "Ember Jar", "Fat Hen"], ["Fallen Oak", "Green Lamp", "Hard Rain", "Ink Well and Feather", "Jade Bell", "Knot"]

        def lists(p):
            p.para("These are the names of the kilns:")
            p.y -= 20
            p.c.setFont(BOLD, 12)
            p.c.drawString(p.x, p.y, "1st-Level")
            p.c.drawString(p.x + 120, p.y - 6, "2nd-Level")
            p.y -= 3
            for a, b in zip(left, right):
                p.y -= 13
                p.c.setFont(p.font, p.size)
                p.c.drawString(p.x, p.y, a)
                p.c.drawString(p.x + 120, p.y - 6, b)     # each list with its own lines
            p.y -= 24
        p = Press(cols=2, size=10)
        road(p, first=lists)
        text = self.one(p)["features"][0]["text"]
        self.assertTrue(text.endswith("\n\n".join(["**1st-Level.**", *(f"- {t}" for t in left), "**2nd-Level.**", *(f"- {t}" for t in right)])), text)

    def test_a_word_split_at_its_own_hyphen_keeps_it(self):
        def split(p):
            p.para("A mannered man is sighted at the well, near the iron gate, bound for the hills.")
            for a, b in (("You are a well-", "mannered guest, and near-"), ("sighted, but the iron-", "bound door is hot."), ("The moss-", "grown wall hears you.")):
                for t in (a, b):
                    p.y -= 12
                    p.c.setFont(p.font, p.size)
                    p.c.drawString(p.x, p.y, t)
            p.y -= 6
        p = Press(size=10)
        road(p, first=split)
        text = self.one(p)["features"][0]["text"]
        for t in ("A mannered man", "well-mannered", "near-sighted", "iron-bound", "moss-grown"):
            self.assertIn(t, text)

    def test_a_bold_name_with_no_stop_after_it_begins_its_own_paragraph(self):
        def named(p):
            for name, text in (("Slow Fire", "The wood lasts until morning when you ask it to."), ("Quick Fire", "The wood is gone before you have asked.")):
                p.words([(name, BOLD), (text, p.font)])
                p.y -= 5
        p = Press(cols=2, size=10)
        road(p, first=named)
        self.assertIn("\n\n**Slow Fire.** The wood lasts until morning when you ask it to.\n\n**Quick Fire.** The wood is gone", self.one(p)["features"][0]["text"])

    def test_a_level_with_a_slip_of_the_pen_is_still_a_level(self):
        for start, level in (("At 15h level, you learn something new.", 15), ("At 15 level, you learn something new.", 15)):
            p = Press(cols=2, size=10)
            s = subclass("Path of the Kiln", "barbarian", [("Baked Skin", 3), ("Glaze", 6), ("Crackle", 10)], paras=1)
            set_out(p, s, 20, 13)
            p.head("Fired Heart", 13)
            p.para(f"{start} {prose(p.rand, 1)}")
            got = self.one(p)["features"][-1]
            self.assertEqual((got["name"], got["level"], got.get("levelGuessed")), ("Fired Heart", level, None))

    def test_a_scan_saved_again_by_a_browser_is_still_a_scan(self):
        p = Press(cols=2, size=10, producer="Skia/PDF m120")
        turn = p.next_page
        seed = iter(range(20, 99))

        def picture():
            p.c.drawImage(_picture((next(seed), 60)), 0, 0, 612, 792)
        p.next_page = lambda: (turn(), picture())
        picture()
        for i, title in enumerate(("Kiln", "Reed", "Salt")):
            set_out(p, subclass(f"Path of {title}", "barbarian", [(f"{title} {w}", n) for w, n in zip(("Start", "Turn", "Hold", "Crown"), (3, 6, 10, 14))], seed=i), 20, 13)
            p.next_page()
        report, _ = read(p.done())
        self.assertTrue(report["ocr"])
        self.assertIn("scanned", report["say"])

    def test_paper_that_a_browser_writes_once_more_for_each_page_is_no_scan(self):
        """The same picture under each page, each time under a number of its own in the file."""
        with tempfile.TemporaryDirectory() as td:
            p = Press(cols=2, size=10, producer="Skia/PDF m124")
            turn, data = p.next_page, _picture((40, 60)).fp.getvalue()

            def paper():
                file = Path(td) / f"{p.number}.png"
                file.write_bytes(data)
                p.c.drawImage(str(file), 0, 0, 612, 792)
            p.next_page = lambda: (turn(), paper())
            paper()
            for i, title in enumerate(("Kiln", "Reed", "Salt")):
                if i:
                    p.next_page()                       # none after the last: a page with nothing on its paper is a picture
                set_out(p, subclass(f"Path of {title}", "barbarian", [(f"{title} {w}", n) for w, n in zip(("Start", "Turn", "Hold", "Crown"), (3, 6, 10, 14))], seed=i), 20, 13)
            report, _ = read(p.done())
        self.assertGreater(report["pages"], 2)
        self.assertEqual((report["ocr"], report["scanned"]), (False, 0))
        self.assertNotIn("scanned", report["say"])

    def test_a_piece_of_a_letter_that_is_drawn_as_well_is_no_dot_of_a_list(self):
        """Some print the first letter of a title once as a letter, and its shape in pieces over it."""
        p = Press(cols=2, size=10)
        put = p.c.drawString

        def drawn(x, y, text):
            put(x, y, text)
            if p.c._fontsize > 12:
                p.c.circle(x + 3.2, y + 4, 1.6, stroke=0, fill=1)
        p.c.drawString = drawn
        s = road(p)
        got = self.one(p)
        self.assertEqual((got["name"], names(got)), (s["name"], list(ROAD[1])))

    def test_a_frame_round_half_a_page_does_not_join_its_columns(self):
        p = Press(cols=2, size=9, footer="#")
        turn = p.next_page

        def frame():
            p.c.setStrokeGray(0.6)
            p.c.rect(48, 48, 516, 380, stroke=1, fill=0)
            p.c.setStrokeGray(0)
        p.next_page = lambda: (turn(), frame())
        frame()
        want = []
        for name, cls, levels in (("Path of the Kiln", "barbarian", (3, 6, 10, 14)), ("Circle of Salt", "druid", (2, 6, 10, 14)), ("College of Bells", "bard", (3, 6, 14))):
            want.append(subclass(name, cls, [(f"{name.split()[-1]} {w}", n) for w, n in zip(("Start", "Turn", "Hold", "Crown"), levels)], paras=3))
            set_out(p, want[-1], 18, 12)
        self.assertEqual("\n".join(wrong_with(read(p.done())[1]["subclasses"], want)), "")

    def test_small_titles_in_three_columns_are_no_table(self):
        p = Press(cols=3, size=8, footer="#", edge=36)
        kiln = subclass(*ROAD[:1], "barbarian", list(zip(ROAD[1], (3, 6, 10, 14))), paras=4)
        bells = subclass("College of Bells", "bard", [("Ringing", 3), ("Peal", 6), ("Toll", 14)], paras=5)
        set_out(p, kiln, 18, 11)
        set_out(p, bells, 18, 11)
        self.assertEqual("\n".join(wrong_with(read(p.done())[1]["subclasses"], [kiln, bells])), "")

    def test_a_word_of_thanks_at_the_end_is_not_of_the_last_feature(self):
        p = Press(size=10)
        road(p)
        p.next_page()
        p.head("This document was lovingly created", 12)
        p.para("If you would like to help the people who made the press, send them a goat.")
        self.assertNotRegex(self.one(p)["features"][-1]["text"], "lovingly|goat")


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Tables(unittest.TestCase):
    def first(self, draw, cols=2, **more):
        p = Press(cols=cols, size=10)
        road(p, first=draw, **more)
        got = read(p.done())[1]["subclasses"]
        self.assertEqual(len(got), 1, [s["name"] for s in got])
        self.assertEqual(names(got[0]), list(more.get("names", ROAD[1])))
        return got[0], got[0]["features"][0]["text"]

    def rows(self, text):
        return [[c.strip() for c in line.strip("|").split("|")] for line in text.split("\n") if line.startswith("|") and "---" not in line]

    def test_shaded_cells_give_the_rows_and_the_columns(self):
        rows = [("d4", "Effect", "Time"), ("1", ["Your hands are hot, and", "so is all you touch."], "1 hour"), ("2", "Cold feet.", "1 day"),
                ("3", ["Your steps are loud, and", "every hen in the village", "knows of you."], "1 week"), ("4", "Salt tears.", "2 days")]
        got, text = self.first(lambda p: (p.para("Roll on the table."), shaded(p, rows, (26, 130, 60), title="Kiln Effects"), p.para("Nobody else sees it.")))
        self.assertEqual(self.rows(text), [[" ".join(c) if isinstance(c, list) else c for c in r] for r in rows])
        self.assertIn("\n\n**Kiln Effects.**\n\n|", text)
        self.assertTrue(text.endswith("\n\nNobody else sees it."))
        self.assertEqual(got["rollTables"][0]["die"], "d4")
        self.assertEqual([e["n"] for e in got["rollTables"][0]["entries"]], [1, 2, 3, 4])

    def test_a_narrow_space_sign_in_a_shaded_cell_still_parts_two_words(self):
        """LIB-09: some fonts have a space a fifth of a letter's height wide. It is a space all the same, in a cell as in a line."""
        rows = [("Worth", "What is sold"), ("3 cp", "Wren, vole, or moth"), ("4 cp", "Hen or duck"), ("7 cp", "Newt, toad, or snail"), ("2 sp", "Goose, kid, or lamb")]

        def draw(p):
            p.para("These are sold in the yard.")
            plain = p.c.drawString
            p.c.drawString = lambda x, y, t, **more: plain(x, y, t, wordSpace=-0.9)
            shaded(p, rows, (40, 150), title="Small Beasts")
            p.c.drawString = plain
            p.para("Nobody else sells them.")
        got, text = self.first(draw)
        self.assertEqual(self.rows(text), [list(r) for r in rows])

    def test_the_name_of_a_group_on_a_tinted_cell_of_its_own_is_a_row(self):
        """LIB-55: every second row is tinted, and a row that names a group has its tint under the first cell only.
        The rows over and under such a one are rows of their own, and the group is no part of the heading."""
        rows = [("Ware", "Buy", "Sell"), "Small Lamps", ("Wick lamp", "3 gp", "1 gp"), "Great Lamps", ("Ship lamp", "40 gp", "20 gp"), ("Tower lamp", "90 gp", "45 gp"),
                ("Mirror lamp", "70 gp", "35 gp"), "Odd Lamps", ("Dark lamp", "8 gp", "4 gp"), ("Singing lamp", "12 gp", "6 gp"), ("Lamp of salt", "5 gp", "2 gp")]
        widths = (90, 40, 40)

        def draw(p):
            p.para("These are sold in the yard.")
            p.y -= 6
            for i, row in enumerate(rows):
                p.y -= 13
                at = p.x
                for k, w in enumerate(widths):
                    if i % 2 and (k == 0 or not isinstance(row, str)):
                        p.c.setFillGray(0.87)
                        p.c.rect(at, p.y, w, 13, stroke=0, fill=1)
                        p.c.setFillGray(0)
                    p.c.setFont(BOLD if i == 0 else SANS, 9)
                    if not isinstance(row, str) or k == 0:
                        p.c.drawString(at + 3, p.y + 3.5, row if isinstance(row, str) else row[k])
                    at += w
            p.y -= 10
            p.para("Nobody else sells them.")
        got, text = self.first(draw)
        self.assertEqual(self.rows(text), [[r, "", ""] if isinstance(r, str) else list(r) for r in rows])

    def test_two_shaded_tables_side_by_side_stay_two(self):
        def two(p):
            at = p.y
            shaded(p, [("d4", "Colour"), ("1", "Red"), ("2", "Blue"), ("3", "Grey"), ("4", "None")], (24, 80))
            p.y = at
            shaded(p, [("d4", "Smell"), ("1", "Rust"), ("2", "Rain"), ("3", "Bread"), ("4", "Tar")], (24, 80), x=122)
        got, text = self.first(two)
        self.assertEqual(self.rows(text), [["d4", "Colour"], ["1", "Red"], ["2", "Blue"], ["3", "Grey"], ["4", "None"],
                                           ["d4", "Smell"], ["1", "Rust"], ["2", "Rain"], ["3", "Bread"], ["4", "Tar"]])
        self.assertEqual([(t["die"], t["entries"][3]["text"]) for t in got["rollTables"]], [("d4", "None"), ("d4", "Tar")])

    def test_a_table_that_goes_on_beside_itself_is_one(self):
        rows = [("d6", "Colour", "d6", "Colour"), ("1", "Red", "4", "Black"), ("2", "Blue", "5", "White"), ("3", "Grey", "6", "None")]
        got, text = self.first(lambda p: shaded(p, rows, (24, 80, 24, 80)))
        self.assertEqual(self.rows(text), [["d6", "Colour"], ["1", "Red"], ["2", "Blue"], ["3", "Grey"], ["4", "Black"], ["5", "White"], ["6", "None"]])
        self.assertEqual(got["rollTables"][0]["die"], "d6")

    def test_a_shaded_table_over_both_columns(self):
        rows = [("Level", "Hill", "Marsh", "Shore"), *[(nth(n), f"stone {w}", f"fog {w}", f"salt {w}") for n, w in ((3, "song"), (5, "door"), (7, "bell"), (9, "lamp"))]]
        p = Press(cols=2, size=10)
        road(p)
        p.next_page()
        shaded(p, rows, (50, 150, 150, 150))
        text = read(p.done())[1]["subclasses"][0]["features"][-1]["text"]
        self.assertEqual(self.rows(text), [list(r) for r in rows])

    def test_a_die_s_table_with_nothing_drawn_round_it(self):
        rows = [("1", ["Your hands are hot, and so", "is all that you touch. Straw", "burns at once."]), ("2", ["Cold feet."]),
                ("3", ["Salt tears run down to the", "floor. They stay there."]), ("4", ["You sleep."])]

        def plain(p):
            p.para("Roll on the table.")
            p.y -= 6
            p.c.setFont(BOLD, p.size)
            p.c.drawString(p.x, p.y, "d4      What the kiln does")
            p.c.setFont(p.font, p.size)
            for n, lines in rows:
                p.y -= 6
                p.c.drawString(p.x, p.y - 6 - 6 * len(lines), n)     # at the middle of its row
                for t in lines:
                    p.y -= 12
                    p.c.drawString(p.x + 24, p.y, t)
            p.y -= 14
        got, text = self.first(plain)
        self.assertEqual([e["n"] for e in got["rollTables"][0]["entries"]], [1, 2, 3, 4])
        self.assertEqual(self.rows(text), [["d4", "What the kiln does"], *[[n, " ".join(t)] for n, t in rows]])

    def test_every_number_of_a_die_has_its_line(self):
        rows = [("d100", "Effect"), ("01-20", "Hot hands."), ("21-98", "Cold feet."), ("99-00", "Salt tears.")]
        got, _ = self.first(lambda p: shaded(p, rows, (50, 150)))
        table = got["rollTables"][0]
        self.assertEqual((table["die"], [e["n"] for e in table["entries"]]), ("d100", list(range(1, 101))))
        self.assertEqual([table["entries"][n - 1]["text"] for n in (1, 20, 21, 98, 99, 100)], ["Hot hands."] * 2 + ["Cold feet."] * 2 + ["Salt tears."] * 2)

    def test_only_spells_that_are_given_are_always_prepared(self):
        def spells(head, *rows):
            got, _ = self.first(lambda p: (p.para("These are your spells."), shaded(p, [head, *rows], [230 // len(head)] * len(head))), names=["Kiln Spells", *ROAD[1][1:]])
            return (got["spellTable"] or {}).get("byLevel")
        self.assertEqual(spells(("Cleric Level", "Spells"), ("3rd", "salt song, fog door (warm)"), ("5th", "bell lamp")), {"3": ["salt song", "fog door (warm)"], "5": ["bell lamp"]})
        # Counts, lists to choose from, and a list for each kind are given to nobody.
        self.assertIsNone(spells(("Level", "Spells Known", "Spell Slots"), ("3rd", "3", "2"), ("4th", "4", "3")))
        self.assertIsNone(spells(("Spell Level", "Spells"), ("1st", "salt song, fog door"), ("2nd", "bell lamp")))
        self.assertIsNone(spells(("Level", "Hill Spells", "Marsh Spells"), ("3rd", "salt song", "fog door"), ("5th", "bell lamp", "tar rope")))

    def test_the_note_to_a_star_is_no_list(self):
        rows = [("Cleric Level", "Spells"), ("3rd", "salt song*, fog door"), ("5th", "bell lamp")]
        _, text = self.first(lambda p: (shaded(p, rows, (90, 140)), p.para("*Only when it rains", font=ITALIC)))
        self.assertTrue(text.endswith("\n\n*Only when it rains"), text)


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Boxes(unittest.TestCase):
    def test_a_creature_goes_to_the_feature_that_calls_it_and_a_side_note_to_the_notes(self):
        p = Press(cols=2, size=9, footer="#")
        whole(p, subs=(REED,))
        p.head("Path of the Hen", 16)
        p.para("They keep the old way.")
        p.head("Brass Friend", 12)
        p.para("At 3rd level, you build a hen of brass. It uses the Brass Hen stat block below.")
        p.head("Glaze", 12)
        p.para("At 6th level, you learn something of it.")
        under = box(p, 150)
        p.head("Brass Hen", 14)
        p.para("Tiny construct", font=ITALIC)
        for t in ("Armor Class 13 (brass)", "Hit Points 7 (2d4 + 2)", "Speed 20 ft."):
            p.para(t, after=0)
        p.words([("Ticking.", BOLD), ("Whoever stands beside the hen hears it.", p.font)])
        p.y = under
        p.head("Crackle", 12)
        p.para("At 10th level, you learn something of it.")
        under = box(p, 80)
        p.head("Why a Hen?", 12)
        p.para("The first of them was a cook, and she liked eggs.")
        p.y = under
        p.head("Fired Heart", 12)
        p.para("At 14th level, you learn something of it.")
        got = next(s for s in read(p.done())[1]["subclasses"] if s["name"] == "Path of the Hen")
        self.assertEqual(names(got), ["Brass Friend", "Glaze", "Crackle", "Fired Heart"])
        self.assertRegex(got["features"][0]["text"], r"\*\*Brass Hen\.\*\*[^|]*Armor Class 13[^|]*\*\*Ticking\.\*\* Whoever stands")
        self.assertEqual([f["text"] for f in got["features"][1:]], [f"At {n} level, you learn something of it." for n in ("6th", "10th", "14th")])
        self.assertEqual(got["designNotes"], [{"name": "Why a Hen?", "text": "The first of them was a cook, and she liked eggs."}])

    def test_a_companion_with_hit_dice_makes_no_class_of_a_subclass(self):
        def pet(p):
            p.head("Growing Hound", 11)
            for t in ("Hit Dice: 1d8 per ranger level", "Saving Throws: the hound adds your proficiency bonus.", "Skills: Perception and Survival"):
                p.para(t)
        p = Press(cols=2, size=9, footer="#")
        road(p, "Beast Friend", "ranger", ["Friend Call", "Pack Hunt", "Two as One", "Old Dog"], (3, 7, 11, 15), first=pet)
        road(p, "Circle of Hens", "druid", ["Hen Call", "Warm Nest", "Two Eggs", "Old Hen"], (2, 6, 10, 14), first=pet)
        _, files = read(p.done())
        self.assertNotIn("class", files)
        self.assertEqual([(s["name"], names(s)) for s in files["subclasses"]], [("Beast Friend", ["Friend Call", "Pack Hunt", "Two as One", "Old Dog"]), ("Circle of Hens", ["Hen Call", "Warm Nest", "Two Eggs", "Old Hen"])])


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Chapters(unittest.TestCase):
    def ask(self, p, title, *, level=None):
        p.head(title, 12)
        p.para(f"Prerequisite: {nth(level) + ' level' if level else 'Dexterity 13 or higher'}", font=ITALIC)
        p.para(prose(p.rand, 1))

    def test_feats_and_rules_after_a_class_are_not_its_options(self):
        p = Press(cols=2, size=9, footer="#")
        whole(p, size=30)
        p.head("Feats", 18)
        for t in ("Boat Hand", "Net Thrower", "Tide Reader"):
            self.ask(p, t)
        p.head("Rules of the Sea", 18)
        for t in ("Rowing", "Swimming", "Fishing", "Weather"):
            p.head(t, 12)
            p.para(prose(p.rand, 1))
        _, files = read(p.done())
        self.assertEqual([f["title"] for f in files["feat"]], ["Boat Hand", "Net Thrower", "Tide Reader"])
        self.assertNotIn("class_options", files)
        self.assertEqual([names(s) for s in files["subclasses"]], [ROAD[1], REED[1]])

    def test_subclasses_for_other_classes_after_the_last_class(self):
        p = Press(cols=2, size=9, footer="#")
        whole(p, size=30)
        p.head("More Roads", 20)
        for name, cls, titles, levels in (("College of Bells", "bard", ["Ringing", "Peal", "Toll"], (3, 6, 14)), ("Circle of Salt", "druid", ["Salt Lick", "Brine", "White Shore", "Dead Sea"], (2, 6, 10, 14))):
            set_out(p, subclass(name, cls, list(zip(titles, levels)), paras=1), 18, 12)
        _, files = read(p.done())
        self.assertEqual([(s["name"], s["class"], len(s["features"])) for s in files["subclasses"]],
                         [("Path of the Kiln", "mariner", 4), ("Path of the Reed", "mariner", 4), ("College of Bells", "bard", 3), ("Circle of Salt", "druid", 4)])
        self.assertNotIn("class_options", files)

    def test_a_list_with_a_title_as_large_as_a_subclass_ends_the_subclass(self):
        for own in ([("Pact Magic", 1), ("Pact Boon", 3)], [("Pact Magic", 1), ("Kiln Secrets", 2), ("Pact Boon", 3)]):
            p = Press(cols=2, size=9, footer="#")
            whole(p, "Warlock", own, (("The Kiln Lord", ["Ember Gift", "Heat Haze", "Clay Soul", "Fire It"]), ("The Tide", ["Wet Gift", "Pull", "Deep Soul", "Drown"])), (1, 6, 10, 14), "Otherworldly Patron", 24)
            p.head("Kiln Secrets", 16)
            p.para("They stand in no order at all.")
            for i, t in enumerate(("Mud Sight", "Salt Voice", "Reed Whisper", "Tar Grip")):
                self.ask(p, t, level=5 + 2 * i)
            _, files = read(p.done())
            self.assertEqual([names(s) for s in files["subclasses"]], [["Ember Gift", "Heat Haze", "Clay Soul", "Fire It"], ["Wet Gift", "Pull", "Deep Soul", "Drown"]])
            self.assertEqual([(x["title"], x["class"]) for x in files["class_options"]], [(t, "warlock") for t in ("Mud Sight", "Salt Voice", "Reed Whisper", "Tar Grip")])
            self.assertIn("They stand in no order at all.", files["class"][0]["text"])

    def test_talents_with_their_condition_beside_the_name(self):
        """Lists within a list, the condition in brackets in the title, and one more list among the feats."""
        p = Press(cols=2, size=9, footer="#")
        whole(p, "Dreamer", [("Dream Talents", 1), ("Salt Sense", 2)], (("Dream of Kilns", ROAD[1]), ("Dream of Reeds", REED[1])), over="Dreamer Sleep", size=26)
        p.head("Dream Talents", 20)
        for group, titles in (("Ember Talents", ["Warm Palm", "Red Eye", "Ash Walk"]), ("Water Talents", ["Wet Foot", "Blue Ear", "Rain Call"])):
            p.head(group, 15)
            for i, t in enumerate(titles):
                p.head(f"{t} (Prerequisite: {nth(5 + i)}-level Dreamer)", 11, stay=20)
                p.para("You learn to do it in your sleep.")
        p.next_page()
        p.head("Feats", 26, wide=True)
        for t in ("Boat Hand", "Net Thrower", "Tide Reader"):
            self.ask(p, t)
        p.head("Fusion Talents", 12)
        p.para("These join two of the others.")
        for t in ("Steam", "Mud", "Glass"):
            p.head(f"{t} Dream (Prerequisite: Ember and Water)", 11, stay=20)
            p.para("You wake up tired.")
        self.ask(p, "Well Digger")
        _, files = read(p.done())
        self.assertEqual([(x["title"], x["class"], x["of"]) for x in files["class_options"]],
                         [(t, "dreamer", "Ember Talents") for t in ("Warm Palm", "Red Eye", "Ash Walk")] + [(t, "dreamer", "Water Talents") for t in ("Wet Foot", "Blue Ear", "Rain Call")]
                         + [(f"{t} Dream", "dreamer", "Fusion Talents") for t in ("Steam", "Mud", "Glass")])
        self.assertEqual(files["class_options"][0]["text"], "Prerequisite: 5th-level Dreamer\n\nYou learn to do it in your sleep.")
        self.assertEqual([f["title"] for f in files["feat"]], ["Boat Hand", "Net Thrower", "Tide Reader", "Well Digger"])

    def test_what_stands_in_a_side_note_is_not_a_loose_rule_too(self):
        p = Press(cols=2, size=9, footer="#")
        whole(p)
        under = box(p, 100)
        p.head("Hot... in the End.", 12)
        text = "The kiln breathes on all who stand before it, and does 2d8 fire damage to the straw and to nobody else in the whole village."
        p.para(text)
        p.y = under
        _, files = read(p.done())
        self.assertEqual(files["subclasses"][-1]["designNotes"], [{"name": "Hot... in the End", "text": text}])
        self.assertNotIn("mechanic", files)


if __name__ == "__main__":
    unittest.main()
