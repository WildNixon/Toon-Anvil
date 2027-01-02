"""The Story on a player's phone: Chronicle and Roleplay, each a first page that fits
and pages behind its doors.

Run: python3 -m unittest tests.test_phone_story
"""
from __future__ import annotations

import datetime
import json
import time
import unittest
from pathlib import Path

from tests.test_fight_room import Room, setUpModule, tearDownModule  # noqa: F401
from tests.test_link import hero
from tests.test_words import Screens

SMALL = (360, 640)
SIZES = {13, 15, 16, 18, 22, 27, 34}        # 16 is what a field needs, or a phone zooms in on it
MEASURE = """(root) => {
  const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const roots = [...document.querySelectorAll(root)];
  const all = roots.flatMap((r) => [...r.querySelectorAll('*')]).filter(seen);
  const doc = document.documentElement;
  const words = all.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.nodeValue.trim()) && !e.closest('svg, .vh'));
  return { page: [doc.scrollWidth, doc.scrollHeight],
    wide: all.filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest('svg, .chart-wall, .chart')).map((e) => e.className || e.tagName),
    small: all.filter((e) => e.matches('button, input:not([type=hidden]), select, textarea, summary')).map((e) => [e, e.getBoundingClientRect()])
      .filter(([, r]) => Math.min(r.width, r.height) < 43.5).map(([e, r]) => `${(e.innerText || e.ariaLabel || e.tagName).slice(0, 24)} ${Math.round(r.width)}x${Math.round(r.height)}`),
    sizes: Object.fromEntries(words.map((e) => [getComputedStyle(e).fontSize, `${e.tagName}.${e.className}: ${e.textContent.trim().slice(0, 30)}`])),
    odd: words.filter((e) => { const c = getComputedStyle(e); return c.textTransform !== 'none' || (parseFloat(c.letterSpacing) || 0) > 0.02 * parseFloat(c.fontSize) + 0.01; }).map((e) => e.className || e.tagName) }; }"""


def ago(minutes):
    at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes)
    return at.strftime("%Y-%m-%dT%H:%M:%S.000Z")


CATS = {"session_start": "session", "roll": "combat", "attack": "combat", "damage_dealt": "combat", "kill": "combat", "crit": "combat", "journal": "journal",
        "deed_awarded": "progression", "note_shown": "world", "gold_change": "shop", "damage_taken": "combat", "rumour_heard": "world"}


def line(i, minutes, kind, summary, payload=None, who="kim", night="s-2", **more):
    return {"id": f"e{i}", "ts": ago(minutes), "type": kind, "cat": CATS.get(kind, "rp"), "characterId": who, "campaignId": "c", "sessionId": night,
            "v": 2, "summary": summary, "payload": payload or {}, **more}


WEEK = 7 * 24 * 60
OLD = [
    line(1, WEEK + 90, "session_start", "Session begins", night="s-1", who=None),
    line(2, WEEK + 80, "npc_met", "Met Ilse in the winch house", {"name": "Ilse", "where": "The winch house", "threadKey": "Ilse"}, night="s-1"),
    line(3, WEEK + 70, "promise_made", "Promised Ilse: Bring lamp oil", {"to": "Ilse", "what": "Bring lamp oil", "threadKey": "Ilse:Bring lamp oil"}, night="s-1"),
    line(4, WEEK + 60, "quest_step", "Lost keeper: Found the boat", {"quest": "Lost keeper", "step": "Found the boat", "threadKey": "quest:lost keeper"}, night="s-1"),
]
TONIGHT = [
    line(10, 90, "session_start", "Session begins", who=None),
    line(11, 80, "gold_change", "Gained 40 GP", {"delta": 4000}),
    line(12, 70, "secret_learned", "Learned: The keeper drowned", {"what": "The keeper drowned", "from": "A pilot", "threadKey": "The keeper drowned"}, **{"for": "me"}),
    line(13, 60, "journal", "The guild master flinched", {"text": "The guild master flinched when Mira said bell, and nobody else at the table saw it, so I keep it here until we know more of him."}, **{"for": "dm"}),
    line(14, 50, "roll", "Rolled", {"label": "Stealth", "total": 21, "nat": 14}),
    line(15, 40, "attack", "Attacked Wolf 2", {"target": "Wolf 2"}),
    line(16, 40, "damage_dealt", "Dealt 9 fire damage to Wolf 2", {"amount": 9, "target": "Wolf 2", "damageType": "fire"}),
    line(17, 40, "kill", "Defeated Wolf 2", {"target": "Wolf 2"}),
    line(18, 35, "deed_awarded", "Earned a deed: First blood", {"deed": "first_blood", "title": "First blood", "tier": "easy"}),
    line(19, 30, "crit", "Critical hit on Wolf 1", {"target": "Wolf 1"}, who="bo"),
]


