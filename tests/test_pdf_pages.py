"""The pages of a book and their letters: which are pictures, what the letters are,
in what order the lines come, and that no word is lost without a word about it.

LIB-01 to LIB-09 of docs/ACTION-PLAN-LIBRARY.md. Each book here is invented and small."""
from __future__ import annotations

import json
import random
import re
import unittest
from unittest import mock

from tests.test_pdf_classes import letter, read
import extras

if not extras.missing(extras.WRITE_PDF):
    from reportlab.lib.utils import ImageReader

    from tests import pdf_kinds
    from tests.pdfs import BOLD, SANS, Press, _picture, prose, set_out, subclass

SITE = "Found on the pages of a site called books dot invalid, which keeps old books for all who like to look at them"
ROAD = ("Path of the Kiln", "barbarian", [("Baked Skin", 3), ("Glaze", 6), ("Crackle", 10), ("Fired Heart", 14)])


def scan(seed):
    """A picture of its own for each page."""
    import io                                                                       # noqa: PLC0415
    from PIL import Image                                                           # noqa: PLC0415
    rand, out = random.Random(seed), io.BytesIO()
    im = Image.new("L", (40, 50), 230)
    im.putdata([rand.randrange(200, 255) for _ in range(2000)])
    im.save(out, "PNG")
    return ImageReader(io.BytesIO(out.getvalue()))


def lay(p, seed=1, pieces=1):
    """A picture over the whole page, in one piece or in strips."""
    for n in range(pieces):
        p.c.drawImage(scan(seed * 100 + n), 0, 792 / pieces * n, 612, 792 / pieces)


def stamp(p, text=SITE, y=10):
    p.c.setFont(SANS, 7)
    p.c.drawString(60, y, text)


def everything(files):
    return json.dumps({k: v for k, v in files.items() if k != "_report"}, ensure_ascii=False)


def rest(files):
    return "\n".join(f"{x['title']}\n{x['text']}" for x in files.get("unclassified", []))


def road(p):
    s = subclass(*ROAD, paras=1)
    set_out(p, s)
    return s


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Pictures(unittest.TestCase):
    """LIB-01 and LIB-02."""

    def test_a_scan_with_a_site_s_line_on_each_page_is_pictures(self):
        for what, seed, pieces in (("a picture for each page", lambda n: n, 1), ("one picture for all", lambda n: 1, 1), ("each picture in strips", lambda n: n, 7)):
            with self.subTest(what):
                p = Press()
                for n in range(1, 5):
                    lay(p, seed(n), pieces)
                    stamp(p)
                    if n < 4:
                        p.c.showPage()
                report, files = read(p.done())
                self.assertEqual((report["scanned"], report["why"], report["unread"]), (4, "scan", [1, 2, 3, 4]))
                self.assertIn("every page of this PDF is a picture", report["say"])
                self.assertFalse(report["ocr"])

    def test_text_on_drawn_paper_is_no_scan(self):
        p = Press(size=11)
        furnish = p.furnish
        p.furnish = lambda: (lay(p), furnish())
        lay(p)
        road(p)
        p.para(prose(p.rand, 20))
        p.next_page()
        p.head("The Lower Kilns", 30)               # a page with the title of a part, on the same paper
        p.next_page()
        p.para(prose(p.rand, 4))
        report, files = read(p.done())
        self.assertEqual((report["scanned"], report["titled"], report["ocr"]), (0, [], False))
        self.assertEqual([s["name"] for s in files["subclasses"]], [ROAD[0]])
        self.assertIn("The Lower Kilns", everything(files))
        self.assertNotIn("picture", report["say"])

    def test_a_few_real_words_over_a_picture_are_kept_and_the_page_is_named(self):
        p = Press(size=11)
        road(p)
        for n, title in enumerate(("Part Two: Ash", "Map of the Salt Vale"), 2):
            p.next_page()
            lay(p, n)
            p.head(title, 26)
        for n in (4, 5, 7):
            p.next_page()
            if n == 7:
                p.para(prose(p.rand, 12))
                p.next_page()
            lay(p, n)
            stamp(p)
        report, files = read(p.done())
        self.assertIn("Part Two: Ash", rest(files))
        self.assertIn("Map of the Salt Vale", rest(files))
        self.assertEqual((report["titled"], report["unread"]), ([2, 3], [4, 5, 7]))
        self.assertIn("3 pages are only pictures, and could not be read. They are pages 4, 5 and 7.", report["say"])
        self.assertIn("On pages 2 and 3 only a few words stand over a picture.", report["say"])
        self.assertFalse(report["ocr"])

    def test_a_picture_on_half_a_page_with_only_its_caption_is_named(self):
        """LIB-02: a block that is a picture, and under it who drew it. Nothing else is on the page."""
        p = Press(size=11)
        road(p)
        p.next_page()
        p.c.drawImage(scan(31), 40, 310, 260, 440)
        p.c.drawImage(scan(33), 320, 40, 270, 420)
        p.c.setFont(SANS, 10)
        p.c.drawString(60, 290, "Drawn by a lamplighter")
        p.next_page()
        p.para(prose(p.rand, 12))
        p.c.drawImage(scan(32), 320, 100, 240, 300)                                 # a picture beside a page of words is nothing to speak of
        report, files = read(p.done())
        self.assertEqual((report["titled"], report["unread"]), ([2], []))
        self.assertIn("Drawn by a lamplighter", everything(files))

    def test_a_name_s_line_on_a_scan_goes_nowhere(self):
        p = Press()
        for n in (1, 2):
            lay(p, n)
            stamp(p, "Licensed to Rowan Example, order 1234567")
            p.c.showPage()
        lay(p, 3)
        report, files = read(p.done())
        self.assertEqual(report["why"], "scan")
        self.assertNotIn("Rowan", json.dumps([report, files]))


