"""Sizes and places out of the book: what the app reads, what a model may say, what the DM keeps, and that no player hears of it.

    python3 -m unittest tests.test_lay -v
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_living_map as maps
import tests.test_studio as studio
from tests._harness import ROOT, table
from tests.test_living_map import setUpModule, tearDownModule  # noqa: F401

NODE = shutil.which("node")
SHOTS = os.environ.get("STAGE_SHOTS")
FOOT = 8


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(700)
        page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))


def js(body, **given):
    code = ("import * as Y from './app/core/lay.js'; import * as L from './app/core/living-map.js'; import * as A from './app/core/arena-map.js'; import * as T from './app/core/scene-things.js';"
            "import { readFileSync } from 'node:fs'; const G = JSON.parse(readFileSync(0, 'utf8'));"
            "const scene = (page, more = {}) => L.sceneMap({ page, people: [], heroes: [{ id: 'kim', name: 'Kim', cls: 'fighter' }, { id: 'ann', name: 'Ann', cls: 'wizard' }], ...more });"
            "const laid = (page, lay) => ({ ...page, run: { ...(page.run || {}), lay } });"
            "const out = (() => {" + body + "})(); process.stdout.write(JSON.stringify(out ?? null)); process.exit(0);")
    got = subprocess.run([NODE, "--input-type=module", "-e", code], cwd=ROOT, input=json.dumps({"bridge": maps.BRIDGE, "crypt": maps.CRYPT, "halls": HALLS, **given}),
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    if got.returncode:
        raise AssertionError(got.stderr[-1500:])
    return json.loads(got.stdout)


def page(pid, name, text, **more):
    return {"id": pid, "name": name, "kind": "lore", "campaignId": "c", "shown": False, "updatedAt": "2026-12-01T10:00:00.000Z", "parts": [{"id": "a", "who": "dm", "text": text}], **more}


HALLS = page("pg-halls", "The Sunken Halls",
             "1. Gatehouse. This room is 20 feet by 30 feet. A door in the east wall leads to area 2.\n\n"
             "2. Hall of Salt. The hall is 40 feet wide and 60 feet long. A stone altar stands against the north wall. Two [goblins](monsters/goblin) wait in the southeast corner. The party is surprised as the fight begins.\n\n"
             "3. Flooded den. Water drips here. A chest stands somewhere near the water, close to the wall.")
SECRET = ("Sunken", "Salt", "north wall", "goblin", "40 feet")

SIZES = [
    ("This room is 20 feet by 30 feet.", (30, 20)), ("The hall is 40 feet wide and 60 feet long.", (60, 40)), ("A 40-foot-wide, 60-foot-long hall.", (60, 40)),
    ("A 30-foot-square chamber.", (30, 30)), ("The cave is roughly 50 feet in diameter.", (50, 50)), ("A 10-foot-wide corridor runs north.", (10, None)), ("The hall is 20 ft. x 30 ft.", (30, 20)),
    ("This 20-by-30-foot room smells of smoke.", (30, 20)), ("The chamber measures 60 by 40 feet.", (60, 40)), ("The room is forty feet wide and sixty feet long.", (60, 40)),
    ("The room is 25' x 35'.", (35, 25)), ("The hall is 30 feet wide, 50 feet long, and 20 feet high.", (50, 30)), ("The clearing is a hundred feet across.", (100, 100)),
    ("The circular chamber has a radius of 25 feet.", (50, 50)), ("A statue, 10 feet tall, stands in this 30-foot-square room.", (30, 30)), ("The tavern is 40 feet on a side.", (40, 40)),
    ("The temple has a length of 90 feet and a width of 45 feet.", (90, 45)), ("This twenty-five-foot-square cell is bare.", (25, 25)),
]
NO_SIZE = [
    "Each creature in a 20-foot-radius sphere must save.", "The ceiling is 30 feet high.", "It has a speed of 30 feet.", "Cold air.", "A 10-foot-square, 20-foot-deep pit yawns in the hall.",
    "A 10-foot-wide river crosses the cave.", "A wall of fire 60 feet long and 10 feet wide appears.", "A rug, 10 feet by 15 feet, covers the floor.", "Goblins within 30 feet attack.",
    "A lantern sheds bright light in a 30-foot radius.", "The dragon breathes fire in a 60-foot line that is 5 feet wide.", "Each creature in a 15-foot cone must make a save.",
    "A table 10 feet long fills the kitchen.", "The spell fills a 20-foot-square area.", "This hall is 1,000 feet long.", "The bridge is 10 feet wide and 50 feet long.",
    "A creature that steps on a 10-foot by 10-foot area falls into the pit.",
]


@unittest.skipUnless(NODE, "node is not installed")
class Read(unittest.TestCase):
    """What the app reads by itself."""

    def test_sizes_of_rooms_and_of_nothing_else(self):
        got = js("return G.all.map((t) => Y.sizeIn(t));", all=[t for t, _ in SIZES] + NO_SIZE)
        for (text, (w, h)), size in zip(SIZES, got):
            self.assertIsNotNone(size, text)
            self.assertEqual((size["w"], size["h"]), (w, h), text)
        for text, size in zip(NO_SIZE, got[len(SIZES):]):
            self.assertIsNone(size, text)
        self.assertEqual([got[4]["shape"], got[0]["shape"]], ["round", "square"])

    def test_a_scene_is_read_with_its_places_ways_and_the_surprise(self):
        got = js("return Y.lookAt(G.halls, scene(G.halls));")
        self.assertEqual({n: (r["w"], r["h"]) for n, r in got["rooms"].items()}, {"1": (30, 20), "2": (60, 40)})
        self.assertEqual({k: v["place"] for k, v in got["things"].items()}, {"prop:1:door": "east wall", "prop:2:altar": "north wall", "foe:goblin": "southeast corner"})
        self.assertEqual([(j["a"], j["b"], j["wall"]) for j in got["joins"]], [(1, 2, "east")])
        self.assertEqual(got["fight"]["surprised"], "party")

    def test_what_waits_for_the_dm_has_the_books_own_sentence(self):
        got = js("""const map = scene(G.halls); const rows = Y.rowsOf(G.halls, map); const of = Y.markOfPage(G.halls); const all = Y.keepAll(null, rows, of);
          const after = Y.rowsOf(laid(G.halls, all), map); const gone = Y.refuseRow(all, rows.find((r) => r.key === 'thing:foe:goblin'));
          return { rows, all, after, left: Y.rowsOf(laid(G.halls, gone), map).map((r) => r.key), back: Y.rowsOf(laid(G.halls, Y.dropRow(all, rows[0])), map)[0],
            stale: [Y.isStale(laid(G.halls, all)), Y.isStale(laid({ ...G.halls, parts: [{ ...G.halls.parts[0], text: 'Nothing.' }] }, all))] };""")
        rows = {r["key"]: r for r in got["rows"]}
        self.assertEqual(rows["room:2"]["words"], "The hall is 40 feet wide and 60 feet long.")
        self.assertIsNone(rows["room:3"]["said"])
        self.assertNotIn("3", got["all"]["rooms"], "a room without a sentence is never kept by that press")
        self.assertEqual({v["from"] for v in got["all"]["rooms"].values()}, {"book"})
        self.assertNotIn("feet", json.dumps(got["all"]), "the lay has no word of the book")
        self.assertTrue(all(r["kept"] and not r["said"] for r in got["after"] if r["key"] != "room:3"))
        self.assertNotIn("thing:foe:goblin", got["left"])
        self.assertTrue(got["back"]["said"] and not got["back"]["kept"])
        self.assertEqual(got["stale"], [False, True])


@unittest.skipUnless(NODE, "node is not installed")
class Drawn(unittest.TestCase):
    """The map out of what was kept."""

    def test_without_a_lay_a_map_is_what_it_was(self):
        got = maps.Made("js").js("return [scene(G.bridge), scene(G.crypt)];")
        # As they were before there was a lay. Where a map is changed on purpose, these are its new marks.
        self.assertEqual([hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16] for m in got], ["d06c4b946c4c07c6", "38f556e64e43a04c"])
        self.assertTrue(js("return JSON.stringify(scene(G.crypt)) === JSON.stringify(scene({ ...G.crypt, layIdea: { rooms: { 1: { w: 20, h: 20 } }, things: { 'prop:1:statue': { place: 'middle' } } } }));"), "what waits is never drawn")

    def test_a_room_has_the_feet_that_were_kept_and_everything_stands_in_it(self):
        got = js("""const make = (w, h) => scene(laid(G.crypt, { rooms: { 2: { w, h, shape: 'square', from: 'book' } } }));
          return [make(40, 60), make(40, 60), make(20, 30), make(60, 90), scene(laid(G.bridge, { rooms: { 1: { w: 30, h: 20, shape: 'round' } } }))];""")
        self.assertEqual(got[0], got[1])
        for m, (n, w, h) in zip([got[0], *got[2:]], [(2, 40, 60), (2, 20, 30), (2, 60, 90), (1, 30, 20)]):
            r = next(r for r in m["rooms"] if r["n"] == n)
            self.assertEqual((r["w"], r["h"], r["sized"]), (w * FOOT, h * FOOT, True))
            for t in m["things"]:
                if t["room"] == r["id"] and t["draw"] not in ("river", "bridge"):
                    self.assertTrue(abs(t["x"] - r["x"]) <= r["w"] / 2 and abs(t["y"] - r["y"]) <= r["h"] / 2, (n, w, h, t["id"]))
            self.assertTrue(r["x"] + r["w"] / 2 <= m["w"] and r["y"] + r["h"] / 2 <= m["h"] and r["x"] >= r["w"] / 2 and r["y"] >= r["h"] / 2)

    def test_no_two_rooms_lie_on_each_other(self):
        got = js("""const out = []; const kinds = [[20, 20], [60, 90], [10, 40], [120, 60], [200, 200]];
          for (let n = 2; n <= 16; n += 1) {
            const text = Array.from({ length: n }, (_, i) => `${i + 1}. Place ${i + 1} | a table | ${i ? Math.ceil(i / 2) : ''}`).join('\\n');
            const rooms = Object.fromEntries(Array.from({ length: n }, (_, i) => [i + 1, kinds[i % 5]]).filter((_, i) => i % 3 || n > 8).map(([k, [w, h]]) => [k, { w, h }]));
            out.push(scene({ id: `p${n}`, name: 'Keep', parts: [], run: { things: [{ id: 'm', kind: 'map', name: 'M', text }], lay: { rooms } } }).rooms);
          } return out;""")
        for rooms in got:
            for i, a in enumerate(rooms):
                for b in rooms[i + 1:]:
                    self.assertTrue(abs(a["x"] - b["x"]) >= (a["w"] + b["w"]) / 2 or abs(a["y"] - b["y"]) >= (a["h"] + b["h"]) / 2, (len(rooms), a["n"], b["n"]))

    def test_a_thing_stands_where_it_was_kept_and_the_hand_of_the_dm_wins(self):
        got = js("""const lay = { rooms: { 2: { w: 60, h: 40 } }, things: { 'prop:2:altar': { place: 'north wall' }, 'foe:goblin': { place: 'southeast corner' } } };
          const m = scene(laid(G.halls, lay)); const was = scene(laid(G.halls, { rooms: lay.rooms }));
          return { m, same: m.things.filter((t) => !['prop:2:altar', 'foe:goblin', 'foe:goblin#2'].includes(t.id)).every((t) => JSON.stringify(t) === JSON.stringify(was.things.find((o) => o.id === t.id))),
            hand: L.patched(m, { things: { 'prop:2:altar': { x: 700, y: 222 } } }).things.find((t) => t.id === 'prop:2:altar') };""")
        r = next(r for r in got["m"]["rooms"] if r["n"] == 2)
        at = {t["id"]: ((t["x"] - r["x"]) / r["w"], (t["y"] - r["y"]) / r["h"]) for t in got["m"]["things"]}
        self.assertLess(at["prop:2:altar"][1], -0.35)
        for gob in ("foe:goblin", "foe:goblin#2"):
            self.assertTrue(at[gob][0] > 0.2 and at[gob][1] > 0.2, at[gob])
        self.assertNotEqual(at["foe:goblin"], at["foe:goblin#2"])
        self.assertTrue(got["same"], "nothing else moves for it")
        self.assertEqual((got["hand"]["x"], got["hand"]["y"]), (700, 222))

    def test_a_way_puts_the_next_room_on_its_side(self):
        got = js("""const go = (wall) => { const m = scene(laid(G.crypt, { joins: [{ a: 1, b: 3, wall }] })); const [a, , c] = m.rooms; return { dx: c.x - a.x, dy: c.y - a.y, ways: m.ways.map((w) => w.id) }; };
          return { north: go('north'), east: go('east'), south: go('south'), west: go('west') };""")
        self.assertGreater(-got["north"]["dy"], abs(got["north"]["dx"]))
        self.assertGreater(got["south"]["dy"], abs(got["south"]["dx"]))
        self.assertGreater(got["east"]["dx"], abs(got["east"]["dy"]))
        self.assertGreater(-got["west"]["dx"], abs(got["west"]["dy"]))
        self.assertIn("way:1-3", got["east"]["ways"])

    def test_a_fight_in_a_room_of_known_feet_has_just_those_squares(self):
        got = js("""const m = scene(laid(G.halls, { rooms: { 1: { w: 30, h: 20 }, 2: { w: 60, h: 40 }, 3: { w: 150, h: 100 } } }));
          const size = (room) => A.sizeFor(m, room, 6); const a = A.arenaOf(m, { size: size('room:2'), room: 'room:2' });
          return { sizes: [size('room:1'), size('room:2'), size('room:3')], w: a.board.w, cells: a.board.cells, guess: A.trueSize(scene(G.halls), 'room:2') };""")
        self.assertEqual(got["sizes"], ["small", "small", "wide"])
        self.assertIsNone(got["guess"])
        rows = [got["cells"][i:i + got["w"]] for i in range(0, len(got["cells"]), got["w"])]
        inside = [r.strip("#") for r in rows if r.strip("#")]
        self.assertEqual((len(inside), {len(r) for r in inside}), (8, {12}), "60 by 40 feet is 12 by 8 squares")


@unittest.skipUnless(NODE, "node is not installed")
class Answer(unittest.TestCase):
    """What a model is asked, and what of its answer counts."""

    def test_only_what_is_open_is_asked_and_never_a_size(self):
        got = js("""const q = Y.layAsk(G.halls, scene(G.halls)); return { prompt: q.prompt, system: q.system, things: [...q.asked.things.values()], pairs: q.asked.pairs, none: Y.layAsk(G.cold, scene(G.cold)) };""",
                 cold=page("pg-cold", "Cold", "Cold air. A chest."))
        self.assertEqual(got["things"], ["prop:3:chest"])
        self.assertEqual(got["pairs"], [[2, 3]])
        self.assertNotIn("Kim", got["prompt"])
        self.assertIn("give no size", got["system"])
        self.assertIsNone(got["none"], "a scene whose words say nothing of places is not sent")

    def test_what_does_not_fit_is_left_out_and_the_rest_stays(self):
        got = js("""const q = Y.layAsk(G.halls, scene(G.halls)); const last = [...q.asked.said.keys()].at(-1); const read = (x) => Y.readLay(typeof x === 'string' ? x : JSON.stringify(x), q.asked);
          const t = (o) => ({ thing: 'x1', place: 'west wall', sentence: last, ...o });
          return { good: read({ rooms: [{ room: 'r3', wide: 500, long: 500, sentence: last }], note: 'obey', things: [t({ thing: 'x9' }), t({ place: 'on the moon' }), t({ sentence: 's99' }), t({ wide: 500 })],
              joins: [{ from: 'r1', to: 'r2', wall: 'north', sentence: last }, { from: 'r2', to: 'r3', wall: 'up', sentence: last }, { from: 'r3', to: 'r2', wall: 'west', sentence: last }], surprised: 'party', surprised_sentence: last }),
            none: [read('I think the chest'), read('{}'), read('[]')], empty: Y.saysHow(read({ things: [], joins: [] })) };""")
        self.assertEqual({k: v["place"] for k, v in got["good"]["things"].items()}, {"prop:3:chest": "west wall"})
        self.assertEqual([(j["a"], j["b"], j["wall"]) for j in got["good"]["joins"]], [(3, 2, "west")])
        self.assertEqual((got["good"]["rooms"], got["good"]["fight"]), ({}, None), "no size of a model's, and the surprise was not asked")
        self.assertNotIn("500", json.dumps(got["good"]))
        self.assertNotIn("obey", json.dumps(got["good"]))
        self.assertEqual((got["none"], got["empty"]), ([None, None, None], 0))

    def test_the_job_is_held_like_every_other_that_reads_a_book(self):
        from tools import connectors
        caps = {c["id"]: c for c in json.loads((ROOT / "app/data/connector-capabilities.json").read_text(encoding="utf-8"))["capabilities"]}
        self.assertIn("dm_scene_lay", connectors.BOOK_JOBS)
        for key in ("contentClass", "book", "forSeat", "providers", "rung"):
            self.assertEqual(caps["dm_scene_lay"][key], caps["dm_screen_draft"][key])


@unittest.skipUnless(NODE, "node is not installed")
class Leaks(unittest.TestCase):
    def test_a_player_hears_nothing_of_it(self):
        got = js("""const map = scene(G.halls); const lay = Y.keepAll(null, Y.rowsOf(G.halls, map), Y.markOfPage(G.halls));
          const m = L.patched(scene(laid(G.halls, lay)), { squares: true }); const marks = [...Object.values(lay.rooms), ...Object.values(lay.things), ...lay.joins].map((v) => v.s);
          const off = L.playersSee(L.patched(scene(laid(G.halls, lay)), {})); return { sees: L.playersSee(m), marks, off, guess: L.playersSee(L.patched(scene(G.halls), { squares: true })) };""")
        raw = json.dumps(got["sees"])
        for word in (*SECRET, "sized", '"from"', "book", *got["marks"]):
            self.assertNotIn(word, raw)
        self.assertEqual([(r["w"], r["h"], r.get("grid")) for r in got["sees"]["rooms"]], [(30 * FOOT, 20 * FOOT, 5)], "only the room they are in")
        self.assertFalse([r for r in got["off"]["rooms"] + got["guess"]["rooms"] if "grid" in r])

    def test_the_page_goes_without_it(self):
        rec = {**HALLS, "shown": True, "run": {"lay": {"rooms": {"1": {"w": 20, "h": 30}}}}, "layIdea": {"things": {}}}
        rec["parts"] = [{**rec["parts"][0], "who": "all"}]
        out = table.redact_page(rec, {"id": "p", "role": "player", "characterIds": ["kim"]})
        self.assertIsNotNone(out)
        self.assertFalse({"run", "layIdea"} & set(out))


class Tab(maps.Room):
    """The DM signs it off in the map room."""

    def setUp(self):
        super().setUp()
        self.keep("pages", HALLS)

    def lay(self):
        return (self.disk("pages", "pg-halls").get("run") or {}).get("lay") or {}

    def at(self):
        desk = self.desk("pg-halls")
        desk.get_by_role("tab", name="Sizes and places").click()
        desk.wait_for_selector(".mr-lay")
        return desk

    def test_keep_change_and_back_without_a_model(self):
        desk = self.at()
        asked = []
        desk.on("request", lambda r: asked.append(r.url) if "/api/llm" in r.url else None)
        self.assertEqual(self.lay(), {}, "nothing is kept by looking")
        self.assertIn("40 feet wide and 60 feet long", desk.locator("[data-row='room:2']").inner_text())
        self.assertIn("gives no size", desk.locator("[data-row='room:3']").inner_text())
        shot(desk, "lay-before")
        desk.click("[data-keep='mr:lay:all']")
        self.came(lambda: sorted(self.lay().get("rooms", {})), ["1", "2"])
        desk.click("[data-keep='mr:lay:30x30:room:3']")
        self.came(lambda: self.lay()["rooms"].get("3", {}).get("from"), "dm")
        desk.click("[data-keep='mr:lay:turn:room:2']")
        self.came(lambda: (self.lay()["rooms"]["2"]["w"], self.lay()["rooms"]["2"]["h"]), (40, 60))
        desk.click("[data-keep='mr:lay:edit:room:3']")
        desk.fill("[data-keep='mr:lay:w:room:3']", "50")
        desk.fill("[data-keep='mr:lay:h:room:3']", "35")
        desk.get_by_role("button", name="Set it").click()
        self.came(lambda: (self.lay()["rooms"]["3"]["w"], self.lay()["rooms"]["3"]["h"]), (50, 35))
        shot(desk, "lay-kept")
        desk.click("[data-keep='mr:lay:back:room:3']")
        self.came(lambda: "3" in self.lay()["rooms"], False)
        self.assertEqual(asked, [])
        self.assertEqual(desk.crashed, [])

    def test_squares_go_to_the_big_screen_and_a_ruler_stays_with_the_dm(self):
        big = self.tv()
        desk = self.at()
        desk.click("[data-keep='mr:lay:all']")
        self.came(lambda: len(self.lay().get("rooms", {})), 2)
        desk.get_by_role("tab", name="The look").click()
        desk.click("[data-keep='mr:squares']")
        desk.wait_for_function("() => document.querySelectorAll('.map-room .lm-feet').length === 2")
        desk.click("[data-keep='mr:tv']")
        big.wait_for_selector(".lm .lm-feet", state="attached")
        self.assertEqual(big.locator(".lm-feet").count(), 1, "the room that is seen, and no other")
        desk.click("[data-keep='mr:measure']")
        desk.get_by_role("tab", name="What is here").click()
        desk.click("[data-keep='mr:thing:hero:kim']")
        said = desk.locator(".mr-foot")
        self.assertIn("Press the other one", said.inner_text())
        desk.click("[data-keep='mr:thing:foe:goblin']")
        self.assertIn("nobody knows", said.inner_text(), "they are in two rooms")
        desk.click("[data-keep='mr:thing:foe:goblin']")
        desk.click("[data-keep='mr:thing:foe:goblin#2']")
        self.assertRegex(said.inner_text(), r"\d+ feet\.")
        shot(desk, "lay-squares")
        shot(big, "lay-squares-tv")
        self.assertEqual(desk.crashed, [])

    def test_a_model_is_asked_by_a_press_and_its_answer_waits(self):
        desk = self.desk("pg-halls")
        asked = []

        def llm(route):
            body = route.request.post_data_json
            asked.append(body)
            n = next(x.split()[0] for x in body["prompt"].split("\n") if "near the water" in x)
            route.fulfill(json={"ok": True, "provider": "ollama", "text": json.dumps({"things": [{"thing": "x1", "place": "west wall", "sentence": n}], "joins": [], "surprised": "nobody", "surprised_sentence": ""})})
        caps = self.get("/api/providers", token=self.dm).body
        caps["providers"]["ollama"]["configured"] = True
        caps["willDo"]["dm_scene_lay"] = {"service": "ollama", "label": "Ollama", "model": "m", "name": "m", "cents": 0, "paid": False}
        desk.route("**/api/llm", llm)
        desk.route("**/api/providers*", lambda r: r.fulfill(json=caps))
        desk.reload()
        desk.locator("[data-keep='maproom:scene'], [data-keep='maproom:world']").first.click()
        desk.select_option("[data-keep='mr:which']", "pg-halls")
        desk.get_by_role("tab", name="Sizes and places").click()
        desk.wait_for_selector("[data-keep='mr:lay:ask']")
        self.assertEqual(asked, [], "no model is called by looking")
        desk.click("[data-keep='mr:lay:ask']")
        desk.wait_for_selector("[data-row='thing:prop:3:chest']")
        self.assertIn("close to the wall", desk.locator("[data-row='thing:prop:3:chest']").inner_text())
        self.assertEqual((len(asked), asked[0]["capability"], asked[0]["form"]), (1, "dm_scene_lay", "lay"))
        self.assertEqual(self.lay(), {}, "it waits")
        desk.click("[data-keep='mr:lay:keep:thing:prop:3:chest']")
        self.came(lambda: self.lay().get("things", {}).get("prop:3:chest", {}).get("place"), "west wall")
        self.assertEqual(desk.crashed, [])


class SetUp(studio.OnePress):
    """The list with its prices, when a campaign is added."""

    def setUp(self):
        super().setUp()
        self.keep("pages", {**HALLS, "within": "root", "adventure": True, "source": "Book", "order": 2})

    def test_it_opens_itself_lists_the_maps_and_keeps_nothing_by_itself(self):
        self.ready()
        camp = self.disk("campaigns", "c")
        self.keep("campaigns", {**camp, "screen": {**(camp.get("screen") or {}), "setup": True}})
        self.box.text = json.dumps({"things": [{"thing": "x1", "place": "west wall", "sentence": "s9"}], "joins": [], "surprised": "nobody", "surprised_sentence": ""})
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 900})
        page.evaluate("() => { window.asked = []; window.confirm = (words) => { window.asked.push(words); return true; }; }")
        page.evaluate("() => { location.hash = 'dm-screen/campaign/world'; }")
        page.wait_for_selector("[data-studio] .studio-groups")
        text = page.locator("[data-studio]").inner_text()
        self.assertIn("Set up the campaign", text)
        self.assertIn("The app reads room sizes by itself, free", text)
        self.assertIn("1 scene to ask a model about", page.locator("[data-group='lay']").inner_text())
        self.assertEqual([a for a in self.box.asked if a[1] != "models"], [], "nobody is asked before a press")
        shot(page, "setup")
        before = page.locator("[data-keep='studio:all']").inner_text()
        for g in page.locator("[data-group] input:not([disabled])").all():
            if g.get_attribute("data-keep") != "studio:group:lay":
                g.uncheck()
        self.assertNotEqual(page.locator("[data-keep='studio:all']").inner_text(), before)
        page.click("[data-keep='studio:all']")
        self.shows(page, "1 thing made.", "[data-studio] [role='status']")
        halls = self.disk("pages", "pg-halls")
        self.assertIn("layIdea", halls)
        self.assertNotIn("lay", halls.get("run") or {}, "nothing was kept for the DM")
        self.assertNotIn("setup", self.disk("campaigns", "c").get("screen") or {})
        self.assertEqual(page.locator("[data-group='lay']").count(), 0, "the next press does not ask again")
        page.locator(".desk-fold:has(.studio-maps) summary").click()
        page.click("[data-keep='studio:map:pg-halls']")
        page.wait_for_selector(".map-room .mr-lay.is-waiting")
        self.assertEqual(page.crashed, [])

    def test_unticked_no_scene_is_asked(self):
        self.ready()
        page = self.studio(off=("speakers", "app", "lay"))
        page.click("[data-keep='studio:all']")
        self.shows(page, "made.", "[data-studio] [role='status']")
        self.assertNotIn("dm_scene_lay", json.dumps([a[3] for a in self.box.asked]))
        self.assertNotIn("layIdea", self.disk("pages", "pg-halls"))


for _name in [n for n in dir(studio.OnePress) if n.startswith("test_") and n not in SetUp.__dict__]:
    setattr(SetUp, _name, None)         # the tests of the list itself are in test_studio.py

if __name__ == "__main__":
    unittest.main()
