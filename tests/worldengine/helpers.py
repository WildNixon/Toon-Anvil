"""What the world engine's tests share: a scratch folder, what a call printed, a fresh Python, a refusal."""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import worldengine

ROOT = Path(worldengine.__file__).resolve().parent      # the engine's folder: its modules and config/
REPO = ROOT.parent                                      # where `python -m worldengine.x` is run from


class TmpCase(unittest.TestCase):
    """A test with a scratch folder of its own (self.tmp), removed when the test ends."""
    tmp_prefix = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix=self.tmp_prefix)
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def assertSays(self, text, *words, never=()):
        """text holds each of words, and none of never (a tuple)."""
        self.assertNotIsInstance(never, str)
        for word in words:
            self.assertIn(word, text)
        for word in never:
            self.assertNotIn(word, text)


def refusal(case, error, call, *words):
    """call() must be refused with this error, whose text holds each of words: that text."""
    with case.assertRaises(error, msg=f"it was to be refused with {words!r}") as caught:
        call()
    for word in words:
        case.assertIn(word, str(caught.exception))
    return str(caught.exception)


def captured(call, *args, **given):
    """call(*args, **given) with what it says kept: (what it returned, what it printed, what it wrote to stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        got = call(*args, **given)
    return got, out.getvalue(), err.getvalue()


def fresh_python(case, code, given, seed, cwd=REPO):
    """code run by a fresh Python with this hash seed and the repository on its path, given its one argument: the last
    line it printed."""
    env = dict(os.environ, PYTHONHASHSEED=str(seed), PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-c", code, given], cwd=str(cwd), env=env, capture_output=True, text=True,
                          timeout=120)
    case.assertEqual(done.returncode, 0, done.stderr)
    return done.stdout.strip().splitlines()[-1]


def numbers(**change):
    """The magic field's shipped numbers, with these parts changed."""
    import copy
    from worldengine.magic import field
    r = copy.deepcopy(field.rules())
    for key, value in change.items():
        r[key].update(value)
    return r