class Codes(unittest.TestCase):
    """LIB-03, on letters alone."""

    def setUp(self):
        if extras.missing(extras.READ_PDF):
            self.skipTest("the PDF packages are not installed")
        import pdf_layout                                                           # noqa: PLC0415
        self.layout = pdf_layout

    def put(self, text, code, font="AAAAAA+Odd", y=100.0):
        out, x = [], 0.0
        for ch in text:
            if ch != " ":
                out.append(letter(code(ch), x, font=font, y=y))
            x += 8.4
        return out

    def read(self, chars, proved=None):
        self.layout.plain_letters(chars, proved)
        return "".join(c["text"] for c in chars)

    def test_the_order_of_a_truetype_font(self):
        said = "The baker of the old mill gives you a loaf and a lamp"
        self.assertEqual(self.read(self.put(said, lambda c: f"(cid:{ord(c) - 29})")), said.replace(" ", ""))
        # Any other order says nothing, and is not guessed at.
        odd = self.put(said, lambda c: f"(cid:{ord(c) * 7 % 90 + 3})")
        was = "".join(c["text"] for c in odd)
        self.assertEqual(self.read(odd), was)

    def test_what_one_page_shows_holds_for_the_next(self):
        proved = {}
        self.read(self.put("Kiln Keeper", lambda c: chr(0xF000 + ord(c))), proved)
        self.assertEqual(self.read(self.put("Caf\u00e9", lambda c: chr(0xF000 + ord(c))), proved), "Caf\u00e9")
        self.assertEqual(self.read(self.put("2016", lambda c: chr(0xF000 + ord(c))), proved), "2016")

    def test_old_small_capitals_and_figures(self):
        code = lambda c: chr(0xF761 + ord(c) - 97) if c.islower() else chr(0xF730 + int(c)) if c.isdigit() else c        # noqa: E731
        self.assertEqual(self.read(self.put("Hit Points 27", code)), "HitPoints27")

    def test_signs_of_the_symbol_fonts(self):
        self.assertEqual([self.layout._sign(t, f) for t, f in (("\uf0b7", "ABCDEF+SymbolMT"), ("\uf0a7", "Wingdings-Regular"), ("\uf0b3", "Symbol"), ("\uf045", "Wingdings2"), ("\ue123", "Bembo"), ("(cid:9)", "Bembo"), ("x", "Bembo"))],
                         ["\u2022", "\u25aa", "\u2265", "", "\ufffd", "\ufffd", "x"])


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Letters(unittest.TestCase):
    """LIB-03 on pages, LIB-07 and LIB-08."""

    def test_letters_nobody_can_tell_are_counted_and_never_kept_as_if_right(self):
        p = Press(size=11)
        road(p)
        p.next_page()
        p.para(prose(p.rand, 6))
        p.words([("The door says", p.font), ("qzx", "Courier"), ("and is shut.", p.font)])
        p.next_page()
        p.head("The Lost Page", 16)
        p.para(prose(p.rand, 6), font="Courier")
        codes = {chr(n): chr(0xE200 + (n * 37) % 120) for n in range(33, 127)}
        report, files = read(pdf_kinds.manner(p.done(), {"Courier": ("AAAAAA+Rune", codes)}))
        self.assertEqual((report["lostLetters"], report["garbled"], report["scanned"]), ({"count": 3, "pages": [2]}, [3], 0))
        self.assertIn("The door says \ufffd\ufffd\ufffd and is shut.", everything(files))
        self.assertIn("The Lost Page", rest(files))
        self.assertFalse(re.search("[\ue000-\uf8ff]", everything(files)))
        self.assertIn("3 letters on page 2 could not be told", report["say"])
        self.assertIn("The letters on page 3 are kept in a way", report["say"])

    def test_two_letters_joined_into_one_shape_without_a_code(self):
        """LIB-03: "ti", "tt" and "ft" are one shape each in some fonts, and the PDF does not say which letters they are.
        Words that everybody knows tell it, and then the shape is those letters wherever it stands."""
        ti, tt, ft, odd = "\u00a4", "\u00ae", "\u00b6", "\u00a5"
        p = Press(size=10)
        p.head("The Lamp Trade", 16)
        said = ("As an ac{ti}on you can light a lamp un{ti}l the end of your next turn. You can do so a number of {ti}mes equal to your bonus. "
                "Each addi{ti}onal lamp gives a bonus to Wisdom (Percep{ti}on) checks and to your celes{ti}al no{ti}ons. "
                "When you a{tt}ack with a lamp, the a{tt}ack is be{tt}er by a li{tt}le, and the wick may scu{tt}le off. "
                "A{ft}er a long rest the lamp is le{ft} as it was, and you can shi{ft} its light o{ft}en and swi{ft}ly a{ft}. The sign {odd} is on its foot.")
        p.para(said.format(ti=ti, tt=tt, ft=ft, odd=odd))
        p.next_page()
        p.head("More of It", 16)
        p.para("The lamplighters take no{ti}ce of a gli{tt}ering dri{ft} of sparks.".format(ti=ti, tt=tt, ft=ft))
        report, files = read(pdf_kinds.manner(p.done(), {"Times-Roman": ("AAAAAA+Joined", dict.fromkeys((ti, tt, ft, odd), "\ufffd"))}))
        text = re.sub(r"\s+", " ", everything(files))
        for word in ("action", "until", "times", "additional", "Perception", "celestial notions", "attack", "better", "little", "scuttle", "After", "left", "shift", "often", "swiftly aft",
                     "notice of a glittering drift of sparks"):
            self.assertIn(word, text)
        self.assertIn("The sign \ufffd is on its foot", text)
        self.assertEqual(report["lostLetters"], {"count": 1, "pages": [1]})

    def test_a_shape_that_no_known_word_proves_stays_untold(self):
        """Two words are not enough to say which letters a shape is, and words nobody knows are none."""
        p = Press(size=10)
        p.head("The Lamp Trade", 16)
        p.para("The zor\u00a4ks of the lamp are many, and each bla\u00a4nd has a gro\u00a4m of its own. Nobody can say what a \u00a4 is. One ac\u00a4on is not enough.")
        report, files = read(pdf_kinds.manner(p.done(), {"Times-Roman": ("AAAAAA+Joined", {"\u00a4": "\ufffd"})}))
        text = re.sub(r"\s+", " ", everything(files))
        self.assertIn("zor\ufffdks", text)
        self.assertIn("ac\ufffdon", text)
        self.assertEqual(report["lostLetters"]["count"], 5)
        self.assertFalse(re.search("[\U000f0000-\U000ffffd]", text))

    def test_a_book_of_such_letters_is_refused_in_words_that_say_why(self):
        p = Press(size=11, font="Courier")
        p.para(prose(p.rand, 6))
        codes = {chr(n): chr(0xE200 + (n * 37) % 120) for n in range(33, 127)}
        report, files = read(pdf_kinds.manner(p.done(), {"Courier": ("AAAAAA+Rune", codes)}))
        self.assertEqual(report["why"], "scan")
        self.assertIn("does not say which letters they are", report["say"])
        self.assertNotIn("picture", report["say"])

    def test_words_on_their_side_are_read_whichever_way_they_lie(self):
        for angle in (90, 270, 180, 45):
            with self.subTest(angle):
                p = Press(size=11)
                road(p)
                p.next_page()
                p.c.saveState()
                p.c.translate(306, 396)
                p.c.rotate(angle)
                p.c.setFont(BOLD, 14)
                p.c.drawString(-150, 60, "Tolls of the Nine Weirs")
                p.c.setFont(p.font, 10)
                for i, row in enumerate(("A loaded wagon pays two silver", "A rider with one horse pays nothing", "A herd of goats pays by the head")):
                    p.c.drawString(-150, 40 - 14 * i, row)
                p.c.restoreState()
                _, files = read(p.done())
                self.assertRegex(rest(files), r"Tolls of the Nine Weirs\nA loaded wagon pays two silver\s+A rider with one horse pays nothing\s+A herd of goats pays by the head")

    def test_a_name_on_the_outer_edge_of_each_page_is_a_running_title(self):
        p = Press(size=11)
        was = p.furnish

        def tab():
            p.c.saveState()
            p.c.translate(600, 400)
            p.c.rotate(90)
            p.c.setFont(BOLD, 12)
            p.c.drawString(0, 0, "Kiln Folk")
            p.c.restoreState()
            was()
        p.furnish = tab
        tab()
        s = road(p)
        for _ in range(3):
            p.next_page()
            p.para(prose(p.rand, 8))
        _, files = read(p.done())
        self.assertEqual([f["name"] for f in files["subclasses"][0]["features"]], [t for t, _, _ in s["features"]])
        self.assertEqual(everything(files).count("Kiln Folk"), 1)

    def test_a_map_with_a_short_title_keeps_it(self):
        p = Press(size=11)
        road(p)
        p.next_page()
        p.head("Salt Mill", 20)
        for i in range(120):
            p.c.circle(100 + 3 * i, 300, 40)
        report, files = read(p.done())
        self.assertIn("Salt Mill", rest(files))
        self.assertEqual(report["scanned"], 0)

    def test_what_is_typed_into_a_form_is_read_beside_its_label(self):
        p = Press(size=11)
        p.head("Notes for the Table", 18)
        for i, (label, said) in enumerate((("Name of the inn", "The Crooked Kettle"), ("Who keeps it", "Two sisters and a goat"))):
            p.c.setFont(SANS, 9)
            p.c.drawString(60, 600 - 40 * i, label)
            p.c.acroForm.textfield(name=f"f{i}", value=said, x=180, y=595 - 40 * i, width=250, height=18, fontSize=10)
        _, files = read(p.done())
        self.assertIn("Name of the inn | The Crooked Kettle", rest(files))
        self.assertIn("Who keeps it | Two sisters and a goat", rest(files))


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Order(unittest.TestCase):
    """LIB-04, LIB-05, LIB-06 and LIB-09."""

    def test_a_table_over_the_whole_page_is_not_cut_into_columns(self):
        p = Press(size=11, edge=72)
        p.table([("d12", "What you meet", "Where"), *((str(i), f"{i} grey geese in a row", f"at mile stone {i}") for i in range(1, 13))], at=(0, 60, 260))
        _, files = read(p.done())
        self.assertIn("| 7 | 7 grey geese in a row | at mile stone 7 |", everything(files))

    def test_words_broken_at_a_line_s_end_are_whole_and_a_real_hyphen_stays(self):
        p = Press(size=11)
        p.head("The Vale", 18)
        p.para("The hollow remembers the mountain, and a well-kept lantern is never cold. The hollow is old.")
        for t in ("The people of the hol-", "low light a well-", "kept lantern each night, and the moun-", "tain hears of it. A wagon is thir-", "ty paces long."):
            p.y -= 13
            p.c.setFont(p.font, p.size)
            p.c.drawString(p.x, p.y, t)
        _, files = read(p.done())
        self.assertIn("The people of the hollow light a well-kept lantern each night, and the mountain hears of it. A wagon is thirty paces long.",
                      re.sub(r"\s+", " ", rest(files)))

    def test_a_hyphen_written_as_three_signs_is_one(self):
        p = Press(size=11, font="Courier")
        p.head("The Vale", 18)
        for t in ("The bell is a far~off thing of a well~", "kept house, and a half~hour is long there."):
            p.y -= 13
            p.c.setFont(p.font, p.size)
            p.c.drawString(p.x, p.y, t.replace("~", "-\u00ac\u00a6"))
        _, files = read(pdf_kinds.manner(p.done(), {"Courier": ("AAAAAA+Mono", {"\u00ac": "\u00ad", "\u00a6": "\u2010"})}))
        self.assertIn("a far-off thing of a well-kept house, and a half-hour is long there.", rest(files))

    def test_one_drawn_hyphen_that_stands_for_four_signs_is_one(self):
        p = Press(size=11, font="Courier")
        p.head("The Vale", 18)
        p.para("The bell is a far~off thing, and a half~hour is long there.".replace("~", "\u00ac"))
        _, files = read(pdf_kinds.manner(p.done(), {"Courier": ("AAAAAA+Mono", {"\u00ac": "-\u00ad\u2010\u2011"})}))
        self.assertIn("a far-off thing, and a half-hour is long there.", re.sub(r"\s+", " ", rest(files)))

    def test_every_title_is_kept(self):
        p, said = Press(cols=2, size=10, footer="#"), pdf_kinds.Words(5)
        p.head("The Yard, and What Its People Say of It", 22, wide=True)       # over both columns
        for part in ("Ash", "Salt", "Reed", "Tar"):
            p.head("Rumours", 15)                                              # the same title at the head of four pages
            p.para(f"In the {part} quarter they say much. {said.prose(60)}")
            p.next_page()
        p.head("Last", 15)
        _, files = read(p.done())
        for title in ("The Yard, and What Its People Say of It", "Rumours", "Last"):
            self.assertIn(title, everything(files))

    def test_what_no_list_has_stands_in_the_rest_once(self):
        p = Press(cols=2, size=10)
        s = road(p)
        p.next_page()
        p.head("On the Weather", 20)
        said = "A character of 5th level or higher does not mind the rain, and the goats never did."
        p.para(said)
        p.head("Ends", 12)
        _, files = read(p.done())
        self.assertEqual(rest(files).count(said), 1)
        self.assertIn("On the Weather", rest(files))
        self.assertIn("Ends", rest(files))
        # What the subclass has is not there a second time.
        for _, _, text in s["features"]:
            self.assertNotIn(text[0][-60:], rest(files))

    def test_an_entry_claims_no_line_of_a_page_far_from_it(self):
        p = Press(size=11)
        s, said = road(p), pdf_kinds.Words(7)
        p.next_page()
        p.head("The Vale of Nine Weirs", 26)
        for _ in range(9):
            p.para(said.prose(2))
            p.next_page()
        p.head("Sayings", 16)
        again = s["features"][3][2][0].split(". ")[0] + "."          # word for word as in the last feature
        p.para(again)
        _, files = read(p.done())
        self.assertIn(again, re.sub(r"\s+", " ", rest(files)))


