"""The DM's evening, under load and by keyboard (3.5, after the second review).

Undo opens nothing on a phone. A monster that Find says it added is in the
fight, also while the Stage still reads that. The Deck reads the pages once.
The Stage does not wait for a slow world, and moves nothing when it comes.
And whoever plays without a mouse is not sent back to the top by a reveal.
"""
from __future__ import annotations

import time
import unittest
from unittest import mock

import serve
import tests.test_words as words
from tests.test_handouts import AT, HANDOUT
from tests.test_handouts import AtTheTable as _Table
from tests.test_private import Seated

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FOE = {"id": "c1", "name": "Goblin", "side": "enemy", "kind": "monster", "hp": 7, "hpMax": 7, "init": 3, "conditions": []}
FIGHT = {"id": "current", "name": "F", "started": True, "round": 1, "turn": 0, "edit": 3, "by": "x", "combatants": [FOE]}
FOCUS = """() => { const e = document.activeElement;
  return e.matches('button') ? (e.getAttribute('aria-label') || e.innerText.trim()) : e.tagName; }"""


class HowOldAHandoutIs(Seated):
    """Only a new showing is young. serve.py keeps the age, a phone opens what is."""

    def change(self, given, was=None):
        res = self.put(f"{AT}?changed=given", {"given": given, **({"_was": {"given": was}} if was else {})}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        return self.get(AT, token=self.ann).body.get("given")

    def test_it_starts_once_for_a_new_showing_and_never_for_an_undo(self):
        self.sandbox.write_record("pages", "pg-h", {**HANDOUT, "pictureWho": "party"})
        first = {"id": "gv-1", "at": "T1", "who": "party"}
        self.assertIn("ago", self.change(first))
        import table
        table._given["gv-1"] -= 3600
        self.assertGreater(self.change(first, first)["ago"], 3000, "saved again as it was")
        second = {"id": "gv-2", "at": "T2", "who": "party"}
        self.assertLess(self.change(second)["ago"], 5)
        for again in range(2):
            self.assertEqual(self.change({**first, "back": True}), {"id": "gv-1", "at": "T1"}, "an Undo")
        self.assertIn("ago", self.change({"id": "gv-3", "at": "T3", "who": "party"}))
        table._given.clear()                                # the server was started again
        self.assertNotIn("ago", self.change({**first, "back": True}))


class Evening(_Table):
    def test_the_fight_stands_in_columns_for_a_player(self):
        hero = {"id": "c2", "name": "Bo Reed", "side": "ally", "kind": "pc", "characterId": "bo", "ac": 15, "hp": 9, "hpMax": 9,
                "init": 12, "conditions": ["Prone"]}
        self.keep("encounters", {**FIGHT, "combatants": [hero, {**FOE, "ac": 13}]})
        bo = self.open("table", token=self.bo)
        for size in ({"width": 390, "height": 844}, {"width": 1280, "height": 900}):
            bo.set_viewport_size(size)
            if size["width"] == 390:                       # on a phone they stand in the fight, behind the round
                bo.click("[data-door='fight']")
                bo.click(".f-round")
            else:
                bo.keyboard.press("Escape")
                bo.evaluate("() => { location.hash = '#table'; }")
            bo.wait_for_selector(".order .combatant.is-yours")
            rows = bo.evaluate("""() => [...document.querySelectorAll('.order .combatant')].map((r) => {
                const at = (q) => { const b = r.querySelector(q).getBoundingClientRect(); return b.top + b.height / 2; };
                const mid = r.getBoundingClientRect(); const all = ['.c-init', '.c-mark', '.c-who', '.c-hp', '.c-ac'].map(at);
                return { spread: Math.max(...all) - Math.min(...all), edge: getComputedStyle(r).borderLeftColor,
                         in: r.scrollWidth <= r.clientWidth + 1 }; })""")
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["spread"] < 4 and r["in"] for r in rows), rows)
            self.assertNotEqual(rows[0]["edge"], rows[1]["edge"], "their own line is marked")
        self.assertEqual(bo.crashed, [])

    def show(self, desk, who, parts):
        desk.click(".handout-now button:text-matches('^Show it')")
        party = desk.get_by_label("The whole party")
        party.set_checked("The whole party" in who)
        for name in ("Bo Reed", "Kim Ironhand"):
            if "The whole party" not in who:
                desk.get_by_label(name).set_checked(name in who)
        for part in ("Part 1: Come alone.", "Part 2: DMONLY"):
            desk.get_by_label(part).set_checked(part in parts)
        self.press(desk, "Show it")

    def test_undo_opens_an_older_handout_on_nobodys_phone(self):
        self.write(picture=None, shown=False)
        bo, desk = self.open("table", token=self.bo), self.desk()
        self.entry(desk)
        self.show(desk, ["The whole party"], ["Part 1: Come alone."])
        self.up(bo)
        bo.keyboard.press("Escape")
        self.up(bo, False)
        desk.wait_for_selector(".reveal-done", state="detached")
        bo.reload()
        bo.wait_for_selector("main [data-rendered='table'] button:visible")
        bo.wait_for_timeout(800)
        import table
        for restarted in (False, True):
            with self.subTest(restarted=restarted):
                self.show(desk, ["Kim Ironhand"], ["Part 2: DMONLY"])
                desk.wait_for_selector(".reveal-done")
                if restarted:
                    table._given.clear()
                self.press(desk, "Undo")
                desk.wait_for_selector(".reveal-done", state="detached")
                bo.wait_for_timeout(900)
                self.assertEqual(bo.locator(".handout").count(), 0)
        self.assertEqual(bo.crashed + desk.crashed, [])

    # ---- the fight ----

    def add_while_it_reads(self, shared, late=False):
        if shared:
            self.keep("encounters", FIGHT)
        desk = self.desk("dm-deck")
        desk.set_viewport_size({"width": 1280, "height": 900})
        real, asked = serve.Handler.do_GET, []

        def slow(handler):
            if "encounters/current" in handler.path:
                asked.append(handler.path)
                time.sleep(0 if late else 1.2)
            return real(handler)
        if late:
            # In the page and not on the server: Chromium asks one address once at a time.
            desk.evaluate("""() => { const real = window.fetch; let n = 0; window.fetch = async (...a) => {
              const res = await real(...a);
              if (String(a[0]).includes('encounters/current') && (a[1]?.method || 'GET') === 'GET' && !n++) await new Promise((r) => setTimeout(r, 1500));
              return res; }; }""")
        with mock.patch.object(serve.Handler, "do_GET", slow):
            desk.evaluate("() => { location.hash = 'dm-stage'; }")
            for _ in range(100):
                if asked:
                    break
                desk.wait_for_timeout(20)
            desk.keyboard.press("Control+k")
            desk.fill(".find input", "owlbear")
            desk.click(".find-acts button:text-is('Add to the fight')")
            desk.wait_for_function("() => window.said.some((t) => t.includes('Owlbear'))")
            desk.wait_for_timeout(1800)
        desk.keyboard.press("Escape")
        names = [c["name"] for c in self.disk("encounters", "current")["combatants"]]
        self.assertEqual(sorted(names), ["Goblin", "Owlbear"] if shared else ["Owlbear"])
        self.assertIn("Owlbear", desk.inner_text("main .cockpit-main"))
        self.assertEqual(desk.crashed, [])

    def test_a_monster_added_while_the_stage_reads_the_fight(self):
        self.add_while_it_reads(True)

    def test_the_same_when_there_is_no_fight_yet(self):
        self.add_while_it_reads(False)

    def test_an_answer_that_comes_late_is_not_put_over_it(self):
        self.add_while_it_reads(True, late=True)

    # ---- switching seats ----

    def test_the_stage_hears_of_a_monster_after_the_seat_was_switched_on_a_heros_screen(self):
        # No table, as before it opens. The sheet is no screen of the DM's, so
        # the switch goes on to the Stage, and that was drawn as if it was left.
        self.post("/api/table/close", {}, token=self.dm)
        page = self.open("sheet")
        page.set_viewport_size({"width": 1280, "height": 900})
        page.click("#seat")
        page.wait_for_selector("main .desk .board")                   # no session was played: Main is "Get ready"
        self.assertEqual(page.evaluate("() => document.querySelector('main .desk').closest('[data-rendered]:not(main)')?.dataset.rendered"), "dm-screen")
        page.keyboard.press("Control+k")
        page.fill(".find input", "owlbear")
        page.click(".find-acts button:text-is('Add to the fight')")
        page.keyboard.press("Escape")
        page.evaluate("() => { location.hash = '#dm-screen/combat'; }")
        self.until(page, "() => document.querySelector('main').innerText.includes('Owlbear')")
        self.assertEqual(page.crashed, [])

    # ---- opening ----

    def test_the_deck_asks_for_the_pages_once(self):
        now = {"updatedAt": "2026-12-24T10:00:00.000001Z"}
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "Find the bell", "state": "open", "shown": False, "parts": [], **now})
        self.write(tonight=True, **now)
        desk = self.page(role="dm", token=self.dm)
        asked = []
        desk.on("request", lambda r: asked.append(r.url.split(self.base)[1]))
        desk.goto(f"{self.base}/#dm-deck")
        desk.wait_for_selector("main [data-rendered='dm-deck'] button:visible")
        desk.wait_for_timeout(800)
        self.assertEqual([a for a in asked if a.startswith("/api/pages")], ["/api/pages"])
        self.assertEqual(sum(a.startswith("/api/maps") for a in asked), 1)
        # The one screen reads its people, on every tab. Campaign asks for them no further time.
        self.assertLessEqual(asked.count("/api/npcs"), 2, asked)
        self.assertIn("Find the bell", desk.inner_text("main"))
        self.assertIn("The letter", desk.inner_text("[data-ready]"))
        # And what there is to link to is there for whoever comes to a field.
        field = desk.locator(".calendar-panel .event-what input").first
        field.scroll_into_view_if_needed()
        field.click()
        desk.keyboard.type("@bel")
        desk.wait_for_selector(".link-list .link-row:has-text('Find the bell')")
        self.assertLessEqual(sum(a.startswith("/api/pages") for a in asked), 2, asked)

    def slow_pages(self, seconds):
        real = serve.Handler.do_GET

        def slow(handler):
            if handler.path.startswith("/api/pages?kind="):
                time.sleep(seconds)
            return real(handler)
        return mock.patch.object(serve.Handler, "do_GET", slow)

    def test_the_stage_does_not_wait_and_nothing_moves(self):
        self.keep("campaigns", {**words.CAMPAIGN, "heard": {"day": 11, "at": ""}})
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "Find the bell", "state": "open", "shown": False, "parts": []})
        self.keep("pages", {"id": "pg-e", "campaignId": "c", "kind": "event", "day": 12, "shown": False,
                            "parts": [{"id": "p", "text": "The tax collector comes", "who": "party"}]})
        where = """() => [...document.querySelectorAll('main button, main summary')].filter((n) => n.getClientRects().length)
          .filter((n) => !n.closest('.quest-board') && n.innerText.trim() !== 'Quests')
          .map((n) => { const r = n.getBoundingClientRect(); return [n.innerText.trim(), Math.round(r.x), Math.round(r.y)]; })"""
        for width in (390, 1280):
            with self.subTest(width=width), self.slow_pages(2.5):
                desk = self.page(role="dm", token=self.dm)
                desk.set_viewport_size({"width": width, "height": 844})
                desk.goto(f"{self.base}/#dm-stage")
                desk.wait_for_selector("main .cockpit")
                desk.wait_for_timeout(500)
                before = desk.evaluate(where)
                self.assertEqual(desk.locator(".quest-board").count(), 0, "drawn before they came")
                desk.wait_for_selector(".quest-board:has-text('Find the bell')")
                self.assertEqual(desk.evaluate(where), before)
                self.assertIn("A day you planned for has come", desk.inner_text("#toast"))
        # Here when they are quick: at the top, at once.
        desk = self.desk("dm-stage")
        self.assertIn("The tax collector comes", desk.inner_text(".due-strip"))

    # ---- the keyboard ----

    def test_a_reveal_takes_the_focus_to_undo_and_on(self):
        self.write(shown=False, tonight=True)
        for i in range(3):
            self.keep("pages", {"id": f"pg-r{i}", "campaignId": "c", "kind": "lore", "name": f"Secret {i}", "shown": False,
                                "parts": [{"id": "p", "text": f"clue {i}", "who": "dm", "tonight": True}]})
        desk = self.desk("dm-stage")
        at = lambda: desk.evaluate(FOCUS)

        def reveal(what):
            desk.focus(f"[aria-label='{what}']")
            desk.keyboard.press("Enter")
            desk.wait_for_selector(".reveal-choice")
            desk.focus("[data-ready] button:text-is('To everybody')")
            desk.keyboard.press("Enter")
            desk.wait_for_selector(".reveal-done")
            desk.wait_for_function("() => document.activeElement.innerText === 'Undo'")
        reveal("Reveal Secret 1")
        desk.wait_for_selector(".reveal-done", state="detached")
        self.assertRegex(at(), "^(Reveal|Show it now)", "the row in its place")
        reveal("Reveal Secret 0")
        desk.keyboard.press("Enter")
        desk.wait_for_selector(".reveal-done", state="detached")
        desk.wait_for_function("() => document.activeElement !== document.body")
        self.assertEqual(at(), "Reveal Secret 0", "taken back, and it can be told again")
        # The last one goes, and the list with it.
        for what in ("Show it now: The letter", "Reveal Secret 0", "Reveal Secret 2"):
            reveal(what)
            desk.wait_for_selector(".reveal-done", state="detached")
        self.assertFalse(desk.locator("[data-ready]").is_visible())
        self.assertNotEqual(at(), "BODY")
        self.assertEqual(desk.crashed, [])

    def test_the_same_in_the_world_book(self):
        self.write(picture=None, shown=False)
        desk = self.desk()
        self.entry(desk)
        desk.focus(".handout-now button:text-is('Show it now')")
        desk.keyboard.press("Enter")
        desk.get_by_label("Part 1: Come alone.").check()
        desk.focus(".handout-ask button:text-is('Show it')")
        desk.keyboard.press("Enter")
        desk.wait_for_function("() => document.activeElement.innerText === 'Undo'")
        desk.wait_for_selector(".handout-now .reveal-done", state="detached")
        self.assertEqual(desk.evaluate(FOCUS), "Show it again")

    def test_somebody_typing_elsewhere_is_left_there(self):
        self.write(shown=False, tonight=True)
        desk = self.desk("dm-deck")
        desk.click("[aria-label='Show it now: The letter']")
        with self.slow_put():
            desk.click("[data-ready] button:text-is('To everybody')")
            desk.click(".calendar-panel .event-what input")
            desk.wait_for_selector(".reveal-done")
            desk.wait_for_timeout(200)
        self.assertEqual(desk.evaluate("() => document.activeElement.tagName"), "INPUT")

    def slow_put(self):
        real = serve.Handler.do_PUT
        return mock.patch.object(serve.Handler, "do_PUT", lambda h: (time.sleep(0.6), real(h))[1])


# What test_handouts.py tests is tested there.
for _name in dir(_Table):
    if _name.startswith("test_") and _name not in Evening.__dict__:
        setattr(Evening, _name, None)
del _Table

if __name__ == "__main__":
    unittest.main()
