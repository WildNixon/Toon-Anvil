"""A phone says that it is your turn on every screen, says it without a buzz where there is none, and both phones hear that a hero changed hands."""
from __future__ import annotations

import unittest

import tests.test_cards as cards
from tests._harness import ROOT
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

CARD = cards.CARD
TURN = f"{CARD}[data-kind='turn']"
# What the phone was told to do, kept for the test. `navigator.vibrate` is gone where a phone cannot buzz.
BUZZES = """window.buzzed = []; navigator.vibrate = (p) => { window.buzzed.push(p); return true; };"""
MUTE = """delete Navigator.prototype.vibrate; delete navigator.vibrate;"""
FLASHES = """window.flashes = 0; new MutationObserver((all) => { for (const m of all) for (const n of m.addedNodes) if (n.classList?.contains('buzz-flash')) window.flashes += 1; })
  .observe(document, { childList: true, subtree: true });"""


class Turn(cards.OnThePhone):
    """The fight of tests/test_cards.py: Kim, then Bo."""
    scripts, motion, size = (), None, None

    def page(self, **how):
        got = super().page(**how)
        for s in self.scripts:
            got.add_init_script(s)
        if self.motion:
            got.emulate_media(reduced_motion=self.motion)
        if self.size:
            got.set_viewport_size(self.size)
        return got

    def phone(self, mode, *scripts, token=None, motion=None, size=None):
        self.scripts, self.motion, self.size = scripts, motion, size
        got = self.open(mode, token=token or self.kim)
        self.heard_all(got)
        return got

    def on(self, page):
        """The fight is on and it is Bo's turn: what says so has been put away."""
        self.fight()
        self.until(page, "async () => (await import('/core/store.js')).getState().fight === true")
        self.heard_all(page)
        self.until(page, "() => !document.querySelector('.moment-fight:not(.is-asking)')")


# Only the tests of this file: the rest of the class ran in tests/test_cards.py.
for name in [n for n in dir(cards.OnThePhone) if n.startswith("test_")]:
    setattr(Turn, name, None)


class Buzz(Turn):
    def test_a_phone_that_buzzes_does_not_flash(self):
        page = self.phone("pack", BUZZES, FLASHES, motion="no-preference")
        self.on(page)
        page.evaluate("() => { window.buzzed.length = 0; }")
        self.fight(call=cards.CALL)
        self.until(page, "() => window.buzzed.length === 1")
        self.assertEqual(page.evaluate("() => [window.buzzed, window.flashes]"), [[[90, 60, 90]], 0])
        self.assertEqual(page.crashed, [])

    def test_one_that_cannot_flashes_and_takes_no_tap(self):
        page = self.phone("pack", MUTE, FLASHES, motion="no-preference")
        self.on(page)
        page.evaluate("() => { window.flashes = 0; }")
        self.fight(call=cards.CALL)
        self.until(page, "() => window.flashes === 1")
        self.until(page, "() => !document.querySelector('.buzz-flash')")
        self.assertEqual(page.evaluate("""async () => { (await import('/ui/buzz.js')).buzz(60); const n = document.querySelector('.buzz-flash');
          const s = getComputedStyle(n); return [s.position, s.pointerEvents, n.getAttribute('aria-hidden')]; }"""), ["fixed", "none", "true"])
        self.assertEqual(page.crashed, [])

    def test_nor_does_it_flash_for_who_wants_less_motion(self):
        page = self.phone("pack", MUTE, FLASHES)              # tests/test_link.py asks for less motion
        self.on(page)
        self.fight(call=cards.CALL)
        page.wait_for_selector(f"{CARD} .save-ask, main .save-ask")
        page.evaluate("async () => { (await import('/ui/buzz.js')).buzz([90, 60, 90]); }")
        self.assertEqual(page.evaluate("() => window.flashes"), 0)

    def test_one_place_buzzes(self):
        self.assertEqual([p.name for p in sorted((ROOT / "app").rglob("*.js")) if "vibrate" in p.read_text(encoding="utf-8")], ["buzz.js"])


if __name__ == "__main__":
    unittest.main()
