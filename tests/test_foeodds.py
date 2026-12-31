"""The chances the players are shown against a foe, and what they must not be shown.

The DM's page works them out ahead and writes them into the fight. The first half
lays the real dice face by face and counts: what a phone is told is what the DM's
page then rolls. The second half is a table with one server, where a phone reads
the fight as every phone does.
"""
from __future__ import annotations

import json
import unittest

from tests._harness import table
from tests.test_items import NODE, ask, data
from tests.test_link import hero
from tests.test_v37_fight import Table, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

FIGURES = {"ac", "initMod", "monsterId", "stat", "conSave", "xp", "resistances", "immunities", "vulnerabilities"}
SPELLS = ["fire-bolt", "sacred-flame", "shatter", "hold-person", "enthrall"]
CASTER = {"classes": [{"class": "wizard", "level": 5}], "spells": {"known": SPELLS, "prepared": SPELLS}}
SWORD = {"inventory": [{"id": "ls", "name": "Longsword", "kind": "weapon", "category": "Martial Melee Weapons",
                        "damage": "1d8 slashing", "equipped": True, "qty": 1}]}

START = """
const odds = await import(app + 'core/foeodds.js');
const fc = await import(app + 'core/forecast.js');
const fight = await import(app + 'core/fight.js');
const acts = await import(app + 'core/heroacts.js');
const { derive } = await import(app + 'core/derive.js');
const sources = { equipment: await read('compendium/equipment.json'), classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'),
  backgrounds: await read('compendium/backgrounds.json'), species: await read('compendium/species.json'), feats: await read('compendium/feats.json'), homebrew: [], tableRules: null };
const numbers = (await read('spell-mechanics.json')).mechanics;
const spells = await read('compendium/spells.json');
const monsters = await read('compendium/monsters.json');
const say = (x) => console.log(JSON.stringify(x));
const [kim, ann] = HEROES;
const flank = { plus: 2, words: '+2' };
const all = [kim, ann].map((h) => odds.blowsOf(derive(h, sources), { spells, numbers, flank }));
const row = (id, m, more = {}) => ({ id, kind: 'monster', side: 'enemy', name: id, monsterId: m, ac: monsters.find((x) => x.id === m)?.ac, hp: 20, hpMax: 20, conditions: [], ...more });
const about = (rows, more = {}) => ({ show: 'numbers', rows, statOf: (c) => monsters.find((m) => m.id === c.monsterId) || null, modOf: fight.saveMod,
  acOf: (c) => c.ac, lain: () => null, inAura: [], naturals: false, ...more });
// The d20s as they are laid, and every other die on a 1.
const laid = (faces) => { const left = [...faces]; const die = (sides) => (sides === 20 && left.length ? left.shift() : 1); return { die, d: die }; };
const near = (a, b) => Math.abs(a - b) < 0.00501;      // what is shown has two decimals
const bad = [];
let seen = 0;
const check = (ok, ...what) => { seen += 1; if (!ok && bad.length < 12) bad.push(what); };
""".replace("HEROES", json.dumps([{**hero("kim", "Kim"), **SWORD}, {**hero("ann", "Ann"), **CASTER}]))