class Story(Room):
    lines = OLD + TONIGHT

    def setUp(self):
        super().setUp()
        path = self.sandbox.data / "events.jsonl"
        had = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(had + "".join(json.dumps(e) + "\n" for e in self.lines), encoding="utf-8")

    def small(self, mode, size=SMALL, token=None):
        page = self.phone(mode, size=size, token=token)
        page.wait_for_selector("main .frame")
        page.wait_for_timeout(250)
        return page

    def fits(self, page, root="main", hub=True):
        got = page.evaluate(MEASURE, root)
        width, height = page.viewport_size["width"], page.viewport_size["height"]
        self.assertEqual(got["page"], [width, height] if hub else [width, got["page"][1]], "the page does not scroll")
        self.assertEqual((got["small"], got["wide"], got["odd"]), ([], [], []))
        self.assertEqual({k: v for k, v in got["sizes"].items() if float(k[:-2]) not in SIZES}, {})

    def door(self, page, name, title):
        page.click(f"main [data-door='{name}']")
        self.shows(page, title, "main .f-title")

    def back(self, page):
        """Back of the phone, to the first page of the same screen."""
        at = page.url
        page.go_back()
        page.wait_for_selector("main .f-back", state="detached")
        self.assertEqual(page.url, at)


class Chronicle(Story):
    def test_the_first_page_fits_and_says_tonight(self):
        for size in (SMALL, (390, 844)):
            page = self.small("chronicle", size)
            self.fits(page)
            main = page.locator("main").inner_text()
            for words in ("Tonight", "Session 2. Newest first", "Bo Reed: Critical hit on Wolf 1", "Defeated Wolf 2", "Deed: First blood", "Stealth: 21", "Write in your journal"):
                self.assertIn(words, main)
            # One swing is one thing, and the deed is told on it and not again.
            for words in ("Attacked Wolf 2", "Dealt 9", "Earned a deed"):
                self.assertNotIn(words, main)
            rows = page.locator(".s-thing")
            self.assertEqual(rows.count(), 4)
            self.assertIn("Deed: First blood", rows.nth(1).inner_text())
            self.assertGreaterEqual(page.locator(".s-write").bounding_box()["height"], 48)
            for text, box in (("4", "ends"), ("1", "deeds")):
                self.assertEqual(page.locator(f"[data-door='{box}'] .f-mark").inner_text(), text)
            self.assertIn("Newest: The keeper drowned", page.locator("[data-door='ends']").inner_text())
            self.assertIn("damage dealt", page.locator("[data-door='night']").inner_text())
            self.assertEqual(page.crashed, [])

    def test_each_door_opens_its_page_and_back_returns(self):
        page = self.small("chronicle")
        for name, title, words in (("ends", "Loose ends", "Bring lamp oil"), ("deeds", "Deeds", "First blood"), ("night", "Your night", "Your blows"),
                                   ("whole", "Whole story", "Session 1")):
            self.door(page, name, title)
            self.shows(page, words, "main")
            page.wait_for_timeout(300)
            self.fits(page)
            self.back(page)
        self.door(page, "ends", "Loose ends")
        self.press(page, "Settle one in Roleplay")
        self.until(page, "() => location.hash === '#rp'")
        self.press(page, "Chronicle", ".f-top")
        page.wait_for_selector(".s-write")                        # and it is the first page again
        self.assertEqual(page.crashed, [])

    def test_writing_a_line_and_who_reads_it(self):
        page = self.small("chronicle")
        page.click(".s-write")
        self.assertTrue(page.evaluate("() => document.activeElement.matches('[data-keep^=\"chronicle:journal\"]')"))
        self.assertTrue(page.locator("button:text-is('Add to tonight')").is_disabled())
        page.fill("[data-keep^='chronicle:journal']", "The bell is cracked")
        self.fits(page, ".action-sheet")
        page.click(".action-sheet button:text-is('Only me')")
        self.shows(page, "Private, not locked", ".action-sheet")
        # Shut by a slip: nothing is written, and nothing is lost.
        page.go_back()
        page.wait_for_selector(".action-sheet", state="detached")
        self.shows(page, "Go on writing: The bell is cracked", ".s-write")
        self.assertEqual(len(self.story("journal")), 1)
        page.click(".s-write")
        self.assertEqual(page.input_value("[data-keep^='chronicle:journal']"), "The bell is cracked")
        self.assertEqual(page.locator(".action-sheet [aria-pressed='true']").inner_text(), "Only me")
        # A save that fails keeps the words where they are.
        self.refuse(page)
        self.press(page, "Add to tonight")
        self.until(page, "() => window.said.some((s) => /not saved/i.test(s))")
        self.assertEqual(page.input_value("[data-keep^='chronicle:journal']"), "The bell is cracked")
        self.mend(page)
        self.press(page, "Add to tonight")
        page.wait_for_selector(".action-sheet", state="detached")
        self.shows(page, "The bell is cracked", ".s-thing")
        self.assertEqual([(e["payload"]["text"], e["for"], e["characterId"]) for e in self.story("journal")][-1], ("The bell is cracked", "me", "kim"))
        page.click(".s-write")
        self.assertEqual((page.input_value("[data-keep^='chronicle:journal']"), page.locator(".action-sheet [aria-pressed='true']").inner_text()), ("", "You and the DM"))

    def test_a_line_written_with_no_line_waits_on_the_phone(self):
        page = self.small("chronicle")
        page.click(".s-write")
        page.fill("[data-keep^='chronicle:journal']", "The wifi went")
        self.cut(page)
        self.press(page, "Add to tonight")
        page.wait_for_selector(".action-sheet", state="detached")
        self.told(page, "This is kept on this device")
        self.assertNotIn("The wifi went", str(self.story("journal")))
        self.mend(page)
        page.reload()
        end = time.monotonic() + 15
        while "The wifi went" not in str(self.story("journal")) and time.monotonic() < end:
            page.wait_for_timeout(100)
        self.assertEqual([e["payload"]["text"] for e in self.story("journal")].count("The wifi went"), 1)

    def test_who_reads_a_line_already_written(self):
        page = self.small("chronicle")
        page.click(".s-thing:has-text('The guild master')")
        self.shows(page, "until we know more of him.", ".action-sheet")
        save = page.locator("button:text-is('Change who can read it')")
        self.assertTrue(save.is_disabled())
        self.fits(page, ".action-sheet")
        page.click(".action-sheet button:text-is('The whole party')")
        self.assertEqual(self.story("readers_changed"), [], "a choice alone changes nothing")
        save.click()
        page.wait_for_selector(".action-sheet", state="detached")
        page.wait_for_selector(".s-thing:has-text('The guild master'):has-text('The whole party')")
        self.came(lambda: [(e["payload"]["id"], e["payload"]["for"]) for e in self.story("readers_changed")], [("e13", "party")])
        # The others may read it now, and may not change that.
        bo = self.small("chronicle", token=self.bo)
        self.assertNotIn("The keeper drowned", bo.locator("main").inner_text())

    def test_the_whole_story_its_switches_and_share(self):
        page = self.small("chronicle")
        self.press(page, "Earlier")
        self.shows(page, "Whole story", "main .f-title")
        for words in ("Session 2", "Session 1", "Attacked Wolf 2", "Gained 40 GP"):
            self.assertIn(words, page.locator(".s-list").inner_text())
        self.assertNotIn("Critical hit on Wolf 1", page.locator(".s-list").inner_text())
        self.press(page, "Notable only")
        self.until(page, "() => !/Attacked Wolf 2/.test(document.querySelector('.s-list').innerText)")
        self.press(page, "Notable only")
        self.press(page, "Kind: all")
        self.fits(page, ".action-sheet")
        page.click(".action-sheet button:has-text('Wealth')")
        self.shows(page, "Kind: Wealth", "main")
        self.until(page, "() => document.querySelectorAll('.s-list .s-thing').length === 1")
        self.press(page, "Kind: Wealth")
        page.click(".action-sheet button:has-text('All')")
        page.click("[data-keep='story:whose']")
        page.click(".action-sheet button:has-text('Everyone')")
        self.shows(page, "Critical hit on Wolf 1", ".s-list")
        self.fits(page)
        with page.expect_download() as got:
            self.press(page, "Share")
            self.fits(page, ".action-sheet")
            self.press(page, "Export for DM (Markdown)")
        text = Path(got.value.path()).read_text(encoding="utf-8")
        self.assertIn("Bring lamp oil", text)
        self.assertNotIn("The keeper drowned", text)
        for words in ("Printable HTML", "Raw JSON"):
            with page.expect_download():
                self.press(page, "Share")
                self.press(page, words)
        self.press(page, "Mark session start")
        self.came(lambda: [e["characterId"] for e in self.story("session_start")][-1:], ["kim"])
        self.press(page, "Mark session end")
        self.came(lambda: len(self.story("session_end")), 1)
        self.back(page)

    def test_a_line_from_elsewhere_comes_to_the_open_page(self):
        page = self.small("chronicle")
        res = self.request("POST", "/api/events", line(40, 0, "damage_taken", "Took 7 cold damage", {"amount": 7}), token=self.dm)
        self.assertIn(res.status, (200, 201), res.body)
        self.shows(page, "Took 7 cold damage", "main")

    def test_what_came_behind_a_door_is_there_on_the_way_back(self):
        page = self.small("chronicle")
        for i, (door, title) in enumerate((("ends", "Loose ends"), ("whole", "Whole story"))):
            # The second one comes in the half second before the page is opened.
            if i:
                self.request("POST", "/api/events", line(41, 0, "damage_taken", "Took 1 cold damage", {"amount": 1}), token=self.dm)
            self.door(page, door, title)
            if not i:
                self.request("POST", "/api/events", line(40, 0, "damage_taken", "Took 0 cold damage", {"amount": 1}), token=self.dm)
            page.wait_for_timeout(1500)
            self.assertNotIn(f"Took {i} cold damage", page.locator("main").inner_text(), "a page stands still while it is read")
            self.back(page)
            self.shows(page, f"Took {i} cold damage", ".is-story .f-look")
        self.assertEqual(page.crashed, [])

    def missed(self, page, *lines):
        """Lines nobody announced, and then what the feed says after a long sleep."""
        path = self.sandbox.data / "events.jsonl"
        with path.open("a", encoding="utf-8") as book:
            book.writelines(json.dumps(e) + "\n" for e in lines)
        page.wait_for_timeout(300)
        page.evaluate("import('/core/live.js').then((live) => live.apply({ gap: true, changes: [] }))")

    def test_after_a_gap_the_story_is_read_again(self):
        page = self.small("chronicle")
        self.missed(page, line(40, 0, "damage_taken", "Took 7 cold damage", {"amount": 7}))
        self.shows(page, "Took 7 cold damage", "main")
        self.door(page, "deeds", "Deeds")
        self.missed(page, line(41, 0, "damage_taken", "Took 8 cold damage", {"amount": 8}))
        page.wait_for_timeout(1000)
        self.assertEqual(page.locator("main .f-title").inner_text(), "Deeds")
        self.back(page)
        self.shows(page, "Took 8 cold damage", "main")
        # The loose ends of Roleplay too, and a form that is open keeps its words.
        self.press(page, "Roleplay", ".f-top")
        page.wait_for_selector(".is-role")
        self.press(page, "Visited somewhere")
        page.fill(".beat-form input >> nth=0", "The mi")
        self.missed(page, line(42, 0, "promise_made", "Promised Vex: To wait", {"to": "Vex", "what": "To wait", "threadKey": "Vex:To wait"}))
        self.until(page, "() => /To wait/.test(document.querySelector('main').textContent)")
        self.assertEqual(page.input_value(".beat-form input >> nth=0"), "The mi")

    def test_nothing_missed_is_not_read_again_and_again(self):
        page = self.small("chronicle")
        asked = []
        page.on("request", lambda r: asked.append(r.url) if "/api/events" in r.url and "type=" not in r.url else None)
        self.missed(page)
        page.wait_for_timeout(2500)
        self.assertLessEqual(len(asked), 2, asked)


