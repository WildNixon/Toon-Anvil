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


class OnEveryScreen(Turn):
    SCREENS = ("shop", "chronicle", "rp", "pack", "settings")

    def went(self, mode, *scripts, **how):
        """A phone that has seen the fight, on Bo's turn, and went on to another screen."""
        page = self.phone("now", *scripts, **how)
        page.wait_for_selector("#modes [data-place='now']:has-text('Fight')")
        page.wait_for_selector("main .room-up, main .your-turn, main .turn-list, main .combatant")
        page.evaluate("(m) => { location.hash = m; }", mode)
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        return page

    def bos(self, page, yes=True):
        page.wait_for_selector(TURN) if yes else self.until(page, "() => !document.querySelector(\".card-up[data-kind='turn']\")")

    def test_it_is_said_wherever_they_are_once_for_the_ear(self):
        self.fight()
        page = self.went("shop", BUZZES)
        for turn, mode in enumerate(self.SCREENS):
            with self.subTest(mode):
                page.evaluate("(m) => { location.hash = m; window.buzzed.length = 0; }", mode)
                page.wait_for_selector(f"main [data-rendered='{mode}']")
                self.fight(turn=0, round=3 + turn)
                self.shows(page, "Your turn!", TURN)
                self.until(page, "() => document.title.startsWith('\u25cf')")
                self.assertEqual(page.evaluate("() => window.buzzed"), [160])
                # A hit on a foe is no new turn.
                self.fight(turn=0, round=3 + turn, showMonsterHp=True)
                self.heard_all(page)
                self.assertEqual((page.locator(CARD).count(), page.evaluate("() => window.buzzed")), (1, [160]))
                self.fight(turn=1, round=3 + turn)
                self.bos(page, False)
                self.until(page, "() => !document.title.startsWith('\u25cf')")
        self.assertEqual(page.crashed, [])

    def test_in_build_too_and_what_is_typed_stays(self):
        self.post("/api/table/forge", {"open": True}, token=self.dm)
        self.fight()
        page = self.went("build", size={"width": 1280, "height": 800})
        page.evaluate("""() => { const n = document.createElement('input'); n.id = 'half'; document.querySelector('main').append(n); n.focus(); }""")
        page.keyboard.type("Hal")
        self.fight(turn=0, round=3)
        self.shows(page, "Your turn!", TURN)
        page.keyboard.type("f")
        self.assertEqual(page.input_value("#half"), "Half")
        self.assertIn("#build", page.url)

    def test_it_leads_to_the_fight_and_is_not_said_twice_there(self):
        self.fight()
        page = self.went("shop", BUZZES)
        page.evaluate("() => { window.buzzed.length = 0; }")
        self.fight(turn=0, round=3)
        self.press(page, "To the fight", TURN)
        page.wait_for_selector("main .your-turn")
        self.assertIn("#fight", page.url)
        self.bos(page, False)
        dot = "#modes [data-place='now'][data-mark]"
        for mode in ("table", "pack", "shop"):                   # who has seen it is not told again, and the menu keeps a dot
            page.evaluate("(m) => { location.hash = m; }", mode)
            page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
            self.fight(turn=0, round=3, showMonsterHp=mode == "pack")
            self.heard_all(page)
            page.wait_for_timeout(400)
            self.assertEqual((page.locator(TURN).count(), page.get_attribute(dot, "aria-label")), (0, "Fight, your turn"), mode)
        self.fight(turn=1, round=3)
        self.until(page, "(d) => !document.querySelector(d)", dot)
        self.assertEqual(page.evaluate("() => window.buzzed"), [160])
        self.assertEqual(page.crashed, [])

    def test_put_off_it_comes_back_with_the_next_turn(self):
        self.fight()
        page = self.went("shop")
        self.fight(turn=0, round=3)
        self.press(page, "Later", TURN)
        self.bos(page, False)
        self.fight(turn=1, round=3)
        self.heard_all(page)
        self.fight(turn=0, round=4)
        self.bos(page)

    def test_a_fight_that_begins_with_them_is_one_card(self):
        self.fight(turn=0)
        page = self.phone("shop")
        self.shows(page, "The fight is on.", CARD)
        self.shows(page, "Your turn!", CARD)
        self.assertNotIn("more", page.inner_text(CARD))
        self.press(page, "Later", CARD)
        self.fight(turn=1)
        self.heard_all(page)
        self.assertNotIn("Your turn!", page.inner_text("body"))
        self.fight(turn=0, round=3)
        self.shows(page, "Your turn!", CARD)
        page.evaluate("() => { location.hash = 'sheet'; }")      # the first card stays away there; the turn is said all the same
        self.shows(page, "Your turn!", TURN)

    def test_a_save_comes_before_it(self):
        self.fight()
        page = self.went("shop")
        self.fight(turn=0, round=3)
        self.bos(page)
        self.fight(turn=0, round=3, call=cards.CALL)
        page.wait_for_selector(f"{CARD} .save-ask")

    def test_with_two_heroes_it_says_whose(self):
        self.post("/api/table/claim", {"characterId": "bo", "profileId": self.get("/api/table", token=self.kim).body["me"]["id"]}, token=self.dm)
        self.fight()
        page = self.went("shop")
        self.bos(page, False)                                    # they have seen that one
        self.fight(turn=0, round=3)
        self.shows(page, "Kim Ironhand: your turn!", TURN)
        self.fight(turn=1, round=3)
        self.shows(page, "Bo Reed: your turn!", TURN)
        self.press(page, "To the fight", TURN)
        page.wait_for_selector("main .your-turn")
        self.assertEqual(page.evaluate("async () => (await import('/core/store.js')).getState().characterId"), "bo")


