"""The rules of a talk (app/core/social.js), its words (app/data/social.json and the DM's, social-dm.json) and its band (app/sim/social.js).

What is right stands here by hand, out of foundry-gym/contracts/G5-artifacts.md:
every rule on both sides of its edge. Node runs the module as the browser gets
it. No browser and no server.
"""
from __future__ import annotations

import json
import re
import subprocess
import unittest

from tests._harness import ROOT

EVERYBODYS, DMS = (json.loads((ROOT / "app" / "data" / f"{name}.json").read_text(encoding="utf-8")) for name in ("social", "social-dm"))
RULES = {**EVERYBODYS, **DMS}
BARS = json.loads((ROOT / "sim" / "social-bars.json").read_text(encoding="utf-8"))
AXES = ("trust", "respect", "fear", "affection")

START = """
import { readFileSync } from 'node:fs';
import * as T from './app/core/social.js';
import * as Sim from './app/sim/social.js';
const [everybodys, dms] = ['social', 'social-dm'].map((n) => JSON.parse(readFileSync(`./app/data/${n}.json`, 'utf8')));
const R = { ...everybodys, ...dms };
const thing = (id, approach, found = false) => ({ id, text: `about ${id}`, approach, found });
const who = (more = {}) => ({ name: 'Tamsin', archetype: 'keeper', int: 10, trust: 0, respect: 0, fear: 0, affection: 0, suspicion: 0, start: 0,
  motivations: [thing('m1', 'appeal')], pitfalls: [thing('p1', 'threaten')], gates: [], reply: null, ...more });
const says = (id, tags = ['money'], shown = true, answered = false) => ({ id, text: `says ${id}`, tags, shown, answered });
const scene = (more = {}, person = {}) => ({ id: 'scn-1', state: 'live', title: 'T', cast: ['a'], speaker: 'a', interest: 2, patience: 3, helped: false, flat: false, simple: false,
  showInterest: false, people: { a: who(person) }, objections: [], facts: [], claims: [], turns: [], heard: [], ...more });
const move = (approach = 'bargain', more = {}) => ({ id: null, heroId: 'h', approach, stance: 'sincere', find: null, help: false, token: null, claim: null, lean: null, attitude: null, ...more });
const token = (tags = [], answers = null, id = 'tok-1', kind = 'prep') => ({ id, kind, text: 'It', tags, answers });
const roll = (a, b = a, skill = 0, more = {}) => ({ dice: [a, b], skill, total: null, added: 0, ...more });
const typed = (total) => ({ dice: null, skill: null, total, added: null });
/** Played so that it ends this far from the DC. */
const by = (s, m, margin) => T.playTurn(s, m, typed(T.preview(s, m, R).dc + margin), R);
const clocks = (x) => [x.result, x.scene.interest, x.scene.patience];
const say = (x) => console.log(JSON.stringify(x));
"""


def node(js: str, start: str = START):
    run = subprocess.run(["node", "--input-type=module", "-"], input=start + js, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
    if run.returncode != 0:
        raise AssertionError(run.stderr[-1500:])
    return json.loads(run.stdout)


class Words(unittest.TestCase):
    """app/data/social.json and social-dm.json: what the module, the panel and the server go by."""

    def test_the_two_files_are_one_set_of_words(self):
        self.assertEqual(EVERYBODYS["v"], DMS["v"])
        self.assertEqual(set(EVERYBODYS) & set(DMS), {"about", "v"})
        self.assertEqual(set(DMS), {"about", "v", "tags", "rumours", "moves", "looks", "closes", "patience", "deals", "archetypes"})

    def test_every_table_is_whole(self):
        self.assertEqual(list(RULES["approaches"]), ["appeal", "bargain", "threaten", "deceive", "evidence", "probe"])
        self.assertEqual(list(RULES["stances"]), ["guarded", "sincere", "pressing"])
        self.assertEqual(list(RULES["tokens"]), ["evidence", "favour", "secret", "force", "prep"])
        self.assertEqual(list(RULES["moves"]), ["agree", "offer", "ask", "object", "stall", "test", "warn", "leave"])
        self.assertEqual(list(RULES["archetypes"]), ["keeper", "official", "ringleader", "oathkeeper", "scholar", "survivor"])
        self.assertEqual(set(RULES["looks"]), {f"{a}{s}" for a in AXES for s in "+-"} | {"suspicion+", "none"})
        self.assertEqual([d["id"] for d in RULES["deals"]], ["costly_no", "no", "small", "price", "yes", "yes_more"])
        self.assertEqual([d["faction"] for d in RULES["deals"]], [-1, 0, 0, 0, 1, 1])
        self.assertEqual(set(RULES["rumours"]), {d["id"] for d in RULES["deals"]})
        self.assertEqual({b["id"] for b in RULES["patience"]}, set(RULES["closes"]))
        ways = set(RULES["approaches"]) - {"probe"}
        for name, kind in RULES["archetypes"].items():
            self.assertEqual(set(kind["feels"]), ways, name)
            for x in (*kind["motivations"], *kind["pitfalls"]):
                self.assertIn(x["approach"], ways, name)
            self.assertFalse({x["approach"] for x in kind["motivations"]} & {x["approach"] for x in kind["pitfalls"]}, name)
            self.assertGreaterEqual(len(kind["objections"]), 2, name)
            for o in kind["objections"]:
                self.assertTrue(o["tags"] and set(o["tags"]) <= set(RULES["tags"]), o)
        for kind in RULES["tokens"].values():
            self.assertLessEqual(set(kind["tags"]), set(RULES["tags"]))
        for words in RULES["tags"].values():
            for w in words:
                self.assertRegex(w, r"^[a-z]+$")

    def test_the_numbers_of_the_archetypes_are_the_contracts(self):
        weights = {k: (v["weights"]["goal"], v["weights"]["feel"], v["weights"]["risk"], v["lean"]) for k, v in RULES["archetypes"].items()}
        self.assertEqual(weights, {
            "keeper": (2, 1, 1, {"object": 1}), "official": (2, 1, 3, {"offer": 1, "stall": 1, "agree": -1}),
            "ringleader": (2, 2, 2, {"test": 2, "agree": -1, "warn": 1}), "oathkeeper": (1, 2, 1, {"object": 1, "offer": -1, "stall": -1}),
            "scholar": (2, 1, 1, {"test": 1, "object": 1, "leave": -1}), "survivor": (1, 2, 1, {"stall": 1, "warn": -2})})
        moves = {k: (v["goal"], v["feel"], v["cost"]) for k, v in RULES["moves"].items()}
        self.assertEqual(moves, {
            "agree": ([0, 1, 3], {"trust": 1}, 1), "offer": ([0, 2, 2], {"respect": 1}, 1), "ask": ([1, 2, 1], {"trust": 1, "fear": -1}, 0), "object": ([2, 1, 0], {}, 0),
            "stall": ([1, 1, 0], {"fear": 1}, 0), "test": ([1, 1, 0], {"trust": -1}, -1), "warn": ([2, 0, 0], {"respect": -1, "affection": -1}, 1), "leave": ([3, 1, 0], {"trust": -1, "fear": 1}, 0)})
        self.assertEqual({k: v["feel"] for k, v in RULES["tokens"].items()}, {"evidence": {"respect": 1}, "favour": {"respect": 1}, "secret": {"fear": 1}, "force": {"fear": 1}, "prep": {}})

    def test_no_line_is_blank_or_has_a_digit(self):
        def lines(x, path=""):
            if isinstance(x, str):
                yield path, x
            elif isinstance(x, list):
                for i, y in enumerate(x):
                    yield from lines(y, f"{path}.{i}")
            elif isinstance(x, dict):
                for k, y in x.items():
                    if k != "about":        # that one is for who reads the file
                        yield from lines(y, f"{path}.{k}")
        seen = list(lines(RULES))
        self.assertGreater(len(seen), 200)
        for path, text in seen:
            self.assertTrue(text.strip() and text == text.strip(), path)
            self.assertNotRegex(text, r"\d", path)

    def test_the_module_needs_nothing_but_the_dice(self):
        text = (ROOT / "app" / "core" / "social.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^import .*? from '(.*?)';", text, re.M), ["./rng.js"])
        self.assertNotRegex(re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S), r"import\(|Date|Math\.random|document|window|fetch\(")

    def test_the_tags_of_a_token(self):
        got = node("""say([['evidence', "The stolen ledger, with the judge's seal"], ['favour', 'Watched the children'], ['prep', 'DEBTS'], ['prep', 'debtss'], ['prep', 'goldsmith'], ['force', ''], ['prep', 'a guard who knows the law']]
          .map(([k, t]) => T.tagsOf(k, t, R)));""")
        self.assertEqual(got, [["law", "truth"], ["honour"], ["money", "honour"], [], [], ["safety"], ["safety", "law"]])


