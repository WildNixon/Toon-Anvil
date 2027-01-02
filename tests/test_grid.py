"""The arena: a fight on the squares of the living map. Its rules, the board out of a scene at every size, what a player is sent, and the three screens.

    python3 -m unittest tests.test_grid -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_fight_menu as menu
import tests.test_fight_room as room
import tests.test_living_map as maps
import tests.test_stage as stage
from tests._harness import table
from tests.test_fight_menu import setUpModule, tearDownModule  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
SHOTS = os.environ.get("STAGE_SHOTS")
SIZES = {"small": (20, 20), "standard": (30, 30), "large": (40, 40), "wide": (40, 30)}


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(900)
        page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))


def js(body, **given):
    """Run `body` with core/grid.js as `m`, core/arena-map.js as `A`, and board(rows, heights) that reads a board from its lines."""
    # The scene maps take seconds to load in node: only what is about them asks for them.
    more = "import * as A from './app/core/arena-map.js'; import * as L from './app/core/living-map.js';" if "A." in body else ""
    code = ("import * as m from './app/core/grid.js'; import * as V from './app/core/arena-view.js';" + more +
            "import { readFileSync } from 'node:fs'; const G = JSON.parse(readFileSync(0, 'utf8'));"
            "const board = (rows, high = null, more = {}) => ({ w: rows[0].length, h: rows.length, cells: rows.join(''), high: high ? high.join('') : 'g'.repeat(rows.join('').length), ...more });"
            "const flat = (n = 20, more = {}) => board(Array(n).fill('.'.repeat(n)), null, more);"
            "const ally = (id, x, y, more = {}) => ({ id, name: id, side: 'ally', kind: 'pc', hp: 9, sq: [x, y], on: [], ...more }); const foe = (id, x, y, more = {}) => ({ ...ally(id, x, y, more), side: 'enemy', kind: 'monster' });"
            "const scene = (page, more = {}) => L.sceneMap({ page, heroes: [{ id: 'kim', name: 'Kim', cls: 'fighter' }], ...more });"
            "const out = (() => {" + body + "})(); process.stdout.write(JSON.stringify(out ?? null));")
    got = subprocess.run([NODE, "--input-type=module", "-e", code], cwd=ROOT, input=json.dumps({"bridge": maps.BRIDGE, "crypt": maps.CRYPT, **given}), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if got.returncode:
        raise AssertionError(got.stderr[-1500:])
    return json.loads(got.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class Rules(unittest.TestCase):
    def test_feet_go_by_the_book(self):
        got = js("const b = flat(); const a = ally('a', 2, 2); return [[3, 2], [3, 3], [8, 5], [2, 12]].map(([x, y]) => m.feet(b, a, foe('f', x, y)));")
        self.assertEqual(got, [5, 5, 30, 50], "a diagonal is 5 feet like any other square")
        self.assertEqual(js("const b = flat(); return [m.feet(b, foe('f', 4, 4, { size: 'Huge' }), ally('a', 8, 5)), m.wideOf({ size: 'Large' }), m.wideOf({ size: 'Small' }), m.wideOf({ size: 'Gargantuan' })];"), [10, 2, 1, 4])
        self.assertEqual(js("const b = flat(); return [m.feet(b, ally('a', 2, 2), foe('f', 3, 2, { up: 30 })), m.feet(b, ally('a', 2, 2), foe('f', 3, 2, { up: 5 }))];"), [30, 5], "height counts")

    def test_a_wall_is_walked_round_and_rough_ground_costs_two(self):
        wall = "['.....', '..#..', '..#..', '..#..', '.....']"
        got = js(f"const b = board({wall}); const far = m.reach(b, [ally('a', 1, 2)], 'a'); return [far.get('3,2').cost, m.wayTo(far, [3, 2]).length, far.has('2,2')];")
        self.assertEqual(got, [30, 6, False], "nobody cuts the corner of a wall")
        cost = lambda row, more="{}": js(f"return m.reach(board(['{row}', '#####', '#####', '#####', '#####']), [ally('a', 0, 0)], 'a', {more}).get('4,0')?.cost ?? null;")  # noqa: E731
        self.assertEqual([cost("....."), cost(".,,,."), cost(".~~~."), cost(".~~~.", "{ swim: true }"), cost(".~~~.", "{ fly: true }"), cost(".T...")], [20, 35, 35, 20, 20, None])
        self.assertEqual(cost(".....", "{ rough: true }"), 40)

    def test_heights_are_climbed_and_stairs_are_walked(self):
        up = lambda row, high, more="{}": js(f"return m.reach(board(['{row}', '#####', '#####', '#####', '#####'], ['{high}', 'ggggg', 'ggggg', 'ggggg', 'ggggg']), [ally('a', 0, 0)], 'a', {more}).get('4,0').cost;")  # noqa: E731
        self.assertEqual([up(".....", "ggiii"), up(".....", "ggiii", "{ climb: true }"), up("..^..", "ggiii"), up(".....", "ggfff")], [40, 30, 20, 20], "10 feet up, with a climb speed, by stairs, and a hop down")

    def test_people_in_the_way(self):
        rows = "['.....', '#####', '#####', '#####', '#####']"
        past = lambda who: js(f"const far = m.reach(board({rows}), [ally('a', 0, 0), {who}], 'a'); return [far.has('4,0'), far.get('2,0')?.free ?? null];")  # noqa: E731
        self.assertEqual([past("ally('b', 2, 0)"), past("foe('f', 2, 0)"), past("foe('f', 2, 0, { hp: 0 })"), past("foe('f', 2, 0, { size: 'Tiny' })")], [[True, False], [False, None], [True, True], [True, False]])

    def test_cover_from_what_stands_there_and_from_heights(self):
        line = lambda row, high="ggggg", more="[]": js(f"const b = board(['{row}', '.....', '.....', '.....', '.....'].map((r) => r), ['{high}', 'ggggg', 'ggggg', 'ggggg', 'ggggg']); const a = ally('a', 0, 0), f = foe('f', 4, 0);"  # noqa: E731
                                                       f"return m.cover(b, [a, f, ...{more}], a, f);")
        self.assertEqual([line("....."), line("..o.."), line("..T.."), line("..#..")], [0, 2, 5, 99])
        self.assertEqual(line(".....", more="[foe('g', 2, 0)]"), 2, "somebody in the way is half cover")
        self.assertEqual(line(".....", "ggmgg"), 99, "behind a hill of 30 feet nobody can be aimed at")
        self.assertEqual(line("...o.", "qgggg"), 0, "from 50 feet up a table hides nobody")
        self.assertTrue(js("const b = board(['.....', '..o..', '.....', '..T..', '.....']); const c = (x, y, u, v) => m.cover(b, [], ally('a', x, y), foe('f', u, v)); return [[0, 1, 4, 1], [0, 3, 4, 3], [0, 0, 4, 4]].every(([x, y, u, v]) => c(x, y, u, v) === c(u, v, x, y));"))

    def test_an_attack_from_where_they_stand(self):
        got = js("const b = flat(); const rows = [ally('a', 2, 2), foe('f', 7, 2)]; const say = (x) => [x.way, x.walked, x.short, x.cover, x.near, x.far];"
                 "return [m.aimAt(b, rows, 'a', 'f', { reach: 5 }, 30), m.aimAt(b, rows, 'a', 'f', { reach: 5 }, 10), m.aimAt(b, rows, 'a', 'f', { range: 20, long: 60, ranged: true }, 0), m.aimAt(b, rows, 'a', 'f', { range: 60, ranged: true }, 30)].map(say);")
        self.assertEqual(got, [["melee", 20, 0, 0, True, False], ["melee", 20, 10, 0, True, False], ["shot", 0, 0, 0, False, True], ["shot", 0, 0, 0, False, False]])
        got = js("const b = board(['.#...', '.#...', '.#...', '.#...', '.#...']); const x = m.aimAt(b, [ally('a', 0, 0), foe('f', 4, 0)], 'a', 'f', { reach: 5 }, 30); return [x.blocked, x.walked, x.rows.length];")
        self.assertEqual(got, [True, 0, 2], "no way there: said, and nobody is moved")

    def test_who_is_close_who_flanks_and_who_strikes_in_passing(self):
        self.assertEqual(js("const b = flat(); return m.engage(b, [ally('a', 2, 2), foe('f', 3, 3), foe('g', 9, 9)]).map((c) => c.on);"), [["f"], ["a"], []])
        self.assertEqual(js("const b = flat(); const f = foe('f', 5, 5); const t = (x, y) => m.flanks(b, [ally('a', 4, 5), ally('b', x, y), f], ally('a', 4, 5), f); return [t(6, 5), t(5, 4), t(7, 5)];"), [True, False, False])
        got = js("const b = flat(); const rows = m.engage(b, [ally('a', 2, 2), foe('f', 3, 2), foe('g', 9, 9)]); const go = (sq) => m.strikesAt(b, rows, m.walk(b, rows, 'a', sq).rows, 'a'); return [go([2, 8]), go([2, 1]), go([2, 3])];")
        self.assertEqual(got, [["f"], [], []])

    def test_blasts_cover_squares_and_stop_at_walls(self):
        got = js("const b = flat(); const me = ally('a', 2, 10); const n = (area, spot) => m.blastSquares(b, me, area, spot); return [n({ shape: 'cube', ft: 15, range: 60 }, [10, 10]).length, n({ shape: 'line', ft: 30 }, [12, 10]).length, n({ shape: 'sphere', ft: 20, range: 150 }, [10, 10]).length, n({ shape: 'cone', ft: 15 }, [12, 10]).some(([x, y]) => x <= 2)];")
        self.assertEqual(got[:2] + got[3:], [9, 6, False])
        self.assertTrue(44 <= got[2] <= 52, got[2])
        got = js("const b = board(['.........', '....#....', '....#....', '....#....', '.........'].map((r) => r)); const me = ally('a', 0, 0); return m.inBlast(b, [me, foe('near', 2, 2), foe('hid', 5, 2)], me, { shape: 'sphere', ft: 15, range: 60 }, [3, 2]).foes;")
        self.assertEqual(got, ["near"])
        got = js("const b = flat(); const me = ally('a', 1, 1); return m.bestSpot(b, [me, ally('b', 10, 10), foe('x', 11, 10), foe('y', 3, 15), foe('z', 5, 15)], me, { shape: 'sphere', ft: 10, range: 150 });")
        self.assertEqual((sorted(got["foes"]), got["friends"]), (["y", "z"], []), "a clean place goes before a friend in it")

    def test_what_fills_the_air(self):
        got = js("const at = { way: 'shot', above: 0, sq: [0, 0] }; const t = (more, o) => m.tilt(flat(20, more), [ally('a', 0, 0), foe('f', 15, 0)], ally('a', 0, 0), foe('f', 15, 0), { ...at, ...(o?.at || {}) }, o || {});"
                 "return [t({}), t({ air: ['wind'] }), t({ air: ['wind'] }, { weapon: false }), t({ air: ['dark'] }), t({ air: ['dark'] }, { eyes: 120 }), t({ air: ['dark'] }, { eyes: 120, theirs: 0 }), t({ air: ['dark'], lamps: [[14, 0]] }), t({ hill: true }, { at: { above: 2 } }), t({}, { at: { above: 2 } })].map((x) => [x.up.length, x.down.length]);")
        self.assertEqual(got, [[0, 0], [0, 1], [0, 0], [0, 1], [0, 0], [0, 0], [0, 0], [1, 0], [0, 0]])
        self.assertEqual(js("return ['Darkvision 120 ft.; Passive Perception 9', 'You have Darkvision with a range of 60 feet.', 'Passive Perception 12', 'Blindsight 60 ft. (blind beyond this radius)'].map(m.eyesIn);"), [120, 60, 0, 60])

    def test_ground_that_bites_and_who_flies_over_it(self):
        got = js("const b = board(['.fil.', '.....', '.....', '.....', '.....']); const way = [[1, 0], [2, 0], [3, 0]]; return [m.bitesOn(b, ally('a', 0, 0), way).map((k) => k.id), m.bitesOn(b, ally('a', 0, 0, { up: 10 }), way).length];")
        self.assertEqual(got, [["fire", "ice", "lava"], 0])

    def test_three_quarters_cover_helps_a_dexterity_save(self):
        code = ("const f = await import('./app/core/fight.js'); const of = (ability) => { const c = f.newCall({ ability, dc: 15, targets: ['a', 'b', 'c'], cover: ['a', 'b'], deep: ['b'] });"
                "for (const id of ['a', 'b', 'c']) f.answerCall(c, id, { total: 10 }); return ['a', 'b', 'c'].map((id) => c.answers[id].total); }; console.log(JSON.stringify([of('dex'), of('con')]));")
        got = subprocess.run([NODE, "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(json.loads(got.stdout or "null"), [[12, 15, 10], [10, 10, 10]], got.stderr[-800:])

    def test_everybody_gets_a_square_of_their_own(self):
        got = js("const b = flat(); const many = Array.from({ length: 30 }, (_, i) => ({ ...foe(`f${i}`, 0, 0, i % 7 ? {} : { size: 'Huge' }), sq: undefined })); const rows = m.settle(b, many, Object.fromEntries(many.map((c) => [c.id, [10, 10]])));"
                 "const all = rows.flatMap((c) => m.spaceOf(c).map(String)); return [rows.every(m.isPlaced), new Set(all).size === all.length, rows.every((c) => c.sq[0] + m.wideOf(c) <= 20 && c.sq[1] + m.wideOf(c) <= 20)];")
        self.assertEqual(got, [True, True, True])

    def test_a_large_board_is_worked_out_in_a_blink(self):
        got = js("const b = flat(40); const t = performance.now(); for (let i = 0; i < 20; i += 1) m.reach(b, [ally('a', 20, 20), foe('f', 1, 1)], 'a'); return (performance.now() - t) / 20;")
        self.assertLess(got, 120)


@unittest.skipUnless(NODE, "node is not installed")
class Boards(unittest.TestCase):
    """The arena out of a scene, at each of the sizes."""

    PAGES = [("forest", "The moonlit river rushes under an old stone bridge in the forest. Two torches burn beside a broken cart."), ("crypt", "A crypt. Two pillars and a statue. A deep pit yawns. A fire burns."),
             ("tavern", "A tavern with four tables, a bar, a staircase and a warm fire."), ("mountain", "A mountain ledge with boulders in a storm."), ("volcano", "Rivers of lava run through the volcano."),
             ("ship", "On the deck of a ship at sea, barrels roll."), ("cave", "A dark cave with webs and stalagmites."), ("snow", "A frozen tundra under snow."), ("town", "A market square in the town.")]

    def test_every_size_is_a_board_that_can_be_walked(self):
        got = js("return G.pages.flatMap(([id, text]) => Object.entries(m.SIZES).map(([size, [w, h]]) => { const map = scene({ id: `p-${id}`, name: id, kind: 'lore', parts: [{ id: 'a', as: 'read', who: 'dm', text }] });"
                 "const one = A.arenaOf(map, { size }); const b = one.board; const rows = m.settle(b, [{ ...ally('a', 0, 0), sq: undefined }], { a: one.starts.party }); const open = [...b.cells].filter((c) => !m.KINDS[c].stop).length;"
                 "return { id, size, is: m.isBoard(b) && b.w === w && b.h === h, same: JSON.stringify(one) === JSON.stringify(A.arenaOf(map, { size })), open: open / (w * h), gone: m.reach(b, rows, 'a').size / open, kinds: [...new Set(b.cells)].join(''), heights: new Set(b.high).size, air: b.air, lay: [one.map.w, one.map.h] }; }));", pages=self.PAGES)
        self.assertEqual(len(got), len(self.PAGES) * 4)
        for x in got:
            with self.subTest(x["id"], size=x["size"]):
                w, h = SIZES[x["size"]]
                self.assertTrue(x["is"] and x["same"])
                self.assertEqual(x["lay"], [w * 40, h * 40])
                self.assertGreater(x["open"], 0.5, "the squares are for the fight, and not for the rock around it")
                self.assertGreater(x["gone"], 0.95, "and there is a way to them")
        of = lambda name, key: [x[key] for x in got if x["id"] == name]  # noqa: E731
        self.assertTrue(all("~" in k for k in of("forest", "kinds")), "the river is water")
        self.assertTrue(all("l" in k for k in of("volcano", "kinds")))
        self.assertTrue(all("i" in k for k in of("snow", "kinds")))
        self.assertTrue(all("#" in k for k in of("tavern", "kinds") + of("crypt", "kinds")))
        self.assertTrue(all(n > 2 for n in of("mountain", "heights")), "a mountain has heights")
        self.assertTrue(all("dark" in a for a in of("cave", "air")))

    def test_a_bridge_is_the_dry_way_over_the_river(self):
        got = js("const one = A.arenaOf(scene(G.bridge), { size: 'standard' }); const b = one.board; const at = one.map.things.find((t) => t.draw === 'bridge'); const row = Math.floor(at.y / 40); return [b.cells.slice(row * b.w, (row + 1) * b.w).includes('~'), b.cells.includes('~')];")
        self.assertEqual(got, [False, True])

    def test_one_room_or_all_of_them(self):
        got = js("const map = scene(G.crypt); const all = A.arenaOf(map, { size: 'large' }); const one = A.arenaOf(map, { size: 'small', room: map.rooms[0].id });"
                 "return { rooms: map.rooms.length, all: all.map.rooms.length, one: one.map.rooms.length, hid: [...(all.board.hid || '')].filter((c) => c === '1').length, seen: map.rooms.map((r) => r.seen), sizes: [A.sizeFor(map, null, 5), A.sizeFor(map, map.rooms[0].id, 5), A.sizeFor({ rooms: [1] }, null, 5), A.sizeFor({ rooms: [1] }, null, 20), A.sizeFor({ rooms: [1] }, null, 3, true)] };")
        self.assertEqual((got["all"], got["one"]), (got["rooms"], 1))
        self.assertEqual(got["sizes"], ["large", "small", "standard", "large", "large"])
        if not all(got["seen"]):
            self.assertGreater(got["hid"], 0)

    def test_a_room_that_is_shown_opens_and_what_the_dm_painted_stays(self):
        got = js("const map = scene(G.crypt); map.rooms.forEach((r, i) => { r.seen = i === 0; }); const all = A.arenaOf(map, { size: 'large' }); const n = (b) => [...(b.hid || '')].filter((c) => c === '1').length;"
                 "const r = all.map.rooms[0]; const sq = [Math.floor(r.x / 40), Math.floor(r.y / 40)]; const mine = A.painted(all.board, sq, { hide: true }); const next = A.showRoom(all.map, mine, map.rooms[1].id, true); return [n(all.board), n(mine), n(next.board), m.isHid(next.board, ...sq)];")
        self.assertEqual(got[1], got[0] + 1)
        self.assertLess(got[2], got[1])
        self.assertTrue(got[3])

    def test_what_is_hidden_on_the_map_is_told_to_the_dm_and_is_not_on_the_board(self):
        got = js("const one = A.arenaOf(scene(G.bridge), { size: 'standard' }); return [one.secrets.length, JSON.stringify(one.board)];")
        self.assertGreater(got[0], 0)
        for word in ("Trap", "trap", "chest"):
            self.assertNotIn(word, got[1])

    def test_the_brush(self):
        got = js("const b = flat(); const at = (x, i) => x.cells[i]; const a = A.painted(b, [5, 5], { kind: 'l', wide: 3 }); const c = A.painted(A.painted(b, [0, 0], { by: 1 }), [0, 0], { by: 1 }); return [[...a.cells].filter((x) => x === 'l').length, m.levelAt(c, 0, 0), m.levelAt(c, 1, 0), m.isBoard(a) && m.isBoard(c)];")
        self.assertEqual(got, [9, 2, 0, True])

    def test_the_picture_hides_what_the_players_have_not_seen(self):
        got = js("const b = flat(20, { hid: '1'.repeat(200) + '0'.repeat(200) }); const fight = { started: true, turn: 0, combatants: [ally('a', 3, 15, { characterId: 'kim' }), foe('f', 3, 3), foe('g', 4, 15)], arena: { on: true, board: b } }; const p = V.arenaPicture(V.asSeen(fight)); return [p.things.map((t) => t.label), p.grid.cells.slice(0, 200).trim(), p.hid ?? null];")
        self.assertEqual(got, [["a", "g"], "", None])


def arena_of(**more):
    n = 20 * 20
    return {"on": True, "gap": 30, "board": {"w": 20, "h": 20, "cells": "l" * 100 + "." * (n - 100), "high": "k" * 100 + "g" * (n - 100), "hid": "1" * 100 + "0" * (n - 100), "air": ["dark"], "lamps": [[3, 1], [3, 9]], "size": "small", "room": "VAULTROOM", "note": "WAXSEAL", **more},
            "map": {"kind": "scene", "title": "", "ground": "crypt", "light": "dark", "sky": "none", "box": [0, 0, 800, 800], "rooms": [], "ways": [], "decor": [], "things": [], "note": "WAXSEAL"}, "secret": "WAXSEAL"}


def gridded(**more):
    fight = stage.staged(**more)
    fight["arena"] = arena_of()
    fight["arenaDm"] = {**fight.get("arenaDm", {}), "map": {"note": "WAXSEAL"}, "secrets": [{"name": "WAXSEAL", "sq": [1, 1], "r": 1}]}
    for i, c in enumerate(fight["combatants"]):
        c["sq"] = [i * 2, 2 if c["id"] == "o1" else 10]
    return fight


class Table(room.Room):
    def got(self):
        res = self.request("GET", "/api/encounters/current", token=self.kim)
        self.assertEqual(res.status, 200, res.body)
        return res.body

    def grid(self, **more):
        res = self.request("PUT", "/api/encounters/current", gridded(**more), token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        return self.got()


class Sent(Table):
    """What a player is sent of it."""

    def test_the_part_nobody_has_seen_goes_out_empty(self):
        got = self.grid()
        b = got["arena"]["board"]
        self.assertEqual((b["cells"][:100], b["high"][:100]), (" " * 100, "g" * 100))
        self.assertEqual(b["cells"][100:], "." * 300)
        self.assertEqual(set(b), {"w", "h", "cells", "high", "air", "lamps"})
        self.assertEqual(b["lamps"], [[3, 9]])
        rows = {c["id"]: c for c in got["combatants"]}
        self.assertNotIn("sq", rows["o1"], "a foe in the dark room has no square")
        self.assertEqual(rows["g1"]["sq"][1], 10)
        self.assertNotIn("WAXSEAL", json.dumps(got))
        self.assertNotIn("VAULTROOM", json.dumps(got))

    def test_before_initiative_there_is_no_board(self):
        text = json.dumps(self.grid(started=False))
        for word in ('"sq"', "arena", "cells", "Ogre"):
            self.assertNotIn(word, text)

    def test_a_board_that_is_none_is_not_sent(self):
        for bad in ({"cells": "x" * 400}, {"cells": "."}, {"w": 4000}, {"w": True}, {"high": 7}):
            out = table._arena_sent(arena_of(**bad), table._board(arena_of(**bad)))
            self.assertEqual(out, {"on": True, "gap": 30}, bad)

    def test_a_step_is_a_square_and_the_players_own(self):
        self.grid()
        fid = self.got()["fightId"]
        say = lambda who, **p: self.request("POST", "/api/events", {"id": f"ev-{len(str(p))}-{who}-{p.get('to')}", "type": "stepped", "fightId": fid, "characterId": who, "payload": p}, token=self.kim).status  # noqa: E731
        self.assertEqual(say("kim", to=[3, 4], feet=20), 200)
        self.assertEqual([say("bo", to=[3, 4]), say("kim", to=[3]), say("kim", to=[3, 99]), say("kim", to="x")], [403] * 4)


class Phone(Table):
    def test_the_arena_on_a_small_phone(self):
        page = self.phone("now", size=(360, 640))
        self.grid()
        self.in_room(page)
        page.wait_for_selector(".scene.is-arena .lm-thing.is-hero", state="attached")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        names = page.locator(".lm-thing.is-foe").count()
        self.assertEqual(names, 4, "the ogre stands where nobody has been")
        self.assertEqual(page.locator(".arena-chip").count(), 7)
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        end = page.locator(".end-turn").bounding_box()
        self.assertLessEqual(end["y"] + end["height"], 640)
        shot(page, "phone-arena")
        # A tap on a foe aims at it and says how far it is.
        page.click("[data-keep='arena:g1']")
        self.until(page, "() => document.querySelector('.room-closer')?.innerText.includes('feet from you')")
        self.assertEqual(page.get_attribute("[data-keep='arena:g1']", "aria-pressed"), "true")
        shot(page, "phone-aim")
        # A tap on a square in their own turn says the feet, and the button tells the DM.
        box = page.locator(".arena-box .lm-stage").bounding_box()
        page.mouse.click(box["x"] + box["width"] * 0.62, box["y"] + box["height"] * 0.62)
        page.wait_for_selector(".arena-go")
        self.assertRegex(page.inner_text(".arena-go"), r"feet to walk")
        shot(page, "phone-walk")
        page.click("[data-keep='arena:go']")
        lines = lambda: [e["payload"] for e in self.request("GET", "/api/events?type=stepped&limit=5", token=self.dm).body]  # noqa: E731
        self.came(lambda: len(lines()), 1)
        self.assertEqual(len(lines()[0]["to"]), 2)
        page.click("[data-keep='arena:large']")
        page.wait_for_selector(".arena-sheet .lm-thing.is-hero", state="attached")
        shot(page, "phone-large")
        self.assertEqual(page.crashed, [])

    def test_a_wide_screen(self):
        page = self.phone("now", size=(1280, 800))
        self.grid()
        page.wait_for_selector(".arena-box .lm-thing.is-hero", state="attached")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        shot(page, "wide-arena")
        self.assertEqual(page.crashed, [])


class Desk(menu.Fight):
    """The DM's desk: initiative lays the scene out, people are moved on it, and the ground is changed."""

    def board(self):
        return self.disk("encounters", "current")["arena"]["board"]

    def laid(self, **more):
        page = self.fight(started=False, round=0, turn=0, fightId=None, **more)
        page.wait_for_selector(".arena-desk .lm-thing.is-hero", state="attached")
        # The screen has it before the file does, and the tests read the file.
        self.came(lambda: bool((self.disk("encounters", "current").get("arena") or {}).get("board")), True)
        return page

    def rows(self):
        return {c["id"]: c for c in self.disk("encounters", "current")["combatants"]}

    def begun(self, **more):
        page = self.laid(**more)
        page.evaluate("() => [...document.querySelectorAll('button')].find((b) => /^Roll initiative/.test(b.innerText)).click()")
        self.came(lambda: self.disk("encounters", "current")["started"], True)
        self.came(lambda: all(len(c.get("sq") or []) == 2 for c in self.rows().values()), True)
        # Kim is up, and has the floor.
        return page

    def up(self):
        fight = self.disk("encounters", "current")
        return fight["combatants"][fight["turn"]]

    def free(self, sq, off):
        """An open square so many away from this one, where nobody stands."""
        b, taken = self.board(), {tuple(c["sq"]) for c in self.rows().values()}
        for dx, dy in ((0, -off), (0, off), (-off, 0), (off, 0), (-off, -off), (-off, off), (off, off), (off, -off)):
            x, y = sq[0] + dx, sq[1] + dy
            if 0 <= x < b["w"] and 0 <= y < b["h"] and b["cells"][y * b["w"] + x] == "." and (x, y) not in taken:
                return [x, y]
        raise AssertionError("no free square")

    def spot(self, page, sq):
        """Where a square is on the glass, when all of the map is in view."""
        page.evaluate("() => document.querySelector('.grid-map').scrollIntoView({ block: 'center' })")
        page.evaluate("() => document.querySelector('.grid-map .lm-key').nextSibling.nextSibling.click()")
        page.wait_for_timeout(1500)
        return page.evaluate("""([x, y]) => { const s = document.querySelector('.grid-map .lm-under'); const m = s.getScreenCTM(); return [m.a * (x + 0.5) * 40 + m.e, m.d * (y + 0.5) * 40 + m.f]; }""", sq)

    def test_the_scene_is_the_arena(self):
        page = self.laid()
        self.assertEqual(page.get_attribute("[data-keep='stage:grid']", "aria-pressed"), "true")
        shot(page, "desk-before")
        for size, (w, h) in SIZES.items():
            page.select_option("[data-keep='grid:size']", size)
            self.came(lambda: (self.board()["w"], self.board()["h"], len(self.board()["cells"])), (w, h, w * h))  # noqa: B023
            self.assertTrue(all(c["sq"][0] < w and c["sq"][1] < h for c in self.rows().values()))
        page.evaluate("() => [...document.querySelectorAll('button')].find((b) => /^Roll initiative/.test(b.innerText)).click()")
        self.came(lambda: (self.disk("encounters", "current")["started"], self.board()["w"], self.board()["h"]), (True, 40, 30))
        page.wait_for_selector(".grid-map .lm-thing.is-now", state="attached")
        shot(page, "desk-fight")
        # Off and on again: then everybody has a place in the list as ever, or a square.
        page.evaluate("() => document.querySelector(\"[data-keep='stage:grid']\").click()")
        self.came(lambda: ("board" in self.disk("encounters", "current")["arena"], any("sq" in c for c in self.rows().values())), (False, False))
        self.assertEqual(page.locator(".arena-desk").count(), 0)
        page.evaluate("() => document.querySelector(\"[data-keep='stage:grid']\").click()")
        self.came(lambda: all("sq" in c for c in self.rows().values()) and "board" in self.disk("encounters", "current")["arena"], True)
        self.assertEqual(page.crashed, [])

    def test_whoever_is_up_walks_and_undo_puts_them_back(self):
        page = self.begun()
        me = self.up()
        x, y = self.spot(page, me["sq"])
        page.mouse.click(x, y)
        page.wait_for_selector(".grid-hand strong")
        self.assertIn(me["name"], page.inner_text(".grid-hand"))
        self.assertGreater(page.locator(".lm-mark.is-reach").count(), 0)
        shot(page, "desk-reach")
        x, y = self.spot(page, self.free(me["sq"], 3))
        page.mouse.click(x, y)
        self.came(lambda: self.rows()[me["id"]]["walked"] > 0, True)
        self.assertNotEqual(self.rows()[me["id"]]["sq"], me["sq"])
        page.evaluate("() => document.querySelector(\"[data-keep='stage:undo']\").click()")
        self.came(lambda: (self.rows()[me["id"]]["sq"], self.rows()[me["id"]]["walked"]), (me["sq"], 0))
        # Anybody else is put, and nobody's feet are counted.
        other = next(c for c in self.rows().values() if c["id"] != me["id"] and c["id"] != "f3")
        (x, y), (u, v) = self.spot(page, other["sq"]), self.spot(page, self.free(other["sq"], 5))
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move((x + u) / 2, (y + v) / 2, steps=4)
        page.mouse.move(u, v, steps=4)
        page.mouse.up()
        self.came(lambda: self.rows()[other["id"]]["sq"] != other["sq"], True)
        self.assertEqual(self.rows()[other["id"]].get("walked") or 0, 0)
        self.assertEqual(page.crashed, [])

    def test_the_brush_the_air_and_what_the_ground_does(self):
        page = self.begun()
        me = self.up()
        page.click("[data-keep='grid:ground']")
        page.select_option("[data-keep='grid:brush']", "ice")
        x, y = self.spot(page, [me["sq"][0], me["sq"][1] - 1])
        page.mouse.click(x, y)
        self.came(lambda: self.board()["cells"].count("i") >= 1, True)
        page.select_option("[data-keep='grid:brush']", "up")
        x, y = self.spot(page, [me["sq"][0] + 3, me["sq"][1]])
        was = self.board()["high"]
        page.mouse.click(x, y)
        self.came(lambda: self.board()["high"] != was, True)
        page.click("[data-keep='grid:air:wind']")
        self.came(lambda: "wind" in self.board()["air"], True)
        shot(page, "desk-ground")
        page.select_option("[data-keep='grid:brush']", "")
        x, y = self.spot(page, me["sq"])
        page.mouse.click(x, y)
        page.click("[data-keep='grid:go:up']")
        page.wait_for_selector(".ground-call")
        self.assertIn("slippery ice", page.inner_text(".ground-call"))
        shot(page, "desk-bites")
        page.evaluate("() => document.querySelector('.ground-call .act.small').click()")
        self.until(page, "() => !document.querySelector('.ground-call')")
        self.came(lambda: (self.disk("encounters", "current").get("call") or {}).get("ability") or page.locator(".call-form, .ask-save, [data-keep*='save']").count() > 0, True)
        self.assertEqual(page.crashed, [])

    def test_a_player_walks_and_the_desk_moves_them(self):
        page = self.begun()
        while self.up()["kind"] != "pc":
            was = self.up()["id"]
            page.evaluate("() => [...document.querySelectorAll('button')].find((b) => /^(Next turn|Next)/.test(b.innerText) && b.closest('.fight-head, .panel, [data-fight-bar]')).click()")
            self.came(lambda: self.up()["id"] != was, True)  # noqa: B023
        me = self.up()
        fight = self.disk("encounters", "current")
        to = self.free(me["sq"], 2)
        self.assertEqual(self.request("POST", "/api/events", {"id": "ev-step-1", "type": "stepped", "fightId": fight["fightId"], "characterId": me["characterId"], "payload": {"to": to, "feet": 10, "who": me["name"]}}, token=self.dm).status, 200)
        self.came(lambda: self.rows()[me["id"]]["sq"], to)
        self.assertGreater(self.rows()[me["id"]]["walked"], 0)
        self.assertEqual(page.crashed, [])

    def test_a_crowd_on_the_largest_board_is_drawn_in_time(self):
        page = self.laid()
        page.evaluate("async () => { const r = await import('/modes/dm/runner.js'); r.addMonsters({ id: 'goblin', name: 'Extra', hp: 7, ac: 15, size: 'Large' }, 12); }")
        page.select_option("[data-keep='grid:size']", "large")
        self.came(lambda: self.board()["w"], 40)
        page.evaluate("() => [...document.querySelectorAll('button')].find((b) => /^Roll initiative/.test(b.innerText)).click()")
        self.came(lambda: self.disk("encounters", "current")["started"], True)
        took = page.evaluate("""async () => { const b = () => document.querySelector("[data-keep='grid:foot']"); const all = [];
          for (let i = 0; i < 6; i++) { const t = performance.now(); b().click(); all.push(performance.now() - t); await new Promise((r) => setTimeout(r, 60)); } return all.sort((a, z) => a - z)[3]; }""")
        if SHOTS:
            print("redraw ms", took)
        self.assertLess(took, 700)
        self.assertEqual(page.crashed, [])

    def test_a_room_of_known_feet_is_the_board_and_says_who_does_not_fit(self):
        self.keep("pages", {"id": "cell", "name": "The Cell", "kind": "lore", "campaignId": "c", "shown": False, "adventure": True, "source": "Book", "order": 9, "within": "root",
                            "parts": [{"id": "a", "who": "dm", "text": "1. Cell. A bare stone cell.\n\n2. Yard. Crates stand here."}],
                            "run": {"lay": {"rooms": {"1": {"w": 15, "h": 15, "from": "book"}, "2": {"w": 60, "h": 40, "from": "dm"}}}}})
        page = self.laid(scene="cell")
        b = self.board()
        self.assertNotIn("room", b, "eight do not fit into nine squares, so the whole place is laid out")
        open_squares = lambda: sum(c != "#" for c in self.board()["cells"])  # noqa: E731
        page.select_option("[data-keep='grid:part']", "room:2")
        self.came(lambda: (self.board().get("room"), open_squares()), ("room:2", 96))
        self.assertEqual(page.locator("[data-no-room]").count(), 0)
        page.select_option("[data-keep='grid:part']", "room:1")
        self.came(lambda: (self.board().get("room"), open_squares()), ("room:1", 9))
        self.assertTrue(page.locator(".grid-map").is_visible())
        page.evaluate("async () => { const r = await import('/modes/dm/runner.js'); r.addMonsters({ id: 'goblin', name: 'Extra', hp: 7, ac: 15, size: 'Small' }, 6); }")
        page.select_option("[data-keep='grid:size']", "standard")
        page.wait_for_selector("[data-no-room]")
        self.assertIn("no free square for", page.inner_text("[data-no-room]"))
        shot(page, "desk-true-size")
        self.assertEqual(page.crashed, [])


class BigScreen(maps.Room):
    """The map the DM shows turns into the arena for as long as the fight is on."""

    def test_the_fight_lies_on_the_map_that_is_shown(self):
        big = self.tv()
        desk = self.desk()
        desk.click("[data-keep='mr:play']")
        big.wait_for_selector(".lm .lm-thing.is-hero", state="attached")
        self.assertEqual(big.locator(".lm-squares").count(), 0)
        desk.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); const { getState } = await import('/core/store.js'); const s = getState();
          r.addCharacter(s.characters.find((c) => c.id === 'kim'), s); r.addMonsters({ id: 'goblin', name: 'Goblin', hp: 7, ac: 15 }, 2); await r.startFight(); }""")
        big.wait_for_selector(".lm-squares", state="attached")
        big.wait_for_function("() => document.querySelectorAll('.lm-thing.is-foe').length === 2 && document.querySelectorAll('.lm-thing.is-hero').length === 1")
        shot(big, "tv-arena")
        text = json.dumps(self.request("GET", "/api/cast?tv=1", token=self.kim).body)
        for word in maps.SECRETS[1:]:
            self.assertNotIn(word, text)
        self.assertGreater(len(text), 1000)


if __name__ == "__main__":
    unittest.main()
