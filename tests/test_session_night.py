"""The pretend game night judges a tap by what became of it, and not by how fast the machine was."""
from __future__ import annotations

import unittest
from collections import Counter
from unittest import mock

from tests._harness import ROOT   # noqa: F401  (puts tools/ on the path)
import session


class Clock:
    """Time goes by only while somebody waits, so ten seconds take none."""

    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def wait_for_timeout(self, ms):
        self.now += ms / 1000


class ATap(unittest.TestCase):
    def tap(self, lands_after=None, to=None, lost=None, on=60, heal=False, told_after=None):
        """What is said of one tap of Damage, or of Heal, by a hero on 60 hit points."""
        clock = Clock()
        night = session.Night.__new__(session.Night)
        night.faults, night.wrong, night.taps, night.lossy = Counter(), [], 0, False
        night.rng = mock.Mock(randint=lambda _a, _b: 5, random=lambda: 0.9 if heal else 0.5, choice=lambda all_: all_[0])
        night.type = lambda *_: None
        clock.evaluate = lambda *_: None
        night.phones = {"kim": clock}

        def hp(_hid):
            if lost is not None and clock.now >= lost:
                night.faults["request lost"] = 1
            return to if lands_after is not None and clock.now >= lands_after else on
        night.hp = hp
        night.told = lambda: int(told_after is not None and clock.now >= told_after)
        with mock.patch.object(session, "time", clock):
            night.hits("kim")
        return night.wrong, clock.now

    def test_late_is_not_wrong(self):
        for late in (0.01, 1.5, 6):
            with self.subTest(late=late):
                self.assertEqual(self.tap(late, 55)[0], [])

    def test_a_tap_that_never_lands_or_lands_wrong_is(self):
        self.assertEqual(self.tap()[0], ["kim: 60 -5 should be 55, is 60"])
        self.assertEqual(self.tap(1.5, 57)[0], ["kim: 60 -5 should be 55, is 57"])

    def test_a_lost_one_must_change_nothing_and_is_not_waited_for_long(self):
        wrong, took = self.tap(lost=0.5)
        self.assertEqual(wrong, [])
        self.assertLess(took, 2)
        self.assertEqual(self.tap(1, 55, lost=0.5)[0], ["kim: 60 -5 should be 60, is 55"])

    def test_a_heal_at_full_is_waited_for_by_its_line_in_the_story(self):
        """It changes no number, and on a slow phone the DM's next hit came before it."""
        wrong, took = self.tap(on=session.HP_MAX, heal=True, told_after=3)
        self.assertEqual(wrong, [])
        self.assertGreaterEqual(took, 3)


if __name__ == "__main__":
    unittest.main()