class Turn(unittest.TestCase):

    def test_a_refused_move_changes_nothing_and_says_which_rule(self):
        got = node("""
          const s = scene({ objections: [says('o1')] }); const m = move();
          const cases = {
            not_live: [scene({ state: 'done' }), m], over: [scene({ interest: 5 }), m], over2: [scene({ patience: 0 }), m],
            approach: [s, move('beg')], approach2: [scene({ simple: true }), move('probe', { find: 'motivation' })], stance: [s, move('appeal', { stance: 'loud' })],
            find: [s, move('probe')], nothing_left: [s, move('probe', { find: 'objection' })],
            token_on_probe: [s, move('probe', { find: 'motivation', token: token() })],
            token_spent: [scene({ turns: [{ n: 1, token: { id: 'tok-1' } }] }), move('appeal', { token: token() })],
            help_spent: [scene({ helped: true }), move('appeal', { help: true })],
            dice: [s, m, roll(0)], dice2: [s, m, roll(21)], dice3: [s, m, roll(9, 9, 1.5)], dice4: [s, m, typed(1.5)], dice5: [s, m, roll(9, 9, 0, { added: '1' })] };
          say(Object.entries(cases).map(([k, [a, b, d = roll(20)]]) => { const text = JSON.stringify(a); const x = T.playTurn(a, b, d, R);
            return [k.replace(/\\d/, ''), x.refused, T.preview(a, b, R).refused, x.scene === a && JSON.stringify(a) === text, x.dc]; }));""")
        for want, refused, seen, same, dc in got:
            self.assertEqual((refused, same, dc), (want, True, None))
            self.assertEqual(seen, None if want == "dice" else want)

    def test_the_dc_and_what_makes_it(self):
        got = node("""
          const dc = (s, m) => { const x = T.preview(s, m, R); return [x.dc, x.base, x.parts.map((p) => `${p.why} ${p.by}`).join(', ')]; };
          const open = [says('o1')];
          say([dc(scene(), move()), dc(scene({}, { int: 15 }), move()), dc(scene({}, { int: 16 }), move()), dc(scene({ flat: true }, { int: 18 }), move()),
            dc(scene({ objections: open }), move()), dc(scene({}, { suspicion: 3 }), move()), dc(scene(), move('appeal')), dc(scene({}, { motivations: [thing('m1', 'appeal', true)] }), move('appeal')),
            dc(scene(), move('threaten')), dc(scene({}, { pitfalls: [thing('p1', 'bargain')], motivations: [thing('m1', 'bargain')] }), move()), dc(scene(), move('bargain', { token: token() })),
            dc(scene({ objections: open }), move('probe', { find: 'motivation', stance: 'guarded' })), dc(scene(), move('probe', { find: 'motivation' })),
            dc(scene(), move('bargain', { stance: 'guarded' })), dc(scene({ simple: true, objections: open }, { int: 17, suspicion: 4 }), move('threaten', { token: token(['money']) }))]);""")
        self.assertEqual(got, [[15, 15, ""], [15, 15, ""], [16, 16, ""], [15, 15, ""], [17, 15, "objection 2"], [18, 15, "suspicion 3"], [13, 15, "stumbled -2"], [10, 15, "motivation -5"],
                               [17, 15, "pitfall 2"], [13, 15, "stumbled -2"], [13, 15, "token -2"], [13, 15, "guarded -2"], [15, 15, ""], [15, 15, ""], [17, 17, ""]])

    def test_five_over_and_five_under_are_where_they_should_be(self):
        got = node("""
          const s = scene({ objections: [says('o1'), says('o2', ['law'], false), says('o3', ['duty'], false)] });
          const one = (margin, m = move(), at = s) => { const x = by(at, m, margin); return [...clocks(x), x.margin, x.scene.objections.map((o) => (o.answered ? 'a' : o.shown ? 's' : 'h')).join('')]; };
          say({ sincere: [5, 4, 0, -1, -4, -5].map((n) => one(n)), guarded: [5, -5].map((n) => one(n, move('bargain', { stance: 'guarded' }))), pressing: [5, 4, -1, -5].map((n) => one(n, move('bargain', { stance: 'pressing' }))),
            known: [4, 5].map((n) => one(n, move('appeal', { stance: 'pressing' }), scene({}, { motivations: [thing('m1', 'appeal', true)] }))),
            stumbled: one(0, move('appeal', { stance: 'pressing' })), clear: [5, 4, -5].map((n) => one(n, move(), scene())), ends: [one(5, move(), scene({ interest: 4, patience: 1 })), one(-5, move('bargain', { stance: 'pressing' }), scene({ interest: 0, patience: 1 }))] });""")
        self.assertEqual(got["sincere"], [["won5", 3, 2, 5, "ash"], ["won", 3, 2, 4, "shh"], ["won", 3, 2, 0, "shh"], ["lost", 2, 2, -1, "shh"], ["lost", 2, 2, -4, "shh"], ["lost5", 2, 2, -5, "ssh"]])
        self.assertEqual(got["guarded"], [["won", 3, 2, 5, "shh"], ["lost5", 2, 2, -5, "ssh"]])
        self.assertEqual(got["pressing"], [["won5", 3, 2, 5, "ash"], ["won", 3, 2, 4, "shh"], ["lost", 2, 1, -1, "shh"], ["lost5", 2, 1, -5, "ssh"]])
        self.assertEqual(got["known"], [["won", 4, 2, 4, ""], ["won5", 4, 3, 5, ""]])
        self.assertEqual(got["stumbled"], ["won", 3, 2, 0, "shh"])
        self.assertEqual(got["clear"], [["won5", 3, 3, 5, ""], ["won", 3, 2, 4, ""], ["lost5", 1, 2, -5, ""]])
        self.assertEqual(got["ends"], [["won5", 5, 1, 5, ""], ["lost5", 0, 0, -5, ""]])

    def test_every_reason_for_and_against_a_roll_makes_one_die(self):
        got = node("""
          const mode = (m, person = {}) => { const x = T.playTurn(scene({}, person), move('bargain', m), roll(4, 17), R); return [x.mode, x.nat]; };
          const up = { up: ['x'], down: [] }; const down = { up: [], down: ['x'] };
          say({ warm: [2, 3, -2, -3].map((trust) => [T.attitudeOf(who({ trust })), ...mode({}, { trust })]), both: T.attitudeOf(who({ trust: 5, affection: -3 })),
            help: mode({ help: true }), up: mode({ lean: up }), down: mode({ lean: down }), two: mode({ help: true, lean: { up: ['x', 'y'], down: ['z'] } }), against: mode({ help: true }, { trust: -4 }),
            down2: mode({ lean: { up: ['x'], down: ['y', 'z'] } }, { trust: -4 }), hers: [mode({ attitude: 'friendly' }, { trust: -5 }), mode({ attitude: 'indifferent' }, { trust: 5 }), mode({ attitude: 'hostile' }, { trust: 5 })], empty: mode({ lean: { up: [], down: [] } }), helped: [true, false].map((help) => by(scene(), move('bargain', { help }), 0).scene.helped) });""")
        self.assertEqual(got["warm"], [["indifferent", "flat", 4], ["friendly", "advantage", 17], ["indifferent", "flat", 4], ["hostile", "disadvantage", 4]])
        self.assertEqual((got["both"], got["helped"]), ("indifferent", [True, False]))
        self.assertEqual((got["help"], got["up"], got["down"]), (["advantage", 17], ["advantage", 17], ["disadvantage", 4]))
        self.assertEqual((got["two"], got["against"], got["down2"], got["empty"]), (["flat", 4],) * 4)
        self.assertEqual(got["hers"], [["advantage", 17], ["flat", 4], ["disadvantage", 4]])

    def test_the_same_roll_as_two_faces_and_as_a_total(self):
        got = node("""
          const s = scene({ objections: [says('o1')] });
          const same = (m, a, b, skill, added) => { const x = T.playTurn(s, m, roll(a, b, skill, { added }), R); const y = T.playTurn(s, m, typed(x.total), R); return [x.nat, x.total, y.nat, y.total, JSON.stringify(x.scene) === JSON.stringify(y.scene), x.result]; };
          say([same(move(), 12, 3, 5, 0), same(move('probe', { stance: 'guarded', find: 'motivation' }), 8, 3, 5, 0), same(move('bargain', { help: true }), 3, 10, 4, 3), same(move(), 14, 3, 4, -2), same(move(), 11, 3, 4, null),
            T.playTurn(s, move(), { ...typed(17), added: 9 }, R).total]);""")
        self.assertEqual(got, [[12, 17, None, 17, True, "won"], [8, 13, None, 13, True, "won"], [10, 17, None, 17, True, "won"], [14, 16, None, 16, True, "lost"], [11, 15, None, 15, True, "lost"], 17])

    def test_a_token_that_answers_and_one_that_does_not(self):
        got = node("""
          const objections = [says('o1', ['law', 'money']), says('o2', ['money']), says('o3', ['duty'], false)];
          const play = (interest, t, more = {}, d = roll(1)) => { const x = T.playTurn(scene({ interest, objections, ...more }), move('bargain', { token: t }), d, R);
            return [x.result, x.scene.interest, x.scene.patience, x.scene.objections.map((o) => (o.answered ? 'a' : o.shown ? 's' : 'h')).join(''), x.scene.facts.length, x.dc]; };
          const fits = token(['money']);
          let two = T.playTurn(scene({ objections }), move('bargain', { token: fits }), roll(1), R).scene;
          two = T.playTurn(two, move('bargain', { token: token(['money'], null, 'tok-2') }), roll(1), R).scene;
          const line = T.playTurn(scene({ objections }), move('bargain', { token: token(['money'], null, 'tok-1', 'secret') }), typed(18), R);
          say({ two: [two.interest, two.patience, two.objections.map((o) => o.answered)], at2: play(2, fits), at3: play(3, fits), said: play(2, token([], 'o2')), no: play(2, token(['money'], false)), wrong: play(2, token(['faith'])), gone: play(2, token(['money'], 'o3')),
            bad: play(2, fits, {}, { dice: null }), spent: T.playTurn(T.playTurn(scene({ objections }), move('bargain', { token: token(['faith']) }), roll(1), R).scene, move('appeal', { token: token(['money']) }), roll(1), R).refused,
            seen: T.preview(scene({ objections }), move('bargain', { token: fits }), R), line: line.scene.turns[0], fear: line.scene.people.a.fear, fact: line.scene.facts });""")
        self.assertEqual(got["two"], [3, 3, [True, True, False]])
        self.assertEqual(got["at2"], ["token", 3, 3, "ass", 1, None])
        self.assertEqual(got["at3"], ["token", 3, 3, "ash", 1, None])
        self.assertEqual(got["said"], ["token", 3, 3, "sas", 1, None])
        self.assertEqual(got["no"], ["lost5", 2, 2, "sss", 0, 15])
        self.assertEqual((got["wrong"], got["gone"], got["bad"]), (["lost5", 2, 2, "sss", 0, 15], ["lost5", 2, 2, "sss", 0, 15], ["token", 3, 3, "ass", 1, None]))
        self.assertEqual(got["spent"], "token_spent")
        self.assertEqual(got["seen"], {"refused": None, "dc": None, "base": None, "parts": None, "mode": None, "on": {"token": {"interest": 1, "patience": 0, "suspicion": 0, "answers": "o1", "says": "o3"}}})
        self.assertEqual((got["line"]["dc"], got["line"]["total"], got["line"]["token"]), (None, None, {"id": "tok-1", "kind": "secret", "text": "It"}))
        self.assertEqual((got["fear"], got["fact"]), (1, [{"id": "tok-1", "kind": "secret", "text": "It", "turn": 1}]))

    def test_a_probe_finds_the_first_that_is_left_and_warms_nobody(self):
        got = node("""
          const s = scene({ objections: [says('o1'), says('o2', ['law'], false)] }, { motivations: [thing('m1', 'appeal', true), thing('m2', 'evidence')] });
          const p = (find, margin, stance = 'guarded', at = s) => { const x = by(at, move('probe', { find, stance }), margin); const w = x.scene.people.a;
            return [...clocks(x), w.motivations.map((m) => m.found), w.pitfalls.map((m) => m.found), x.scene.objections.map((o) => o.shown), [w.trust, w.respect, w.fear, w.affection, w.suspicion]]; };
          say([p('motivation', 9), p('pitfall', 0), p('objection', 0), p('motivation', -1), p('motivation', -9, 'pressing')]);""")
        none = [0] * 5
        self.assertEqual(got, [["won", 2, 3, [True, True], [False], [True, False], none], ["won", 2, 3, [True, False], [True], [True, False], none], ["won", 2, 3, [True, False], [False], [True, True], none],
                               ["lost", 2, 2, [True, False], [False], [True, False], none], ["lost", 2, 1, [True, False], [False], [True, False], none]])

    def test_a_lie_that_fails_and_one_that_holds(self):
        got = node("""
          const lie = (margin, stance = 'sincere', claim = 'We are guards', at = scene()) => { const x = by(at, move('deceive', { stance, claim }), margin); return [x.scene.people.a.suspicion, x.scene.claims, x.scene.turns[0].claim]; };
          say([lie(-1), lie(-5), lie(-1, 'guarded'), lie(-1, 'pressing'), lie(-1, 'sincere', 'x', scene({}, { suspicion: 4 })), lie(0), lie(0, 'sincere', '  '), by(scene(), move('appeal', { claim: 'x' }), 0).scene.claims]);""")
        self.assertEqual([x[0] for x in got[:5]], [2, 2, 0, 2, 5])
        self.assertEqual([x[1] for x in got[:5]], [[]] * 5)
        self.assertEqual(got[5], [0, [{"id": "c1", "npcId": "a", "text": "We are guards", "turn": 1, "caught": False}], "We are guards"])
        self.assertEqual((got[6][1:], got[7]), ([[], None], []))

    def test_what_they_feel_after(self):
        got = node("""
          const feel = (kind, way, margin, stance = 'sincere', from = {}) => { const w = by(scene({}, { archetype: kind, ...from }), move(way, { stance }), margin).scene.people.a; return [w.trust, w.respect, w.fear, w.affection]; };
          say([feel('keeper', 'appeal', 0), feel('keeper', 'appeal', 0, 'guarded'), feel('keeper', 'appeal', 9), feel('keeper', 'appeal', 0, 'sincere', { affection: 4 }), feel('keeper', 'bargain', 0), feel('keeper', 'threaten', 0), feel('keeper', 'threaten', -9), feel('keeper', 'deceive', -1), feel('keeper', 'deceive', -5),
            feel('scholar', 'evidence', 0), feel('scholar', 'evidence', -1), feel('scholar', 'evidence', -5), feel('survivor', 'threaten', -1), feel('survivor', 'threaten', -5), feel('oathkeeper', 'evidence', 0, 'pressing'), feel('nobody knows', 'appeal', 0)]);""")
        self.assertEqual(got, [[0, 0, 0, 2], [0, 0, 0, 1], [0, 0, 0, 2], [0, 0, 0, 5], [0, 1, 0, 0], [-1, 0, 1, 0], [-1, 0, 0, 0], [0, 0, 0, 0], [-1, 0, 0, 0],
                               [0, 1, 0, 2], [0, 0, 0, 0], [0, -1, 0, 0], [-2, 0, 1, 0], [-2, 0, 1, 0], [1, 1, 0, 0], [0, 0, 0, 2]])

    def test_a_gate_opens_when_the_feeling_is_there_and_stays_open(self):
        got = node("""
          const g = (axis, at, open = false) => ({ id: `${axis}${at}`, axis, at, text: 'x', open });
          const open = (x, id = 'a') => x.scene.people[id].gates.map((q) => q.open);
          const objections = [says('o1')];
          say({ under: open(by(scene({}, { gates: [g('affection', 3)] }), move('appeal'), 0)), there: open(by(scene({}, { gates: [g('affection', 2), g('affection', -2), g('fear', 1)] }), move('appeal'), 0)),
            below: open(by(scene({}, { trust: -1, gates: [g('trust', -2), g('trust', -3)] }), move('threaten'), 0)), stays: open(by(scene({}, { gates: [g('fear', 4, true)] }), move('appeal'), 0)),
            token: open(T.playTurn(scene({ objections }, { gates: [g('fear', 1)] }), move('bargain', { token: token(['money'], null, 't', 'force') }), null, R)),
            probe: open(by(scene({}, { fear: 3, gates: [g('fear', 3)] }), move('probe', { find: 'motivation' }), -1)), simple: open(by(scene({ simple: true, interest: 3, patience: 1 }, { fear: 3, gates: [g('fear', 3)] }), move(), 0)) });""")
        self.assertEqual(got, {"under": [False], "there": [True, False, False], "below": [True, False], "stays": [True], "token": [True], "probe": [True], "simple": [True]})

    def test_a_scene_of_one_roll(self):
        got = node("""
          const s = (more = {}, p = {}) => scene({ simple: true, interest: 3, patience: 1, ...more }, p);
          const run = (m, margin, p) => { const x = by(s({}, p), m, margin); return [...clocks(x), x.scene.people.a.suspicion, x.scene.people.a.affection, x.scene.claims.length, T.isOver(x.scene)]; };
          const m = move('appeal', { stance: 'pressing' });
          const line = by(s(), move('deceive', { stance: 'pressing', claim: 'x', token: token() }), 0).scene.turns[0];
          say({ won: run(m, 9), lost: run(m, -9), lie: run(move('deceive', { claim: 'x' }), -9), sure: run(move('deceive', { claim: 'x' }), 0), line: [line.stance, line.approach, line.claim, line.token], friendly: T.preview(s({}, { trust: 3 }), m, R).mode });""")
        self.assertEqual(got["won"], ["won", 4, 0, 0, 0, 0, True])
        self.assertEqual(got["lost"], ["lost", 3, 0, 0, 0, 0, True])
        self.assertEqual((got["lie"], got["sure"]), (["lost", 3, 0, 0, 0, 0, True], ["won", 4, 0, 0, 0, 0, True]))
        self.assertEqual((got["line"], got["friendly"]), (["pressing", "deceive", None, None], "advantage"))

    def test_with_every_extra_off_one_roll_decides_at_the_2024_dc(self):
        got = node("""
          const off = [...Sim.EXTRAS]; const s = scene({ objections: [says('o1')] }, { suspicion: 3, int: 17, trust: 5 });
          const x = (d) => T.resolve(s, move('appeal', { stance: 'pressing' }), d, { rules: R, off });
          say([x(roll(17)), x(roll(16, 20))].map((r) => [r.result, r.dc, r.mode, r.scene.interest, r.scene.patience, r.scene.people.a.affection]));""")
        self.assertEqual(got, [["won", 17, "flat", 3, 2, 0], ["lost", 17, "flat", 2, 2, 0]])

    def test_what_it_would_come_to_is_what_it_comes_to(self):
        got = node("""
          const wrong = []; let n = 0;
          const objections = [says('o1'), says('o2', ['law'], false)];
          for (const [interest, patience] of [[2, 3], [0, 1], [4, 2], [4, 1], [0, 5]]) for (const open of [[], objections, objections.slice(1)]) for (const suspicion of [0, 4]) for (const known of [false, true])
            for (const stance of ['guarded', 'sincere', 'pressing']) for (const way of ['appeal', 'bargain', 'deceive', 'probe']) for (const simple of [false, true]) {
              const s = scene({ interest, patience, objections: open, simple }, { suspicion, motivations: [thing('m1', 'appeal', known), thing('m2', 'evidence')] });
              const m = move(way, { stance, find: way === 'probe' ? 'motivation' : null }); const seen = T.preview(s, m, R);
              if (seen.refused) continue;
              for (const margin of [5, 0, -1, -5]) { const x = by(s, m, margin); const e = seen.on[x.result]; n += 1; const now = x.scene; const id = (k) => now.objections.find((o, i) => o[k] && !s.objections[i][k])?.id ?? null;
                const is = { interest: now.interest - interest, patience: now.patience - patience, suspicion: now.people.a.suspicion - suspicion, answers: id('answered'), says: id('shown') };
                if (JSON.stringify(is) !== JSON.stringify(e)) wrong.push([x.result, is, e]); }
            }
          say([n, wrong.slice(0, 3)]);""")
        self.assertGreater(got[0], 2000)
        self.assertEqual(got[1], [])

    def test_everybody_answers_and_the_line_says_what(self):
        got = node("""
          const s = scene({ cast: ['a', 'b'], people: { a: who(), b: who({ archetype: 'survivor' }) }, turns: [{ n: 4 }] });
          const x = by(s, move('appeal', { id: 'ev-7' }), 0).scene; const line = x.turns[1];
          const said = scene({ people: { a: who({ reply: 'ask' }) } });
          say({ line: { ...line, replies: null }, both: Object.keys(line.replies), kept: ['a', 'b'].every((id) => x.people[id].reply === line.replies[id].move),
            best: ['a', 'b'].map((id) => T.rankReplies({ ...x, people: { a: who({ ...x.people.a, reply: null }), b: { ...x.people.b, reply: null } } }, id, `scn-1:5:${id}`, R)[0].move === line.replies[id].move),
            cue: line.replies.a.cue === T.cueFor(x, 'a', line.replies.a.move, 'scn-1:5:a', R), none: by(s, move(), 0).scene.turns[1].moveId,
            again: JSON.stringify(by(s, move(), 0)) === JSON.stringify(by(s, move(), 0)), less: [false, true].map((r) => T.rankReplies(r ? said : scene(), 'a', 'z', R).find((q) => q.move === 'ask').score) });""")
        self.assertEqual(got["line"], {"n": 5, "heroId": "h", "approach": "appeal", "stance": "sincere", "find": None, "token": None, "claim": None, "result": "won", "dc": 13, "total": 13, "moveId": "ev-7", "replies": None})
        self.assertEqual((got["both"], got["kept"], got["best"], got["cue"], got["none"], got["again"]), (["a", "b"], True, [True, True], True, None, True))
        self.assertEqual(got["less"][0] - got["less"][1], 10)

    def test_nothing_given_is_changed(self):
        got = node("""
          const deep = (x) => { if (x && typeof x === 'object') { Object.values(x).forEach(deep); Object.freeze(x); } return x; };
          const s = deep(scene({ objections: [says('o1'), says('o2', ['law'], false)], claims: [{ id: 'c1', npcId: 'a', text: 'x', turn: 1, caught: false }], facts: [{ id: 'f', kind: 'prep', text: 'y', turn: 2 }] }, { gates: [{ id: 'g', axis: 'fear', at: 1, text: 'z', open: false }] }));
          const rec = deep({ id: 'a', name: 'Tamsin', disposition: 1, social: { archetype: 'keeper', motivations: [thing('m1', 'appeal')] } });
          deep(R); by(s, move('threaten'), 0); by(s, move('deceive', { claim: 'x' }), -5); T.playTurn(s, deep(move('appeal', { token: token(['money']) })), roll(3), R);
          const h = T.byHand(s, deep({ interest: 1, feel: { fear: 2 }, answer: 'o1' }), R); T.catchClaim(s, 'c1', 'f', R); T.takeBack(deep(h.scene));
          T.openScene(deep({ ...s, state: 'ready' }), { a: rec }, R); const e = T.endOf(s, { how: 'over', faction: 'f' }, R); T.settlePerson(rec, deep(e.scene), 1); say(true);""")
        self.assertTrue(got)


