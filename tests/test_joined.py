"""Where two lines of the app met: casting that asks (3.10), items and called
saves on one side, effects on others, trades and the party chest on the other.

Each test holds a place that no conflict showed: what one side takes the other
gives back, what one side lays on somebody the other counts, and what either
hides stays hidden on every route.
"""
from __future__ import annotations

import copy
import json
import os
import unittest
from unittest import mock

import tests._harness  # noqa: F401  (the folder of tools)
from tests import _phone_pack as pack
import giving
import table
import trading
from tests import doors
from tests import test_casting as casting
from tests import test_v37_fix_screens as screens
from tests import test_v37_trade as trades
from tests import test_v37_effects as effects
from tests.test_items import NODE

setUpModule, tearDownModule = screens.setUpModule, screens.tearDownModule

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

    def test_the_server_reckons_a_charisma_that_is_worn_as_the_sheet_does(self):
        stone = {"id": "s", "name": "Ioun Stone (leadership)", "equipped": True, "attuned": True}
        mask = {"id": "m", "name": "My mask", "equipped": True, "effects": [{"type": "ability_set", "ability": "cha", "value": 23}]}
        packs = [[], [stone], [{**stone, "attuned": False}], [{**stone, "equipped": False}], [{**stone, "name": "My stone", "magic": "Ioun Stone (leadership)"}],
                 [stone, {**stone, "id": "s2"}], [{**stone, "attunement": False, "attuned": False}], [mask], [mask, stone], [{**mask, "attunement": True}],
                 [{**stone, "effects": mask["effects"]}]]
        scores = [{"cha": n} for n in (8, 16, 19, 20, 24)]
        rows = [{"abilities": a, "inventory": p} for a in scores for p in packs]
        got = rules(f"say({json.dumps(rows)}.map((x) => sheet(hero('paladin', 6, x)).mods.cha));")
        self.assertEqual([giving.ability_mod({**x, "classes": [{"class": "paladin", "level": 6}]}, "cha") for x in rows], got)
        self.assertEqual((got[len(packs)], got[len(packs) + 1]), (3, 4))

    def test_one_aura_of_protection(self):
        got = rules("""
          const aura = (n) => ({ id: `a${n}`, key: 'aura-of-protection', name: 'Aura of Protection', from: { name: 'Bob' }, rules: [{ type: 'save_bonus', value: n }] });
          const of = (cls, effects) => sheet(hero(cls, 6, { effects })).saves.str.mod;
          say([of('paladin', []), of('paladin', [aura(2)]), of('paladin', [aura(5)]), of('fighter', []), of('fighter', [aura(2)]), of('fighter', [aura(2), aura(5)])]);""")
        self.assertEqual([got[1] - got[0], got[2] - got[0], got[4] - got[3], got[5] - got[3]], [0, 1, 2, 5], "Charisma 18 gives 4 by itself")


WAND = {"id": "wand", "name": "Wand of Fireballs", "kind": "magic", "qty": 1, "magic": True, "rarity": "rare", "attunement": True, "attuned": True,
        "equipped": True, "charges": {"now": 3, "max": 7, "back": "1d6+1"}, "costCp": 380000, "listCp": 400000, "note": "from the tower",
        "effects": [{"type": "save_bonus", "value": 1}], "custom": True, "burdened": {"unless": "x"}, "dawn": 4}
POTIONS = {"id": "pot", "name": "Potion of Healing", "kind": "magic", "qty": 5, "costCp": 5000, "listCp": 5000, "charges": None}


