"""What a table counts: how far it goes, who hears of it, and what is left of it.

A count is a rule with a `range`. Its number is in `rule-counts`, or, of a
secret one, in the DM's own record. core/trackers.js says what it means and
ruledesk.js moves it. The screens are in tests/test_trackers_played.py.
"""
from __future__ import annotations

import copy
import json
import unittest

from tests._harness import Sandbox, table
from tests.test_items import NODE, ask
from tests.test_tablerules import DESK
from tests.test_tablerules_secret import Ruled

GUILD = {"id": "own-guild1", "family": "minds", "name": "Harbour Guild", "kind": "tracker", "carried": "table", "source": {"from": "own"},
         "says": "Your standing with them.", "on": "hero", "whose": "dm", "range": [0, 20], "starts": 0,
         "steps": [{"from": 10, "says": "Master: a house of your own"}, {"from": 3, "says": "Trusted: they lend you a boat"}]}
DREAD = {"id": "own-dread1", "family": "minds", "name": "Dread", "kind": "tracker", "carried": "table", "source": {"from": "own"},
         "says": "It wears you down.", "on": "hero", "whose": "dm", "range": [0, 5], "starts": 1,
         "rules": [{"type": "check_bonus", "each": -1}], "steps": [{"from": 3, "says": "Shaken", "rules": [{"type": "speed_bonus", "value": -10}, {"type": "check_bonus", "value": -2}]}]}
DOOM = {"id": "own-doom01", "family": "minds", "name": "The marsh wakes", "kind": "tracker", "carried": "table", "source": {"from": "own"},
        "says": "Something hears them.", "on": "table", "whose": "dm", "range": [0, 6], "starts": 0, "steps": [{"from": 2, "says": "The lamps go blue"}]}

MADE = DESK + f"""
const K = await import(app + 'core/trackers.js');
globalThis.localStorage = {{ getItem: (k) => (k === 'toonanvil.role' ? 'dm' : null), setItem() {{}}, removeItem() {{}} }};
const [guild, dread, doom] = {json.dumps([GUILD, DREAD, DOOM])};
S.setState({{ characters: [{{ id: 'kim', name: 'Kim' }}, {{ id: 'bo', name: 'Bo' }}] }});
desk = await D.saveOwn(desk, guild, {{ on: true }}); desk = await D.saveOwn(desk, dread, {{ on: true }}); desk = await D.saveOwn(desk, doom, {{ on: true, secret: true }});
const rule = (id) => S.getState().tableRules.get(id);
const step = (id, hero, by, more) => D.stepCount(desk.campaign, rule(id), hero, by, more);
const kept = async () => (await db.get('rule-counts', 'camp'))?.counts ?? null;
const now = (id, hero) => T.countOf(rule(id), hero, S.getState().ruleCounts);
"""


@unittest.skipUnless(NODE, "needs node")
class TheWords(unittest.TestCase):
    def test_how_far_it_goes_and_what_it_says(self):
        got = ask(MADE + """say([[[0, -1], [0, 1], [19, 3], [20, 1], [2, -9]].map(([n, by]) => K.stepped(guild, n, by)),
            // The top came down to 20 while somebody stood on 25: plus does not move them, minus does.
            [K.stepped(guild, 25, 1), K.stepped(guild, 25, -1)], K.topOf({}), K.topOf({ range: [0, 900] }),
            [0, 3, 9, 10].map((n) => K.countWords(guild, n)), K.calledAt(K.heightAt(guild, 5)), K.heightAt(guild, 2),
            [0, 1, 3].map((n) => K.doesAt(dread, n)), K.effectSays({ type: 'attack_bonus', value: 2 }), K.effectSays({ type: 'ability_set', value: 2 }),
            K.fallsSays({ lowers: [{ at: 'long', by: 1 }, { at: 'day', by: 0 }, { at: 'noon', by: 2 }] })])""")
        self.assertEqual(got[0], [0, 1, 20, 20, 0])
        self.assertEqual(got[1:4], [[25, 24], 100, 100])
        self.assertEqual(got[4], ["0 of 20.", "3 of 20. Trusted: they lend you a boat.", "9 of 20. Trusted: they lend you a boat.", "10 of 20. Master: a house of your own."])
        self.assertEqual(got[5:7], ["Trusted", None])
        self.assertEqual(got[7], [[], ["-1 to checks"], ["-5 to checks", "Speed -10 feet"]])
        self.assertEqual(got[8:], ["+2 to attack rolls", None, "Falls by 1 at a long rest."])