class Hand(unittest.TestCase):

    def test_the_dm_changes_all_of_it_or_nothing(self):
        got = node("""
          const g = (id, axis, at) => ({ id, axis, at, text: 'x', open: false });
          const s = scene({ cast: ['a', 'b'], people: { a: who({ fear: 1, gates: [g('g1', 'fear', 3)] }), b: who({ motivations: [thing('mb', 'evidence')], trust: 2, gates: [g('g2', 'trust', 2)] }) }, objections: [says('o1'), says('o2', ['law'], false), says('o3', ['law'], false)] });
          const h = (change, at = s) => { const x = T.byHand(at, change, R); return x.refused ? [x.refused, x.scene === at] : x.scene; };
          const two = h({ feel: { fear: 2 }, speaker: 'b', find: 'mb', interest: 9, patience: -9 });
          say({ two: [two.speaker, two.interest, two.patience, two.people.a.gates[0].open, two.people.b.gates[0].open, two.people.b.motivations[0].found, two.turns],
            say: h({ say: 'o3' }).objections.map((o) => o.shown), answer: h({ answer: 'o1' }).objections.map((o) => [o.shown, o.answered]), suspicion: [h({ suspicion: 2 }).people.a.suspicion, h({ suspicion: -2 }).people.a.suspicion],
            one: h({ find: 'p1' }).people.a.pitfalls[0].found, bad: [{ find: 'mb' }, { speaker: 'c' }, { say: 'o1' }, { answer: 'o9' }, { interest: 1.5 }, { feel: { joy: 1 } }, { interest: 1, say: 'o9' }, { mood: 1 }].map((c) => h(c)), over: h({ patience: 1 }, scene({ patience: 0 })).patience, done: h({ interest: 1 }, scene({ state: 'done' })) });""")
        self.assertEqual(got["two"], ["b", 5, 0, True, True, True, [{"n": 1, "hand": {"feel": {"fear": 2}, "speaker": "b", "find": "mb", "interest": 9, "patience": -9}}]])
        self.assertEqual((got["say"], got["answer"]), ([True, False, True], [[True, True], [True, False], [False, False]]))
        self.assertEqual((got["suspicion"], got["one"], got["over"], got["done"]), ([2, 0], True, 1, ["not_live", True]))
        self.assertEqual(got["bad"], [["change", True]] * 8)

    def test_a_claim_is_caught_by_what_was_shown_after_it(self):
        got = node("""
          const s = scene({ claims: [{ id: 'c2', npcId: 'a', text: 'x', turn: 2, caught: false }], facts: [{ id: 'f2', turn: 2 }, { id: 'f3', turn: 3 }] }, { suspicion: 1 });
          const c = (a, b, at = s) => { const x = T.catchClaim(at, a, b, R); return [x.refused, x.scene.people.a.suspicion, x.scene.claims[0].caught]; };
          const once = T.catchClaim(s, 'c2', 'f3', R).scene;
          say([c('c2', 'f3'), c('c2', 'f2'), c('c9', 'f3'), c('c2', 'f9'), c('c2', 'f3', once), c('c2', 'f3', { ...s, state: 'done' }), c('c2', 'f3', { ...s, people: { a: who({ suspicion: 4 }) } }), once.turns]);""")
        self.assertEqual(got, [[None, 3, True], ["earlier_fact", 1, False], ["no_claim", 1, False], ["no_fact", 1, False], ["caught", 3, True], ["not_live", 1, False], [None, 5, True], [{"n": 1, "hand": {"claim": "c2", "fact": "f3"}}]])

    def test_a_step_taken_back(self):
        got = node("""
          const s = scene({ objections: [says('o1')], heard: [{ id: 'ev-1' }, { id: 'ev-0' }], claims: [{ id: 'c1', npcId: 'a', text: 'x', turn: 1, caught: false }], facts: [{ id: 'f', turn: 2 }] });
          const same = (x) => ['interest', 'patience', 'helped', 'objections', 'people', 'facts', 'claims', 'speaker', 'turns'].every((k) => JSON.stringify(x[k]) === JSON.stringify(s[k]));
          const played = T.playTurn(s, move('bargain', { id: 'ev-1', help: true, token: token(['money']) }), null, R).scene;
          const back = T.takeBack(played);
          say({ token: [back.refused, same(back.scene), back.scene.heard, back.scene.before], again: T.playTurn(back.scene, move('bargain', { token: token(['money']) }), null, R).refused, twice: T.takeBack(back.scene).refused,
            hand: same(T.takeBack(T.byHand(s, { interest: 1 }, R).scene).scene), caught: same(T.takeBack(T.catchClaim(s, 'c1', 'f', R).scene).scene), heard: T.takeBack(T.byHand(s, { interest: 1 }, R).scene).scene.heard.length,
            since: (({ showInterest, interest }) => [showInterest, interest])(T.takeBack({ ...T.byHand({ ...s, showInterest: true }, { interest: 1 }, R).scene, showInterest: false }).scene), fresh: T.takeBack(s).refused, done: T.takeBack({ ...played, state: 'done' }).refused });""")
        self.assertEqual(got["token"], [None, True, [{"id": "ev-0"}], None])
        self.assertEqual((got["again"], got["twice"], got["hand"], got["caught"], got["heard"], got["since"], got["fresh"], got["done"]), (None, "nothing_before", True, True, 2, [False, 2], "nothing_before", "not_live"))

    def test_the_short_line(self):
        got = node("""
          const s = scene({ objections: [says('o1'), says('o2', ['law'], false), says('o3', ['law'], true, true)] });
          say(['appeal 17', 'Pressing appeal 17', 'appeal pressing 17', 'probe guarded motivation 14', 'probe 14', 'present evidence 12', 'evidence 12', 'stance guarded', '+token secret Who keeps the key', '+token The ledger', 'patience -1', 'interest +1', 'suspicion 0', 'warmer', 'answer 1', 'say 2', 'say 1',
            'answer 3', 'say 9', 'back', 'end', 'end 3', 'end 7', '', 'dance 4', 'appeal'].map((x) => T.readShort(x, s, R)));""")
        turn = {"do": "turn", "approach": "appeal", "stance": None, "find": None, "total": 17}
        self.assertEqual(got[0], turn)
        self.assertEqual(got[2], {**turn, "stance": "pressing"})
        self.assertEqual(got[3], {"do": "turn", "approach": "probe", "stance": "guarded", "find": "motivation", "total": 14})
        self.assertEqual(got[5], got[6])
        self.assertEqual(got[7:10], [{"do": "stance", "stance": "guarded"}, {"do": "token", "kind": "secret", "text": "Who keeps the key", "tags": ["secrecy"]}, {"do": "token", "kind": "evidence", "text": "The ledger", "tags": ["truth"]}])
        self.assertEqual(got[10:12] + got[13:16], [{"do": "hand", "change": c} for c in ({"patience": -1}, {"interest": 1}, {"feel": {"affection": 1}}, {"answer": "o1"}, {"say": "o2"})])
        self.assertEqual(got[19:22], [{"do": "back"}, {"do": "end", "deal": None}, {"do": "end", "deal": 3}])
        for i in (1, 4, 12, 16, 17, 18, 22, 23, 24, 25):
            self.assertEqual(list(got[i]), ["why"], i)


