"""A rule of the table counts on a sheet, and how many items a hero may attune to.

The layer of core/derive.js: every rule that is on, moves a number and is for
this hero gives its effects as a feature does, and is named there.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask, data

STRESS = {"id": "own-stress", "name": "Stress", "kind": "tracker", "on": "hero", "says": "It wears you down.", "range": [0, 10], "starts": 0,
          "rules": [{"type": "check_bonus", "each": -1}],
          "steps": [{"from": 2, "says": "Shaken", "rules": [{"type": "speed_bonus", "value": -5}]}, {"from": 4, "says": "Lost", "rules": [{"type": "save_bonus", "value": -2}]}]}
MARSH = {"id": "own-marsh1", "name": "Marsh air", "kind": "effect", "says": "The air is thick.",
         "rules": [{"type": "speed_bonus", "value": -10}, {"type": "ac_bonus", "value": -1}]}
BAD = [{"type": "hp_max", "value": 9}, {"type": "hp_bonus", "value": 9}, {"type": "ability_set", "ability": "str", "value": 30},
       {"type": "ability_increase", "ability": "str", "value": 4}, {"type": "spell_dc", "value": 5},
       {"type": "ability_substitution", "replace": "str", "with": "cha"}]

SHEETS = """
const { MemoryAdapter, initDb, db, compendia, dataFile } = await import(app + 'core/db.js');
await initDb({ inject: new MemoryAdapter() });
const T = await import(app + 'core/tablerules.js'); const S = await import(app + 'core/store.js'); const D = await import(app + 'core/ruledesk.js');
const { derive } = await import(app + 'core/derive.js'); const { canAttune } = await import(app + 'core/items.js'); const { forgeParty } = await import(app + 'core/pregen.js');
const book = await read('table-rules.json');
const c = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'); c.srdEffects = await dataFile('srd-effects.json');
const bare = S.sources({ compendium: c, homebrew: [] });
const party = forgeParty(8, bare, 7).map((h, i) => ({ ...(h.character || h), id: 'h' + i }));
const lay = (set = {}, own = []) => T.joinRules(book, { v: 1, seen: T.RULES_VERSION, set, own });
const by = (rules, ruleCounts) => ({ ...bare, tableRules: rules, ...(ruleCounts ? { ruleCounts } : {}) });
const kim = { ...party[0], id: 'kim', inventory: [], effects: [] };
// What a spell needs is another thing for a table that never laid down a rule (castgear.js), and has its own test.
const text = (x) => JSON.stringify(x, (k, v) => (k === 'castGear' ? undefined : v)); const same = (a, b) => text(a) === text(b);
const say = (x) => console.log(JSON.stringify(x));
"""


def on(*rules):
    return json.dumps({r["id"]: {"on": True} for r in rules}), json.dumps(list(rules))


@unittest.skipUnless(NODE, "needs node")
class TheLayer(unittest.TestCase):
    def test_off_after_on_and_no_rules_at_all_give_the_same_sheet(self):
        got = ask(SHEETS + f"""const own = {json.dumps([MARSH, STRESS])}; const off = lay({{ 'own-marsh1': {{ on: false }}, 'own-stress': {{ on: false }} }}, own); const is = lay({{ 'own-marsh1': {{ on: true }} }}, own);
          say(party.map((h) => {{ const was = derive(h, bare); return [undefined, null, lay(), off].every((r) => same(derive(h, by(r)), was)) && !same(derive(h, by(is)), was) && same(derive(h, by(off)), was); }}))""")
        self.assertEqual(got, [True] * 8)

    def test_it_counts_and_is_named(self):
        laid, own = on(MARSH)
        got = ask(SHEETS + f"""const was = derive(kim, bare), now = derive(kim, by(lay({laid}, {own})));
          const f = now.features.find((x) => x.id === 'rule:own-marsh1');
          say([now.speeds.walk - was.speeds.walk, now.ac - was.ac, f && [f.name, f.origin, f.text], now.features.length - was.features.length])""")
        self.assertEqual(got, [-10, -1, ["Marsh air", "Table rule", "The air is thick."], 1])

    def test_no_rule_reaches_a_score_a_dc_or_the_most_hit_points(self):
        """Put into the store by hand, past the server's guard."""
        one = {**MARSH, "rules": BAD, "steps": [{"from": 0, "says": "x", "rules": BAD}]}
        laid, own = on(one)
        got = ask(SHEETS + f"""say(party.map((h) => {{ const [was, now] = [derive(h, bare), derive(h, by(lay({laid}, {own})))];
          return ['abilities', 'mods', 'hp', 'saveDcs', 'spellcasting', 'saves', 'attacks'].every((k) => same(was[k], now[k])); }}))""")
        self.assertEqual(got, [True] * 8)

    def test_its_words_and_its_name_teach_nothing(self):
        """The words of a homebrew feature are read for training, and a name for a second attack. A rule's are not."""
        one = {**MARSH, "name": "Extra Attack", "says": "All gain proficiency with martial weapons, heavy armor and shields."}
        laid, own = on(one)
        got = ask(SHEETS + f"""const gear = [{{ id: 'p', name: 'Plate Armor', kind: 'armor', category: 'Heavy Armor', ac: '18', qty: 1, equipped: true }}];
          say(party.map((h) => [bare, by(lay({laid}, {own}))].map((s) => derive({{ ...h, inventory: gear }}, s))).every(([a, b]) => same([a.untrained, a.attacksPerAction], [b.untrained, b.attacksPerAction])))""")
        self.assertTrue(got)

    def test_whom_it_is_for_is_obeyed_and_the_page_says_the_same(self):
        got = ask(SHEETS + f"""const own = [{json.dumps(MARSH)}]; const heroes = party.slice(0, 3); const walk = (rules) => heroes.map((h) => derive(h, by(rules)).speeds.walk - derive(h, bare).speeds.walk);
          const go = (more) => {{ const rules = lay({{ 'own-marsh1': {{ on: true, ...more }} }}, own); return [walk(rules), D.whatMoves(heroes, bare, by(rules)).map((m) => [m.hero.id, m.moves.find((x) => x.name === 'Speed')]).map(([id, x]) => [id, x.now - x.was])]; }};
          say([go({{ only: ['h1'] }}), go({{ not: ['h1'] }}), go({{ only: [] }})])""")
        self.assertEqual(got, [[[0, -10, 0], [["h1", -10]]], [[-10, 0, -10], [["h0", -10], ["h2", -10]]], [[0, 0, 0], []]])

    def test_a_secret_rule_moves_nothing(self):
        got = ask(SHEETS + f"""const rules = T.joinRules(book, {{ v: 1, set: {{}}, own: [] }}, {{ dm: {{ hidden: {{ set: {{ 'own-marsh1': {{ on: true }} }}, own: [{json.dumps(MARSH)}] }} }} }});
          say([rules.get('own-marsh1').state.on, same(derive(kim, by(rules)), derive(kim, bare))])""")
        self.assertEqual(got, [True, True])

    def test_a_count_becomes_numbers(self):
        got = ask(SHEETS + f"""const r = {json.dumps(STRESS)}; const f = (n) => T.effectsFor(r, n);
          say([f(0), f(1), f(3), f(4).length, [-2, 1.5, '3', null, NaN].map((n) => f(n).length),
            T.effectsFor({{ rules: [{{ type: 'ac_bonus', value: 1 }}, {{ type: 'ac_bonus', value: 1, needsArmor: true }}, {{ type: 'x', value: 2, each: 3, evil: 1 }}, {{ type: 'spell_dc', value: 1 }}, 7] }}, 2), T.effectsFor({{}}, 1)])""")
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], [{"type": "check_bonus", "value": -1}])
        self.assertEqual(got[2], [{"type": "check_bonus", "value": -3}, {"type": "speed_bonus", "value": -5}])
        self.assertEqual(got[3], 3)
        self.assertEqual(got[4], [0] * 5)
        self.assertEqual(got[5], [{"needsArmor": False, "type": "ac_bonus", "value": 1}, {"type": "ac_bonus", "value": 1, "needsArmor": True}, {"type": "x", "value": 8}])
        self.assertEqual(got[6], [])

    def test_whose_count_it_is(self):
        """Kept in `rule-counts`; what nobody has counted yet stands where the rule starts."""
        got = ask(SHEETS + f"""const r = {json.dumps(STRESS)}; const counts = {{ counts: {{ 'own-stress': {{ table: 7, heroes: {{ kim: 3, h1: -1 }} }} }} }};
          const at = (more, c = counts) => T.countOf({{ ...r, ...more }}, 'kim', c);
          const dex = (c) => derive(kim, by(lay({{ 'own-stress': {{ on: true }} }}, [r]), c)).checks.dex.bonus;
          say([at({{}}), at({{ on: 'table' }}), at({{}}, null), at({{ starts: 2 }}, null), at({{ starts: 2 }}, {{ counts: {{}} }}), T.countOf(r, 'h1', counts), T.countOf(r, 'constructor', counts), dex(counts), dex(undefined)])""")
        self.assertEqual(got, [3, 7, 0, 2, 2, 0, 0, -3, 0])

    def test_hit_points_wait_for_nothing_and_nobody_changes_while_the_rules_are_not_here(self):
        laid, own = on(MARSH)
        got = ask(SHEETS + f"say(party.map((h) => same(derive(h, by(undefined)).hp, derive(h, by(lay({laid}, {own}))).hp)))")
        self.assertEqual(got, [True] * 8)


