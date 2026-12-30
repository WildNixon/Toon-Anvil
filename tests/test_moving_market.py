"""A market that moves: the shelf fills again, what is bought up gets dearer,
good custom is noticed, and there are three ways to haggle.

The rules are asked in node, as tests/test_items.py does, and each answer is
held to a number worked out here by hand or by its own small sum. The screens
are read in a browser.
"""
from __future__ import annotations

import json
import re
import unittest

import tests.test_link as link
from tests import _phone_pack as pack
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_market import CAMPAIGN, CLOAK, PLATE, ROPE, SHOP, Screens as Shown

USED_UP = ["bead-of-force", "bead-of-nourishment", "dust-of-disappearance", "dust-of-dryness",
           "dust-of-sneezing-and-choking", "feather-token-anchor", "feather-token-bird", "feather-token-fan",
           "feather-token-swan-boat", "feather-token-tree", "feather-token-whip", "sovereign-glue", "universal-solvent",
           "elemental-gem", "manual-of-golems", "candle-of-invocation"]
MANY_USES = ["necklace-of-fireballs", "bag-of-beans", "deck-of-illusions"]      # priced whole, by our own choice
MARKS = {"hamlet": 2500, "village": 10000, "town": 50000, "city": 200000}

LOAD = """
const m = await import(app + 'modes/shop/market.js');
const p = await import(app + 'modes/shop/pricing.js');
const s = await import(app + 'modes/shop/stock.js');
const row = (key, qty, more = {}) => ({ key, name: key, kind: 'gear', qty, priceCp: 100, ...more });
const magic = (key, qty, rarity) => row(key, qty, { kind: 'magic', rarity });
const sale = (stockKey, day, more = {}) => ({ type: 'purchase', characterId: 'h1', payload: { shopId: 'shop-a1', stockKey, day, ...more } });
const say = (x) => console.log(JSON.stringify(x));
"""


def rules(script):
    return ask(LOAD + script)


