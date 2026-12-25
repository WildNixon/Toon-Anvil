"""Where two lines of the app met: casting that asks (3.10), items and called
saves on one side, effects on others, trades and the party chest on the other.

Each test holds a place that no conflict showed: what one side takes the other
gives back, what one side lays on somebody the other counts, and what either
hides stays hidden on every route.
"""
from __future__ import annotations

import copy
import json
import unittest


import tests._harness  # noqa: F401  (the folder of tools)
import table

from tests import test_casting as casting
from tests.test_items import NODE

LOAD = """
const owed = await import(app + 'core/owed.js');
const given = (await read('effects.json'));
const list = given.effects || given;
const cat = Object.values(list).filter((x) => x.spell);
// As payCast() writes it down.
const pay = (h, id, how, more = {}) => {
  const out = agree(h, id, how, { turn: 'f|1|a', ...more });
  if (!out.ok) return out;
  const holds = out.hero.concentration && out.hero.concentrationId !== h.concentrationId;
  return { ...out, hero: owed.owe(out.hero, { act: 'a-1', name: spell(id).name, spell: id, level: out.level, took: casting.tookBy(h, out, how, sheet(h)),
    ...(holds ? { was: owed.heldNow(h), held: out.hero.concentrationId } : {}) }) };
};
// What is nothing may be written as null, {} or 0.
const bare = (h) => JSON.stringify(Object.keys(h).sort().map((k) => [k, h[k]])
  .map(([k, v]) => [k, k === 'inventory' ? [...v].sort((a, b) => (a.id < b.id ? -1 : 1)) : v && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.entries(v).filter(([, x]) => x)) : v])
  .filter(([, v]) => v && JSON.stringify(v) !== '{}'));
"""


def rules(script):
    return casting.rules(LOAD + script)


@unittest.skipUnless(NODE, "node is not installed")
class TakenBack(unittest.TestCase):
    """A cast called off in the giving gives back all that it took."""

    def test_every_spell_that_is_given_and_every_way_to_pay(self):
        got = rules("""
          const stones = { id: 'dust', name: 'Diamond dust', qty: 3, valueGp: 100, kind: 'gem' };
          const out = { odd: [], cast: 0, things: 0, turns: 0, ended: 0 };
          for (const s of cat.filter((x) => spells.some((y) => y.id === x.spell))) {
            for (const cls of ['cleric', 'warlock', 'sorcerer']) for (const held of [null, 'Bless']) {
              const h = hero(cls, 20, { slotState: { 1: 1 }, slotTurn: { turn: 'f|1|a', spells: ['Shield'] }, inventory: [stones, { id: 'x', name: 'Rope', qty: 1 }],
                ...(held ? { concentration: held, concentrationId: 'old', concentrationClock: { id: 'old', name: held, level: 1 } } : {}) });
              const how = cls === 'warlock' && spell(s.spell).level && spell(s.spell).level < 6 ? { pact: true } : {};
              const paid = pay(h, s.spell, how);
              if (!paid.ok) continue;
              out.cast += 1;
              const took = paid.hero.toGive[0].took;
              if (took?.things) out.things += 1;
              if (took?.turn) out.turns += 1;
              if (took?.ended) out.ended += 1;
              const back = owed.giveBack(paid.hero, 'a-1').hero;
              if (bare(back) !== bare(h)) out.odd.push([s.spell, cls, held, bare(h), bare(back)]);
            }
          }
          say(out);""")
        self.assertEqual(got["odd"], [])
        self.assertGreater(got["cast"], 300)
        for part in ("things", "turns", "ended"):
            self.assertGreater(got[part], 0, part)

    def test_a_material_that_was_a_whole_entry_or_part_of_one(self):
        got = rules("""
          const h = (qty) => hero('cleric', 9, { inventory: [{ id: 'd', name: 'Diamond dust', qty, valueGp: 100, kind: 'gem', notes: 'from Vex' }] });
          say([1, 4].map((qty) => { const paid = pay(h(qty), 'stoneskin', {});
            return [paid.ok, paid.used, paid.hero.inventory.map((x) => x.qty), owed.giveBack(paid.hero, 'a-1').hero.inventory]; }));""")
        for (ok, used, left, back), qty in zip(got, (1, 4)):
            self.assertTrue(ok)
            self.assertEqual((used[0]["qty"], left), (1, [qty - 1] if qty > 1 else []))
            self.assertEqual(back, [{"id": "d", "name": "Diamond dust", "qty": qty, "valueGp": 100, "kind": "gem", "notes": "from Vex"}])

    def test_a_slot_made_of_sorcery_points_and_the_mark_of_another_turn(self):
        got = rules("""
          const full = { 1: 4, 2: 3, 3: 3, 4: 1 };
          const h = hero('sorcerer', 7, { slotState: full, madeSlots: { 1: 1 }, slotTurn: { turn: 'f|1|a', spells: [] } });
          const paid = pay(h, 'jump', {});
          const later = { ...paid.hero, slotTurn: { turn: 'f|2|a', spells: ['Shield'] } };
          say([paid.ok, left(h)[0], left(paid.hero)[0], left(owed.giveBack(paid.hero, 'a-1').hero)[0], owed.giveBack(paid.hero, 'a-1').hero.madeSlots,
            owed.giveBack(later, 'a-1').hero.slotTurn]);""")
        self.assertEqual(got, [True, 1, 0, 1, {"1": 1}, {"turn": "f|2|a", "spells": ["Shield"]}])

    def test_a_long_casting_gives_the_spell_before_it_back_only_while_nothing_else_happened(self):
        got = rules("""
          const h = hero('wizard', 11, { concentration: 'Haste', concentrationId: 'old', inventory: [{ id: 'j', name: 'Jewel', qty: 1, valueGp: 1000, kind: 'gem' }] });
          const paid = pay(h, 'planar-binding', {});
          const back = owed.giveBack(paid.hero, 'a-1').hero;
          const other = owed.giveBack({ ...paid.hero, concentration: 'Fly', concentrationId: 'new', concentrationLast: null }, 'a-1').hero;
          say([paid.hero.concentration, back.concentration, back.concentrationId, back.inventory.length, other.concentration]);""")
        self.assertEqual(got, [None, "Haste", "old", 1, "Fly"])

    def test_a_spell_that_lasts_without_concentration_from_a_high_slot(self):
        got = rules("""
          const h = hero('wizard', 9, { concentration: 'Haste', concentrationId: 'old' });
          say([3, 5].map((level) => { const more = { alone: (l) => l >= 5 };
            const asks = cast(h, 'bestow-curse', { slot: { level } }, more); const out = agree(h, 'bestow-curse', { slot: { level } }, more);
            return [keys(asks), out.level, out.hero.concentration, out.events.length]; }));""")
        self.assertEqual(got, [[["concentration:Haste"], 3, "Bestow Curse", 1], [[], 5, "Haste", 0]])


