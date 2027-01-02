"""The Campaign tab and its three heights: the world, a region, a place.

First the rules alone (core/heights.js), run in Node. Then the tab in a browser:
where it opens, the way down and up, what is remembered, how much there is to
press at first sight, and that everything the Deck could do is still there.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_link as link
import tests.test_words as words
from tests.test_link import hero
from tests.test_screen import BELL, ORLA, page
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
APP = Path(__file__).resolve().parent.parent / "app"

LAND = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='720'><rect width='1200' height='720' fill='%23c9d8e2'/>"
        "<path d='M60 90 L480 40 L900 110 L1140 330 L980 640 L420 690 L90 470 Z' fill='%23d9cfae' stroke='%237b6a43' stroke-width='6'/>"
        "<path d='M300 60 C340 260 520 360 470 680' fill='none' stroke='%236d92a8' stroke-width='10'/></svg>")
FOLK = {"id": "f-folk", "name": "The Salt Folk", "colour": "#2f6d7a", "standing": 3, "public": True, "agenda": "", "ties": [
    {"to": {"kind": "factions", "id": "f-guild"}, "words": "at war with", "feeling": -2, "way": "both"},
    {"to": {"kind": "factions", "id": "f-watch"}, "words": "sworn to", "feeling": 1, "way": "out"}]}
GUILD = {"id": "f-guild", "name": "The Tide Guild", "colour": "#8a4b2a", "standing": -4, "public": False, "agenda": "They buy the salt."}
WATCH = {"id": "f-watch", "name": "The Lamp Watch", "colour": "#6a6a2a", "standing": 0, "public": True, "agenda": ""}
REGIONS = [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1.25, "heldBy": "f-folk"}, {"id": "r2", "name": "Highmere", "terrain": "mountain", "priceMod": 1, "heldBy": "f-guild"},
           {"id": "r3", "name": "The Lantern Coast", "terrain": "coast", "priceMod": .9, "heldBy": "f-watch"}, {"id": "r4", "name": "Oxwood", "terrain": "forest", "priceMod": 1},
           {"id": "r5", "name": "The Grey Downs", "terrain": "grave", "priceMod": 1}]
CLOCKS = [{"id": f"k{i}", "label": name, "size": size, "filled": filled, "public": False, "advanceOnDay": daily} for i, (name, size, filled, daily) in enumerate(
    [("The tide rises", 6, 4, True), ("The guild arms itself", 8, 3, False), ("Suspicion", 6, 1, False), ("The lamp goes out", 4, 1, True), ("Water", 8, 2, False), ("Hope", 6, 0, False)])]
WORLD = {**CAMPAIGN, "regions": REGIONS, "factions": [FOLK, GUILD, WATCH], "clocks": CLOCKS, "mapId": "m1"}
MAP = {"id": "m1", "name": "The Drowned Coast", "campaignId": "c", "image": LAND, "w": 1200, "h": 720, "shown": True, "order": 0, "pins": [
    {"id": f"p{i}", "kind": "place", "label": r["name"], "linkKind": "region", "linkId": r["id"], "x": x, "y": y, "revealed": False} for i, (r, x, y) in enumerate(
        [(REGIONS[0], .3, .62), (REGIONS[1], .33, .2), (REGIONS[2], .74, .5), (REGIONS[3], .55, .8)])] + [
    {"id": "p-tower", "kind": "place", "label": "The cracked bell", "linkKind": "page", "linkId": "ch1", "x": .4, "y": .5, "revealed": False}]}
BRIDGE = {"id": "bridge", "kind": "place", "campaignId": "c", "name": "The Salt Bridge", "shown": False, "regionId": "r1", "createdAt": "2026-01-02T00:00:00Z", "parts": [{"id": "b1", "text": "Planks and rope.", "who": "dm"}]}
QUEST = {"id": "q1", "kind": "quest", "campaignId": "c", "name": "Ring the bell again", "state": "open", "regionId": "r1", "placeId": "ch1", "shown": False, "steps": [], "parts": []}
PRESS = "button, input, select, textarea, summary, a[href], [role='button'], [role='slider']"
SIGHT = """(what) => [...document.querySelectorAll('.heights-host ' + ':is(' + what + ')')].filter((n) => n.checkVisibility() && n.type !== 'hidden')
  .map((n) => n.tagName + ':' + (n.getAttribute('aria-label') || n.textContent || n.dataset.keep || '').trim().slice(0, 50))"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Rules(unittest.TestCase):
    def js(self, body):
        code = (f"const h = await import({json.dumps((APP / 'core/heights.js').as_uri())}); const places = await import({json.dumps((APP / 'core/places.js').as_uri())});"
                f"const pages = {json.dumps([*BELL, BRIDGE, QUEST])}; const c = {json.dumps(WORLD)}; const map = {json.dumps(MAP)}; const out = await (async () => {{ {body} }})(); console.log(JSON.stringify(out));")
        fake = "globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null }; globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x' };"
        got = subprocess.run(["node", "--input-type=module", "-e", fake + code], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_the_address_says_the_height(self):
        got = self.js("""const back = [{ h: 'world', id: null }, { h: 'region', id: 'reg a/b' }, { h: 'place', id: 'ch1' }].map((x) => [h.heightPath(x), h.readHeight(h.heightPath(x))]);
          return { back, bad: [null, '', 'sky', 'world/x'].map(h.readHeight), deep: places.deepIn('dm-screen/campaign/region/r%2F1'), part: places.partIn('dm-screen/campaign/region/r1'),
            deck: ['dm-deck', 'dm-screen/talk', 'dm-book'].map(places.leadsTo) };""")
        self.assertEqual([p for p, _ in got["back"]], ["world", "region/reg%20a%2Fb", "place/ch1"])
        self.assertEqual(got["back"][1][1], {"h": "region", "id": "reg a/b"})
        self.assertEqual(got["bad"], [None, None, None, {"h": "world", "id": None}])
        self.assertEqual((got["deep"], got["part"]), ("region/r%2F1", "campaign"))
        self.assertEqual(got["deck"], ["dm-screen/campaign/world", "dm-screen/talk", "dm-book"])

    def test_it_stands_at_the_height_that_fits(self):
        got = self.js("""const at = (x) => { const g = h.standAt({ campaign: c, pages, ...x }); return `${g.h}/${g.id}`; };
          return [at({}), at({ scene: 'ch1' }), at({ said: { h: 'region', id: 'r2' }, scene: 'ch1' }), at({ said: { h: 'region', id: 'gone' } }), at({ said: { h: 'place', id: 'gone' }, scene: 'fire' }),
            at({ was: { h: 'region', region: 'r3', scene: 'ch1' }, scene: 'ch1' }), at({ was: { h: 'region', region: 'r3', scene: 'ch1' }, scene: 'fire' }), at({ said: { h: 'place', id: 'q1' } })];""")
        self.assertEqual(got, ["world/null", "place/ch1", "region/r2", "region/r1", "place/fire", "region/r3", "place/fire", "place/null"])

    def test_who_holds_what_and_who_is_at_war(self):
        got = self.js("""const p = h.pactsOf(c); const two = h.pactsOf({ factions: [{ id: 'a', name: 'A', ties: [{ to: { kind: 'factions', id: 'b' }, way: 'in', words: 'owes' }, { to: { kind: 'people', id: 'x' }, way: 'both' }] }, { id: 'b', name: 'B' }] });
          return { p: p.map((x) => [x.a.id, x.b.id, x.both, x.words, x.feeling]), two: two.map((x) => [x.a.id, x.b.id]), holder: c.regions.map((r) => h.holderOf(c, r)?.id || null) };""")
        self.assertEqual(got["p"], [["f-folk", "f-guild", True, "at war with", -2], ["f-folk", "f-watch", False, "sworn to", 1]])
        self.assertEqual(got["two"], [["b", "a"]])
        self.assertEqual(got["holder"], ["f-folk", "f-guild", "f-watch", None, None])

    def test_the_picture_covers_no_name_with_another(self):
        got = self.js("""const pins = h.regionPins(map, c); const many = Array.from({ length: 7 }, (_, i) => ({ id: `x${i}`, x: .5, y: .5 }));
          const boxes = (l) => [...l.at.values()].map((b) => [b.x / 100 * l.w, b.y / 100 * l.h]);
          return { ids: pins.map((p) => p.id), size: (({ w, h: t }) => [w, t])(h.layPins(pins, map)), few: boxes(h.layPins(pins, map)), many: boxes(h.layPins(many, map)), box: [h.layPins(many, map).w, h.layPins(many, map).h] };""")
        self.assertEqual(got["ids"], ["r1", "r2", "r3", "r4"], "one with no pin is not drawn at a place somebody invented")
        self.assertAlmostEqual(got["size"][0] / got["size"][1], 1200 / 720, 1)
        for boxes in (got["few"], got["many"]):
            for i, (x, y) in enumerate(boxes):
                self.assertTrue(80 <= x <= got["box"][0] - 80 and 30 <= y <= got["box"][1] - 30, (x, y))
                for a, b in boxes[i + 1:]:
                    self.assertTrue(abs(x - a) >= 170 or abs(y - b) >= 58, boxes)

    def test_places_roads_and_people_of_a_region(self):
        got = self.js("""const scenes = pages.filter((p) => p.within); const inR1 = pages.map((p) => ({ ...p, ...(p.id === 'ch1' ? { regionId: 'r1' } : {}) })); const s = inR1.filter((p) => p.within);
          const people = [{ id: 'orla' }, { id: 'a', where: 'the inn at Salt March' }, { id: 'b', where: '[Bridge](pages/bridge)' }, { id: 'c', where: 'Saltmarch' }];
          return { places: h.placesIn('r1', inR1).map((p) => p.id), cellar: h.regionOf(c, s.find((p) => p.id === 'cellar'), s)?.id, road: h.regionOf(c, s.find((p) => p.id === 'ch2'), s)?.id || null,
            roads: h.roadsIn(scenes).map((x) => [x.page.id, x.miles, x.days]), people: h.peopleOf(c.regions[0], [s.find((p) => p.id === 'fire'), pages.find((p) => p.id === 'bridge')], people).map((p) => p.id) };""")
        self.assertEqual(got["places"], ["ch1", "bridge"] if got["places"][0] == "ch1" else ["bridge", "ch1"])
        self.assertEqual((got["cellar"], got["road"]), ("r1", None), "a scene lies where its chapter does")
        self.assertEqual(got["roads"], [["ch2", 60, 3]])
        self.assertEqual(got["people"], ["orla", "a", "b"])


    def test_a_place_nobody_chose_is_the_one_the_other_tabs_show(self):
        got = self.js("""const at = (x) => { const g = h.standAt({ campaign: c, pages, said: { h: 'place', id: null }, first: 'ch1', ...x }); return `${g.h}/${g.id}`; };
          return [at({}), at({ scene: 'fire' }), at({ said: { h: 'place', id: 'bridge' } }), at({ said: null })];""")
        self.assertEqual(got, ["place/ch1", "place/fire", "place/bridge", "world/null"])

    def test_high_cards_and_the_words_between_them_cover_nothing(self):
        got = self.js("""const pins = Array.from({ length: 8 }, (_, i) => ({ id: `x${i}`, x: .3 + (i % 3) * .15, y: .3 + i * .05, tall: i % 2 ? 102 : 76 })); const a = h.layPins(pins, map);
          const b = h.layPins([['p', .1, .1], ['q', .9, .1], ['r', .9, .9], ['s', .1, .9]].map(([id, x, y]) => ({ id, x, y })), map); const all = b.boxes.map((x) => x.id);
          const ties = all.flatMap((p, i) => all.slice(i + 1).map((q) => ({ from: p, to: q, words: 'at war' })));
          const words = h.layTies(ties, b, b).filter(Boolean).map((l) => ({ x: l.x / 100 * b.w, y: l.y / 100 * b.h, w: 68, h: 22 }));
          const full = h.layPins(Array.from({ length: 40 }, (_, i) => ({ id: `y${i}`, x: .5, y: .5 })), map);
          return { all: a.boxes, words: [...b.boxes, ...words], n: [a.boxes.length, words.length], full: [full.at.size, full.boxes] , card: [h.cardOn('Vale'), h.cardOn('The Lantern Coast', true)] };""")
        self.assertGreater(got["n"][0], 5)
        self.assertGreater(got["n"][1], 3, "two that cross do not stand on each other")
        self.assertLess(got["full"][0], 40, "one with no room is left to stand under the picture")
        for boxes in (got["all"], got["words"], got["full"][1]):
            for i, a in enumerate(boxes):
                for b in boxes[i + 1:]:
                    self.assertTrue(abs(a["x"] - b["x"]) >= (a["w"] + b["w"]) / 2 - 1 or abs(a["y"] - b["y"]) >= (a["h"] + b["h"]) / 2 - 1, (a, b))
        self.assertLess(got["card"][0]["h"], got["card"][1]["h"])


class Heights(Screens):
    UNFOLDED = ()

    def setUp(self):
        super().setUp()
        self.keep("campaigns", WORLD)
        self.keep("maps", MAP)
        self.keep("npcs", ORLA)
        self.keep("npcs", {"id": "bram", "name": "Bram Oake", "campaignId": "c", "shown": False, "notes": [], "where": "The ferry in Salt March", "disposition": 0})
        for p in (*BELL, BRIDGE, QUEST):
            self.keep("pages", {**p, **({"regionId": "r1"} if p["id"] == "ch1" else {})})

    def at(self, address="dm-screen/campaign"):
        page = self.page(role="dm")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{address}")
        page.wait_for_selector(".heights-host .heights [aria-pressed='true']")
        return page

    def stands(self, page, height, address):
        self.until(page, "(a) => location.hash === '#dm-screen/campaign/' + a", address)
        self.until(page, "(h) => document.querySelector('.heights-pick [aria-pressed=\\'true\\']')?.textContent === h", height)

    def way(self, page):
        return page.locator(".heights-way > :is(button, [aria-current])").all_inner_texts()

    def test_campaign_opened_before_the_first_choice_is_saved(self):
        """It stands at the place that was picked, while the choice is being saved and after."""
        camp = self.disk("campaigns", "c")
        camp.pop("screen", None)
        self.keep("campaigns", camp)
        page = self.page(role="dm")
        page.goto(f"{self.base}/#dm-screen/out")
        page.wait_for_selector("[data-keep='scr:scene']")
        held = []
        page.route("**/api/campaigns/c*", lambda r: held.append(r) if r.request.method == "PUT" and not held else r.fallback())
        page.select_option("[data-keep='scr:scene']", "cellar")
        page.locator("#modes [data-place]", has_text="Campaign").first.click()
        self.stands(page, "A place", "place/cellar")
        self.assertTrue(held)
        self.assertNotEqual((self.disk("campaigns", "c").get("screen") or {}).get("scene"), "cellar")
        for r in held:
            r.continue_()
        self.came(lambda: (self.disk("campaigns", "c").get("screen") or {}).get("scene"), "cellar")
        self.stands(page, "A place", "place/cellar")

    def test_down_to_a_place_and_up_again(self):
        page = self.at()
        self.stands(page, "The world", "world")
        self.assertEqual(page.locator(".world-map .region-card").count(), 4)
        self.assertEqual(page.locator(".region-cards .region-card").all_inner_texts(), ["The Grey Downs\nNobody holds it"])
        self.assertEqual(page.locator(".world-tie.is-bad").inner_text(), "at war with")
        page.click("[data-region='r1']")
        self.stands(page, "A region", "region/r1")
        self.assertEqual(self.way(page), ["The world", "Salt March"])
        page.click("[data-place-id='ch1']")
        self.stands(page, "A place", "place/ch1")
        self.assertEqual(self.way(page), ["The world", "Salt March", "The Bell Tower"])
        self.shows(page, "What the book says", ".heights-host")
        page.click("[data-keep='way:region']")
        self.stands(page, "A region", "region/r1")
        page.go_back()
        self.stands(page, "A place", "place/ch1")
        page.click("[data-keep='height:world']")
        self.stands(page, "The world", "world")
        self.assertEqual(page.crashed, [])

    def test_it_opens_at_the_scene_that_is_on_and_goes_along_with_it(self):
        self.keep("campaigns", {**WORLD, "screen": {"scene": "cellar"}})
        page = self.at()
        self.stands(page, "A place", "place/cellar")
        page.select_option("[data-keep='scr:scene']", "fire")
        self.stands(page, "A place", "place/fire")
        page.click("[data-keep='way:region']")
        self.stands(page, "A region", "region/r1")
        page.select_option("[data-keep='scr:scene']", "ch1")
        self.came(lambda: self.disk("campaigns", "c")["screen"]["scene"], "ch1")
        self.stands(page, "A region", "region/r1")

    def test_the_height_and_what_is_open_are_still_there(self):
        page = self.at()
        page.click("[data-keep='open:calendar']")
        page.wait_for_selector(".calendar-panel")
        self.whole(page)
        page.click("[data-region='r3']")
        self.stands(page, "A region", "region/r3")
        page.click("#modes [data-place='combat']")
        page.wait_for_selector(".scr-body[aria-label='Combat']")
        page.click("#modes [data-place='campaign']")
        self.stands(page, "A region", "region/r3")
        page.evaluate("() => history.replaceState(null, '', '#dm-screen/campaign')")
        page.reload()
        self.stands(page, "A region", "region/r3")
        page.click("[data-keep='height:world']")
        page.wait_for_selector(".calendar-panel")
        # Another campaign has its own.
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False, "regions": [{"id": "z", "name": "Ashfall", "terrain": "desert", "priceMod": 1}]})
        page.click(".life-camp")
        page.click(".life-list button:text-is('Ash on the Water')")
        page.wait_for_selector("[data-region='z']")
        self.stands(page, "The world", "world")
        self.assertEqual(page.crashed, [])

    def test_the_address_of_the_deck_leads_to_the_world(self):
        self.keep("campaigns", {**WORLD, "screen": {"scene": "cellar"}})
        page = self.at("dm-deck")
        self.stands(page, "The world", "world")
        page.click("#modes [data-place='main']")
        page.wait_for_selector(".scr-body[aria-label='Main']")
        page.evaluate("() => { location.hash = '#dm-deck'; }")
        self.stands(page, "The world", "world")
        self.assertEqual(page.locator("#modes [data-place]").count(), 6)
        self.assertEqual(page.get_attribute("#modes [data-place='campaign']", "aria-current"), "true")

    def test_a_region_that_is_gone_leads_to_one_there_is(self):
        page = self.at("dm-screen/campaign/region/nowhere")
        self.stands(page, "A region", "region/r1")

    def test_no_height_shows_more_than_thirty_things_to_press(self):
        page = self.at()
        page.set_viewport_size({"width": 1366, "height": 768})
        for height, wait in (("world", "[data-region='r1']"), ("region/r1", "[data-place-id='ch1']"), ("place/ch1", ".scr-text")):
            page.evaluate("(h) => { location.hash = '#dm-screen/campaign/' + h; }", height)
            page.wait_for_selector(f".heights-host {wait}")
            # A number of a chart is dragged or typed: one thing with two ways in.
            seen = [x for x in page.evaluate(SIGHT, PRESS) if not x.endswith(" value")]
            self.assertLessEqual(len(seen), 30, f"{height}: {seen}")
            self.assertGreater(len(seen), 8, height)
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, height)
            rows = page.evaluate("() => [...document.querySelectorAll('.heights-host .btnrow, .heights-rooms')].filter((r) => r.checkVisibility()).map((r) => [...r.querySelectorAll('button')].filter((b) => b.checkVisibility()).length)")
            self.assertLessEqual(max(rows or [0]), 7, f"{height}: a row of more than seven")

    # Every part the Deck had, by something only it has, and what unfolds it.
    DECK = {"today": ".today", "the day": "text=Advance the day", "ready": "[data-ready='always']", "clocks": ".clock-row", "regions": "[data-region]", "standings": "[data-chart-of], .chart",
            "open:today": ".week, [data-keep='jump-day']", "open:regions": "[data-keep='region-name']", "open:clocks": "[data-keep='clock-name']", "open:factions": "[data-keep='faction-name']",
            "open:quests": ".quest-board", "open:calendar": ".calendar-panel", "open:maps": ".map-tools", "open:charts": "#chart-board", "open:house": "[data-keep='scr:house']",
            "open:moves": ".moves-panel", "open:books": "[data-keep='setting-text']", "open:campaigns": "[data-room='campaigns']"}

    def test_every_part_of_the_deck_has_its_place(self):
        page = self.at("dm-deck")
        for key, sel in self.DECK.items():
            if key.startswith("open:"):
                self.assertEqual(page.locator(".heights-host").locator(sel).count(), 0, f"{key} is folded at first")
                self.whole(page)
                page.click(f"[data-keep='{key}']")
            page.locator(".heights-host").locator(sel).first.wait_for()
        for words in ("The week ahead", "Go to that day", "Move party here", "Start a clock", "Add faction", "Agenda", "+ party", "Add another map", "Split the text", "On the shelf",
                      "Economy", "Standing over the days", "Who knows whom", "secret", "manual", "Rename", "Unknown", "When it strikes..."):
            self.assertIn(words, page.inner_text(".heights-host"), words)
        self.assertEqual(page.crashed, [])

    def test_a_region_is_changed_where_it_is_read(self):
        page = self.at("dm-screen/campaign/region/r2")
        page.select_option("[data-keep='scr:held:r2']", "f-watch")
        self.came(lambda: self.disk("campaigns", "c")["regions"][1]["heldBy"], "f-watch")
        page.click("[data-keep='region:party']")
        self.came(lambda: self.disk("campaigns", "c")["currentRegionId"], "r2")
        self.shows(page, "The party is here", ".heights-host")
        page.click("[data-keep='open:places']")
        page.fill("[data-keep='scr:place-new']", "The Toll House")
        page.click("[data-keep='place:add']")
        page.locator(".place-card", has_text="The Toll House").click()
        self.until(page, "() => location.hash.startsWith('#dm-screen/campaign/place/')")
        self.assertEqual(self.way(page), ["The world", "Highmere", "The Toll House"])
        page.click("[data-keep='height:world']")
        self.shows(page, "Held by The Lamp Watch", "[data-region='r2']")
        self.assertEqual(page.crashed, [])

    def test_whom_they_meet_is_the_same_until_asked(self):
        page = self.at("dm-screen/campaign/region/r1")
        box = page.locator("[aria-label='Who they meet on the road']")
        first = box.inner_text()
        page.reload()
        box.wait_for()
        self.assertEqual(box.inner_text(), first)
        for _ in range(6):
            box.get_by_role("button", name="Somebody else").click()
        self.until(page, "(was) => document.querySelector(\"[aria-label='Who they meet on the road']\").innerText !== was", first)
        self.shows(page, "Orla Venn", "[aria-label='Its people']")
        self.shows(page, "Bram Oake", "[aria-label='Its people']")

    def test_a_place_says_what_is_open_and_leads_to_its_pin(self):
        page = self.at("dm-screen/campaign/place/ch1")
        self.shows(page, "Getting ready", ".heights-host")
        self.shows(page, "Ring the bell again", ".heights-host")
        page.click("[data-keep='scr:fill:scene']")
        self.came(lambda: len(self.disk("pages", "ch1").get("run", {}).get("lines", [])) > 0, True)
        page.click("[data-keep='place:stage']")
        self.came(lambda: self.disk("campaigns", "c").get("screen", {}).get("scene"), "ch1")
        self.shows(page, "On the stage", ".heights-host")
        page.get_by_role("button", name="Show The cracked bell on The Drowned Coast").click()
        self.stands(page, "The world", "world")
        page.wait_for_selector(".map-frame")
        page.click("[data-keep='scr:run']")
        page.click("[data-keep='height:place']")
        self.shows(page, "What the book says", ".heights-host")
        self.assertNotIn("Getting ready", page.inner_text(".heights-host"))
        self.assertEqual(page.crashed, [])

    def test_who_goes_on_while_the_pick_is_saved_is_not_called_back(self):
        page = self.at("dm-screen/campaign/place/ch1")
        held = []
        page.route("**/api/campaigns/c*", lambda r: held.append(r) if r.request.method == "PUT" and not held else r.fallback())
        page.click("[data-keep='place:stage']")
        self.shows(page, "On the stage", ".heights-host")
        page.click("[data-keep='height:world']")
        self.stands(page, "The world", "world")
        self.assertTrue(held)
        with page.expect_response(lambda r: "/api/campaigns/c" in r.url and r.request.method == "PUT"):
            held[0].continue_()
        self.came(lambda: self.disk("campaigns", "c").get("screen", {}).get("scene"), "ch1")
        page.evaluate("() => new Promise((ok) => setTimeout(ok, 2000))")       # the app's own pauses are a quarter here
        self.stands(page, "The world", "world")
        self.assertEqual(page.crashed, [])

    def test_a_change_on_the_world_is_known_to_the_whole_screen(self):
        page = self.at()
        page.click("text=Advance the day")
        self.came(lambda: self.disk("campaigns", "c")["day"], 13)
        page.click("#modes [data-place='main']")
        page.wait_for_selector(".scr-body[aria-label='Main']")
        self.keep("campaigns", self.disk("campaigns", "c"))
        page.click("#modes [data-place='campaign']")
        self.shows(page, "13", ".today")
        self.assertEqual(page.crashed, [])

    def test_a_player_is_not_told_who_holds_a_region(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for path in ("/api/campaigns", "/api/campaigns/c"):
            self.assertNotIn(b"heldBy", self.get(path, token=kim["token"]).raw, path)
            self.assertIn(b"heldBy", self.get(path, token=dm["token"]).raw, path)


    # ---- what a review found ----

    def whole(self, page):
        """One part at a time is the rule (test_safer.py LongScreens); here more than one is looked at together."""
        way = page.locator("[data-keep='open:all']")
        if way.count() and way.get_attribute("aria-pressed") != "true":
            way.click()
            page.wait_for_selector("[data-keep='open:all'][aria-pressed='true']")

    def fold_out(self, page, *keys):
        for key in keys:
            self.whole(page)
            if page.get_attribute(f"[data-keep='open:{key}']", "aria-expanded") != "true":
                page.click(f"[data-keep='open:{key}']")
            page.wait_for_selector(f"[data-keep='open:{key}'][aria-expanded='true']")

    def test_the_chapter_that_is_drafted_is_the_one_of_the_place(self):
        self.keep("campaigns", {**WORLD, "screen": {"scene": "ch1"}})
        page = self.page(role="dm")
        got = self.get("/api/providers").body
        got["providers"]["ollama"]["configured"] = True
        for job in ("dm_screen_draft", "dm_chapter_draft", "dm_book_holes"):
            got["willDo"][job] = {"service": "ollama", "label": "Ollama", "model": "m", "name": "m", "cents": 0, "paid": False, "rung": "here"}
        page.route("**/api/providers*", lambda r: r.fulfill(json=got))
        sent = []

        def lot(r):
            if r.request.method == "POST":
                sent.append(r.request.post_data)
            r.fulfill(json={"ok": True, "cents": 0, "questions": 1, "terms": {"cents": 0, "questions": 1}})
        page.route("**/api/lot*", lot)
        page.goto(f"{self.base}/#dm-screen/campaign/place/ch2")
        page.click("[data-keep='scr:draft:chapter']")
        self.until(page, "() => /in this chapter/.test(document.querySelector('.helper-long, .helper')?.innerText || '')")
        self.came(lambda: bool(sent), True)
        self.assertIn("The Marsh Road", sent[0])
        self.assertNotIn("The Bell Tower", sent[0])

    def test_words_not_sent_wait_for_the_dm(self):
        page = self.at()
        self.fold_out(page, "books", "factions")
        page.fill("[data-keep='setting-text']", "# The Salt March\nReeds and rain.")
        page.fill("[data-keep='faction-name']", "The Reed Court")
        page.click("[data-region='r1']")
        self.stands(page, "A region", "region/r1")
        page.click("[data-keep='height:world']")
        self.stands(page, "The world", "world")
        self.assertEqual(page.input_value("[data-keep='setting-text']"), "# The Salt March\nReeds and rain.")
        self.assertEqual(page.input_value("[data-keep='faction-name']"), "The Reed Court")
        page.click("[data-keep='open:books']")
        self.until(page, "() => !document.querySelector(\"[data-keep='setting-text']\")")
        page.click("[data-keep='open:books']")
        self.assertIn("Reeds", page.input_value("[data-keep='setting-text']"))
        # What was sent does not come back.
        page.click("text=Add faction")
        self.came(lambda: len(self.disk("campaigns", "c")["factions"]), 4)
        page.click("[data-region='r1']")
        self.stands(page, "A region", "region/r1")
        page.click("[data-keep='height:world']")
        self.stands(page, "The world", "world")
        self.assertEqual(page.input_value("[data-keep='faction-name']"), "")
        self.assertEqual(page.crashed, [])

    def test_a_house_rule_empties_its_own_field_and_no_other(self):
        page = self.at()
        self.fold_out(page, "books", "factions", "house")
        page.fill("[data-keep='setting-text']", "Reeds and rain.")
        page.fill("[data-keep='faction-name']", "The Reed Court")
        page.fill("[data-keep='scr:house']", "A flask may be drunk at once")
        page.click("[data-keep='scr:house:add']")
        self.came(lambda: len(self.disk("campaigns", "c").get("screen", {}).get("house", [])), 1)
        page.locator("[data-room='house'] .desk-row", has_text="A flask may be drunk at once").wait_for()
        self.assertEqual(page.input_value("[data-keep='scr:house']"), "")
        self.assertIn("Reeds", page.input_value("[data-keep='setting-text']"))
        self.assertEqual(page.input_value("[data-keep='faction-name']"), "The Reed Court")
        self.assertEqual(page.crashed, [])

    def test_a_rule_that_was_not_saved_is_still_typed(self):
        page = self.at()
        self.fold_out(page, "house")
        page.fill("[data-keep='scr:house']", "Nobody drinks twice")
        page.route("**/api/campaigns/**", lambda r: r.abort() if r.request.method != "GET" else r.fallback())
        page.click("[data-keep='scr:house:add']")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:house']\").value === 'Nobody drinks twice'")
        page.unroute("**/api/campaigns/**")
        page.click("[data-keep='scr:house:add']")
        self.came(lambda: [r["text"] for r in self.disk("campaigns", "c").get("screen", {}).get("house", [])], ["Nobody drinks twice"])

    def to(self, page, name):
        page.click(".life-camp")
        page.click(f".life-list button:text-is('{name}')")
        self.until(page, "(n) => document.querySelector('.life-camp').textContent.includes(n)", name)

    def test_each_campaign_is_where_it_was_left(self):
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Ash on the Water", "active": False, "regions": [{"id": "z", "name": "Ashfall", "terrain": "desert", "priceMod": 1}, {"id": "y", "name": "Cinder", "terrain": "desert", "priceMod": 1}]})
        page = self.at()
        self.stands(page, "The world", "world")
        self.to(page, "Ash on the Water")
        page.click("[data-region='y']")
        self.stands(page, "A region", "region/y")
        self.to(page, "The Drowned Bell")
        self.stands(page, "The world", "world")
        self.to(page, "Ash on the Water")
        self.stands(page, "A region", "region/y")
        self.assertEqual(self.way(page), ["The world", "Cinder"])

    def test_a_clock_that_runs_is_seen_before_those_that_are_done(self):
        old = [{"id": f"o{i}", "label": f"Old {i}", "size": 4, "filled": 4, "public": False, "advanceOnDay": False,
                "fired": {"id": f"o{i}:1", "n": 1, "day": 3, "from": 3, "standing": [{"factionId": "f-folk", "by": 1, "value": 3}], "did": [], "todo": []}} for i in range(4)]
        siege = {"id": "siege", "label": "The siege lands", "size": 6, "filled": 5, "public": False, "advanceOnDay": False}
        self.keep("campaigns", {**WORLD, "clocks": [*old, siege]})
        page = self.at()
        first = page.locator(".clock-cards").first
        self.assertEqual(first.locator(".clock-row").first.get_attribute("data-id"), "siege")
        self.assertEqual(first.locator(".clock-row").count(), 3)
        self.assertFalse(page.locator("[data-keep='strike:undo:o3']").is_visible())
        page.click("summary:has-text('And 2 more')")
        page.locator("[data-keep='strike:undo:o3']").wait_for()
        # What struck today is in sight, beside one that runs.
        old[3]["fired"]["day"] = 12
        self.keep("campaigns", {**WORLD, "clocks": [*old, siege]})
        page.reload()
        page.locator("[data-keep='strike:undo:o3']").wait_for()
        self.assertEqual([r.get_attribute("data-id") for r in page.locator(".clock-cards").first.locator(".clock-row").all()][:2], ["o3", "siege"])

    def test_a_fold_that_is_drawn_again_under_the_finger_opens(self):
        """Down and up on the same line. News from the table came in between, and the browser brings no click."""
        clocks = [{"id": f"o{i}", "label": f"Old {i}", "size": 4, "filled": i % 4, "public": False, "advanceOnDay": False} for i in range(5)]
        self.keep("campaigns", {**WORLD, "clocks": clocks})
        page = self.at()
        fold = "summary:has-text('And 2 more')"
        row = "[data-keep='scr:fold:clocks']"
        # The page draws itself a few times while it opens. This begins when it has rested for half a second.
        self.until(page, """async (s) => { const one = document.querySelector(s); if (!one) return false;
          one.scrollIntoView({ block: 'center' }); await new Promise((ok) => setTimeout(ok, 500)); return one.isConnected; }""", row)
        for opened in (True, False):
            at = link.place(page, fold)
            page.mouse.move(at["x"] + 20, at["y"] + at["height"] / 2)
            page.mouse.down()
            page.evaluate("""(s) => { const held = document.querySelector(s); const news = held.cloneNode(true); news.open = held.open; held.replaceWith(news); }""", row)
            page.mouse.up()
            self.until(page, "([s, o]) => document.querySelector(s).open === o", [row, opened])
            page.wait_for_timeout(200)      # and it is one press, not two
            self.assertEqual(page.evaluate("(s) => document.querySelector(s).open", row), opened)
        self.assertEqual(page.crashed, [])

    def test_no_card_on_the_picture_covers_another(self):
        names = ["Salt March", "The Lantern Coast of the Drowned", "Grey Downs", "Vale", "The Long Marshes of Highmere", "Oxwood", "Thornwick and the Hollow Hills", "Sill"]
        regions = [{"id": f"g{i}", "name": n, "terrain": "swamp", "priceMod": 1, "heldBy": ["f-folk", "f-guild", "f-watch"][i % 3]} for i, n in enumerate(names)]
        spots = [(.2, .3), (.25, .35), (.5, .5), (.52, .45), (.7, .6), (.72, .3), (.4, .8), (.45, .75)]
        self.keep("campaigns", {**WORLD, "regions": regions, "currentRegionId": "g1"})
        self.keep("maps", {**MAP, "pins": [{"id": f"p{i}", "kind": "place", "label": n, "linkKind": "region", "linkId": f"g{i}", "x": x, "y": y, "revealed": False} for i, (n, (x, y)) in enumerate(zip(names, spots))]})
        page = self.at()
        page.wait_for_selector(".world-map .region-card")
        self.assertEqual(page.locator("[data-region]").count(), 8)
        for wide in (1366, 1000):
            page.set_viewport_size({"width": wide, "height": 768})
            over = page.evaluate("""() => { const all = [...document.querySelectorAll('.world-map > :is(.region-card, .world-tie)')].map((n) => [n.textContent, n.getBoundingClientRect()]); const out = [];
              all.forEach(([a, r], i) => all.slice(i + 1).forEach(([b, s]) => { if (Math.min(r.right, s.right) - Math.max(r.left, s.left) > 1 && Math.min(r.bottom, s.bottom) - Math.max(r.top, s.top) > 1) out.push([a, b]); })); return out; }""")
            self.assertEqual(over, [], wide)

    def test_a_place_of_another_adventure_can_be_put_on_the_stage(self):
        self.keep("campaigns", {**WORLD, "screen": {"scene": "ch1"}})
        page = self.at("dm-screen/campaign/place/bridge")
        self.shows(page, "Your own pages will open with it", ".heights-host")
        page.click("[data-keep='place:stage']")
        self.came(lambda: (self.disk("campaigns", "c")["screen"]["scene"], self.disk("campaigns", "c")["screen"].get("root")), ("bridge", "own"))
        self.shows(page, "On the stage", ".heights-host")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'bridge'")
        page.evaluate("() => { location.hash = '#dm-screen/campaign/place/ch2'; }")
        self.shows(page, "The Salt Bell will open with it", ".heights-host")
        page.click("[data-keep='place:stage']")
        self.came(lambda: (self.disk("campaigns", "c")["screen"]["scene"], self.disk("campaigns", "c")["screen"].get("root")), ("ch2", "root"))

    def test_what_is_on_another_tab_is_said_to_come_with_the_scene(self):
        chart = [{"id": "t1", "kind": "map", "name": "The road", "text": "Mud.", "by": "ai"}]
        self.keep("campaigns", {**WORLD, "screen": {"scene": "ch1"}})
        for rid in ("ch1", "ch2"):
            self.keep("pages", {**next(p for p in BELL if p["id"] == rid), "run": {"things": chart}, "things": chart})
        page = self.at("dm-screen/campaign/place/ch2")
        self.shows(page, "The map of the scene is on Out of combat, once this place is on the stage.", ".heights-host")
        page.evaluate("() => { location.hash = '#dm-screen/campaign/place/ch1'; }")
        self.shows(page, "The map of the scene is on Out of combat.", ".heights-host")

    def test_a_place_with_no_scene_chosen_has_its_address_and_the_way_up(self):
        page = self.at()
        page.click("[data-keep='height:place']")
        self.stands(page, "A place", "place/ch1")
        self.assertEqual(self.way(page), ["The world", "Salt March", "The Bell Tower"])

    def test_a_big_book_is_no_wall_of_buttons(self):
        for i in range(70):
            self.keep("pages", {**page(f"big{i}", f"Chapter {i}", 100 + i, {"text": "A room."}), "regionId": "r1"})
        self.keep("campaigns", {**WORLD, "regions": REGIONS + [{"id": f"n{i}", "name": f"Far {i}", "terrain": "forest", "priceMod": 1} for i in range(20)]})
        desk = self.at("dm-screen/campaign/region/r1")
        desk.set_viewport_size({"width": 1366, "height": 768})
        for height, wait in (("region/r1", ".place-card"), ("place/big40", ".scr-chapters [aria-current]"), ("world", "[data-region='r1']")):
            desk.evaluate("(h) => { location.hash = '#dm-screen/campaign/' + h; }", height)
            desk.wait_for_selector(f".heights-host {wait}")
            seen = [x for x in desk.evaluate(SIGHT, PRESS) if not x.endswith(" value")]
            self.assertLessEqual(len(seen), 32, f"{height}: {seen}")
            if height == "place/big40":
                self.assertEqual(desk.locator(".scr-chapters [aria-current]:visible").inner_text(), "Chapter 40")
        desk.evaluate("() => { location.hash = '#dm-screen/campaign/region/r1'; }")
        desk.click("summary:has-text('And 60 more')")
        desk.click("[data-place-id='big60']")
        self.stands(desk, "A place", "place/big60")
        desk.go_back()
        # The list is still open.
        desk.locator("[data-place-id='big60']").wait_for()


if __name__ == "__main__":
    unittest.main()