def numbers_in(x):
    """Every number in a payload, and every name something is kept under."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from numbers_in(v)
    elif isinstance(x, list):
        for v in x:
            yield from numbers_in(v)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield x


@unittest.skipUnless(NODE, "Node is not installed")
class AsTheDiceFall(unittest.TestCase):
    def test_a_blow_hits_as_often_as_it_is_told_to(self):
        got = ask(START + """
          const d = derive(kim, sources);
          const rows = [5, 12, 15, 21, 37].map((ac) => row(`c${ac}`, 'goblin-warrior', { ac }));
          const out = odds.oddsFor(all, about(rows));
          for (const c of rows) for (const atk of d.attacks) for (const by of [null, flank]) for (const lean of [{}, { advantage: true }, { disadvantage: true }]) {
            const told = odds.answerTo(out, c.id, fc.blowKey(fc.forecastAttack(atk, d, { ...lean, flank: by }).toHit));
            const two = lean.advantage || lean.disadvantage;
            let [hits, n] = [0, 0];
            for (let a = 1; a <= 20; a += 1) for (let b = 1; b <= (two ? 20 : 1); b += 1) {
              // As the DM's page judges it: fightdesk.js, the line of a swing.
              const { roll } = acts.rollAttack(atk, d, { ...lean, flank: by, rng: laid([a, b]) });
              n += 1;
              if (roll.nat !== 1 && (roll.nat === 20 || roll.total >= c.ac)) hits += 1;
            }
            check(told && near(told.p, hits / n), c.id, atk.name, lean, told, hits / n);
          }
          say({ bad, seen });""")
        self.assertEqual(got["bad"], [])
        self.assertGreaterEqual(got["seen"], 30)

    def test_a_save_is_failed_as_often_as_it_is_told_to(self):
        got = ask(START + """
          const rows = [row('plain', 'goblin-warrior'), row('stunned', 'goblin-warrior', { conditions: ['Stunned'] }), row('tied', 'goblin-warrior', { conditions: ['Restrained'] }),
            row('golem', 'iron-golem'), row('mage', 'archmage'), row('unknown', null)];
          for (const naturals of [false, true]) {
            const at = about(rows, { naturals });
            const out = odds.oddsFor(all, at);
            for (const c of rows) for (const { save, dc, spell } of all[1].saves) {
              const told = odds.answerTo(out, c.id, fc.saveKey(save, dc), spell);
              const stat = at.statOf(c);
              const edge = fight.foeEdge(c, { ability: save, from: { spellId: spell }, inAura: [] }, at);
              if (!stat || edge.waits) { check(told === null, c.id, spell, 'nobody can say', told); continue; }
              const two = edge.advantage || edge.disadvantage;
              let [failed, n] = [0, 0];
              for (let a = 1; a <= 20; a += 1) for (let b = 1; b <= (two ? 20 : 1); b += 1) {
                n += 1;
                const r = fight.rollEdge(edge, fight.saveMod(stat, save), laid([a, b]));
                const made = edge.fails ? false : edge.passes ? true : naturals && r.nat === 20 ? true : naturals && r.nat === 1 ? false : r.total >= dc;
                if (!made) failed += 1;
              }
              check(told && near(told.p, failed / n), c.id, spell, naturals, told, failed / n);
              check(!('need' in (told || {})), 'the die is not the player\\'s');
            }
          }
          const out = odds.oddsFor(all, about(rows));
          const { dc } = all[1].saves[0];
          say({ bad, seen, asks: all[1].saves.map((s) => [s.spell, s.save]).sort(), stunned: odds.answerTo(out, 'stunned', `save dex ${dc}`, 'sacred-flame'),
            golem: [odds.answerTo(out, 'golem', `save con ${dc}`, 'shatter')], types: ['iron-golem', 'archmage'].map((id) => monsters.some((m) => m.id === id)) });""")
        self.assertEqual(got["bad"], [])
        self.assertEqual(got["types"], [True, True])
        self.assertEqual({s for s, _ in got["asks"]}, set(SPELLS) - {"fire-bolt"})
        self.assertEqual(got["stunned"], {"p": 1})
        self.assertGreater(got["seen"], 40)

    def test_words_never_tell_more_than_a_step_of_five(self):
        # Every bonus and DC a player could put on a sheet of their own, asked of every foe there could be.
        got = ask(START + """
          const [hits, saves] = [[], []];
          for (let mod = -10; mod <= 45; mod += 1) for (const lean of [{}, { advantage: true }, { disadvantage: true }]) for (const critFrom of [18, 19, 20]) hits.push({ mod, critFrom, ...lean });
          for (let dc = 1; dc <= 45; dc += 1) saves.push({ save: 'con', dc, spell: 'x' });
          const steps = (rows, more, blows) => { const out = odds.oddsFor([blows], about(rows, { show: 'words', ...more }));
            const by = {}; rows.forEach((r) => { (by[out.rows[r.id]] ||= []).push(r.ac); }); return Object.values(by); };
          const foes = Array.from({ length: 25 }, (_, i) => row(`c${i}`, 'goblin-warrior', { ac: 5 + i }));
          const bold = foes.map((c) => ({ ...c, ac: c.ac - 13 }));      // here `ac` holds the bonus of its save
          const kinds = (more) => steps(bold, { statOf: (c) => ({ id: c.id, type: 'humanoid', traits: [], own: c.ac }), modOf: (s) => s.own, acOf: () => NaN, ...more }, { hits: [], saves });
          // And the words are true, two points up or down.
          for (const c of foes) for (const h of hits) {
            const told = odds.answerTo(odds.oddsFor([{ hits: [h], saves: [] }], about([c], { show: 'words' })), c.id, fc.blowKey(h)).word;
            const might = [-2, -1, 0, 1, 2].map((n) => fc.threeWords(fc.landsOn(h, c.ac + n)));
            check(might.includes(told), c.ac, h, told, might);
          }
          say({ bad, ac: steps(foes, {}, { hits, saves: [] }), save: kinds({}), natural: kinds({ naturals: true }) });""")
        self.assertEqual(got["bad"], [])
        self.assertEqual(got["ac"], [list(range(n, n + 5)) for n in range(5, 30, 5)])
        # Rows are met in the order of their bonus, from -8 to 16.
        for name in ("save", "natural"):
            self.assertEqual(got[name], [[-8], *[list(range(n, n + 5)) for n in range(-7, 13, 5)], [13, 14, 15, 16]], name)

    def test_what_is_not_sure_does_not_read_as_sure(self):
        got = ask(START + """
          const lean = (mod, more) => ({ mod, critFrom: 20, ...more });
          const [up, down] = [lean(5, { advantage: true }), lean(5, { disadvantage: true })];
          const out = odds.oddsFor([{ hits: [up, down], saves: [] }], about([row('easy', 'goblin-warrior', { ac: 5 }), row('hard', 'goblin-warrior', { ac: 37 })]));
          const sees = (id, h) => { const a = odds.answerTo(out, id, fc.blowKey(h)); return [a.p, fc.oddsSay(a).big, fc.oddsSay(a).small]; };
          // Hold Person against a balor: Magic Resistance.
          const [held] = all[1].saves.filter((s) => s.spell === 'hold-person');
          const balor = odds.oddsFor([{ hits: [], saves: [held] }], about([row('b', 'balor')]));
          say({ easy: sees('easy', up), hard: sees('hard', down), balor: odds.answerTo(balor, 'b', fc.saveKey(held.save, held.dc), 'hold-person') });""")
        self.assertEqual(got["easy"], [0.999, "over 99%", "almost certain, 2 or more on the die"])
        self.assertEqual(got["hard"], [0.001, "under 1%", "almost never, 20 or more on the die"])
        self.assertEqual(got["balor"], {"p": 0.001})

    def test_equal_foes_share_a_sheet_and_nothing_new_is_nothing_changed(self):
        got = ask(START + """
          const rows = [{ id: 'k', kind: 'pc', characterId: 'kim' }, { id: 'a', kind: 'pc', characterId: 'ann' }, row('g1', 'goblin-warrior'), row('g2', 'goblin-warrior'), row('g3', 'goblin-warrior', { ac: 20 })];
          const state = { fightId: 'f1', combatants: rows, odds: null };
          const desk = odds.oddsDesk();
          const how = (more = {}) => ({ ...about(rows), heroes: [kim, ann], sources, spells, numbers, ready: true, ...more });
          const one = desk.work(state, how());
          state.odds = one;
          const again = desk.work(state, how());
          // Another window's, equal in what it is made of: it stands.
          state.odds = JSON.parse(JSON.stringify(one)); const theirs = desk.work(state, how()) === state.odds;
          // A window with no spells yet leaves what one with them wrote.
          const late = odds.oddsDesk().work(state, how({ spells: null, numbers: null, ready: false })) === state.odds;
          // But not in the other way of saying it.
          const words = odds.oddsDesk().work(state, how({ spells: null, numbers: null, ready: false, show: 'words' }));
          rows[3].ac = 16;
          const moved = desk.work(state, how());
          say({ one: [one.rows, one.sheets.length], same: again === one, theirs, late, words: JSON.stringify(words), moved: moved.rows, hidden: odds.oddsFor(all, about(rows, { show: 'hidden' })), size: JSON.stringify(one).length });""")
        self.assertEqual(got["one"], [{"g1": 0, "g2": 0, "g3": 1}, 2])
        self.assertTrue(got["same"] and got["theirs"] and got["late"], got)
        self.assertNotIn('"p"', got["words"])
        self.assertIn('"word"', got["words"])
        self.assertEqual(got["moved"], {"g1": 0, "g2": 1, "g3": 2})
        self.assertIsNone(got["hidden"])
        self.assertLess(got["size"], 8000)


class TheServersPart(unittest.TestCase):
    ODDS = {"rows": {"g": 0, "k": 0, "gone": 0}, "ac": 37, "sheets": [{
        "hit 5 20 0": {"p": 0.05, "need": 20, "ac": 37}, "hit 7 20 1 +1d4": {"p": 0.1}, "save con 13": {"p": 0.2}, "save con 13 enthrall": None,
        "ac": {"p": 0.37}, "hit 5 20 0 ac 37": {"p": 0.37}, "save dex 13": {"p": 37}, "save wis 13": {"word": "AC 37"}, "save str 13": {"p": True}, "save int 13": 37}]}

    def test_only_what_an_answer_may_hold_goes_out(self):
        got = table._odds_sent(self.ODDS, {"g"}, "numbers")
        self.assertEqual(got, {"rows": {"g": 0}, "sheets": [{"hit 5 20 0": {"p": 0.05, "need": 20}, "hit 7 20 1 +1d4": {"p": 0.1},
                                                              "save con 13": {"p": 0.2}, "save con 13 enthrall": None}]})
        self.assertIsNone(table._odds_sent(self.ODDS, {"g"}, "hidden"))
        self.assertNotIn('"p"', json.dumps(table._odds_sent(self.ODDS, {"g"}, "words")))
        said = {"rows": {"g": 0}, "sheets": [{"hit 5 20 0": {"word": "Even", "p": 0.5}}]}
        self.assertEqual(table._odds_sent(said, {"g"}, "words"), {"rows": {"g": 0}, "sheets": [{"hit 5 20 0": {"word": "Even"}}]})
        for odd in (None, [], "x", {"rows": []}, {"rows": {"g": 1}, "sheets": [{}]}, {"rows": {"g": True}, "sheets": [{}, {}]}, {"rows": {"g": 0}, "sheets": [4]}):
            self.assertIsNone(table._odds_sent(odd, {"g"}, "numbers"), odd)

    def test_the_rule_is_one_a_table_can_find(self):
        rule = next(r for r in data("table-rules.json")["rules"] if r["id"] == "odds")
        self.assertEqual([o["v"] for o in rule["settings"][0]["options"]], ["numbers", "words", "hidden"])
        self.assertEqual(rule["book"]["settings"]["show"], "numbers")
        self.assertIn("Armor Class and saves", rule["settings"][0]["bookSays"])
        # What the switch cannot keep is said beside it.
        self.assertIn("Words tell them only roughly", rule["settings"][0]["bookSays"])
        self.assertIn("until you press Keep it from the players on its stat block", rule["note"])
        self.assertFalse([h for h in rule["hooks"] if h.startswith("dm:")], "it can never be a secret rule")


class AtTheTable(Table):
    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **SWORD})
        self.keep("characters", {**hero("ann", "Ann Ashdown"), **CASTER})
        goblin = next(m for m in data("compendium/monsters.json") if m["id"] == "goblin-warrior")
        saves = {k: {"score": 10, "mod": 0, "save": n} for k, n in zip(("str", "dex", "con", "int", "wis", "cha"), (41, 43, -27, 47, 49, 51))}
        self.keep("custom-monsters", {**goblin, "id": "reed", "name": "Reed Horror", "ac": 37, "initiative": -11, "abilities": saves, "dmOnly": True})

    def rule(self, show):
        camp = self.disk("campaigns", "c")
        seen = data("table-rules.json")["version"]
        rules = {"v": 1, "seen": seen, "set": {"odds": {"on": True, "settings": {"show": show}}}, "own": []}
        self.assertEqual(self.request("PUT", "/api/campaigns/c", {**camp, "tableRules": rules}, token=self.dm).status, 200)

    def sent(self, token=None):
        return self.get("/api/encounters/current", token=token or self.kim).body

    def keys(self, record):
        return {k for s in (record.get("odds") or {}).get("sheets", []) for k in s}

    def begin(self, *foes):
        dm = self.desk()
        self.fight(dm, *foes)
        return dm

    def nothing_given_away(self, got):
        foes = [c for c in got["combatants"] if c["kind"] != "pc"]
        self.assertTrue(foes)
        for c in foes:
            self.assertFalse(FIGURES & set(c), c)
        every = set(numbers_in(got))
        self.assertFalse(every & {37, -11, 41, 43, -27, 47, 49, 51}, "a figure of the foe's is in what a phone reads")
        self.assertNotIn("reed", {c.get("group") for c in foes} | every)

    def test_an_old_campaign_shows_numbers_and_an_effect_moves_them(self):
        self.assertNotIn("tableRules", self.disk("campaigns", "c"))
        dm = self.begin(("Goblin Warrior", 2), ("Reed Horror", 1))
        self.came(lambda: any(k.startswith("save con") for k in self.keys(self.sent())), True)
        got = self.sent()
        self.nothing_given_away(got)
        by = {c["name"]: c["id"] for c in got["combatants"]}
        goblin, reed = next(i for n, i in by.items() if n.startswith("Goblin")), by["Reed Horror"]
        blow = next(k for k in self.keys(got) if k.startswith("hit 5 20 0"))
        told = lambda who, key: (lambda o: o["sheets"][o["rows"][who]][key])(self.sent()["odds"])  # noqa: E731
        self.assertEqual((told(goblin, blow), told(reed, blow)), ({"p": 0.55, "need": 10}, {"p": 0.05, "need": 20}))
        self.assertEqual(len(got["odds"]["sheets"]), 2, "two goblins have one sheet")
        # The DM still has all of it.
        self.assertIn(37, [c.get("ac") for c in self.sent(self.dm)["combatants"]])
        self.assertTrue(self.sent(self.dm)["odds"])
        res = self.post("/api/give", {"act": "act-00000001", "do": "give", "key": None, "by": None, "to": [{"row": goblin}],
                                      "own": {"name": "Shield of Faith", "rules": [{"type": "ac_bonus", "value": 5}]}, "time": {"rounds": 10}}, token=self.dm)
        self.assertEqual(res.status, 200, res)
        self.came(lambda: told(goblin, blow), {"p": 0.3, "need": 15})
        self.assertEqual(dm.crashed, [])

    def test_nothing_is_written_while_nothing_changes(self):
        dm = self.begin(("Goblin Warrior", 1))
        self.came(lambda: any(k.startswith("save con") for k in self.keys(self.shared())), True)
        dm.wait_for_timeout(1500)
        before = self.shared()
        dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); for (let n = 0; n < 5; n += 1) await r.publish({ quiet: true }); }")
        dm.wait_for_timeout(500)
        self.assertEqual(self.shared(), before)

    def two(self, *foes):
        a = self.begin(*foes)
        b = self.desk()
        self.came(lambda: any(k.startswith("save con") for k in self.keys(self.shared())), True)
        b.wait_for_timeout(1500)
        for page in (a, b):
            page.evaluate("""() => { window.said = []; new MutationObserver((l) => l.forEach((m) => m.addedNodes.forEach((n) => {
              if (/last step was not kept/.test(n.textContent) && n.textContent.length < 400) window.said.push(n.textContent); }))).observe(document.body, { childList: true, subtree: true }); }""")
        return a, b

    def stronger(self, n):
        kim = self.disk("characters", "kim")
        self.assertEqual(self.request("PUT", "/api/characters/kim", {**kim, "abilities": {**kim["abilities"], "str": n}}, token=self.dm).status, 200)

    def test_two_windows_do_not_lose_a_step_over_the_odds(self):
        a, b = self.two(("Goblin Warrior", 1))
        # The first window is slow to write, so the other one's odds are there before its step.
        a.evaluate("""() => { const f = window.fetch; window.fetch = async (u, o = {}) => {
          if (o.method === 'PUT' && String(u.url || u).includes('/encounters/')) { window.writes = (window.writes || 0) + 1; await new Promise((r) => setTimeout(r, 900)); }
          return f(u, o); }; }""")
        for n, strong in enumerate((20, 8, 20)):
            at = (self.shared()["round"], self.shared()["turn"])
            a.evaluate("() => { window.writes = 0; }")
            self.stronger(strong)
            a.wait_for_function("() => window.writes > 0")
            self.press(a, "Next turn")
            self.came(lambda: (self.shared()["round"], self.shared()["turn"]) != at, True)     # noqa: B023
            a.wait_for_timeout(2500)
            now = self.shared()
            self.assertEqual(((now["round"] - 1) * 3 + now["turn"]), n + 1)
            self.assertTrue(any(k.startswith(f"hit {7 if strong == 20 else 1} ") for k in self.keys(now)), self.keys(now))
        for page in (a, b):
            self.assertEqual((page.evaluate("window.said"), page.crashed), ([], []))

    def test_two_windows_have_one_word_on_who_stands_in_an_aura(self):
        a, b = self.two(("Hobgoblin Captain", 1), ("Goblin Warrior", 1))
        ids = {c["name"]: c["id"] for c in self.shared()["combatants"]}
        goblin = next(i for n, i in ids.items() if n.startswith("Goblin"))
        told = lambda: (lambda o: next(v for k, v in o["sheets"][o["rows"][goblin]].items() if k.startswith("save con")))(self.sent()["odds"])["p"]  # noqa: E731
        before = told()
        self.press(a, "Call for a save")
        a.locator(".call-near button").first.click()
        self.came(lambda: told() != before, True)
        self.press(b, "Call for a save")
        b.locator(".call-near button[aria-pressed='true']").first.wait_for(timeout=12000)
        self.assertNotIn("near", self.sent())
        # What the other window does now is one write, not one and an answer to it.
        near, edit = told(), self.shared()["edit"]
        b.evaluate("async (id) => { const r = await import('/modes/dm/runner.js'); await r.blow(id, -1); await r.publish(); }", goblin)
        a.wait_for_timeout(2000)
        self.assertEqual((self.shared()["edit"], told()), (edit + 1, near))

    def test_a_spell_made_in_the_fight_has_its_chance(self):
        dm = self.begin(("Goblin Warrior", 1))
        self.came(lambda: any(k.startswith("save con") for k in self.keys(self.shared())), True)
        spell = {"id": "mind-crack", "name": "Mind Crack", "level": 1, "school": "Evocation", "classes": ["Wizard"], "castingTime": "Action", "range": "60 feet",
                 "duration": "Instantaneous", "text": "It hurts.", "how": {"save": "int", "half": True, "damage": [{"dice": "2d6", "type": "psychic"}]}}
        self.assertEqual(self.request("PUT", "/api/custom-spells/mind-crack", spell, token=self.dm).status, 200)
        ann, more = self.disk("characters", "ann"), [*SPELLS, "mind-crack"]
        self.assertEqual(self.request("PUT", "/api/characters/ann", {**ann, "spells": {**ann["spells"], "known": more, "prepared": more}}, token=self.dm).status, 200)
        self.came(lambda: any(k.startswith("save int") for k in self.keys(self.sent())), True)
        self.assertEqual(dm.crashed, [])

    def test_words_hold_no_figure(self):
        self.rule("words")
        dm = self.begin(("Goblin Warrior", 1), ("Reed Horror", 1))
        self.came(lambda: any(k.startswith("save con") for k in self.keys(self.sent())), True)
        for got in (self.sent(), self.shared()):
            answers = [a for s in got["odds"]["sheets"] for a in s.values() if a]
            self.assertTrue(answers)
            self.assertTrue(all(set(a) == {"word"} for a in answers), answers)
        self.nothing_given_away(self.sent())
        self.assertEqual(dm.crashed, [])

    def test_hidden_sends_nothing_and_a_change_in_the_fight_holds_at_once(self):
        self.rule("hidden")
        dm = self.begin(("Reed Horror", 1))
        dm.wait_for_timeout(1500)                                # the spells would be here by now
        self.assertNotIn("odds", self.shared())
        self.nothing_given_away(self.sent())
        self.rule("numbers")
        self.press(dm, "Next turn")
        self.came(lambda: bool(self.keys(self.sent())), True)
        dm.close()                                               # nobody is left to take them out of the fight
        self.rule("hidden")
        self.assertIn("odds", self.shared())
        self.assertNotIn("odds", self.sent())
        self.nothing_given_away(self.sent())
        self.rule("words")
        self.assertNotIn('"p"', json.dumps(self.sent().get("odds")))

    def test_another_kind_of_odds_needs_no_step_of_the_fight(self):
        """The Stage sent the fight before the page had the new rule, and not again after."""
        dm = self.begin(("Goblin Warrior", 1))
        kind = lambda: next((("words" if "word" in v else "numbers") for s in (self.sent().get("odds") or {}).get("sheets", []) for v in s.values() if v), None)  # noqa: E731
        self.came(kind, "numbers")
        for show in ("words", "numbers") * 4:
            self.rule(show)
            self.came(kind, show)
        self.assertEqual(dm.crashed, [])

    def test_a_phone_draws_the_order_without_an_armor_class(self):
        self.begin(("Reed Horror", 1))
        kim = self.open("now", token=self.kim)
        kim.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); const l = await import('/core/liveside.js').catch(() => null);
          const got = await (await fetch('/api/encounters/current', { headers: { 'X-Toon-Token': localStorage.getItem('toonanvil.token') } })).json();
          r.adopt(got); const box = document.createElement('div'); box.id = 'probe'; box.append(r.runnerPanel({ readOnly: true, characters: [], monsters: [], redraw() {} })); document.body.append(box); }""")
        said = kim.inner_text("#probe")
        self.assertIn("Reed Horror", said)
        self.assertNotRegex(said, "AC (37|NaN|undefined|null|0)")
        self.assertRegex(said, r"AC \d+", "a hero's own is still there")
        self.assertEqual(kim.crashed, [])


if __name__ == "__main__":
    unittest.main()