class NothingYet(Story):
    lines = []

    def test_both_pages_with_nothing_on_them(self):
        page = self.small("chronicle")
        self.shows(page, "Nothing here yet.", "main")
        self.fits(page)
        for name, title in (("ends", "Loose ends"), ("deeds", "Deeds"), ("night", "Your night"), ("whole", "Whole story")):
            self.door(page, name, title)
            page.wait_for_timeout(200)
            self.fits(page)
            self.back(page)
        self.press(page, "Roleplay", ".f-top")
        self.shows(page, "Nothing open", "main")
        self.fits(page)
        for name, title in (("people", "People"), ("past", "Settled and recent")):
            self.door(page, name, title)
            self.fits(page)
            self.back(page)
        self.assertEqual(page.crashed, [])


class LongAndFull(Story):
    lines = OLD + TONIGHT + [line(100 + i, 20, "promise_made", f"Promised somebody: number {i}", {
        "to": "The Most Venerable Dockmaster Ilsebet van der Hollowmere", "what": f"Something with a very long name, and oneverylongwordthatdoesnotbreakanywhereatall, number {i}",
        "threadKey": f"k{i}"}) for i in range(40)]

    def test_forty_promises_leave_the_buttons_where_they_are(self):
        for mode, foot in (("chronicle", "[data-door='whole']"), ("rp", "[data-door='location_visited']")):
            page = self.small(mode)
            self.fits(page)
            box = page.locator(foot).bounding_box()
            self.assertLessEqual(box["y"] + box["height"], page.locator("#modes").bounding_box()["y"] + 1)
        page.click("[data-end='promise'] >> nth=0")
        self.fits(page, ".action-sheet")