@unittest.skipUnless(NODE, "needs node")
class Counting(unittest.TestCase):
    def test_a_step_is_kept_said_and_counted(self):
        got = ask(MADE + """
          const before = await kept();
          const one = await step('own-guild1', 'kim', 1, { fight }); await step('own-guild1', 'kim', -1); const none = await step('own-guild1', 'kim', -1);
          await step('own-dread1', 'bo', 1); const said = (await lines()).filter(([p]) => 'to' in p);
          say([before, one, none, await kept(), said, now('own-dread1', 'bo'), now('own-dread1', 'kim'), T.rulesOnSheet(S.getState().tableRules, 'bo', S.sources().ruleCounts).map((f) => f.effects)])""")
        before, one, none, kept, said, bo, kim, on_sheet = got
        self.assertIsNone(before, "making a count writes no number")
        self.assertEqual((one, none), ({"from": 0, "to": 1}, {"from": 0, "to": 0}))
        self.assertEqual(kept, {"own-guild1": {"heroes": {"kim": 0}}, "own-dread1": {"heroes": {"bo": 2}}})
        self.assertEqual([s[1] for s in said], ["Harbour Guild, Kim: 0 to 1, round 3", "Harbour Guild, Kim: 1 to 0", "Dread, Bo: 1 to 2"], "one that did not move writes no line")
        self.assertEqual((said[0][0], said[0][3]), ({"rule": "own-guild1", "hero": "kim", "from": 0, "to": 1, "day": 4, "round": 3}, "kim"))
        self.assertEqual((bo, kim), (2, 1))
        self.assertEqual(on_sheet, [[{"type": "check_bonus", "value": -2}]])

    def test_two_quick_presses_are_two_steps(self):
        got = ask(MADE + """await Promise.all([1, 1, 1, -1].map((by) => step('own-guild1', 'kim', by))); await Promise.all([step('own-doom01', null, 1), step('own-doom01', null, 1)]);
          say([(await kept())['own-guild1'].heroes.kim, now('own-guild1', 'kim'), (await db.get('rules-dm', 'camp')).counts])""")
        self.assertEqual(got, [2, 2, {"own-doom01": {"table": 2}}])

    def test_a_secret_one_writes_no_line_and_no_shown_count(self):
        got = ask(MADE + """const n = (await lines()).length; await step('own-doom01', 'kim', 1);
          say([(await lines()).length - n, await kept(), now('own-doom01', null), K.countsOn(S.getState().tableRules, 'kim', S.getState().ruleCounts).map((c) => c.rule.id),
            K.countsHere(S.getState().tableRules, S.getState().characters, S.getState().ruleCounts, { secret: true }).map((c) => [c.rule.id, c.rows.map((r) => [r.hero?.id ?? null, r.n])])])""")
        self.assertEqual(got, [0, None, 1, ["own-guild1", "own-dread1"],
                               [["own-doom01", [[None, 1]]], ["own-guild1", [["kim", 0], ["bo", 0]]], ["own-dread1", [["kim", 1], ["bo", 1]]]]])

    def test_off_keeps_the_count(self):
        got = ask(MADE + """await step('own-dread1', 'kim', 2); desk = await D.changeRule(await D.readDesk(), 'own-dread1', { on: false });
          const off = [T.rulesOnSheet(S.getState().tableRules, 'kim', S.getState().ruleCounts).length, await kept()]; desk = await D.changeRule(desk, 'own-dread1', { on: true });
          say([off, now('own-dread1', 'kim')])""")
        self.assertEqual(got, [[0, {"own-dread1": {"heroes": {"kim": 3}}}], 3])

    def test_who_is_overtaken_hears_of_the_newer_count(self):
        """The screen reads the counts to draw them. Another part of the page reads them a moment later, and is done later."""
        got = ask(MADE + """await step('own-dread1', 'kim', 1); const rec = await db.get('rule-counts', 'camp'); await store.put('rule-counts', { ...rec, counts: { 'own-dread1': { heroes: { kim: 4 } } } });
          const get = store.get.bind(store); let slow = 0; store.get = async (kind, id) => { if (kind === 'rule-counts') { slow += 1; await new Promise((r) => setTimeout(r, 30 * slow)); } return get(kind, id); };
          await C.heardCounts(); const [first, second] = [C.placeRules(desk.campaign), C.placeRules(desk.campaign)]; await first; const seen = now('own-dread1', 'kim'); await second; say([seen, now('own-dread1', 'kim')])""")
        self.assertEqual(got, [4, 4])

    def test_nothing_is_asked_for_where_nothing_is_counted(self):
        got = ask(DESK + """const asked = []; const get = store.get.bind(store); store.get = (kind, id) => { asked.push(kind); return get(kind, id); };
          desk = await D.changeRule(desk, 'flank', { on: true }); await C.heardCounts(); await C.placeRules(desk.campaign); say([asked.includes('rule-counts'), S.getState().ruleCounts])""")
        self.assertEqual(got, [False, None])