ITEMS = [{"id": f"i{n}", "name": f"Ring {n}", "qty": 1, "kind": "magic", "attunement": True, "attuned": n < 3} for n in range(5)]


@unittest.skipUnless(NODE, "needs node")
class Attunement(unittest.TestCase):
    def test_the_limit_is_the_tables(self):
        got = ask(SHEETS + f"""const items = {json.dumps(ITEMS)}; const h = (n) => ({{ ...kim, inventory: items.map((i, k) => ({{ ...i, attuned: k < n }})) }});
          const rule = (limit) => by(lay({{ attunement: {{ settings: {{ limit }} }} }})); const own = {{ customFeatures: [{{ name: 'Deep magic', level: 1, effects: [{{ type: 'attunement', value: 4 }}] }}] }};
          const go = (n, src, more = {{}}) => {{ const hero = {{ ...h(n), ...more }}; const d = derive(hero, src); const may = canAttune(hero, items[4], d); return [d.attuned, d.attunementLimit, may.ok, may.says]; }};
          say([go(3, bare), go(0, rule(1), own), go(3, rule(5)), go(4, rule(5)), go(5, rule(5)), go(3, rule(2)), go(1, rule(1)), go(3, by(lay()))])""")
        self.assertEqual([g[:3] for g in got], [[3, 3, False], [0, 4, True], [3, 5, True], [4, 5, True], [5, 5, False], [3, 2, False], [1, 1, False], [3, 3, False]])
        self.assertEqual(got[0][3], "Attuned to 3 things already. End one first.")
        self.assertEqual(got[5][3], "Attuned to 3 things already, and this table allows 2. End 2 first.")

    def test_the_setting_is_built(self):
        r = next(r for r in data("table-rules.json")["rules"] if r["id"] == "attunement")
        self.assertNotIn("waits", r["settings"][0])
        self.assertIn("proficiency", r["note"], "the half that is not built is said")

    def test_who_is_over(self):
        got = ask(SHEETS + f"""const heroes = [{{ ...kim, name: 'Kim', inventory: {json.dumps(ITEMS)} }}, {{ ...party[1], name: 'Bo', inventory: [] }}];
          const at = (limit) => D.overAttuned(heroes, by(lay({{ attunement: {{ settings: {{ limit }} }} }}))); say([at(2), at(3)])""")
        self.assertEqual(got, [[{"id": "kim", "name": "Kim", "has": 3, "most": 2}], []])


if __name__ == "__main__":
    unittest.main()