class LongNight(Story):
    lines = OLD + TONIGHT + [line(1000 + i, 30 - i * 0.1, ("gold_change", "item_used", "damage_taken")[i % 3], f"Odd thing {i}") for i in range(160)]

    def test_another_choice_begins_at_its_newest_line(self):
        page = self.small("chronicle")
        self.door(page, "whole", "Whole story")
        at = "() => document.querySelector('.s-list').scrollTop"

        def deep():
            page.evaluate("() => { document.querySelector('.s-list').scrollTop = 1500; }")
            page.wait_for_timeout(150)
            self.assertGreater(page.evaluate(at), 500)

        def choose(button, words):
            deep()
            page.click(f"[data-keep='story:{button}']")
            page.click(f".action-sheet button:has-text('{words}')")
            page.wait_for_selector(".action-sheet", state="detached")
            page.wait_for_timeout(250)
            self.assertEqual(page.evaluate(at), 0, words)

        choose("kind", "Wealth")
        self.assertIn("Odd thing 159", page.locator(".s-list .s-thing").first.inner_text())
        choose("kind", "All")
        choose("whose", "Everyone")
        deep()
        self.press(page, "Notable only")
        self.press(page, "Notable only")
        page.wait_for_timeout(250)
        self.assertEqual(page.evaluate(at), 0)
        # Reading on is no other list: it stays where it was.
        deep()
        had = page.evaluate(at)
        page.evaluate("() => document.querySelector('[data-keep=\"story:more\"]').click()")
        page.wait_for_timeout(250)
        self.assertEqual(page.evaluate(at), had)