@unittest.skipUnless(NODE, "needs node")
class OnesOwn(unittest.TestCase):
    def test_made_changed_removed_and_taken_back(self):
        got = ask(MADE + """
          await step('own-guild1', 'kim', 6); desk = await D.readDesk();
          const own = () => desk.campaign.tableRules.own.map((r) => [r.id, r.name, r.range[1]]);
          desk = await D.saveOwn(desk, { ...guild, name: 'Quay Guild', range: [0, 4] });
          const over = D.overTop(desk, 'own-guild1', 4); const untouched = structuredClone(await kept());
          desk = await D.saveOwn(desk, { ...guild, name: 'Quay Guild', range: [0, 4] }, { lower: true });
          const lowered = [own(), structuredClone(await kept()), now('own-guild1', 'kim')];
          desk = await D.undo(desk); const back = structuredClone(await kept());
          desk = await D.removeOwn(desk, 'own-guild1'); const gone = [own().length, structuredClone(await kept()), 'own-guild1' in (await set()), D.history(desk)[0].name];
          desk = await D.undo(desk);
          say([over, untouched, lowered, back, gone, own(), await kept(), (await set())['own-guild1'], now('own-guild1', 'kim')])""")
        over, untouched, lowered, back, gone, own, kept, state, n = got
        six = {"own-guild1": {"heroes": {"kim": 6}}}
        self.assertEqual((over, untouched), ([{"id": "kim", "n": 6}], six), "nobody is moved unless it was asked")
        self.assertEqual(lowered, [[["own-guild1", "Quay Guild", 4], ["own-dread1", "Dread", 5]], {"own-guild1": {"heroes": {"kim": 4}}}, 4])
        self.assertEqual(back, six)
        self.assertEqual(gone, [1, {}, False, 'Removed "Quay Guild"'])
        self.assertEqual((sorted(own), kept, state, n), ([["own-dread1", "Dread", 5], ["own-guild1", "Quay Guild", 4]], six, {"on": True}, 6), "one press brings the rule and its count back")

    def test_what_cannot_be_saved(self):
        got = ask(MADE + """const no = (r, o) => D.saveOwn(desk, r, o).then(() => 'saved', (e) => e.message);
          say([await no({ name: '  ' }), await no({ name: 'x', rules: [{ type: 'hp_max', value: 3 }] }), await no({ ...dread, id: undefined }, { secret: true }), (await kept())])""")
        self.assertEqual(got[0], "Give it a name first.")
        self.assertIn("the most hit points", got[1])
        self.assertTrue(got[2].startswith("This cannot be secret"))

    def test_a_file_and_a_copy(self):
        """A file of rules takes the count's shape along and no number. What was counted stays with the table."""
        got = ask(MADE + "await step('own-guild1', 'kim', 2); const f = D.rulesFile(await D.readDesk()); say([JSON.stringify(f), f.own.find((r) => r.id === 'own-guild1')])")
        self.assertNotIn("kim", got[0])
        self.assertNotIn("counts", got[0])
        self.assertEqual(got[1], GUILD)


class WhatAPhoneIsSent(Ruled):
    def lay(self, *own, counts=None, dm=None):
        self.sandbox.write_record("rules-dm", "camp", {"id": "camp", **(dm or {})})
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "tableRules": {"v": 1, "set": {r["id"]: {"on": True} for r in own}, "own": list(own)}})
        self.sandbox.write_record("rule-counts", "camp", {"id": "camp", "counts": counts or {}})

    def sent(self):
        return self.get("/api/campaigns/camp", token=self.kim).body["tableRules"]["own"]

    def test_a_count_can_be_drawn_and_no_height_that_nobody_reached(self):
        self.lay({**GUILD, "lowers": [{"at": "long", "by": 1, "x": 1}], "back": "level"}, counts={"own-guild1": {"heroes": {"kim": 3}}})
        got = self.sent()[0]
        self.assertEqual({k: got.get(k) for k in ("range", "starts", "on", "whose", "back", "lowers")},
                         {"range": [0, 20], "starts": 0, "on": "hero", "whose": "dm", "back": "level", "lowers": [{"at": "long", "by": 1}]})
        self.assertEqual([s["from"] for s in got["steps"]], [3])
        self.assertNotIn(b"a house of your own", self.get("/api/campaigns", token=self.kim).raw)

    def test_only_what_a_count_can_be(self):
        bad = {"range": [[0, 101], [-1, 5], [5, 2], [0], [0, 2.5], [0, True], "0-5", {"0": 1}], "starts": [-1, 101, "2", True, 1.5], "on": ["foe", 7, ["hero"]],
               "whose": ["kim"], "back": ["noon"], "shape": ["PLANTED"], "dice": ["d6", ["d7", 7]], "lowers": [7, [{"at": "noon", "by": 1}], [{"at": "day", "by": "1"}]]}
        for key, values in bad.items():
            for value in values:
                with self.subTest(f"{key}: {value}"):
                    self.assertNotIn(key, table._count_seen({key: value}))
        self.assertEqual(table._count_seen({"dice": ["d6", "d7", "d4"], "shape": "die"}), {"dice": ["d6", "d4"], "shape": "die"})

    def test_a_player_moves_none(self):
        self.lay(GUILD, counts={"own-guild1": {"heroes": {"kim": 3}}})
        for path in ("/api/rule-counts/camp?changed=counts", "/api/rule-counts/camp", "/api/rules-dm/camp?changed=counts"):
            self.assertEqual(self.put(path, {"id": "camp", "counts": {"own-guild1": {"heroes": {"kim": 9}}}}, token=self.kim).status, 403, path)