class Answers(unittest.TestCase):

    def test_which_answers_there_are(self):
        got = node("""
          const can = (interest, patience, open = false) => T.rankReplies(scene({ interest, patience, objections: open ? [says('o1')] : [] }), 'a', 'z', R).map((x) => x.move).sort().join(' ');
          say([can(1, 2), can(2, 2), can(3, 2), can(3, 2, true), can(4, 2, true), can(3, 1), can(4, 1)]);""")
        always = {"ask", "stall", "test", "warn"}
        self.assertEqual([set(x.split()) - always for x in got], [set(), {"offer"}, {"offer", "agree"}, {"offer", "object"}, {"offer", "object", "agree"}, {"offer", "agree", "leave"}, {"offer", "agree"}])
        self.assertTrue(all(always <= set(x.split()) for x in got))

    def test_the_scores(self):
        got = node("""
          const score = (at, p) => Object.fromEntries(T.rankReplies(scene(at, p), 'a', 'z', R).map((x) => [x.move, x.score]));
          say([score({}, {}), score({ interest: 4 }, { archetype: 'official', suspicion: 2 }), score({ interest: 1 }, { archetype: 'survivor', fear: 2, trust: -1 }), [1, 2, 3, 4].map((n) => T.rankReplies(scene({}, { archetype: 'scholar' }), 'a', `s${n}`, R)[0]),
            [...new Set(Array.from({ length: 40 }, (_, n) => T.rankReplies(scene(), 'a', `t${n}`, R)[0].move))].sort()]);""")
        self.assertEqual(got[0], {"offer": 40, "ask": 40, "stall": 20, "test": 20, "warn": 0})
        self.assertEqual(got[1], {"agree": 60 - 12 - 10, "offer": 40 - 12 + 10, "ask": 20, "stall": 10, "test": 12, "warn": -12})
        self.assertEqual(got[2], {"ask": 10 - 4 - 8, "stall": 10 + 8 + 10, "test": 10 + 4, "warn": 20 - 20})
        self.assertEqual({x["score"] for x in got[3]}, {40})
        self.assertEqual(got[4], ["ask", "offer"], "two with one score: the seed picks, and not always the same")

    def test_the_strongest_feeling_and_the_cue(self):
        got = node("""
          say([T.strongest(who({ trust: 1 })), T.strongest(who({ trust: -2 })), T.strongest(who({ trust: 3, fear: -3 })), T.strongest(who({ trust: 3, suspicion: 3 })), T.strongest(who({ affection: -4, respect: 3 })),
            [5, 3, 2, 1, 0].map((p) => T.bandOf(p, R).id), T.cueFor(scene({ patience: 2 }, { fear: 3 }), 'a', 'stall', 'q', R), T.inWords(who({ trust: 3, fear: -1, affection: 5 })), T.inWords(who())]);""")
        self.assertEqual(got[:6], ["none", "trust-", "fear-", "suspicion+", "affection-", ["plenty", "plenty", "thin", "last", "last"]])
        self.assertIn(got[6], {f"{a}. {b[0].upper()}{b[1:]}, {c}." for a in RULES["looks"]["fear+"] for b in RULES["moves"]["stall"]["says"] for c in RULES["closes"]["thin"]})
        self.assertEqual((got[7]["mood"], got[7]["feelings"]), ("Friendly", ["deeply fond of you", "trusting", "a little unafraid"]))
        self.assertEqual(got[8]["feelings"], [])


