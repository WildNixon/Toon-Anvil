"""The stage: four places in a fight with no board. Who stands where, who walks when they attack, and what a phone is sent of it.

    python3 -m unittest tests.test_stage -v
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
from tests.test_fight_menu import setUpModule, tearDownModule  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
SHOTS = os.environ.get("STAGE_SHOTS")


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(500)
        page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))


def js(body):
    """Run `body` with core/arena.js as `m` and the fight of the examples as base(): what it returns."""
    code = (f"const m = await import({json.dumps((ROOT / 'app/core/arena.js').as_uri())});"
            "const base = () => [{id:'borin',at:30,on:[]},{id:'mira',at:30,on:[]},{id:'cass',at:0,on:[]},{id:'wen',at:0,on:[]},"
            "{id:'w1',side:'enemy',at:60,on:[]},{id:'w2',side:'enemy',at:60,on:[]},{id:'gob',side:'enemy',at:90,on:[]}];"
            "const of = (rows, id) => rows.find((c) => c.id === id); const feet = (rows, a, b) => m.feet(of(rows, a), of(rows, b));"
            f"console.log(JSON.stringify((() => {{ {body} }})() ?? null));")
    got = subprocess.run([NODE, "--input-type=module", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if got.returncode:
        raise AssertionError(got.stderr[-1500:])
    return json.loads(got.stdout.splitlines()[-1])


@unittest.skipUnless(NODE, "node is not installed")
class Rules(unittest.TestCase):
    """Borin and Mira in front at 30 feet, Cass and Wen in back at 0, two wolves at 60 and a goblin at 90."""

    def test_feet_between_people(self):
        self.assertEqual(js("const r = base(); return [feet(r,'cass','wen'), feet(r,'mira','wen'), feet(r,'borin','w1'), feet(r,'wen','w1'), feet(r,'wen','gob')];"), [5, 30, 30, 60, 90])
        self.assertTrue(js("const r = base(); return r.every((a) => r.every((b) => a === b || m.feet(a, b) === m.feet(b, a)));"), "the same both ways")
        self.assertEqual(js("return [5, 10, 11, 30, 31, 60, 61].map(m.farWord);"), ["close", "close", "near", "near", "far", "far", "very far"])

    def test_a_strike_walks_them_there(self):
        self.assertEqual(js("return m.melee(base(), 'w1', 'borin', 20);")["short"], 5)
        for speed in (25, 30, 40):
            got = js(f"const x = m.melee(base(), 'w1', 'borin', {speed}); return [x.ok, x.walked, of(x.rows,'w1').at, of(x.rows,'w1').on, of(x.rows,'borin').on, feet(x.rows,'w1','mira')];")
            self.assertEqual(got, [True, 25, 35, ["borin"], ["w1"], 10], speed)
        self.assertEqual(js("return m.melee(base(), 'w2', 'wen', 40).short;"), 15)
        for speed in (60, 80):
            got = js(f"const x = m.melee(base(), 'w2', 'wen', {speed}); return [of(x.rows,'w2').at, feet(x.rows,'w2','wen'), feet(x.rows,'w2','cass')];")
            self.assertEqual(got, [5, 5, 10], speed)
        got = js("const x = m.melee(m.melee(base(), 'w2', 'wen', 60).rows, 'mira', 'w2', 30); return [x.walked, of(x.rows,'mira').at, of(x.rows,'w2').on];")
        self.assertEqual(got, [20, 10, ["wen", "mira"]])

    def test_who_is_close_to_whom(self):
        got = js("const a = m.melee(base(), 'w1', 'borin', 40).rows; return of(m.melee(a, 'w2', 'borin', 40).rows, 'borin').on;")
        self.assertEqual(got, ["w1", "w2"], "two on one")
        got = js("const a = m.melee(base(), 'w1', 'borin', 40).rows; const x = m.melee(a, 'borin', 'w2', 30); return [x.walked, of(x.rows,'w1').on, of(x.rows,'borin').on];")
        self.assertEqual(got, [25, [], ["w2"]], "whoever walks off leaves the one they fought")
        got = js("const a = m.melee(base(), 'w1', 'borin', 40).rows; const x = m.melee(a, 'mira', 'w1', 30, 10); return [x.ok, x.walked, of(x.rows,'mira').on, of(x.rows,'w1').on];")
        self.assertEqual(got, [True, 0, [], ["borin"]], "a reach of 10 feet strikes past a friend and is not close")
        got = js("const a = m.melee(base(), 'w1', 'borin', 40).rows.map((c) => (c.id === 'w1' ? { ...c, hp: 0 } : c)); return m.tidy(a).map((c) => c.on);")
        self.assertEqual(got, [[]] * 7, "nobody names one who fell")
        self.assertTrue(js("const r = base(); return m.tidy(r).every((c, i) => c === r[i]);"), "and nothing else is touched")

    def test_a_shot_steps_up_as_far_as_it_must(self):
        got = js("const r = base(); const g = of(r,'gob'), w = of(r,'wen'), c = of(r,'cass'), w1 = of(r,'w1'), mi = of(r,'mira');"
                 "return [m.shot(g, w, 30, 80, 320), m.shot(g, w, 0, 80, 320), m.shot(c, w1, 30, 20, 60), m.shot(c, w1, 40, 20, 60), m.shot(mi, w, 30, 60)];")
        self.assertEqual(got, [{"how": "yes", "walked": 10}, {"how": "disadvantage", "walked": 0}, {"how": "disadvantage", "walked": 0}, {"how": "yes", "walked": 40}, {"how": "yes", "walked": 0}])
        self.assertEqual(js("const a = m.melee(base(), 'w1', 'borin', 40).rows; return m.shot(of(a,'borin'), of(a,'gob'), 30, 20, 60);"), {"how": "disadvantage", "walked": 0}, "with a foe on them they stay")

    def test_speed_and_blasts(self):
        self.assertEqual(js("return [m.speedNow(30, {dash: 1}), m.speedNow(30, {stand: true}), m.speedNow(30, {rough: true}), m.speedNow(30, {dash: 1, stand: true}), m.speedNow(0, {dash: 1})];"), [60, 15, 15, 45, 0])
        self.assertEqual(js("return [m.blastRoom('sphere', 20), m.blastRoom('cone', 15), m.blastRoom('line', 100), m.blastRoom('cube', 15), m.blastRoom('sphere', 5)];"), [4, 2, 4, 3, 1])

    def test_places_and_the_start(self):
        self.assertEqual(js("return base().map((c) => m.placeOf(c));"), ["your-front", "your-front", "your-back", "your-back", "their-front", "their-front", "their-back"])
        self.assertEqual(js("return [m.placeOf({side:'enemy', at: 5}), m.placeOf({at: 55}), m.placeOf({side:'enemy', at: 45}), m.placeOf({at: 45})];"), ["your-back", "their-front", "their-front", "your-front"])
        got = js("return m.layOut([{id:'a'},{id:'b'},{id:'c',side:'enemy'},{id:'d',side:'enemy'},{id:'e',side:'enemy', at: 77, on: ['a']}], {gap: 60, homes: {b:'back', c:'back', d:'back'}}).map((c) => [c.at, c.on]);")
        self.assertEqual(got, [[30, []], [0, []], [120, []], [120, []], [77, ["a"]]], "who has a place keeps it")
        self.assertEqual(js("return m.layOut([{id:'a'},{id:'c',side:'enemy'}], {homes: {a:'back', c:'back'}}).map((c) => c.at);"), [30, 60], "a side with nobody in front stands in front")
        got = js("const a = m.melee(base(), 'w1', 'borin', 40).rows; const b = m.stand(a, 'w1', 'their-back'); return [of(b,'w1').at, of(b,'w1').on, of(b,'borin').on, m.putBack(b, m.placesOf(a)).map((c) => [c.at, c.on])];")
        self.assertEqual(got[:3], [90, [], []])
        self.assertEqual(got[3], [[30, ["w1"]], [30, []], [0, []], [0, []], [35, ["borin"]], [60, []], [90, []]], "and Undo puts all of it back")

    def test_half_cover(self):
        got = js("const r = base(); const c = (rows, a, b) => m.halfCover(rows, of(rows,a), of(rows,b)); const on = m.melee(r, 'w1', 'borin', 40).rows; const by = m.melee(r, 'w2', 'wen', 80).rows;"
                 "const down = r.map((x) => (['borin','mira'].includes(x.id) ? { ...x, hp: 0 } : x)); const big = (size) => r.map((x) => (x.id === 'gob' ? { ...x, size } : x));"
                 "return [c(r,'gob','wen'), c(r,'cass','gob'), c(r,'gob','borin'), c(r,'cass','w1'), c(down,'gob','wen'), c(by,'w2','wen'), c(big('Large'),'cass','gob'), c(big('Huge'),'cass','gob'), m.halfCover(r, {at: 10}, of(r,'wen'))];")
        self.assertEqual(got, [True, True, False, False, False, False, True, False, False])
        self.assertEqual(js("return [m.coverBonus(true), m.coverBonus(true, 2), m.coverBonus(true, 5), m.coverBonus(true, 0, true), m.coverBonus(true, 2, true), m.coverBonus(false)];"), [2, 2, 5, 0, 0, 0], "the best one counts, and they never add up")

    def test_who_may_strike_in_passing(self):
        got = js("const r = base(); const on = m.melee(r, 'w1', 'borin', 40).rows; const go = (rows, a, b) => m.strikesAt(rows, m.melee(rows, a, b, 200).rows, a);"
                 "return [go(r,'w1','borin'), go(r,'w1','wen'), go(on,'borin','w2'), go(on,'w1','mira'), go(r,'borin','gob'), m.strikesAt(on, m.melee(on,'borin','w2',200).rows, 'borin', () => 60)];")
        self.assertEqual(got, [[], ["borin", "mira"], ["w1"], [], ["w1", "w2"], []], "left or run past, and not one they stay in reach of")

    def test_who_is_in_a_blast(self):
        ball = "{shape:'sphere', ft:20, range:150}"
        got = js(f"const r = base(); const one = m.melee(r, 'w1', 'borin', 40).rows; const both = r.map((c) => (['w1','w2'].includes(c.id) ? {{...c, at: 5}} : c)).filter((c) => c.id !== 'gob');"
                 f"const b = (rows) => {{ const x = m.bestSpot(rows, of(rows,'wen'), {ball}); return [x.foes.slice().sort(), x.friends]; }};"
                 f"return [b(r), b(one), m.inBlast(one, of(one,'wen'), {ball}, 35), b(both)[1].length, m.bestSpot(r, of(r,'wen'), {{...{ball}, range: 20}})];")
        self.assertEqual(got[0], [["gob", "w1", "w2"], []])
        self.assertEqual(got[1][1], [], "nobody of theirs is in the best of it")
        self.assertEqual(len(got[1][0]), 2)
        self.assertEqual(got[2]["friends"], ["borin", "mira"])
        self.assertEqual(got[3], 2, "no clean place: the two friends are named")
        self.assertIsNone(got[4])
        got = js("const r = base().map((c) => (c.id === 'w1' ? {...c, at: 5} : c)); const me = of(r,'wen'); return [m.bestSpot(r, me, {shape:'cone', ft:15}), m.inBlast(r, me, {shape:'line', ft:100}, 90).friends];")
        self.assertEqual(got, [{"spot": 5, "foes": ["w1"], "friends": []}, ["borin", "mira"]])

    def test_an_attack_from_where_they_stand(self):
        bow = "{range: 80, long: 320, ranged: true}"
        got = js(f"const r = base(); const on = m.melee(r, 'w1', 'borin', 40).rows; const say = (x) => x && [x.way, x.walked, x.short, x.far, x.held, x.half, x.near];"
                 f"return [m.aimAt(r,'gob','wen',{bow},30), m.aimAt(r,'gob','wen',{bow},0), m.aimAt(on,'borin','gob',{bow},30), m.aimAt(on,'borin','gob',{bow},30,() => false), m.aimAt(r,'w1','borin',{{reach:5}},20),"
                 " m.aimAt(r,'cass','w1',{reach:5, range:20, long:60},30), m.aimAt(r,'cass','gob',{range:30},30), m.aimAt(r,'cass','gob',{},30)].map(say);")
        self.assertEqual(got, [["shot", 10, 0, False, False, True, False], ["shot", 0, 0, True, False, True, False], ["shot", 0, 0, False, True, True, False], ["shot", 0, 0, False, False, True, False],
                               ["melee", 25, 5, False, False, False, True], ["shot", 0, 0, True, False, False, False], ["shot", 60, 30, False, False, False, False], None])

    def test_a_blow_that_a_spell_strikes_beside_the_target(self):
        got = js("const r = base(); const on = m.melee(r, 'w1', 'borin', 40).rows; const far = m.spellReach({ range: '60 feet', text: 'Make a melee spell attack against a creature within 5 feet of the blade.' });"
                 "const x = m.aimAt(on, 'borin', 'gob', far, 0); return [x.held, x.half, x.near, m.spellReach({ range: '60 feet', text: 'Make a ranged spell attack.' }), m.spellReach({ range: 'Touch', text: 'Make a melee spell attack.' }), m.spellReach({ range: 'Self' }), m.spellReach(null)];")
        self.assertEqual(got, [False, False, True, {"range": 60, "ranged": True}, {"reach": 5}, None, None])

    def test_leaving_a_longer_reach_is_leaving_it(self):
        go = "const r = [{id:'big',side:'enemy',hp:9,at:60,on:[]},{id:'me',side:'ally',hp:9,at:%d,on:[]}]; return m.strikesAt(r, r.map((c) => (c.id === 'me' ? {...c, at:10} : c)), 'me', () => %d);"
        self.assertEqual([js(go % x) for x in ((50, 10), (45, 10), (50, 5))], [["big"], [], []])

    def test_areas_and_what_spares_them_are_read_from_words(self):
        self.assertEqual(js("return [m.areaIn('each creature in a 30-foot Cone.'), m.areaIn('each creature in a 60-foot-long, 5-foot-wide Line.'), m.areaIn('a 10-foot-radius Sphere centered on a point within 30 feet'), m.areaIn('a 20-foot-radius Sphere', 150),"
                            " m.areaIn('in a 15-foot Cube originating from you. A boom is heard within 300 feet'), m.areaIn('one creature')];"),
                         [{"shape": "cone", "ft": 30, "range": None}, {"shape": "line", "ft": 60, "range": None}, {"shape": "sphere", "ft": 10, "range": 30}, {"shape": "sphere", "ft": 20, "range": 150}, {"shape": "cube", "ft": 15, "range": None}, None])
        got = js("const t = [\"Your ranged attacks with weapons ignore Half Cover. Being within 5 feet of an enemy doesn't impose Disadvantage on your attack rolls with Crossbows.\"]; return [m.sparedBy(t,'Longbow'), m.sparedBy(t,'Light Crossbow'), m.sparedBy(t,null), m.sparedBy([],'Longbow')];")
        no = {"close": False, "long": False, "cover": False}
        self.assertEqual(got, [{**no, "cover": True}, {**no, "cover": True, "close": True}, no, no])

    def test_the_numbers_are_read_from_the_book(self):
        self.assertEqual(js("return m.speedsOf('40 ft., Fly 80 ft. (hover), Swim 40 ft.');"), {"walk": 40, "fly": 80, "swim": 40})
        self.assertEqual(js("return [m.speedIn(m.speedsOf('0 ft., Swim 40 ft.')), m.speedIn(m.speedsOf('30 ft., Swim 60 ft.'), 'water'), m.speedIn(m.speedsOf('fast')), m.speedIn(m.speedsOf('5 ft., Fly 30 ft.'))];"), [40, 60, None, 5])
        self.assertEqual(js("return [m.reachOf('_Melee Attack Roll:_ +7, reach 10 ft.'), m.reachOf('_Ranged Attack Roll:_ +4, range 80/320 ft.'), m.reachOf('_Melee or Ranged Attack Roll:_ +4, reach 5 ft. or range 20/60 ft.'), m.reachOf('It roars.')];"),
                         [{"reach": 10}, {"range": 80, "long": 320}, {"reach": 5, "range": 20, "long": 60}, {}])
        self.assertEqual(js("return [m.weaponReach({properties: 'Finesse, Light, Thrown (Range 20/60)'}), m.weaponReach({properties: 'Heavy, Reach, Two-Handed'}), m.weaponReach({properties: 'Ammunition (Range 150/600; Arrow)', ranged: true})];"),
                         [{"reach": 5, "range": 20, "long": 60, "ranged": False}, {"reach": 10, "ranged": False}, {"reach": 5, "range": 150, "long": 600, "ranged": True}])
        self.assertEqual(js("return [m.spellFeet('60 feet'), m.spellFeet('Touch'), m.spellFeet('Self (15-foot cone)'), m.spellFeet('Sight') > 1e9, m.spellFeet('1 mile') > 1e9];"), [60, 5, None, True, True])

    def test_every_monster_and_spell_of_the_book_is_read(self):
        monsters = json.loads((ROOT / "app/data/compendium/monsters.json").read_text(encoding="utf-8"))
        monsters = monsters if isinstance(monsters, list) else next(v for v in monsters.values() if isinstance(v, list))
        spells = json.loads((ROOT / "app/data/compendium/spells.json").read_text(encoding="utf-8"))
        spells = spells if isinstance(spells, list) else next(v for v in spells.values() if isinstance(v, list))
        code = (f"const m = await import({json.dumps((ROOT / 'app/core/arena.js').as_uri())}); const f = await import({json.dumps((ROOT / 'app/core/fight.js').as_uri())});"
                "let text = ''; for await (const c of process.stdin) text += c; const { monsters, spells } = JSON.parse(text);"
                "const slow = monsters.filter((x) => m.speedIn(m.speedsOf(x.speed)) === null).map((x) => x.name);"
                "const blind = monsters.flatMap((x) => f.readActions(x).filter((a) => a.kind === 'attack' && !Object.keys(m.reachOf(a.text)).length).map((a) => `${x.name}: ${a.name}`));"
                "const odd = spells.filter((s) => { const ft = m.spellFeet(s.range); return ft !== null && !(ft > 0); }).map((s) => s.name);"
                "console.log(JSON.stringify({ slow, blind, odd, n: [monsters.length, spells.length] }));")
        got = subprocess.run([NODE, "--input-type=module", "-e", code], input=json.dumps({"monsters": monsters, "spells": spells}), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1200:])
        out = json.loads(got.stdout.splitlines()[-1])
        self.assertGreater(min(out["n"]), 300)
        self.assertEqual((out["slow"], out["blind"], out["odd"]), ([], [], []))


@unittest.skipUnless(NODE, "node is not installed")
class Counts(unittest.TestCase):
    """What distance does outside the stage itself: to a save, to the chances on a phone, and to who wins."""

    def run_js(self, body):
        code = f"const at = (f) => import({json.dumps((ROOT / 'app').as_uri())} + '/' + f); const fs = await import('node:fs'); const data = (f) => JSON.parse(fs.readFileSync({json.dumps(str(ROOT / 'app/data'))} + '/' + f, 'utf8')); console.log(JSON.stringify(await (async () => {{ {body} }})()));"
        got = subprocess.run([NODE, "--input-type=module", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_half_cover_is_two_more_on_a_dexterity_save_and_no_other(self):
        got = self.run_js("const f = await at('core/fight.js'); const go = (ability, cover) => { const c = f.newCall({ ability, dc: 15, targets: ['a', 'b'], cover }); for (const id of ['a', 'b']) f.answerCall(c, id, { total: 13, nat: 10, by: 'player' });"
                          "return ['a', 'b'].map((id) => [c.answers[id].total, c.answers[id].pass, c.answers[id].why ?? null]); }; return [go('dex', ['a']), go('con', ['a']), go('dex', null)];")
        plain = [13, False, None]
        self.assertEqual(got, [[[15, True, "Half Cover +2"], plain], [plain, plain], [plain, plain]])

    def test_the_chance_at_a_foe_in_a_cover_the_dm_said_counts_one_cover(self):
        got = self.run_js("const o = await at('core/foeodds.js'); const f = await at('core/forecast.js'); const toHit = { mod: 7, critFrom: 20, dice: [] }; const far = f.behindCover(toHit);"
                          "const odds = (has) => o.oddsFor([{ hits: [toHit, far, { mod: 5, critFrom: 20, dice: [] }], saves: [] }], { show: 'numbers', rows: [{ id: 'f', kind: 'monster' }], statOf: () => null, modOf: () => 0, acOf: () => 17, hasCover: () => has, lain: () => null, inAura: [], naturals: false }).sheets[0];"
                          "return [false, true].map((has) => { const s = odds(has); return [s[f.blowKey(toHit)].need, s[f.blowKey(far)].need, s['hit 5 20 0'].need]; });")
        self.assertEqual(got, [[10, 12, 12], [10, 10, 12]])

    def test_the_chances_have_an_answer_behind_cover_on_the_stage_only(self):
        got = self.run_js("const o = await at('core/foeodds.js'); const d = { attacks: [{ name: 'Bow', attackBonus: 5, damage: '1d8', damageBonus: 3, ranged: true }], advantages: [], disadvantages: [], features: [] };"
                          "const mods = (cover) => [...new Set(o.blowsOf(d, { cover }).hits.map((h) => h.mod))]; return [mods(false), mods(true)];")
        self.assertEqual(got, [[5], [5, 3]])

    def test_the_fights_of_the_written_campaign_stay_within_five_points(self):
        """The same fights and dice with the places and without: what the plan asks of this step."""
        got = self.run_js("const d = await at('sim/distance.js'); const list = (x) => (Array.isArray(x) ? x : Object.values(x).find(Array.isArray));"
                          "const rows = d.measure({ monsters: list(data('compendium/monsters.json')), campaign: data('test-campaign.json'), book: { spells: list(data('compendium/spells.json')), mechanics: data('spell-mechanics.json').mechanics }, seeds: 60 });"
                          "return ['off', 'on'].map((k) => rows.reduce((n, r) => n + r[k].won, 0) / rows.length);")
        self.assertGreater(min(got), 60, "the fights are played, and mostly won")
        self.assertLess(abs(got[1] - got[0]), 5)


def staged(started=True, **more):
    """Kim in front and Bo in back, an ogre and three goblins in front of them and an archer behind."""
    pcs = [{"id": f"p{i}", "name": name, "side": "ally", "kind": "pc", "characterId": cid, "ac": 15, "hp": 28, "hpMax": 28, "init": 18 - i, "conditions": [], "at": at, "on": [], "walked": 0}
           for i, (cid, name, at) in enumerate((("kim", "Kim Ironhand", 30), ("bo", "Bo Reed", 0)))]
    foes = [{"id": fid, "name": name, "side": "enemy", "kind": "monster", "hp": 7, "hpMax": 7, "init": 9 - i, "conditions": [], "at": at, "on": [], "walked": 15}
            for i, (fid, name, at) in enumerate((("o1", "Ogre", 60), ("g1", "Goblin 1", 60), ("g2", "Goblin 2", 60), ("g3", "Goblin 3", 60), ("a1", "Archer", 90)))]
    return {"id": "current", "name": "F", "fightId": "f-1", "started": started, "round": 1 if started else 0, "turn": 0, "edit": 3, "by": "x", "combatants": [*pcs, *foes],
            "arena": {"on": True, "gap": 30}, "arenaDm": {"moves": [{"id": "m1", "words": "Ogre walks 25 feet to Kim Ironhand.", "before": {}}], "heard": [], "since": 0}, **more}


class Sent(room.Room):
    """What a player is sent of it: tools/table.py has the last word."""

    def put(self, **more):
        res = self.request("PUT", "/api/encounters/current", staged(**more), token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def got(self):
        res = self.request("GET", "/api/encounters/current", token=self.kim)
        self.assertEqual(res.status, 200, res.body)
        return res.body

    def test_no_place_before_initiative(self):
        self.put(started=False)
        got = self.got()
        self.assertEqual([c["name"] for c in got["combatants"]], ["Kim Ironhand", "Bo Reed"])
        text = json.dumps(got)
        for secret in ('"at"', '"on"', '"walked"', "arena", "Ogre", "gap"):
            self.assertNotIn(secret, text)

    def test_places_after_it_and_nothing_of_the_dms(self):
        fight = staged()
        fight["combatants"][2]["size"] = "Large"
        self.assertEqual(self.request("PUT", "/api/encounters/current", fight, token=self.dm).status, 200)
        got = self.got()
        rows = {c["id"]: c for c in got["combatants"]}
        self.assertEqual((rows["o1"]["size"], "size" in rows["g1"]), ("Large", False), "how big it is, which decides who it hides")
        self.assertEqual({k: rows[k]["at"] for k in rows}, {"p0": 30, "p1": 0, "o1": 60, "g1": 60, "g2": 60, "g3": 60, "a1": 90})
        self.assertEqual(got["arena"], {"on": True, "gap": 30})
        self.assertNotIn("arenaDm", got)
        self.assertNotIn("walks 25", json.dumps(got))
        for fid in ("o1", "g1", "a1"):
            self.assertNotIn("walked", rows[fid], "how far a foe walked says its speed")
            self.assertEqual(rows[fid]["on"], [])
        self.assertEqual(rows["p0"]["walked"], 0)
        # A foe that is somebody's sheet is a foe: Bo sees how far Kim walked no more than how far the ogre did.
        bo = {c["id"]: c for c in self.request("GET", "/api/encounters/current", token=self.bo).body["combatants"]}
        self.assertNotIn("walked", bo["p0"])
        self.assertEqual((bo["p1"]["walked"], bo["p0"]["at"]), (0, 30))
        dm = self.request("GET", "/api/encounters/current", token=self.dm).body
        self.assertEqual(dm["arenaDm"]["moves"][0]["words"], "Ogre walks 25 feet to Kim Ironhand.")
        self.assertEqual(dm["combatants"][2]["walked"], 15)


    def test_an_aim_is_said_of_ones_own_hero_only(self):
        self.put()
        line = {"type": "attack", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "a1"}}
        for n, (cid, aim, kept) in enumerate((("kim", "a1", "a1"), ("bo", "a1", None), ("kim", ["a1"], None), ("kim", "a" * 65, None))):
            sent = {**line, "id": f"ev-aim-{n}", "characterId": cid, "payload": {**line["payload"], "aim": aim}}
            self.assertEqual(self.request("POST", "/api/events", sent, token=self.kim).status, 200)
            got = self.request("GET", "/api/events?type=attack&limit=20", token=self.dm).body
            got = [e for e in (got if isinstance(got, list) else got.get("events", [])) if e.get("id") == f"ev-aim-{n}"]
            self.assertEqual([(e["characterId"], e["payload"].get("aim"), e["payload"]["weapon"]) for e in got], [(cid, kept, "Unarmed Strike")], "the line is kept, with or without its aim")


class Phone(Sent):
    def aimed(self):
        res = self.request("GET", "/api/events?type=attack&limit=5", token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        lines = res.body if isinstance(res.body, list) else res.body.get("events", [])
        return [(e["payload"].get("weapon"), e["payload"].get("aim")) for e in lines if e.get("type") == "attack"]

    def test_four_places_on_a_small_phone(self):
        page = self.phone("now", size=(360, 640))
        self.put()
        self.in_room(page)
        page.wait_for_selector(".scene.is-stage")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        names = page.locator(".stage-place").evaluate_all("(all) => all.map((p) => [p.getAttribute('aria-label'), [...p.querySelectorAll('.room-one')].map((b) => b.getAttribute('aria-label').split(',')[0])])")
        self.assertEqual([n for n, _ in names], ["Their back", "Their front", "Your front", "Your back"])
        self.assertEqual(names[0][1], ["Archer"])
        self.assertEqual(len(names[1][1]), 2, "three fit a place: with four, two and a number")
        self.assertEqual((names[2][1], names[3][1]), (["Kim Ironhand"], ["Bo Reed"]))
        more = page.locator(".stage-more")
        self.assertEqual(more.inner_text(), "+2")
        self.assertIn("2 more in their front: ", more.get_attribute("aria-label"))
        # Nothing runs off the side, every place has room for a face, and End turn is still in sight.
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        for box in page.locator(".stage-place").evaluate_all("(all) => all.map((p) => p.getBoundingClientRect().width)"):
            self.assertGreaterEqual(box, 76)
        for sel in (".scene .room-one", ".stage-more"):
            for b in page.locator(sel).evaluate_all("(all) => all.map((p) => { const r = p.getBoundingClientRect(), s = p.closest('.scene').getBoundingClientRect(); return [r.top >= s.top - 1, r.bottom <= s.bottom + 1, r.width]; })"):
                self.assertEqual(b[:2], [True, True], sel)
                self.assertGreaterEqual(b[2], 44, sel)
        end = page.locator(".end-turn").bounding_box()
        self.assertLessEqual(end["y"] + end["height"], 640)
        shot(page, "phone-stage")
        # The crowd opens on a tap and closes again.
        page.evaluate("() => document.querySelector('.stage-more').click()")
        self.until(page, "() => document.querySelectorAll('.is-their-front .room-one').length === 4")
        shot(page, "phone-crowd")
        self.assertEqual(page.locator(".stage-more").inner_text(), "Fewer")
        page.evaluate("() => document.querySelector('.stage-more').click()")
        self.until(page, "() => document.querySelectorAll('.is-their-front .room-one').length === 2")

    def test_a_tap_says_how_far_and_the_attack_says_whom(self):
        page = self.phone("now")
        self.put()
        self.in_room(page)
        page.wait_for_selector(".scene.is-stage")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        page.evaluate("() => document.querySelector(\".room-one[data-keep='room:a1']\").click()")
        self.shows(page, "60 feet from you, far.", ".room-closer")
        self.assertIn("aimed at", page.locator(".room-one[data-keep='room:a1']").get_attribute("aria-label"))
        page.evaluate("() => document.querySelector(\".room-one[data-keep='room:p1']\").click()")
        self.shows(page, "About 30 feet from you, near.", ".room-closer")
        page.evaluate("() => document.querySelector(\".room-one[data-keep='room:p1']\").click()")
        page.click(".f-cmd:has-text('Unarmed Strike')")
        page.wait_for_timeout(300)
        page.click("[data-keep='ready:go']")
        self.shows(page, "Unarmed Strike", "#rollcards")
        self.came(lambda: self.aimed()[-1:], [("Unarmed Strike", "a1")])

    def test_an_attack_at_nobody_asks_at_whom(self):
        page = self.phone("now", size=(360, 640))
        self.put()
        self.in_room(page)
        page.wait_for_selector(".scene.is-stage")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        page.click(".f-cmd:has-text('Unarmed Strike')")
        page.wait_for_selector(".at-whom")
        self.assertEqual(page.locator(".at-whom button").count(), 5)
        shot(page, "phone-whom")
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        go = page.locator("[data-keep='ready:go']").bounding_box()
        self.assertLessEqual(go["y"] + go["height"], 640)
        page.click(".at-whom button:has-text('Archer')")
        self.until(page, "() => !document.querySelector('.at-whom')")
        page.wait_for_timeout(300)
        page.click("[data-keep='ready:go']")
        self.came(lambda: self.aimed()[-1:], [("Unarmed Strike", "a1")])

    def stands(self, page, **rows):
        """The fight with some of them elsewhere, by id: {at, on, conditions, size}."""
        fight = staged()
        for c in fight["combatants"]:
            c.update(rows.get(c["id"], {}))
        self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "edit": 9}, token=self.dm).status, 200)
        self.in_room(page)
        page.wait_for_selector(".scene.is-stage")
        self.until(page, "() => !document.querySelector('.moment-fight')")

    def tap(self, page, who):
        page.evaluate("(id) => document.querySelector(`.room-one[data-keep='room:${id}']`).click()", who)

    def test_the_place_counts_in_the_players_roll_and_they_can_take_it_off(self):
        page = self.phone("now")
        # A foe that lies on the ground, and is struck from beside it: Advantage.
        self.stands(page, p0={"at": 55, "on": ["o1"]}, o1={"on": ["p0"], "conditions": ["Prone"]})
        self.tap(page, "o1")
        self.until(page, "() => [...document.querySelectorAll('.f-cmd')].some((b) => /Unarmed Strike/.test(b.innerText) && /reaches/.test(b.innerText))")
        self.assertIn("A foe is on you: Disadvantage on ranged attacks.", page.locator(".room-closer").inner_text())
        page.click(".f-cmd:has-text('Unarmed Strike')")
        self.until(page, "() => document.querySelector('.f-cast')?.innerText.includes('Advantage: Ogre is Prone')")
        shot(page, "phone-place")
        page.click("[data-keep='ready:change']")
        page.wait_for_selector(".action-sheet [aria-label='Where you stand']")
        page.evaluate("() => document.querySelector(\".action-sheet [aria-label='Where you stand']\").click()")
        self.until(page, "() => !document.querySelector('.f-cast').innerText.includes('Prone')")
        page.evaluate("() => document.querySelector(\".action-sheet [aria-label='Where you stand']\").click()")
        self.until(page, "() => document.querySelector('.f-cast').innerText.includes('Prone')")
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        page.wait_for_timeout(300)            # a second tap within 250 ms of the first is a thumb that bounced
        page.click("[data-keep='ready:go']")
        self.shows(page, "Unarmed Strike", "#rollcards")
        self.assertEqual(page.crashed, [])

    def test_the_aim_is_read_from_the_fight_as_it_is(self):
        page = self.phone("now")
        edge = "async () => { const s = await import('/modes/fight/stage.js'); const e = s.edgeOf({ far: { range: 20, long: 200, ranged: true }, what: 'Bow' }); return [e && e.words, Boolean(s.counts())]; }"
        self.stands(page, p0={"at": 0}, a1={"at": 90})
        self.tap(page, "a1")
        page.wait_for_selector(".room-closer")
        self.assertEqual(page.evaluate(edge), ["long range", True])
        # Another page is open, and the foe walks up: what was drawn last is not what counts.
        page.evaluate("async () => { (await import('/app.js')).go('sheet'); }")
        fight = staged()
        for c in fight["combatants"]:
            c.update({"p0": {"at": 0}, "a1": {"at": 10}}.get(c["id"], {}))
        self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "edit": 10}, token=self.dm).status, 200)
        self.until(page, "async () => { const l = await import('/ui/components/liveside.js'); return l.liveRecord()?.combatants.find((c) => c.id === 'a1')?.at === 10; }")
        self.assertEqual(page.evaluate(edge), [None, True])
        # The fight is over: nothing of it is left in a roll.
        self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "started": False, "edit": 11}, token=self.dm).status, 200)
        self.until(page, "async () => !(await import('/ui/components/liveside.js')).liveRecord()?.started")
        self.assertEqual(page.evaluate(edge), [None, False])
        self.assertEqual(page.crashed, [])

    def test_a_swing_in_another_turn_is_from_where_the_foe_was(self):
        page = self.phone("now")
        self.stands(page, p0={"at": 0, "on": ["o1"]}, o1={"at": 5, "on": ["p0"]}, a1={"at": 90})
        self.tap(page, "a1")
        knife = "async () => { const s = await import('/modes/fight/stage.js'); return s.edgeOf({ far: { reach: 5, range: 20, long: 60 }, what: 'Dagger' })?.words || ''; }"
        self.assertEqual(page.evaluate(knife), "long range, a foe is on you")
        fight = staged()
        for c in fight["combatants"]:
            c.update({"p0": {"at": 0, "on": ["o1"]}, "o1": {"at": 5, "on": ["p0"]}, "a1": {"at": 90}}.get(c["id"], {}))
        other = next(i for i, c in enumerate(fight["combatants"]) if c["id"] != "p0")
        self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "turn": other, "edit": 10}, token=self.dm).status, 200)
        self.until(page, "async (n) => (await import('/ui/components/liveside.js')).liveRecord()?.turn === n", other)
        self.assertEqual(page.evaluate(knife), "")

    def test_a_phone_says_cover_and_how_short_an_attack_is(self):
        page = self.phone("now")
        self.stands(page, p0={"at": 0}, p1={"at": 30})
        self.tap(page, "a1")
        self.shows(page, "Half cover from here, +2 to its AC", ".room-closer")
        self.until(page, "() => [...document.querySelectorAll('.f-cmd')].some((b) => b.innerText.includes('55 feet short'))")
        shot(page, "phone-cover")
        # It is as big as a house: those in front of it hide nothing. Nothing else of it is told.
        self.stands(page, p0={"at": 0}, p1={"at": 30}, a1={"size": "Huge"})
        self.until(page, "() => !document.querySelector('.room-closer').innerText.includes('Half cover')")
        # What falls short can be rolled all the same.
        page.click(".f-cmd:has-text('Unarmed Strike')")
        page.wait_for_timeout(300)
        page.click("[data-keep='ready:go']")
        self.came(lambda: self.aimed()[-1:], [("Unarmed Strike", "a1")])
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(page.crashed, [])

    def test_with_the_switch_off_it_is_the_room_of_before(self):
        page = self.phone("now")
        self.put(arena={"on": False, "gap": 30})
        self.in_room(page)
        page.wait_for_selector(".scene .room-one")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.assertEqual(page.locator(".scene.is-stage, .stage-place").count(), 0)
        self.assertEqual(page.locator(".scene-side").count(), 2)
        page.evaluate("() => document.querySelector(\".room-one[data-keep='room:a1']\").click()")
        self.shows(page, "Archer", ".room-closer")
        self.assertNotIn("feet from you", page.locator(".room-closer").inner_text())
        page.click(".f-cmd:has-text('Unarmed Strike')")
        page.wait_for_timeout(300)
        page.click("[data-keep='ready:go']")
        self.shows(page, "Unarmed Strike", "#rollcards")
        # Nobody walks, and the DM's page still knows whose Armor Class it is rolled against.
        self.came(lambda: self.aimed()[-1:], [("Unarmed Strike", "a1")])

    def test_a_wide_screen_has_the_places_as_lists(self):
        page = self.phone("now", size=(1300, 900))
        self.put()
        self.until(page, "() => location.hash === '#fight' && document.querySelector('.stage-strip')")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        got = page.locator(".stage-lane").evaluate_all("(all) => all.map((p) => [p.querySelector('h4').innerText, [...p.querySelectorAll('.stage-one')].map((b) => b.innerText)])")
        self.assertEqual(got, [["Their back", ["Archer"]], ["Their front", ["Ogre", "Goblin 1", "Goblin 2", "Goblin 3"]], ["Your front", ["Kim Ironhand"]], ["Your back", ["Bo Reed"]]])
        page.evaluate("() => document.querySelector(\"[data-keep='stage:g2']\").click()")
        self.shows(page, "30 feet from you, near.", ".room-closer")
        self.assertEqual(page.locator("[data-keep='stage:g2']").get_attribute("aria-pressed"), "true")
        shot(page, "wide-stage")


PRESS = "(sel) => document.querySelector(sel).click()"


class Desk(menu.Fight):
    """The DM's lanes: the switch, a foe that walks up, a hero moved by their own attack, by hand, and Undo."""

    def rows(self):
        return {c["id"]: c for c in self.disk("encounters", "current")["combatants"]}

    def on_stage(self, **more):
        page = self.fight(**more)
        self.assertEqual(page.locator(".lanes").count(), 0, "it starts off")
        page.evaluate(PRESS, "[data-keep='stage:switch']")
        page.wait_for_selector(".lanes")
        self.came(lambda: self.disk("encounters", "current").get("arena"), {"on": True, "gap": 30})
        return page

    def lanes(self, page):
        return dict(page.locator(".lane").evaluate_all("(all) => all.map((p) => [p.getAttribute('aria-label'), [...p.querySelectorAll('.combatant [data-who]')].map((b) => b.innerText.replace(' (down)', ''))])"))

    def attack(self, page, who, row, target, what):
        page.click(f".combatant:has(.c-who:has-text('{who}')) .c-ac")
        self.picked(page, who)
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] button')].find((b) => /^(Choose a target|At )/.test(b.innerText)).click()")
        page.click(f".action-sheet button:has-text('{target}')")
        self.until(page, "(t) => [...document.querySelectorAll('[data-fight-bar] button')].some((b) => b.innerText.startsWith('At ' + t))", target)
        page.evaluate("(w) => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes(w)).click()", what)

    def test_the_switch_gives_everybody_a_place(self):
        page = self.on_stage()
        self.assertEqual(self.lanes(page), {"Their back": [], "Their front": ["Goblin Warrior 1", "Goblin Warrior 2", "Goblin Warrior 3", "Ogre", "Bandit Captain"],
                                            "Your front": ["Kim Ironhand", "Bo Reed", "Ada Reed"], "Your back": []})
        self.came(lambda: sorted({c.get("at") for c in self.rows().values()}), [30, 60])
        self.assertIn("30 of 30 ft left", page.locator("[data-lane-of='p0']").inner_text(), "whoever is up has their feet counted")
        self.assertIn("40 ft", page.locator("[data-lane-of='f3']").inner_text())
        shot(page, "desk")
        # Farther apart: their lines move, and nobody else.
        page.select_option("[data-keep='stage:gap']", "60")
        self.came(lambda: sorted({c.get("at") for c in self.rows().values()}), [30, 90])
        # Whoever trades blows across the middle moves with them, and Undo has nothing from the old lines.
        self.attack(page, "Ogre", "f3", "Bo Reed", "Greatclub")
        self.came(lambda: (self.rows()["f3"]["at"], self.rows()["p1"]["on"]), (35, ["f3"]))
        self.assertEqual(self.request("POST", "/api/events", {"id": "ev-ada-1", "type": "attack", "fightId": "x1", "characterId": "ada", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f4"}}, token=self.dm).status, 200)
        self.came(lambda: (self.rows()["p2"]["at"], self.rows()["p2"]["on"]), (85, ["f4"]))
        page.select_option("[data-keep='stage:gap']", "30")
        self.came(lambda: [self.rows()[k]["at"] for k in ("p0", "p1", "p2", "f3", "f4", "f0")], [30, 30, 55, 35, 60, 60])
        self.until(page, "() => !document.querySelector('.lanes-last')")
        # A turn taken back after that leaves everybody on the new lines.
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        page.select_option("[data-keep='stage:gap']", "90")
        self.came(lambda: self.rows()["f0"]["at"], 120)
        page.evaluate(PRESS, "[data-keep='fight:back']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 0)
        page.wait_for_timeout(600)
        self.assertEqual([self.rows()[k]["at"] for k in ("f0", "f4", "p2", "p0")], [120, 120, 115, 30])
        page.select_option("[data-keep='stage:gap']", "30")
        self.came(lambda: self.rows()["f0"]["at"], 60)
        # And off again: the places stay in the fight, and the desk is as it was.
        page.evaluate(PRESS, "[data-keep='stage:switch']")
        self.until(page, "() => !document.querySelector('.lanes')")
        self.came(lambda: self.disk("encounters", "current")["arena"]["on"], False)
        self.assertEqual(self.rows()["f0"]["at"], 60)
        self.assertEqual(page.crashed, [])

    def test_a_foe_walks_up_to_whom_it_attacks_and_undo_takes_it_back(self):
        page = self.on_stage()
        self.attack(page, "Ogre", "f3", "Bo Reed", "Greatclub")
        self.until(page, "() => document.querySelector('.lanes-last')")
        self.assertIn("Ogre walks 25 feet to Bo Reed.", page.locator(".lanes-last").inner_text())
        self.came(lambda: (self.rows()["f3"]["at"], self.rows()["f3"]["on"], self.rows()["p1"]["on"], self.rows()["f3"]["walked"]), (35, ["p1"], ["f3"], 25))
        self.assertEqual(self.lanes(page)["Your front"], ["Kim Ironhand", "Bo Reed", "Ada Reed", "Ogre"], "it is drawn where its feet are")
        self.assertIn("on Bo Reed", page.locator("[data-lane-of='f3']").inner_text())
        shot(page, "desk-walked")
        # A second swing at the same hero moves nobody and says nothing new.
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes('Greatclub')).click()")
        page.wait_for_timeout(500)
        self.assertEqual(self.rows()["f3"]["walked"], 25)
        # Javelin at Ada, with Bo on it: it stays where it is.
        page.evaluate(PRESS, "[data-keep='stage:undo']")
        self.came(lambda: (self.rows()["f3"]["at"], self.rows()["f3"]["on"], self.rows()["p1"]["on"], self.rows()["f3"]["walked"]), (60, [], [], 0))
        self.until(page, "() => !document.querySelector('.lanes-last')")
        self.assertEqual(page.crashed, [])

    def test_more_feet_than_it_has_is_said_and_not_stopped(self):
        page = self.on_stage()
        page.select_option("[data-keep='stage:gap']", "60")
        self.came(lambda: self.rows()["f3"]["at"], 90)
        self.attack(page, "Ogre", "f3", "Kim Ironhand", "Greatclub")
        self.until(page, "() => document.querySelector('.lanes-last')")
        self.assertIn("Ogre walks 55 feet to Kim Ironhand. That is 15 feet more than the 40 it had left: a Dash, or yours to say.", page.locator(".lanes-last").inner_text())
        self.came(lambda: (self.rows()["f3"]["at"], self.rows()["f3"]["on"]), (35, ["p0"]))

    def aim_at(self, page, who, target):
        page.click(f".combatant:has(.c-who:has-text('{who}')) .c-hp", position={"x": 2, "y": 2})
        self.picked(page, who)
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] button')].find((b) => /^(Choose a target|At )/.test(b.innerText)).click()")
        page.click(f".action-sheet button:has-text('{target}')")
        self.until(page, "(t) => [...document.querySelectorAll('[data-fight-bar] button')].some((b) => b.innerText.startsWith('At ' + t))", target)

    def set_rows(self, page, **rows):
        """Put people on the line, by id: {at, on, conditions}."""
        page.evaluate("async (all) => { const r = await import('/modes/dm/runner.js'); for (const [id, more] of Object.entries(all)) Object.assign(r.state.combatants.find((c) => c.id === id), more); await r.publish(); }", rows)
        page.evaluate(PRESS, "[data-keep='stage:rough']")
        page.evaluate(PRESS, "[data-keep='stage:rough']")
        self.came(lambda: {k: self.rows()[k]["at"] for k in rows if "at" in rows[k]}, {k: v["at"] for k, v in rows.items() if "at" in v})

    def test_cover_and_a_foe_on_the_shooter_count_in_a_foes_roll(self):
        page = self.on_stage()
        self.set_rows(page, p1={"at": 0}, f0={"at": 90})
        self.aim_at(page, "Goblin Warrior 1", "Bo Reed")
        self.until(page, "() => /Shortbow.*half cover/s.test(document.querySelector('[data-fight-bar] .acts-list').innerText)")
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes('Shortbow')).click()")
        self.until(page, "() => document.querySelector('[data-fight-bar] .swings')?.innerText.includes('AC 13 with half cover')")
        # Kim stands on it: two dice and the worse one, and where they stand is the reason.
        self.set_rows(page, f0={"at": 35, "on": ["p0"]}, p0={"on": ["f0"]})
        self.until(page, "() => document.querySelector('[data-fight-bar] .acts-list').innerText.includes('a foe on it')")
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes('Shortbow')).click()")
        self.until(page, "() => document.querySelector('[data-fight-bar] .swings').innerText.includes('(a foe on Goblin Warrior 1)')")
        # The DM's own choice goes before it.
        page.select_option("[data-keep='edge:f0']", "one")
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes('Shortbow')).click()")
        self.until(page, "() => document.querySelectorAll('[data-fight-bar] .swings li').length === 3")
        self.assertNotIn("a foe on", page.locator("[data-fight-bar] .swings li").last.inner_text())
        shot(page, "desk-cover")
        self.assertEqual(page.crashed, [])

    def test_cover_the_dm_said_and_half_cover_never_add_up(self):
        page = self.on_stage()
        self.set_rows(page, p1={"at": 0}, f0={"at": 90})
        self.aim_at(page, "Goblin Warrior 1", "Bo Reed")
        self.until(page, "() => /Shortbow.*half cover/s.test(document.querySelector('[data-fight-bar] .acts-list').innerText)")
        page.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); const { newAct } = await import('/core/hand.js');
          const c = r.state.combatants.find((x) => x.id === 'p1');
          await r.layOwn({ hero: c.characterId }, { act: newAct(), time: {}, own: { name: 'Cover', says: 'Behind a wall.', group: 'half-cover', amount: 5, rules: [{ type: 'ac_bonus', value: 5 }] } }); }""")
        self.until(page, "() => { const t = document.querySelector('[data-fight-bar] .acts-list').innerText; return t.includes('Shortbow') && !t.includes('half cover'); }")
        page.evaluate("() => [...document.querySelectorAll('[data-fight-bar] .acts-list button')].find((b) => b.innerText.includes('Shortbow')).click()")
        # 11 and 5 more. With both it would be 18.
        self.until(page, "() => document.querySelector('[data-fight-bar] .swings')?.innerText.includes('AC 16')")
        self.assertEqual(page.crashed, [])

    def test_a_strike_in_passing_is_offered_and_the_dm_says(self):
        page = self.on_stage()
        self.set_rows(page, p0={"on": ["f3"], "at": 30}, f3={"at": 35, "on": ["p0"]}, p2={"at": 0})
        # The ogre leaves Kim and runs past Bo, to Ada in back: one offer each.
        self.attack(page, "Ogre", "f3", "Ada Reed", "Greatclub")
        self.until(page, "() => document.querySelectorAll('.passing-call').length === 2")
        said = page.locator(".passing-call").all_inner_texts()
        self.assertIn("Ogre leaves Kim Ironhand.", said[0])
        self.assertIn("Ogre runs past Bo Reed.", said[1])
        shot(page, "desk-passing")
        self.assertFalse(self.rows()["p0"].get("reacted"), "nobody strikes by themselves")
        page.evaluate("() => document.querySelector(\"[aria-label='Kim Ironhand strikes Ogre in passing']\").click()")
        self.came(lambda: self.rows()["p0"].get("reacted"), True)
        page.evaluate("() => document.querySelector(\"[aria-label='No strike by Bo Reed']\").click()")
        self.until(page, "() => !document.querySelector('.passing-call')")
        self.assertFalse(self.rows()["p1"].get("reacted"))
        # The roll Kim's player makes for it walks nobody after the ogre.
        line = {"id": "ev-pass-1", "type": "attack", "fightId": "x1", "characterId": "kim", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f3"}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.came(lambda: "ev-pass-1" in self.disk("encounters", "current")["arenaDm"]["heard"], True)
        self.assertEqual(self.rows()["p0"]["at"], 30)
        self.assertEqual(page.crashed, [])

    def test_a_hero_who_walks_off_gives_a_foe_its_strike(self):
        page = self.on_stage()
        self.set_rows(page, p0={"on": ["f3"], "at": 55}, f3={"on": ["p0"]}, f4={"at": 90})
        line = {"id": "ev-off-1", "type": "attack", "fightId": "x1", "characterId": "kim", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f4"}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.until(page, "() => document.querySelector(\"[aria-label='Ogre strikes Kim Ironhand in passing']\")")
        at = self.rows()["f3"]["at"]
        page.evaluate("() => document.querySelector(\"[aria-label='Ogre strikes Kim Ironhand in passing']\").click()")
        self.until(page, "() => document.querySelector(\"[aria-label='Strikes in passing']\")?.innerText.includes('Greatclub')")
        self.came(lambda: self.rows()["f3"].get("reacted"), True)
        self.assertEqual(self.rows()["f3"]["at"], at, "it strikes from where it stands")
        # Undo takes the walk back, and the offers that came of it.
        page.evaluate(PRESS, "[data-keep='stage:undo']")
        self.came(lambda: self.rows()["p0"]["at"], 55)
        self.assertEqual(page.locator(".passing-call").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_a_strike_that_was_not_rolled_does_not_take_the_next_attack(self):
        page = self.on_stage()
        self.set_rows(page, p0={"on": ["f3"], "at": 30}, f3={"at": 35, "on": ["p0"]}, p2={"at": 0}, f4={"at": 90})
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        self.attack(page, "Ogre", "f3", "Ada Reed", "Greatclub")
        page.wait_for_selector("[aria-label='Kim Ironhand strikes Ogre in passing']")
        page.evaluate("() => document.querySelector(\"[aria-label='Kim Ironhand strikes Ogre in passing']\").click()")
        self.came(lambda: [g["by"] for g in self.disk("encounters", "current")["arenaDm"]["grants"]], ["p0"])
        for n in (2, 3, 5, 6, 7, 0):
            page.evaluate(PRESS, "[data-keep='fight:next']")
            self.came(lambda: self.disk("encounters", "current")["turn"], n)
        line = {"id": "ev-own-1", "type": "attack", "fightId": "x1", "characterId": "kim", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f3"}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.came(lambda: self.rows()["p0"]["on"], ["f3"])
        self.assertEqual(page.crashed, [])

    def test_back_takes_the_offers_and_the_dash_of_that_turn(self):
        page = self.on_stage()
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        self.set_rows(page, p0={"on": ["f3"], "at": 30}, f3={"at": 35, "on": ["p0"]}, p2={"at": 0})
        page.evaluate(PRESS, "[data-keep='stage:dash']")
        self.attack(page, "Ogre", "f3", "Ada Reed", "Greatclub")
        page.wait_for_selector(".passing-call")
        page.evaluate(PRESS, "[data-keep='fight:back']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 0)
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        dm = self.disk("encounters", "current")["arenaDm"]
        self.assertEqual((dm["offers"], dm["dash"], page.locator(".passing-call").count()), ([], None, 0))
        self.assertEqual(page.crashed, [])

    def test_a_blast_has_those_who_stand_in_it(self):
        page = self.on_stage()
        self.set_rows(page, p0={"at": 30}, p1={"at": 30}, p2={"at": 0}, f4={"at": 40})
        ask = "async ([by, text, range]) => { const d = await import('/modes/dm/lanes.js'); const x = d.blast({ by, text, range }); return [x.foes, x.friends, x.ids.filter(x.coverFor)]; }"
        self.assertEqual(page.evaluate(ask, ["f3", "each creature in a 30-foot Cone.", None]), [["p0", "p1"], ["f4"], []])
        self.assertEqual(page.evaluate(ask, ["f3", "each creature in a 5-foot-radius Sphere centered on a point within 90 feet.", None])[1], [])
        # Without a stage nobody is picked from where they stand.
        page.evaluate(PRESS, "[data-keep='stage:switch']")
        self.assertIsNone(page.evaluate("async () => (await import('/modes/dm/lanes.js')).blast({ by: 'f3', text: 'a 30-foot Cone', range: null })"))

    def test_a_heros_blast_is_asked_of_who_stands_in_it(self):
        page = self.on_stage()
        self.set_rows(page, p1={"at": 0}, p2={"at": 55, "on": ["f4"]}, f4={"on": ["p2"]}, f0={"at": 90})
        line = {"id": "ev-ball-1", "type": "spell_cast", "fightId": "x1", "characterId": "bo", "payload": {"spell": "Fireball", "level": 3, "ask": {"spellId": "fireball", "save": "dex", "dc": 14, "half": True, "damage": [{"amount": 20, "type": "fire"}]}}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.until(page, "() => document.querySelector('.cast-call')")
        page.evaluate("() => [...document.querySelectorAll('.cast-call button')].find((b) => b.innerText === 'Ask for the save').click()")
        page.wait_for_selector(".call-burst")
        self.assertIn("20-foot Sphere", page.locator(".call-burst").inner_text())
        page.select_option(".call-burst select", "f4")
        self.until(page, "() => document.querySelector('.call-burst').innerText.includes('Friends inside: Ada Reed.')")
        picked = page.locator(".call-who .pick[aria-pressed='true']").all_inner_texts()
        self.assertIn("Ada Reed", picked)
        self.assertIn("Bandit Captain", picked)
        self.assertNotIn("Bo Reed", picked)
        shot(page, "desk-blast")
        self.assertEqual(page.crashed, [])

    def test_a_dash_and_rough_ground(self):
        page = self.on_stage()
        says = lambda words: self.until(page, "(w) => document.querySelector(\"[data-lane-of='p0']\").innerText.includes(w)", words)
        page.evaluate(PRESS, "[data-keep='stage:dash']")
        says("60 of 60 ft left")
        page.evaluate(PRESS, "[data-keep='stage:rough']")
        says("30 of 30 ft left")
        self.came(lambda: self.disk("encounters", "current")["arena"].get("rough"), True)
        page.evaluate(PRESS, "[data-keep='stage:dash']")
        says("15 of 15 ft left")
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        self.assertEqual(page.crashed, [])

    def test_by_hand_and_the_app_remembers(self):
        page = self.on_stage()
        page.click(".combatant:has-text('Ada Reed') .c-ac")
        self.picked(page, "Ada Reed")
        page.keyboard.press("p")
        page.wait_for_selector(".row-menu")
        self.assertEqual([" ".join(x.split()) for x in page.locator(".row-menu [role=menuitem]").all_inner_texts()[:4]], ["Their back 1", "Their front 2", "Your front here 3", "Your back 4"])
        page.keyboard.press("4")
        self.came(lambda: self.rows()["p2"]["at"], 0)
        self.assertEqual(self.lanes(page)["Your back"], ["Ada Reed"])
        self.assertIn("You put Ada Reed in your back.", page.locator(".lanes-last").inner_text())
        self.assertEqual(json.loads(page.evaluate("() => localStorage.getItem('toon-anvil:stage')"))["homes"], {"pc:ada": "back"})
        # The next fight starts with her there, and with the switch as it was left.
        page.reload()
        self.tab(page, "Combat")
        page.wait_for_selector(".lanes")
        self.assertEqual(page.crashed, [])

    def test_a_players_attack_walks_their_hero_once(self):
        page = self.on_stage()
        line = {"id": "ev-bo-1", "type": "attack", "fightId": "x1", "characterId": "bo", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f4"}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.came(lambda: (self.rows()["p1"]["at"], self.rows()["p1"]["on"], self.rows()["f4"]["on"], self.rows()["p1"]["walked"]), (55, ["f4"], ["p1"], 25))
        self.until(page, "() => document.querySelector('.lanes-last')?.innerText.includes('Bo Reed walks 25 feet to Bandit Captain.')")
        self.assertEqual(self.lanes(page)["Their front"], ["Bo Reed", "Goblin Warrior 1", "Goblin Warrior 2", "Goblin Warrior 3", "Ogre", "Bandit Captain"])
        # An aim at a friend, at nobody, or with no fight to it moves nobody.
        for more in ({"characterId": "kim", "payload": {**line["payload"], "aim": "p2"}}, {"characterId": "kim", "payload": {**line["payload"], "aim": "nobody"}},
                     {"characterId": "kim", "fightId": "another"}, {"characterId": "stranger"}):
            self.assertEqual(self.request("POST", "/api/events", {**line, **more, "id": f"ev-no-{len(json.dumps(more))}"}, token=self.dm).status, 200)
        page.wait_for_timeout(1500)
        self.assertEqual((self.rows()["p0"]["at"], self.rows()["p0"]["on"]), (30, []))
        # The same line twice in one post walks nobody twice. A phone whose clock runs ahead is heard all the same, and once.
        twice = {**line, "id": "ev-kim-2", "characterId": "kim", "payload": {**line["payload"], "aim": "f0"}}
        self.assertEqual(self.request("POST", "/api/events", [twice, twice, {**twice, "id": "ev-ada-3", "ts": "2999-01-01T00:00:00.000Z", "characterId": "ada"}], token=self.dm).status, 200)
        self.came(lambda: (self.rows()["p0"]["at"], self.rows()["p0"]["walked"], self.rows()["p2"]["walked"]), (55, 25, 25))
        self.assertEqual(self.request("POST", "/api/events", {**line, "id": "ev-wake", "characterId": "stranger"}, token=self.dm).status, 200)
        page.wait_for_timeout(1200)
        self.assertEqual((self.rows()["p0"]["walked"], self.rows()["p2"]["walked"]), (25, 25))
        # Another window of the DM's that opens now does not walk him again.
        other = self.second()
        other.wait_for_selector(".lanes")
        other.wait_for_timeout(1200)
        self.assertEqual((self.rows()["p1"]["at"], self.rows()["p1"]["walked"]), (55, 25))
        self.assertEqual(page.crashed, [])

    def test_a_new_turn_gives_the_feet_back_and_back_takes_the_turn_back(self):
        page = self.on_stage()
        line = {"id": "ev-kim-1", "type": "attack", "fightId": "x1", "characterId": "kim", "payload": {"weapon": "Unarmed Strike", "total": 9, "hit": False, "damage": 0, "aim": "f0"}}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        self.came(lambda: (self.rows()["p0"]["at"], self.rows()["p0"]["walked"]), (55, 25))
        self.until(page, "() => document.querySelector(\"[data-lane-of='p0']\").innerText.includes('5 of 30 ft left')")
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: self.disk("encounters", "current")["turn"], 1)
        self.attack(page, "Bandit Captain", "f4", "Kim Ironhand", "Scimitar")
        self.came(lambda: self.rows()["f4"]["on"], ["p0"])
        for n in (2, 3, 5, 6, 7):                  # the goblin that is down has no turn
            page.evaluate(PRESS, "[data-keep='fight:next']")
            self.came(lambda: self.disk("encounters", "current")["turn"], n)
        self.assertEqual(self.rows()["p0"]["walked"], 25, "until their own turn comes again")
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.came(lambda: (self.disk("encounters", "current")["round"], self.disk("encounters", "current")["turn"]), (3, 0))
        self.came(lambda: self.rows()["p0"]["walked"], 0)
        self.assertEqual(self.rows()["p0"]["at"], 55, "they stand where they walked to")
        page.evaluate(PRESS, "[data-keep='fight:back']")
        self.came(lambda: self.disk("encounters", "current")["round"], 2)
        self.came(lambda: (self.rows()["p0"]["at"], self.rows()["p0"]["walked"]), (55, 25))
        self.assertEqual(page.crashed, [])

    def roll(self, hero, aim, total=18, amount=4, **more):
        """A hero's attack as their phone sends it."""
        self.n = getattr(self, "n", 0) + 1
        line = {"id": f"ev-roll-{self.n}", "type": "attack", "fightId": "x1", "characterId": hero, "payload": {"weapon": "Unarmed Strike", "total": total, "hit": None, "crit": False,
                "damage": amount, "parts": [{"amount": amount, "type": "slashing"}], **({"aim": aim} if aim else {})}, **more}
        self.assertEqual(self.request("POST", "/api/events", line, token=self.dm).status, 200)
        return line["id"]

    def test_ten_fighters_and_their_hit_points_are_in_sight(self):
        rows = menu.eight()
        rows[3:3] = [{**rows[0], "id": "p3", "name": "Wen Marsh", "characterId": "wen"}]
        rows += [{**rows[-1], "id": "f5", "name": "Bandit 1", "init": 2}]
        page = self.on_stage(combatants=rows)
        seen = """() => [...document.querySelectorAll('.lanes .hp-figure')].filter((n) => { const r = n.getBoundingClientRect(); const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return at === n || n.contains(at); }).length"""
        self.until(page, f"() => ({seen})() === 10")
        shot(page, "desk-ten")
        self.assertEqual(page.locator(".order .combatant").count(), 10, "each of them is there once")
        page.set_viewport_size({"width": 1366, "height": 680})
        page.wait_for_timeout(400)
        self.assertEqual(page.evaluate("""() => { const r = document.querySelector('.combatant.is-active .hp-figure').getBoundingClientRect(); const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return Boolean(at?.closest('.combatant.is-active')); }"""), True)
        shot(page, "desk-ten-small")
        # A foe that walked up and its target are in sight, though its attacks take their share of the height.
        self.attack(page, "Ogre", "f3", "Bo Reed", "Greatclub")
        self.came(lambda: self.rows()["f3"]["on"], ["p1"])
        for who in ("f3", "p1"):
            self.until(page, """(id) => { const n = document.querySelector(`.combatant:has([data-lane-of='${id}']) .hp-figure`); const r = n.getBoundingClientRect(); return n.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }""", who)
        for sel in ("[data-keep='stage:undo']", "[data-keep='stage:switch']"):
            self.assertTrue(page.evaluate("(s) => { const n = document.querySelector(s); const r = n.getBoundingClientRect(); return n.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }", sel), sel)
        self.assertLess(page.locator(".credit").bounding_box()["height"], 40, "four heroes, Undo and the switch stand in one row")
        shot(page, "desk-foe-small")
        # The fields of a row are there for whoever is picked, and D puts the hand in them.
        page.evaluate("() => document.activeElement.blur()")
        page.click(".combatant:has([data-lane-of='f3']) .c-ac")
        self.picked(page, "Ogre")
        page.keyboard.press("d")
        page.keyboard.type("5")
        page.keyboard.press("Enter")
        self.came(lambda: self.rows()["f3"]["hp"], next(r["hp"] for r in rows if r["id"] == "f3") - 5)
        self.assertEqual(page.crashed, [])

    def test_a_hit_with_an_aim_takes_one_press(self):
        page = self.on_stage()
        was = self.rows()["f4"]["hp"]
        self.roll("bo", "f4")
        self.until(page, "() => document.querySelector('.hit-call')?.innerText.includes('hits AC 15')")
        shot(page, "desk-hit")
        self.assertEqual(self.rows()["f4"]["hp"], was, "nothing lands without a press")
        page.click(".hit-call button:has-text('Land 4 on Bandit Captain')")
        self.came(lambda: self.rows()["f4"]["hp"], was - 4)
        self.until(page, "() => !document.querySelector('.hit-call')")
        # One that misses whoever it was aimed at says so by itself, and one aimed at the wrong foe goes to another.
        self.roll("bo", "f4", total=7)
        self.until(page, "() => document.querySelector('.hit-call')?.innerText.includes('7 to hit misses Bandit Captain, AC 15. No damage.')")
        page.click(".hit-call button:has-text('Missed')")
        self.until(page, "() => !document.querySelector('.hit-call')")
        self.assertEqual(self.rows()["f4"]["hp"], was - 4)
        ogre = self.rows()["f3"]["hp"]
        self.roll("bo", "f4")
        page.click(".hit-call button:has-text('Somebody else')")
        page.click(".hit-call button:has-text('Ogre')")
        self.came(lambda: self.rows()["f3"]["hp"], ogre - 4)
        self.assertEqual((self.rows()["f4"]["hp"], page.crashed), (was - 4, []))

    def test_a_save_ticks_the_foe_that_was_aimed_at(self):
        page = self.on_stage()
        self.assertEqual(self.request("POST", "/api/events", {"id": "ev-cast-1", "type": "spell_cast", "fightId": "x1", "characterId": "ada",
                         "payload": {"spell": "Sacred Flame", "ask": {"save": "dex", "dc": 13, "damage": [{"amount": 5, "type": "radiant"}]}, "aim": "f3"}}, token=self.dm).status, 200)
        page.wait_for_selector(".cast-call")
        page.click(".cast-call button:has-text('Ask for the save')")
        self.until(page, "() => [...document.querySelectorAll('[aria-pressed=true], input:checked')].some((n) => (n.closest('label') || n).innerText.includes('Ogre'))")
        self.assertFalse(page.evaluate("() => [...document.querySelectorAll('.pick[aria-pressed=true]')].some((n) => n.innerText.includes('Bandit'))"))

    def test_a_foe_goes_on_at_whoever_it_stands_on(self):
        page = self.on_stage()
        self.attack(page, "Ogre", "f3", "Bo Reed", "Greatclub")
        self.came(lambda: self.rows()["f3"]["on"], ["p1"])
        # Another window never heard whom the DM chose, and the places say it.
        other = self.second()
        other.click(".combatant:has([data-lane-of='f3']) .c-ac")
        self.picked(other, "Ogre")
        self.until(other, "() => [...document.querySelectorAll('[data-fight-bar] button')].some((b) => b.innerText.startsWith('At Bo Reed'))")

    def test_undo_is_for_this_turn_and_an_older_move_goes_back_alone(self):
        page = self.on_stage()
        self.roll("bo", "f4", total=7)
        self.came(lambda: self.rows()["p1"]["at"], 55)
        self.roll("kim", "f0", total=7)
        self.came(lambda: self.rows()["p0"]["at"], 55)
        self.until(page, "() => document.querySelector('.lanes-last')")
        page.evaluate(PRESS, "[data-keep='fight:next']")
        self.until(page, "() => !document.querySelector('.lanes-last') && document.querySelector('.lanes-old')")
        page.click(".lanes-old summary")
        page.click(".lanes-old li:has-text('Bo Reed') button")
        self.came(lambda: [(self.rows()[k]["at"], self.rows()[k]["on"]) for k in ("p1", "f4", "p0", "f0")], [(30, []), (60, []), (55, ["f0"]), (60, ["p0"])])
        self.assertEqual(page.crashed, [])

    def test_whoever_falls_is_on_nobody(self):
        page = self.on_stage()
        self.attack(page, "Goblin Warrior 3", "f2", "Ada Reed", "Scimitar")
        self.came(lambda: (self.rows()["f2"]["on"], self.rows()["p2"]["on"]), (["p2"], ["f2"]))
        fight = self.disk("encounters", "current")
        page.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); await r.blow('f2', -99); await r.publish(); }""")
        self.came(lambda: (self.rows()["f2"]["hp"], self.rows()["f2"]["on"], self.rows()["p2"]["on"]), (0, [], []))
        self.assertEqual(fight["arena"]["on"], True)


if __name__ == "__main__":
    unittest.main()