def setUpModule():
    if link.sync_playwright is None:
        return
    link._pw = link.sync_playwright().start()
    try:
        link._browser = link.gym.launch(link._pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    link.close_browser()
    link._pw = link._browser = None


@unittest.skipUnless(NODE, "node is not installed")
class TheShelfFillsAgain(unittest.TestCase):
    """MKT-01."""

    def test_the_worked_example(self):
        got = rules("""
          const shop = { id: 'shop-a1', size: 'town', stock: [row('0-rope', 5), magic('0-cloak', 1, 'Uncommon')] };
          const log = [...Array(6).fill(0).map(() => sale('0-rope', 1)), sale('0-rope', 3), sale('0-cloak', 1)];
          const was = JSON.stringify(shop);
          const days = [1, 2, 3, 6, 10, 3, 1];
          say([days.map((d) => s.standing(shop, log, null, d).left), [0, 1, 2, 5, 6].map((d) => m.nextCart(shop, d)),
            [0, 1, 2, 3, 6, 2.5, null].map((d) => m.cartsOn(shop, d)), JSON.stringify(shop) === was]);""")
        left, following, carts, same = got
        self.assertEqual([x["0-rope"] for x in left], [0, 1, 1, 3, 5, 1, 0], "and the day may go back")
        self.assertEqual([x["0-cloak"] for x in left], [0, 1, 1, 1, 1, 1, 0])
        self.assertEqual(following, [2, 2, 6, 6, 10])
        self.assertEqual(carts, [False, False, True, False, True, False, False])
        self.assertTrue(same, "the shop's record is not written")

    def test_a_shelf_bought_empty_in_each_settlement(self):
        got = rules("""
          const out = {};
          for (const size of ['hamlet', 'village', 'town', 'city', 'camp']) {
            const shop = { id: 'shop-a1', size, stock: [row('k', 7)] };
            const log = Array(9).fill(0).map(() => sale('k', 1));
            out[size] = Array(80).fill(0).map((_, i) => [m.cartsOn(shop, i + 1), m.leftNow(shop, log, i + 1).k]);
          }
          say(out);""")
        for size, (every, brings) in {"hamlet": (10, 1), "village": (7, 1), "town": (4, 2), "city": (2, 3), "camp": (4, 2)}.items():
            with self.subTest(size):
                days = [i + 1 for i, (cart, _) in enumerate(got[size]) if cart]
                self.assertEqual({b - a for a, b in zip(days, days[1:])}, {every})
                self.assertLessEqual(days[0], every)
                have = 0                                  # nine sold of seven: short by seven, never by nine
                for day, (cart, left) in enumerate(got[size], 1):
                    if cart and day > 1:
                        have = min(7, have + brings)
                    self.assertEqual(left, have, day)
                self.assertEqual(have, 7)

    def test_a_sale_that_says_no_day_or_a_silly_one(self):
        got = rules("""
          const shop = { id: 'shop-a1', size: 'town', stock: [row('k', 3)] };
          const at = (day, look) => m.leftNow(shop, [sale('k', day)], look).k;
          say([['1', null, undefined, true, 2.5].map((d) => [at(d, 1), at(d, null)]),
            [at(-5, 1), at(-5, 2), at(1e12, 1), at(1e12, 5000), at(9, 3), at(9, null)],
            m.nextCart(shop, null)]);""")
        self.assertEqual(got[0], [[3, 2]] * 5, "left out where days are counted, and counted where none are")
        self.assertEqual(got[1], [2, 3, 2, 2, 2, 2], "below nought is day nought; a sale of a later day is sold")
        self.assertIsNone(got[2])

    def test_magic_comes_back_by_its_rarity(self):
        got = rules("""
          const rarities = ['Common', ' uncommon ', 'Rare', 'Very Rare', 'Legendary', 'Artifact', null];
          const back = rarities.map((r) => {
            let sum = 0;
            for (let n = 0; n < 60; n += 1) {
              const shop = { id: `shop-${n}`, size: 'city', stock: [magic('k', 1, r)] };
              const log = [{ type: 'purchase', payload: { shopId: shop.id, stockKey: 'k', day: 1 } }];
              sum += m.leftNow(shop, log, 9).k;                // four carts
            }
            return sum; });
          say([back, rarities.map((r) => m.comesBack(magic('k', 1, r))), m.comesBack(row('k', 1)),
            m.leftNow({ id: 'shop-a1', size: 'city', stock: [magic('k', 3, 'Common')] }, [1, 1, 1].map((d) => sale('k', d)), 4).k]);""")
        back, says, plain, three = got
        self.assertEqual((back[0], back[4:]), (60, [0, 0, 0]))
        self.assertTrue(60 > back[1] > back[2] > back[3] > 0, back)
        self.assertEqual(says, ["yes", "perhaps", "perhaps", "perhaps", "no", "no", "no"])
        self.assertEqual(plain, "yes")
        self.assertLess(three, 3, "magic comes one at a time")

    def test_a_far_day_is_quick(self):
        ms, left, last = rules("""
          const stock = Array(55).fill(0).map((_, i) => (i % 2 ? row(`k${i}`, 5) : magic(`k${i}`, 1, ['Rare', 'Very Rare', 'Legendary'][i % 3])));
          const shop = { id: 'shop-a1', size: 'city', stock };
          const log = stock.flatMap((r, i) => [sale(r.key, i), sale(r.key, 3)]);
          m.leftNow(shop, log, 10);
          const t = performance.now(); const { k1 } = m.leftNow(shop, log, 1e6); const ms = performance.now() - t;
          // A day too large to count on from stops at once: this line comes back at all.
          say([ms, k1, m.leftNow(shop, log, 1e300).k1]);""")
        self.assertLess(ms, 50)
        self.assertEqual((left, last), (5, 5))

    def test_a_shop_from_before_the_prices_were_right_is_priced_again(self):
        got = rules("""
          const catalog = await s.loadCatalog();
          const old = { id: 'o', type: 'arcane', size: 'town', name: 'Old', stock: [
            { key: '0-bag-of-holding', name: 'Renamed by the DM', kind: 'magic', priceCp: 12345, costCp: 99, qty: 1, reserve: true },
            { key: 'a1-nothing-like-it', name: ' cloak OF protection ', kind: 'magic', priceCp: 46000, costCp: 40000, qty: 2 },
            { key: '2-a-thing', name: 'In no book', kind: 'gear', priceCp: 777, costCp: 5, qty: 1 },
            { key: '3-dust-of-dryness', name: 'Dust of Dryness', kind: 'magic', priceCp: 46000, costCp: 40000, qty: 1 }] };
          const was = JSON.stringify(old);
          const once = s.priceAgain(old, catalog); const twice = s.priceAgain(once.shop, catalog);
          const has = { factionId: null, haggle: {}, standing: 0 };
          const without = (k) => { const { [k]: gone, ...rest } = has; return rest; };
          say([once, JSON.stringify(twice.shop) === JSON.stringify(once.shop), twice.changed, JSON.stringify(old) === was,
            [old, once.shop, has, without('factionId'), without('haggle'), without('standing'), { ...without('haggle'), priced: true },
              s.makeShop(catalog, 'general', 'town')].map(s.wasPricedBefore)]);""")
        once, same, changed, untouched, offered = got
        self.assertEqual([(i["priceCp"], i["costCp"], i["qty"]) for i in once["shop"]["stock"]],
                         [(46000, 40000, 1), (46000, 40000, 2), (777, 5, 1), (23000, 20000, 1)])
        self.assertEqual((once["shop"]["stock"][0]["name"], once["shop"]["stock"][0]["reserve"]), ("Renamed by the DM", True))
        self.assertEqual((once["changed"], once["unknown"], once["shop"]["priced"]), (2, 1, True))
        self.assertEqual((same, changed, untouched), (True, 0, True))
        self.assertEqual(offered, [True, False, False, True, True, True, False, False])

    def test_what_is_used_up_is_half_price(self):
        got = rules("""
          const book = await read('compendium/magic-items.json');
          say(book.filter((i) => s.usedUp(i)).map((i) => [i.id, s.magicPrice(i) * 2 === s.RARITY_CP[s.rarityOf(i)],
            /^potion/i.test(i.kind) || /ammunition/i.test(`${i.qualifier} ${i.name}`)]));""")
        self.assertEqual(sorted(i for i, _, known in got if not known), sorted(USED_UP))
        self.assertEqual([i for i, half, _ in got if i in USED_UP and not half], [])
        self.assertEqual([i for i, _, _ in got if i in MANY_USES], [])


@unittest.skipUnless(NODE, "node is not installed")
class DemandAndCustom(unittest.TestCase):
    """MKT-02."""

    def test_what_is_bought_up_gets_dearer_and_eases_back(self):
        got = rules("""
          const here = (day, regionId = 'r1', regionMod = 1) => ({ day, regionId, regionMod });
          const bought = (n, day, more = {}) => Array(n).fill(0).map(() => sale('x', day, { good: 'rope', regionId: 'r1', ...more }));
          const f = (log, h) => m.demandFor('rope', log, h);
          const shop = { id: 'shop-a1', size: 'city', standing: 2, custom: { on: false, from: 0 } };
          say([[0, 1, 2, 10, 40].map((n) => f(bought(n, 5), here(5)).factor), [5, 6, 14, 15, 4].map((d) => f(bought(1, 5), here(d))),
            [{ regionId: 'r2' }, { good: 'torch' }, { good: undefined }, { regionId: undefined }, { day: '5' }, { day: 4.5 }].map((x) => f(bought(3, 5, x), here(5)).factor),
            [f(bought(3, 5), here(5, null)).factor, f(bought(3, 5), here(null)).factor, f(bought(3, 5), m.hereOf(null)).factor],
            m.askingPrice({ id: 'shop-a1' }, { name: 'Rope', priceCp: 100 }, bought(1, 5), here(5)).priceCp,
            m.askingPrice(shop, { name: ' ROPE', priceCp: 1500 }, [...bought(3, 5), ...bought(1, 2),
              { type: 'haggle', characterId: 'h1', payload: { shopId: 'shop-a1', attitude: 10, day: 1 } }], here(5, 'r1', 1.2), 'h1')]);""")
        self.assertEqual(got[0], [1, 1.05, 1.1, 1.5, 1.5])
        self.assertEqual([(x["factor"], x["steps"], x["bought"]) for x in got[1]],
                         [(1.05, 10, 1), (1.045, 9, 1), (1.005, 1, 1), (1, 0, 0), (1, 0, 0)])
        self.assertEqual((got[2], got[3]), ([1] * 6, [1] * 3))
        self.assertEqual(got[4], 110)
        self.assertEqual(got[5], {"priceCp": 1800, "demand": 1.185, "attitude": 10, "standing": 2})

    def test_a_name_in_another_script_is_a_good_of_its_own(self):
        got = rules("""
          const names = ['Щит +1', ' ЩИТ +1 ', 'Меч +1', '火の剣', '水の剣', 'Épée', 'Weapon, +1', '  LONGSWORD ', "Alchemist's Fire", '+1', ''];
          const c = { id: 'c', day: 5, currentRegionId: 'r1', regions: [{ id: 'r1', priceMod: 1 }] };
          const shop = { id: 'shop-a1', name: "Wick's" };
          const log = Array(6).fill(0).map(() => m.purchaseEvent({ shop, row: row('a', 9, { name: 'Щит +1' }), priceCp: 1 }, c));
          const asks = (name) => m.askingPrice(shop, row('b', 1, { name, priceCp: 10000 }), log, m.hereOf(c)).priceCp;
          say([names.map((name) => m.goodOf({ name })), m.goodOf(null), asks('щит +1'), asks('Меч +1')]);""")
        self.assertEqual(got[0], ["щит +1", "щит +1", "меч +1", "火の剣", "水の剣", "épée", "weapon-1", "longsword", "alchemist-s-fire", "1", ""])
        self.assertEqual(got[1:], ["", 13000, 10000])

    def test_another_campaigns_sales_make_nothing_dearer(self):
        got = rules("""
          const c = (id) => ({ id, day: 5, currentRegionId: 'r1', regions: [{ id: 'r1', priceMod: 1 }] });
          const shop = { id: 'shop-a1', name: "Wick's" }; const rope = row('a', 9, { name: 'Rope' });
          const log = (more) => Array(10).fill(0).map(() => ({ ...m.purchaseEvent({ shop, row: rope, priceCp: 100 }, c('one')), ...more }));
          const asks = (more, id) => m.askingPrice(shop, rope, log(more), m.hereOf(c(id))).priceCp;
          say([asks({ campaignId: 'one' }, 'one'), asks({ campaignId: 'one' }, 'two'), asks({}, 'two'), asks({ campaignId: null }, 'two')]);""")
        self.assertEqual(got, [150, 100, 150, 150])

    def test_buying_then_selling_never_makes_coin(self):
        worst = rules("""
          let worst = -Infinity; let tried = 0;
          for (const buyAt of [0.5, 1, 2]) for (const sellAt of [0.5, 1, 2]) for (const standing of [-5, 0, 5, 10])
            for (const attitude of [-15, 0, 30]) for (const priceCp of [1, 3, 9, 105, 4999]) for (const n of [1, 12]) {
              const shop = { id: 'shop-a1', size: 'town', standing, haggle: { most: 30 } };
              const thing = row('k', 12, { priceCp });
              const c = { day: 3, currentRegionId: 'r1', regions: [{ id: 'r1', priceMod: buyAt }] };
              const log = [m.haggleEvent(shop, 'h1', { roll: 1, dc: 1, success: true, attitude }, c)];
              let purse = 0;
              const pack = [];
              for (let i = 0; i < n; i += 1) {
                const price = m.askingPrice(shop, thing, log, m.hereOf(c), 'h1').priceCp;
                purse -= price; pack.push(s.carry(thing, price));
                log.push(m.purchaseEvent({ shop, row: thing, name: thing.name, priceCp: price, characterId: 'h1' }, c));
              }
              for (const item of pack) purse += p.offerFor(item, sellAt);
              worst = Math.max(worst, purse); tried += 1;
            }
          say([worst, tried, p.offerFor({ valueGp: 50, costCp: 3 }, 1)]);""")
        self.assertLessEqual(worst[0], 0)
        self.assertEqual(worst[1:], [1080, 5000], "a gem fetches all it is worth")

    def test_the_line_the_story_keeps(self):
        got = rules("""
          const shop = { id: 's', name: "Wick's" }; const c = { day: 4, regions: [{ id: 'r9' }] };
          const line = (campaign) => m.purchaseEvent({ shop, row: row('k', 1, { name: 'Weapon, +1' }), name: 'Longsword, +1', priceCp: 1500, characterId: 'h1' }, campaign);
          say([line(c), Object.keys(line({ day: 4, regions: [] }).payload).includes('regionId'), 'day' in line(null).payload,
            m.haggleEvent(shop, 'h1', { ok: true, roll: 17, dc: 15, success: true, attitude: 7, way: 'deception', nat: 14, faces: [14] }, c)]);""")
        self.assertEqual(got[0], {"type": "purchase", "characterId": "h1", "payload": {
            "item": "Longsword, +1", "price": "15 GP", "priceCp": 1500, "vendor": "Wick's", "shopId": "s", "stockKey": "k",
            "kind": "gear", "good": "weapon-1", "regionId": "r9", "day": 4}})
        self.assertEqual(got[1:3], [False, False])
        self.assertEqual(got[3], {"type": "haggle", "characterId": "h1", "payload": {
            "vendor": "Wick's", "shopId": "s", "roll": 17, "dc": 15, "success": True, "attitude": 7, "way": "deception", "day": 4}})

    def test_good_custom_raises_by_one_step_at_its_mark(self):
        got = rules("""
          const paid = (priceCp, more = {}) => sale('k', 1, { good: 'k', priceCp, ...more });
          const out = {};
          for (const [size, mark] of Object.entries(%s)) out[size] = [-6, -5, -2, -1, 1, 2, 5, 6].map((standing) => {
            const shop = { id: 'shop-a1', size, standing };
            return [[paid(mark - 1)], [paid(mark - 1), paid(1)], [paid(mark * 9)], [paid(mark, { good: undefined })]].map((log) => m.regardNow(shop, log).now); });
          say([out, m.regardNow({ id: 'shop-a1', standing: 0 }, [paid(50000), paid('9999999'), paid(NaN)])]);""" % json.dumps(MARKS))
        for size in MARKS:
            up = {-6: -6, -5: -1, -2: -1, -1: 2, 1: 2, 2: 6, 5: 6, 6: 6}
            self.assertEqual(got[0][size], [[was, to, to, was] for was, to in up.items()], size)
        self.assertEqual(got[1], {"set": 0, "now": 2, "step": "Friendly", "raised": True, "on": True, "spent": 50000, "need": 50000})

    def test_the_dms_word_is_last(self):
        got = rules("""
          const log = [sale('k', 1, { good: 'k', priceCp: 60000 })]; const more = [...log, ...log];
          const now = (shop, l = log) => { const { set, now, raised } = m.regardNow(shop, l); return [set, now, raised]; };
          const shop = { id: 'shop-a1', size: 'town', standing: 0 };
          const typed = m.setRegard(shop, -1, 60000); const off = m.setCustom(shop, false, 60000);
          const follows = m.followFaction(shop, { id: 'f', standing: 3.4 }, 60000);
          say([now(shop), now(typed), now(typed, more), now(off, more), now(m.setCustom(off, true, 60000)), now(m.setCustom(off, true, 60000), more),
            now(follows, more), now(m.followFaction(follows, null, 60000)), now(m.followFaction(follows, null, 60000), more),
            now(m.setRegard(off, 1, 0), more), now({ ...shop, custom: 'often' }), now({ ...shop, custom: { from: 'x' } }), shop,
            follows.factionId, [now({ ...shop, regard: 2 }, []), m.regardNow({ ...shop, regard: 2 }, more).spent, now({ ...shop, regard: 'x' }, [])],
            s.makeShop(await s.loadCatalog(), 'general', 'town').custom]);""")
        self.assertEqual(got[:9], [[0, 2, True], [-1, -1, False], [-1, 2, True], [0, 0, False], [0, 0, False], [0, 2, True],
                                   [3, 3, False], [3, 3, False], [3, 6, True]])
        self.assertEqual(got[9], [1, 1, False], "a number typed does not put the tick back")
        self.assertEqual(got[10:12], [[0, 2, True]] * 2)
        self.assertEqual(got[12], {"id": "shop-a1", "size": "town", "standing": 0}, "the shop given is not touched")
        self.assertEqual(got[13:], ["f", [[0, 2, True], None, [0, 0, False]], {"on": True, "from": 0}])

    def test_a_raise_does_not_bring_out_what_is_kept_for_friends(self):
        self.assertEqual(rules("""
          const shop = { id: 'shop-a1', size: 'town', standing: 0, stock: [row('a', 1), row('b', 1, { reserve: true })] };
          say([m.regardNow(shop, [sale('a', 1, { good: 'a', priceCp: 60000 })]).step, s.onShelf(shop).map((i) => i.key)]);"""), ["Friendly", ["a"]])

    def test_text_is_no_standing(self):
        self.assertEqual(rules("say(['3', true, null, undefined, {}, NaN, Infinity, 2.5, -0.2, 99].map(p.clampRepute))"),
                         [0, 0, 0, 0, 0, 0, 0, 3, 0, 10])


@unittest.skipUnless(NODE, "node is not installed")
class ThreeWaysToHaggle(unittest.TestCase):
    """MKT-03."""

    SET = """
      const dice = (...faces) => ({ die: () => faces.shift() });
      const shop = { id: 'shop-a1', standing: 0 };
      const line = (way, success, attitude, day = 3, who = 'h1') => m.haggleEvent(shop, who, { roll: 1, dc: 15, success, attitude, way }, { day });
      const go = (sh, log, way, faces, mod = 0, day = 3) => m.tryHaggle(sh, log, 'h1', day, way, { mod, rng: dice(...faces) });
      const door = (sh, log, day = 3) => { const d = m.haggleDoor(sh, log, 'h1', day); return [d.open, d.why, Object.keys(d.ways).filter((w) => d.ways[w].why === 'failed')]; };
    """

    def test_each_way_wins_the_same_and_loses_its_own(self):
        got = rules(self.SET + """
          say([['persuasion', 'intimidation', 'deception'].map((w) => [go(shop, [], w, [14], 1), go(shop, [], w, [14])].map((r) => [r.ok, r.roll, r.dc, r.success, r.attitude])),
            go({ ...shop, haggle: { most: 6 } }, [], 'persuasion', [20]).attitude,
            go(shop, [line('persuasion', false, -10, 1)], 'intimidation', [1]).attitude,
            go({ ...shop, haggle: { dc: 25 } }, [], 'persuasion', [20], 4).success, go({ ...shop, haggle: { dc: 5 } }, [], 'persuasion', [5]).success]);""")
        self.assertEqual(got[0], [[[True, 15, 15, True, 7], [True, 14, 15, False, lost]] for lost in (-5, -10, -5)])
        self.assertEqual(got[1:], [6, -15, False, True])

    def test_a_way_that_failed_is_shut_until_the_next_day(self):
        got = rules(self.SET + """
          const log = [line('deception', false, 0, 2), line('intimidation', false, -10), line('persuasion', false, 0, 3, 'h2')];
          const before = line(undefined, false, -5); delete before.payload.way;
          const lied = [line('deception', false, -5)];
          say([door(shop, log), door(shop, log, 4), go(shop, log, 'intimidation', [20]), go(shop, log, 'persuasion', [20]).ok,
            door(shop, [before]), door(shop, lied), go(shop, lied, 'persuasion', [20]).why, door(shop, lied, 4), door(shop, [line('intimidation', false, -10, undefined)], null)]);""")
        self.assertEqual(got[:2], [[True, None, ["intimidation"]], [True, None, []]])
        self.assertEqual(got[2], {"ok": False, "why": "failed", "way": "intimidation", "faces": None, "nat": None, "roll": None,
                                  "dc": 15, "success": None, "attitude": -10})
        self.assertEqual(got[3:], [True, [True, None, ["persuasion"]], [False, "caught", ["deception"]], "caught", [True, None, []],
                                   [True, None, ["intimidation"]]])

    def test_why_the_door_is_shut_in_order(self):
        got = rules(self.SET + """
          const three = [line('persuasion', true, 5), line('persuasion', true, 10), line('persuasion', true, 15)];
          const lost = ['persuasion', 'intimidation', 'deception'].map((w) => line(w, false, -5));
          say([door({ ...shop, haggle: { on: false }, standing: -9 }, lost), door({ ...shop, standing: -2 }, lost), door({ ...shop, haggle: { most: 0 } }, []),
            door({ ...shop, haggle: { most: 15 } }, three), door(shop, lost), door(shop, three), door(shop, three, 4)].map((d) => d[1])
            .concat(go(shop, lost, 'bribery', [20]).why, go(shop, [], 'toString', [20]).why));""")
        self.assertEqual(got, ["off", "regard", "floor", "floor", "caught", "tries", None, "way", "way"])

    def test_a_friend_gives_advantage_and_a_won_over_keeper_haggles(self):
        got = rules(self.SET + """
          const spent = [sale('k', 1, { good: 'k', priceCp: 60000 })];
          const at = (standing, log = []) => { const d = m.haggleDoor({ ...shop, standing }, log, 'h1', 3); return [d.why, d.advantage]; };
          say([[-2, 1, 2, 6].map((n) => at(n)), at(-2, spent), at(0, spent), go({ ...shop, standing: 2 }, [], 'persuasion', [3, 15]), go(shop, [], 'persuasion', [3, 15]).nat]);""")
        self.assertEqual(got[0], [["regard", False], [None, False], [None, True], [None, True]])
        self.assertEqual(got[1:3], [[None, False], [None, True]])
        self.assertEqual((got[3]["faces"], got[3]["nat"], got[3]["success"], got[4]), ([3, 15], 15, True, 3))

    def test_the_dms_number_is_held(self):
        self.assertEqual(rules("say([undefined, null, '', 'x', 4, 31, 12.5, '18'].map((dc) => p.haggleRules({ haggle: { dc } }).dc))"),
                         [15, 15, 15, 15, 5, 30, 13, 18])


class Screens(Shown):
    """What the player's Market and the DM's desk say of all this."""

    FOLD = "details[data-shop='s1']"

    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 5000}, "inventory": []})

    def says(self, *lines, token=None):
        """Lines another screen wrote, through the app's own server."""
        for n, (kind, payload) in enumerate(lines):
            self.post("/api/events", {"id": f"e-{kind}-{n}-{len(self.story(kind))}", "type": kind, "cat": "shop", "v": 2,
                                      "characterId": "bo", "campaignId": "c", "payload": {"shopId": "s1", "day": 12, **payload}}, token=token)

    def desk(self):
        page = self.open("dm-world", role="dm")
        self.press(page, "Shops")
        page.click("summary:text-is(\"Wick's\")")
        return page

    def fits(self, page, within):
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 800})
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), width)
            small = page.evaluate("""(s) => [...document.querySelectorAll(s)].map((n) => [n.textContent, n.getBoundingClientRect()])
              .filter(([, r]) => r.height < 44 || r.left < 0 || r.right > innerWidth).map(([t, r]) => [t, r.height, r.right])""", within)
            self.assertEqual(small, [], width)

    def test_the_counter_says_when_more_comes(self):
        silver = {**CLOAK, "key": "k4", "name": "Ring of Three Wishes", "rarity": "Legendary", "reserve": False}
        self.keep("shops", {**SHOP, "stock": [ROPE, PLATE, {**CLOAK, "reserve": False}, silver]})
        self.says(*[("purchase", {"stockKey": k}) for k in ("k1", "k1", "k1", "k3", "k4")])
        page = self.counter()
        page.set_viewport_size({"width": 1300, "height": 900})
        self.press(page, "Wick's")
        text = page.inner_text(".stall")
        days = re.search(r"Goods come in every 4 days, next in (\d) days?\.", text)
        self.assertTrue(days, text)
        page.set_viewport_size(link.PHONE)
        page.wait_for_selector(".frame.is-shop")
        self.shows(page, f"New goods in {days.group(1)} day", ".is-shop .f-look")
        self.assertIn(f"More in {days.group(1)} day", page.inner_text(".p-ware:has-text('Rope')"))
        self.assertIn("It may come back", page.inner_text(".p-ware:has-text('Cloak of Protection')"))
        self.assertIn("There was only the one", page.inner_text(".p-ware:has-text('Ring of Three Wishes')"))
        pack.haggle(page)
        self.fits(page, ".haggle button")
        self.keep("campaigns", {**CAMPAIGN, "day": 12 + int(days.group(1))})
        page.reload()
        if not page.locator(".is-shop").count():
            pack.shop(page, "Wick's")
        self.until(page, "() => { const t = document.querySelector('.goods-rows')?.innerText; return Boolean(t) && !t.includes('More in'); }")
        self.assertEqual(page.crashed, [])

    def test_a_price_that_moved_sells_nothing_until_it_is_pressed_again(self):
        page = self.counter({**SHOP, "custom": {"on": False, "from": 0}})
        # Another phone buys one. This one's read of the Story is on its way when the old label is pressed.
        pack.ware(page, "Rope")
        held, wait = [], [True]
        page.route(re.compile(r"/api/events\?cursor="), lambda r: held.append(r) if wait else r.continue_())
        self.says(("purchase", {"stockKey": "k1", "good": "rope", "regionId": "r1", "priceCp": 100}))
        page.click("button[aria-label='Buy Rope for 1 GP']")
        self.came(lambda: bool(held), True)
        wait.clear()
        for asked in held:
            asked.continue_()
        self.shows(page, "The price is now 1 GP, 1 SP", "#toast")
        self.assertEqual((len(self.story("purchase")), self.disk("characters", "kim")["inventory"]), (1, []))
        page.click("button[aria-label='Buy Rope for 1 GP, 1 SP']")
        self.came(lambda: len(self.story("purchase")), 2)
        said = self.story("purchase")[-1]["payload"]
        self.assertEqual((said["good"], said["regionId"], said["day"]), ("rope", "r1", 12))
        self.assertEqual(said["priceCp"], 110)
        self.came(lambda: [i["costCp"] for i in self.disk("characters", "kim")["inventory"]], [said["priceCp"]])
        self.assertEqual(page.crashed, [])

    def test_another_phones_purchase_moves_the_price_and_the_count(self):
        page = self.counter({**SHOP, "custom": {"on": False, "from": 0}})
        self.says(("purchase", {"stockKey": "k1", "good": "rope", "regionId": "r1", "priceCp": 100}),
                  ("purchase", {"stockKey": "k1", "good": "rope", "regionId": "r1", "priceCp": 110}))
        self.shows(page, "Bought up here: 10% dearer", ".goods-rows")
        self.shows(page, "1 GP, 1 SP", ".goods-rows")
        self.assertRegex(page.inner_text(".p-ware:has-text('Rope')"), r"\b1\b")

    def test_a_label_says_bought_up_from_one_percent(self):
        rope = {"stockKey": "k1", "good": "rope", "regionId": "r1", "priceCp": 100}
        self.keep("shops", {**SHOP, "custom": {"on": False, "from": 0}})
        self.says(("purchase", {**rope, "day": 3}))             # nine days ago: half a percent
        page, desk = self.counter(), self.desk()
        for screen, where in ((page, ".goods-rows"), (desk, self.FOLD)):
            self.shows(screen, "Rope", where)
            self.assertNotIn("Bought up here", screen.inner_text(where))
        self.says(("purchase", {**rope, "day": 4}))             # and one eight days ago: one and a half
        self.shows(page, "Bought up here: 1% dearer", ".goods-rows")
        self.shows(self.desk(), "Bought up here: 1% dearer", self.FOLD)

    def test_the_number_a_raised_shop_already_says_can_be_typed(self):
        box = f"{self.FOLD} input[aria-label='Regard for the party']"
        self.keep("shops", {**SHOP, "standing": 0})
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 60000}))
        page = self.desk()
        said = f"{self.FOLD} [data-repute]"
        self.shows(page, "Friendly:", said)
        was = self.disk("shops", "s1")
        # Through the box without typing, and once with it emptied: no word was said.
        page.focus(box)
        page.keyboard.press("Tab")
        page.fill(box, "")
        page.press(box, "Tab")
        page.wait_for_timeout(400)
        self.assertEqual((page.input_value(box), self.disk("shops", "s1")), ("0", was))
        self.shows(page, "Friendly:", said)
        page.click(box, click_count=3)
        page.keyboard.type("0")
        page.keyboard.press("Tab")
        self.came(lambda: [self.disk("shops", "s1").get(k) for k in ("standing", "custom")], [0, {"on": True, "from": 60000}])
        self.shows(page, "Neutral:", said)
        self.shows(page, "0 of 500 GP spent here", self.FOLD)
        self.assertEqual(page.crashed, [])

    def test_a_desk_drawn_before_the_shop_was_raised_takes_its_own_number(self):
        box = f"{self.FOLD} input[aria-label='Regard for the party']"
        self.keep("shops", {**SHOP, "standing": 0})
        page = self.desk()
        said = f"{self.FOLD} [data-repute]"
        self.shows(page, "Neutral:", said)
        # Typed where nothing raised it, the number is no news: the count goes on.
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 100}))
        page.click(box, click_count=3)
        page.keyboard.type("0")
        page.keyboard.press("Tab")
        self.shows(page, "1 of 500 GP spent here", self.FOLD)
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 60000}))
        page.click(box, click_count=3)
        page.keyboard.type("0")
        page.keyboard.press("Tab")
        self.came(lambda: [self.disk("shops", "s1").get(k) for k in ("standing", "custom")], [0, {"on": True, "from": 60100}])
        self.shows(page, "0 of 500 GP spent here", self.FOLD)
        self.assertEqual(page.crashed, [])

    def test_a_shop_whose_faction_is_gone_keeps_its_number_when_it_is_typed(self):
        box = f"{self.FOLD} input[aria-label='Regard for the party']"
        self.keep("shops", {**SHOP, "standing": 0, "factionId": "gone"})
        page = self.desk()
        self.shows(page, "The faction it followed is gone", self.FOLD)
        page.focus(box)
        page.keyboard.press("Tab")
        page.wait_for_timeout(400)
        self.assertEqual(self.disk("shops", "s1")["factionId"], "gone")
        page.click(box, click_count=3)
        page.keyboard.type("0")
        page.keyboard.press("Tab")
        self.came(lambda: [self.disk("shops", "s1").get(k) for k in ("standing", "factionId")], [0, None])
        self.shows(page, "of 500 GP spent here towards it", self.FOLD)

    def test_good_custom_at_the_counter_and_on_the_desk(self):
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 31000}), ("purchase", {"stockKey": "k1", "day": 12}),
                  ("purchase", {"stockKey": "k2", "day": 1}))
        desk = self.desk()
        self.shows(desk, "2 of 3", self.FOLD)          # one rope sold today; the plate of day 1 has come in again
        self.assertNotIn("0 of 1", desk.inner_text(self.FOLD))
        self.shows(desk, "310 of 500 GP spent here", self.FOLD)
        self.shows(desk, "1 of 1", self.FOLD)
        self.shows(desk, "next on day", self.FOLD)
        page = self.counter()
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 19000}))
        self.shows(page, "Friendly: Tobias takes a twentieth off, for good custom.", ".stall-regard")
        pack.haggle(page)
        self.shows(page, "You have Advantage", ".haggle")
        self.assertNotIn("Cloak of Protection", page.inner_text(".goods-rows"))
        self.assertEqual(self.disk("shops", "s1"), SHOP, "nothing was written")

        desk = self.desk()
        self.shows(desk, "Good custom has made it Friendly. What is kept for friends stays hidden until you set the regard yourself", self.FOLD)
        self.fits(desk, f"{self.FOLD} .shop-rule button")
        self.press(desk, "Set the regard to Friendly (2)", self.FOLD)
        self.came(lambda: [self.disk("shops", "s1").get(k) for k in ("standing", "custom")], [2, {"on": True, "from": 50000}])
        self.shows(page, "Cloak of Protection", ".goods-rows")
        desk.uncheck(f"{self.FOLD} input[aria-label='Good custom raises it by one step']")
        self.came(lambda: self.disk("shops", "s1")["custom"], {"on": False, "from": 50000})
        self.shows(desk, "the regard stays as you set it", self.FOLD)
        self.assertEqual((page.crashed, desk.crashed), ([], []))

    def test_at_an_open_table_the_phone_reads_the_raise_and_nothing_kept_back(self):
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 31000}))
        self.host()
        kim = self.seat("Kim", claim="kim")
        page = self.page(token=kim, last="kim")
        sent = []
        page.on("response", lambda r: sent.append(r) if "/api/shops" in r.url else None)
        page.goto(f"{self.base}/#shop")
        pack.shop(page, "Wick's")
        self.assertEqual(page.locator(".stall-regard").count(), 0)
        # The shop's record is the same: only the Story moved.
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 19000}), token=self.dm)
        self.shows(page, "Friendly: Tobias takes a twentieth off, for good custom.", ".stall-regard")
        self.shows(page, "9 SP, 5 CP", ".goods-rows")
        self.assertNotIn("Cloak of Protection", page.inner_text(".goods-rows"))
        self.assertTrue(sent)
        self.assertNotIn("Cloak of Protection", " ".join(r.text() for r in sent))
        pack.ware(page, "Rope")
        page.click("button[aria-label='Buy Rope for 9 SP, 5 CP']")
        self.came(lambda: [e["payload"]["priceCp"] for e in self.story("purchase")][2:], [95])

    def test_the_dms_typed_number_stands_and_what_was_spent_meanwhile_is_behind_it(self):
        desk = self.desk()
        self.says(("purchase", {"stockKey": "gone", "good": "x", "priceCp": 60000}))
        desk.fill(f"{self.FOLD} input[aria-label='Regard for the party']", "-1")
        desk.press(f"{self.FOLD} input[aria-label='Regard for the party']", "Tab")
        self.came(lambda: [self.disk("shops", "s1").get(k) for k in ("standing", "custom")], [-1, {"on": True, "from": 60000}])
        self.shows(desk, "Neutral", f"{self.FOLD} .shop-says")

    def test_a_tap_prices_an_old_shop_again(self):
        old = {k: v for k, v in SHOP.items() if k not in ("factionId", "standing")}
        self.keep("shops", {**old, "stock": [ROPE, {**PLATE, "key": "0-plate-armor", "priceCp": 9}]})
        desk = self.desk()
        self.shows(desk, "This shop was opened before prices were put right", self.FOLD)
        self.fits(desk, "[data-price-again] button")
        self.press(desk, "Price it again", self.FOLD)
        self.shows(desk, "1 of 2 prices changed", "#toast")
        self.came(lambda: (self.disk("shops", "s1").get("priced"), self.disk("shops", "s1")["stock"][1]["priceCp"]), (True, 150000))
        desk.wait_for_selector("[data-price-again]", state="detached")
        self.assertEqual(desk.crashed, [])

    def test_three_buttons_and_the_dms_number(self):
        desk = self.desk()
        box = f"{self.FOLD} input[aria-label='How stubborn the keeper is (DC)']"
        desk.fill(box, "30")
        desk.press(box, "Tab")
        self.came(lambda: (self.disk("shops", "s1").get("haggle") or {}).get("dc"), 30)
        page = self.counter()
        pack.haggle(page)
        self.assertEqual(page.locator(".haggle button").count(), 3)
        self.fits(page, ".haggle button")
        page.click(".haggle button[data-way='intimidation']")          # nobody at first level reaches 30
        self.came(lambda: [(e["characterId"], e["payload"]["way"], e["payload"]["dc"], e["payload"]["attitude"]) for e in self.story("haggle")],
                  [("kim", "intimidation", 30, -10)])
        page.wait_for_selector(".action-sheet", state="detached")
        pack.haggle(page)
        self.until(page, "() => document.querySelector(\"[data-way='intimidation']\")?.disabled")
        self.shows(page, "Intimidation failed today", ".haggle")
        page.evaluate("() => { const b = document.querySelector(\"[data-way='deception']\"); b.click(); b.click(); }")
        page.wait_for_selector(".action-sheet", state="detached")
        pack.haggle(page)
        self.shows(page, "caught you in a lie", ".haggle")
        self.assertEqual((len(self.story("haggle")), page.locator(".haggle button").count()), (2, 0))
        self.assertEqual(page.crashed, [])


del Shown

if __name__ == "__main__":
    unittest.main()