@unittest.skipUnless(NODE, "needs node")
class TheTwins(unittest.TestCase):
    def test_the_screen_says_the_same_as_the_server(self):
        odd = [{"range": [0, 101]}, {"range": [3, 2]}, {"range": [0, 2.5]}, {"range": [0, True]}, {"range": "05"}, {"starts": True}, {"starts": -1}, {"on": ["hero"]}, {"on": "foe"},
               {"back": "noon"}, {"dice": ["d6", "d7", 4, "d20"]}, {"dice": "d6"}, {"shape": "clock"}, {"lowers": [{"at": "day", "by": 2, "x": 1}, {"at": "noon", "by": 1}, 7]}, {"lowers": {}}]
        own = [GUILD, DREAD, DOOM, *({**GUILD, **m, "id": f"own-odd{n:03}"} for n, m in enumerate(odd))]
        laid = {"v": 1, "set": {}, "own": copy.deepcopy(own)}
        with Sandbox() as box:
            box.write_record("characters", "kim", {"id": "kim"})
            box.write_record("rule-counts", "camp", {"id": "camp", "counts": {"own-guild1": {"heroes": {"kim": 4}}}})
            want = table.player_rules({"id": "camp", "tableRules": laid})
        got = ask(DESK + f"say(T.playerView({{ tableRules: {json.dumps(laid)} }}, ruled, {{ counts: {{ counts: {{ 'own-guild1': {{ heroes: {{ kim: 4 }} }} }} }} }}))")
        self.assertEqual(got, json.loads(json.dumps(want)))
        self.assertEqual(len(want["own"]), len(own))


SLEEPY = {**DREAD, "id": "own-sleep1", "name": "Sleepless", "starts": 0, "rules": [], "steps": [], "lowers": [{"at": "long", "by": 1}, {"at": "day", "by": 2}]}
NIGHTS = {**DOOM, "id": "own-night1", "name": "Watches", "steps": [], "lowers": [{"at": "long", "by": 1}]}


@unittest.skipUnless(NODE, "needs node")
class Falling(unittest.TestCase):
    def test_a_rest_a_day_and_never_twice(self):
        got = ask(MADE + f"""const F = await import(app + 'core/falls.js'); const [sleepy, nights] = {json.dumps([SLEEPY, NIGHTS])};
          const rec = {{ id: 'camp', counts: {{ 'own-sleep1': {{ heroes: {{ kim: 5, bo: 1 }} }}, 'own-night1': {{ table: 4 }} }} }}; const rules = [sleepy, nights].map((r) => ({{ ...r, state: {{ on: true, only: null, not: [] }} }}));
          const heroes = [{{ id: 'kim' }}, {{ id: 'bo' }}]; const rest = (id, characterId) => ({{ id, characterId }}); const out = []; const at = () => [rec.counts['own-sleep1'].heroes.kim, rec.counts['own-sleep1'].heroes.bo, rec.counts['own-night1'].table];
          const go = (lines, day, r = rules) => {{ const m = F.fall(rec, r, {{ lines, day, heroes }}); out.push([m.length, ...at()]); }};
          const old = [rest('a', 'kim')]; go(old, 3);                              // what came before the count was made
          const two = [...old, rest('b', 'kim'), rest('c', 'bo')]; go(two, 3);     // both slept: one night of the table
          go(two, 3); go(two, 5);                                                  // heard again; two days later
          const off = rules.map((r) => ({{ ...r, state: {{ ...r.state, on: false }} }})); rec.counts['own-sleep1'].heroes.kim = 5;
          go([...two, rest('d', 'kim')], 9, off); go([...two, rest('d', 'kim')], 9);   // what came while it was off is not made up for
          say([out, rec.heard])""")
        self.assertEqual(got[0], [[0, 5, 1, 4], [3, 4, 0, 3], [0, 4, 0, 3], [1, 0, 0, 3], [0, 5, 0, 3], [0, 5, 0, 3]])
        self.assertEqual(got[1], {"rests": ["a", "b", "c", "d"], "day": 9, "table": {"own-night1": 3}})

    def test_the_dms_screen_lets_it_fall_and_two_screens_do_it_once(self):
        got = ask(MADE + f"""const F = await import(app + 'core/falls.js'); const E = await import(app + 'core/events.js');
          desk = await D.saveOwn(desk, {json.dumps(SLEEPY)}, {{ on: true }}); await F.letFall(); await step('own-sleep1', 'kim', 4);
          await E.log('rest_long', {{}}, {{ campaignId: 'camp', characterId: 'kim' }}); await Promise.all([F.letFall(), F.letFall()]); const n = (await kept())['own-sleep1'].heroes.kim;
          const own = await db.get('rule-counts', 'camp'); await db.put('campaigns', {{ ...(await db.get('campaigns', 'camp')), day: 5 }}); await F.letFall();
          say([n, own.heard.rests.length, (await kept())['own-sleep1'].heroes.kim, now('own-sleep1', 'kim'), (await lines()).filter(([p]) => 'to' in p).map((l) => l[1])])""")
        self.assertEqual(got, [3, 1, 1, 1, ["Sleepless, Kim: 0 to 4", "Sleepless, Kim: 4 to 3", "Sleepless, Kim: 3 to 1"]])

    def test_what_was_heard_stays_on_the_server(self):
        with Sandbox() as box:
            box.write_record("characters", "kim", {"id": "kim"})
            box.write_record("campaigns", "camp", {"id": "camp", "tableRules": {"v": 1, "set": {"own-guild1": {"on": True}}, "own": [GUILD]}})
            got = table.redact_rule_counts({"id": "camp", "counts": {"own-guild1": {"heroes": {"kim": 2}}}, "heard": {"rests": ["e-1"], "day": 4}}, {"id": "p", "role": "player", "characterIds": ["kim"]})
        self.assertEqual(got, {"id": "camp", "counts": {"own-guild1": {"heroes": {"kim": 2}}}})