class Ends(unittest.TestCase):

    def test_a_talk_is_opened_with_the_people_as_they_are(self):
        got = node("""
          const ready = (more = {}) => { const s = { ...scene({ state: 'ready', cast: ['a', 'b'], objections: [], ...more }), people: {} }; return s; };
          const a = { id: 'a', name: 'Tamsin', disposition: 9, social: { archetype: 'official', int: 14, affection: 2, fear: 1, suspicion: 2, motivations: [{ id: 'x', text: 'y', approach: 'bargain', found: true }], pitfalls: [{ id: 'q', text: 'y', approach: 'bargain' }], gates: [{ id: 'g', axis: 'fear', at: 3, text: 'z' }] } };
          const open = (s, p) => T.openScene(s, p, R); const x = open(ready(), { a }).scene; const none = open(ready(), { b: { id: 'b', name: 'Hale' } }).scene;
          say({ a: x.people.a, cast: x.cast, objections: x.objections.map((o) => o.shown), none: [none.speaker, none.people.b.archetype, none.people.b.int, none.people.b.start, none.people.b.motivations.length > 0],
            low: (({ trust, affection, start }) => [trust, affection, start])(open(ready(), { a: { ...a, disposition: 5, social: { affection: -5 } } }).scene.people.a),
            refused: [open(ready({ state: 'live' }), { a }).refused, open(ready(), {}).refused], simple: (({ interest, patience, objections }) => [interest, patience, objections])(open(ready({ simple: true, interest: 1 }), { a }).scene),
            own: open(ready({ objections: [says('o1', ['law'], false), says('o2', ['law'], true)] }), { a }).scene.objections.map((o) => o.shown), first: open(ready({ objections: [says('o1', ['law'], false), says('o2', ['law'], false)] }), { a }).scene.objections.map((o) => o.shown) });""")
        a = got["a"]
        self.assertEqual({k: a[k] for k in ("archetype", "int", "start", "trust", "affection", "respect", "fear", "suspicion", "pitfalls", "reply")},
                         {"archetype": "official", "int": 14, "start": 5, "trust": 3, "affection": 2, "respect": 0, "fear": 1, "suspicion": 2, "pitfalls": [], "reply": None})
        self.assertEqual((a["motivations"][0]["found"], a["gates"][0]["open"], got["cast"], got["objections"][0], any(got["objections"][1:])), (True, False, ["a"], True, False))
        self.assertEqual((got["none"], got["low"]), (["b", "keeper", 10, 0, True], [5, 0, 5]))
        self.assertEqual((got["refused"], got["simple"], got["own"], got["first"]), (["not_ready", "nobody"], [3, 1, []], [False, True], [True, False]))

    def test_how_it_ends(self):
        got = node("""
          const end = (at, p, more = {}) => { const s = scene(at, p); const x = T.endOf(s, { how: 'over', faction: 'f', who: 'the smith', ...more }, R); return [x.scene.end, x.by.a, x.faction]; };
          say({ each: [0, 1, 2, 3, 4, 5].map((interest) => end({ interest })), deal: end({ interest: 4 }, {}, { deal: 1 }), simple: [3, 4].map((interest) => end({ interest, simple: true })), given: end({ interest: 3, simple: true }, {}, { deal: 2 }),
            warm: [1, 2, -1, -2].map((trust) => end({}, { trust })[1]), from: end({}, { trust: 3, start: 2 })[1], cap: end({}, { trust: 5, affection: 5, start: 4 })[1], none: T.endOf(scene({ interest: 5 }), { how: 'over' }, R).faction,
            others: T.endOf(scene({ interest: 0, cast: ['a', 'b'], people: { a: who(), b: who() } }), { how: 'over' }, R).by, again: (({ refused, scene: s }) => [refused, s.state])(T.endOf(scene({ state: 'done' }), {}, R)),
            rumour: [T.endOf(scene({ interest: 4 }), { how: 'over', who: 'the smith' }, R).rumour, T.endOf(scene({ interest: 4 }), { how: 'over' }, R).rumour] });""")
        ids = ["costly_no", "no", "small", "price", "yes", "yes_more"]
        self.assertEqual(got["each"], [[{"how": "over", "deal": i, "id": ids[i]}, {0: -1, 5: 1}.get(i, 0), {"id": "f", "by": {0: -1, 4: 1, 5: 1}[i]} if i in (0, 4, 5) else None] for i in range(6)])
        self.assertEqual((got["deal"][0]["id"], got["deal"][2]), ("no", None))
        self.assertEqual([x[0]["deal"] for x in got["simple"]] + [got["given"][0]["deal"]], [1, 4, 2])
        self.assertEqual((got["warm"], got["from"], got["cap"], got["none"], got["others"], got["again"]), ([0, 1, 0, -1], 0, 0, None, {"a": -1, "b": 0}, ["not_live", "done"]))
        self.assertIn(got["rumour"][0], [x.replace("{who}", "the smith") for x in RULES["rumours"]["yes"]])
        self.assertIn(got["rumour"][1], [x.replace("{who}", "somebody") for x in RULES["rumours"]["yes"]])

    def test_what_a_person_keeps_of_a_talk(self):
        got = node("""
          const done = (id, liveAt, p = {}) => ({ ...scene({ id, liveAt, state: 'done' }, p) });
          const A = done('A', '2026-12-01T10:00:00.000Z', { trust: 2, fear: 1, suspicion: 2 }); const B = done('B', '2026-12-02T10:00:00.000Z', { trust: -1 });
          const rec = (more = {}, social) => ({ id: 'a', name: 'Tamsin', disposition: 1, notes: 'n', ...more, ...(social ? { social } : {}) });
          const s = (r, t, by) => T.settlePerson(r, t, by); const same = (x, y) => JSON.stringify(x) === JSON.stringify(y);
          const once = s(rec(), A, 1); const both = s(once, B, 0);
          say({ once, twice: same(s(once, A, 1), once), after: same(s(both, A, 1), both), late: (({ disposition, social }) => [disposition, social.trust, social.fear, social.talks.map((t) => t.id)])(s(s(rec(), B, 0), A, 1)),
            regard: [[5, 1], [7, 1], [-5, -1], [-9, -1], [5, -1]].map(([disposition, by]) => s(rec({ disposition }), A, by).disposition), gone: same(s(rec({ id: 'z' }), A, 1), rec({ id: 'z' })),
            many: (() => { let r = rec(); for (let i = 0; i < 22; i += 1) r = s(r, done(`t${i}`, `2026-11-${10 + i}`), 0); return [r.social.talks.length, r.social.talks[0].id]; })() });""")
        self.assertEqual(got["once"], {"id": "a", "name": "Tamsin", "disposition": 2, "notes": "n", "social": {"trust": 2, "respect": 0, "fear": 1, "affection": 0, "suspicion": 2, "talks": [{"id": "A", "at": "2026-12-01T10:00:00.000Z"}]}})
        self.assertEqual((got["twice"], got["after"], got["late"], got["gone"]), (True, True, [2, -1, 0, ["B", "A"]], True))
        self.assertEqual((got["regard"], got["many"]), ([5, 7, -5, -9, 4], [20, "t2"]))

    def test_somebody_without_a_sheet_is_found_out_and_stays_so(self):
        got = node("""
          let rec = { id: 'a', name: 'Tamsin', disposition: 0 }; const ready = { ...scene({ state: 'ready', liveAt: 'x' }), people: {} };
          const s = T.openScene(ready, { a: rec }, R).scene; const way = s.people.a.motivations[0].approach;
          const t = by(s, move(way), 0).scene; const kept = T.settlePerson(rec, T.endOf(t, { how: 'over' }, R).scene, 0);
          const next = T.openScene(ready, { a: kept }, R).scene; const own = T.settlePerson({ ...rec, social: { pitfalls: [thing('p1', 'threaten'), thing('zz', 'deceive')] } }, scene({ state: 'done', liveAt: 'x' }, { pitfalls: [thing('p1', 'threaten', true)] }), 0);
          say([next.people.a.motivations[0].found, T.preview(next, move(way), R).parts.some((p) => p.why === 'motivation'), 'pitfalls' in kept.social, own.social.pitfalls.map((p) => [p.id, p.found])]);""")
        self.assertEqual(got, [True, True, False, [["p1", True], ["zz", False]]])


