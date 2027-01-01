"""The living maps: one for every scene and for the world, played by the DM, shown on
phones and on a big screen, and never a hidden thing on either.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest

import tests.test_link as link
import tests.test_words as words
from tests._harness import ROOT, LiveServer
from tests.test_link import hero
from tests.test_private import Seated

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

BRIDGE = {"id": "pg-bridge", "name": "Ambush at Crow Bridge", "kind": "lore", "campaignId": "c", "shown": False, "updatedAt": "2026-12-01T10:00:00.000Z",
          "parts": [{"id": "a", "as": "read", "who": "dm", "text": "The moonlit river rushes under an old stone bridge. Two torches burn beside a broken cart."},
                    {"id": "b", "who": "dm", "text": "Three [goblins](monsters/goblin) hide behind the trees. A chest lies buried under the cart.\n\n"
                                                      "[Mira Vane](people/npc-mira) calls out: \"Help me, they took my brother!\"\n\n"
                                                      "If the characters open the chest, a burst of fire erupts.\n\n"
                                                      "Trap. A net hangs over the bridge. A DC 12 Wisdom (Perception) check spots it. DC 13 Dexterity saving throw or take 7 (2d6) piercing damage from darts."}]}
CRYPT = {"id": "pg-crypt", "name": "The Crypt of Oskar", "kind": "lore", "campaignId": "c", "parts": [{"id": "a", "as": "read", "who": "dm", "text": "Cold air."}],
         "run": {"things": [{"id": "m", "kind": "map", "name": "Crypt", "by": "dm",
                             "text": "1. Gate | two pillars and a statue | 2\n2. Hall of bones | three coffins, torches | 1, 3\n3. Traitor's vault | a secret door, a chest | 2"}]}}
MIRA = {"id": "npc-mira", "name": "Mira Vane", "campaignId": "c", "shown": True}
SECRETS = ("oblin", "Trap", "trap", "chest", "Chest", "Crow Bridge", "Ambush", "pg-bridge", "npc-mira")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Made(unittest.TestCase):
    """The map, its script and what leaves for the players. No browser is needed for that."""

    def js(self, body, **given):
        code = ("import * as L from './app/core/living-map.js'; import * as P from './app/core/map-play.js';"
                "import { readFileSync } from 'node:fs'; const G = JSON.parse(readFileSync(0, 'utf8'));"
                "const scene = (page, more = {}) => L.sceneMap({ page, people: [{ id: 'npc-mira', name: 'Mira Vane', shown: true }], heroes: [{ id: 'kim', name: 'Kim', cls: 'fighter' }, { id: 'ann', name: 'Ann', cls: 'wizard' }], ...more });"
                "const out = (() => {" + body + "})(); process.stdout.write(JSON.stringify(out));")
        got = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, input=json.dumps({"bridge": BRIDGE, "crypt": CRYPT, **given}),
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout)

    def test_everything_in_the_scene_has_its_place_and_the_same_one_each_time(self):
        got = self.js("return [scene(G.bridge), scene(G.bridge)];")
        self.assertEqual(got[0], got[1])
        kinds = [t["kind"] for t in got[0]["things"]]
        self.assertEqual([kinds.count(k) for k in ("hero", "foe", "person", "trap")], [2, 3, 1, 1])
        self.assertLessEqual({"river", "bridge", "torch", "cart"}, {t["draw"] for t in got[0]["things"]})
        self.assertEqual(got[0]["light"], "night")
        for t in got[0]["things"]:
            self.assertTrue(0 <= t["x"] <= got[0]["w"] and 0 <= t["y"] <= got[0]["h"], t)

    def test_players_get_nothing_that_is_hidden(self):
        got = self.js("return L.playersSee(scene(G.bridge));")
        raw = json.dumps(got)
        for word in SECRETS:
            self.assertNotIn(word, raw)
        self.assertEqual([t["kind"] for t in got["things"]].count("hero"), 2)

    def test_a_room_nobody_was_in_is_not_said_to_be_there(self):
        got = self.js("""const m = scene(G.crypt); const cues = P.cuesOf(m, G.crypt); let st = P.begin();
          const first = L.playersSee(P.asItStands(m, st));
          st = P.doCue(m, st, cues.find((c) => c.name.includes('Hall of bones')));
          return { rooms: m.rooms.length, first, then: L.playersSee(P.asItStands(m, st), st) };""")
        self.assertEqual(got["rooms"], 3)
        self.assertEqual([r["label"] for r in got["first"]["rooms"]], ["Gate"])
        self.assertEqual([r["label"] for r in got["then"]["rooms"]], ["Gate", "Hall of bones"])
        for word in ("raitor", "vault", "Hall"):
            self.assertNotIn(word, json.dumps(got["first"]))
        self.assertNotIn("raitor", json.dumps(got["then"]))
        # A secret door is no way out that anybody sees.
        self.assertFalse([w for w in got["then"]["ways"] if w.get("door")])

    def test_the_script_is_what_the_scene_says(self):
        cues = self.js("return P.cuesOf(scene(G.bridge), G.bridge);")
        names = {c["name"]: c for c in cues}
        self.assertEqual(cues[0]["name"], "They come in")
        self.assertIn("The moonlit river", names["Read aloud"]["acts"][0]["text"])
        for name in ("The foes show themselves", "The trap goes off", "They find the trap"):
            self.assertEqual(names[name]["on"], "press")
        self.assertIn("dart", [a.get("kind") for a in names["The trap goes off"]["acts"]])
        when = next(c for c in cues if c["name"].startswith("When ") and "chest" in c["name"])
        self.assertIn("burst", [a.get("kind") for a in when["acts"]])

    def test_foes_come_on_when_the_dm_says_so(self):
        got = self.js("""const m = scene(G.bridge); const cue = P.cuesOf(m, G.bridge).find((c) => c.id === 'cue:foes');
          const st = P.doCue(m, P.begin(), cue); const was = P.asItStands(m, P.begin()); const now = P.asItStands(m, st);
          const gap = (x) => { const mid = (k) => { const a = x.things.filter((t) => t.kind === k); return [a.reduce((n, t) => n + t.x, 0) / a.length, a.reduce((n, t) => n + t.y, 0) / a.length]; }; const [p, f] = [mid('hero'), mid('foe')]; return Math.hypot(p[0] - f[0], p[1] - f[1]); };
          return { was: gap(was), now: gap(now), seen: L.playersSee(now, st).things.filter((t) => t.kind === 'foe'), again: P.readState(JSON.parse(JSON.stringify(st))), st };""")
        self.assertEqual(len(got["seen"]), 3)
        self.assertLess(got["now"], got["was"])
        self.assertEqual([t["label"] for t in got["seen"]], ["", "", ""])      # what they are, nobody said
        self.assertEqual(got["again"], got["st"])

    def test_what_the_dm_changed_stays_changed_and_can_be_taken_back(self):
        got = self.js("""let p = L.changeThing({}, 'foe:goblin', { x: 200, y: 210, label: 'A shadow', seen: true });
          p = L.takeOff(p, 'foe:goblin#2'); p = L.addThing(p, { id: 'own-1', draw: 'statue', name: 'Statue', label: 'Statue', x: 700, y: 400, room: 'room:1' });
          const m = L.patched(scene(G.bridge), p); const back = L.patched(scene(G.bridge), L.bringBack(p));
          return { m, back: back.things.length, off: L.takenOff(p), one: L.playersSee(m) };""")
        by = {t["id"]: t for t in got["m"]["things"]}
        self.assertEqual((by["foe:goblin"]["x"], by["foe:goblin"]["y"]), (200, 210))
        self.assertNotIn("foe:goblin#2", by)
        self.assertEqual(got["off"], ["foe:goblin#2"])
        self.assertEqual(got["back"], len(by) + 1)
        self.assertLessEqual({"A shadow", "Statue"}, {t["label"] for t in got["one"]["things"]})

    def test_the_world_has_every_region_and_hides_what_was_not_found(self):
        camp = {"id": "c", "name": "The Isles", "currentRegionId": "r0", "regions": [{"id": f"r{i}", "name": f"Land {i}", "terrain": "forest", "shown": i < 3} for i in range(6)]}
        got = self.js("""const m = L.worldMap({ campaign: G.camp, pages: [{ id: 'p1', kind: 'place', regionId: 'r1', name: 'Old Port', shown: true }, { id: 'p2', kind: 'place', regionId: 'r1', name: 'Thieves Den', shown: false }], heroes: [{}] });
          const go = P.cuesOf(m).find((c) => c.name.includes('Land 4')); const st = P.doCue(m, P.begin(), go);
          return { m, one: L.playersSee(m), two: L.playersSee(P.asItStands(m, st), st) };""", camp=camp)
        self.assertEqual(len(got["m"]["lands"]), 6)
        self.assertEqual([x["label"] for x in got["one"]["lands"]], ["Land 0", "Land 1", "Land 2"])
        raw = json.dumps(got["one"])
        self.assertIn("Old Port", raw)
        for word in ("Thieves", "Land 3", "Land 4", "Land 5"):
            self.assertNotIn(word, raw)
        self.assertIn("Land 4", json.dumps(got["two"]))
        # What stands on a land stands on it for the players too, and all of it is in the picture.
        for see in (got["one"], got["two"]):
            x0, y0, x1, y1 = see["box"]
            for thing in see["things"]:
                self.assertTrue(any(abs(thing["x"] - a["x"]) < a["w"] * .6 and abs(thing["y"] - a["y"]) < a["h"] * .6 for a in see["lands"]), thing)
            for a in see["lands"]:
                self.assertTrue(x0 < a["x"] - a["w"] / 2 and a["x"] + a["w"] / 2 < x1 and y0 < a["y"] - a["h"] / 2 and a["y"] + a["h"] / 2 < y1, (a, see["box"]))
        lands = got["m"]["lands"]
        for i, a in enumerate(lands):
            for b in lands[i + 1:]:
                self.assertGreater(((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** .5, 200)

    def test_a_world_without_regions_and_a_scene_without_words_have_a_map(self):
        got = self.js("""return [L.worldMap({ campaign: { id: 'x', name: 'New' } }), L.worldMap({ campaign: { id: 'x', name: 'New' }, scenes: [G.bridge, G.crypt] }), L.sceneMap({ page: { id: 'e', name: '', parts: [] } })]
          .map((m) => [m.lands.length, m.rooms.length, P.cuesOf(m, { id: 'e', parts: [] }).length, Boolean(L.playersSee(m))]);""")
        self.assertEqual(got[0][:2], [0, 0])
        self.assertEqual(got[1][0], 2)
        self.assertEqual(got[2][1], 1)

    def test_what_only_the_dms_text_speaks_of_waits_until_it_is_shown(self):
        got = self.js("""const page = (read, own) => ({ id: 'z', name: 'Hall', parts: [read && { id: 'a', as: 'read', who: 'dm', text: read }, { id: 'b', who: 'dm', text: own }].filter(Boolean) });
          const drawn = (...x) => L.playersSee(scene(page(...x), { people: [], heroes: [] })).things.map((t) => t.draw);
          const rooms = { id: 'y', name: 'Crypt', parts: [{ id: 'a', as: 'read', who: 'dm', text: 'Cold air.' }], run: { things: [{ id: 'm', kind: 'map', name: 'M', by: 'dm', text: '1. Gate | A rug covers a pit. Two statues come alive. | 2\\n2. Hall | three coffins. A chest hides behind a pillar | 1' }] } };
          const m = scene(rooms, { people: [] }); const open = P.doCue(m, P.begin(), { id: 'x', acts: [{ do: 'show', who: 'room:2' }] });
          return { pit: drawn('', 'Trap. A covered pit opens under whoever steps on it. DC 13 Dexterity saving throw.'), lever: drawn('', 'Behind the tapestry a lever opens the vault. The throne is really a portal.'),
            six: drawn('A statue stands here.', 'At midnight six statues rise out of the floor.'), all: scene(page('A statue stands here.', 'At midnight six statues rise out of the floor.')).things.filter((t) => t.draw === 'statue').length,
            room: L.playersSee(m).things.map((t) => t.draw), then: L.playersSee(P.asItStands(m, open), open).things.map((t) => t.draw) };""")
        self.assertEqual([got["pit"], got["lever"], got["six"]], [[], [], ["statue"]])
        self.assertEqual(got["all"], 6)
        self.assertEqual(set(got["room"]), {"hero"})
        self.assertIn("coffin", got["then"])
        self.assertNotIn("chest", got["then"])

    def test_no_burst_and_no_look_says_where_somebody_hides(self):
        got = self.js("""const m = scene(G.bridge); const go = (acts, st = P.begin()) => P.doCue(m, st, { id: 'x', acts }); const see = (st) => L.playersSee(P.asItStands(m, st), st);
          const hid = go([{ do: 'fx', kind: 'burst', at: 'foes' }, { do: 'fx', kind: 'dart', at: m.things.find((t) => t.kind === 'trap').id }, { do: 'look', at: 'foes' }]);
          const both = go([{ do: 'show', who: 'foe:goblin' }, { do: 'look', at: 'foes' }, { do: 'fx', kind: 'burst', at: 'foes' }]); const after = go([{ do: 'hide', who: 'foes' }], both);
          const one = m.things.find((t) => t.id === 'foe:goblin');
          return { hid: see(hid), mid: [m.w / 2, m.h / 2], both: see(both), after: see(after), one: [one.x, one.y] };""")
        self.assertEqual([[f["x"], f["y"]] for f in got["hid"]["fx"]], [got["mid"]] * 2)
        self.assertIsNone(got["hid"]["look"])
        self.assertEqual([got["both"]["look"]["x"], got["both"]["look"]["y"]], got["one"])       # of the three, the one in sight
        self.assertEqual([got["both"]["fx"][0]["x"], got["both"]["fx"][0]["y"]], got["one"])
        self.assertIsNone(got["after"]["look"])

    def test_who_is_put_into_another_room_is_seen_or_not_with_that_room(self):
        got = self.js("""const m = scene(G.crypt); const [gate, hall] = m.rooms; const at = (r) => ({ x: r.x, y: r.y });
          const p = L.changeThing(L.changeThing({}, 'hero:kim', at(hall)), 'hero:ann', { x: gate.x + 10, y: gate.y });
          return L.playersSee(L.patched(m, p)).things.filter((t) => t.kind === 'hero').map((t) => t.hero);""")
        self.assertEqual(got, ["ann"])

    def test_the_picture_does_not_say_how_much_there_is_beside_it(self):
        got = self.js("""const m = scene(G.crypt); const far = { ...m, rooms: m.rooms.map((r) => ({ ...r, x: r.x + 900, y: r.y + 700 })), things: m.things.map((t) => ({ ...t, x: t.x + 900, y: t.y + 700 })), decor: m.decor.map((d) => ({ ...d, x: d.x + 900, y: d.y + 700 })) };
          const camp = (n) => ({ id: 'c', name: 'I', currentRegionId: 'r0', regions: Array.from({ length: n }, (_, i) => ({ id: `r${i}`, name: `L${i}`, shown: i < 1 })) });
          const land = (n, salt) => L.playersSee(L.worldMap({ campaign: camp(n), salt }), { salt }).lands[0];
          const quiet = { ...G.bridge, parts: [G.bridge.parts[0], { id: 'b', who: 'dm', text: 'The trees are quiet.' }] };
          const trees = (p) => L.playersSee(scene(p, { people: [] })).decor;
          return { same: JSON.stringify(L.playersSee(m)) === JSON.stringify(L.playersSee(far)), lands: [land(6, 'a'), land(6, 'b')], trees: [trees(quiet), trees(G.bridge)],
            ids: ['a', 'b'].map((salt) => L.playersSee(m, { salt }).rooms[0].id) };""")
        self.assertTrue(got["same"])
        self.assertNotEqual(got["lands"][0]["w"], got["lands"][1]["w"])
        self.assertNotEqual(*got["ids"])
        self.assertEqual(*got["trees"])

    def test_the_size_of_a_land_and_the_sea_do_not_count_the_hidden_ones(self):
        got = self.js("""const see = (n) => L.playersSee(L.worldMap({ campaign: { id: 'c', name: 'I', currentRegionId: 'r0', regions: Array.from({ length: n }, (_, i) => ({ id: `r${i}`, name: `L${i}`, shown: i < 2 })) },
            pages: Array.from({ length: n }, (_, i) => ({ id: `p${i}`, kind: 'place', regionId: 'r0', name: `P${i}`, shown: false })), salt: 's' }), { salt: 's' });
          return [2, 5, 9, 20].map(see).map((p) => [p.lands.map((l) => [l.w, l.h]), [p.box[2] - p.box[0], p.box[3] - p.box[1]]]);""")
        for other in got[1:]:
            self.assertEqual(other[0], got[0][0])
            self.assertLess(abs(other[1][0] - got[0][1][0]), 120)

    def test_foes_who_show_themselves_do_not_bring_the_room_they_hid_in(self):
        got = self.js("""const page = { ...G.crypt, parts: [...G.crypt.parts, { id: 'b', who: 'dm', text: 'Two [goblins](monsters/goblin) wait.' }] };
          const m = scene(page); const st = P.doCue(m, P.begin(), P.cuesOf(m, page).find((c) => c.id === 'cue:foes')); return L.playersSee(P.asItStands(m, st), st);""")
        self.assertEqual([r["label"] for r in got["rooms"]], ["Gate"])
        self.assertEqual([t["kind"] for t in got["things"]].count("foe"), 2)

    def test_the_ground_is_what_was_read_aloud(self):
        got = self.js("""const m = scene({ id: 'q', name: 'Night', parts: [{ id: 'a', as: 'read', who: 'dm', text: 'You sit by the warm fire of the inn.' }, { id: 'b', who: 'dm', text: 'Beneath the floor is the crypt of a vampire, a tomb in darkness.' }] }); return [m.ground, m.light];""")
        self.assertEqual(got, ["hall", "lamps"])


PICTURE = {"kind": "scene", "title": "", "ground": "forest", "light": "night", "sky": "none", "box": [0, 0, 1600, 1000], "playing": True,
           "rooms": [{"id": "m1", "label": "", "x": 800, "y": 500, "w": 1000, "h": 700, "seed": 4}], "ways": [], "lands": [], "roads": [], "decor": [],
           "things": [{"id": "m2", "kind": "hero", "draw": "hero", "label": "Ann", "x": 300, "y": 500, "big": 1, "does": "still", "hero": "ann", "cls": "wizard"}],
           "look": None, "say": {"n": 1, "text": "The river."}, "fx": []}
SHOWN = {"on": True, "tv": True, "phones": True, "playing": True, "map": "scene:pg-bridge", "campaignId": "c", "state": {"seen": {"foe:goblin": False}}, "picture": PICTURE}


class WhoGetsIt(Seated):
    """The server's side, asked by hand."""

    def cast(self, token=None, **more):
        return self.post("/api/cast", {**SHOWN, **more}, token=token or self.dm)

    def look(self, token=None, path="/api/cast"):
        return self.get(path, token=token)

    def test_only_the_dm_shows_anything(self):
        for token in (self.ann, None, "tv-made-up"):
            self.assertIn(self.post("/api/cast", SHOWN, token=token).status, (401, 403))
        self.assertEqual(self.cast().status, 200)

    def test_a_player_gets_the_picture_and_never_how_it_stands(self):
        self.cast()
        got = self.look(self.ann)
        self.assertEqual(got.body["picture"]["things"][0]["label"], "Ann")
        for word in (b"goblin", b"pg-bridge", b"state", b"campaignId"):
            self.assertNotIn(word, got.raw)
        self.assertIn(b"goblin", self.look(self.dm).raw)

    def test_each_screen_has_its_own_switch(self):
        tv = self.post("/api/cast/screen", {}, token=self.dm).body["token"]
        for phones, big in ((True, False), (False, True), (False, False)):
            self.cast(phones=phones, tv=big)
            self.assertEqual(self.look(self.ann).body["on"], phones)
            self.assertEqual(self.look(tv, "/api/cast?tv=1").body["on"], big)
        self.cast(on=False)
        self.assertEqual(self.look(self.ann).body["on"], False)

    def test_who_has_no_seat_gets_nothing(self):
        self.cast()
        self.assertEqual(self.look().body["on"], False)
        self.assertNotIn(b"river", self.look().raw)

    def test_what_does_not_belong_in_a_picture_is_not_passed_on(self):
        bad = json.loads(json.dumps(PICTURE))
        bad["secret"] = "Bo is the thief"
        bad["things"][0].update(note="Bo is the thief", name="Bo is the thief", pic="https://example.com/x.png", draw="<svg>")
        bad["things"] += [{"id": "foe:goblin", "kind": "foe", "draw": "foe", "x": 1, "y": 1}, {"id": "m9", "kind": ["hero"], "draw": "hero", "x": 1, "y": 1}, "x", None,
                          {"id": "m7", "kind": "foe", "draw": "foe", "x": float(10 ** 9), "y": True}, {"id": "m8", "kind": "foe", "draw": "foe", "label": "L" * 500, "x": 1, "y": 2, "note": "thief", "pic": {"a": 1}}]
        bad["rooms"][0]["text"] = "Bo is the thief"
        bad["say"]["by"] = "thief"
        self.assertEqual(self.cast(picture=bad).status, 200)
        got = self.look(self.ann)
        self.assertNotIn(b"thief", got.raw)
        self.assertNotIn(b"example.com", got.raw)
        self.assertEqual([t["id"] for t in got.body["picture"]["things"]], ["m8"])
        self.assertEqual(len(got.body["picture"]["things"][0]["label"]), 60)

    def test_what_is_no_picture_is_refused_and_changes_nothing(self):
        self.cast()
        for more in ({"picture": None}, {"picture": []}, {"picture": {"kind": "scene"}}, {"picture": {**PICTURE, "box": [0, 0, 1, "x"]}}, {"map": "../../x"}, {"map": 4}):
            self.assertEqual(self.cast(**more).status, 400, more)
        self.assertEqual(self.look(self.ann).body["picture"]["things"][0]["label"], "Ann")

    def test_a_big_screen_gets_in_with_the_code_and_opens_nothing_else(self):
        self.assertEqual(self.post("/api/cast/screen", {"code": "WRONG"}).status, 403)
        self.assertEqual(self.post("/api/cast/screen", {"code": None}).status, 403)
        self.assertEqual(self.post("/api/cast/screen", {}, token=self.ann).status, 403)
        tv = self.post("/api/cast/screen", {"code": self.code.lower()}).body["token"]
        self.cast()
        self.assertTrue(self.look(tv, "/api/cast?tv=1").body["on"])
        self.assertEqual(self.look(tv).body["on"], False)         # it is no seat
        self.assertIsNone(self.get("/api/table", token=tv).body.get("me"))
        self.assertIn(self.put("/api/characters/ann", {"id": "ann", "name": "X"}, token=tv).status, (401, 403))
        self.assertIn(self.post("/api/cast", SHOWN, token=tv).status, (401, 403))

    def test_it_says_when_nothing_is_new(self):
        self.cast()
        rev = self.look(self.ann).body["rev"]
        self.assertEqual(self.look(self.ann, f"/api/cast?since={rev}").body, {"same": True, "rev": rev})
        self.cast(playing=False)
        self.assertNotIn("same", self.look(self.ann, f"/api/cast?since={rev}").body)

    def test_it_is_over_with_the_table(self):
        tv = self.post("/api/cast/screen", {}, token=self.dm).body["token"]
        self.cast()
        self.post("/api/table/close", {}, token=self.dm)
        self.assertFalse((self.sandbox.data / "cast.json").exists())
        self.open()
        self.cast()
        # A window on this computer may look without a token, so ask as another device would be judged.
        import castboard
        self.assertFalse(castboard.is_screen(self.sandbox.data, tv))

    def test_the_next_table_does_not_see_what_was_shown_before(self):
        tv = self.post("/api/cast/screen", {}, token=self.dm).body["token"]
        self.cast()
        got = self.post("/api/table/open", {"name": "DM"})
        self.assertEqual(got.status, 200)
        import castboard
        self.assertFalse(castboard.is_screen(self.sandbox.data, tv))
        self.assertFalse((self.sandbox.data / "cast.json").exists())

    def test_a_body_that_ends_after_the_table_did_is_refused(self):
        """Who sends it is asked when it is all there, and not before."""
        from unittest import mock
        from tests._harness import QuietHandler
        read = QuietHandler._read_json

        def slow(handler, *a, **k):
            got = read(handler, *a, **k)
            if handler.path == "/api/cast":
                import table
                table.close_table()
            return got
        with mock.patch.object(QuietHandler, "_read_json", slow), mock.patch.object(QuietHandler, "_is_local", lambda h: False):
            self.assertIn(self.cast().status, (401, 403))
        self.assertFalse((self.sandbox.data / "cast.json").exists())

    def test_what_a_closed_table_still_sends_is_not_shown(self):
        self.post("/api/table/close", {}, token=self.dm)
        self.assertEqual(self.post("/api/cast", {**SHOWN, "table": True}).status, 409)
        self.assertEqual(self.post("/api/cast", {**SHOWN, "table": False}).status, 200)        # alone at this computer

    def test_neither_kind_of_screen_takes_the_places_of_the_other(self):
        import castboard
        links = [self.post("/api/cast/screen", {}, token=self.dm).body["token"] for _ in range(castboard.MOST_LINKS)]
        self.assertEqual(self.post("/api/cast/screen", {"code": self.code}).status, 200)
        with castboard._lock:
            castboard._seen.update({t: castboard.time.monotonic() for t in links})
        new = self.post("/api/cast/screen", {}, token=self.dm)
        self.assertEqual(new.status, 200)                      # the DM's own oldest goes, though it is on
        self.assertFalse(castboard.is_screen(self.sandbox.data, links[0]))

    def test_a_player_cannot_push_the_dms_screen_out(self):
        import castboard
        tv = self.post("/api/cast/screen", {}, token=self.dm).body["token"]
        self.cast()
        for _ in range(castboard.MOST_SCREENS + 3):
            self.post("/api/cast/screen", {"code": self.code})
        self.assertTrue(castboard.is_screen(self.sandbox.data, tv))
        # One with the code that is on stays as well, and when all are on there is no place.
        with castboard._lock:
            now = castboard.time.monotonic()
            castboard._seen.update({t: now for t in castboard._read(self.sandbox.data)["tvs"]})
        self.assertEqual(self.post("/api/cast/screen", {"code": self.code}).status, 429)

    def test_a_busy_or_damaged_file_is_not_taken_for_an_empty_one(self):
        import pathlib
        from unittest import mock
        import castboard
        tv = self.post("/api/cast/screen", {}, token=self.dm).body["token"]
        read, left = pathlib.Path.read_text, [2]

        def busy(path, *a, **k):
            if path.name == "cast.json" and left[0]:
                left[0] -= 1
                raise PermissionError(13, "in use")
            return read(path, *a, **k)
        with mock.patch.object(pathlib.Path, "read_text", busy):
            self.assertEqual(self.cast().status, 200)
        self.assertEqual(left, [0])
        self.assertTrue(castboard.is_screen(self.sandbox.data, tv))
        (self.sandbox.data / "cast.json").write_text('{"rev": "x", "tvs": [1]}', encoding="utf-8")
        self.assertEqual(self.cast().status, 200)
        self.assertEqual(self.post("/api/cast/screen", {}, token=self.dm).status, 200)

    def test_the_dm_who_looks_as_a_player_sees_what_they_see(self):
        self.cast(phones=False)
        got = self.look(self.dm, "/api/cast?as=ann")
        self.assertEqual(got.body.get("on"), False)


