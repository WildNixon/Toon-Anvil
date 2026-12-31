"""A big book on its way in: written in pieces, refused in words, followed on the page."""
from __future__ import annotations

import base64
import collections
import errno
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from tests._harness import serve, table
from tests.test_pdf_import import Shelf, inbox_done, own_library
from tests.test_v36_homebrew import Bench, setUpModule, tearDownModule  # noqa: F401
import extras
import pdf_guard
import shelf

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs

HEAD = {"Content-Type": "application/pdf", "X-Filename": "book.pdf"}
Room = collections.namedtuple("Room", "total used free")
no_pdf = unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")


class During:
    def during(self, ctx):
        """Hold it until the test is over: enterContext() came with Python 3.11."""
        got = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        return got


class Line(During, Shelf):
    def packages(self):
        """As if they were installed: the reading itself is played by the test."""
        self.during(mock.patch.object(extras, "missing", return_value=[]))

    def kept(self):
        """Every file of the shelf, the hidden ones too."""
        return sorted(p.name for p in serve.SHELF.rglob("*") if p.is_file())

    def until(self, what, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = what()
            if got:
                return got
            time.sleep(0.02)
        self.fail("it did not come")

    def line(self, *heads, first=b""):
        """A line to the server with the head of an upload on it, and `first` of its body."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        self.addCleanup(s.close)
        s.sendall("\r\n".join(["POST /api/shelf HTTP/1.1", f"Host: 127.0.0.1:{self.port}", "X-Filename: book.pdf", *heads, "", ""]).encode() + first)
        return s

    def said(self, s):
        res = http.client.HTTPResponse(s)
        res.begin()
        return res.status, json.loads(res.read())

    def gone(self):
        self.until(lambda: not self.kept())


class Arrives(Line):
    def test_it_is_written_in_pieces_and_never_held_whole(self):
        size = 80 << 20
        seen = {}

        def filed(src, *_a, digest=None, **_kw):
            seen.update(size=Path(src).stat().st_size, right=shelf.file_hash(src) == digest, name=Path(src).name)
            return {"file": "book.pdf", "category": "unsorted"}

        def body():
            yield b"%PDF-1.4\n"
            left = size - 9
            while left:
                piece = bytes(min(left, 1 << 18))
                left -= len(piece)
                yield piece
        self.during(mock.patch.object(shelf, "shelve_file", filed))
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        got = self.request("POST", "/api/shelf", raw=body(), headers={**HEAD, "Content-Length": str(size)})
        most = tracemalloc.get_traced_memory()[1]
        self.assertEqual((got.status, seen["size"], seen["right"]), (200, size, True), got.raw[:200])
        self.assertLess(most, 12 << 20)
        self.assertTrue(seen["name"].endswith(".part"))
        self.gone()

    def test_a_length_that_is_missing_or_not_true(self):
        data = b"%PDF-1.4\n" + b"x" * 500
        for heads, body, status, words in (
                ((), b"", 411, "size of the PDF was not sent"),
                (("Transfer-Encoding: chunked",), b"5\r\n%PDF-\r\n0\r\n\r\n", 411, "size of the PDF was not sent"),
                (("Content-Length: -5",), data, 400, "not a number"),
                (("Content-Length: many",), data, 400, "not a number"),
                (("Content-Length: 0",), b"", 400, "empty"),
                (("Content-Length: 300",), data, 400, "More of the PDF came"),
                (("Content-Length: 5",), b"hello", 400, "not a PDF"),
                (("Content-Length: 2",), b"%P", 400, "not a PDF")):
            with self.subTest(heads=heads):
                got, answer = self.said(self.line(*heads, first=body))
                self.assertEqual(got, status, answer)
                self.assertIn(words, answer["error"])
                self.assertEqual(self.kept(), [])

    def test_a_sending_that_ends_early_leaves_nothing(self):
        s = self.line("Content-Length: 900000", first=b"%PDF-1.4\n" + b"x" * 300000)
        s.shutdown(socket.SHUT_WR)
        status, answer = self.said(s)
        self.assertEqual(status, 400)
        self.assertIn("Only a part of the PDF arrived", answer["error"])
        self.gone()
        s = self.line("Content-Length: 9000000", first=b"%PDF-1.4\n" + b"x" * 3000000)
        self.until(self.kept)
        s.close()                                              # the window is closed
        self.gone()
        with mock.patch.object(serve, "BOOK_SILENCE", 0.3):
            s = self.line("Content-Length: 9000000", first=b"%PDF-1.4\n" + b"x" * 3000000)
            self.assertIn("Only a part", self.said(s)[1]["error"])        # the wifi went, and nobody said so
        self.gone()

    def test_one_that_is_too_big_is_told_so_while_it_is_sent(self):
        with mock.patch.object(serve, "MAX_BOOK_BYTES", 1 << 20):
            got = self.request("POST", "/api/shelf", raw=b"%PDF-1.4\n" + bytes(30 << 20), headers=HEAD)
            said = self.get("/api/shelf/reading").body
            self.assertEqual((said["reading"], said["most"]), ([], 1 << 20))
        self.assertEqual(got.status, 413)
        self.assertIn("This PDF has 31 MB. A book may have 1 MB at most.", got.body["error"])
        self.assertEqual(self.kept(), [])

    def test_the_disk_is_full(self):
        data = b"%PDF-1.4\n" + bytes(5 << 20)
        room = 1 << 40
        for free in ([serve.KEEP_FREE + 1000], [room, room, 100]):   # before it, and when another book took the room meanwhile
            with self.subTest(free=free), mock.patch.object(serve.shutil, "disk_usage", side_effect=[Room(0, 0, f) for f in free]):
                got = self.request("POST", "/api/shelf", raw=data, headers=HEAD)
                self.assertEqual(got.status, 507)
                self.assertIn("The disk is full.", got.body["error"])
                self.assertEqual(self.kept(), [])
        with mock.patch.object(shelf, "shelve_file", side_effect=OSError(errno.ENOSPC, "no room")):
            got = self.request("POST", "/api/shelf", raw=data, headers=HEAD)
        self.assertEqual((got.status, self.kept()), (507, []))
        self.assertIn("The disk is full", got.body["error"])

    def test_the_disk_fills_before_the_book_is_written_down(self):
        """Moved home and on no list, the book took the room and no screen showed it."""
        self.packages()
        data = b"%PDF-1.4\n" + bytes(1 << 20)
        pages = [(1, "a gazetteer")]
        for sniff in ({"return_value": pages}, {"side_effect": pdf_guard.Heavy("time")}):
            with self.subTest(sniff=sniff), mock.patch.object(shelf, "write_manifest", side_effect=OSError(errno.ENOSPC, "no room")), \
                    mock.patch.object(pdf_guard, "run", **sniff):
                got = self.request("POST", "/api/shelf", raw=data, headers=HEAD)
            self.assertEqual((got.status, self.kept()), (507, []))
            self.assertIn("Make room, and drop it again.", got.body["error"])
        # A book of the person's own is put back where it was.
        mine = self.sandbox.dir / "mine.pdf"
        mine.write_bytes(data)
        with mock.patch.object(shelf, "write_manifest", side_effect=OSError(errno.ENOSPC, "no room")), self.assertRaises(OSError):
            shelf.shelve_file(mine, "options", origin="cli", paths=serve._shelf_paths())
        self.assertEqual((mine.read_bytes() == data, self.kept()), (True, []))

    def test_the_room_there_is_can_be_asked_first(self):
        with mock.patch.object(serve.shutil, "disk_usage", return_value=Room(0, 0, serve.KEEP_FREE + 700)):
            self.assertEqual(self.get("/api/shelf/reading").body["room"], 700)
        with mock.patch.object(serve.shutil, "disk_usage", return_value=Room(0, 0, 5)):
            self.assertEqual(self.get("/api/shelf/reading").body["room"], 0)
        with mock.patch.object(serve.shutil, "disk_usage", side_effect=OSError("cannot say")):
            self.assertIsNone(self.get("/api/shelf/reading").body["room"])

    def test_names_and_kinds_are_refused_in_plain_words(self):
        filed = self.during(mock.patch.object(shelf, "shelve_file", side_effect=lambda *_a, name, **_k: {"file": name, "category": "options"}))
        for name, kept in (("Vol..2.pdf", "Vol.2.pdf"), ("What now...pdf", "What now.pdf")):
            got = self.drop(b"%PDF-1.4\n" + name.encode(), name)
            self.assertEqual((got.status, got.body.get("name")), (200, kept), got.raw[:200])
        filed.reset_mock()
        for bad in ("../x.pdf", "a\\b.pdf", "a\nb.pdf", "x.exe", ".."):
            got = self.drop(b"%PDF-1.4\n", bad)
            self.assertEqual((got.status, got.body["error"]), (400, "The name of this file cannot be used. Give it a simple name that ends in .pdf, and drop it again."))
        for got in (self.request("POST", "/api/shelf?category=../..", raw=b"%PDF-1.4\n", headers=HEAD), self.post("/api/shelf/refile", {"hash": "a", "category": "x"})):
            self.assertEqual((got.status, got.body["error"]), (400, "The shelf has no such part. Choose Settings, Adventures, Player options, Bestiaries or Unsorted."))
        self.assertFalse(filed.called)

    def test_a_failure_nobody_foresaw_is_not_shown_raw(self):
        with mock.patch.object(shelf, "shelve_file", side_effect=FileNotFoundError(2, "No such file", "/home/kim/library/x.part")), \
                mock.patch.object(serve.sys, "stderr") as err:
            got = self.request("POST", "/api/shelf", raw=b"%PDF-1.4\n", headers=HEAD)
        self.assertEqual(got.status, 500)
        self.assertEqual(got.body["error"], "The book could not be filed. Drop it again.")
        self.assertIn("/home/kim/library/x.part", "".join(c.args[0] for c in err.write.call_args_list))

    def test_a_player_is_refused_before_a_byte_is_saved(self):
        table.open_table("The table")
        code = table.read()["code"]
        kim = self.post("/api/table/join", {"code": code, "name": "Kim"}).body["token"]
        for heads, status in (((f"X-Toon-Token: {kim}",), 403), ((), 401)):
            with self.subTest(status=status):
                # Only the head is sent: the answer does not wait for the book.
                got, answer = self.said(self.line("Content-Length: 30000000", *heads))
                self.assertEqual(got, status, answer)
                # And with the book pushed after it the words still arrive.
                got = self.request("POST", "/api/shelf", raw=b"%PDF-1.4\n" + bytes(30 << 20), headers={**HEAD, **dict(h.split(": ") for h in heads)})
                self.assertEqual(got.status, status)
                self.assertTrue(got.body["error"])
        self.assertFalse((serve.SHELF / ".incoming").exists())

    def test_a_table_that_opens_while_a_book_arrives_takes_the_leave_back(self):
        """Allowed at its head, with no table open. The DM opens one, and the rest comes from a stranger."""
        with mock.patch.object(shelf, "shelve_file") as filed:
            s = self.line("Content-Length: 3000009", first=b"%PDF-1.4\n" + b"x" * 1000000)
            self.until(self.kept)
            table.open_table("The table")
            s.sendall(b"x" * 2000000)
            status, answer = self.said(s)
        self.assertEqual((status, sorted(answer), filed.called), (401, ["error", "needsJoin"], False), answer)
        self.gone()

    def test_a_table_that_opens_while_a_book_is_read_keeps_the_answer(self):
        def filed(*_a, **_k):
            table.open_table("The table")
            return {"file": "The DM's own name.pdf", "category": "settings", "alreadyKnown": True}
        with mock.patch.object(shelf, "shelve_file", filed):
            got = self.request("POST", "/api/shelf", raw=b"%PDF-1.4\n" + b"x" * 500, headers=HEAD)
        self.assertEqual((got.status, sorted(got.body)), (401, ["error", "needsJoin"]))

    def test_a_book_moved_to_another_part_never_takes_the_place_of_one_of_its_name(self):
        self.packages()
        with mock.patch.object(shelf, "split", side_effect=lambda pdf, folder, digest: {"outputDir": str(folder), "written": {}, "pages": 1}):
            hashes = [self.request("POST", f"/api/shelf?category={part}", raw=b"%PDF-1.4\n" + part.encode(), headers={**HEAD, "X-Filename": "Same.pdf"}).body["hash"]
                      for part in ("settings", "adventures")]
        self.assertEqual(self.post("/api/shelf/refile", {"hash": hashes[0], "category": "adventures"}).status, 200)
        done = serve.read_manifest()["processed"]
        self.assertEqual([Path(done[h]["shelfPath"]).read_bytes() for h in hashes], [b"%PDF-1.4\nsettings", b"%PDF-1.4\nadventures"])
        self.assertEqual([done[h]["file"] for h in hashes], ["Same (2).pdf", "Same.pdf"])
        # Where it lies already, it keeps its name.
        self.assertEqual(self.post("/api/shelf/refile", {"hash": hashes[0], "category": "adventures"}).status, 200)
        self.assertEqual(self.kept(), ["Same (2).pdf", "Same.pdf"])
        self.assertEqual(self.post("/api/shelf/remove", {"hash": hashes[1]}).status, 200)
        self.assertEqual(self.kept(), ["Same (2).pdf"])

    def test_two_servers_over_one_folder_lose_no_book(self):
        """The list is read, changed and written by one of them at a time, and no name is taken twice."""
        work = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import extras, shelf
extras.missing = lambda *_: []
shelf.split = lambda pdf, folder, digest: {"outputDir": str(folder), "written": {}, "pages": 1}
top, me = Path(sys.argv[2]), sys.argv[3]
paths = {"shelf": top / "shelf", "extracted": top / "extracted", "manifest": top / "_manifest.json"}
print("ready", flush=True)
sys.stdin.readline()
for n in range(25):
    src = top / f"{me}-{n}.part"
    src.write_bytes(f"%PDF-{me}-{n}".encode())
    shelf.shelve_file(src, "options", origin="upload", name="Same.pdf", paths=paths)
"""
        both = [subprocess.Popen([sys.executable, "-c", work, str(Path(shelf.__file__).parent), str(self.sandbox.dir), me],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for me in "ab"]
        for p in both:
            p.stdout.readline()
        for p in both:
            p.stdin.write("go\n")
            p.stdin.flush()
        said = [p.communicate(timeout=90)[1] for p in both]
        self.assertEqual([p.returncode for p in both], [0, 0], said)
        done = serve.read_manifest()["processed"]
        self.assertEqual((len(done), len(self.kept()), len({e["shelfPath"] for e in done.values()})), (50, 50, 50))
        self.assertTrue(all(shelf.file_hash(Path(e["shelfPath"])) == d for d, e in done.items()))

    def test_what_a_dead_server_left_is_cleared_at_the_start(self):
        part = serve.SHELF / ".incoming" / "abc.part"
        half = serve.EXTRACTED / "Book" / ".new-1"
        kept = serve.EXTRACTED / "Book" / "_report.json"
        for d in (part.parent, half):
            d.mkdir(parents=True)
        part.write_bytes(b"%PDF-")
        kept.write_text("{}", encoding="utf-8")
        for old in (part, half, kept):
            os.utime(old, (time.time() - 3600,) * 2)
        serve.clear_leftovers()
        self.assertEqual((part.exists(), half.exists(), kept.exists()), (False, False, True))

    def test_a_second_server_leaves_what_the_first_is_at(self):
        """Another port, the same folder: what is on its way there is not left over."""
        half = serve.EXTRACTED / "Book" / ".new-1"
        half.mkdir(parents=True)
        s = self.line("Content-Length: 3000009", first=b"%PDF-1.4\n" + b"x" * 2000000)
        (name,) = self.until(self.kept)
        part = serve.SHELF / ".incoming" / name
        with mock.patch.object(serve, "_coming", set()):       # as the second one sees it
            serve.clear_leftovers()
        self.assertTrue(part.exists() and half.exists())
        # A book can wait long for its turn. The first server says that it is still at it.
        os.utime(part, (time.time() - 3600,) * 2)
        serve.clear_leftovers()
        with mock.patch.object(serve, "_coming", set()):
            serve.clear_leftovers()
        self.assertTrue(part.exists())
        with mock.patch.object(shelf, "shelve_file", return_value={"file": "book.pdf", "category": "options"}):
            s.sendall(b"x" * 1000000)
            self.assertEqual(self.said(s)[0], 200)
        self.gone()
        self.until(lambda: not serve._coming)                   # it lets go just after its answer

    def test_the_server_stays_while_a_book_is_read_for_somebody_who_left(self):
        srv = mock.Mock()
        self.during(mock.patch.multiple(serve, IDLE_NAP=0.01, LAST_SEEN=time.time() - 9999))
        self.during(mock.patch.object(serve, "_overslept", return_value=False))
        with mock.patch.object(pdf_guard, "reading", return_value=[{"hash": "a"}]) as asked:
            watch = threading.Thread(target=serve._idle_watch, args=(srv, 0.05), daemon=True)
            watch.start()
            self.until(lambda: asked.call_count > 2)
            self.assertFalse(srv.shutdown.called)
        self.until(lambda: srv.shutdown.called)
        watch.join(5)


@no_pdf
class Together(Line):
    def both(self, *books):
        got = [None] * len(books)

        def one(i, data):
            got[i] = self.drop(data)
        lines = [threading.Thread(target=one, args=(i, data)) for i, data in enumerate(books)]
        for x in lines:
            x.start()
        for x in lines:
            x.join()
        return got

    def test_two_books_of_one_name_at_once(self):
        a, b = pdfs.CASES["word_like"]()[0], pdfs.CASES["machine_read"]()[0]
        really = shelf._unique_dest
        with mock.patch.object(shelf, "_unique_dest", side_effect=lambda d: [really(d), time.sleep(0.4)][0]):
            got = self.both(a, b)
        self.assertEqual([r.status for r in got], [200, 200])
        self.assertEqual(self.kept(), ["book (2).pdf", "book.pdf"])
        self.assertEqual(len({r.body["document"] for r in got}), 2)

    def test_the_same_book_twice_is_read_once_and_the_second_can_follow(self):
        data = pdfs.CASES["word_like"]()[0]
        readers = self.during(mock.patch.object(pdf_guard, "_start", side_effect=pdf_guard._start))
        got = sorted(self.both(data, data), key=lambda r: r.status)
        self.assertEqual([r.status for r in got], [200, 409])
        self.assertEqual(got[1].body["hash"], got[0].body["hash"])
        self.assertEqual([c.args[0][0] for c in readers.call_args_list].count("book"), 1)
        later = self.get(f"/api/shelf/book/{got[1].body['hash']}").body
        self.assertEqual(later["subclasses"], got[0].body["subclasses"])
        self.assertEqual(self.get("/api/shelf/book/nothing").status, 404)

    def test_the_table_plays_on_while_a_book_is_read(self):
        self.during(mock.patch.multiple(pdf_guard, SILENCE=4.0))
        got = []
        t = threading.Thread(target=lambda: got.append(self.request("POST", "/api/shelf", raw=pdfs.endless(), headers={**HEAD, "X-Upload": "mine"})))
        t.start()
        row = self.until(lambda: self.get("/api/shelf/reading").body["reading"])[0]
        self.assertEqual(row["upload"], "mine")
        self.assertEqual(self.post("/api/shelf/remove", {"hash": row["hash"]}).status, 409)
        self.assertEqual(self.get(f"/api/shelf/book/{row['hash']}").status, 404)
        # A save waits for the disk, and that of a busy computer can stand still for a second or two.
        # That is no reading of a book in the way, so it is counted apart.
        disk, sync = [], os.fsync

        def timed(fd):
            start = time.monotonic()
            sync(fd)
            disk.append(time.monotonic() - start)
        self.during(mock.patch.object(os, "fsync", timed))
        slow = (0, 0)
        while t.is_alive():
            disk.clear()
            start = time.monotonic()
            self.assertEqual(self.get("/api/changes?since=0").status, 200)
            self.assertEqual(self.put("/api/characters/kim", {"id": "kim", "name": "Kim"}).status, 200)
            waited = sum(disk)
            slow = max(slow, (time.monotonic() - start - waited, waited))
            time.sleep(0.05)
        self.assertLess(slow[0], 1.0, f"and {slow[1]:.2f} s for the disk")
        self.assertEqual(got[0].body["why"], "heavy")

    def test_a_book_whose_reading_was_cut_off_is_read_at_the_next_visit(self):
        data, _want = pdfs.CASES["word_like"]()
        src = self.sandbox.dir / "book.pdf"
        src.write_bytes(data)
        with mock.patch.object(shelf, "read_book", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            shelf.shelve_file(src, origin="upload", paths=serve._shelf_paths())      # the app is closed
        (digest,) = serve.read_manifest()["processed"]
        self.assertIn("not read to its end", self.get(f"/api/shelf/book/{digest}").body["say"])
        self.get("/api/library")
        inbox_done()
        got = self.get(f"/api/shelf/book/{digest}").body
        self.assertEqual(([s["name"] for s in got["subclasses"]], got["why"]), (["Path of the Avalanche"], None))
        self.assertEqual(self.kept(), ["book.pdf"])

    def cut_off(self, data):
        """The app is closed while it reads a book. Its hash."""
        src = self.sandbox.dir / "book.pdf"
        src.write_bytes(data)
        with mock.patch.object(shelf, "read_book", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            shelf.shelve_file(src, origin="upload", paths=serve._shelf_paths())
        return shelf.file_hash(next(serve.SHELF.glob("*/book.pdf")))

    def test_a_book_that_is_read_again_is_not_moved_or_removed_meanwhile(self):
        digest = self.cut_off(pdfs.CASES["word_like"]()[0])
        go, at = threading.Event(), threading.Event()
        self.addCleanup(go.set)
        really = pdf_guard._watched

        def slow(*a):
            at.set()
            go.wait(20)
            return really(*a)
        self.during(mock.patch.object(pdf_guard, "_watched", slow))
        t = threading.Thread(target=lambda: self.post("/api/shelf/retry", {"hash": digest}))
        t.start()
        at.wait(10)
        for route in ("remove", "refile"):
            got = self.post(f"/api/shelf/{route}", {"hash": digest, "category": "options"})
            self.assertEqual((got.status, got.body.get("busy")), (409, True), got.body)
        go.set()
        t.join(20)
        self.assertEqual(len(self.get(f"/api/shelf/book/{digest}").body["subclasses"]), 1)
        self.assertEqual(self.post("/api/shelf/remove", {"hash": digest}).body["removed"], ["pdf", "extraction"])

    def test_what_a_removed_book_gave_does_not_stay(self):
        """Removed in the moment before the reading shows, or after it."""
        digest = self.cut_off(pdfs.CASES["word_like"]()[0])
        really = shelf.read_book
        man = serve.read_manifest()

        def removed(pdf, *a, gone=True):
            new = really(pdf, *a)
            if gone:
                Path(pdf).unlink()
            serve.write_manifest({"processed": {}})
            return new
        with mock.patch.object(shelf, "read_book", removed):
            self.assertEqual(self.post("/api/shelf/retry", {"hash": digest}).status, 404)
        self.assertEqual(list(serve.EXTRACTED.iterdir()), [])
        # A list that was lost is no removal: the PDF is there, and so is what it gave.
        digest = self.cut_off(pdfs.CASES["word_like"]()[0])
        with mock.patch.object(shelf, "read_book", lambda *a: removed(*a, gone=False)):
            self.post("/api/shelf/retry", {"hash": digest})
        self.assertEqual(len(list(serve.EXTRACTED.iterdir())), 1)
        self.assertTrue(man)

    def test_the_disk_fills_after_the_reading(self):
        """What it gave is there, and the list still says it is not. Dropped again, it is right."""
        data = pdfs.CASES["word_like"]()[0]
        really, calls = shelf.write_manifest, []

        def second_fails(*a):
            calls.append(1)
            if len(calls) == 2:
                raise OSError(errno.ENOSPC, "no room")
            really(*a)
        with mock.patch.object(shelf, "write_manifest", second_fails):
            self.assertEqual(self.drop(data).status, 507)
        self.assertEqual(self.kept(), ["book.pdf"])
        # As with a book that was read before, whose folder the list knows.
        man = serve.read_manifest()
        (entry,) = man["processed"].values()
        entry["outputDir"] = str(next(serve.EXTRACTED.iterdir()))
        serve.write_manifest(man)
        self.assertEqual(self.drop(data).body["error"], None)
        self.assertEqual(self.kept(), ["book.pdf"])

    def test_a_disk_that_fills_in_the_middle_does_not_make_the_book_damaged(self):
        data = pdfs.CASES["word_like"]()[0]
        with mock.patch.object(shelf, "split", side_effect=pdf_guard.Unread("OSError", "[Errno 28] No space left on device")):
            got = self.drop(data).body
        self.assertEqual((got["why"], got["say"]), ("full", "The disk was full while this PDF was read. Make room, and drop it again."))
        self.assertEqual(self.drop(data).body["why"], None)

    def test_the_reader_says_how_many_pages_there_are(self):
        seen = []
        really = pdf_guard._watched

        def watched(job, ask, mine):
            try:
                return really(job, ask, mine)
            finally:
                seen.extend((r["job"], r["page"], r["pages"]) for r in pdf_guard.reading())
        self.during(mock.patch.object(pdf_guard, "_watched", watched))
        self.drop(pdfs.big_book(8)[0])
        job, page, pages = seen[-1]
        self.assertEqual((job, page), ("book", pages))
        self.assertGreaterEqual(pages, 8)

    def test_a_book_that_is_read_again_says_how_many_pages_there_are(self):
        """After a restart nobody looks what kind of book it is, and only the reader itself can say it."""
        digest = self.cut_off(pdfs.big_book(8)[0])
        self.during(mock.patch.object(pdf_guard, "_lengths", {}))
        seen = []
        really = pdf_guard._watched

        def watched(job, ask, mine):
            try:
                return really(job, ask, mine)
            finally:
                seen.extend((r["job"], r["page"], r["pages"]) for r in pdf_guard.reading())
        self.during(mock.patch.object(pdf_guard, "_watched", watched))
        self.assertEqual(self.post("/api/shelf/retry", {"hash": digest}).body["error"], None)
        ((job, page, pages),) = seen
        self.assertEqual((job, page), ("book", pages))
        self.assertGreaterEqual(pages, 8)

    def test_what_a_book_gave_is_the_dms_at_a_table(self):
        src = self.sandbox.dir / "book.pdf"
        src.write_bytes(pdfs.CASES["word_like"]()[0])
        digest = shelf.shelve_file(src, origin="upload", paths=serve._shelf_paths())["hash"]
        table.open_table("The table")
        kim = self.post("/api/table/join", {"code": table.read()["code"], "name": "Kim"}).body["token"]
        for path in (f"/api/shelf/book/{digest}", "/api/shelf/reading"):
            for token, status in ((kim, 403), (None, 401)):
                with self.subTest(path=path, status=status):
                    got = self.get(path, token=token) if token else self.get(path)
                    self.assertEqual(got.status, status)
                    self.assertNotIn("Avalanche", json.dumps(got.body))


@no_pdf
class OnThePage(During, Bench):
    """What the person sees between the drop and the answer."""

    def setUp(self):
        super().setUp()
        own_library(self.sandbox)
        self.addCleanup(inbox_done)

    def drop_file(self, page, data, name="Volume.pdf", times=1):
        page.evaluate("""([data, name, times]) => { const f = new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], name, { type: 'application/pdf', lastModified: 5 });
          for (let i = 0; i < times; i += 1) { const dt = new DataTransfer(); dt.items.add(f);
          document.querySelector('[aria-label="Drop homebrew pages or PDF books"]')
            .dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); } }""",
                      [base64.b64encode(data).decode(), name, times])

    def slowly(self):
        """The reading waits until the test lets it go on."""
        go = threading.Event()
        self.addCleanup(go.set)
        really = shelf.split

        def split(pdf, folder, digest):
            mine = {"name": pdf.name, "page": 12, "since": time.monotonic(), "stopped": False, "job": "book", "key": digest}
            pdf_guard._lengths[digest] = 308
            pdf_guard._now[digest] = mine
            go.wait(30)
            pdf_guard._now.pop(digest, None)
            return really(pdf, folder, digest)
        self.during(mock.patch.object(shelf, "split", split))
        return go

    def test_the_stages_a_second_press_and_a_page_loaded_anew(self):
        go = self.slowly()
        sent = self.during(mock.patch.object(serve.Handler, "_receive_book", autospec=True, side_effect=serve.Handler._receive_book))
        page = self.bench()
        data = pdfs.CASES["word_like"]()[0]
        self.drop_file(page, data, times=2)
        self.shows(page, "Reading page 12 of 308.")
        self.shows(page, "You can leave this page")
        self.drop_file(page, data)
        self.assertEqual(page.locator(".hb-report").count(), 1)
        page.reload()
        self.shows(page, "Reading page 12 of 308.")
        go.set()
        self.shows(page, "Path of the Avalanche (barbarian")
        self.assertEqual(sent.call_count, 1)
        page.get_by_role("button", name="Open the review of Path of the Avalanche").click()
        page.wait_for_selector(".hb-review")
        self.assertIsNone(page.evaluate("localStorage.getItem('toonanvil.bookOnItsWay')"))

    def test_a_book_for_another_game_and_a_book_that_is_here_already(self):
        """What the reader thought of the book, and the button that says otherwise."""
        from tests import test_pdf_things as made                                  # noqa: PLC0415
        shelf_of = made.OnTheShelf()
        page = self.bench()
        self.drop_file(page, made.OtherGames.pages(None, 226, made.THREE_FIVE)["data"], "lurk.pdf")
        self.shows(page, "not fifth edition")
        page.locator(".hb-report").get_by_role("button", name="Read it as fifth edition").click()
        page.wait_for_function("![...document.querySelectorAll('.hb-report')].some((n) => n.innerText.includes('not fifth edition'))")
        one, other = shelf_of.book("One Shop"), shelf_of.book("Another Shop")
        self.drop_file(page, one, "weir.pdf")
        self.shows(page, "Also in it:")
        self.drop_file(page, other, "bought-again.pdf")
        self.shows(page, 'This is the same book as "weir.pdf"')
        self.drop_file(page, one, "weir-copy.pdf")
        self.shows(page, 'This is the same file as "weir.pdf"')
        page.locator(".hb-report").get_by_role("button", name="Show the one that is here").click()
        self.shows(page, "Here already, under another name")
        # Its feats: read here as before, and since a feat of one's own is in Build, opened for review.
        self.shows(page, 'Open the review of one, look it over and save it: Build then has it, marked "(homebrew)". You can read them here too.')
        self.assertEqual(page.locator("[aria-label='Read Barrel Rider']").count(), 1)
        page.locator("[aria-label='Open the review of Barrel Rider']").click()
        page.wait_for_selector(".hb-origin h3:text-is('Barrel Rider')")
        page.locator(".hb-report").get_by_role("button", name="File it all the same").click()
        page.wait_for_function("![...document.querySelectorAll('.hb-report')].some((n) => n.innerText.includes('This is the same book as'))")
        self.assertEqual(page.crashed, [])

    def test_a_screen_without_a_place_for_it_tells_it_in_a_toast(self):
        go = self.slowly()
        page = self.bench()
        # As the Lobby and the Deck call it.
        page.evaluate("""(data) => { const f = new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], 'Lobby.pdf');
          import('/core/shelf.js').then((m) => m.uploadPdf(f)).then((r) => { window.came = r.status; }); }""",
                      base64.b64encode(pdfs.CASES["word_like"]()[0]).decode())
        self.shows(page, "Lobby.pdf: Reading page 12 of 308.")
        go.set()
        page.wait_for_function("window.came === 200")

    def test_the_percent_while_it_is_sent_and_a_stop(self):
        page = self.bench()
        gate = threading.Event()
        self.addCleanup(gate.set)
        really = serve.Handler._receive_book

        def slow(handler, n, put):
            gate.wait(20)
            return really(handler, n, put)
        self.during(mock.patch.object(serve.Handler, "_receive_book", slow))
        self.drop_file(page, b"%PDF-1.4\n" + bytes(24 << 20))
        page.locator("[data-on-its-way]", has_text=re.compile(r"^Sending it: \d+% of 25 MB\.$")).wait_for()
        page.get_by_role("button", name="Stop Volume.pdf").click()
        self.shows(page, "You stopped it. Nothing of the PDF was kept.")
        gate.set()
        self.came(lambda: [p for p in serve.SHELF.rglob("*") if p.is_file()], [])

    def test_each_refusal_has_its_own_words(self):
        page = self.bench()
        with mock.patch.object(serve, "MAX_BOOK_BYTES", 1 << 20), mock.patch.object(serve.Handler, "_take_book") as sent:
            self.drop_file(page, b"%PDF-1.4\n" + bytes(3 << 20))
            self.shows(page, "This PDF has 4 MB. A book may have 1 MB at most.")
            self.assertFalse(sent.called)
        with mock.patch.object(serve.shutil, "disk_usage", return_value=Room(0, 0, 5)):
            self.drop_file(page, b"%PDF-1.4\n" + bytes(3 << 20), "Full.pdf")
            self.shows(page, "The disk is full.")
        # The line breaks, and the app is there: that is not "the app does not answer".
        page.route("**/api/shelf", lambda r: r.abort() if r.request.method == "POST" else r.continue_())
        self.drop_file(page, b"%PDF-1.4\n", "Broken.pdf")
        self.shows(page, "The PDF could not be sent.")
        self.assertNotIn("does not answer", page.inner_text("body"))
        page.route("**/api/**", lambda r: r.abort())
        self.drop_file(page, b"%PDF-1.4\n", "Gone.pdf")
        self.shows(page, "The app does not answer. Start it again")
        page.crashed.clear()

    def sent_before(self, page, digest, name="Volume.pdf"):
        """The page is opened anew, and this browser had sent that book."""
        page.evaluate("(n) => localStorage.setItem('toonanvil.bookOnItsWay', n)", json.dumps({"name": name, "id": "ab", "hash": digest}))
        page.reload()

    def test_a_reading_that_was_cut_off_goes_on_by_itself(self):
        page = self.bench()
        digest = Together.cut_off(self, pdfs.CASES["word_like"]()[0])
        go = self.slowly()
        self.sent_before(page, digest)
        self.shows(page, "Reading page 12 of 308.")
        self.assertEqual(page.get_by_role("button", name="Write it by hand").count(), 0)
        go.set()
        self.shows(page, "Path of the Avalanche (barbarian")
        # Read behind the page or before it, it is a new book: the card asks about it, once.
        self.shows(page, "Shall the subclasses be measured", ".hb-offer")
        self.assertIn("Found: 1 subclass", page.inner_text(".hb-offer"))
        page.get_by_role("button", name="Not now").click()
        self.press(page, "Open library")
        self.shows(page, "From your PDFs")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator(".hb-offer").count(), 0)

    def test_a_book_sent_from_the_deck_has_its_card_in_the_workshop(self):
        """The Deck and the Lobby send it with the same words of core/shelf.js, and have no card of their own."""
        page = self.bench()
        page.goto(f"{self.base}/#dm-stage")
        page.wait_for_function("() => location.hash === '#dm-stage'")
        said = page.evaluate("""async (data) => { const { uploadPdf, getAdventure } = await import('/core/shelf.js');
          const got = await uploadPdf(new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], 'Rime Almanac.pdf', { type: 'application/pdf' }));
          await fetch('/api/library'); return [got.document, got.alreadyKnown]; }""", base64.b64encode(pdfs.CASES["word_like"]()[0]).decode())
        self.assertEqual(said, ["Rime-Almanac", False])
        self.assertEqual(page.locator(".hb-offer").count(), 0)
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector(".hb-drop")
        self.press(page, "Open library")
        self.shows(page, "Read: Rime-Almanac", ".hb-offer")

    def test_the_app_is_closed_again_while_it_reads_again(self):
        page = self.bench()
        digest = Together.cut_off(self, pdfs.CASES["word_like"]()[0])
        lost = []

        def cut(route):
            lost.append(1)
            if len(lost) == 1:
                route.abort()
            else:
                route.continue_()
        page.route("**/api/shelf/retry", cut)
        self.sent_before(page, digest)
        self.shows(page, "Path of the Avalanche (barbarian")
        self.assertEqual(len(lost), 2)
        page.crashed.clear()

    def test_a_cut_off_book_that_cannot_be_read_again_says_so(self):
        page = self.bench()
        digest = Together.cut_off(self, pdfs.CASES["word_like"]()[0])
        next(serve.SHELF.glob("*/book.pdf")).unlink()
        self.sent_before(page, digest)
        self.shows(page, "This book is not read to its end")
        self.assertEqual(page.get_by_role("button", name="Write it by hand").count(), 0)

    def test_a_book_that_was_lost_with_the_app_is_said_to_be_lost(self):
        page = self.bench()
        self.sent_before(page, "0123456789abcdef")
        self.shows(page, "Nothing of this book was kept. Perhaps the app was closed before it was filed. Drop it again.")

    def test_the_app_goes_away_while_it_reads_and_comes_back(self):
        page = self.bench()
        page.evaluate("""() => { const real = window.setTimeout; window.setTimeout = (f, ms, ...a) => real(f, ms === 1000 ? 60 : ms, ...a); }""")
        data = pdfs.CASES["word_like"]()[0]

        def dies(handler, *_a):
            """The server ends while it reads: the line breaks, and only the cut off book is there."""
            page_gone.set()
            handler.connection.shutdown(socket.SHUT_RDWR)
        page_gone = threading.Event()
        shut = []
        page.route("**/api/**", lambda r: r.abort() if page_gone.is_set() and not shut else r.continue_())
        with mock.patch.object(serve.Handler, "_take_book", dies):
            self.drop_file(page, data)
            self.shows(page, "The app does not answer. Waiting for it to come back.")
            self.assertNotIn("the reading goes on, and", page.inner_text("body"))
            self.shows(page, "The app does not answer. Start it again")
        self.assertNotIn("Look for it in the library", page.inner_text("body"))
        page.crashed.clear()

    def test_a_book_for_which_there_is_no_room_is_not_sent(self):
        page = self.bench()
        with mock.patch.object(serve.shutil, "disk_usage", return_value=Room(0, 0, serve.KEEP_FREE + (1 << 20))), \
                mock.patch.object(serve.Handler, "_take_book") as sent:
            self.drop_file(page, b"%PDF-1.4\n" + bytes(3 << 20), "Full.pdf")
            self.shows(page, "The disk is full. This book has 4 MB, and there is room for 1 MB. Make room, and drop it again.")
            self.assertFalse(sent.called)

    def test_pages_that_are_pictures_are_told_once(self):
        """The rest of the book is not said to be doubtful for them."""
        p = pdfs.Press(footer="#")
        pdfs.set_out(p, pdfs.subclass("Path of the Avalanche", "barbarian", [("Loose Stone", 3), ("Snow Sense", 6), ("Slide", 10)]))
        for _ in range(2):
            p.c.showPage()
            p.c.drawImage(pdfs._picture(), 0, 0, 612, 792)
        page = self.bench()
        self.drop_file(page, p.done())
        self.shows(page, "2 pages are only pictures, and could not be read.")
        self.assertNotIn("some words may be missing", page.locator(".hb-report").first.inner_text())

    def test_what_a_book_of_whole_classes_shows(self):
        """The class is the chapter's, so nobody is asked whether it was guessed; and what Build cannot use can be read."""
        data, want = pdfs.whole_classes(plain=True)
        page = self.bench()
        self.drop_file(page, data, "Trades.pdf")
        self.shows(page, "Found 8 subclasses")
        page.locator("[aria-label='Open the review of Way of Tin']").click()
        self.shows(page, "Way of Tin", ".hb-review")
        self.assertNotIn("The class is a guess", page.inner_text(".hb-review"))
        page.locator("[aria-label='Open the review of Glass Eater']").click()
        self.shows(page, "The page names Tinker, which is not one of the twelve classes here. Choose one, or no hero can pick it in Build.")

        page.get_by_role("button", name="Show them in the library").click()
        self.shows(page, "Class options (7)")
        said = page.inner_text("body")
        self.assertIn("Whole classes (3)", said)
        self.assertIn("Build cannot use these yet. You can read them here.", said, "the class options")
        self.assertIn("Open the review of one, look it over and save it", said, "the whole classes")
        self.assertNotIn("guessed", said)
        title, _, text = want["options"][0]
        page.locator(f"[aria-label='Read {title}']").click()
        self.shows(page, text.split(". ")[0])

    def test_the_other_parts_of_a_book_can_be_read(self):
        """The row counts them, so the list has them."""
        from tests import pdf_kinds
        from tests.test_pdf_things import read
        key = pdf_kinds.KINDS["feats_2014"]()
        part = read(key)["files"]["unclassified"][0]
        page = self.bench()
        self.drop_file(page, key["data"], "Feats.pdf")
        page.get_by_role("button", name="Show them in the library").click()
        self.shows(page, "Other parts (1)")
        self.assertIn("4 feats and 1 other part", page.inner_text("body"))
        page.locator(f"[aria-label='Read {part['title'] or '(untitled)'}']").click()
        self.shows(page, " ".join(part["text"].split()[:6]))

    def test_the_deck_says_why_its_shelf_is_not_there(self):
        page = self.open("dm-deck", role="dm")
        page.route("**/api/shelf", lambda r: r.fulfill(status=500, json={"error": "not read: the disk is slow"}))
        page.reload()
        self.shows(page, "not read: the disk is slow")
        page.crashed.clear()


if __name__ == "__main__":
    unittest.main()
