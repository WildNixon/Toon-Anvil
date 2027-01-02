"""The tools that run the tests: what they copy, what they share out, what is red.

tools/gym.py shares its work between instances: nothing may get lost there.

The browser is stood in for, so this runs without Playwright. What a page
hands over and how the shares are joined is the gym's own scenario,
`a_shared_out_run_is_the_whole_run`.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import gym  # noqa: E402
import run_tests  # noqa: E402


class TimeoutError(Exception):  # noqa: A001 - the name Playwright's own has
    pass


class Page:
    """Finishes when it has been asked `after` times, or dies instead."""

    def __init__(self, after=0, error=None, crash=False, never=False):
        self.left, self.error, self.crash, self.never = after, error, crash, never

    def wait_for_function(self, _js, timeout):
        self.left -= 1
        if self.left >= 0 or self.never:
            raise TimeoutError("not yet")
        if self.crash:
            raise RuntimeError("Target crashed\ncall log")

    def evaluate(self, js):
        return self.error if "ERROR" in js else {"ui": ["row"]}


def yes():
    return True


class Waiting(unittest.TestCase):
    def ends(self, pages, alive=None, timeout_ms=60_000):
        out = gym.wait_for_all(pages, alive or [yes] * len(pages), timeout_ms)
        return [(part, why) for part, why, _ in out]

    def test_each_share_comes_back_in_its_place(self):
        self.assertEqual(self.ends([Page(after=3), Page()]), [({"ui": ["row"]}, "")] * 2)

    def test_a_page_that_crashes_is_a_reason(self):
        fine, dead = self.ends([Page(after=2), Page(crash=True)])
        self.assertEqual(fine[1], "")
        self.assertEqual(dead, (None, "the page stopped: Target crashed"))

    def test_a_harness_error_is_a_reason(self):
        self.assertEqual(self.ends([Page(error="boom")]), [(None, "harness error: boom")])

    def test_a_server_that_stops_is_a_reason(self):
        self.assertEqual(self.ends([Page(never=True)], [lambda: False]),
                         [(None, "its server stopped")])

    def test_a_page_that_never_ends_is_a_reason(self):
        self.assertEqual(self.ends([Page(never=True)], timeout_ms=0),
                         [(None, "it never finished")])


class Sharing(unittest.TestCase):
    PLAN = {"groups": [["a", "b"], ["c"], ["d", "e"]], "mutations": [str(n) for n in range(10)]}

    def test_everything_is_shared_out_once(self):
        shares = gym.share_out(self.PLAN, ui=True, mutate=True)
        self.assertEqual([s["journeys"] for s in shares], self.PLAN["groups"])
        self.assertEqual(sorted(m for s in shares for m in s["mutations"]), self.PLAN["mutations"])
        self.assertEqual([s["logic"] for s in shares], [False, False, True])

    def test_only_what_was_asked_for(self):
        shares = gym.share_out(self.PLAN, ui=False, mutate=True)
        self.assertEqual([s["journeys"] for s in shares], [[], [], []])
        shares = gym.share_out(self.PLAN, ui=True, mutate=False)
        self.assertEqual([s["mutations"] for s in shares], [[], [], []])


def plant(root: Path, *names, text="x"):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class Copying(unittest.TestCase):
    """A copy lies in the temp folder, where anybody may read it."""

    WANTED = ("app/app.js", "app/data/a.json", "tools/table.py", "examples/a.html",
              "serve.py", "VERSION", "library/_vectors.json")
    MINE = ("secrets.json", "my.secrets.json", "library/shelf/settings/book.pdf",
            "library/extracted/book/spell.json", "library/corpus/a.json", "library/_manifest.json",
            "inbox/homebrew.pdf", "data/characters/kim.json", "out/foundry/a.md", "srd_raw/a.md",
            "venv/lib/a.py", ".git/config", ".claude/worktrees/w/secrets.json",
            "a-folder-of-next-year/a.txt")

    def test_only_what_a_server_needs(self):
        with tempfile.TemporaryDirectory() as td:
            here, temp = Path(td, "here"), Path(td, "temp")
            temp.mkdir()
            plant(here, *self.WANTED, *self.MINE, "tools/__pycache__/table.pyc")
            with mock.patch.object(gym, "ROOT", here), \
                    mock.patch.object(gym.tempfile, "mkdtemp", lambda **_: str(temp)):
                gym.build_instance()
            self.assertEqual(sorted(p.relative_to(temp).as_posix() for p in temp.rglob("*") if p.is_file()),
                             sorted(self.WANTED))
            self.assertEqual(list((temp / "data").iterdir()), [])


class SideBySide(unittest.TestCase):
    """tools/run_tests.py: what is red, and that no file is left out."""

    CASE = "import unittest\nclass T(unittest.TestCase):\n    def test(self): {}\n"

    def run_one(self, text, **kw):
        with tempfile.TemporaryDirectory() as td:
            plant(Path(td), "tests/__init__.py", text="")
            plant(Path(td), "tests/test_one.py", text=text)
            got = run_tests.run_file(Path(td, "tests/test_one.py"), Path(td), **kw)
        return got["why"], got["tests"], got["skipped"]

    def test_what_is_red(self):
        for body, want in (("pass", ("", 1, 0)), ("self.skipTest('x')", ("", 1, 1)),
                           ("self.fail()", ("red", 1, 0))):
            self.assertEqual(self.run_one(self.CASE.format(body)), want, body)
        self.assertEqual(self.run_one("import no_such_module")[0], "red")
        self.assertIn(self.run_one("")[0], ("red", "it ran no test"))   # 3.12 calls it red itself

    def test_one_that_never_ends_is_red(self):
        self.assertEqual(self.run_one("import time; time.sleep(60)", timeout=1)[0], "it never ended")

    def test_the_parts_together_are_every_file_once(self):
        files = run_tests.test_files()
        for n in (1, 2, 3):
            parts = [run_tests.part_of(files, f"{k}/{n}") for k in range(1, n + 1)]
            self.assertEqual(sorted(p for part in parts for p in part), sorted(files))
            # None of them has much more to do than another, or the longest is waited for alone.
            long = [sum(run_tests.seconds_of(p) for p in part) for part in parts]
            self.assertLess(max(long) - min(long), max(map(run_tests.seconds_of, files)) + 1)
        for bad in ("0/2", "3/2", "2", "a/b", "-1/2"):
            with self.subTest(part=bad), self.assertRaises(ValueError):
                run_tests.part_of(files, bad)

    def test_ci_runs_every_part(self):
        said = (ROOT / ".github/workflows/checks.yml").read_text(encoding="utf-8")
        self.assertIn('part: ["1/3", "2/3", "3/3"]', said)
        self.assertIn("run_tests.py --jobs 2 --part ${{ matrix.part }}", said)

    def test_no_file_is_left_out(self):
        have = {p for p in (ROOT / "tests").rglob("*.py") if p.name.startswith("test")}   # folders too: worldengine/
        self.assertGreater(len(have), 30)
        self.assertEqual(set(run_tests.test_files()), have)


if __name__ == "__main__":
    unittest.main()