class Elsewhere(Seated):
    """Another device on the wifi."""

    def setUp(self):
        super().setUp()
        from unittest import mock
        from tests._harness import QuietHandler
        p = mock.patch.object(QuietHandler, "_is_local", lambda h: False)
        p.start()
        self.addCleanup(p.stop)

    def test_it_needs_the_code_or_a_link(self):
        self.post("/api/cast", SHOWN, token=self.dm)
        for token in (None, self.ann, "tv-made-up"):
            got = self.get("/api/cast?tv=1", token=token)
            self.assertEqual(got.status, 401)
            self.assertNotIn(b"river", got.raw)
        tv = self.post("/api/cast/screen", {"code": self.code}).body["token"]
        self.assertTrue(self.get("/api/cast?tv=1", token=tv).body["on"])

    def test_with_no_table_open_it_gets_nothing(self):
        self.post("/api/cast", SHOWN, token=self.dm)
        self.post("/api/table/close", {}, token=self.dm)
        self.assertEqual(self.get("/api/cast?tv=1").status, 401)
        self.assertEqual(self.get("/api/cast").body["on"], False)
        self.assertIn(self.post("/api/cast", SHOWN).status, (401, 403))
        self.assertIn(self.post("/api/cast/screen", {"code": self.code}).status, (403, 409))


