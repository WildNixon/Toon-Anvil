"""tools/gym.py shares its work between instances: nothing may get lost there.

The browser is stood in for, so this runs without Playwright. What a page
hands over and how the shares are joined is the gym's own scenario,
`a_shared_out_run_is_the_whole_run`.
"""
from __future__ import annotations

import sys
import unittest

from tests._harness import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import gym  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