class Alone(Screens):
    fits = Story.fits

    def test_with_no_table_and_a_phone(self):
        page = self.open("chronicle")
        page.set_viewport_size({"width": 360, "height": 640})
        self.shows(page, "Nothing here yet.", "main")
        page.click(".s-write")
        page.fill("[data-keep^='chronicle:journal']", "Alone on the road")
        self.press(page, "Add to tonight")
        self.shows(page, "Lately", "main")                       # no session was begun
        self.shows(page, "Alone on the road", ".s-thing")
        self.fits(page)
        self.press(page, "Roleplay", ".f-top")
        self.shows(page, "What just happened?", "main")
        self.fits(page)


class TwoHeroes(Screens):
    def test_half_a_form_belongs_to_the_hero_it_was_begun_for(self):
        self.keep("characters", hero("bo", "Bo Reed"))
        page = self.open("rp")
        page.set_viewport_size({"width": 360, "height": 640})
        page.wait_for_selector(".is-role")
        me = page.evaluate("() => import('/core/store.js').then((m) => m.getState().characterId)")
        other = next(x for x in page.evaluate("() => import('/core/store.js').then((m) => m.getState().characters.map((c) => c.id))") if x != me)

        def play(who):
            page.evaluate("(id) => import('/app.js').then((m) => m.selectCharacter(id))", who)
            self.until(page, f"() => import('/core/store.js').then((m) => m.getState().characterId === '{who}')")
            page.wait_for_timeout(600)

        field = ".beat-form input >> nth=0"
        self.press(page, "Learned a secret")
        page.fill(field, "The first one's own")
        page.click(".sheet-x")
        play(other)
        self.press(page, "Learned a secret")
        self.assertEqual(page.input_value(field), "")
        page.fill(field, "The second one's own")
        page.click(".sheet-x")
        play(me)
        self.press(page, "Learned a secret")
        self.assertEqual(page.input_value(field), "The first one's own")
        self.press(page, "Record the secret")
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual([(e["characterId"], e["payload"]["what"]) for e in self.story("secret_learned")], [(me, "The first one's own")])