SWORD = {"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons", "damage": "1d8 slashing", "equipped": True, "qty": 1}
MAIL = {"id": "cm", "name": "Chain Mail", "kind": "armor", "category": "Heavy Armor", "ac": "16", "equipped": True, "qty": 1}
SHIELD = {"id": "sh", "name": "Shield", "kind": "armor", "category": "Shield", "ac": "+2", "equipped": True, "qty": 1}
WORN = f"""
const [T, V, K, I, E, {{ compendia, dataFile }}] = await Promise.all(['tablerules', 'derive', 'trackers', 'items', 'engine', 'db'].map((f) => import(app + 'core/' + f + '.js')));
const book = await dataFile('table-rules.json'); const c = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment'); c.srdEffects = await dataFile('srd-effects.json');
const S = await import(app + 'core/store.js'); const base = S.sources({{ compendium: c, homebrew: [] }});
const [sword, mail, shield] = {json.dumps([SWORD, MAIL, SHIELD])};
const kim = (inventory, more) => ({{ id: 'kim', name: 'Kim', classes: [{{ class: 'fighter', level: 5 }}], abilities: {{ str: 16, dex: 14, con: 14, int: 10, wis: 10, cha: 10 }}, hp: {{ current: 40 }}, inventory, ...more }});
const by = (set, own = []) => ({{ ...base, tableRules: T.joinRules(book, {{ v: 1, set, own }}) }});
const wear = (settings) => by({{ wear: {{ on: true, settings }} }});
const m = (it, n, more) => ({{ ...it, marks: {{ wear: n }}, ...more }});
const see = (h, s) => {{ const d = V.derive(h, s); const w = d.attacks.find((a) => a.name === 'Longsword'); return [w ? w.attackBonus : null, w ? w.damageBonus : null, d.ac]; }};
const say = (x) => console.log(JSON.stringify(x));
"""


