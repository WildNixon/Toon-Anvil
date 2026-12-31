"""The download, the installer and the start files, as a player meets them.

The ZIP is made the way GitHub makes it, unpacked, and started. The .bat files
are run for real on Windows; the one that touches the desktop only on the
machines of the checks, never on a developer's.
"""
from __future__ import annotations

import json
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests._harness import ROOT   # puts tools/ on the path
import setup_app

BATS = ("1-INSTALL-Toon-Anvil.bat", "2-RUN-Toon-Anvil.bat", "3-RUN-with-players-phones.bat")
WINDOWS = sys.platform == "win32"


def download(to: Path) -> Path:
    """What `Extract All` leaves. The rules of the working copy count, so a
    change to .gitattributes is tested before it is committed."""
    out = subprocess.run(["git", "archive", "--format=zip", "--worktree-attributes", "HEAD"],
                         cwd=ROOT, capture_output=True)
    if out.returncode:
        raise unittest.SkipTest("not a git checkout: " + out.stderr.decode(errors="replace")[:200])
    zipfile.ZipFile(io.BytesIO(out.stdout)).extractall(to)
    return to


class Download(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="toon-anvil-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dir = download(Path(cls.tmp.name, "Toon Anvil"))

    def test_it_holds_what_is_played_and_nothing_else(self):
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), sorted([
            *BATS, "ATTRIBUTION.md", "LICENSE", "NOTICE", "README.md", "VERSION", "app", "examples",
            "inbox", "library", "requirements.txt", "run.py", "serve.py", "tools", "worldengine"]))

    def test_the_first_file_in_the_folder_is_the_installer(self):
        files = sorted((p.name for p in self.dir.iterdir() if p.is_file()), key=str.lower)
        self.assertEqual(tuple(files[:3]), BATS)

    def test_no_module_is_left_out(self):
        for folder in ("app", "tools"):
            ours = {p.stem for p in (ROOT / folder).rglob("*.py")}
            # The two in the root take theirs from tools/.
            for path in [*(self.dir / folder).rglob("*.py"), *(self.dir.glob("*.py") if folder == "tools" else ())]:
                text = path.read_text(encoding="utf-8")
                for name in re.findall(r"^\s*(?:from|import) (\w+)", text, re.M):
                    if name in ours and path.parent == self.dir:
                        self.assertTrue((self.dir / folder / f"{name}.py").exists(), f"{path.name} needs {name}.py")
                    elif name in ours:
                        self.assertTrue((path.parent / f"{name}.py").exists(), f"{path.name} needs {name}.py")
        for path in (self.dir / "app").rglob("*.js"):
            for name in re.findall(r"""(?:from|import)\s*\(?\s*'(\.[^']+\.js)'""", path.read_text(encoding="utf-8")):
                if (ROOT / path.relative_to(self.dir)).parent.joinpath(name).resolve().exists():
                    self.assertTrue(path.parent.joinpath(name).exists(), f"{path.name} needs {name}")

    def test_what_the_app_keeps_offline_is_there(self):
        worker = (self.dir / "app" / "sw.js").read_text(encoding="utf-8")
        named = [n for n in re.findall(r"'\.?/([\w./-]+\.\w+)'", worker) if (ROOT / "app" / n).exists()]
        self.assertGreater(len(named), 50)
        self.assertEqual([n for n in named if not (self.dir / "app" / n).exists()], [])

    def test_the_sounds_are_answered(self):
        """Asked for on every page. The module is looked for only then, so the app starts without it."""
        code = ("import json, sys, threading, urllib.request; sys.path.insert(0, 'tools'); import serve; "
                "srv = serve.Server(('127.0.0.1', 0), serve.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start(); "
                "print(urllib.request.urlopen(f'http://127.0.0.1:{srv.server_address[1]}/api/sounds', timeout=20).status)")
        done = subprocess.run([sys.executable, "-c", code], cwd=self.dir, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.split()[-1:]), (0, ["200"]), done.stderr[-800:])

    def test_a_history_can_be_made(self):
        # serve.py reads it only when it is asked for, so starting says nothing of it.
        done = subprocess.run([sys.executable, "tools/world_history.py", "--years", "20"], cwd=self.dir, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("20 years of", done.stdout)

    def test_it_starts(self):
        check = subprocess.run([sys.executable, "run.py", "--check"], cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertNotIn("requirements-reports", check.stdout)
        shutil.copy(ROOT / "tools" / "smoke.py", self.dir / "tools")
        shutil.copy(ROOT / "tools" / "gym.py", self.dir / "tools")
        done = subprocess.run([sys.executable, "tools/smoke.py"], cwd=self.dir, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class Batches(unittest.TestCase):
    def test_windows_can_read_them(self):
        for name in BATS:
            raw = (ROOT / name).read_bytes()
            raw.decode("ascii")
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), f"{name} needs CRLF")
            text = raw.decode("ascii").lower()
            labels = set(re.findall(r"^:(\w+)", text, re.M))
            self.assertEqual(set(re.findall(r"(?:goto |call :)(\w+)", text)) - labels, set(), name)

    def test_every_icon_named_is_there_and_as_large_as_it_says(self):
        app = ROOT / "app"
        said = [(i["src"], i["sizes"]) for i in json.loads((app / "manifest.webmanifest").read_text(encoding="utf-8"))["icons"]]
        page = (app / "index.html").read_text(encoding="utf-8")
        said += [(src, src.split("-")[1].split(".")[0] + "x" + src.split("-")[1].split(".")[0])
                 for src in re.findall(r'rel="(?:apple-touch-)?icon" href="([^"]+)"', page)]
        self.assertEqual(len(said), 5)
        for src, size in said:
            body = (app / src).read_bytes()
            self.assertEqual("%dx%d" % (int.from_bytes(body[16:20], "big"), int.from_bytes(body[20:24], "big")), size, src)

    def test_the_shortcuts_start_files_that_are_there(self):
        for _, target, _ in setup_app.SHORTCUTS:
            self.assertIn(target, BATS)
        self.assertTrue((ROOT / "app/icons/toon-anvil.ico").exists())


class OlderCopy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="toon-anvil-test-")
        self.addCleanup(tmp.cleanup)
        self.old, self.new = Path(tmp.name, "old"), Path(tmp.name, "new")
        for path, text in ((self.old / "data/characters/ada.json", "ada"), (self.old / "library/mine/book.pdf", "book"),
                           (self.old / "library/_vectors.json", "old"), (self.old / "secrets.json", "key"),
                           (self.new / "library/_vectors.json", "new")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_everything_comes_along_and_nothing_is_written_over(self):
        self.assertEqual(setup_app.left_behind(str(self.old), self.new), self.old)
        setup_app.bring_along(self.old, self.new)
        for name, text in (("data/characters/ada.json", "ada"), ("library/mine/book.pdf", "book"),
                           ("library/_vectors.json", "new"), ("secrets.json", "key")):
            self.assertEqual((self.new / name).read_text(encoding="utf-8"), text)
        self.assertTrue((self.old / "data/characters/ada.json").exists())
        self.assertFalse((self.new / "data.part").exists())

    def test_it_is_not_offered_where_there_is_something_to_lose(self):
        (self.new / "data").mkdir()
        self.assertIsNone(setup_app.left_behind(str(self.old), self.new))
        self.assertIsNone(setup_app.left_behind(str(self.old), self.old))
        self.assertIsNone(setup_app.left_behind("", self.new))
        self.assertIsNone(setup_app.left_behind(str(self.old / "gone"), self.new))


@unittest.skipUnless(WINDOWS, "a .bat runs on Windows")
class OnWindows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="toon-anvil-test-", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def bat(self, folder: Path, name: str, *args: str, **env: str):
        done = subprocess.run(["cmd", "/d", "/c", name, *args], cwd=folder, capture_output=True, timeout=900,
                              stdin=subprocess.DEVNULL, env={**os.environ, "TOON_QUIET": "1", **env})
        return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")

    def test_opened_inside_the_zip_it_says_so(self):
        for name in BATS:
            shutil.copy(ROOT / name, self.tmp)
            code, said = self.bat(self.tmp, name)
            self.assertEqual(code, 1, said)
            self.assertIn("Extract All", said)
            (self.tmp / name).unlink()

    def test_with_no_python_and_no_winget_it_says_what_to_do(self):
        folder = download(self.tmp / "app")
        bare = {"PATH": str(Path(os.environ["SystemRoot"], "System32")),
                "LOCALAPPDATA": str(self.tmp), "ProgramFiles": str(self.tmp)}
        code, said = self.bat(folder, BATS[0], **bare)
        self.assertEqual(code, 1, said)
        self.assertIn("Two steps by hand", said)
        code, said = self.bat(folder, BATS[1], **bare)
        self.assertEqual(code, 1, said)
        self.assertIn("not installed yet", said)

    @unittest.skipUnless(os.environ.get("GITHUB_ACTIONS"), "it puts shortcuts on the desktop")
    def test_the_whole_way(self):
        folder = download(self.tmp / "Toon & Anvil (caf\u00e9)")
        code, said = self.bat(folder, BATS[0])
        self.assertEqual(code, 0, said)
        self.assertIn("TOON ANVIL IS INSTALLED", said)
        self.assertNotIn("NOTE:", said)
        python = folder / ".venv/Scripts/python.exe"
        self.assertEqual(subprocess.run([str(python), "-c", "import pypdf, pdfplumber, reportlab"]).returncode, 0)
        read = ("$s = New-Object -ComObject WScript.Shell; foreach ($p in 'Desktop','Programs') { "
                "$f = Join-Path ([Environment]::GetFolderPath($p)) ($env:N + '.lnk'); "
                "if (Test-Path -LiteralPath $f) { Split-Path -Leaf $s.CreateShortcut($f).TargetPath; Remove-Item -LiteralPath $f } }")
        for name, target, _ in setup_app.SHORTCUTS:
            got = subprocess.run(["powershell", "-NoProfile", "-Command", read], env={**os.environ, "N": name},
                                 capture_output=True, text=True).stdout.split()
            self.assertEqual(got, [target, target], name)
        for name in BATS[1:]:
            code, said = self.bat(folder, name, "--check")
            self.assertEqual(code, 0, said)
            self.assertIn("Everything checks out", said)
        shutil.rmtree(folder / ".venv")                        # and with no private copy
        code, said = self.bat(folder, BATS[1], "--check")
        self.assertEqual(code, 0, said)


if __name__ == "__main__":
    unittest.main()
