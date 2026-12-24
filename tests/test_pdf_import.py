"""What comes out of a PDF: names, classes, titles, levels and whole texts."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tests._harness import LiveServer, serve
import extras
import shelf
import split_pdf

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def wrong_with(got: list[dict], want: list[dict]) -> list[str]:
    """Everything that is not as it was drawn."""
    out = []
    if [s["name"] for s in got] != [s["name"] for s in want]:
        return [f"names {[s['name'] for s in got]}, not {[s['name'] for s in want]}"]
    for g, w in zip(got, want):
        if g["class"] != w["class"]:
            out.append(f"{w['name']}: class {g['class']}")
        feats = [(f["name"], f["level"]) for f in g["features"]]
        if feats != [(t, n) for t, n, _ in w["features"]]:
            out.append(f"{w['name']}: features {feats}")
            continue
        for f, (t, _, text) in zip(g["features"], w["features"]):
            if f["text"].split("\n\n") != [flat(x) for x in text]:
                out.append(f"{w['name']}, {t}: {f['text']!r}\n   not {text}")
            if f.get("levelGuessed"):
                out.append(f"{t}: level guessed")
        if [flat(x) for x in g["flavor"]["lede"]] != [flat(x) for x in w["lede"]]:
            out.append(f"{w['name']}: lede {g['flavor']['lede']}")
        if bool(g.get("ocr")) != bool(w.get("ocr")) or g["source"].get("version") != w.get("version"):
            out.append(f"{w['name']}: ocr {g.get('ocr')}, version {g['source'].get('version')}")
    return out


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Shapes(unittest.TestCase):
    def read(self, name, data):
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / name
            pdf.write_bytes(data)
            report = split_pdf.split(pdf, Path(td) / "out")
            fp = Path(td) / "out" / "subclasses.json"
            return report, json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else []

    def test_an_adventure_is_a_tree_with_its_boxes_and_creatures(self):
        data, want = pdfs.adventure_book()
        with tempfile.TemporaryDirectory() as td:
            pdf, out = Path(td) / "mill.pdf", Path(td) / "out"
            pdf.write_bytes(data)
            report = split_pdf.split(pdf, out)
            files = {p.name: p.read_text(encoding="utf-8") for p in out.iterdir()}
        for name, text in files.items():
            self.assertNotRegex(text, r"40404040|Atall|Not for resale", name)       # the buyer, the credits, the foot
        secs, beasts, items = (json.loads(files[f]) for f in ("sections.json", "monster.json", "magic_item.json"))

        def told(p):
            return {"text": lambda: ("text", p["text"]), "read": lambda: ("read", p["text"]), "sidebar": lambda: ("sidebar", p["title"], p["text"]),
                    "table": lambda: ("table", p["title"], p["rows"]), "monster": lambda: ("monster", p["name"]), "map": lambda: ("map", p["title"]),
                    "item": lambda: ("item", p["name"], next(x["record"]["text"] for x in items if x["id"] == p["id"]))}[p["kind"]]()
        self.assertEqual([(s["title"], s["depth"], s["front"]) for s in secs], [w[:3] for w in want])
        for s, w in zip(secs, want):
            self.assertEqual([told(p) for p in s["parts"]], w[3], s["title"])
        self.assertEqual([s["order"] for s in secs], list(range(len(secs))))
        self.assertEqual(len({s["id"] for s in secs}), len(secs))
        by = {s["id"]: s for s in secs}
        self.assertEqual(by[next(s for s in secs if s["title"] == "Treasure")["parent"]]["title"], "At the Weir")

        self.assertEqual([m["title"] for m in beasts], [m["name"] for m in (pdfs.GUARD, pdfs.CROW, pdfs.MILLER)])
        for m, w in zip(beasts, (pdfs.GUARD, pdfs.CROW, pdfs.MILLER)):
            r = m["record"]
            self.assertEqual((str(r["ac"]), str(r["hp"]), r["crText"]), (w["ac"].split()[0], w["hp"].split()[0], w["cr"].split()[0]))
            self.assertEqual([r["abilities"][k]["score"] for k in ("str", "dex", "con", "int", "wis", "cha")], list(w["scores"]))
            for key, mine in (("traits", "traits"), ("actions", "actions"), ("reactions", "reactions"), ("legendaryActions", "legendary")):
                self.assertEqual([(e["name"], e["text"]) for e in r[key]], w.get(mine, []), w["name"])
            self.assertEqual(r["legendaryLead"], w.get("lead"))
        self.assertEqual([beasts[0]["record"]["abilities"][k]["save"] for k in ("con", "wis", "str")], [4, 3, 2])
        self.assertEqual([(x["title"], x["record"]["rarity"], x["record"]["attunement"]) for x in items], [("Coat of Still Water", "Rare", True)])
        a = report["adventure"]
        self.assertEqual((a["title"], a["levels"], a["front"], a["readAloud"], [m["title"] for m in a["maps"]]),
                         ("The Mill at Low Water", [5, 10], 3, 3, ["Map 1: The Weir", "Map 2: Under the Stones"]))
        self.assertIn("an adventure: The Mill at Low Water (levels 5 to 10)", report["say"])

    def test_each_shape_is_wholly_right(self):
        right = 0
        for name, make in pdfs.CASES.items():
            with self.subTest(name):
                data, want = make()
                report, got = self.read(f"{name}.pdf", data)
                self.assertEqual("\n".join(wrong_with(got, want)), "")
                self.assertIsNone(report["why"])
                right += 1
        print(f"\nPDFs wholly right: {right} of {len(pdfs.CASES)}")


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Upload(LiveServer):
    """From the drop to the records, as the page asks for them."""

    def setUp(self):
        super().setUp()
        # The shelf and the inbox are the tests' own too.
        for name, sub in (("SHELF", "shelf"), ("EXTRACTED", "extracted"), ("INBOX", "inbox")):
            (self.sandbox.dir / sub).mkdir()
            self.sandbox._rebind(serve, name, self.sandbox.dir / sub)
        self.sandbox._rebind(serve, "MANIFEST", self.sandbox.dir / "_manifest.json")

    def drop(self, data, name="book.pdf"):
        return self.post(f"/api/shelf?name={quote(name)}", raw=data, headers={"Content-Type": "application/pdf"})

    def test_the_answer_is_enough_to_open_the_review(self):
        data, want = pdfs.CASES["machine_read"]()
        first = self.drop(data, "Kim's drums, \u00e9dition 2.pdf")
        self.assertEqual(first.status, 200, first.raw[:300])
        got = first.body
        row = got["subclasses"][0]
        self.assertEqual((row["name"], row["class"], row["features"], row["levels"], row["pages"], row["classSource"]),
                         ("Path of the Hollow Drum", "barbarian", 5, [3, 6, 10, 14], [1, 1], "said"))
        self.assertTrue(got["ocr"])
        self.assertIn("1 subclass: Path of the Hollow Drum (barbarian, 5 features)", got["say"])
        self.assertIn("look over the words", got["say"])
        records = self.get(quote(row["url"])).body
        self.assertEqual("\n".join(wrong_with(records, want)), "")
        self.assertEqual(records[row["index"]]["id"], row["id"])
        again = self.drop(data, "another name.pdf").body
        self.assertTrue(again.pop("alreadyKnown"))
        got.pop("alreadyKnown")
        self.assertEqual(again, got)
        listed = next(d for d in self.get("/api/library").body["documents"] if d["document"] == got["document"])
        self.assertEqual([listed[k] for k in ("subclasses", "kinds", "say", "stale")], [got["subclasses"], got["kinds"], got["say"], False])

    def test_a_name_in_any_alphabet(self):
        data, _ = pdfs.CASES["word_like"]()
        got = self.drop(data, "\u041f\u0443\u0442\u044c \u043b\u0430\u0432\u0438\u043d\u044b.pdf").body
        self.assertEqual(len(got["subclasses"]), 1)
        self.assertEqual(self.get(got["subclasses"][0]["url"]).status, 200)
        for bad in ("../x.pdf", "a/b.pdf", "x.exe"):
            self.assertEqual(self.drop(data, bad).status, 400)

    def test_two_books_of_one_name_do_not_share_a_folder(self):
        a = self.drop(pdfs.CASES["word_like"]()[0]).body
        b = self.drop(pdfs.CASES["new_rules"]()[0]).body
        self.assertNotEqual(a["document"], b["document"])
        self.assertEqual([x["subclasses"][0]["name"] for x in (a, b)], ["Path of the Avalanche", "Warrior of the Still Pond"])
        self.assertEqual(self.get(quote(a["subclasses"][0]["url"])).body[0]["name"], "Path of the Avalanche")

    def test_nothing_found_says_why(self):
        for data, why, words in ((pdfs.scan(), "scan", "every page of this PDF is a picture"), (pdfs.locked(), "locked", "locked with a password"),
                                 (b"%PDF-1.4\nnot much of a book\n", "broken", "damaged"), (pdfs.adventure(), "nothing", "Nothing found in 1 page")):
            with self.subTest(why):
                got = self.drop(data, f"{why}.pdf").body
                self.assertEqual((got["why"], got["subclasses"]), (why, []))
                self.assertIn(words, got["say"])

    def test_a_book_read_by_an_older_splitter_is_read_again(self):
        data, _ = pdfs.CASES["word_like"]()
        got = self.drop(data).body
        folder = serve.EXTRACTED / got["document"]
        fp, report = folder / "subclasses.json", folder / "_report.json"

        def age(**more):
            old = json.loads(report.read_text(encoding="utf-8"))
            old.pop("splitter")
            old["subclasses"] = [{"name": "3rd-level thing", "class": None, "features": 1, "pages": [1, 1], "nameSource": "text", **more}]
            fp.write_text('[{"name": "3rd-level thing"}]', encoding="utf-8")
            report.write_text(json.dumps(old), encoding="utf-8")

        age()
        self.assertEqual(self.drop(data).body["subclasses"], got["subclasses"])
        age()
        self.assertEqual(self.get("/api/library").body["documents"][0]["subclasses"], got["subclasses"])
        # Too thick for the list: that says so, and opening it is what reads it again.
        age()
        with mock.patch.object(shelf.refresh_small, "__defaults__", (None, None, 0, 4.0)):
            man = shelf.read_manifest(serve._shelf_paths())
            row = self.get("/api/library").body["documents"][0]
            self.assertEqual((row["stale"], row["subclasses"][0]["name"]), (True, "3rd-level thing"), man)
        # What somebody wrote into the folder by hand is kept beside the new.
        later = time.time() + 60
        os.utime(fp, (later, later))
        self.assertEqual(self.get(quote(got["subclasses"][0]["url"])).body[0]["name"], "Path of the Avalanche")
        self.assertIn("3rd-level thing", (folder / "before" / "subclasses.json").read_text(encoding="utf-8"))
        self.assertFalse(self.get("/api/library").body["documents"][0]["stale"])

    def test_a_failed_reading_leaves_the_old_one(self):
        got = self.drop(pdfs.CASES["word_like"]()[0]).body
        folder = serve.EXTRACTED / got["document"]
        before = {p.name: p.read_bytes() for p in folder.glob("*.json")}
        with mock.patch.object(split_pdf, "extract_pages", side_effect=ValueError("no")), self.assertRaises(ValueError):
            split_pdf.split(next(serve.SHELF.rglob("*.pdf")), folder)
        self.assertEqual({p.name: p.read_bytes() for p in folder.glob("*.json")}, before)


if __name__ == "__main__":
    unittest.main()