@unittest.skipUnless(NODE, "node is not installed")
class Counted(unittest.TestCase):
    """What lies on somebody is in the d20, once."""

    LAID = """
      const [fight, laid, dice, market, runnerless] = await Promise.all(['core/fight', 'core/laid', 'core/dice', 'modes/shop/market', 'core/rng'].map((f) => import(app + f + '.js')));
      const lay = (name, rules_, more = {}) => ({ id: name, key: name, name, rules: rules_, ...more });
      const BLESS = lay('Bless', list.bless.rules, { hold: { by: 'hero:x', id: 'h' } });
      const BANE = lay('Bane', list.bane.rules, { harm: true });
      const HELD = lay('hold-person', list['hold-person'].rules, { harm: true });
      // d20 10, then every other die 3.
      const rng = () => { const seen = []; return { seen, die: (n) => { seen.push(n); return n === 20 ? 10 : 3; } }; };
    """

    def test_a_foes_save_the_dm_calls_and_a_cast_asks(self):
        got = rules(self.LAID + """
          const on = { bob: [BLESS], bad: [BANE], stuck: [HELD] };
          const row = (id) => ({ id, name: id, kind: 'monster', side: 'enemy', hp: 9, hpMax: 9, conditions: [] });
          const rows = ['none', 'bob', 'bad', 'stuck'].map(row);
          const lain = (r) => on[r.id] || null;
          const from = [null, { event: 'e', spellId: 'fireball', characterId: 'kim' }];
          say(from.map((f) => { const call = fight.newCall({ ability: 'dex', dc: 12, targets: rows.map((r) => r.id), damage: 10, from: f });
            const r = rng();
            fight.rollCall(call, rows, () => 2, r, (c) => fight.foeEdge(c, call, { rows, lain }));
            return [rows.map((x) => { const a = call.answers[x.id]; return a && [a.total, a.pass, a.why || null]; }), r.seen]; }));""")
        for rows, seen in got:
            none, bob, bad, stuck = rows
            self.assertEqual((none[:2], bob[:2], bad[:2]), ([12, True], [15, True], [9, False]))
            self.assertIn("Bless", bob[2])
            self.assertIn("Bane", bad[2])
            self.assertFalse(stuck[1], "held, it cannot make a Dexterity save")
            self.assertEqual(seen.count(4), 2, "each die is thrown once")

    def test_haggling(self):
        got = rules(self.LAID + """
          const way = (key) => lay('guidance', list.guidance.choices.find((c) => c.key === key).rules);
          say([[], [way('persuasion')], [way('stealth')], [BLESS], [BANE]].map((effects) =>
            derive(hero('bard', 5, { effects }), sources).skills.persuasion.dice || []));""")
        self.assertEqual([len(x) for x in got], [0, 1, 0, 0, 0])