def edited(data, change):
    """A finished PDF with one thing changed by hand: change(pages, names)."""
    import io                                                                       # noqa: PLC0415
    import pypdf                                                                    # noqa: PLC0415
    book, out = pypdf.PdfWriter(clone_from=io.BytesIO(data)), io.BytesIO()
    change(book, pypdf.generic)
    book.write(out)
    return out.getvalue()


def spoiled(n, data=b"\x78\x9cno such thing" * 20):
    """The page whose contents cannot be opened."""
    def change(book, g):
        x = g.StreamObject()
        x._data = data
        x[g.NameObject("/Filter")] = g.NameObject("/FlateDecode")
        book.pages[n - 1][g.NameObject("/Contents")] = book._add_object(x)
    return change


def sized(name, box, only=None):
    def change(book, g):
        for n, page in enumerate(book.pages, 1):
            if only in (None, n):
                page[g.NameObject(name)] = g.ArrayObject([g.FloatObject(x) for x in box])
    return change


SEEN = set()


def lines_at(p, x, y, wide, n, size=10.0, lead=12.0, font=None):
    """Lines of words that come but once, each as wide as it gets: the words, in the order they stand."""
    from reportlab.pdfbase.pdfmetrics import stringWidth                            # noqa: PLC0415
    said = []
    for i in range(n):
        row = []
        while True:
            word = "".join(p.rand.choice("bdfgklmnprstvz") + p.rand.choice("aeiou") for _ in range(3)) + p.rand.choice("nrlst")
            if word in SEEN:
                continue
            if stringWidth(" ".join([*row, word]), font or p.font, size) > wide:
                break
            row.append(word)
            SEEN.add(word)
        p.c.setFont(font or p.font, size)
        p.c.drawString(x, y - i * lead, " ".join(row))
        said += row
    return said