class Band(unittest.TestCase):

    def test_the_numbers_of_the_page_are_those_of_the_file(self):
        self.assertEqual(node("say(Sim.EXACT);"), BARS["exact"])

    def test_every_line_of_the_band_with_the_counted_seeds_and_with_one_other(self):
        got = node("""
          const party = (key) => key.split('-');
          say(Sim.CASES.map((c) => { const [p, level] = party(c.party); const seed = `g5-${p}-${level}-${c.policy}${c.token ? '-token' : ''}`;
            return [c.party, c.token ? 'token' : c.policy, ...['', 'another '].map((x) => Sim.runCase({ ...c, n: 10000, seed: x + seed, rules: R }))]; }));""")
        self.assertEqual(len(got), 20)
        for party, policy, *runs in got:
            for run in runs:
                self.assertEqual(run["n"], 10000)
                self.assertLessEqual(abs(100 * run["wins"] / 10000 - BARS["exact"][party][policy]), BARS["distance"], f"{party} {policy}")
                self.assertLessEqual(run["rolls"] / 10000, BARS["rollsAtMost"], f"{party} {policy}")


class AnotherWay(unittest.TestCase):
    """The ask for other words, what is kept of them, and what is wrong with them."""

    def test_the_ask_names_no_number_and_no_unsaid_objection(self):
        got = node("""
          const x = scene({ interest: 4, patience: 2, objections: [says('o1'), { ...says('o2'), text: 'KEPTBACK', shown: false }] },
            { name: 'Old Tom', int: 17, trust: 2, fear: -3, suspicion: 4, motivations: [{ ...thing('m1', 'appeal'), text: 'KEPTMOVES' }],
              pitfalls: [{ ...thing('p1', 'threaten'), text: 'KEPTPUTS' }], gates: [{ id: 'g', axis: 'trust', at: 3, text: 'KEPTGATE' }] });
          const ask = T.cueAsk(x, 'a', 'Looks away. Says no.', R);
          const odd = T.cueAsk(scene({}, { archetype: 'nobody' }), 'a', 'Nods.', R);
          say({ ask, odd: odd.prompt, mood: T.inWords(x.people.a), gone: T.cueAsk(x, 'b', 'Nods.', R).prompt });""")
        ask = got["ask"]
        self.assertEqual(set(ask), {"system", "prompt", "maxTokens"})
        self.assertEqual(ask["maxTokens"], 120)
        self.assertEqual(ask["system"], "You write short stage directions for a tabletop game master. No rules, no dice, no numbers.")
        for part in ("Old Tom, a careful keeper in a talk", got["mood"]["mood"], got["mood"]["text"], "What they do now: Looks away. Says no."):
            self.assertIn(part, ask["prompt"])
        self.assertNotRegex(ask["prompt"], r"\d|KEPT|\bDC\b|[Ii]nterest|[Pp]atience")
        self.assertIn("Tamsin, a stranger in a talk", got["odd"])
        self.assertIn("Somebody, a stranger in a talk", got["gone"])

    def test_what_is_kept_is_one_line_that_fits(self):
        got = node("""say([null, '', ' \\n ', ' Nods.\\n\\n Then  waits. ', 'x'.repeat(400), 'x'.repeat(299) + '\\u{1F600}'].map((t) => T.cueKept(t)));""")
        self.assertEqual(got, ["", "", "", "Nods. Then waits.", "x" * 300, "x" * 299])

    def test_faults_are_told_apart(self):
        cases = {
            "Looks away and says nothing.": [], "Surely not, their face says.": [], "Here and there a nod.": [],
            "": ["empty"], "  \n": ["empty"], "Waits 3 breaths.": ["number"], "x" * 301: ["long"], "x" * 300: [],
            "<think>They are afraid": ["thinking"], "Looks up. </think> Nods.": ["thinking"],
            "Sure! They nod.": ["preface"], "Sure, they nod.": ["preface"], "Okay. They nod.": ["preface"], "Here is a line. They nod.": ["preface"],
            "Here's one: they nod.": ["preface"], "Two short lines: they nod.": ["preface"], "They nod and say: no.": ["preface"],
            "- They nod.": ["list"], "* They nod.": ["list"], "1. They nod.": ["number", "list"],
            "**Quietly.** They nod.": [], "<think>4": ["number", "thinking"],
        }
        got = node(f"say({json.dumps(list(cases))}.map((t) => T.cueFaults(t)));")
        for (text, want), have in zip(cases.items(), got):
            self.assertEqual(have, want, text[:40])


if __name__ == "__main__":
    unittest.main()
