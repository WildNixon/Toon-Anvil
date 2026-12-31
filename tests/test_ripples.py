"""Standings in words, and what a change of one does to those tied to it (3.9).

Nothing moves by itself: the Deck asks, one screen's answer is the only one,
and no player is sent the question.
"""
from __future__ import annotations

import json
import os
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_items import NODE, ask
from tests.test_map import a_map, pin
from tests.test_words import CAMPAIGN, SHOP, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


def tie(to, feeling, say=""):
    return {"id": f"t-{to}", "to": {"kind": "factions", "id": to}, "feeling": feeling, "words": say}


def faction(fid, name, standing=0, ties=(), public=False):
    return {"id": fid, "name": name, "standing": standing, "public": public, "agenda": "", "colour": "#0a5a0a", "ties": list(ties)}


SALT, WATCH, KNIVES = "Salt Guild", "Harbour Watch", "The Knives"
WORLD = [faction("salt", SALT, 0, [tie("watch", 2, "friend of")], public=True),
         faction("watch", WATCH, 0, public=True), faction("knives", KNIVES, 0, [tie("salt", -2, "at war with")])]
PURE = """
const R = await import(app + 'core/ripples.js');
const T = (to, feeling) => ({ to: { kind: 'factions', id: to }, feeling });
const F = (id, standing = 0, ties = []) => ({ id, name: id, standing, ties });
const C = (...factions) => ({ id: 'c', factions });
const set = (c, ...moves) => moves.reduce((now, [id, n]) => R.rippling(R.standAt(id, n))(structuredClone(now)), c);
const say = (c) => R.ripplesOf(c).map((r) => [r.id, r.moved, r.by, r.value]);
const out = (o) => console.log(JSON.stringify(o));
"""