@unittest.skipUnless(NODE, "needs node")
class Wear(unittest.TestCase):
    def test_what_a_mark_takes(self):
        got = ask(WORN + """const all = [m(sword, 2), m(mail, 1), m(shield, 1)];
          say([see(kim([sword, mail, shield]), base), see(kim(all), base), see(kim(all), wear()), see(kim(all), wear({ weapon: 'both', armor: 'none' })), see(kim(all), wear({ weapon: 'damage' })),
            see(kim([m(sword, 1, { bonus: 1 })]), wear()), see(kim([m(mail, 9)]), wear({ most: 10 })), see(kim([mail, m(shield, 5)]), wear({ most: 10 })),
            see(kim([m(sword, 3), m(mail, 3), sword]), wear({ end: 'broken' })), see(kim([m(sword, 3), m(mail, 3)]), wear({ end: 'broken' })), V.derive(kim([m(sword, 3)]), wear({ end: 'broken' })).inventory[0].equipped])""")
        self.assertEqual(got[0], [6, 3, 18])
        self.assertEqual(got[1], got[0], "a rule that is off counts no mark")
        self.assertEqual(got[2:5], [[4, 3, 16], [4, 1, 18], [6, 1, 16]])
        self.assertEqual(got[5], [6, 4, 12], "a +1 sword with one mark")
        self.assertEqual(got[6][2], 12, "worn mail is never worse than none")
        self.assertEqual(got[7][2], 16, "nor a shield")
        self.assertEqual(got[8], [6, 3, 12], "the whole one still swings")
        self.assertEqual(got[9], [None, None, 12])
        self.assertTrue(got[10], "it is still in the hand")

    def test_a_table_without_it_has_the_same_sheet_to_the_letter(self):
        got = ask(WORN + """const h = kim([sword, mail, shield]); const text = (x) => JSON.stringify(x, (k, v) => (typeof v === 'function' ? undefined : v));
          say([text(V.derive(h, base)) === text(V.derive(h, by({}))), text(V.derive(h, base)) === text(V.derive(h, wear())), 'tablePools' in V.derive(h, wear())])""")
        self.assertEqual(got, [True, True, False])

    def test_the_marks_are_said_wherever_the_thing_is_shown(self):
        got = ask(WORN + "say([I.wearSays(m(sword, 2), wear().tableRules), I.wearSays(m(mail, 3), wear({ end: 'broken' }).tableRules), I.wearSays(m(sword, 2), by({}).tableRules), I.wearSays(sword, wear().tableRules), I.wearSays(m(sword, 2, { veil: 'v1' }), wear().tableRules)])")
        self.assertEqual(got, ["2 of 3 marks, \u22122 to attack rolls", "3 of 3 marks, of no use until it is mended", "", "", ""])

    def test_one_of_a_stack_is_marked_alone(self):
        got = ask(WORN + """const h = { inventory: [{ ...sword, qty: 5 }] }; const one = K.markOne(h, 'ls', 'wear', (n) => n + 1, 'new'); const after = structuredClone(h.inventory);
          K.markOne(h, 'new', 'wear', (n) => n - 1, 'x'); say([one.id, after.map((i) => [i.id, i.qty, i.equipped, i.marks ?? null]), h.inventory.map((i) => [i.id, i.qty, i.marks ?? null]), K.markOne(h, 'gone', 'wear', () => 1, 'y')])""")
        self.assertEqual(got, ["new", [["new", 1, True, {"wear": 1}], ["ls", 4, False, None]], [["new", 1, {"wear": 0}], ["ls", 4, None]], None])

    def test_nobody_says_what_a_veiled_thing_is(self):
        got = ask(WORN + "say([I.wearOf(m(sword, 2, { veil: 'v1' }), wear().tableRules), I.wearOf(m({ ...sword, kind: 'gear' }, 2), wear().tableRules), see(kim([m(sword, 2)]), wear())[0]])")
        self.assertEqual(got, [None, None, 4])

    def test_a_marked_thing_is_told_apart_and_shown(self):
        from tools import trading
        worn = {**SWORD, "marks": {"wear": 1}}
        self.assertNotEqual(trading.look(SWORD), trading.look(worn))
        self.assertIn("marks", trading.THING_FIELDS)
        got = ask("const { sameThing } = await import(app + 'core/trade.js'); console.log(JSON.stringify([sameThing(" + json.dumps(SWORD) + "," + json.dumps(worn) + "), sameThing(" + json.dumps(worn) + "," + json.dumps(worn) + ")]))")
        self.assertEqual(got, [False, True])


PIN = {"id": "own-pin001", "family": "magic-items", "name": "Dawnpin", "kind": "tracker", "source": {"from": "own"}, "says": "", "on": "item", "whose": "dm", "range": [0, 3], "starts": 0,
       "steps": [{"from": 1, "says": "Awake", "rules": [{"type": "ac_bonus", "value": 1}]}, {"from": 2, "says": "Shining", "rules": [{"type": "save_bonus", "value": 2}, {"type": "resistance", "types": ["fire"]}]}, {"from": 3, "says": "PLANTED", "rules": [{"type": "speed_bonus", "value": 10}]}]}


