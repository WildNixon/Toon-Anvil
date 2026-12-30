"""The library goes on working in another folder.

People move the folder of the app, or let the installer bring the books of an
older copy along. The list of books says where each one lies, and it was written
in the old place.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import unittest
from pathlib import Path

from tests._harness import serve
from tests.test_pdf_import import Shelf, inbox_done
import extras
import setup_app
import shelf

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Moved(Shelf):
    def live_in(self, home: Path):
        inbox_done()
        for name, sub in (("SHELF", "library/shelf"), ("EXTRACTED", "library/extracted"), ("INBOX", "inbox"), ("MANIFEST", "library/_manifest.json")):
            setattr(serve, name, home / sub)               # the sandbox puts back what was there first
        for sub in ("library/shelf", "library/extracted", "inbox"):
            (home / sub).mkdir(parents=True, exist_ok=True)

    def setUp(self):
        super().setUp()
        self.old, self.new = self.sandbox.dir / "Old copy", self.sandbox.dir / "New copy"
        self.live_in(self.old)
        shutil.copytree(self.sandbox.data, self.old / "data")
        self.one = self.drop(pdfs.CASES["word_like"]()[0], "Rime Almanac.pdf").body
        self.two = self.drop(pdfs.CASES["machine_read"]()[0], "Lantern Folk.pdf").body
        for fp in serve.EXTRACTED.rglob("_report.json"):   # by the reader of an older version
            fp.write_text(json.dumps({**json.loads(fp.read_text(encoding="utf-8")), "splitter": 1}), encoding="utf-8")

    def files(self, home):
        return {str(p.relative_to(home)): hashlib.sha1(p.read_bytes()).hexdigest() for p in (home / "library").rglob("*") if p.is_file()}

    def move(self):
        setup_app.bring_along(self.old, self.new)
        self.live_in(self.new)

    def works(self):
        docs = {d["document"]: d for d in self.get("/api/library").body["documents"]}
        inbox_done()
        self.assertEqual([d["gone"] for d in docs.values()], [False, False])
        rows = [r for part in self.get("/api/shelf").body["categories"].values() for r in part]
        self.assertEqual([r["present"] for r in rows], [True, True])
        for book in (self.one, self.two):
            again = self.post("/api/shelf/retry", {"hash": book["hash"]})
            self.assertEqual((again.status, again.body["error"], again.body["document"]), (200, None, book["document"]))
        docs = {d["document"]: d for d in self.get("/api/library").body["documents"]}
        self.assertEqual([(d["stale"], d["gone"]) for d in docs.values()], [(False, False)] * 2, "it was read again where it is looked for")
        filed = self.post("/api/shelf/refile", {"hash": self.one["hash"], "category": "options"})
        self.assertEqual(filed.status, 200, filed.body)
        self.assertTrue((self.new / "library/shelf/options/Rime Almanac.pdf").is_file())
        self.assertEqual(self.post("/api/shelf/remove", {"hash": self.two["hash"]}).body["removed"], ["pdf", "extraction"])
        self.assertEqual([p.name for p in (self.new / "library/shelf").rglob("*.pdf")], ["Rime Almanac.pdf"])
        self.assertEqual([p.name for p in (self.new / "library/extracted").iterdir()], [self.one["document"]])

    def test_brought_along_it_works_and_the_older_copy_keeps_its_own(self):
        was = self.files(self.old)
        self.move()
        self.works()
        self.assertEqual(self.files(self.old), was)

    def test_with_the_older_copy_thrown_away(self):
        self.move()
        shutil.rmtree(self.old)
        self.works()

    def test_a_list_written_on_windows(self):
        self.move()
        shutil.rmtree(self.old)
        man = json.loads(serve.MANIFEST.read_text(encoding="utf-8"))
        for e in man["processed"].values():
            for key in ("shelfPath", "outputDir"):
                e[key] = "C:\\Games\\Toon Anvil\\library\\" + e[key].split("/library/", 1)[1].replace("/", "\\")
        serve.MANIFEST.write_text(json.dumps(man), encoding="utf-8")
        self.works()

    def test_the_list_of_books(self):
        """What is in this library, or lies in no library at all, stays as it is written."""
        library = serve.MANIFEST.parent
        for said, want in ((str(library / "shelf/options/a.pdf"), None), ("/elsewhere/a.pdf", None), ("/elsewhere/shelf/no-such-part/a.pdf", None),
                           ("/gone/library/shelf/options/a.pdf", library / "shelf/options/a.pdf"),
                           ("D:\\x\\library\\shelf\\options\\a.pdf", library / "shelf/options/a.pdf")):
            serve.MANIFEST.write_text(json.dumps({"processed": {"h": {"file": "a.pdf", "shelfPath": said}}}), encoding="utf-8")
            self.assertEqual(shelf.read_manifest({"manifest": serve.MANIFEST})["processed"]["h"]["shelfPath"], str(want or said))
        serve.MANIFEST.write_text(json.dumps({"processed": {"h": {"outputDir": "/gone/library/extracted/B", "sameAs": "/gone/library/extracted/A"}}}), encoding="utf-8")
        got = serve.read_manifest()["processed"]["h"]
        self.assertEqual((got["outputDir"], got["sameAs"]), (str(library / "extracted/B"), str(library / "extracted/A")))


if __name__ == "__main__":
    unittest.main()
