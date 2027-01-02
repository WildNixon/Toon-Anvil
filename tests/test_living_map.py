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

    # ---- what the crew's review found ----

    PAGE = ("const page = (name, read, own, rooms) => ({ id: 'q1', name, parts: [read && { id: 'a', as: 'read', who: 'dm', text: read }, own && { id: 'b', who: 'dm', text: own }].filter(Boolean),"
            " ...(rooms ? { run: { things: [{ id: 'm', kind: 'map', name: 'M', by: 'dm', text: rooms }] } } : {}) });"
            "const M = new Map([['goblin', 'Goblin'], ['ogre', 'Ogre'], ['giant-spider', 'Giant Spider'], ['zombie', 'Zombie'], ['bandit-captain', 'Bandit Captain']].map(([id, name]) => [id, { id, name, size: 'Medium' }]));"
            "const people = [{ id: 'o', name: 'Orla Venn' }, { id: 'b', name: 'The Baron', shown: false }, { id: 'v', name: 'Captain Voss' }];"
            "const make = (p, more = {}) => L.sceneMap({ page: p, monsters: M, people, ...more }); const put = (m) => m.things.map((t) => [t.draw === 'foe' || t.kind === 'person' ? t.name : t.draw, t.room, t.seen, Boolean(t.secret)]);")

    def test_each_room_has_what_the_page_says_of_it(self):
        got = self.js(self.PAGE + """return put(make(page('The Tomb', 'A great statue stands before an altar.', '1. Gate. Two pillars flank the door.\\n\\n2. Hall. Three coffins stand here.\\n\\nA chest stands by the wall. [Orla Venn](people/o) sits here. Two [goblins](monsters/goblin) guard it.\\n\\n3. Vault. A mirror hangs here.')));""")
        where = {name: room for name, room, _, _ in got}
        self.assertEqual([where[k] for k in ("statue", "altar", "pillar", "coffin", "chest", "Orla Venn", "Goblin 1", "mirror")],
                         ["room:1"] * 3 + ["room:2"] * 4 + ["room:3"])
        self.assertEqual({name for name, _, seen, _ in got if seen}, {"statue", "altar"})

    def test_the_foes_of_two_rooms_stand_in_two_rooms(self):
        got = self.js(self.PAGE + """return put(make(page('Keep', '', 'Two [goblins](monsters/goblin) watch the gate. Three more [goblins](monsters/goblin) sleep in the barracks. A [giant spider](monsters/giant-spider) lurks in the cellar.',
          '1. Gate | a broken door, giant hinges | 2\\n2. Barracks | beds | 3\\n3. Cellar | barrels |')));""")
        foes = [(n, r) for n, r, _, _ in got if n.startswith(("Goblin", "Giant"))]
        self.assertEqual([r for n, r in foes if "Goblin" in n], ["room:1"] * 2 + ["room:2"] * 3)
        self.assertIn(("Giant Spider", "room:3"), foes)

    def test_a_title_is_nobodys_name(self):
        got = self.js(self.PAGE + """return put(make(page('Hall', 'The old hall is empty but for the captain of the guard.', '[The Baron](people/b) watches from a spy hole. [Captain Voss](people/v) waits outside. [Orla Venn](people/o) is late.'))).filter(([n]) => /Baron|Voss|Orla/.test(n)).map((x) => x[2]);""")
        self.assertEqual(got, [False] * 3)

    def test_what_a_check_has_to_bring_out_is_not_said_by_itself(self):
        got = self.js(self.PAGE + """const p = page('Hall', 'Orla Venn sits here.', '[Orla Venn](people/o) is old. A DC 13 Charisma (Persuasion) check makes her say "the tide took them all".\\n\\n[The Baron](people/b) is near. A letter reads "the heir is still alive".');
          const say = (lines) => P.cuesOf(make(p), p, { lines }).flatMap((c) => c.acts.filter((a) => a.do === 'say' && a.who).map((a) => [c.on, a.who, a.text]));
          return [say(() => []), say((x) => (x.id === 'person:o' ? ['the tide took them all'] : []))];""")
        self.assertEqual(got, [[["press", "person:o", "the tide took them all"]]] * 2)

    def test_only_the_foe_who_does_it_comes(self):
        got = self.js(self.PAGE + """const p = page('Inn', '', 'Two [ogres](monsters/ogre) and three [goblins](monsters/goblin) hide here. The [Bandit Captain](monsters/bandit-captain) fled to the coast last week.\\n\\nIf the characters speak to the innkeeper, a smile appears on her face.\\n\\nIf the party rings the bell, two more goblins arrive on round 3.\\n\\nIf they open the door, the ogres attack.');
          const m = make(p); const cues = P.cuesOf(m, p); const seen = (find) => { const st = P.doCue(m, P.begin(), cues.find((c) => c.name.includes(find))); return P.asItStands(m, st).things.filter((t) => t.kind === 'foe' && t.seen).map((t) => t.kin).sort(); };
          return { all: m.things.filter((t) => t.kind === 'foe').length, smile: seen('speak to the innkeeper'), bell: seen('rings the bell'), door: seen('open the door'), foes: seen('The foes show'), bells: cues.filter((c) => c.name.includes('rings the bell')).length };""")
        self.assertEqual(got, {"all": 7, "smile": [], "bell": ["Goblin"] * 2, "door": ["Ogre"] * 2, "foes": ["Goblin"] * 3 + ["Ogre"] * 2, "bells": 1})

    def test_a_foe_who_is_only_named_comes_alone(self):
        got = self.js(self.PAGE + """const p = page('Cave', '', 'Two [goblins](monsters/goblin) wait. The [ogre](monsters/ogre) sleeps here.'); const m = make(p); const cues = P.cuesOf(m, p);
          const seen = (id) => P.asItStands(m, P.doCue(m, P.begin(), cues.find((c) => c.id === id))).things.filter((t) => t.kind === 'foe' && t.seen).map((t) => t.name); return [seen('cue:foes'), seen('cue:out:foe:ogre')];""")
        self.assertEqual(got, [["Goblin 1", "Goblin 2"], ["Ogre"]])

    def test_words_that_are_no_things(self):
        got = self.js("""const n = (t) => Object.fromEntries(L.propsIn(t).map((p) => [p.draw, p.n]));
          return [n('Light streams through the roof. Columns of smoke rise from two braziers. A 30 foot bridge crosses a 20 foot pit.'), n('The ogre strikes at the chest of whoever stands in front. The lord of House Merrow is at a spy hole in the wall.'),
            n('A cheerful fire burns. Chairs and benches stand on a rug beside a piano, a door and a cabinet.')];""")
        self.assertEqual(got[0], {"brazier": 2, "bridge": 1, "pit": 1})
        self.assertEqual(got[1], {})
        self.assertEqual(set(got[2]), {"fire", "chair", "bench", "rug", "piano", "door", "cabinet"})

    def test_a_place_with_somebodys_name_shows_nobody(self):
        got = self.js("""const who = (read, name, dm) => { const p = { id: 'q', name: 'x', parts: [{ id: 'a', as: 'read', who: 'dm', text: read }, { id: 'b', who: 'dm', text: dm || `[${name}](people/t) is in the cellar.` }] };
            return L.playersSee(L.sceneMap({ page: p, people: [{ id: 't', name }] })).things.filter((t) => t.kind === 'person').length; };
          return [who('You see the Stonehill Inn, a large house.', 'Toblen Stonehill'), who('The mists part before Castle Zarovich.', 'Strahd von Zarovich'), who("Toblen's ledger lies here.", 'Toblen Stonehill'), who('You see Toblen Inn.', 'Toblen Stonehill'),
            who('Toblen Stonehill wipes the counter.', 'Toblen Stonehill'), who('Here Strahd waits.', 'Strahd von Zarovich'), who('The innkeeper, [Toblen](people/t), nods.', 'Toblen Stonehill')];""")
        self.assertEqual(got, [0, 0, 0, 0, 1, 1, 1])

    def test_the_box_of_a_later_room_waits_for_it(self):
        got = self.js("""const p = { id: 'q', name: 'Tomb', parts: [{ id: 'a', as: 'read', who: 'dm', text: 'A statue stands here.' }, { id: 'b', who: 'dm', text: 'The burial room. Nothing moves.' },
              { id: 'c', as: 'read', who: 'dm', text: 'Two coffins and an altar fill this place. A golden throne glitters.' }], run: { things: [{ id: 'm', kind: 'map', name: 'M', by: 'dm', text: '1. Gate | |\\n2. Burial room | |\\n3. Vault | |' }] } };
          const m = L.sceneMap({ page: p }); const cues = P.cuesOf(m, p);
          return [L.playersSee(m).things.filter((t) => t.kind === 'prop').map((t) => t.draw), cues.filter((c) => c.acts.some((a) => a.do === 'say')).map((c) => [c.on, /coffins/.test(JSON.stringify(c.acts))])];""")
        self.assertEqual(got, [["statue"], [["play", False], ["press", True]]])

    def test_a_foe_stays_when_others_are_dead(self):
        got = self.js("""const n = (t) => L.sceneMap({ page: { id: 'q', name: 'x', parts: [{ id: 'b', who: 'dm', text: t }] }, monsters: new Map([['ghoul', { id: 'ghoul', name: 'Ghoul' }]]) }).things.filter((x) => x.kind === 'foe').length;
          return [n('The [ghoul](monsters/ghoul) feasts on the dead miners.'), n('The [ghoul](monsters/ghoul) killed the guards and sleeps.'), n('The [ghoul](monsters/ghoul) is long dead.'), n('The [ghoul](monsters/ghoul) fled last week.')];""")
        self.assertEqual(got, [1, 1, 0, 0])

    def test_the_dms_number_changes_the_largest_group_and_no_wave(self):
        got = self.js("""const M = new Map([['goblin', { id: 'goblin', name: 'Goblin' }]]); const g = '[goblins](monsters/goblin)';
          const n = (text, count, rooms) => { const t = L.sceneMap({ monsters: M, page: { id: 'q', name: 'x', parts: [{ id: 'b', who: 'dm', text }], run: { ...(count === null ? {} : { counts: { goblin: count } }), ...(rooms ? { things: [{ id: 'm', kind: 'map', name: 'M', by: 'dm', text: '1. Gate | |\\n2. Hall | |' }] } : {}) } } }).things.filter((x) => x.kind === 'foe'); return [t.length, t.filter((x) => x.id.includes('~')).length]; };
          const wave = `Three ${g} wait here. Reinforcements: when the horn sounds, two ${g} arrive.`; const two = `Two ${g} watch the gate. Four ${g} sleep in the hall.`;
          return [n(wave, null), n(wave, 3), n(wave, 6), n(wave, 0), n(two, null, 1), n(two, 5, 1), n(two, 2, 1)];""")
        self.assertEqual(got, [[5, 2], [5, 2], [8, 2], [0, 0], [6, 0], [7, 0], [4, 0]])

    def test_everything_that_can_be_placed_can_be_drawn(self):
        got = self.js("return L.DRAWN.map(([id]) => id);")
        drawings = (ROOT / "app/ui/map-drawings.js").read_text(encoding="utf-8")
        self.assertEqual([d for d in got if d != "river" and f"\n  {d}: " not in drawings], [])

    def test_the_ground_of_a_crypt_is_no_wooden_floor(self):
        got = self.js(self.PAGE + """return [['The Crypt of Oskar', 'This room is cold.'], ['Mine Shaft', 'This room has a table.'], ['Goblin Cave', 'It opens into a large chamber.'], ['The Dark Forest', 'You pass between the trees, and a ridge rises.'], ['The Caves', 'Dripping caverns open before you.'], ['x', 'The mountains rise.']].map(([n, r]) => make(page(n, r)).ground);""")
        self.assertEqual(got, ["crypt", "cave", "cave", "forest", "cave", "mountain"])

    def test_steps_and_tables_are_no_rooms(self):
        got = self.js(self.PAGE + """return ['To open the vault:\\n1. Find the key. It is in the well.\\n2. Turn the key. The doors open.', 'Roll a d6.\\n1. The Wolves. They howl.\\n2. A Merchant. He sells.', 'Areas of the tomb:\\n1. The Long Dark. Cold.\\n2. The Well. Wet.'].map((t) => L.roomsOf(page('x', '', t)).length);""")
        self.assertEqual(got, [0, 0, 2])

    def test_a_horde_is_counted_and_a_large_dungeon_has_something_in_each_room(self):
        got = self.js(self.PAGE + """const names = (t) => make(page('x', '', t)).things.filter((x) => x.kind === 'foe').map((x) => x.name);
          const big = make(page('x', '', 'Cold.', Array.from({ length: 12 }, (_, i) => `${i + 1}. R${i} | Three pillars, a table, two chests and a statue | `).join('\\n')));
          return [names('Twenty [zombies](monsters/zombie) wait.'), names('A dozen [goblins](monsters/goblin) wait.').length, names('A pair of [goblins](monsters/goblin) wait.').length, names('2d4 [goblins](monsters/goblin) wait.').length, big.rooms.map((r) => big.things.filter((t) => t.room === r.id).length), big.undrawn, 'undrawn' in L.playersSee(big)];""")
        self.assertEqual((len(got[0]), got[0][-1]), (12, "Zombie 12, and 8 more"))
        self.assertEqual(got[1:4], [12, 2, 5])
        self.assertGreater(min(got[4]), 3)
        self.assertEqual(got[5:], [0, False])

    def test_eight_heroes_stand_inside_the_first_room(self):
        got = self.js("""const m = scene(G.crypt, { heroes: Array.from({ length: 8 }, (_, i) => ({ id: `h${i}`, name: `H${i}` })) }); const r = m.rooms[0];
          return m.things.filter((t) => t.kind === 'hero').filter((t) => Math.abs(t.x - r.x) < r.w / 2 - 20 && Math.abs(t.y - r.y) < r.h / 2 - 20).length;""")
        self.assertEqual(got, 8)

    def test_the_party_stands_where_it_is_in_a_world_of_any_size(self):
        got = self.js("""const camp = { id: 'c', name: 'W' }; const here = (m) => [m.lands.find((l) => l.here).name, m.things.find((t) => t.kind === 'party').room === m.lands.find((l) => l.here).id, m.undrawn];
          const many = L.worldMap({ campaign: { ...camp, currentRegionId: 'r37', regions: Array.from({ length: 40 }, (_, i) => ({ id: `r${i}`, name: `Land ${i}` })) }, heroes: [{}] });
          const scenes = ['one', 'two', 'three'].flatMap((n) => [{ id: n, name: n, depth: 1, parts: [] }, { id: `${n}-a`, name: `${n} a`, depth: 2, parts: [] }]);
          return [here(many), here(L.worldMap({ campaign: { ...camp, screen: { scene: 'two-a' } }, scenes, heroes: [{}] }))];""")
        self.assertEqual(got, [["Land 37", True, 8], ["two", True, 0]])


    def test_a_copied_campaign_keeps_its_maps(self):
        code = ("import { repoint } from './app/core/transfer.js'; import * as L from './app/core/living-map.js'; import { longHash } from './app/core/pages.js';"
                "const ids = new Map([['npc-1', 'npc-9'], ['own-1', 'own-9'], ['pg-a', 'pg-b']]);"
                "const page = { id: 'pg-a', name: 'x', parts: [{ id: 'a', as: 'read', who: 'dm', text: 'A statue, a cart and two torches.' }], run: { living: { seed: longHash('pg-a'), cues: { out: ['cue:speak:person:npc-1'] }, things: { 'foe:own-1#2': { x: 1 } } } } };"
                "const copy = repoint(page, { ids, links: new Map() }); const at = (p) => L.sceneMap({ page: p }).things.map((t) => [t.x, t.y]);"
                "process.stdout.write(JSON.stringify([copy.id, copy.run.living.cues.out, Object.keys(copy.run.living.things), JSON.stringify(at(page)) === JSON.stringify(at(copy))]));")
        got = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        self.assertEqual(json.loads(got.stdout), ["pg-b", ["cue:speak:person:npc-9"], ["foe:own-9#2"], True])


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

    def test_an_older_page_of_the_dms_does_not_undo_what_another_did(self):
        def put(who, **more):
            return self.request("POST", "/api/cast", {**SHOWN, **more}, token=self.dm, headers={"X-Toon-Client": who})
        first = put("c-one").body["rev"]
        second = put("c-two", base=first).body["rev"]
        late = put("c-one", base=first, tv=False)
        self.assertEqual((late.status, late.body["newer"]), (412, True))
        self.assertEqual(put("c-one", on=False, base=first).status, 412)
        self.assertTrue(self.look(self.dm).body["tv"])
        self.assertNotIn(b"c-two", self.look(self.ann).raw)
        # Its own last one is no news to it, though the answer got lost.
        self.assertEqual(put("c-two", base=first).status, 200)
        self.assertEqual(put("c-one", base=self.look(self.dm).body["rev"]).status, 200)
        self.assertGreater(second, first)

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
        page.click("[data-keep='maproom:world'], [data-keep='maproom:shown']")      # the second while another device shows one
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

    def cast(self):
        try:
            return json.loads((self.sandbox.data / "cast.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return {}

    def test_play_brings_the_phone_though_the_map_was_shown_before(self):
        phone = self.open("sheet", token=self.kim)
        desk = self.desk()
        desk.click("[data-keep='mr:phones']")
        phone.get_by_text("The DM shows a map").first.wait_for()
        self.assertIn("sheet", phone.evaluate("() => location.hash"))
        desk.click("[data-keep='mr:play']")
        phone.wait_for_function("() => location.hash.startsWith('#now')")
        # Once is enough: who went on is not fetched back by a Pause and a Play.
        phone.evaluate("() => { location.hash = 'sheet'; }")
        desk.click("[data-keep='mr:play']")
        desk.click("[data-keep='mr:play']")
        phone.wait_for_timeout(1200)
        self.assertIn("sheet", phone.evaluate("() => location.hash"))

    def test_after_a_reload_the_screen_says_what_is_shown(self):
        desk = self.desk()
        desk.click("[data-keep='mr:tv']")
        self.came(lambda: self.cast().get("tv"), True)
        desk.reload()
        desk.wait_for_selector("[data-keep='maproom:stop']")
        self.assertTrue(self.cast()["on"])
        desk.click("[data-keep='maproom:stop']")
        self.came(lambda: self.cast().get("on"), None)
        desk.wait_for_selector("[data-keep='maproom:world']")

    def test_another_campaign_takes_the_map_off_and_sends_none_of_its_own(self):
        self.keep("campaigns", {"id": "d", "name": "Second", "regions": [{"id": "z", "name": "Zeta Secret Land"}], "currentRegionId": "z"})
        desk = self.desk("world")
        desk.click("[data-keep='mr:play']")
        self.came(lambda: self.cast().get("map"), "world")
        sent = []
        desk.on("request", lambda r: sent.append(r.post_data or "") if r.url.endswith("/api/cast") and r.method == "POST" else None)
        desk.evaluate("""async () => { const desk = await import('./modes/dm/map-desk.js'); const S = { campaign: { id: 'd', name: 'Second', regions: [{ id: 'z', name: 'Zeta Secret Land' }], currentRegionId: 'z' }, pages: [], scenes: [], people: [], ctx: { tables: {}, monsters: [] } }; desk.stand(S); }""")
        self.came(lambda: self.cast().get("on"), None)
        desk.wait_for_timeout(5500)
        self.assertNotIn("Zeta", "".join(sent))
        self.assertIsNone(self.cast().get("on"))

    def test_a_second_device_goes_on_with_what_the_first_did(self):
        one, two = self.desk(), self.desk()
        one.click("[data-keep='mr:tv']")
        two.wait_for_function("() => document.querySelector(\"[data-keep='mr:tv']\").getAttribute('aria-pressed') === 'true'")
        one.click("[data-keep='mr:cue:cue:foes']")
        two.wait_for_selector(".mr-cue.is-done")
        two.click("[data-keep='mr:phones']")
        self.came(lambda: self.cast().get("phones"), True)
        self.assertIn("cue:foes", self.cast()["state"]["done"])
        one.wait_for_function("() => document.querySelector(\"[data-keep='mr:phones']\").getAttribute('aria-pressed') === 'true'")

    def playing(self, desk):
        return desk.evaluate("() => import('./modes/dm/map-desk.js').then((m) => m.desk().playing)")

    def test_to_look_at_another_scene_does_not_end_what_another_device_plays(self):
        for late in (False, True):
            with self.subTest(late=late):
                one = self.desk()
                two = None if late else self.desk()
                one.click("[data-keep='mr:play']")
                self.came(lambda: self.cast().get("playing"), True)
                two = two or self.desk()
                two.wait_for_function("() => document.querySelector(\"[data-keep='mr:play']\").innerText === 'Pause'")
                two.select_option("[data-keep='mr:which']", "pg-crypt")
                one.wait_for_timeout(900)
                self.assertEqual((self.cast().get("on"), self.cast().get("map"), self.playing(one)), (True, "scene:pg-bridge", True))
                # Back at it, its Stop is there and stops it.
                two.select_option("[data-keep='mr:which']", "pg-bridge")
                two.wait_for_function("() => document.querySelector(\"[data-keep='mr:play']\").innerText === 'Pause'")
                two.click("[data-keep='mr:stop']")
                self.came(lambda: self.cast().get("on"), None)
                one.wait_for_function("() => document.querySelector(\"[data-keep='mr:play']\").innerText === 'Play'")

    def test_a_moment_pressed_on_the_second_device_keeps_the_first_playing(self):
        one = self.desk()
        one.click("[data-keep='mr:play']")
        self.came(lambda: self.cast().get("playing"), True)
        two = self.desk()
        two.click("[data-keep='mr:cue:cue:foes']")
        self.came(lambda: "cue:foes" in self.cast()["state"]["done"], True)
        one.wait_for_timeout(500)
        self.assertTrue(self.cast()["playing"])
        self.assertTrue(self.playing(one))

    def test_a_press_is_done_on_top_though_news_overtakes_the_answer_it_waits_for(self):
        """Refused, it asks how it stands, and the other device goes on meanwhile: a second question overtakes the first. Stop was lost then."""
        one, two = self.desk(), self.desk()
        one.click("[data-keep='mr:tv']")
        two.wait_for_function("() => document.querySelector(\"[data-keep='mr:tv']\").getAttribute('aria-pressed') === 'true'")
        refused, held, later, goes = [], [], [], []
        two.on("response", lambda r: refused.append(r.status) if r.url.endswith("/api/cast") and r.request.method == "POST" else None)

        def way(route):
            if route.request.method != "GET":
                route.continue_()
            elif not refused:
                route.abort()                # it has not heard of the newest yet
            elif not held:
                held.append(route)
            else:
                later.append(route)
                if goes:
                    route.continue_()
        two.route("**/api/cast", way)
        one.click("[data-keep='mr:cue:cue:foes']")
        self.came(lambda: "cue:foes" in self.cast()["state"]["done"], True)
        two.click("[data-keep='mr:stop']")
        for _ in range(200):
            if held:
                break
            two.wait_for_timeout(20)
        self.assertTrue(held, "it did not ask how it stands")
        one.click("[data-keep='mr:cue:cue:speak:person:npc-mira']")
        for _ in range(200):
            if later:
                break
            two.wait_for_timeout(20)
        self.assertTrue(later, "the news did not come")
        held[0].continue_()
        two.wait_for_timeout(400)
        goes.append(True)
        for route in later:
            route.continue_()
        for _ in range(200):
            if not self.cast().get("on"):
                break
            two.wait_for_timeout(20)
        self.assertIsNone(self.cast().get("on"), "the press was lost")

    def test_a_press_that_another_device_was_quicker_than_is_done_on_top(self):
        """The second device has not heard of the newest yet when it is pressed: the server refuses, and it goes again."""
        for what, want in (("[data-keep='mr:cue:cue:speak:person:npc-mira']", "said"), ("[data-keep='mr:stop']", "off")):
            with self.subTest(want=want):
                one, two = self.desk(), self.desk()
                one.click("[data-keep='mr:tv']")
                two.wait_for_function("() => document.querySelector(\"[data-keep='mr:tv']\").getAttribute('aria-pressed') === 'true'")
                answers = []
                two.on("response", lambda r: answers.append(r.status) if r.url.endswith("/api/cast") and r.request.method == "POST" else None)
                two.route("**/api/cast", lambda r: r.abort() if r.request.method == "GET" and not answers else r.continue_())
                one.click("[data-keep='mr:cue:cue:foes']")
                self.came(lambda: "cue:foes" in self.cast()["state"]["done"], True)
                two.click(what)
                if want == "said":
                    self.came(lambda: self.cast()["state"]["done"], ["cue:foes", "cue:speak:person:npc-mira"])
                else:
                    self.came(lambda: self.cast().get("on"), None)
                self.came(lambda: (two.wait_for_timeout(20), list(answers))[1], [412, 200])
                one.click("[data-keep='mr:stop']")
                self.came(lambda: self.cast().get("on"), None)
                one.close()
                two.close()

    def test_the_last_to_press_play_has_the_clock(self):
        one, two = self.desk(), self.desk()
        one.click("[data-keep='mr:play']")
        two.wait_for_function("() => document.querySelector(\"[data-keep='mr:play']\").innerText === 'Pause'")
        one.context.set_offline(True)
        two.click("[data-keep='mr:play']")
        two.click("[data-keep='mr:play']")
        two.wait_for_timeout(500)
        mine = self.cast()["clock"]
        one.context.set_offline(False)
        one.wait_for_timeout(9000)
        self.assertEqual(self.cast()["clock"], mine)
        self.assertEqual(two.evaluate("() => import('./core/db.js').then((m) => m.CLIENT_ID)"), mine)

    def test_the_lands_lie_where_the_dms_own_map_has_their_pins(self):
        """That map is asked for when the world is opened, not by the Screen (tests/test_evening.py)."""
        camp = self.disk("campaigns", "c")
        regions = [{"id": r, "name": r.title()} for r in ("north", "south", "east", "west")]
        at = {"north": (50, 8), "south": (50, 92), "east": (92, 50), "west": (8, 50)}
        self.keep("campaigns", {**camp, "regions": regions, "currentRegionId": "north", "mapId": "map-w"})
        self.keep("maps", {"id": "map-w", "name": "W", "campaignId": "c", "pins": [{"id": f"p-{r}", "linkKind": "region", "linkId": r, "x": x, "y": y} for r, (x, y) in at.items()]})
        desk = self.desk("world")
        def lies():
            p = desk.evaluate("() => import('./modes/dm/map-desk.js').then((m) => Object.fromEntries(m.desk().now.lands.map((l) => [l.name.toLowerCase(), [l.x, l.y]])))")
            return [p["north"][1] < p["east"][1] < p["south"][1], p["west"][0] < p["north"][0] < p["east"][0]]
        self.came(lies, [True, True])

    def test_the_words_go_when_nothing_follows_them(self):
        desk = self.desk()
        desk.evaluate("() => { const go = window.setTimeout; window.setTimeout = (fn, ms, ...a) => go(fn, ms > 1500 ? ms / 12 : ms, ...a); }")
        desk.click("[data-keep='mr:play']")
        desk.wait_for_function("() => document.querySelector('.map-room .lm-say').innerText.includes('moonlit')")
        desk.wait_for_function("() => document.querySelector('.map-room .lm-say').hidden")

    def test_typing_is_left_alone_while_it_plays(self):
        desk = self.desk()
        desk.get_by_role("tab", name="The look").click()
        desk.click("[data-keep='mr:title']")
        desk.keyboard.type("The Old Bri")
        desk.evaluate("() => import('./modes/dm/map-desk.js').then((m) => m.press('cue:foes'))")
        desk.wait_for_function("() => document.querySelectorAll('.lm-thing.is-foe:not(.is-hidden)').length === 3")
        desk.keyboard.type("dge")
        self.assertEqual(desk.input_value("[data-keep='mr:title']"), "The Old Bridge")
        self.assertIsNone(((self.disk("pages", "pg-bridge").get("run") or {}).get("living") or {}).get("label"))
        desk.keyboard.press("Tab")
        self.came(lambda: self.disk("pages", "pg-bridge")["run"]["living"]["label"], "The Old Bridge")

    def test_the_form_of_a_moment_goes_by_the_keyboard(self):
        desk = self.desk()
        desk.focus("[data-keep='mr:write']")
        desk.keyboard.press("Enter")
        desk.wait_for_selector(".mr-write input:focus")
        desk.get_by_label("What it does").focus()
        desk.get_by_label("What it does").select_option("say")
        self.assertEqual(desk.evaluate("() => document.activeElement.getAttribute('aria-label')"), "What it does")
        desk.get_by_label("What it is called").fill("They speak")
        desk.get_by_role("button", name="Keep it").click()
        desk.get_by_text("Write the words that are said").first.wait_for()
        desk.keyboard.press("Escape")
        desk.wait_for_selector(".mr-write", state="detached")
        self.assertEqual(desk.locator(".map-room").count(), 1)

    def test_things_are_put_and_moved_without_a_mouse(self):
        desk = self.desk()
        desk.get_by_role("tab", name="What is here").click()
        desk.select_option("[data-keep='mr:add']", "statue")
        desk.focus(".map-room .lm-stage")
        desk.keyboard.press("Enter")
        self.came(lambda: [t["draw"] for t in self.disk("pages", "pg-bridge")["run"]["living"]["add"]], ["statue"])
        desk.click("[data-keep='mr:thing:person:npc-mira']")
        desk.click("[data-keep='mr:step:left']")
        self.came(lambda: "x" in self.disk("pages", "pg-bridge")["run"]["living"]["things"]["person:npc-mira"], True)

    def test_names_do_not_lie_on_each_other(self):
        for i, name in enumerate(("Thorin Oakenshield", "Lyra Dawnstar", "Mirabel Underbough", "Zed the Quiet")):
            self.keep("characters", hero(f"h{i}", name))
        phone = self.open("now", token=self.kim)
        phone.set_viewport_size({"width": 390, "height": 844})
        desk = self.desk()
        desk.click("[data-keep='mr:phones']")
        phone.wait_for_selector("main .scene.is-cast .lm-name", state="attached")
        phone.wait_for_timeout(600)
        over = phone.evaluate("""() => { const b = [...document.querySelectorAll('.lm-name:not(.is-out) text')].map((n) => n.getBoundingClientRect()); let n = 0;
          b.forEach((p, i) => b.slice(i + 1).forEach((q) => { if (p.left < q.right - 2 && q.left < p.right - 2 && p.top < q.bottom - 3 && q.top < p.bottom - 3) n += 1; })); return [b.length, n]; }""")
        self.assertGreater(over[0], 0)
        self.assertEqual(over[1], 0)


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

    def test_a_save_of_the_world_that_ends_late_is_the_worlds_alone(self):
        """The desk opens on the world, and writes what its lands are drawn by. The DM is at a scene before that is done."""
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.evaluate("""() => { const go = window.fetch; window.sent = 0; window.late = 0;
          window.fetch = async (u, o) => { const way = String(u).split('?')[0], put = o?.method && o.method !== 'GET';
            if (way.endsWith('/api/campaigns/c')) { window.late += 1; await new Promise((ok) => setTimeout(ok, 2500)); }
            if (way.endsWith('/api/cast') && put) { window.sent += 1; return new Response('{"error": "That map is too large to show."}', { status: 413 }); }
            return go(u, o); }; }""")
        page.evaluate("() => { location.hash = 'dm-screen/out'; }")
        page.click("[data-keep='maproom:world']")
        page.select_option("[data-keep='mr:which']", "pg-bridge")
        page.click("[data-keep='mr:tv']")
        page.get_by_text("too large to show").first.wait_for()
        self.assertGreater(page.evaluate("() => window.late"), 0)
        self.assertNotIn("living", self.disk("campaigns", "c").get("screen") or {}, "the save is still on its way")
        self.came(lambda: bool(self.disk("campaigns", "c")["screen"]["living"]["salt"]), True)
        page.wait_for_timeout(600)
        self.assertEqual(page.evaluate("() => window.sent"), 1, "the scene that is open now is not sent again for it")
        self.assertEqual(self.disk("campaigns", "c")["screen"]["living"]["seed"],
                         page.evaluate("() => import('./core/pages.js').then((m) => m.longHash('c'))"), "the world is laid out by the campaign")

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
              AudioBufferSourceNode.prototype.start = function (...a) { if (this.buffer?.duration === 2) { window.began.push(this.loop ? 'loop' : 'once'); (window.starts ||= []).push([this.loop ? 'loop' : 'once', a[1] || 0]); } return go.apply(this, a); };""")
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

    def starts(self, desk):
        return [at for kind, at in desk.evaluate("() => window.starts || []") if kind == "once"]

    def long_box(self):
        """A box in three pieces, on one recording of two seconds."""
        text = " ".join(f"{word} " + "the cold wind moves over the black water and nobody speaks. " * 6 for word in ("First", "Second", "Third")).strip()
        self.keep("pages", {**BRIDGE, "parts": [{**BRIDGE["parts"][0], "text": text}, BRIDGE["parts"][1]]})
        where = self.sandbox.data / "studio" / "c" / "sounds.json"
        where.write_text(json.dumps({**self.ROWS, "aloud-bridge01": {**self.ROWS["aloud-bridge01"], "text": text}}), encoding="utf-8")

    def test_a_scene_with_short_pages_in_it_has_one_map_with_all_of_it(self):
        """core/screen.js, joinShort: what stands and sounds in the short page is on the map, and stays when something is kept."""
        book = {"kind": "lore", "campaignId": "c", "adventure": "b", "createdAt": "2026-12-01T10:00:00.000Z"}
        self.keep("pages", {**book, "id": "pg-root", "name": "The Book", "parts": []})
        self.keep("pages", {**book, **BRIDGE, "within": "pg-root", "order": 1, "depth": 1})
        self.keep("pages", {**book, "id": "pg-bank", "name": "The Bank", "within": "pg-root", "order": 2, "depth": 2, "run": {"joins": True},
                            "parts": [{"id": "a", "who": "dm", "text": "A statue stands in the reeds."}]})
        where = self.sandbox.data / "studio" / "c" / "sounds.json"
        where.write_text(json.dumps({**self.ROWS, "sound-crash01": {"name": "Wood cracks", "page": "pg-bank"}}), encoding="utf-8")
        desk = self.desk()
        has = """() => import('./modes/dm/map-desk.js').then((m) => { const d = m.desk(); return [d.at, d.map.things.some((t) => t.draw === 'statue'), m.heard(d).once.map((x) => x.id), m.seenByPlayers().things.some((t) => t.draw === 'statue')]; })"""
        self.came(lambda: desk.evaluate(has), ["pg-bridge", True, ["sound-crash01"], False])
        desk.evaluate("() => import('./modes/dm/map-desk.js').then((m) => m.keep((p) => ({ ...p, label: 'Kept' })))")
        self.came(lambda: self.disk("pages", "pg-bridge")["run"]["living"]["label"], "Kept")
        self.assertEqual(desk.evaluate(has), ["pg-bridge", True, ["sound-crash01"], False])
        self.assertEqual(len(self.disk("pages", "pg-bridge")["parts"]), 2)
        desk.evaluate("() => import('./modes/dm/map-desk.js').then((m) => { m.open('world'); m.open('pg-bank'); })")
        self.assertEqual(desk.evaluate(has), ["pg-bridge", True, ["sound-crash01"], False])

    def test_the_voice_goes_to_the_words_that_are_shown(self):
        self.long_box()
        desk = self.desk()
        desk.wait_for_selector("[data-keep='mr:cue:cue:sound:sound:sound-crash01']")
        desk.click("[data-keep='mr:play']")
        desk.click("[data-keep='mr:next']")
        desk.wait_for_function("() => (window.starts || []).some(([k]) => k === 'once')")
        self.assertEqual(self.starts(desk)[0], 0)
        desk.click("[data-keep='mr:next']")
        desk.wait_for_function("() => window.starts.filter(([k]) => k === 'once').length === 2")
        self.assertGreater(self.starts(desk)[1], 0.3)
        # Pause, and it goes on where it was.
        desk.click("[data-keep='mr:play']")
        desk.click("[data-keep='mr:play']")
        desk.wait_for_function("() => window.starts.filter(([k]) => k === 'once').length === 3")
        self.assertGreaterEqual(self.starts(desk)[2], self.starts(desk)[1])

    def test_a_moment_pressed_while_it_plays_is_said_to_its_end(self):
        desk = self.desk()
        desk.wait_for_selector("[data-keep='mr:cue:cue:sound:sound:sound-crash01']")
        desk.evaluate("() => { const stop = AudioBufferSourceNode.prototype.stop; window.cut = 0; AudioBufferSourceNode.prototype.stop = function (...a) { if (!this.loop && this.buffer?.duration === 2) window.cut += 1; return stop.apply(this, a); }; }")
        desk.click("[data-keep='mr:play']")
        desk.wait_for_timeout(2000)                 # one second before the next would have come
        desk.click("[data-keep='mr:cue:cue:speak:person:npc-mira']")
        desk.wait_for_function("() => window.starts.filter(([k]) => k === 'once').length >= 1")
        was = desk.evaluate("() => window.cut")
        desk.wait_for_timeout(1700)
        self.assertEqual(desk.evaluate("() => window.cut"), was)

    def test_no_voice_begins_after_its_map_was_left(self):
        desk = self.desk()
        desk.wait_for_selector("[data-keep='mr:cue:cue:sound:sound:sound-crash01']")
        desk.evaluate("() => { const go = window.fetch; window.fetch = async (u, o) => { if (String(u).includes('.mp3')) await new Promise((k) => { setTimeout(k, 1200); }); return go(u, o); }; }")
        desk.click("[data-keep='mr:play']")
        desk.click("[data-keep='mr:next']")
        desk.select_option("[data-keep='mr:which']", "pg-crypt")
        desk.wait_for_timeout(2500)
        self.assertEqual(self.starts(desk), [])

    def test_a_recording_that_does_not_come_leaves_time_to_read(self):
        self.long_box()
        desk = self.desk()
        desk.wait_for_selector("[data-keep='mr:cue:cue:sound:sound:sound-crash01']")
        desk.evaluate("() => { AudioContext.prototype.decodeAudioData = () => Promise.reject(new Error('bad')); }")
        desk.click("[data-keep='mr:play']")
        desk.click("[data-keep='mr:next']")
        desk.wait_for_timeout(2600)
        said = desk.inner_text(".map-room .lm-say")
        self.assertIn("First", said)

    def test_a_background_goes_with_its_map(self):
        desk = self.desk()
        desk.get_by_role("tab", name="Sound", exact=True).click()
        desk.click("[data-keep='mr:sound:sound-river01']")
        desk.wait_for_function("() => window.began.includes('loop')")
        desk.select_option("[data-keep='mr:which']", "pg-crypt")
        self.assertEqual(desk.evaluate("() => import('./modes/dm/lines.js').then((m) => m.bedsNow())"), [])


if __name__ == "__main__":
    unittest.main()