class Whole(trades.Table):
    """A thing that does something is the same thing in other hands."""

    def setUp(self):
        with mock.patch.dict(trades.HEROES["ann"], inventory=[WAND, POTIONS]):
            super().setUp()

    def test_a_trade_and_the_chest(self):
        self.swapped(give=trades.sold(["wand", ("pot", 2)]))
        bobs = {i["name"]: i for i in self.disk("characters", "bob")["inventory"]}
        self.assertEqual(bobs["Wand of Fireballs"], {**WAND, "equipped": False, "attuned": False})
        self.assertEqual({k: v for k, v in bobs["Potion of Healing"].items() if k not in ("id", "equipped", "attuned")},
                         {k: v for k, v in {**POTIONS, "qty": 2}.items() if k != "id"})
        self.assertEqual(self.has("ann")[0], {"Potion of Healing": 3})
        self.way("free")
        self.offer("bob", trading.CHEST, trades.sold(["wand"]))
        self.offer("cid", trading.CHEST, {}, trades.sold(["wand"]))
        self.assertEqual([i for i in self.disk("characters", "cid")["inventory"] if i["name"] == WAND["name"]],
                         [{**WAND, "equipped": False, "attuned": False}])

    def test_a_made_thing_and_a_veiled_one_through_every_hand(self):
        """Each field of a made thing comes along. A veiled one stays its look and keeps its token."""
        made = {"id": "made", "name": "Longsword of the Tides", "kind": "magic", "qty": 1, "base": "Longsword", "rarity": "rare", "bonus": 1, "magical": True,
                "magic": "Flame Tongue", "attunement": True, "effects": [{"type": "save_bonus", "value": 1}], "text": "Salt water runs off it.",
                "strength": "Str 13", "stealth": "Disadvantage", "costCp": 420000, "listCp": 420000, "made": {"seed": 7, "parts": ["tides"]}}
        look = {"id": "look", "name": "A grey ring", "kind": "gear", "qty": 1, "equipped": True, "costCp": 0, "text": "Cold.", "note": "from the well",
                "strength": "Str 13", "stealth": "Disadvantage", "veil": "u-0123456789abcdef"}
        ann = self.disk("characters", "ann")
        self.sandbox.write_record("characters", "ann", {**ann, "inventory": [made, look]})
        self.before = self.sum()
        self.swapped(give=trades.sold(["made", "look"]))
        self.way("free")
        self.offer("bob", trading.CHEST, trades.sold(["made", "look"]))
        self.assertEqual({i["name"] for i in self.disk("chests", "camp")["inventory"]}, {made["name"], look["name"]})
        self.offer("cid", trading.CHEST, {}, trades.sold(["made", "look"]))
        got = {i["name"]: i for i in self.disk("characters", "cid")["inventory"]}
        bare = lambda i: {k: v for k, v in i.items() if k not in ("equipped", "attuned")}      # noqa: E731
        self.assertEqual(bare(got[made["name"]]), made)
        self.assertEqual(bare(got[look["name"]]), {k: v for k, v in look.items() if k != "equipped"})
        self.assertLessEqual(set(got[look["name"]]), set(table.VEIL_KEYS))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_a_hoard_goes_into_the_chest_whole_and_sells_for_the_same(self):
        self.keeps = False
        pile = rules("""
          const { rollHoard, applyToCharacter } = await import(app + 'modes/dm/loot.js');
          const [tables, magicItems] = [await read('dm-tables.json'), await book('magic-items')];
          const h = Array.from({ length: 40 }, (_, seed) => rollHoard({ tables, magicItems, cr: 12, seed })).find((x) => x.items.length > 1 && x.valuables.length);
          say(applyToCharacter({}, h));""")
        self.ask("loot", "dm", items=[{k: v for k, v in i.items() if k != "id"} for i in pile["inventory"]], coins=pile["currency"])
        chest = self.disk("chests", "camp")["inventory"]
        self.assertTrue(any(i.get("charges") or i.get("effects") or i.get("rarity") for i in chest))
        less = lambda rows: sorted(json.dumps({k: v for k, v in i.items() if k not in ("id", "equipped", "attuned")}, sort_keys=True) for i in rows)
        self.assertEqual(less(chest), less(pile["inventory"]))
        self.way("free")
        self.offer("bob", trading.CHEST, {}, trades.sold([(i["id"], i.get("qty", 1)) for i in chest]))
        got = [i for i in self.disk("characters", "bob")["inventory"] if i["id"] not in ("lamp", "arr")]
        self.assertEqual(less(got), less(pile["inventory"]))