@unittest.skipUnless(NODE, "needs node")
class TheSum(unittest.TestCase):
    def test_how_far_each_feeling_carries_a_move(self):
        got = ask(PURE + """
const o = {};
for (const feeling of [-2, -1, 0, 1, 2]) for (const moved of [1, -1, 2, 4, -4, 7, 10]) {
  o[`${feeling} ${moved}`] = say(set(C(F('a', 0, [T('b', feeling)]), F('b')), ['a', moved])).map((r) => r[2])[0] ?? 0;
}
out(o);""")
        for case, by in got.items():
            feeling, moved = map(int, case.split())
            with self.subTest(case):
                self.assertEqual(by, int(moved * feeling / 4))

    def test_ties_on_either_side_are_added_and_held(self):
        got = ask(PURE + """
const pull = (a, b) => R.pullOf(C(F('a', 0, a), F('b', 0, b), F('z', 0, [T('a', 2)])), 'a', 'b');
out([pull([T('b', 1)], []), pull([], [T('a', 1)]), pull([T('b', 1)], [T('a', 1)]), pull([T('b', 2), T('b', 1)], [T('a', 2)]),
  pull([T('b', -2)], [T('a', 1)]), pull([T('b', 9)], []), pull([T('b', 'x')], []), pull([{ to: { kind: 'people', id: 'b' }, feeling: 2 }], []),
  pull([T('a', 2)], []), pull(null, [null, {}]), R.pullOf(null, 'a', 'b'), R.pullOf(C(F('a', 0, [T('a', 2)])), 'a', 'a')]);""")
        self.assertEqual(got, [1, 1, 2, 2, -1, 2, 0, 0, 0, 0, 0, 0])

    def test_small_moves_add_up_and_going_back_clears_the_line(self):
        got = ask(PURE + """
const c = C(F('a', 0, [T('b', 1)]), F('b'));
const one = set(c, ['a', 1]); const three = set(one, ['a', 2], ['a', 3]); const four = set(three, ['a', 4]);
out({ one: [one.ripples, say(one)], three: say(three), four: say(four), back: set(four, ['a', 0]).ripples,
  still: 'ripples' in R.rippling((x) => { x.day = 3; })(structuredClone(c)), lone: 'ripples' in set(C(F('a'), F('b')), ['a', 5]) });""")
        self.assertEqual(got, {"one": [[{"id": "a>b", "from": "a", "to": "b", "moved": 1}], []], "three": [],
                               "four": [["a>b", 4, 1, 1]], "back": [], "still": False, "lone": False})

    def test_an_answer_goes_one_hop_and_only_once(self):
        got = ask(PURE + """
const c = set(C(F('a', 0, [T('b', 2)]), F('b', 0, [T('z', 2), T('a', 2)]), F('z')), ['a', 8]);
const yes = R.answering('a>b', 4, true);
const after = R.rippling(yes.change)(structuredClone(c)); const did = yes.done();
yes.change(structuredClone(after));
const no = R.answering('a>b', 99, false); const left = R.rippling(no.change)(structuredClone(c));
const stale = R.answering('a>b', 3, true); const kept = R.rippling(stale.change)(structuredClone(c));
out({ asked: say(c), at: after.factions.map((f) => f.standing), lines: after.ripples, did, again: yes.done(),
  left: [left.factions.map((f) => f.standing), left.ripples, no.done()], stale: [say(kept), stale.done()] });""")
        self.assertEqual(got, {"asked": [["a>b", 8, 4, 4]], "at": [8, 4, 0], "lines": [], "did": {"factionId": "b", "value": 4},
                               "again": None, "left": [[8, 0, 0], [], {"factionId": "b", "value": 0}],
                               "stale": [[["a>b", 8, 4, 4]], None]})

    def test_the_ends_of_the_scale_and_what_is_removed(self):
        got = ask(PURE + """
const pair = (b) => C(F('a', 0, [T('b', 2)]), F('b', b));
const full = set(pair(10), ['a', 8]); const near = set(pair(9), ['a', 8]);
const drop = (c, fn) => R.rippling((x) => { fn(x); return x; })(structuredClone(c));
const c = set(pair(0), ['a', 8]);
const untied = drop(c, (x) => { x.factions[0].ties = []; });
out({ full: [say(full), full.ripples.length], low: say({ ...full, factions: pair(5).factions }), near: say(near),
  gone: drop(c, (x) => { x.factions.pop(); }).ripples, untied: say(untied),
  over: [set(pair(0), ['a', 99]).factions[0].standing, say(set(pair(0), ['a', 99]))],
  nobody: set(pair(0), ['x', 5]).ripples ?? null, text: say(set(C(F('a', '7', [T('b', 2)]), F('b')), ['a', 7])),
  odd: [R.ripplesOf(null), R.ripplesOf({ factions: 3, ripples: 'x' }), R.ripplesOf({ ...pair(0), ripples: [null, { id: 'q' }, { from: 'a', to: 'b', moved: 'x' }] })] });""")
        self.assertEqual(got, {"full": [[], 1], "low": [["a>b", 8, 4, 9]], "near": [["a>b", 8, 1, 10]], "gone": [], "untied": [],
                               "over": [10, [["a>b", 10, 5, 5]]], "nobody": None, "text": [["a>b", 7, 3, 3]], "odd": [[], [], []]})

    def test_a_standing_in_words(self):
        got = ask("""const { standingTone, standingWords } = await import(app + 'core/regard.js');
console.log(JSON.stringify([-10, -6, -5, -2, -1, 0, 1, 2, 5, 6, 10, 14, null].map((n) => [standingWords(n), standingTone(n)])));""")
        self.assertEqual(got, [["Hostile (-10)", "bad"], ["Hostile (-6)", "bad"], ["Unfriendly (-5)", "bad"], ["Unfriendly (-2)", "bad"],
                               ["Neutral (-1)", ""], ["Neutral (0)", ""], ["Neutral (+1)", ""], ["Friendly (+2)", "ok"],
                               ["Friendly (+5)", "ok"], ["Revered (+6)", "ok"], ["Revered (+10)", "ok"], ["Revered (+10)", "ok"], ["Neutral (0)", ""]])


class NoPlayer(Screens):
    def test_is_sent_a_line_of_it(self):
        self.keep("campaigns", {**CAMPAIGN, "factions": WORLD, "ripples": [{"id": "salt>knives", "from": "salt", "to": "knives", "moved": 4}]})
        self.host()
        kim = self.seat("Kim", claim="kim")
        for path in ("/api/campaigns", "/api/campaigns/c", "/api/campaigns?own=*"):
            with self.subTest(path):
                raw = json.dumps(self.get(path, token=kim).body)
                self.assertIn(SALT, raw)
                self.assertNotIn("ripples", raw)
                self.assertNotIn("knives", raw.lower())
                self.assertIn("ripples", json.dumps(self.get(path, token=self.dm).body))
        self.assertNotIn("ripples", table.redact_campaign({**CAMPAIGN, "ripples": []}, {"role": "player"}))