class Hands(Turn):
    """The DM gives a hero to another player: both phones say so, and stay until it was read."""
    HAND = f"{CARD}[data-kind='hero']"

    def give(self, hid, token):
        me = self.get("/api/table", token=token).body["me"]["id"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": hid, "profileId": me}, token=self.dm).status, 200)

    def test_both_phones_are_told_and_no_other(self):
        self.keep("characters", cards.words.hero("ada", "Ada Reed"))
        ada = self.seat("Ada", "ada")
        kim, bo, other = (self.phone(m, token=t) for m, t in (("shop", self.kim), ("chronicle", self.bo), ("pack", ada)))
        self.give("bo", self.kim)
        self.shows(bo, "Kim plays Bo Reed now.", self.HAND)
        self.shows(bo, "You have no hero now.", self.HAND)
        self.shows(kim, "Bo Reed is yours to play now.", self.HAND)
        self.heard_all(other)
        other.wait_for_timeout(300)
        self.assertEqual(other.locator(CARD).count(), 0)
        self.press(kim, "Show me", self.HAND)
        self.until(kim, "async () => (await import('/core/store.js')).getState().characterId === 'bo' && location.hash === '#sheet'")
        self.press(bo, "To the Lobby", self.HAND)
        self.until(bo, "() => location.hash === '#lobby'")
        # And back again: with a hero left, there is only the word of it.
        self.give("bo", self.bo)
        self.shows(kim, "Bo plays Bo Reed now.", self.HAND)
        self.assertNotIn("no hero", kim.inner_text(self.HAND))
        self.press(kim, "Good", self.HAND)
        self.shows(bo, "Bo Reed is yours to play now.", self.HAND)
        self.assertEqual(kim.crashed + bo.crashed + other.crashed, [])

    def test_who_takes_one_themselves_is_not_told_so(self):
        self.keep("characters", cards.words.hero("ada", "Ada Reed"))
        kim = self.phone("lobby")
        held = []
        # The seat is theirs already, and somebody else's news comes before the answer does.
        kim.route("**/api/table/claim", lambda r: held.append((r, r.fetch())))
        kim.evaluate("() => { import('/core/session.js').then((s) => s.claim('ada')); }")
        self.until(kim, "() => true")
        for _ in range(100):
            if held:
                break
            kim.wait_for_timeout(20)
        self.post("/api/table/words", {"open": False}, token=self.dm)
        self.until(kim, "async () => (await import('/core/session.js')).me().characterIds.includes('ada')")
        kim.wait_for_timeout(300)
        held[0][0].fulfill(response=held[0][1])
        self.heard_all(kim)
        kim.wait_for_timeout(300)
        self.assertEqual(kim.locator(self.HAND).count(), 0)


if __name__ == "__main__":
    unittest.main()