class NotTheirs(Story):
    def test_another_players_hero_is_read_and_not_written(self):
        """A phone with no seat at the table, and somebody's hero in hand."""
        page = self.open("chronicle")
        page.set_viewport_size({"width": 360, "height": 640})
        self.shows(page, "Only the player of this hero writes here.", "main")
        self.assertEqual(page.locator(".s-write").count(), 0)
        page.evaluate("() => { location.hash = '#rp'; }")
        self.shows(page, "Only the player of this hero writes here.", ".is-role")
        self.assertEqual(page.locator("button[data-end='promise'], .is-role .f-door").count(), 0)


class Roleplay(Story):
    def test_the_first_page_fits(self):
        for size in (SMALL, (390, 844)):
            page = self.small("rp", size)
            self.fits(page)
            main = page.locator("main").inner_text()
            for words in ("4 open. Tap one to settle it", "The keeper drowned", "Met someone", "Made a promise", "Learned a secret", "Quest progress", "Made a choice", "Visited somewhere"):
                self.assertIn(words, main)
            self.assertEqual(page.locator("[data-end]").first.get_attribute("data-end"), "secret", "the newest is first")
            self.assertTrue(all(b["height"] >= 48 for b in (page.locator(".is-role .f-door").nth(i).bounding_box() for i in range(6))))

    def test_a_promise_is_settled_on_the_promise(self):
        page = self.small("rp")
        for end, kind in (("Kept it", "promise_kept"), ("Broke it", "promise_broken")):
            if kind == "promise_broken":
                self.press(page, "Made a promise")
                page.fill(".beat-form input >> nth=0", "Tobias")
                page.fill(".beat-form input >> nth=1", "To pay")
                self.press(page, "Record the promise")
                page.wait_for_selector(".action-sheet", state="detached")
            page.click("[data-end='promise']")
            self.shows(page, "Promised", ".action-sheet")
            self.assertEqual(page.locator(".action-sheet select").count(), 0, "it is known which one")
            page.click(f".action-sheet button:text-is('{end}')") if end != "Kept it" else None
            self.fits(page, ".action-sheet")
            self.assertEqual(self.story(kind), [])
            self.press(page, "Close it")
            page.wait_for_selector("[data-end='promise']", state="detached")
        self.assertEqual([e["payload"] for e in self.story("promise_kept")], [{"to": "Ilse", "what": "Bring lamp oil", "threadKey": "Ilse:Bring lamp oil"}])
        self.assertEqual(self.story("promise_broken")[0]["payload"]["threadKey"], "Tobias:To pay")
        self.door(page, "past", "Settled and recent")
        for words in ("2 settled", "Kept", "Broken"):
            self.shows(page, words, "main")
        self.fits(page)
        self.back(page)

    def test_a_secret_a_quest_and_somebody_met_once(self):
        page = self.small("rp")
        page.click("[data-end='secret']")
        page.fill(".beat-form input[type=text]", "Told the harbourmaster")
        self.press(page, "Close it")
        page.wait_for_selector("[data-end='secret']", state="detached")
        self.assertEqual([(e["payload"]["threadKey"], e["for"]) for e in self.story("secret_used")], [("The keeper drowned", "me")], "no more read it than before")
        # Not over: the same quest goes on, one sheet after the other.
        page.click("[data-end='quest']")
        self.press(page, "Not over: note a step")
        self.assertEqual(page.locator(".action-sheet").count(), 1)
        self.assertEqual(page.input_value(".beat-form input >> nth=0"), "Lost keeper")
        page.fill(".beat-form input >> nth=1", "Heard the bell")
        self.press(page, "Record")
        self.shows(page, "Heard the bell", "[data-end='quest']")
        page.click("[data-end='quest']")
        self.press(page, "Finish it")
        page.wait_for_selector("[data-end='quest']", state="detached")
        self.assertEqual(self.story("quest_complete")[0]["payload"]["threadKey"], "quest:lost keeper")
        page.click("[data-end='npc']")
        self.shows(page, "Talked to Ilse", ".action-sheet")
        page.fill(".beat-form input[type=text]", "The tide")
        self.press(page, "Record the talk")
        page.wait_for_selector("[data-end='npc']", state="detached")
        self.assertEqual(self.story("dialogue_beat")[0]["payload"]["name"], "Ilse")
        self.assertEqual(page.crashed, [])

    def test_the_six_buttons_write_what_they_say(self):
        page = self.small("rp")
        for button, words, submit, kind in (("Met someone", ["Vex"], "Record the meeting", "npc_met"), ("Learned a secret", ["He lies"], "Record the secret", "secret_learned"),
                                            ("Quest progress", ["The bell", "It rang"], "Record", "quest_step"), ("Made a choice", ["Let her go"], "Record the choice", "choice_made"),
                                            ("Visited somewhere", ["The mill"], "Record the place", "location_visited")):
            had = len(self.story(kind))
            self.press(page, button)
            self.fits(page, ".action-sheet")
            self.press(page, submit)
            self.shows(page, "is needed.", ".action-sheet")
            for i, w in enumerate(words):
                page.fill(f".beat-form input[type=text] >> nth={i}", w)
            self.press(page, submit)
            page.wait_for_selector(".action-sheet", state="detached")
            self.assertEqual(len(self.story(kind)), had + 1, kind)
        self.assertEqual(self.story("secret_learned")[-1]["for"], "dm")

    def test_half_a_form_shut_by_a_slip_is_there_again_and_a_failed_one_stays(self):
        page = self.small("rp")
        self.press(page, "Made a promise")
        page.fill(".beat-form input >> nth=0", "Ilse")
        page.fill(".beat-form input >> nth=1", "Half a w")
        # Somebody new on the DM's list draws the page anew, and the form stays.
        self.request("PUT", "/api/npcs/npc-g", {"id": "npc-g", "name": "Gerrit", "disposition": 0, "notes": []}, token=self.dm)
        self.until(page, "() => /Gerrit/.test(document.querySelector('main').textContent)")
        self.assertEqual(page.input_value(".beat-form input >> nth=1"), "Half a w")
        page.click(".sheet-x")
        self.press(page, "Made a promise")
        self.assertEqual(page.input_value(".beat-form input >> nth=1"), "Half a w")
        self.refuse(page)
        self.press(page, "Record the promise")
        self.shows(page, "ot saved", ".action-sheet .form-err")
        self.assertEqual(page.input_value(".beat-form input >> nth=1"), "Half a w")
        self.mend(page)
        self.press(page, "Record the promise")
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual(self.story("promise_made")[-1]["payload"]["what"], "Half a w")

    def test_people(self):
        page = self.small("rp")
        self.door(page, "people", "People")
        self.fits(page)
        page.click("button[aria-label='Ilse likes you more']")
        self.shows(page, "Friendly", ".person")
        self.assertEqual([e["payload"]["delta"] for e in self.story("npc_relationship")], [1])
        self.press(page, "Talked to them")
        self.shows(page, "Talked to Ilse", ".action-sheet")
        page.go_back()
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual(page.locator("main .f-title").inner_text(), "People", "Back shut the sheet and not the page")
        self.back(page)


class TheDesk(Story):
    def test_a_wide_screen_has_the_old_one(self):
        page = self.phone("chronicle", size=(1280, 900))
        page.wait_for_selector("main .recap")
        self.assertEqual(page.locator(".frame").count(), 0)
        page.evaluate("() => { location.hash = '#rp'; }")
        page.wait_for_selector("main .thread-cols")
        self.press(page, "Kept a promise")
        page.wait_for_selector("main form select")
        self.assertEqual(page.locator(".action-sheet").count(), 0)


if __name__ == "__main__":
    unittest.main()