class Room(words.Screens):
    """Two scenes, a DM and one player with a phone."""

    def setUp(self):
        super().setUp()
        for page in (BRIDGE, CRYPT):
            self.keep("pages", page)
        self.keep("npcs", MIRA)
        from tests._harness import table
        got = self.open_table("DM")
        self.code, self.dm = got["code"], got["token"]
        kim = self.join(self.code, "Kim")
        table.set_owner(kim["profile"]["id"], "kim")
        self.kim = kim["token"]

    def desk(self, which="pg-bridge"):
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1500, "height": 950})
        page.evaluate("() => { location.hash = 'dm-screen/out'; }")
        page.click("[data-keep='maproom:world']")
        page.wait_for_selector(".map-room .lm-stage")
        page.select_option("[data-keep='mr:which']", which)
        return page

    def tv(self):
        page = self.page(token=None)
        page.set_viewport_size({"width": 1280, "height": 720})
        page.goto(f"{self.base}/tv.html")
        return page


class Played(Room):
    """The DM presses Play, with a phone and a big screen in the room."""

    def test_play_goes_to_the_phone_and_the_big_screen_without_a_secret(self):
        phone = self.open("sheet", token=self.kim)
        big = self.tv()
        big.wait_for_selector(".tv-word")
        heard = []
        for page in (phone, big):
            page.on("response", lambda r: heard.append(r) if "/api/cast" in r.url else None)
        desk = self.desk()
        desk.click("[data-keep='mr:play']")
        big.wait_for_selector(".lm .lm-thing.is-hero", state="attached")
        phone.wait_for_selector("main .scene.is-cast .lm-thing.is-hero", state="attached")
        self.assertIn("now", phone.evaluate("() => location.hash"))
        big.wait_for_function("() => document.querySelector('.lm-say').innerText.includes('moonlit river')")
        for page in (phone, big):
            self.assertEqual(page.locator(".lm-thing.is-foe, .lm-thing.is-trap").count(), 0)
        bodies = b"".join(r.body() for r in heard)
        for word in SECRETS:
            self.assertNotIn(word.encode(), bodies)
        desk.click("[data-keep='mr:cue:cue:foes']")
        for page in (phone, big):
            page.wait_for_function("() => document.querySelectorAll('.lm-thing.is-foe').length === 3")
        # Stop: the phone has the camp again, and the big screen waits.
        desk.click("[data-keep='mr:stop']")
        big.wait_for_selector(".tv-word")
        phone.wait_for_selector("main .scene.is-camp")
        self.assertEqual(desk.crashed + phone.crashed, [])

    def test_a_drag_before_play_is_kept_with_the_scene(self):
        desk = self.desk()
        one = desk.locator(".lm-thing.is-foe").first.bounding_box()
        x, y = one["x"] + one["width"] / 2, one["y"] + one["height"] / 2
        desk.mouse.move(x, y)
        desk.mouse.down()
        desk.mouse.move(x - 60, y + 40, steps=5)
        desk.mouse.up()
        self.came(lambda: len(self.disk("pages", "pg-bridge")["run"]["living"]["things"]), 1)
        self.assertEqual(desk.crashed, [])

    def test_hide_and_show_and_what_they_see(self):
        desk = self.desk("pg-crypt")
        desk.get_by_role("tab", name="What is here").click()
        desk.get_by_role("button", name="Hall of bones: hidden from the players").click()
        self.came(lambda: self.disk("pages", "pg-crypt")["run"]["living"]["rooms"]["room:2"]["seen"], True)
        desk.click("[data-keep='mr:theirs']")
        desk.wait_for_function("() => document.querySelectorAll('.map-room .lm-place').length === 2")
        self.assertNotIn("raitor", desk.locator(".mr-stage").inner_html())
        desk.keyboard.press("Escape")
        desk.wait_for_selector(".map-room", state="detached")
        self.assertEqual(desk.crashed, [])

    def test_a_moment_of_their_own(self):
        desk = self.desk()
        desk.click("[data-keep='mr:write']")
        desk.get_by_label("What it is called").fill("The bridge falls")
        desk.get_by_label("What it does").select_option("fx")
        desk.get_by_role("button", name="Keep it").click()
        desk.get_by_role("button", name="The bridge falls").first.click()
        self.came(lambda: [c["name"] for c in self.disk("pages", "pg-bridge")["run"]["living"]["cues"]["own"]], ["The bridge falls"])
        self.assertEqual(desk.crashed, [])

    def test_a_reload_goes_on_where_it_was(self):
        desk = self.desk()
        desk.click("[data-keep='mr:play']")
        desk.wait_for_selector(".mr-cue.is-done")
        desk.reload()
        desk.wait_for_selector("[data-keep='maproom:scene'], [data-keep='maproom:shown']")
        desk.locator("[data-keep='maproom:scene'], [data-keep='maproom:shown']").first.click()
        desk.wait_for_selector(".map-room .mr-cue.is-done")
        self.assertEqual(desk.locator("[data-keep='mr:play']").inner_text(), "Play")
        self.assertEqual(desk.locator("[data-keep='mr:tv']").get_attribute("aria-pressed"), "true")