class OnTheDeck(Screens):
    def setUp(self):
        super().setUp()
        self.world()

    def world(self, **more):
        self.keep("campaigns", {**CAMPAIGN, "factions": WORLD, **more})

    def at(self):
        now = self.disk("campaigns", "c")
        return [f["standing"] for f in now["factions"]], sorted(r["id"] for r in now.get("ripples") or [])

    def set(self, page, name, n):
        page.fill(f"input[aria-label='{name} standing value']", str(n))
        page.press(f"input[aria-label='{name} standing value']", "Enter")

    def test_two_screens_ask_and_one_answer_counts(self):
        self.keep("shops", {**SHOP, "factionId": "watch", "standing": 0})
        page, other = self.open("dm-deck", role="dm"), self.open("dm-deck", role="dm")
        self.set(page, SALT, 4)
        asks = "Salt Guild went up 4. Harbour Watch is tied to it (friend of): Neutral (0) to Friendly (+2)?"
        for screen in (page, other):
            self.shows(screen, asks, ".ripples")
            self.shows(screen, "The Knives is tied to it (at war with): Neutral (0) to Unfriendly (-2)?", ".ripples")
        self.came(self.at, ([4, 0, 0], ["salt>knives", "salt>watch"]))
        for screen in (page, other):
            screen.locator("[data-ripple='salt>watch'] button:text-is('Do it')").dispatch_event("click")
        self.came(self.at, ([4, 2, 0], ["salt>knives"]))
        for screen in (page, other):
            self.until(screen, "() => !document.querySelector(\"[data-ripple='salt>watch']\")")
        self.came(lambda: self.disk("shops", "s1")["standing"], 2)
        page.locator("[data-ripple='salt>knives'] button:text-is('Leave it')").click()
        self.came(self.at, ([4, 2, 0], []))
        self.until(other, "() => document.querySelector('.ripples').hidden")
        other.wait_for_timeout(300)
        said = [(e["payload"]["factionId"], e["payload"]["value"], e["payload"]["public"]) for e in self.story("faction_standing")]
        self.assertEqual(said, [("salt", 4, True), ("watch", 2, True)])
        self.assertEqual((page.crashed, other.crashed), ([], []))

    def test_a_clock_ripples_and_taking_it_back_does_too(self):
        self.world(clocks=[{"id": "k1", "label": "The siege", "size": 4, "filled": 3, "advanceOnDay": True, "public": False,
                            "strikes": [{"id": "s1", "kind": "standing", "factionId": "salt", "by": -8}]}])
        page = self.open("dm-deck", role="dm")
        self.shows(page, "Salt Guild: standing -8, from Neutral (0) to Hostile (-8)", ".strike-plan")
        page.get_by_text("Advance the day").first.dispatch_event("click")
        self.shows(page, "Harbour Watch is tied to it (friend of): Neutral (0) to Unfriendly (-4)?", ".ripples")
        self.came(self.at, ([-8, 0, 0], ["salt>knives", "salt>watch"]))
        page.get_by_role("button", name="Take back what The siege did").dispatch_event("click")
        self.came(self.at, ([0, 0, 0], []))
        self.until(page, "() => document.querySelector('.ripples').hidden")
        self.assertEqual(page.crashed, [])

    def test_every_place_says_it_in_words(self):
        fell = [faction("salt", SALT, 4, public=True), faction("watch", WATCH, -7, public=True), faction("knives", KNIVES)]
        self.world(factions=fell)
        self.host()
        page = self.open("dm-deck", role="dm", token=self.dm)
        self.shows(page, "Friendly (+4)", ".faction-row")
        self.shows(page, "Hostile", ".chart[data-chart='deck-standings'], [data-metric='standings'], main")
        bar = page.locator("[role='slider'][aria-label='Harbour Watch standing']")
        self.assertEqual(bar.get_attribute("aria-valuetext"), "Hostile (-7)")
        seat = self.open("table", token=self.seat("Kim", claim="kim"))
        seat.click("[data-door='world']")
        self.shows(seat, "Salt Guild: Friendly (+4)")
        self.shows(seat, "Harbour Watch: Hostile (-7)")
        self.assertNotIn(KNIVES, seat.inner_text("body"))
        self.assertEqual((page.crashed, seat.crashed), ([], []))

    def test_the_map_find_the_web_and_the_story_say_it_too(self):
        self.world(factions=[faction("salt", SALT, 4, public=True), faction("watch", WATCH, -7, public=True)], mapId="map-c")
        self.keep("maps", a_map(pins=[pin("p1", label="The gate", kind="location", linkKind="faction", linkId="watch")]))
        self.host()
        self.post("/api/events", [{"id": "e1", "type": "faction_standing", "campaignId": "c", "v": 2, "ts": "2026-12-24T10:00:00Z",
                                   "payload": {"factionId": "watch", "public": True, "value": -7, "day": 3}}], token=self.dm)
        kim = self.seat("Kim", claim="kim")
        seat = self.open("table", token=kim)
        seat.click("[data-door='map']")
        seat.locator(".map-pin").first.press("Enter")
        self.shows(seat, "Regard for the party: Hostile (-7)")
        sheet = self.open("sheet", token=kim)
        sheet.set_viewport_size({"width": 1300, "height": 900})
        self.until(sheet, "() => document.body.textContent.includes('Salt Guild: Friendly (+4)')")
        desk = self.open("dm-story", role="dm", token=self.dm)
        self.shows(desk, "Harbour Watch: Hostile (-7)", ".feed-row")
        desk.keyboard.press("Control+k")
        desk.fill(".find input", SALT)
        self.until(desk, "() => /Friendly \\(\\+4\\)/.test(document.querySelector('.find')?.innerText || '')")
        book = self.open("dm-book", role="dm", token=self.dm)
        self.shows(book, "Hostile (-7)", ".book-list")
        book.locator(".book-list button", has_text=WATCH).first.click()
        self.press(book, "Who they know")
        self.shows(book, "Harbour Watch stands at Hostile (-7) with The party", ".web-list")
        self.assertEqual([p.crashed for p in (seat, sheet, desk, book)], [[], [], [], []])

    def test_on_a_phone_nothing_is_cut_and_a_thumb_can_press(self):
        long = "The Honourable Company of Saltwrights and Ropemakers"
        self.world(factions=[{**WORLD[0], "standing": 4, "name": long}, {**WORLD[1], "standing": -2}, WORLD[2]],
                   ripples=[{"id": "salt>watch", "from": "salt", "to": "watch", "moved": 4},
                            {"id": "salt>knives", "from": "salt", "to": "knives", "moved": 4}],
                   clocks=[{"id": "k1", "label": "The siege", "size": 4, "filled": 3, "advanceOnDay": True, "public": False,
                            "strikes": [{"id": "s1", "kind": "standing", "factionId": "salt", "by": -9}]}])
        self.host()
        desk, seat = self.open("dm-deck", role="dm", token=self.dm), self.open("table", token=self.seat("Kim", claim="kim"))
        book = self.open("dm-book", role="dm", token=self.dm)
        book.locator(".book-row", has_text=long).first.click()
        self.shows(book, "Friendly (+4)", ".book-pane .book-step")
        self.shows(desk, "Leave it", ".ripples")
        seat.click("[data-door='world']")
        self.shows(seat, f"{long}: Friendly (+4)")
        for width in (390, 360):
            for name, page, part in (("deck", desk, ".ripples"), ("party", seat, ".world-factions"), ("book", book, ".book-stand")):
                page.set_viewport_size({"width": width, "height": 844})
                page.locator(part).first.scroll_into_view_if_needed()
                page.wait_for_timeout(400)
                if os.environ.get("RIPPLE_SHOTS"):
                    page.screenshot(path=f"{os.environ['RIPPLE_SHOTS']}/{name}-{width}.png")
                with self.subTest(width=width, page=name):
                    self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), width)
                    self.assertEqual(page.crashed, [])
            for b in desk.locator(".ripples button").all():
                box = b.bounding_box()
                self.assertGreaterEqual(min(box["width"], box["height"]), 44)
                self.assertLessEqual(box["x"] + box["width"], width)
            desk.locator(".strike-plan").first.scroll_into_view_if_needed()
            desk.wait_for_timeout(300)
            if os.environ.get("RIPPLE_SHOTS"):
                desk.screenshot(path=f"{os.environ['RIPPLE_SHOTS']}/clocks-{width}.png")
                desk.locator(".faction-row").first.scroll_into_view_if_needed()
                desk.screenshot(path=f"{os.environ['RIPPLE_SHOTS']}/rows-{width}.png")


if __name__ == "__main__":
    unittest.main()
