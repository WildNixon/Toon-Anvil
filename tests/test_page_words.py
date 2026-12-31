"""A PDF whose pages are only pictures: its words are read by this computer, and a copy goes through the reader.

The stand-in for tesseract is in _scans.py. ThisComputer tries the real thing,
wherever there is one: on Windows and macOS that is what the system brings.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer
from tests.test_pdf_import import own_library
import page_words
import pdf_guard
import serve

PDF = all(importlib.util.find_spec(m) for m in page_words.NEEDS)
if PDF:
    from tests import _scans
POSIX = os.name == "posix"
PICTURE = Path(__file__).with_name("words.png")


class ThisComputer(unittest.TestCase):
    """No package is needed for this one."""

    def test_what_it_has_reads_a_picture(self):
        how = page_words.engine()
        if not how:
            self.skipTest("this computer has no text recognition")
        words = " ".join(w[0] for line in page_words.read_pictures([PICTURE], how)[0] for w in line)
        self.assertIn("lantern", words.lower())
        self.assertIn("harbor", words.lower())

    def test_with_none_it_says_so(self):
        page_words.engine.cache_clear()
        self.addCleanup(page_words.engine.cache_clear)
        with mock.patch.object(page_words, "_tesseract", return_value=None), mock.patch.object(page_words.sys, "platform", "linux"):
            self.assertIsNone(page_words.engine())

    def test_the_limits_of_the_other_jobs_are_what_they_were(self):
        self.assertEqual((pdf_guard.SILENCE, pdf_guard.START, pdf_guard.PER_PAGE, pdf_guard.TOTAL, pdf_guard.MEGABYTES), (60.0, 120.0, 3.0, 1200.0, 1500))
        self.assertEqual(list(pdf_guard.LIMITS), ["words"])


@unittest.skipUnless(PDF and POSIX, "needs the PDF packages, and a system that runs a script as a program")
class WithAStandIn(LiveServer):
    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp(prefix="toon-anvil-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        own_library(self.sandbox)
        self.program()

    def program(self, **more):
        env = mock.patch.dict(os.environ, _scans.stand_in(self.dir / "bin", **more))
        env.start()
        self.addCleanup(env.stop)
        page_words.engine.cache_clear()
        self.addCleanup(page_words.engine.cache_clear)

    def bring(self, body, name="kiln.pdf"):
        out = self.request("POST", "/api/shelf", raw=body, headers={"Content-Type": "application/pdf", "X-Filename": name}, wait=60)
        self.assertEqual(out.status, 200, out.body)
        return out.body

    def now(self, digest, more="", **kw):
        return self.get(f"/api/shelf/words/{digest}{more}", **kw).body

    def until(self, digest, done, seconds=40):
        end = time.monotonic() + seconds
        while not done(now := self.now(digest)):
            self.assertLess(time.monotonic(), end, now)
            time.sleep(0.05)
        return now

    def read(self, digest):
        self.assertEqual(self.post("/api/shelf/words", {"hash": digest}).body["state"], "reading")
        return self.until(digest, lambda n: n["state"] != "reading")

    def test_a_scan_becomes_a_book_with_every_feature(self):
        first = self.bring(_scans.scan())
        self.assertEqual((first["why"], first["subclasses"]), ("scan", []))
        self.assertEqual(self.now(first["hash"])["engine"], "tesseract")
        now = self.read(first["hash"])
        self.assertEqual(now["state"], "done", now)
        copy = now["copy"]
        self.assertEqual([s["name"] for s in copy["subclasses"]], [_scans.NAME])
        self.assertTrue(copy["ocr"], "it says that a program read the letters")
        kept = json.loads((serve.EXTRACTED / copy["document"] / "subclasses.json").read_text(encoding="utf-8"))
        self.assertEqual([(f"Level {f['level']}: {f['name']}", f["text"].strip()) for f in kept[0]["features"]], _scans.PARTS)
        # The scan stays, and says that it has a copy.
        rows = {d["hash"]: d for d in self.get("/api/library", wait=30).body["documents"]}
        self.assertEqual(rows[first["hash"]]["wordsCopy"], copy["hash"])
        self.assertIsNone(rows[copy["hash"]]["wordsCopy"])
        self.assertEqual(list((serve.SHELF / ".incoming").glob("*")), [])
        # Without the copy the way is open again.
        self.assertEqual(self.post("/api/shelf/remove", {"hash": copy["hash"]}).status, 200)
        self.assertIsNone(self.now(first["hash"])["copy"])

    def test_pages_with_words_of_their_own_stay_as_they_are(self):
        from pypdf import PdfReader                            # noqa: PLC0415
        src, out = self.dir / "both.pdf", self.dir / "out.pdf"
        src.write_bytes(_scans.scan(before=_scans._typed()))
        made = page_words.add_words(src, out)
        self.assertEqual((made["pages"], made["read"]), (2, 1))
        was, now = PdfReader(src).pages, PdfReader(out).pages
        self.assertEqual(now[0].extract_text(), was[0].extract_text())
        self.assertEqual(was[1].extract_text().strip(), "")
        self.assertIn("Bellows Breath", now[1].extract_text())

    def test_letters_that_say_nothing_do_not_come_along(self):
        from pypdf import PdfReader                            # noqa: PLC0415
        src, out = self.dir / "bad.pdf", self.dir / "out.pdf"
        src.write_bytes(_scans._typed())
        self.program(says="h\n5\t1\t1\t1\t1\t1\t300\t300\t200\t40\t95\tClear\n")
        page_words.add_words(src, out, garbled=[1])
        self.assertEqual(PdfReader(out).pages[0].extract_text().strip(), "Clear")

    def test_no_words_and_no_program_are_told_as_what_they_are(self):
        first = self.bring(_scans.scan())
        self.program(says="nothing\n")
        self.assertIn("No words were found", self.read(first["hash"])["error"])
        (self.dir / "bin/tesseract").write_text(f"#!{sys.executable}\nraise SystemExit(2)\n")
        self.assertIn("stopped with an error", self.read(first["hash"])["error"])
        page_words.engine.cache_clear()
        with mock.patch.object(page_words, "_tesseract", return_value=None), mock.patch.object(page_words.sys, "platform", "linux"):
            self.assertIsNone(self.now(first["hash"], "?look")["engine"])
            self.assertEqual(self.post("/api/shelf/words", {"hash": first["hash"]}).status, 501)
        self.assertEqual(self.now(first["hash"], "?look")["engine"], "tesseract")

    def test_a_line_of_the_shop_on_each_page_hides_no_scan(self):
        out = self.dir / "stamp.pdf"
        out.write_bytes(_scans.scan(pages=2, stamp="Sold to Somebody Else, order 41234567, for one reader"))
        first = self.bring(out.read_bytes(), "stamped.pdf")
        self.assertEqual(first["scanned"], 2)
        now = self.read(first["hash"])
        self.assertEqual(now["state"], "done", now)
        self.assertEqual([s["name"] for s in now["copy"]["subclasses"]], [_scans.NAME])

    def test_one_scanned_page_in_a_long_book_is_kept(self):
        first = self.bring(_scans.scan(before=_scans.long(30)), "long.pdf")
        now = self.read(first["hash"])
        self.assertEqual((now["state"], now["copy"]["why"]), ("done", None), now)
        self.assertEqual(now["copy"]["wordsOf"], first["hash"])
        self.assertEqual([s["name"] for s in now["copy"]["subclasses"]], [_scans.NAME])

    def test_while_the_copy_is_sorted_it_can_be_stopped_and_the_book_stays(self):
        first = self.bring(_scans.scan())
        real, begun, go = pdf_guard._watched, threading.Event(), threading.Event()

        def slow(job, ask, mine):
            if job == "book":
                begun.set()
                while not go.wait(0.05):
                    if mine["stopped"]:
                        raise pdf_guard.Stopped()
            return real(job, ask, mine)
        with mock.patch.object(pdf_guard, "_watched", slow):
            self.post("/api/shelf/words", {"hash": first["hash"]})
            self.assertTrue(begun.wait(30))
            self.assertTrue(self.now(first["hash"])["sorting"])
            self.assertEqual(self.post("/api/shelf/remove", {"hash": first["hash"]}).status, 409)
            self.assertTrue(self.post("/api/shelf/stop", {"hash": first["hash"]}).body["stopped"])
            now = self.until(first["hash"], lambda n: n["state"] != "reading")
        self.assertEqual((now["state"], now["copy"]), ("stopped", None))
        self.assertEqual(list(serve.read_manifest()["processed"]), [first["hash"]])
        self.assertEqual(self.read(first["hash"])["state"], "done", "and it can be done again")

    def test_a_copy_from_before_stays_when_it_is_made_again_and_stopped(self):
        first = self.bring(_scans.scan())
        copy = self.read(first["hash"])["copy"]["hash"]
        self.assertEqual(self.post("/api/shelf/remove", {"hash": first["hash"]}).status, 200)
        self.bring(_scans.scan())
        begun, go, real = threading.Event(), threading.Event(), serve.Handler._shelve

        def late(*args, **kw):
            begun.set()
            go.wait(30)
            return real(*args, **kw)
        with mock.patch.object(serve.Handler, "_shelve", staticmethod(late)):
            self.post("/api/shelf/words", {"hash": first["hash"]})
            self.assertTrue(begun.wait(30))
            self.post("/api/shelf/stop", {"hash": first["hash"]})
            go.set()
            self.until(first["hash"], lambda n: n["state"] != "reading")
        entry = serve.read_manifest()["processed"][copy]
        self.assertTrue(os.path.exists(entry["shelfPath"]) and os.path.exists(entry["outputDir"]))

    def test_a_stop_as_the_reading_ends_is_not_lost(self):
        first = self.bring(_scans.scan())
        begun, go, real = threading.Event(), threading.Event(), pdf_guard._watched

        def late(job, ask, mine):
            answer = real(job, ask, mine)
            if job == "words":
                begun.set()                # it is done, and still among those that run
                go.wait(30)
            return answer
        with mock.patch.object(pdf_guard, "_watched", late):
            self.post("/api/shelf/words", {"hash": first["hash"]})
            self.assertTrue(begun.wait(30))
            self.assertTrue(self.post("/api/shelf/stop", {"hash": first["hash"]}).body["stopped"])
            go.set()
            self.assertEqual(self.until(first["hash"], lambda n: n["state"] != "reading")["state"], "stopped")

    def test_stop_counts_between_two_jobs_too(self):
        first = self.bring(_scans.scan())
        begun, go, real = threading.Event(), threading.Event(), pdf_guard.run

        def late(job, ask, key, name=""):
            answer = real(job, ask, key, name)
            if job == "words":
                begun.set()                # it is read, and no job runs
                go.wait(30)
            return answer
        with mock.patch.object(pdf_guard, "run", late):
            self.post("/api/shelf/words", {"hash": first["hash"]})
            self.assertTrue(begun.wait(30))
            self.assertTrue(self.post("/api/shelf/stop", {"hash": first["hash"]}).body["stopped"])
            go.set()
            self.assertEqual(self.until(first["hash"], lambda n: n["state"] != "reading")["state"], "stopped")
        self.assertEqual(list(serve.read_manifest()["processed"]), [first["hash"]])

    def test_a_folder_that_cannot_be_made_is_no_reading_for_ever(self):
        first = self.bring(_scans.scan())
        shutil.rmtree(serve.SHELF / ".incoming", True)
        (serve.SHELF / ".incoming").write_text("in the way", encoding="utf-8")
        self.assertEqual(self.read(first["hash"])["state"], "failed")

    def test_nothing_is_left_behind_when_it_is_stopped(self):
        import glob                                            # noqa: PLC0415
        before = set(glob.glob(f"{tempfile.gettempdir()}/toon-[pw]*"))
        first = self.bring(_scans.scan(pages=3))
        self.program(seconds=60)
        self.post("/api/shelf/words", {"hash": first["hash"]})
        self.started()
        self.post("/api/shelf/stop", {"hash": first["hash"]})
        self.until(first["hash"], lambda n: n["state"] != "reading")
        self.assertEqual(set(glob.glob(f"{tempfile.gettempdir()}/toon-[pw]*")) - before, set())

    def test_a_sheet_is_taken_whatever_the_reading_of_pictures_does(self):
        self.program(says="level\tpage\n5\t1\t1\t1\t1\t1\t1\t1\t1\t1\tnonsense\tx\n")
        out = self.request("POST", "/api/handin/pdf", raw=_scans.scan(), headers={"Content-Type": "application/pdf"}, wait=60)
        self.assertEqual((out.status, out.body.get("pictures")), (200, "unread"), out.body)

    def test_stop_ends_the_program_too(self):
        first = self.bring(_scans.scan(pages=3))
        self.program(seconds=60)
        self.assertEqual(self.post("/api/shelf/words", {"hash": first["hash"]}).status, 200)
        self.assertEqual(self.post("/api/shelf/words", {"hash": first["hash"]}).status, 409, "once is enough")
        self.assertEqual(self.post("/api/shelf/remove", {"hash": first["hash"]}).status, 409, "not while it is read")
        pids = self.started()
        self.assertTrue(self.post("/api/shelf/stop", {"hash": first["hash"]}).body["stopped"])
        self.assertEqual(self.until(first["hash"], lambda n: n["state"] != "reading")["state"], "stopped")
        self.gone(pids)

    def started(self):
        end = time.monotonic() + 20
        while not (pids := _scans.began(self.dir / "bin")):
            self.assertLess(time.monotonic(), end, "it never began")
            time.sleep(0.05)
        time.sleep(0.3)
        self.assertTrue(all(map(_scans.alive, pids)))
        return pids

    def gone(self, pids):
        end = time.monotonic() + 5
        while any(map(_scans.alive, pids)):
            self.assertLess(time.monotonic(), end, "the program lives on")
            time.sleep(0.05)

    def test_the_limit_ends_the_program_too(self):
        src = self.dir / "slow.pdf"
        src.write_bytes(_scans.scan())
        self.program(seconds=60)
        with mock.patch.dict(pdf_guard.LIMITS, {"words": (2.0, 60.0, 1.0, 60.0)}), self.assertRaises(pdf_guard.Heavy):
            pdf_guard.run("words", {"path": str(src), "copy": str(self.dir / "c.pdf")}, "k")
        pids = _scans.began(self.dir / "bin")
        self.assertTrue(pids)
        self.gone(pids)

    def test_when_the_app_is_gone_the_program_is_too(self):
        src = self.dir / "left.pdf"
        src.write_bytes(_scans.scan())
        self.program(seconds=60)
        tools = str(Path(pdf_guard.__file__).parent)
        app = subprocess.Popen([sys.executable, "-c", f"import sys; sys.path.insert(0, {tools!r}); import pdf_guard; pdf_guard.run('words', {{'path': {str(src)!r}, 'copy': {str(self.dir / 'c.pdf')!r}}}, 'k')"])
        pids = self.started()
        app.kill()
        app.wait()
        self.gone(pids)

    def test_a_long_reading_holds_up_no_other(self):
        first = self.bring(_scans.scan(pages=2))
        self.program(seconds=30)
        self.post("/api/shelf/words", {"hash": first["hash"]})
        self.started()
        said = []
        threads = [threading.Thread(target=lambda n=n: said.append(self.bring(_scans._typed() + b"\n" * n, f"t{n}.pdf")["why"])) for n in (1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(25)
        self.assertEqual(len(said), 2)
        self.assertEqual(self.now(first["hash"])["state"], "reading")
        self.post("/api/shelf/stop", {"hash": first["hash"]})
        self.until(first["hash"], lambda n: n["state"] != "reading")

    def test_at_a_table_it_is_the_dms(self):
        first = self.bring(_scans.scan())
        table = self.open_table()
        ann = self.join(table["code"], "Ann")["token"]
        for token in (ann, None):
            self.assertIn(self.get(f"/api/shelf/words/{first['hash']}", token=token).status, (401, 403))
            self.assertIn(self.post("/api/shelf/words", {"hash": first["hash"]}, token=token).status, (401, 403))
        self.assertEqual(self.get(f"/api/shelf/words/{first['hash']}", token=table["token"]).status, 200)
        self.assertEqual(self.get("/api/shelf/words/none", token=table["token"]).status, 404)

    def test_a_scanned_character_sheet_is_read_at_once(self):
        said = self.request("POST", "/api/handin/pdf", raw=_scans.scan(), headers={"Content-Type": "application/pdf"}, wait=60).body
        self.assertEqual(said["pictures"], "read")
        self.assertIn("Bellows Breath", said["text"])
        self.program(says="nothing\n")
        self.assertEqual(self.request("POST", "/api/handin/pdf", raw=_scans.scan(), headers={"Content-Type": "application/pdf"}, wait=60).body["pictures"], "unread")


@unittest.skipUnless(PDF and shutil.which("tesseract"), "needs the PDF packages and tesseract")
class WithTheRealOne(unittest.TestCase):
    def test_a_page_comes_back_with_its_titles(self):
        import split_pdf                                       # noqa: PLC0415
        with tempfile.TemporaryDirectory() as td:
            src, out = Path(td) / "scan.pdf", Path(td) / "copy.pdf"
            src.write_bytes(_scans.scan())
            page_words.engine.cache_clear()
            page_words.add_words(src, out)
            report = split_pdf.split(out, Path(td) / "book", "x")
        self.assertEqual([s["name"] for s in report["subclasses"]], [_scans.NAME])
        self.assertEqual(report["subclasses"][0]["features"], 4)


if __name__ == "__main__":
    unittest.main()
