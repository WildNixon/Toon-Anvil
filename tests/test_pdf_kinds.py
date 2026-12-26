"""Every kind of D&D document, one row each: is what it holds found, by name and
class, and is every word of it kept?

The documents and their answer keys are in tests/pdf_kinds.py. Five checks:

    finds   the kinds, names and classes that are there, and none that are not
    whole   each find has all of its text, levels and numbers, and no neighbour's
    kept    no word of a page is lost in silence: it is in an entry, or in the
            "not recognised" list
    order   the words come in the order a person reads them
    says    the sentence tells what came of it, and why when nothing did

GAPS holds what the reader cannot do yet, by name and with the cause. A gap that
closes turns this file red until its mark is taken out, so no mark outlives its
fault. To see the whole table, and for another reader:

    python3 -m tests.pdf_kinds --full
"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from tests import _harness  # noqa: F401  (puts tools/ on the path)
import extras
import shelf
import split_pdf

READY = not extras.missing(extras.READ_PDF + extras.WRITE_PDF)
if READY:
    from tests import pdf_kinds

# Causes that several documents share. The functions are in tools/split_pdf.py,
# tools/pdf_layout.py and tools/pdf_book.py.
DROPPED = "split() writes no file for the kind subclass_feature: a block that names a level and is in no subclass is gone"
REPLACED = "split() puts the stat blocks and items of pdf_book in the place of its own blocks, and what else those blocks held is gone"
SHORT = "blocks_from() drops up to 59 letters that stand before the first title it sees, or on a page with none"
CROPPED = "extract_pages() cuts the page at the gutter, so a title over both columns loses its letters after it"
HYPHEN = "normalise() joins a word over a line end only when the next line has no space before it, and each has one"
ZIPPED = "_pick_gutter() finds one gutter at most, and none when words of the usual size cross it: the columns are mixed line by line"
SPELLS = "a spell is known by the plain text of one block, under 600 letters, with a title that blocks_from() must have seen; pdf_layout's titles are not used"
FEATS = "classify() takes only a block with \"Prerequisite:\" in its text for a feat, and blocks_from() makes a title of such a line"
SPECIES = "classify() asks for Ability Score Increase with Age, Size or Speed: the block under \"... Traits\", and nothing of 2024"
BACKGROUND = "no reader for backgrounds"
NEW_CLASS = "pdf_layout knows the classes by a fixed list, so the class of a book's own class is None"
SENTENCE = "the sentence counts what was found, so it is wrong as long as the finds are"

GAPS: dict[tuple[str, str], str] = {
    ("adventure", "finds"): "read_page() gives no lines for a page with under 15 letters, so a map with a short title loses it and the map is not listed",
    ("adventure", "kept"): "the same page: its title is nowhere, and it is not counted as unread",
    ("one_page_dungeon", "finds"): "read_book() asks for 3 signs of an adventure: a short one says it is one, and has no more than that",
    ("one_page_dungeon", "says"): SENTENCE,
    ("monsters_2014", "kept"): REPLACED,
    ("spells_2014", "finds"): SPELLS, ("spells_2014", "kept"): f"{CROPPED}; {HYPHEN}", ("spells_2014", "says"): SENTENCE,
    ("spells_2024", "finds"): SPELLS, ("spells_2024", "kept"): SHORT, ("spells_2024", "says"): SENTENCE,
    ("spell_cards", "finds"): SPELLS, ("spell_cards", "kept"): ZIPPED, ("spell_cards", "order"): ZIPPED, ("spell_cards", "says"): SENTENCE,
    ("magic_items", "finds"): "ITEM_LINE in pdf_layout does not know \"rarity varies\", so that line runs into the text and is no item line any more",
    ("magic_items", "whole"): "_items() takes the text of a section and leaves its table",
    ("magic_items", "kept"): REPLACED, ("magic_items", "says"): SENTENCE,
    ("feats_2014", "finds"): FEATS, ("feats_2014", "says"): SENTENCE,
    ("feats_2024", "finds"): FEATS, ("feats_2024", "whole"): "the block ends at the first bold name inside the feat",
    ("feats_2024", "kept"): SHORT, ("feats_2024", "says"): SENTENCE,
    ("species_with_subraces", "finds"): SPECIES,
    ("species_with_lineages", "finds"): SPECIES, ("species_with_lineages", "says"): SENTENCE,
    ("backgrounds_2014", "finds"): BACKGROUND, ("backgrounds_2014", "says"): SENTENCE,
    ("backgrounds_2024", "finds"): BACKGROUND, ("backgrounds_2024", "says"): SENTENCE,
    ("backgrounds_2024", "order"): "blocks_from() takes \"9 gp; or (B) 50 gp\" for a title and cuts the sentence there",
    ("class_2014", "finds"): f"{NEW_CLASS}; and \"Hit Points\" of a class is taken for a subclass",
    ("class_2014", "whole"): "_group() writes a class from its first feature on, so its lore and its table are only in the \"not recognised\" list",
    ("class_2014", "kept"): f"{DROPPED}; {HYPHEN}",
    ("class_2024", "finds"): f"_group() knows a class by \"Hit Die\" and prose about proficiencies, not by the 2024 table of core traits; {NEW_CLASS}",
    ("rulebook", "finds"): f"{NEW_CLASS}; and \"Hit Points\" of a class is taken for a subclass",
    ("rulebook", "whole"): "_group() writes a class from its first feature on, as in class_2014", ("rulebook", "kept"): SHORT,
    ("mixed_playtest", "finds"): f"{SPELLS}; {SPECIES}; {FEATS}",
    ("mixed_playtest", "kept"): SHORT,
    **{(n, "kept"): DROPPED for n in ("columns_1", "columns_2", "columns_3", "turned_pages", "spread", "by_gm_binder", "by_indesign", "no_spaces", "rules_only")},
    ("sidebar_across", "kept"): ZIPPED, ("sidebar_across", "order"): ZIPPED,
    ("table_over_pages", "whole"): "a table outside a subclass or an adventure is written as plain lines",
    ("sideways_table", "kept"): f"_letters() leaves out letters that stand on their side, and nothing says so; {DROPPED}",
    ("private_codes", "finds"): "a title font that calls \"A\" U+F041 is read as signs of no meaning",
    ("private_codes", "kept"): f"the same; and {DROPPED}", ("private_codes", "says"): SENTENCE,
    ("drop_caps", "kept"): CROPPED, ("setting_only", "kept"): CROPPED,
    ("not_dnd", "kept"): SHORT,
    ("character_sheet", "kept"): "what a person typed into a form is in the form's fields, and only the page itself is read",
    ("character_sheet", "says"): "sentence() has no words for a character sheet",
    ("other_language", "kept"): SHORT,
    ("other_language", "says"): "sentence() does not say that only English is understood",
    ("very_long", "finds"): f"{SPELLS}; _without_furniture() takes a title that stands at the head of 3 pages for a running head, and the subclass then moves up by one title",
    ("very_long", "whole"): "the text of the one spell is mixed with the other column",
    ("very_long", "kept"): f"{DROPPED}; {HYPHEN}", ("very_long", "order"): f"{ZIPPED}. A running head in the middle is enough",
}


def perfect(key):
    """What a reader without a fault would give."""
    files, book = {"unclassified": [{"title": "", "text": t} for t in key["pieces"]]}, {}
    back = {v: k for k, v in pdf_kinds.FILES.items() if k != "backgrounds"}
    for kind, entries in key["want"].items():
        made = []
        for e in entries:
            row = {"name": e["name"] or "Table", "class": e.get("cls"), "text": "\n\n".join(e["pieces"])}
            if e.get("features"):
                row["features"] = [{"name": n, "level": lv} for n, lv in e["features"]]
            if e.get("numbers"):
                n = e["numbers"]
                row["record"] = {**n, "abilities": {a.lower(): {"score": s} for a, s in zip(pdf_kinds.RANKS, n["scores"])}}
            made.append(row)
        if kind in back:
            files[back[kind]] = made
    if key.get("adventure"):
        book = {"title": key["adventure"], "lede": "", "maps": [{"title": e["name"]} for e in key["want"].get("map", [])]}
        files["sections"] = [{"title": "x", "parts": [{"kind": "read", "text": " ".join(e["pieces"])} for e in key["want"].get("read", [])]}]
    return {"files": files, "report": {"adventure": book or None}, "say": "", "why": key.get("why")}


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Yardstick(unittest.TestCase):
    """The ruler itself: it passes what is right, and sees each fault."""

    def verdict(self, key, got):
        return {k for k, v in pdf_kinds.judge(key, got)[0].items() if v and k != "says"}

    def test_a_faultless_reading_passes(self):
        for name in ("adventure", "monsters_2014", "monsters_2024", "class_2014", "rulebook", "mixed_playtest", "gear_list", "backgrounds_2024", "by_indesign"):
            with self.subTest(name):
                key = pdf_kinds.KINDS[name]()
                self.assertEqual(self.verdict(key, perfect(key)), set())

    def test_each_fault_is_seen(self):
        def lose(key, got):
            del got["files"]["unclassified"][1]                 # a paragraph that is in no entry
            return "kept"

        def zip_columns(key, got):
            lines = sorted((t["text"].split() for t in got["files"]["unclassified"]), key=len)
            mixed = [[w for i in range(0, max(len(a), len(b)), 6) for w in [*a[i:i + 6], *b[i:i + 6]]] for a, b in zip(lines[::2], lines[1::2])]
            got["files"]["unclassified"] = [{"text": " ".join(x)} for x in [*mixed, lines[-1]]]
            return "order"

        def rename(key, got):
            got["files"]["spell"][0]["name"] = "Casting Time"
            return "finds"

        def wrong_class(key, got):
            got["files"]["subclasses"][0]["class"] = "bard"
            return "finds"

        def invent(key, got):
            got["files"]["feat"].append({"name": "Actions", "text": ""})
            return "finds"

        def swallow(key, got):
            a, b = got["files"]["spell"]
            a["text"] += b["text"]
            return "whole"

        def cut(key, got):
            e = got["files"]["spell"][0]
            e["text"] = e["text"][:len(e["text"]) // 2]
            return "whole"

        def level(key, got):
            got["files"]["subclasses"][0]["features"][1]["level"] = 3
            return "whole"

        def number(key, got):
            got["files"]["monster"][0]["record"]["hp"] = 1
            return "whole"
        for fault in (lose, zip_columns, rename, wrong_class, invent, swallow, cut, level, number):
            with self.subTest(fault.__name__):
                key = pdf_kinds.KINDS["mixed_playtest" if fault is not zip_columns else "setting_only"]()
                got = perfect(key)
                self.assertIn(fault(key, got), self.verdict(key, got))

    def test_a_loss_that_nobody_mentions_is_a_fault_of_the_words_too(self):
        key = pdf_kinds.KINDS["setting_only"]()
        got = {"files": {}, "report": {}, "say": "", "why": None}
        self.assertIn("nothing says so", pdf_kinds.judge(key, got)[0]["says"])

    def test_the_marks_name_what_exists(self):
        for name, check in GAPS:
            self.assertIn(name, pdf_kinds.KINDS)
            self.assertIn(check, pdf_kinds.CHECKS)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Kinds(unittest.TestCase):
    maxDiff = None

    def hold(self, names):
        """Read these, print the table, and compare each check with its mark."""
        print(f"\n{pdf_kinds.HEAD}")
        for name in names:
            with self.subTest(name), tempfile.TemporaryDirectory() as td:
                key = pdf_kinds.KINDS[name]()
                start = time.monotonic()
                got = pdf_kinds.read(key, split_pdf, shelf, Path(td))
                verdict, counts = pdf_kinds.judge(key, got)
                print(pdf_kinds.row(name, verdict, counts, time.monotonic() - start))
                wrong = [f"{check}: {said}" for check, said in verdict.items() if said and (name, check) not in GAPS]
                closed = [f"{check}: this gap is closed. Take ({name!r}, {check!r}) out of GAPS."
                          for check, said in verdict.items() if not said and (name, check) in GAPS]
                self.assertEqual("\n".join(wrong + closed), "")

    def test_every_kind_of_document(self):
        self.hold([n for n in pdf_kinds.KINDS if n != "very_long"])

    def test_a_very_long_one(self):
        self.hold(["very_long"])


if __name__ == "__main__":
    unittest.main()