class Lost(Room):
    """The wifi is not always there."""

    def test_a_stop_that_did_not_arrive_goes_again(self):
        desk = self.desk()
        desk.click("[data-keep='mr:play']")
        self.came(lambda: json.loads((self.sandbox.data / "cast.json").read_text(encoding="utf-8")).get("on"), True)
        desk.evaluate("""() => { const go = window.fetch; window.lost = 0; window.down = true;
          window.fetch = (u, o) => { if (window.down && String(u).endsWith('/api/cast') && o?.method === 'POST') { window.lost += 1; return Promise.reject(new Error('no wifi')); } return go(u, o); }; }""")
        desk.click("[data-keep='mr:stop']")
        desk.wait_for_function("() => window.lost >= 3")
        desk.wait_for_timeout(300)
        desk.evaluate("() => { window.down = false; }")
        self.came(lambda: json.loads((self.sandbox.data / "cast.json").read_text(encoding="utf-8")).get("on"), None)


    def test_a_refusal_is_not_asked_for_ever(self):
        desk = self.desk()
        desk.evaluate("""() => { const go = window.fetch; window.lost = 0;
          window.fetch = (u, o) => { if (String(u).endsWith('/api/cast') && o?.method === 'POST') { window.lost += 1; return Promise.resolve(new Response('{"error": "That map is too large to show."}', { status: 413 })); } return go(u, o); }; }""")
        desk.click("[data-keep='mr:tv']")
        desk.get_by_text("too large to show").first.wait_for()
        was = desk.evaluate("() => window.lost")
        desk.wait_for_timeout(4200)
        self.assertEqual(desk.evaluate("() => window.lost"), was)

    def test_news_that_come_while_the_map_goes_out_do_not_turn_it_off(self):
        desk = self.desk()
        desk.evaluate("""() => { const go = window.fetch;
          window.fetch = async (u, o) => { if (String(u).endsWith('/api/cast') && o?.method === 'POST') await new Promise((ok) => setTimeout(ok, 900)); return go(u, o); }; }""")
        desk.click("[data-keep='mr:phones']")
        desk.evaluate("() => import('./core/cast.js').then((m) => { m.readCast(); })")
        desk.wait_for_timeout(2500)
        self.assertEqual(desk.get_attribute("[data-keep='mr:phones']", "aria-pressed"), "true")
        self.assertTrue(json.loads((self.sandbox.data / "cast.json").read_text(encoding="utf-8"))["phones"])