@unittest.skipUnless(NODE, "node is not installed")
class OneSheet(unittest.TestCase):
    """derive(): items and what others gave, in one sum."""

    def test_armor_class_and_saves(self):
        got = rules("""
          const cloak = { id: 'c', name: 'Cloak of Protection', magic: true, equipped: true, attuned: true, attunement: true,
            effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }, { type: 'save_bonus', value: 1 }] };
          const laid = (id, more = {}) => ({ id, key: id, name: list[id].name, rules: list[id].rules, from: { name: 'Bob' }, ...more });
          const h = (inventory, effects) => sheet(hero('fighter', 5, { inventory, effects }));
          const of = (d) => [d.ac.total ?? d.ac, d.saves.dex.mod ?? d.saves.dex.total ?? d.saves.dex, d.speeds.walk];
          say([h([], []), h([cloak], []), h([], [laid('shield-of-faith')]), h([cloak], [laid('shield-of-faith')]),
            h([cloak], [laid('shield-of-faith'), laid('shield-of-faith', { id: 'again' })]), h([cloak], [laid('longstrider')])].map(of));""")
        base = got[0]
        self.assertEqual([[r[0] - base[0], r[1] - base[1], r[2] - base[2]] for r in got],
                         [[0, 0, 0], [1, 1, 0], [2, 0, 0], [3, 1, 0], [3, 1, 0], [1, 1, 10]])


class Hidden(unittest.TestCase):
    """What either side keeps from a player stays kept."""

    def test_the_fight(self):
        rec = {"id": "current", "started": True, "fightId": "f", "showMonsterHp": True, "asked": ["e-1"], "gone": ["x"], "notes": ["n"],
               "call": {"id": "s1", "ability": "dex", "dc": 15, "targets": ["k", "g"], "answers": {}, "parts": [{"amount": 9, "type": "fire"}],
                        "inAura": ["g"], "from": {"event": "e-1", "spellId": "fireball", "characterId": "kim"}, "showDc": False},
               "timers": [{"id": "t", "on": "g", "name": "Secret"}],
               "effects": {"g": [{"id": "a-1-0", "key": "bane", "name": "Bane", "rules": [], "from": {"name": "SECRETGIVER"}, "note": "SECRETNOTE"}],
                           "k": [{"id": "a-2-0", "key": "bless", "name": "Bless", "rules": []}]},
               "combatants": [{"id": "k", "kind": "pc", "characterId": "kim", "name": "Kim", "hp": 9, "hpMax": 9, "conditions": []},
                              {"id": "g", "kind": "monster", "name": "Goblin", "hp": 7, "hpMax": 7, "resistances": "fire", "conSave": 3,
                               "legendary": {"left": 1, "max": 3}, "conditions": []}]}
        seen = table.redact_encounter(copy.deepcopy(rec), {"id": "p-kim", "role": "player"})
        flat = json.dumps(seen)
        for word in ("asked", "gone", "notes", "e-1", "parts", "inAura", "fireball", "Secret", "resistances", "legendary", "conSave", '"dc"'):
            self.assertNotIn(word, flat)
        self.assertEqual(table.redact_encounter(rec, {"id": "d", "role": "dm"}), rec)

    def test_a_shop_a_trade_and_a_chest(self):
        shop = {"id": "s", "name": "S", "standing": 0, "factionId": "SECRETF", "custom": {"on": True, "from": 5}, "stock": [
            {"key": "a", "name": "Rope"}, {"key": "b", "name": "SECRETB", "reserve": True}]}
        kim = {"id": "p-kim", "role": "player", "characterId": "kim"}
        self.assertNotIn("SECRET", json.dumps(table.redact_shop(shop, kim)))
        for kind in ("trades", "chests", "shops", "encounters"):
            self.assertIsNot(table.PLAYER_SEES[kind], table.OPEN, kind)


if __name__ == "__main__":
    unittest.main()
