"""Toon Anvil on a Python that has no packages at all.

`python -S` leaves site-packages off the path, so these run the same whether
or not the machine has numpy: the packages really are out of reach, rather
than mocked away. The app is run from a copy, so nothing here reaches data/.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests._harness import ROOT, serve
import extras
import run
import smoke

ENV = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
TOOLS = {"grade.py": "numpy", "charts.py": "matplotlib", "make_sfx.py": "numpy",
         "make_icons.py": "PIL", "make_pdf.py": "reportlab"}


def bare(*args, cwd=ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-S", *args], cwd=str(cwd), env=ENV,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60)


class TheAppStarts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="toon-anvil-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        # A name no Windows code page can print, because people have those.
        cls.copy = cls.dir / "Toon \u9f8d"
        cls.copy.mkdir()
        for name in ("run.py", "serve.py", "VERSION", "CHANGELOG.md",
                     "requirements.txt", "requirements-reports.txt"):
            shutil.copy2(ROOT / name, cls.copy)
        for name in ("app", "tools"):
            shutil.copytree(ROOT / name, cls.copy / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        cls.pdf = b"%PDF-1.4\nnot much of a book\n"
        (cls.copy / "inbox").mkdir()
        (cls.copy / "inbox" / "book.pdf").write_bytes(cls.pdf)
        # What a Windows pipe takes. The banner prints the folder's name.
        env = dict(ENV, PYTHONIOENCODING="cp1252")
        cls.app = smoke.App(cls.copy, flags=("-S",), env=env).__enter__()
        cls.addClassCleanup(cls.app.__exit__, None, None, None)

    def test_a_hero_can_be_made_and_read_back(self):
        self.assertIn(b"<title>Toon Anvil", self.app.ask("GET", "/")[1])
        hero = json.dumps({"id": "kim", "name": "Kim"}).encode()
        status, _ = self.app.ask("PUT", "/api/characters/kim", hero,
                                 {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        got = json.loads(self.app.ask("GET", "/api/characters/kim")[1])
        self.assertEqual(got["name"], "Kim")
        self.assertTrue((self.copy / "data" / "characters" / "kim.json").exists())

    def test_a_sheet_pdf_is_refused_in_words(self):
        status, body = self.app.ask("POST", "/api/pdf", b'{"sheet": {"name": "Kim"}}')
        self.assertEqual(status, 501)
        self.assertIn("reportlab is not installed", json.loads(body)["error"])

    def test_a_dropped_book_is_refused_and_not_filed(self):
        status, body = self.app.ask("POST", "/api/shelf", self.pdf,
                                    {"X-Filename": "book.pdf"})
        self.assertEqual(status, 501)
        got = json.loads(body)
        self.assertIn("pypdf and pdfplumber are not installed", got["error"])
        self.assertEqual(got["why"], "packages")
        self.assertIn("start it again", got["fix"][0])          # and what to do, for the screen
        self.assertIn(got["fix"][0], got["error"])
        self.assertEqual([p for p in (self.copy / "library" / "shelf").rglob("*")
                          if p.is_file()], [])

    def test_a_pdf_in_the_inbox_waits_for_the_packages(self):
        # Recorded as done, it would never be split once they are installed.
        got = json.loads(self.app.ask("GET", "/api/library")[1])
        self.assertEqual([f["name"] for f in got["inbox"]], ["book.pdf"])
        self.assertEqual(got["justSplit"], [])
        self.assertEqual(got["documents"], [])
        self.assertFalse((self.copy / "library" / "_manifest.json").exists())
        text = json.loads(self.app.ask("GET", "/library/inbox/book.pdf")[1])
        self.assertIn("pypdf is not installed", text["error"])


class WhatItSays(unittest.TestCase):
    def test_check_passes_and_names_what_is_off(self):
        got = bare("run.py", "--check")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertNotIn("FAIL", got.stdout)
        for words in ("reading PDFs you drop in", "saving a character sheet as PDF",
                      "requirements.txt", "numpy and matplotlib not installed",
                      "requirements-reports.txt"):
            self.assertIn(words, got.stdout)

    def test_tools_say_so_instead_of_a_traceback(self):
        for tool, package in TOOLS.items():
            with self.subTest(tool):
                got = bare(str(Path("tools") / tool))
                self.assertEqual(got.returncode, 1)
                self.assertIn(f"needs the Python package {package}", got.stderr)
                self.assertNotIn("Traceback", got.stderr)

    def test_the_shelf_tool_moves_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            book = Path(td) / "book.pdf"
            book.write_bytes(b"%PDF-1.4\n")
            for flag in ("--apply", "--dry"):
                got = bare(str(Path("tools") / "shelf.py"), flag, str(book))
                self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
                self.assertIn("Reading PDFs is off", got.stderr)
                self.assertNotIn("Traceback", got.stderr)
                self.assertTrue(book.exists())


class TheList(unittest.TestCase):
    """tools/extras.py, the requirements files and the imports agree."""

    PIP_NAME = {"PIL": "pillow"}

    def listed(self, name):
        text = (ROOT / name).read_text(encoding="utf-8")
        return set(re.findall(r"^([a-z]+)[>=]", text, re.M))

    def test_each_package_is_in_its_file(self):
        self.assertEqual(self.listed(extras.LIGHT),
                         {*extras.READ_PDF, *extras.WRITE_PDF, "truststore"})
        self.assertEqual(self.listed(extras.FULL), {*extras.REPORTS, "pillow"})
        self.assertIn("-r requirements.txt",
                      (ROOT / extras.FULL).read_text(encoding="utf-8"))

    def test_a_system_python_is_told_to_use_a_venv(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(extras.sysconfig, "get_path", return_value=td), \
                mock.patch.object(extras.sys, "prefix", sys.base_prefix), \
                mock.patch.object(extras.sys, "platform", "linux"):
            self.assertNotIn("venv", extras.install_lines()[0])
            (Path(td) / "EXTERNALLY-MANAGED").touch()
            self.assertIn("-m venv .venv", extras.install_lines()[0])

    def test_a_windows_path_with_a_space_can_be_pasted(self):
        with mock.patch.object(extras.sys, "platform", "win32"), \
                mock.patch.object(extras.sys, "executable", r"C:\Program Files\python.exe"):
            self.assertEqual(extras.install_lines(),
                             [r'& "C:\Program Files\python.exe" -m pip install '
                              "-r requirements.txt"])


class Ports(unittest.TestCase):
    def test_both_addresses_are_asked_about(self):
        # Windows and macOS let two servers hold one each. Linux does not, so
        # only the asking can be checked on it.
        asked = []

        class Fake:
            def __init__(self, *a): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def setsockopt(self, *a): pass

            def bind(self, address):
                asked.append(address[0])

        with mock.patch.object(run.socket, "socket", Fake):
            self.assertTrue(run.free_port(7801, "127.0.0.1"))
        self.assertEqual(sorted(asked), ["0.0.0.0", "127.0.0.1"])

    @unittest.skipIf(sys.platform == "win32",
                     "the flag under test is left off on Windows, where it "
                     "would take a port that is in use")
    def test_a_port_just_stopped_is_free_again(self):
        import socket
        with socket.create_server(("127.0.0.1", 0)) as srv:
            port = srv.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)) as client:
                srv.accept()[0].close()     # the server's side closes first
                client.recv(1)
        with socket.socket() as plain:      # and the port really is waiting
            with self.assertRaises(OSError):
                plain.bind(("127.0.0.1", port))
        self.assertTrue(run.free_port(port, "0.0.0.0"))

    def test_a_running_server_makes_its_port_busy_for_lan_too(self):
        from http.server import ThreadingHTTPServer
        with ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler) as srv:
            port = srv.server_address[1]
            self.assertFalse(run.free_port(port, "127.0.0.1"))
            self.assertFalse(run.free_port(port, "0.0.0.0"))


class SomethingToTry(unittest.TestCase):
    """Who has nothing of their own yet hears of the example, and where it is."""

    def said(self, *inbox):
        with tempfile.TemporaryDirectory(prefix="toon-anvil-test-") as d:
            root = Path(d)
            shutil.copytree(ROOT / "examples", root / "examples")
            (root / "inbox").mkdir()
            for name in ("README.txt", *inbox):
                (root / "inbox" / name).write_text("x", encoding="utf-8")
            out = io.StringIO()
            with mock.patch.object(run, "ROOT", root), redirect_stdout(out):
                run.run_checks()
            return out.getvalue()

    def test_the_example_is_offered_while_the_inbox_is_empty(self):
        said = self.said()
        self.assertIn("Example subclass", said)
        self.assertIn("kindled-blade-fighter", said)
        # Each step it names is on the screen.
        bench = (ROOT / "app/homebrew/homebrew-ui.js").read_text(encoding="utf-8")
        for words in ("Open library", "Try the example"):
            self.assertIn(words, said)
            self.assertIn(words, bench)

    def test_and_not_when_a_file_waits(self):
        said = self.said("mine.html")
        self.assertNotIn("Example subclass", said)
        self.assertIn("1 file(s) waiting", said)


if __name__ == "__main__":
    unittest.main()