@unittest.skipUnless(NODE, "needs node")
class Growing(unittest.TestCase):
    def test_it_gives_what_it_has_reached_while_it_is_in_use(self):
        got = ask(WORN + f"""const pin = {json.dumps(PIN)}; const s = by({{ 'own-pin001': {{ on: true }} }}, [pin, {{ ...pin, id: 'own-pin002', name: 'Other', steps: [{{ from: 1, says: 'x', rules: [{{ type: 'ac_bonus', value: 4 }}] }}] }}]); const off = by({{}}, [pin]);
          const it = (n, more) => ({{ id: 'p', name: 'Dawnpin', kind: 'gear', equipped: true, qty: 1, marks: {{ 'own-pin001': n }}, ...more }});
          const look = (x, src = s) => {{ const d = V.derive(kim([x]), src); return [d.ac, d.saves.wis.mod, d.resistances, d.speeds.walk]; }};
          say([look(it(0)), look(it(1)), look(it(2)), look(it(2, {{ equipped: false }})), look(it(2, {{ attunement: true }})), look(it(2, {{ attunement: true, attuned: true }})), look(it(2), off), look(it(2, {{ veil: 'v' }})), T.rulesOnSheet(s.tableRules, 'kim', {{ counts: {{ 'own-pin001': {{ table: 2 }} }} }}).length])""")
        none, one, two = [12, 0, [], 30], [13, 0, [], 30], [13, 2, ["fire"], 30]
        self.assertEqual(got, [none, one, two, none, none, two, none, none, 0])

    def test_which_can_become_more_by_level(self):
        got = ask(WORN + f"""const pin = {json.dumps(PIN)}; pin.steps[1].level = 5; pin.steps[2].level = 6; const s = by({{ 'own-pin001': {{ on: true }} }}, [pin]); const off = by({{}}, [pin]);
          const at = (n, src = s, level = 5) => K.readyThings(src.tableRules, [pin], [{{ ...kim([{{ id: 'p', name: 'Dawnpin', qty: 1, marks: {{ 'own-pin001': n }} }}, sword]), classes: [{{ class: 'fighter', level }}] }}]).map((x) => [x.item.id, x.level, x.height.says]);
          say([at(0), at(1), at(2), at(2, s, 6), at(1, s, 4), at(1, off), K.readyThings(null, undefined, [])])""")
        self.assertEqual(got, [[], [["p", 5, "Shining"]], [], [["p", 6, "PLANTED"]], [], [], []])

    def test_one_height_up_and_what_a_phone_is_then_sent(self):
        got = ask(MADE + f"""const pin = {json.dumps(PIN)}; for (const id of ['kim', 'bo']) await db.put('characters', {{ id, name: id, inventory: [{{ id: 'p-' + id, name: 'Dawnpin', equipped: true, qty: 1 }}] }});
          desk = await D.saveOwn(desk, pin, {{ on: true }}); const r = rule('own-pin001'); const at = async (id) => (await db.get('characters', id)).inventory[0].marks ?? null; const up = (id, by) => D.raiseThing(desk.campaign, r, id, 'p-' + id, by);
          const out = []; const note = async (went) => out.push([went, await at('kim'), await at('bo'), (await kept())?.['own-pin001'] ?? null]);
          await note(await up('kim', 0)); await note(await up('bo', 0)); await note(await up('kim', 1)); await note(await up('kim', 1)); await note(await up('bo', 1)); await note(await up('kim', -1)); await note(await up('kim', 1)); await note(await up('kim', 1)); await note(await up('kim', 1));
          say([out, await D.raiseThing(desk.campaign, r, 'kim', 'gone', 1).catch((e) => e.message), D.thingsOf(r, await db.list('characters')).map((t) => [t.hero.id, t.n])])""")
        k = "own-pin001"
        self.assertEqual([[w["from"], w["to"], a and a[k], b and b[k], c and c["table"]] for w, a, b, c in got[0]],
                         [[0, 0, 0, None, None], [0, 0, 0, 0, None], [0, 1, 1, 0, 1], [1, 2, 2, 0, 2], [0, 1, 2, 1, 2], [2, 1, 1, 1, 1], [1, 2, 2, 1, 2], [2, 3, 3, 1, 3], [3, 3, 3, 1, 3]])
        self.assertEqual(got[1:], ["That thing is not in the pack any more.", [["kim", 3], ["bo", 1]]])


class AHeightNobodyReached(Ruled):
    def test_is_in_no_byte_a_phone_is_sent(self):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "tableRules": {"v": 1, "set": {PIN["id"]: {"on": True}}, "own": [PIN]}})
        self.sandbox.write_record("rule-counts", "camp", {"id": "camp", "counts": {PIN["id"]: {"table": 2}}})
        got = self.get("/api/campaigns/camp", token=self.kim)
        self.assertEqual([s["from"] for s in got.body["tableRules"]["own"][0]["steps"]], [1, 2])
        self.assertNotIn(b"PLANTED", got.raw)