class Heard(Room):
    """What was recorded for the scene goes with its map. Sound itself is counted, not listened to."""

    ROWS = {"sound-river01": {"name": "Rushing river", "page": "pg-bridge", "loop": True}, "sound-crash01": {"name": "Wood cracks", "page": "pg-bridge"},
            "aloud-bridge01": {"text": BRIDGE["parts"][0]["text"], "page": "pg-bridge", "speaker": "narrator"},
            "line-mira0001": {"text": "Help me, they took my brother!", "person": "npc-mira", "speaker": "innkeeper"}}

    def setUp(self):
        super().setUp()
        where = self.sandbox.data / "studio" / "c"
        where.mkdir(parents=True)
        (where / "sounds.json").write_text(json.dumps(self.ROWS), encoding="utf-8")
        for sid in self.ROWS:
            (where / f"{sid}.mp3").write_bytes(b"ID3" + sid.encode() * 40)

    def desk(self, which="pg-bridge"):
        """Each recording decodes to two seconds, and every one that starts is written down with whether it is a loop."""
        make = self.page

        def page(**kw):
            p = make(**kw)
            p.add_init_script("""window.began = [];
              AudioContext.prototype.decodeAudioData = function (bytes, done) { const b = this.createBuffer(1, 2 * 8000, 8000); b.getChannelData(0).fill(0.2); done?.(b); return Promise.resolve(b); };
              const go = AudioBufferSourceNode.prototype.start;
              AudioBufferSourceNode.prototype.start = function (...a) { if (this.buffer?.duration === 2) window.began.push(this.loop ? 'loop' : 'once'); return go.apply(this, a); };""")
            return p
        self.page = page
        try:
            return super().desk(which)
        finally:
            self.page = make

    def test_the_background_goes_under_the_voice_from_play_to_stop(self):
        desk = self.desk()
        desk.wait_for_selector("[data-keep='mr:cue:cue:sound:sound:sound-crash01']")
        desk.click("[data-keep='mr:play']")
        desk.wait_for_function("() => window.began.includes('loop') && window.began.includes('once')")
        # The background lies under the voice and is not ended by it.
        desk.get_by_role("tab", name="Sound", exact=True).click()
        river = desk.locator("[data-keep='mr:sound:sound-river01']")
        self.assertEqual(river.inner_text(), "Stop")
        desk.click("[data-keep='mr:stop']")
        desk.wait_for_function("() => document.querySelector(\"[data-keep='mr:sound:sound-river01']\").innerText === 'Play'")
        # Told not to, it does not start with Play.
        desk.locator("[data-keep='mr:under:sound-river01']").uncheck()
        self.came(lambda: self.disk("pages", "pg-bridge")["run"]["living"]["sound"]["off"], ["sound-river01"])
        desk.evaluate("() => { window.began.length = 0; }")
        desk.click("[data-keep='mr:play']")
        desk.wait_for_function("() => window.began.length > 0")
        self.assertNotIn("loop", desk.evaluate("() => window.began"))
        self.assertEqual(desk.crashed, [])

    def test_somebody_on_the_map_has_their_own_lines_there(self):
        desk = self.desk()
        desk.get_by_role("tab", name="What is here").click()
        desk.click("[data-keep='mr:thing:person:npc-mira']")
        desk.click("[data-keep='mr:sound:line-mira0001']")
        desk.wait_for_function("() => window.began.length === 1")


if __name__ == "__main__":
    unittest.main()