def lost(files, said):
    here = set(re.findall(r"[a-z]+", everything(files).replace("\\n", " ")))
    return [w for w in said if w not in here]


def torn(files, said):
    """How many words do not stand right after the one they were printed after."""
    at = {w: i for i, w in enumerate(re.findall(r"[a-z]+", rest(files)))}
    return sum(1 for a, b in zip(said, said[1:]) if at.get(b, -1) != at.get(a, -9) + 1)


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Scans(unittest.TestCase):
    """LIB-01 and LIB-02, after their review: what else a scan can look like."""

    def refused(self, p, pages, change=None):
        data = p.done()
        report, files = read(edited(data, change) if change else data)
        self.assertEqual((report["scanned"], report["why"], report["ocr"]), (pages, "scan", False), report["say"])
        return files

    def test_a_picture_with_a_margin(self):
        p = Press()
        for n in range(1, 6):
            p.c.drawImage(scan(n), 60, 60, 492, 672)
            stamp(p, y=20)
            p.c.showPage()
        self.refused(p, 5)

    def test_a_picture_that_fills_the_part_of_the_sheet_that_is_seen(self):
        p = Press()
        for n in range(1, 5):
            p.c.drawImage(scan(n), 130, 150, 350, 492)
            stamp(p, y=156)
            p.c.showPage()
        self.refused(p, 4, sized("/CropBox", (130, 150, 480, 642)))

    def test_each_printed_line_a_picture_of_its_own(self):
        p = Press()
        for n in range(1, 4):
            for k in range(40):
                p.c.drawImage(scan(n * 100 + k), 60, 80 + 16 * k, 490, 10)
            stamp(p, y=20)
            p.c.showPage()
        self.refused(p, 3)

    def test_a_line_that_is_different_on_each_page(self):
        p, names = Press(), ("Rowan", "Ada", "Tilda", "Odo", "Mags")
        for n, name in enumerate(names, 1):
            lay(p, n)
            p.c.setFont(SANS, 14)
            p.c.drawString(200, 400, f"Shared by {name} of the reading room, copy {n * 7}")
            p.c.showPage()
        files = self.refused(p, 5)
        self.assertIn("Tilda", everything(files))                  # the words are kept all the same

    def test_a_long_notice_on_every_page(self):
        p, w = Press(), pdf_kinds.Words(3)
        notice = [w.prose(2)[:110] for _ in range(9)]
        for n in range(1, 6):
            lay(p, n)
            for i, t in enumerate(notice):
                stamp(p, t, 100 - 9 * i)
            p.c.showPage()
        self.refused(p, 5)

    def test_letters_that_were_turned_into_drawings(self):
        p = Press()
        for _ in range(3):
            for i in range(40):
                for k in range(20):
                    x, y = 54 + 24 * k, 700 - 15 * i
                    line = p.c.beginPath()
                    line.moveTo(x, y)
                    line.curveTo(x + 1, y + 7, x + 4, y + 7, x + 5, y)
                    line.lineTo(x + 3, y)
                    line.close()
                    p.c.drawPath(line, stroke=0, fill=1)
            stamp(p, y=20)
            p.c.showPage()
        self.refused(p, 3)

    def test_the_scanned_pages_of_a_mixed_book_are_named(self):
        p = Press(size=11)
        road(p)
        for n in range(2, 5):
            p.next_page()
            p.para(prose(p.rand, 12))
            stamp(p, y=20)
        for n in range(3):
            p.next_page()
            p.c.drawImage(scan(n), 60, 60, 492, 672)
            stamp(p, y=20)
        report, _ = read(p.done())
        self.assertEqual(report["unread"], [5, 6, 7])
        self.assertIn("They are pages 5 to 7.", report["say"])


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class BrokenPages(unittest.TestCase):
    """LIB-09 and LIB-02, after their review: a broken page, or a broken part of one."""

    def book(self, pages=3):
        p, said = Press(size=11), []
        for _ in range(pages):
            p.y = 740
            p.head("The Vale of Weirs", 16)
            said.append(lines_at(p, 54, 690, 500, 12))
            p.c.showPage()
        return p.done(), said

    def test_a_broken_link_or_comment_costs_no_word(self):
        def note(make):
            def change(book, g):
                N = g.NameObject                                                    # noqa: N806
                box = g.ArrayObject([g.FloatObject(x) for x in (50, 50, 100, 100)])
                book.pages[1][N("/Annots")] = g.ArrayObject([book._add_object(g.DictionaryObject({N("/Type"): N("/Annot"), **make(g, N, box)}))])
            return change
        data, said = self.book()
        for what, make in (("no place", lambda g, N, box: {N("/Subtype"): N("/Link")}),                         # noqa: N803
                           ("an empty place", lambda g, N, box: {N("/Subtype"): N("/Link"), N("/Rect"): g.NullObject()}),        # noqa: N803
                           ("half a place", lambda g, N, box: {N("/Subtype"): N("/Widget"), N("/Rect"): g.ArrayObject([g.FloatObject(1), g.FloatObject(2)])}),        # noqa: N803
                           ("an address of odd bytes", lambda g, N, box: {N("/Subtype"): N("/Link"), N("/Rect"): box, N("/A"): g.DictionaryObject(        # noqa: N803
                               {N("/S"): N("/URI"), N("/URI"): g.ByteStringObject(b"http://x.invalid/\xe9\xff\x81\x9d")})}),
                           ("a comment that breaks off", lambda g, N, box: {N("/Subtype"): N("/Text"), N("/Rect"): box, N("/Contents"): g.ByteStringObject(b"\xfe\xff\xd8\x00")})):        # noqa: N803
            with self.subTest(what):
                report, files = read(edited(data, note(make)))
                self.assertEqual(lost(files, sum(said, [])), [])
                self.assertEqual(report["broken"], {"all": [], "part": [], "order": []})

    def test_a_page_that_only_the_older_reader_can_read_keeps_its_words(self):
        import pdf_layout                                                           # noqa: PLC0415
        data, said = self.book()
        was = pdf_layout.read_page
        with mock.patch.object(pdf_layout, "read_page", side_effect=lambda page, n: 1 / 0 if n == 2 else was(page, n)):
            report, files = read(data)
        self.assertEqual(lost(files, sum(said, [])), [])
        self.assertIn("Of page 2 only the bare words could be read.", report["say"])

    def test_a_page_that_cannot_be_opened_is_named(self):
        p = Press(size=11)
        road(p)
        p.next_page()
        p.head("The Lost Smithy", 16)
        p.next_page()
        p.para(prose(p.rand, 8))
        report, files = read(edited(p.done(), spoiled(2)))
        self.assertEqual([s["name"] for s in files["subclasses"]], [ROAD[0]])
        self.assertEqual(report["say"], "Found 1 subclass: Path of the Kiln (barbarian, 4 features). Page 2 could not be read.")

    def test_a_page_that_breaks_off_in_the_middle_is_named(self):
        import zlib                                                                 # noqa: PLC0415
        data, said = self.book()

        def change(book, g):
            whole = book.pages[1].get_contents().get_data()
            half = zlib.compressobj()
            spoiled(2, half.compress(whole[:len(whole) // 2]) + half.flush(zlib.Z_FULL_FLUSH) + b"\xff" * 300)(book, g)
        report, files = read(edited(data, change))
        self.assertGreater(len(lost(files, said[1])), 0)
        self.assertEqual(lost(files, said[0] + said[2]), [])
        self.assertIn("The PDF is damaged on page 2, so some words of that page may be missing.", report["say"])

    def test_a_book_of_such_pages(self):
        data, _ = self.book(1)
        report, _ = read(edited(data, spoiled(1)))
        self.assertIn("no page of this PDF could be read", report["say"])

    def test_an_empty_page_is_no_broken_one(self):
        p = Press(size=11)
        road(p)
        p.c.showPage()
        p.c.showPage()
        p.y = 700
        p.para(prose(p.rand, 3))
        self.assertEqual(read(p.done())[0]["broken"], {"all": [], "part": [], "order": []})

    def test_a_sheet_measured_from_another_corner_or_not_at_all(self):
        data, said = self.book()
        for box in ((612, 792, 0, 0), (0, 0, 0, 0)):
            with self.subTest(box):
                self.assertEqual(lost(read(edited(data, sized("/MediaBox", box, 2)))[1], sum(said, [])), [])

    def test_letters_of_a_font_that_is_missing(self):
        data, said = self.book()

        def change(book, g):
            book.pages[1][g.NameObject("/Resources")] = g.DictionaryObject()
        self.assertEqual(lost(read(edited(data, change))[1], sum(said, [])), [])


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Kept(unittest.TestCase):
    """LIB-04 to LIB-09, after their review: words and titles that got lost, or came in the wrong order."""

    def test_the_end_of_a_word_alone_on_the_last_line(self):
        p, said = Press(size=11), []
        for i in range(9):
            row = lines_at(p, 54, 720 - 40 * i, 430, 1)
            word = "".join(p.rand.choice("bdfgk") + p.rand.choice("aeiou") for _ in range(4)) + "n"
            p.c.drawString(490, 720 - 40 * i, word[:4] + "-")
            p.c.drawString(54, 708 - 40 * i, word[4:] + ".")
            said += [*row, word]
        _, files = read(p.done())
        self.assertEqual(lost(files, said), [])

    def test_titles_that_differ_in_their_number_alone(self):
        for word, size, y in (("Room", 18, 738), ("Level", 13, 745), ("Day", 18, 724)):
            with self.subTest(word):
                p, first = Press(size=10), []
                for n in range(1, 9):
                    p.c.setFont(BOLD, size)
                    p.c.drawString(54, y, f"{word} {n}")
                    first.append(lines_at(p, 54, y - 24, 500, 14)[0])
                    p.c.showPage()
                _, files = read(p.done())
                rows = {r["title"]: r["text"] for r in files["unclassified"]}
                self.assertEqual([re.split(r"\s", rows.get(f"{word} {n}", ""))[0] for n in range(1, 9)], first)

    def test_a_running_head_with_the_number_of_the_page_is_no_title(self):
        p, said = Press(size=10), []
        for n in range(1, 9):
            p.c.setFont(BOLD, 13)
            p.c.drawString(54, 745, f"The Book of Kilns and Weirs {n + 20}")
            said += lines_at(p, 54, 720, 500, 20)
            p.c.showPage()
        _, files = read(p.done())
        self.assertNotIn("The Book of Kilns", "".join(r["text"] for r in files["unclassified"] if r["title"] != "Printed at the edge of the pages"))
        self.assertEqual(torn(files, said), 0)

    def test_what_stands_at_the_edge_keeps_its_numbers(self):
        import pdf_rest                                                             # noqa: PLC0415
        p = Press(size=12)
        for n in range(1, 7):
            p.c.setFont(p.font, 12)
            p.c.drawString(250, 760, f"Card {n}")
            p.c.showPage()
        _, files = read(p.done())
        for n in range(1, 7):
            self.assertIn(f"Card {n}", rest(files))
        self.assertEqual(pdf_rest._at_the_edge([f"The Kiln {n}" for n in range(3, 40)]), ["The Kiln 3 (on other pages with 3 to 39 for a number)"])

    def test_a_narrow_font_without_space_signs(self):
        """LIB-50: the words of a small block are set one by one, a hair apart, with no sign for the space between them."""
        from reportlab.pdfbase.pdfmetrics import stringWidth                        # noqa: PLC0415
        p = Press(size=10)
        p.head("The Yard Cat", 16)
        p.para("The cat of the yard is known to all who work there, and it keeps the grain.")
        lines = ["Small Beast", "Armor Class 11", "Speed 30 ft., climb 20 ft.", "Senses passive Perception 12", "Soft Step. The cat makes no sound when it walks on stone or on", "wood, and none when it sits."]
        for line in lines:
            p.y -= 11
            x = p.x
            for word in line.split():
                p.c.setFont(SANS, 8)
                p.c.drawString(x, p.y, word)
                x += stringWidth(word, SANS, 8) + 1.2
        p.y -= 14
        p.para("Nothing else is known of it. A word and its neighbour stand apart here as in any book.")
        _, files = read(p.done())
        text = everything(files)
        for line in lines:
            self.assertIn(line, text)
        self.assertNotIn("ArmorClass", text)
        self.assertIn("A word and its neighbour stand apart here as in any book.", text)

    def test_letters_set_a_little_apart_are_one_word(self):
        """Air between all letters of a title is no space, with or without space signs."""
        p = Press(size=10)
        p.head("The Yard Cat", 16)
        p.c.setFont(SANS, 12)
        x = p.x
        for ch in "LAMPLIGHTERS":
            p.c.drawString(x, p.y - 20, ch)
            x += p.c.stringWidth(ch, SANS, 12) + 1.5
        p.y -= 34
        p.para("The cat of the yard is known to all who work there, and it keeps the grain.")
        _, files = read(p.done())
        self.assertIn("LAMPLIGHTERS", everything(files))

    def test_four_and_five_columns(self):
        for n, wide, gap in ((4, 122, 14), (4, 112, 24), (5, 95, 14)):
            with self.subTest((n, gap)):
                p, said = Press(size=8.5), []
                for c in range(n):
                    said += lines_at(p, (612 - n * wide - (n - 1) * gap) / 2 + c * (wide + gap), 720, wide - 4, 50, 8 if n == 4 else 7.5)
                self.assertEqual(torn(read(p.done())[1], said), 0)

    def test_two_columns_on_a_card(self):
        p, said = Press(page=(250, 400), size=8), []
        for x in (9, 131):
            said += lines_at(p, x, 340, 106, 22, 8)
        self.assertEqual(torn(read(p.done())[1], said), 0)

    def test_the_cells_of_a_table_are_no_narrow_columns(self):
        import pdf_layout                                                           # noqa: PLC0415
        wide = {0: 90, 1: 34, 2: 41, 3: 20}
        spans = [(12.0 * i, [[54 + 125 * k, 54 + 125 * k + w + (i * 7 % 11) * (k == 0)] for k, w in wide.items()]) for i in range(30)]
        self.assertEqual(pdf_layout._even(spans, 54, 554), [])

    def test_a_sheet_shrunk_onto_a_page_is_read(self):
        p = Press()
        said = lines_at(p, 54, 720, 500, 20)
        p.c.showPage()
        said += lines_at(p, 54, 720, 480, 60, 2.5, 3.2)
        self.assertEqual(lost(read(p.done())[1], said), [])

    def test_letters_nobody_can_see_are_counted(self):
        p = Press()
        lines_at(p, 54, 720, 500, 20)
        p.c.setFont(SANS, 1)
        p.c.drawString(300, 300, "kiln weir barrel reed salt")
        report, _ = read(p.done())
        self.assertEqual(report["leftOut"], {"count": 22, "pages": [1]})
        self.assertIn("22 letters on page 1 are far too small to see", report["say"])

    def test_letters_as_in_a_mirror_are_counted(self):
        p = Press()
        lines_at(p, 54, 720, 500, 10)
        p.c.saveState()
        p.c.translate(560, 0)
        p.c.scale(-1, 1)
        said = lines_at(p, 0, 400, 400, 5)
        p.c.restoreState()
        self.assertEqual(read(p.done())[0]["leftOut"], {"count": len("".join(said)), "pages": [1]})

    def test_words_along_a_curve(self):
        import math                                                                 # noqa: PLC0415
        from reportlab.pdfbase.pdfmetrics import stringWidth                        # noqa: PLC0415
        for down in (False, True):
            with self.subTest(down):
                p = Press()
                said = lines_at(p, 54, 720, 500, 8)
                angle = 0.95 * math.pi if not down else 1.1 * math.pi
                for ch in "Here the river Salt bends round the old kiln":
                    p.c.saveState()
                    p.c.translate(306 + 200 * math.cos(angle), 380 + 200 * math.sin(angle))
                    p.c.rotate(math.degrees(angle) + (90 if down else -90))
                    p.c.setFont(BOLD, 14)
                    p.c.drawString(0, 0, ch)
                    p.c.restoreState()
                    angle += (1 if down else -1) * stringWidth(ch, BOLD, 14) / 200
                _, files = read(p.done())
                self.assertIn("Here the river Salt bends round the old kiln", everything(files))
                self.assertEqual(lost(files, said), [])

    def test_a_note_typed_onto_the_page(self):
        def change(book, g):
            N = g.NameObject                                                        # noqa: N806
            book.pages[0][N("/Annots")] = g.ArrayObject([book._add_object(g.DictionaryObject({
                N("/Type"): N("/Annot"), N("/Subtype"): N("/FreeText"), N("/Contents"): g.TextStringObject("Tilda Reed owes nine geese"),
                N("/Rect"): g.ArrayObject([g.FloatObject(x) for x in (54, 300, 300, 340)])}))])
        p = Press()
        lines_at(p, 54, 720, 500, 8)
        self.assertIn("Tilda Reed owes nine geese", rest(read(edited(p.done(), change))[1]))

    def test_the_edge_of_a_page_is_that_of_what_is_seen(self):
        p, said = Press(), []
        for n in range(6):
            stamp(p, "Chronicle of the Vale", 700)
            said += lines_at(p, 120, 680, 370, 38)
            stamp(p, str(n + 31), 95)
            p.c.showPage()
        _, files = read(edited(p.done(), sized("/CropBox", (90, 72, 522, 720))))
        self.assertEqual(rest(files).count("Chronicle of the Vale"), 1)
        self.assertEqual(torn(files, said), 0)

    def test_a_page_of_many_tinted_boxes_takes_no_time(self):
        import time                                                                 # noqa: PLC0415
        import types                                                                # noqa: PLC0415
        import pdf_layout                                                           # noqa: PLC0415
        boxes = [{"x0": 30 + i % 4 * 2, "x1": 330 + i % 3 * 90, "y0": 20 + i * 7 % 700, "y1": 70 + i * 7 % 700, "fill": True, "non_stroking_color": (.8, .8, .7)} for i in range(6000)]
        page = types.SimpleNamespace(rects=boxes, curves=[], bbox=(0, 0, 612, 792))
        began = time.process_time()
        pdf_layout._wide_boxes(page, [200], [])
        self.assertLess(time.process_time() - began, 2)


def drawn_word(p, x, y, letters, height=9.0, grey=0.3):
    """A word as a drawing program writes it when its font is turned into outlines: a filled shape for each letter, and no letter in the file."""
    for n, ch in enumerate(letters):
        if ch == " ":
            x += 0.45 * height
            continue
        wide = height * (0.35 + 0.09 * (ord(ch) % 7))
        tall = height * (1.0 if n == 0 else 0.82)
        path = p.c.beginPath()
        path.moveTo(x, y)
        path.curveTo(x + 0.2 * wide, y - 0.02 * tall, x + 0.8 * wide, y - 0.02 * tall, x + wide, y)
        path.lineTo(x + wide, y + 0.2 * tall)
        path.lineTo(x + 0.92 * wide, y + 0.3 * tall)                               # a serif
        path.lineTo(x + wide, y + 0.4 * tall)
        path.curveTo(x + wide, y + 0.8 * tall, x + 0.8 * wide, y + tall, x + 0.5 * wide, y + tall)
        path.curveTo(x + 0.2 * wide, y + tall, x, y + 0.8 * tall, x, y + 0.5 * tall)
        path.lineTo(x + 0.06 * wide, y + 0.3 * tall)
        path.close()
        p.c.setFillGray(grey)
        p.c.drawPath(path, stroke=0, fill=1)
        if ord(ch) % 3 == 0:                                                        # the hole of an "O"
            hole = p.c.beginPath()
            hole.moveTo(x + 0.3 * wide, y + 0.3 * tall)
            hole.curveTo(x + 0.7 * wide, y + 0.3 * tall, x + 0.7 * wide, y + 0.7 * tall, x + 0.5 * wide, y + 0.7 * tall)
            hole.curveTo(x + 0.3 * wide, y + 0.7 * tall, x + 0.3 * wide, y + 0.5 * tall, x + 0.3 * wide, y + 0.3 * tall)
            p.c.setFillGray(1)
            p.c.drawPath(hole, stroke=0, fill=1)
        p.c.setFillGray(0)
        x += wide + 0.08 * height


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class DrawnTitles(unittest.TestCase):
    """LIB-45: the titles of a book are drawings of their letters. Nobody can read them, and that is said; what stands under each stays apart."""

    def book(self, drawn=True):
        p, said = Press(cols=2, size=10), pdf_kinds.Words(11)
        self.under = []
        for n, name in enumerate(("Kiln Rooms", "The Salt Stair", "Reed Boats", "Tar Pits", "Loom Halls", "Quay Cranes", "Wick Shops", "Ash Carts")):
            p.room(90)
            p.y -= 22
            if drawn:
                drawn_word(p, p.x, p.y, name)
            else:
                p.c.setFont(BOLD, 12)
                p.c.drawString(p.x, p.y, name)
            p.y -= 4
            first = f"What the yard keeps here is number {n + 1} of its works, and it is worth {n + 3}00 gp to those who own it."
            self.under.append(first)
            p.para(first)
            for _ in range(3):
                p.para(said.prose(4))
        return p.done()

    def test_each_drawn_title_is_a_title_of_letters_nobody_can_tell(self):
        doc, secs = sections_of(self.book())
        titled = [(title, text) for _, title, text in secs if title]
        self.assertEqual(len(titled), 8, [t for t, _ in titled])
        for (title, text), first in zip(titled, self.under):
            self.assertRegex(title, "^[\ufffd ]+$")
            self.assertTrue(text.startswith(first), text[:80])
        self.assertEqual([len(t.replace(" ", "")) for t, _ in titled], [9, 12, 9, 7, 9, 10, 9, 8])
        self.assertEqual([t.count(" ") for t, _ in titled], [1, 2, 1, 1, 1, 1, 1, 1])

    def test_the_sentence_says_so(self):
        report, files = read(self.book())
        self.assertEqual(report["lostLetters"]["count"], 73)
        self.assertIn("73 letters on pages", report["say"])
        self.assertIn("could not be told", report["say"])

    def test_written_titles_are_as_before(self):
        doc, secs = sections_of(self.book(drawn=False))
        self.assertEqual([t for _, t, _ in secs if t], ["Kiln Rooms", "The Salt Stair", "Reed Boats", "Tar Pits", "Loom Halls", "Quay Cranes", "Wick Shops", "Ash Carts"])

    def test_ornaments_and_small_drawings_are_no_titles(self):
        """A row of the same flourish, a rule of dots, and a small picture beside the words."""
        p, said = Press(cols=2, size=10), pdf_kinds.Words(11)
        for n in range(4):
            p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar')[n]} Quarter", 14)
            p.para(said.prose(5))
            p.y -= 16
            drawn_word(p, p.x + 20, p.y, "oooooooo")                                # eight flourishes alike
            p.y -= 10
            p.para(said.prose(5))
            p.y -= 14
            for k in range(30):                                                     # a rule of dots
                p.c.circle(p.x + 6 * k, p.y, 1.2, stroke=0, fill=1)
            p.y -= 8
            p.para(said.prose(5))
        report, files = read(p.done())
        self.assertNotIn("\ufffd", everything(files))
        self.assertEqual(report["lostLetters"]["count"], 0)

    def test_a_divider_of_unequal_leaves_parts_nothing(self):
        """Between the paragraphs of one part stands a row of leaves, small to large to small, or a short uneven sprig twice on a page, or one smaller than the words."""
        for name, leaves, at, height in (("in the middle, the same from both ends", "ilWli", 80, 9.0), ("the same sprig over and over", "Wlimo", 0, 9.0),
                                         ("smaller than the words", "Wlimo", 0, 6.0)):
            with self.subTest(name):
                p, said = Press(cols=2, size=10), pdf_kinds.Words(11)
                firsts = []
                for n in range(4):
                    p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar')[n]} Quarter", 14)
                    p.para(said.prose(5))
                    p.y -= 16
                    drawn_word(p, p.x + at, p.y, leaves, height)
                    p.y -= 8
                    firsts.append(f"The quarter keeps {n + 2} wells besides.")
                    p.para(firsts[-1] + " " + said.prose(4))
                report, files = read(p.done())
                self.assertNotIn("\ufffd", everything(files))
                self.assertEqual(report["lostLetters"]["count"], 0)

    def test_a_divider_leaves_the_part_whole(self):
        p, said = Press(cols=2, size=10), pdf_kinds.Words(11)
        for n in range(4):
            p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar')[n]} Quarter", 14)
            p.para(said.prose(5))
            p.y -= 16
            drawn_word(p, p.x + 80, p.y, "ilWli")
            p.y -= 8
            p.para(f"The quarter keeps {n + 2} wells besides. " + said.prose(4))
        doc, secs = sections_of(p.done())
        titled = [(title, text) for _, title, text in secs if title]
        self.assertEqual([t for t, _ in titled], ["The Ash Quarter", "The Salt Quarter", "The Reed Quarter", "The Tar Quarter"])
        for n, (_, text) in enumerate(titled):
            self.assertIn(f"The quarter keeps {n + 2} wells besides.", text)


def sections_of(data):
    """The titles of a book with what stands under each, as the page reader gives them."""
    import tempfile                                                                 # noqa: PLC0415
    from pathlib import Path                                                        # noqa: PLC0415
    import pdf_layout                                                               # noqa: PLC0415
    import split_pdf                                                                # noqa: PLC0415
    with tempfile.TemporaryDirectory() as td:
        pdf, layout = Path(td) / "trades.pdf", []
        pdf.write_bytes(data)
        split_pdf.extract_pages(pdf, layout)
        doc = pdf_layout.Document(layout, "trades", "", "")
        return doc, [(s.page, s.title, s.text) for s in pdf_layout.with_levels(doc)]


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class AnotherBodySize(unittest.TestCase):
    """LIB-43: a part of the book that is set in larger type than the rest. Its plain lines are no titles."""
    KNACKS = ("Kiln Hand", "Salt Tongue", "Reed Ear", "Tar Foot", "Ash Eye", "Loom Back", "Quay Lungs", "Brine Blood", "Slate Nerve", "Wick Thumb", "Chalk Knee", "Hemp Wrist")

    def book(self, large=12, pages=5, part=True):
        p, said = Press(cols=2, size=8.5), pdf_kinds.Words(7)
        for n in range(pages):
            p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar', 'Loom', 'Quay', 'Wick')[n]} Quarter", 14)
            for _ in range(9):
                p.para(said.prose(8))
            p.next_page()
        if part:
            p.size = large
            p.head("Knacks of the Yard", 27, font=SANS)
            p.head("Of the Body", 24, font=SANS)
            for name in self.KNACKS:
                p.head(name, 16, font=SANS, before=30)
                p.para(f"You are better at this than most who work the {name.split()[0].lower()}.")
                p.para(f"Benefit: When the {name.lower()} fails you, you may try once more and keep whichever try you like better.")
                p.para("You can do so twice, and again after you sleep a night.")
        return p.done()

    def test_each_title_of_the_part_has_its_words_under_it(self):
        doc, secs = sections_of(self.book())
        late = [(title, text) for page, title, text in secs if page > 5 and title]
        self.assertEqual([t for t, _ in late], ["Knacks of the Yard", "Of the Body", *self.KNACKS])
        for title, text in late[2:]:
            self.assertIn(f"Benefit: When the {title.lower()} fails you, you may try once more and keep whichever try you like better.", text)
            self.assertIn("again after you sleep a night.", text)

    def test_one_page_in_larger_type(self):
        """A foreword of one page in larger type is plain words too."""
        p, said = Press(cols=1, size=12), pdf_kinds.Words(3)
        p.head("To the Reader", 20)
        for _ in range(5):
            p.para(said.prose(8))
        p.next_page()
        p.size, p.cols = 8.5, 2
        for n in range(5):
            p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar', 'Loom')[n]} Quarter", 14)
            for _ in range(9):
                p.para(said.prose(8))
            p.next_page()
        doc, secs = sections_of(p.done())
        self.assertEqual([title for page, title, _ in secs if page == 1 and title], ["To the Reader"])

    def test_a_page_of_titles_in_larger_type_keeps_them(self):
        """Large lines that are titles stay titles: they do not read like running words."""
        p, said = Press(cols=2, size=8.5), pdf_kinds.Words(7)
        for n in range(4):
            p.head(f"The {('Ash', 'Salt', 'Reed', 'Tar')[n]} Quarter", 14)
            for _ in range(9):
                p.para(said.prose(8))
            p.next_page()
        for name in self.KNACKS:
            p.head(name, 12, font=SANS)
            p.para(said.prose(2))
        doc, secs = sections_of(p.done())
        self.assertEqual([title for page, title, _ in secs if page > 4 and title], list(self.KNACKS))


if __name__ == "__main__":
    unittest.main()