@unittest.skipUnless(NODE, "needs node")
class Pools(unittest.TestCase):
    def test_a_night_brings_back_what_comes_back_and_nothing_else(self):
        got = ask(WORN + """const own = (id, back, top = 2) => ({ id, name: 'Second Wind', kind: 'tracker', source: { from: 'own' }, says: 'x', on: 'hero', whose: 'player', shape: 'points', range: [0, top], starts: top, back });
          const all = ['short', 'long', 'level', 'never'].map((b, i) => own('own-pool0' + i, b)); const on = Object.fromEntries(all.map((r) => [r.id, { on: true }])); const s = by(on, all); const off = by({}, all);
          const spent = { 'Second Wind': 0, 'rule:own-pool00': 0, 'rule:own-pool01': 0, 'rule:own-pool02:5': 1, 'rule:own-pool03': 0 }; const h = kim([], { resourceState: spent });
          const left = (hero, src = s) => (V.derive(hero, src).tablePools || []).map((p) => p.current); const rest = (f, src) => ({ ...h, ...f(h, V.derive(h, src), {}).patch });
          const d = V.derive(h, s); const night = rest(E.longRest, s); const nap = rest(E.shortRest, s); const away = rest(E.longRest, off);
          say([left(kim([])), left(h), d.resources.filter((r) => r.name === 'Second Wind').length, d.tablePools.map((p) => p.key), left(night), night.resourceState['Second Wind'] ?? null, left(nap), left(away), Object.keys(away.resourceState),
            left({ ...h, classes: [{ class: 'fighter', level: 6 }] }), rest(E.longRest, base).resourceState, 'tablePools' in V.derive(h, base)])""")
        full, h, twins, keys, night, wind, nap, away, kept, grown, plain, none = got
        self.assertEqual((full, h, twins), ([2, 2, 2, 2], [0, 0, 1, 0], 1), "a class's own pool of the same name stays its own")
        self.assertEqual(keys, ["rule:own-pool00", "rule:own-pool01", "rule:own-pool02:5", "rule:own-pool03"])
        self.assertEqual((night, wind, nap), ([2, 2, 1, 0], None, [2, 0, 1, 0]))
        self.assertEqual((away, len(kept)), ([0, 0, 1, 0], 4), "off overnight and on again: still spent")
        self.assertEqual(grown, [0, 0, 2, 0], "a new level")
        self.assertEqual((sorted(plain), none), (sorted(kept), False))

    def test_a_hero_without_such_points_wakes_as_ever(self):
        got = ask(WORN + "const h = kim([], { resourceState: { 'Second Wind': 0 } }); say(E.longRest(h, V.derive(h, base), {}).patch.resourceState)")
        self.assertEqual(got, {})


@unittest.skipUnless(NODE, "needs node")
class KeptAndCopied(unittest.TestCase):
    def test_a_campaign_kept_beside_another_takes_its_counts_and_marks_along(self):
        """Heroes get a new id when one of that id is there already, and what was counted is under the new one."""
        from tests.test_v37_fix_keeps import Rules as Keeps
        got = Keeps.node(self, """
          const [real, box] = [new MemoryAdapter(), new MemoryAdapter()]; const kinds = t.BACKUP_KINDS.filter((k) => k !== 'encounters');
          for (const [store, name] of [[real, 'There'], [box, 'Here']]) {
            await store.put('campaigns', { id: 'c', name, active: true, tableRules: { v: 1, set: { 'own-d': { on: true, not: ['bo'] } }, own: [] } });
            await store.put('characters', { id: 'kim', name, campaignId: 'c', classes: [], inventory: [{ id: 'p', name: 'Pin', marks: { wear: 2, 'own-p': 1 } }], resourceState: { 'rule:own-q': 1 } });
          }
          await box.put('rule-counts', { id: 'c', counts: { 'own-d': { heroes: { kim: 3 } }, 'own-t': { table: 2 } }, heard: { rests: ['e-1'], day: 4 } });
          await t.keepIn(real, await t.contentsOf(box, kinds), new Map());
          const who = (await bare(real, 'characters')).find((h) => h.name.startsWith('Here')); const counts = (await bare(real, 'rule-counts'))[0];
          console.log(JSON.stringify([who.id !== 'kim', counts.id === who.campaignId, counts.counts['own-d'].heroes[who.id], Object.keys(counts.counts['own-d'].heroes).length, counts.counts['own-t'], who.inventory[0].marks, who.resourceState]));
        """)
        self.assertEqual(got, [True, True, 3, 1, {"table": 2}, {"wear": 2, "own-p": 1}, {"rule:own-q": 1}])

    def test_who_is_gone_is_not_counted(self):
        got = ask(MADE + f"""desk = await D.saveOwn(desk, {json.dumps(SLEEPY)}, {{ on: true }}); await step('own-sleep1', 'kim', 2);
          say(K.countsHere({{ list: desk.rules.list.filter((r) => r.id === 'own-sleep1') }}, [{{ id: 'bo', name: 'Bo' }}], {{ counts: await kept() }}, {{ secret: true }}).map((x) => x.rows.map((r) => [r.hero.id, r.n])))""")
        self.assertEqual(got, [[["bo", 0]]])


if __name__ == "__main__":
    unittest.main()