DUST = {"id": "dust", "name": "Diamond dust", "qty": 2, "valueGp": 100, "kind": "gem"}


class OnThePhone(doors.Doors, screens.Table):
    """Ann's own phone and the DM's desk, on a real server."""

    def table(self, **more):
        super().table()
        fight = {**self.disk("encounters", "current"), "edit": 5}
        self.keep("encounters", fight)
        spells = ["stoneskin", "hold-person", "bless", "bane"]
        self.keep("characters", {**self.disk("characters", "ann"), "classes": [{"class": "wizard", "level": 9}], "inventory": [DUST], "hasMaterials": ["focus"],
                                 "spells": {"known": spells, "prepared": spells}, **more})

    def asked(self, page):
        page.wait_for_selector(".action-sheet .cast-asks")
        return " ".join(page.locator(".action-sheet .cast-asks li").all_inner_texts())

    def test_first_asked_then_paid_once_and_all_of_it_back(self):
        self.table(concentration="Fly", concentrationId="old")
        before = self.disk("characters", "ann")
        ann = self.phone("ann", self.ann)
        ann.route("**/api/give", lambda r: r.fulfill(status=403, content_type="application/json", body='{"error": "The DM has giving switched off."}'))
        self.cast(ann, "Stoneskin")
        said = self.asked(ann)
        self.assertIn("Fly", said)
        self.assertIn("Diamond dust", said)
        self.assertEqual(self.spent(), {}, "asked first")
        self.anyway(ann)
        ann.wait_for_selector(".give-who")
        self.assertEqual(self.spent(), {}, "and it is not paid for before somebody gets it")
        self.pick(ann, "Bob")
        self.told(ann, "What Stoneskin cost is back.")
        self.came(self.spent, {})
        now = self.disk("characters", "ann")
        for key in ("inventory", "concentration", "concentrationId"):
            self.assertEqual(now[key], before[key], key)
        self.assertEqual((now.get("slotTurn"), now.get("toGive")), (None, None))
        self.assertEqual(self.story("concentration_broken"), [])
        # And once more: the turn's slot is not used up, so only the same two are asked.
        ann.unroute("**/api/give")
        ann.wait_for_timeout(600)
        self.cast(ann, "Stoneskin")
        self.assertNotIn("this turn", self.asked(ann))
        self.anyway(ann)
        self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Stoneskin"])
        now = self.disk("characters", "ann")
        self.assertEqual((self.spent(), now["inventory"][0]["qty"], now["concentration"]), ({"4": 1}, 1, "Stoneskin"))
        self.came(lambda: [e["payload"]["spell"] for e in self.story("concentration_broken")], ["Fly"])

    def test_the_answer_to_the_payment_is_lost_and_it_is_pressed_again(self):
        self.table()
        ann = self.phone("ann", self.ann)
        ann.wait_for_timeout(500)
        gone = []

        def lose(route):
            if route.request.method != "PUT" or len(gone) > 2:
                return route.fallback()
            if not gone:
                route.fetch()
            gone.append(1)
            route.abort()
        ann.route("**/api/characters/ann*", lose)
        self.cast(ann, level=1)
        ann.wait_for_selector(".action-sheet .cast-asks, .give-who")
        if ann.locator(".cast-asks").count():
            self.anyway(ann)
        self.pick(ann, "Bob")
        self.came(self.spent, {"1": 1})
        ann.wait_for_timeout(1500)
        if ann.locator(".action-sheet").count() == 0 and not self.has("bob"):
            self.cast(ann)
            ann.wait_for_selector(".give-who")
            self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Bless"])
        self.assertEqual(self.spent(), {"1": 1})
        self.came(lambda: self.disk("characters", "ann").get("toGive"), None)

    def pressed_again(self, first, second):
        """The look after the lost answer is lost too: the page has the old hero, so the second press
        is a new act. What is given is what the first one paid for."""
        self.table()
        self.keep("characters", {**self.disk("characters", "ann"), "hasMaterials": ["focus"], "spells": {"known": ["longstrider"], "prepared": ["longstrider"]},
                                 "slotState": {}, "toGive": None})
        self.keep("characters", {**self.disk("characters", "bob"), "effects": []})
        ann = self.phone("ann", self.ann)
        ann.wait_for_timeout(500)
        lost = {"on": True, "put": 0}

        def lose(route):
            if not lost["on"]:
                return route.fallback()
            if route.request.method == "PUT":
                lost["put"] += 1
                if lost["put"] == 1:
                    route.fetch()
            return route.abort()
        ann.route("**/api/characters/ann*", lose)
        self.cast(ann, "Longstrider", level=first)
        self.pick(ann, "Bob")
        self.came(self.spent, {str(first): 1})
        ann.wait_for_selector(".action-sheet", state="detached")
        ann.wait_for_timeout(2500)
        self.assertEqual((len(self.disk("characters", "ann")["toGive"]), self.has("bob")), (1, []))
        self.assertFalse(ann.evaluate("async () => (await import('/core/store.js')).getState().character.toGive"), "the page has not heard")
        lost["on"] = False
        self.cast(ann, "Longstrider", level=second)
        self.pick(ann, "Bob")
        if first != second:                     # paid from another slot: who gets that is asked again
            self.told(ann, "paid for the first time you pressed")
            self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Longstrider"])
        self.came(lambda: self.disk("characters", "ann").get("toGive"), None)
        self.assertEqual((self.spent(), self.disk("characters", "bob")["effects"][0]["level"]), ({str(first): 1}, first))
        self.overview(ann)
        self.assertEqual(ann.locator("button:text-is('Take it back')").count(), 0)

    def test_the_look_after_a_lost_answer_is_lost_too(self):
        self.pressed_again(1, 1)

    def test_and_another_slot_is_chosen_the_second_time(self):
        self.pressed_again(2, 1)

    def test_what_waits_on_the_desk_is_not_crowded_out_by_the_journal(self):
        self.table()
        dm = self.desk()
        got = dm.evaluate("""async () => {
          const runner = await import('/modes/dm/runner.js'); const { db } = await import('/core/db.js');
          const fight = (await db.get('encounters', 'current')).fightId;
          const at = (n) => new Date(Date.now() + n).toISOString();
          const cast = (n, act) => ({ id: `e-${act}`, ts: at(n), type: 'spell_cast', characterId: 'ann', fightId: fight, campaignId: 'c',
            payload: { spell: 'Hold Person', act, ask: { save: 'wis', dc: 13, half: false, damage: [], targets: 1, spellId: 'hold-person' } } });
          const line = (n, more = {}) => ({ id: `j-${n}`, ts: at(n), type: 'journal', characterId: 'ann', campaignId: 'c', payload: { text: 'A check', ...more } });
          const waits = async () => { await runner.hearCasts(); return runner.castsWaiting().map((x) => x.id); };
          const out = [];
          await db.appendEvents([cast(0, 'stays'), cast(1, 'back'), line(2, { back: 'back' })]);
          out.push(await waits());
          await db.appendEvents(Array.from({ length: 90 }, (_, i) => line(10 + i)));
          out.push(await waits());
          return out; }""")
        self.assertEqual(got, [["e-stays"], ["e-stays"]])

    def test_the_dm_is_not_asked_for_a_spell_that_was_taken_back(self):
        self.table()
        ann, dm = self.phone("ann", self.ann), self.desk()
        self.cast(ann, "Hold Person", level=2)
        self.shows(dm, "Ann cast Hold Person: WIS save", ".cast-call")
        ann.wait_for_selector(".give-who")
        ann.keyboard.press("Escape")
        self.told(ann, "What Hold Person cost is back.")
        self.until(dm, "() => !document.querySelector('.cast-call')")
        self.assertEqual(self.spent(), {})

    def test_bless_is_in_the_save_the_dm_calls(self):
        self.table()
        self.keep("characters", {**self.disk("characters", "bob"), "effects": [{**screens.BANE, "id": "b-1"}]})
        call = {"id": "s-1", "ability": "dex", "dc": 12, "label": "Fireball", "showDc": False, "damage": 20, "type": "fire", "half": True,
                "targets": ["c2"], "answers": {}}
        fight = self.disk("encounters", "current")
        row = next(c["id"] for c in fight["combatants"] if c.get("characterId") == "bob")
        self.keep("encounters", {**fight, "call": {**call, "targets": [row]}})
        bob = self.phone("bob", self.bob)
        bob.evaluate("location.hash = '#now'")
        self.falls(bob, 0.52)
        bob.click(".save-ask button:has-text('Roll it'):visible")
        self.shows(bob, "Bane", "#rollcards")
        self.came(lambda: [e["payload"]["total"] for e in self.story("save_rolled")], [11 + 1 - 3])

    def test_two_kinds_of_ending_in_one_step(self):
        """The DM's own timer and a spell from a hero end with the same turn, each once, and one Back undoes both."""
        self.table()
        dm = self.desk()
        self.request("POST", "/api/give", {"act": "act-hold-0001", "do": "give", "key": "bane", "by": "ann", "to": [{"row": "c5"}]}, token=self.dm)
        self.came(lambda: [e["name"] for e in self.disk("encounters", "current").get("effects", {}).get("c5", [])], ["Bane"])

        def now():
            rec = self.disk("encounters", "current")
            return ([t["name"] for t in rec.get("timers") or []],
                    [e["name"] for e in (rec.get("effects") or {}).get("c5", []) if not e.get("over")], rec["round"], rec["turn"])
        ends = self.disk("encounters", "current")["effects"]["c5"][0]["ends"]
        # To the turn on which Bane runs out: the next step ends it.
        fight = self.disk("encounters", "current")
        at = [c["id"] for c in fight["combatants"]].index(ends["of"])
        steps = (ends["round"] - fight["round"]) * 5 + at - fight["turn"] - (ends.get("when") != "end")
        self.next(dm, steps)
        self.came(now, ([], ["Bane"], *divmod(fight["round"] * 5 + fight["turn"] + steps, 5)))
        dm.evaluate("([on, whose, at]) => import('/modes/dm/runner.js').then(async (m) => { await m.addEffect(on, 'Marked', { at, whose, turns: 1 }); m.publish(); })",
                    ["c5", ends["of"], ends.get("when") or "start"])
        self.came(lambda: now()[0], ["Marked"])
        before = now()
        self.next(dm)
        self.came(lambda: now()[:2], ([], []))
        dm.wait_for_timeout(400)
        self.assertEqual(self.story("effect_ended"), [], "what lies on a foe is not told in the Story")
        dm.click("button[data-keep='fight:back']")
        self.came(now, before)
        self.next(dm)
        self.came(lambda: now()[:2], ([], []))
        self.assertEqual(before[0], ["Marked"])
        self.assertEqual(dm.crashed, [])

    def picture(self, page, name):
        if os.environ.get("JOIN_SHOTS"):
            page.wait_for_timeout(400)
            page.screenshot(path=f"{os.environ['JOIN_SHOTS']}/{name}.png")

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)

    def test_an_evening(self):
        """Bless on a friend, the save the DM calls against a Fireball, what the fire ends, and a wand that changes hands."""
        super().table()
        self.keep("encounters", {**self.disk("encounters", "current"), "edit": 5})
        self.keep("characters", {**self.disk("characters", "bob"), "inventory": [{**WAND, "effects": [], "attunement": True}]})
        ann, bob, dm = self.phone("ann", self.ann), self.phone("bob", self.bob), self.desk()
        self.cast(ann, level=1)
        ann.wait_for_selector(".give-who")
        self.picture(ann, "1-ann-gives-bless")
        self.fits(ann)
        self.pick(ann, "Bob")
        self.told(ann, "Bless given")
        self.shows(bob, "Bless", "[data-door='defences']")
        self.overview(bob)
        self.shows(bob, "Bless", effects.PANEL)
        # The DM's Fireball.
        self.press(dm, "Call for a save")
        dm.click(".call-form button.pick:text-is('Dex')")
        dm.fill("[data-keep^='call:dc:']", "15")
        dm.fill("[data-keep^='call:damage:']", "12")
        dm.click(".call-picks button:text-is('Everyone')")
        dm.click(".call-form button:text-matches('^Ask ')")
        self.shows(bob, "Dexterity save", ".save-ask")
        self.shows(bob, "Roll it +1 +1d4", ".save-ask")
        self.picture(bob, "2-bob-is-asked")
        self.fits(bob)
        self.falls(bob, 0.52)                                   # an 11, and a 3 of Bless
        bob.click(".save-ask button:has-text('Roll it'):visible")
        self.shows(bob, "Bless", "#rollcards")
        self.picture(bob, "3-bob-rolled")
        self.came(lambda: [e["payload"]["total"] for e in self.story("save_rolled")], [11 + 1 + 3])
        ann.fill(".save-ask input:visible", "4")
        ann.click(".save-ask button:text-is('Send'):visible")
        dm.wait_for_function("() => /passed|saved|made/i.test(document.querySelector('.call-open')?.innerText || '')")
        self.shows(dm, "Apply to 2", ".call-open")             # both answers are here, not Bob's alone
        self.picture(dm, "4-desk-has-the-answers")
        dm.click(".call-open button:text-matches('^Apply to ')")
        self.came(lambda: [self.disk("characters", w)["hp"]["current"] for w in ("ann", "bob")], [20 - 12, 28 - 6])
        # The fire hit Ann, who holds Bless: one save, and with it Bless leaves Bob.
        self.overview(ann)
        self.falls(ann, 0.06)
        ann.locator(".focus-note").scroll_into_view_if_needed()
        self.picture(ann, "5-ann-keeps-it-or-not")
        ann.click(".focus-note button:has-text('Roll it')")
        self.came(lambda: self.has("bob"), [])
        self.came(lambda: len(self.story("concentration_broken")), 1)
        self.came(lambda: len(self.story("effect_ended")), 1)
        # Bob's wand goes to Ann.
        bob.click("#modes [data-place='pack']")
        pack.trades(bob)
        self.press(bob, "Trade or give")
        bob.select_option(".trade-whos select", "ann")
        bob.click(".trade-thing label:has-text('Wand of Fireballs')")
        self.picture(bob, "6-bob-offers")
        self.fits(bob)
        self.press(bob, "Offer this gift")
        # Her turn is on: a trade waits, and the number brings it up.
        ann.wait_for_selector(".card-up")
        if not ann.locator(".trade-word").count():
            ann.click(".card-more")
        self.press(ann, "Look")
        self.picture(ann, "7-ann-is-asked")
        self.fits(ann)
        ann.click(".trade-one button:text-matches('^Yes')")
        self.press(dm, "Look")
        self.press(dm, "Approve")
        self.came(lambda: [i["name"] for i in self.disk("characters", "ann").get("inventory") or []], [WAND["name"]])
        its = self.disk("characters", "ann")["inventory"][0]
        self.assertEqual((its["charges"], its["attuned"], its["listCp"]), (WAND["charges"], False, WAND["listCp"]))
        ann.click("#modes [data-place='pack']")
        self.until(ann, "() => [...document.querySelectorAll('.p-thing')].some((n) => n.innerText.includes('Wand of Fireballs'))")
        self.picture(ann, "8-ann-has-the-wand")
        self.fits(ann)
        self.assertEqual((ann.crashed, bob.crashed, dm.crashed), ([], [], []))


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
