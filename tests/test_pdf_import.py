"""What comes out of a PDF: names, classes, titles, levels and whole texts."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tests._harness import LiveServer, serve
from tests.doors import hero_page
from tests.test_v36_homebrew import Bench, setUpModule, tearDownModule  # noqa: F401
import extras
import pdf_guard
import shelf
import split_pdf

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


def flat(text):
    return re.sub(r"\s+", " ", text).strip()


def own_library(sandbox):
    """The shelf and the inbox are the tests' own too."""
    for name, sub in (("SHELF", "shelf"), ("EXTRACTED", "extracted"), ("INBOX", "inbox")):
        (sandbox.dir / sub).mkdir()
        sandbox._rebind(serve, name, sandbox.dir / sub)
    sandbox._rebind(serve, "MANIFEST", sandbox.dir / "_manifest.json")
    sandbox._rebind(serve, "_split_now", [])


def inbox_done():
    """What still reads must not find the shelf put back."""
    if serve._inbox_reader:
        serve._inbox_reader.join()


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
            self.assertNotIn("40404040", text, name)                                # the buyer goes into no file
            if name != "unclassified.json":                                         # the credits and the foot are no part of the story
                self.assertNotRegex(text, r"Atall|Not for resale", name)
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


class Shelf(LiveServer):
    def setUp(self):
        super().setUp()
        own_library(self.sandbox)

    def drop(self, data, name="book.pdf"):
        return self.post("/api/shelf", raw=data, headers={"Content-Type": "application/pdf", "X-Filename": quote(name), "X-Filename-Encoded": "1"})

    def tearDown(self):
        inbox_done()
        super().tearDown()


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Upload(Shelf):
    """From the drop to the records, as the page asks for them."""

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
        # Each row of the shelf says which folder is its own.
        rows = [r for rows in self.get("/api/shelf").body["categories"].values() for r in rows]
        self.assertEqual({r["hash"]: r["document"] for r in rows}, {x["hash"]: x["document"] for x in (a, b)})
        self.assertEqual({r["name"] for r in rows}, {"book.pdf"})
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
        self.get("/api/library")
        inbox_done()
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

    def test_an_adventure_s_answer(self):
        data, want = pdfs.adventure_book()
        got = self.drop(data, "mill.pdf").body
        self.assertEqual((got["category"], got["subclasses"], got["why"]), ("adventures", [], None))
        self.assertEqual({k["kind"]: k["count"] for k in got["kinds"]}, {"monster": 3, "magic_item": 1})
        a = got["adventure"]
        self.assertEqual((a["title"], a["sections"], a["front"]), ("The Mill at Low Water", len(want), 3))
        secs = self.get(quote(a["url"])).body
        self.assertEqual([s["title"] for s in secs], [w[0] for w in want])
        # The Deck gets the parts in their order too.
        rows = self.get(f"/api/shelf/sections/{got['slug']}").body["sections"]
        self.assertEqual([r["title"] for r in rows if r["title"] == "Developments" or r["title"].startswith("Part")],
                         ["Part 1: The Road by the Empty River", "Part 2: Under the Stones", "Developments", "Developments"])
        self.assertTrue(all(r["body"] for r in rows))
        self.assertEqual(self.get("/api/library").body["documents"][0]["adventure"], a)

    def test_the_inbox_is_read_too_and_a_failure_of_an_older_splitter_tried_again(self):
        pdf = serve.INBOX / "book.pdf"
        pdf.write_bytes(pdfs.CASES["word_like"]()[0])
        with mock.patch.object(shelf, "split", side_effect=ValueError("no")):
            self.get("/api/library")
            inbox_done()
        with mock.patch.object(shelf, "split") as again:
            self.get("/api/library")
            inbox_done()
        again.assert_not_called()                          # this splitter has tried
        man = json.loads(serve.MANIFEST.read_text(encoding="utf-8"))
        for e in man["processed"].values():
            self.assertEqual((e.pop("tried"), e["why"]), (split_pdf.VERSION, "broken"))
        serve.MANIFEST.write_text(json.dumps(man), encoding="utf-8")
        self.get("/api/library")
        inbox_done()
        docs = self.get("/api/library").body["documents"]
        self.assertEqual([s["name"] for d in docs for s in d["subclasses"]], ["Path of the Avalanche"])

    def test_a_book_sent_from_any_screen_is_named_once_as_read_just_now(self):
        start = self.get("/api/library").body
        self.assertEqual(start["justSplit"], [])
        data = pdfs.CASES["word_like"]()[0]
        got = self.drop(data, "Rime Almanac.pdf").body
        # Asking uses nothing up: the DM's tablet and the workshop each hear of it, whoever asks first.
        self.assertEqual(self.get("/api/library").body["justSplit"], ["Rime Almanac.pdf"])
        listed = self.get(f"/api/library?news={start['news']}").body
        self.assertEqual(listed["justSplit"], ["Rime Almanac.pdf"])
        self.assertEqual([(d["document"], d["source"]) for d in listed["documents"]], [(got["document"], "Rime Almanac.pdf")])
        heard = f"/api/library?news={listed['news']}"
        self.assertEqual(self.get(heard).body["justSplit"], [], "and each screen hears it once")
        self.assertTrue(self.drop(data, "Rime Almanac.pdf").body["alreadyKnown"])
        self.assertEqual(self.get(heard).body["justSplit"], [], "one that was here already is no news")
        for other in ("another-1", "x", f"{serve.RUN}-99999999999999999999", f"{serve.RUN}-\u00b2"):
            self.assertEqual(self.get(f"/api/library?news={quote(other)}").body["justSplit"], ["Rime Almanac.pdf"], "a number of another run says nothing")

    def test_only_what_was_read_and_is_still_here_is_news(self):
        self.assertTrue(self.drop(pdfs.locked(), "Locked.pdf").body["error"])
        gone = self.drop(pdfs.CASES["word_like"]()[0], "Gone.pdf").body
        self.assertEqual(self.post("/api/shelf/remove", {"hash": gone["hash"]}).status, 200)
        (serve.INBOX / "Shut.pdf").write_bytes(pdfs.locked() + b"\n")
        self.drop(pdfs.CASES["machine_read"]()[0], "Here.pdf")
        self.get("/api/library")
        inbox_done()
        got = self.get("/api/library").body
        self.assertEqual((got["justSplit"], [f["why"] for f in got["inbox"]]), (["Here.pdf"], ["locked"]))

    def test_a_failed_reading_leaves_the_old_one(self):
        got = self.drop(pdfs.CASES["word_like"]()[0]).body
        folder = serve.EXTRACTED / got["document"]
        before = {p.name: p.read_bytes() for p in folder.glob("*.json")}
        with mock.patch.object(split_pdf, "extract_pages", side_effect=ValueError("no")), self.assertRaises(ValueError):
            split_pdf.split(next(serve.SHELF.rglob("*.pdf")), folder)
        self.assertEqual({p.name: p.read_bytes() for p in folder.glob("*.json")}, before)


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Heavy(Shelf):
    """A PDF that asks for more than a book may have is stopped, in words, once."""

    def limits(self, **more):
        self.enterContext(mock.patch.multiple(pdf_guard, **more))

    def counted(self):
        """How many times a reader was started."""
        return self.enterContext(mock.patch.object(pdf_guard, "_start", side_effect=pdf_guard._start))

    def until(self, what, seconds=30):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = what()
            if got:
                return got
            time.sleep(0.05)
        self.fail("it did not come")

    def test_one_that_never_ends_is_stopped_and_read_once_only(self):
        self.limits(SILENCE=2.0)
        start = time.monotonic()
        got = self.drop(pdfs.endless()).body
        self.assertLess(time.monotonic() - start, 15)
        self.assertEqual((got["why"], got["subclasses"], got["document"]), ("heavy", [], None))
        self.assertTrue(got["say"].startswith("This PDF is too heavy to read."))
        self.assertEqual(pdf_guard.reading(), [])
        readers = self.counted()
        self.get("/api/library")
        inbox_done()
        readers.assert_not_called()
        row = self.get("/api/shelf").body["categories"]["unsorted"][0]
        self.assertEqual((row["why"], row["say"]), ("heavy", got["say"]))
        # A person can have it tried again.
        self.assertEqual(self.post("/api/shelf/retry", {"hash": got["hash"]}).body["why"], "heavy")
        self.assertEqual(readers.call_count, 1)
        self.assertEqual(self.post("/api/shelf/retry", {"hash": "nothing"}).status, 404)

    def test_the_whole_time_is_limited_too(self):
        self.limits(START=2.0, PER_PAGE=0.0)
        self.assertEqual(self.drop(pdfs.endless()).body["why"], "heavy")

    def test_one_that_swells_is_stopped_by_its_memory(self):
        self.limits(MEGABYTES=150)
        for system in {"linux", "darwin"} if sys.platform == "linux" else {sys.platform}:
            with self.subTest(system), mock.patch.object(pdf_guard.sys, "platform", system):
                data = pdfs.swollen(400 if system == "linux" else 401)
                self.assertEqual(self.drop(data).body["why"], "heavy")

    def test_memory_can_be_asked_of_a_process(self):
        with subprocess.Popen([sys.executable, "-c", "x = b'1' * 90_000_000; print(1, flush=True); input()"],
                                                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            proc.stdout.readline()
            for system in {"linux", "darwin"} if sys.platform == "linux" else {sys.platform}:
                with mock.patch.object(pdf_guard.sys, "platform", system):
                    self.assertTrue(90_000_000 < pdf_guard.held(proc) < 200_000_000, system)
            proc.communicate(b"\n")

    def test_the_library_answers_while_the_inbox_is_read(self):
        self.limits(SILENCE=4.0)
        readers = self.counted()
        (serve.INBOX / "laughs.pdf").write_bytes(pdfs.endless())
        for _ in range(3):
            start = time.monotonic()
            got = self.get("/api/library").body
            self.assertLess(time.monotonic() - start, 3)
        self.assertEqual([(r["name"], r["hash"]) for r in got["reading"]], [("laughs.pdf", got["inbox"][0]["hash"])])
        inbox_done()
        got = self.get("/api/library").body
        self.assertEqual((got["reading"], got["justSplit"], got["inbox"][0]["why"]), ([], [], "heavy"), "one that was not read is not said to be split")
        self.assertIn("too heavy", self.get("/library/inbox/laughs.pdf").body["error"])
        self.assertEqual(readers.call_count, 1)

    def test_the_bare_text_is_limited_too(self):
        # The bare text comes from another reader, which leaves out drawings in drawings.
        self.limits(START=0.0, PER_PAGE=0.0)
        # Thick, so that no computer has read it before the first look at the clock (0.4 s on a Mac).
        (serve.INBOX / "thick.pdf").write_bytes(pdfs.big_book(100)[0])
        readers = self.counted()
        for _ in range(2):
            self.assertIn("too heavy", self.get("/library/inbox/thick.pdf").body["error"])
        self.assertEqual(readers.call_count, 1)
        self.limits(START=60.0)
        serve._no_text.clear()
        # A hundred pages take about 8 s here, and more beside other work: longer than the usual wait for an answer.
        self.assertIn("Road", self.get("/library/inbox/thick.pdf", wait=60).body["text"])

    def test_a_person_can_stop_it(self):
        (serve.INBOX / "laughs.pdf").write_bytes(pdfs.endless())
        self.get("/api/library")
        r = self.until(lambda: self.get("/api/shelf/reading").body["reading"])[0]
        self.assertEqual(self.post("/api/shelf/retry", {"hash": r["hash"]}).status, 409)
        self.assertTrue(self.post("/api/shelf/stop", {"hash": r["hash"]}).body["stopped"])
        inbox_done()
        self.assertEqual(self.get("/api/library").body["inbox"][0]["why"], "stopped")
        self.assertFalse(self.post("/api/shelf/stop", {"hash": r["hash"]}).body["stopped"])

    def test_one_file_from_two_sides_is_read_once(self):
        data = pdfs.CASES["word_like"]()[0]
        (serve.INBOX / "book.pdf").write_bytes(data)
        readers = self.counted()
        with mock.patch.object(serve, "INBOX_WAIT", 0):
            self.get("/api/library")
        got = self.drop(data).body
        self.assertEqual([s["name"] for s in got["subclasses"]], ["Path of the Avalanche"])
        inbox_done()
        self.assertEqual([c.args[0][0] for c in readers.call_args_list].count("book"), 1)

    def test_an_old_book_that_got_too_heavy_is_not_tried_at_each_visit(self):
        got = self.drop(pdfs.CASES["word_like"]()[0]).body
        report = serve.EXTRACTED / got["document"] / "_report.json"
        old = json.loads(report.read_text(encoding="utf-8"))
        report.write_text(json.dumps({**old, "splitter": 1}), encoding="utf-8")
        with mock.patch.object(shelf, "split", side_effect=pdf_guard.Heavy("time")) as again:
            for _ in range(3):
                self.assertEqual(self.get(quote(got["subclasses"][0]["url"])).status, 200)
                self.get("/api/library")
                inbox_done()
        self.assertEqual(again.call_count, 1)

    def test_a_thick_honest_book_comes_in(self):
        # A start that is too short for all of it. Each page done buys more time.
        self.limits(START=4.0, PER_PAGE=2.0, SILENCE=20.0)
        data, want = pdfs.big_book()
        src = self.sandbox.dir / "atlas.pdf"
        src.write_bytes(data)
        got = shelf.found_in(shelf.shelve_file(src, origin="cli", paths=serve._shelf_paths()))
        self.assertEqual([s["name"] for s in got["subclasses"]], [w["name"] for w in want])


class Names(unittest.TestCase):
    def test_a_name_that_windows_can_make(self):
        for raw in ("CON.pdf", "nul.pdf", "Com1.x.pdf", "LPT9 .pdf", "a:b.pdf", "a?.pdf", "end..pdf", "end .pdf", "aux", "\u9f8d.pdf", "x" * 300 + ".pdf"):
            for made in (shelf.clean_name(raw), split_pdf.slug_for(raw), split_pdf.portable(raw)):
                with self.subTest(raw=raw, made=made):
                    self.assertTrue(made)
                    self.assertNotRegex(made, r'(?i)^(con|prn|aux|nul|com\d|lpt\d) *(\.|$)|[<>:"/\\|?*]|[ .]$')
        self.assertEqual(shelf.clean_name("Connor's Aux Nulls.pdf"), "Connors Aux Nulls.pdf")
        self.assertEqual(split_pdf.slug_for("Console.pdf"), "Console")


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class FromDropToSheet(Bench):
    def test_the_library_follows_a_slow_book_of_the_inbox(self):
        own_library(self.sandbox)
        self.addCleanup(inbox_done)
        tools_limits = mock.patch.multiple(pdf_guard, SILENCE=9.0)
        tools_limits.start()
        self.addCleanup(tools_limits.stop)
        page = self.bench()
        (serve.INBOX / "laughs.pdf").write_bytes(pdfs.endless())
        page.get_by_role("button", name="Open library").click()
        page.locator("[data-reading]").wait_for()
        self.assertEqual(page.locator(".hb-library").get_by_role("button", name="Stop", exact=True).count(), 1)
        # Nobody touches the page: it says by itself how the reading ended.
        page.locator(".hb-library", has_text="too heavy").wait_for(timeout=25000)
        self.assertEqual(page.locator("[data-reading]").count(), 0)
        page.get_by_role("button", name="Read again", exact=True).click()
        self.until_reading()
        page.get_by_role("button", name="Hide library").click()
        page.get_by_role("button", name="Open library").click()
        page.locator(".hb-library").get_by_role("button", name="Stop", exact=True).click()
        page.get_by_role("button", name="Read again", exact=True).wait_for()
        self.assertEqual(pdf_guard.reading(), [])

    def until_reading(self):
        self.came(lambda: len(pdf_guard.reading()), 1)

    def test_a_scanned_subclass_is_read_on_the_sheet_level_by_level(self):
        own_library(self.sandbox)
        data, (want,) = pdfs.CASES["machine_read"]()
        page = self.bench()
        self.drop_file(page, data)
        self.shows(page, "Path of the Hollow Drum (barbarian, 5 features)")
        self.shows(page, "look over the words")
        at_once = page.get_by_role("button", name="Open the review of Path of the Hollow Drum")
        if at_once.count():
            at_once.click()
        else:                              # the library, where the answer has no button of its own
            page.locator("div", has_text=re.compile("^\\+?pdf-")).last.click()
            page.get_by_role("button", name="Analyse", exact=True).last.click()
        page.wait_for_selector(".hb-review")
        page.locator(".hb-review").get_by_role("button", name=re.compile("^Save")).first.click()
        self.came(lambda: (self.sandbox.data / "homebrew" / "path-of-the-hollow-drum.json").exists(), True)
        kept = self.disk("homebrew", "path-of-the-hollow-drum")
        for f in kept["features"]:         # the review may set a list closer, and with dots
            f["text"] = re.sub(r"\n+", "\n\n", f["text"]).replace("\n\u2022 ", "\n- ")
        self.assertEqual("\n".join(wrong_with([kept], [want])), "")
        for level in (3, 6, 10, 14):
            kim = self.disk("characters", "kim")
            kim.update(ruleset="2014", classes=[{"class": "barbarian", "subclass": "path-of-the-hollow-drum", "level": level}])
            self.keep("characters", kim)
            sheet = self.page(role="player", last="kim")
            sheet.goto(f"{self.base}/#sheet")
            sheet.wait_for_selector("main [data-rendered='sheet']")
            hero_page(sheet, "features")
            self.shows(sheet, "Skin and Sinew")
            text = sheet.inner_text("main")
            for title, at, _ in want["features"]:
                self.assertEqual(title in text, at <= level, f"{title} at level {level}")
            self.contexts.pop().close()

    def drop_file(self, page, data):
        page.evaluate("""([data, name]) => { const dt = new DataTransfer();
          dt.items.add(new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], name, { type: 'application/pdf' }));
          document.querySelector('[aria-label="Drop homebrew pages or PDF books"]')
            .dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }""",
                      [base64.b64encode(data).decode(), "\u0411\u0430\u0440\u0430\u0431\u0430\u043d.pdf"])


if __name__ == "__main__":
    unittest.main()
