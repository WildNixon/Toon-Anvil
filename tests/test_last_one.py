"""The last one of a thing is sold once.

Coin, thing and the shop's line come in one act or not at all (tools/buying.py),
so whoever is too late keeps the coin and reads that it is sold. The first half
asks a live server with many hands at once, the second presses the button.
"""
from __future__ import annotations

import json
import random
import threading
import unittest
from unittest import mock

import tests.test_moving_market as moving
from tests import _phone_pack as pack
from tests._harness import LiveServer, serve, table
from tests.test_items import NODE
from tests.test_link import hero
from tests.test_market import CAMPAIGN, PLATE, ROPE, SHOP, Screens
import buying
import together

setUpModule, tearDownModule = moving.setUpModule, moving.tearDownModule
MANY = 16


class TheShelf(unittest.TestCase):
    @unittest.skipUnless(NODE, "node is not installed")
    def test_the_server_counts_as_the_screens_do(self):
        rng = random.Random(31)
        cases = []
        for n in range(400):
            row = {"key": f"k{n}", "name": "x", "qty": rng.choice([1, 1, 2, 5, 0, None, "3", 1.5]),
                   **rng.choice([{"kind": "gear"}, {"kind": "gear", "made": True},
                                 *({"kind": "magic", "rarity": r} for r in ("Common", "uncommon", " Rare", "very rare", "legendary", None))])}
            shop = {"id": rng.choice(["shop-a1", "s1", "\u0429\u0438\u0442 \U0001f600", f"shop-{n}"]), "stock": [row], "size": rng.choice(["hamlet", "village", "town", "city", "odd", None])}
            days = [rng.choice([rng.randint(-2, 60), None, "4", 2.5, 7.0]) for _ in range(rng.randint(0, 9))]
            cases.append([shop, days, rng.choice([None, 0, 1, 12, 33, 60, 400, 2.5])])
        said = moving.rules(f"""
          const cases = {json.dumps(cases)};
          say(cases.map(([shop, days, day]) => m.leftNow(shop, days.map((d) => ({{ type: 'purchase', payload: {{ shopId: shop.id, stockKey: shop.stock[0].key, day: d }} }})), day)[shop.stock[0].key]));""")
        mine = [buying.left_of(shop, shop["stock"][0], [buying._whole(d) for d in days], buying._whole(day)) for shop, days, day in cases]
        self.assertEqual(mine, said)
        self.assertGreater(len({x for x in mine}), 3)
        self.assertEqual(moving.rules("say([m.TRADE, m.COMES_BACK, p.REPUTE[0].upTo]);"),
                         [{k: {"every": e, "brings": b, "custom": table.SHOP_MARK[k]} for k, (e, b) in buying.TRADE.items()}, buying.COMES_BACK, buying.HOSTILE])


    @unittest.skipUnless(NODE, "node is not installed")
    def test_the_lowest_price_of_the_screens_is_not_refused(self):
        bases = [*range(3000), *range(3000, 60000, 7), 150000, 1049999, 33333333]
        lowest = moving.rules(f"say({json.dumps(bases)}.map((n) => p.unitPrice(n, p.HAGGLE_MOST, 0, p.REPUTE_MAX)));")
        self.assertEqual([(b, n, buying.cheapest(b)) for b, n in zip(bases, lowest) if n < buying.cheapest(b)], [])


class AtOnce(LiveServer):
    def setUp(self):
        super().setUp()
        self.sandbox.write_record("campaigns", "c", CAMPAIGN)
        self.shop()
        self.heroes = [f"h{n}" for n in range(MANY)]
        for hid in self.heroes:
            self.sandbox.write_record("characters", hid, {**hero(hid, hid.title()), "currency": {"gp": 2000}, "inventory": []})
        got = self.post("/api/table/open", {"name": "DM"}).body
        self.dm, code = got["token"], got["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.seats = {}
        for hid in self.heroes:
            self.seats[hid] = self.post("/api/table/join", {"code": code, "name": f"P {hid}"}).body["token"]
            self.assertEqual(self.post("/api/table/claim", {"characterId": hid}, token=self.seats[hid]).status, 200)

    def shop(self, **more):
        self.sandbox.write_record("shops", "s1", {**SHOP, **more})

    def buy(self, hid="h0", key="k2", act=None, token=None, **more):
        row = {"k1": ROPE, "k2": PLATE}.get(key, PLATE)
        return self.post("/api/buy", {"act": act or f"it-{hid}-{key}-{random.random()}".replace(".", ""), "hero": hid, "shop": "s1", "key": key,
                                      "priceCp": row["priceCp"], "thing": {"name": row["name"], "kind": row["kind"], "qty": 5},
                                      "said": {"good": "x", "regionId": "r1", "price": "a sum", "day": 99, "shopId": "s2"}, **more}, token=token or self.seats[hid])

    def has(self, hid="h0"):
        rec = json.loads((self.sandbox.data / "characters" / f"{hid}.json").read_text(encoding="utf-8"))
        return table.shop_standing({}) + sum((rec["currency"].get(c) or 0) * n for c, n in (("pp", 1000), ("gp", 100), ("sp", 10), ("cp", 1))), \
            [i["name"] for i in rec["inventory"]]

    def sales(self):
        path = self.sandbox.data / "events.jsonl"
        return [e for e in map(json.loads, path.read_text(encoding="utf-8").splitlines() if path.exists() else []) if e["type"] == "purchase"]

    def rush(self, asks):
        out, gate = [], threading.Barrier(len(asks))

        def go(ask):
            gate.wait()
            out.append(ask())
        hands = [threading.Thread(target=go, args=(a,)) for a in asks]
        [h.start() for h in hands]
        [h.join() for h in hands]
        return out

    def test_many_hands_and_one_thing(self):
        out = self.rush([lambda h=h: self.buy(h) for h in self.heroes])
        self.assertEqual(sorted(r.status for r in out), [200] + [409] * (MANY - 1))
        self.assertEqual({r.body["error"] for r in out if r.status == 409}, {"The last Plate Armor has been sold"})
        owns = [self.has(h) for h in self.heroes]
        self.assertEqual(sorted(owns), [(50000, ["Plate Armor"])] + [(200000, [])] * (MANY - 1))
        sale, = self.sales()
        self.assertEqual(self.has(sale["characterId"])[1], ["Plate Armor"])
        self.assertEqual({k: sale["payload"][k] for k in ("item", "priceCp", "shopId", "stockKey", "day", "good", "vendor", "kind")},
                         {"item": "Plate Armor", "priceCp": 150000, "shopId": "s1", "stockKey": "k2", "day": 12, "good": "x", "vendor": "Wick's", "kind": "armor"})
        self.assertEqual((sale["campaignId"], sale["cat"]), ("c", "shop"))

    def test_three_ropes_are_three_sales_whoever_presses_how_often(self):
        out = self.rush([lambda h=h: self.buy(h, "k1") for h in self.heroes[:4] * 3])
        self.assertEqual(sum(r.status == 200 for r in out), 3)
        self.assertEqual(sum(len(self.has(h)[1]) for h in self.heroes), 3)
        self.assertEqual(sum(self.has(h)[0] for h in self.heroes), MANY * 200000 - 300)

    def test_one_purse_is_not_spent_twice(self):
        self.shop(stock=[{**PLATE, "key": f"p{n}"} for n in range(8)])
        out = self.rush([lambda n=n: self.buy("h0", f"p{n}") for n in range(8)])
        self.assertEqual(sorted(r.status for r in out), [200] + [409] * 7)
        self.assertEqual({r.body["error"] for r in out if r.status == 409}, {"Not enough coin"})
        self.assertEqual(self.has(), (50000, ["Plate Armor"]))

    def test_a_campaign_that_is_put_away_sells_nothing(self):
        self.sandbox.write_record("campaigns", "c", {**CAMPAIGN, "life": {"putAwayAt": "2026-12-30T00:00:00Z"}})
        got = self.buy()
        self.assertEqual(got.status, 403, got.body)
        self.assertEqual(got.body["error"], "That shop has closed", "a player is not told why")
        self.assertIn("is put away", self.buy(token=self.dm).body["error"])
        self.assertEqual(self.has(), (200000, []))
        self.assertEqual(self.sales(), [])

    def test_the_answer_was_lost_and_it_is_asked_again(self):
        out = self.rush([lambda: self.buy(act="it-same-one") for _ in range(8)])
        self.assertEqual({r.status for r in out}, {200})
        self.assertEqual(sum(bool(r.body.get("again")) for r in out), 7)
        self.assertEqual((self.has(), len(self.sales())), ((50000, ["Plate Armor"]), 1))
        self.assertEqual(self.buy("h1", act="it-same-one").status, 409, "somebody else's answer is not theirs")

    def test_the_server_stopped_half_way(self):
        class Killed(BaseException):
            pass

        def dies(*_):
            raise Killed
        with mock.patch.object(serve, "append_events", dies), mock.patch.object(serve.Handler, "handle_error", create=True):
            try:
                self.buy(act="it-half-way")
            except Exception:                                     # noqa: BLE001
                pass
        self.assertEqual((self.has()[1], self.sales()), (["Plate Armor"], []), "it stopped half way")
        serve.finish_acts()
        self.assertEqual(len(self.sales()), 1)
        self.assertEqual(self.buy("h1").status, 409)
        self.assertTrue(self.buy(act="it-half-way").body["again"])
        self.assertEqual((self.has(), len(self.sales())), ((50000, ["Plate Armor"]), 1))

    def test_a_full_disk_sells_nothing(self):
        def full(*_):
            raise OSError(28, "No space left on device")
        with mock.patch.object(serve, "append_events", full):
            self.assertEqual(self.buy(act="it-full-disk").status, 500)
        self.assertEqual((self.has(), self.sales()), ((200000, []), []))
        self.assertEqual(self.buy(act="it-full-disk").status, 200, "and once there is room it is bought")

    def test_what_is_refused(self):
        for want, why, more in ((403, "only the player of that hero", {"token": self.seats["h1"]}), (404, "closed", {"shop": "nowhere"}), (404, "closed", {"shop": ["s1"]}),
                                (409, "no longer", {"key": "k3"}), (409, "price", {"priceCp": 0.5}), (409, "price", {"priceCp": 10 ** 9}), (400, "what you buy", {"priceCp": "5"}),
                                (400, "what you buy", {"thing": {"name": ""}}), (400, "bad", {"act": "x"}), (400, "bad", {"hero": 5}), (404, "not here", {"hero": "ghost", "token": self.dm})):
            res = self.buy(**more)
            self.assertEqual((res.status, why in res.body["error"]), (want, True), (more, res.body))
        self.assertEqual(self.post("/api/buy", {"act": "it-no-seat-1", "hero": "h0"}).status, 401)
        self.shop(standing=-8)
        self.assertIn("not served", self.buy().body["error"])
        self.assertEqual((self.has(), self.sales()), ((200000, []), []))

    def test_a_cart_brings_it_back_and_a_line_of_an_older_page_counts(self):
        self.post("/api/events", {"type": "purchase", "characterId": "h1", "payload": {"shopId": "s1", "stockKey": "k2", "day": 12}}, token=self.seats["h1"])
        self.assertEqual(self.buy().status, 409)
        self.sandbox.write_record("campaigns", "c", {**CAMPAIGN, "day": 20})
        self.assertEqual(self.buy().status, 200)
        self.assertEqual(self.buy("h1").status, 409)

    def test_a_price_no_counter_would_ask_is_refused(self):
        for key, price in (("k2", 0), ("k2", 1), ("k2", 44999), ("k1", 0), ("k1", 29)):
            res = self.buy(key=key, priceCp=price)
            self.assertEqual((res.status, "price" in res.body.get("error", "")), (409, True), (key, price, res.body))
        self.assertEqual((self.has(), self.sales()), ((200000, []), []))
        self.assertEqual(self.buy(priceCp=45000).status, 200)
        self.shop(stock=[{**ROPE, "priceCp": 0}])
        self.assertEqual([self.buy(key="k1", priceCp=n).status for n in (0, 1)], [409, 200], "nothing goes for less than a copper")

    def test_some_of_one_kind_are_one_act(self):
        two = [{"priceCp": 101, "price": "a bit more"}, {"priceCp": 102, "price": "more yet"}]
        res = self.buy(key="k1", act="it-three-of-them", more=two)
        self.assertEqual((res.status, res.body["n"], res.body["priceCp"]), (200, 3, 303), res.body)
        self.assertEqual(self.has(), (200000 - 303, ["Rope"] * 3))
        self.assertEqual([(e["payload"]["priceCp"], e["payload"]["price"], e["payload"]["good"], e["payload"]["day"]) for e in self.sales()],
                         [(100, "a sum", "x", 12), (101, "a bit more", "x", 12), (102, "more yet", "x", 12)])
        things = json.loads((self.sandbox.data / "characters" / "h0.json").read_text(encoding="utf-8"))["inventory"]
        self.assertEqual([(i["id"], i["costCp"], i["qty"]) for i in things], [("it-three-of-them", 100, 1), ("it-three-of-them-2", 101, 1), ("it-three-of-them-3", 102, 1)])
        self.assertTrue(self.buy(key="k1", act="it-three-of-them", more=two).body["again"])
        self.assertEqual(len(self.sales()), 3)

    def test_some_of_one_kind_or_none(self):
        dearer = {"priceCp": 100}
        self.assertEqual(self.buy("h1", "k1").status, 200)
        res = self.buy(key="k1", more=[dearer, dearer])
        self.assertEqual((res.status, res.body["error"]), (409, "There are only 2 left"))
        for more in ("x", [None], [{}], [{"priceCp": "5"}], [dearer] * 20):
            self.assertEqual(self.buy(key="k1", more=more).status, 400, more)
        for price in (1, 10 ** 6, -100):
            self.assertIn("price", self.buy(key="k1", more=[{"priceCp": price}]).body["error"])
        self.shop(stock=[{**PLATE, "qty": 2}])
        self.assertEqual(self.buy(more=[{"priceCp": PLATE["priceCp"]}]).body["error"], "Not enough coin", "one could be paid")
        self.assertEqual((self.has(), len(self.sales())), ((200000, []), 1))

    def test_a_hero_is_no_longer_after_it_than_a_save_may_make_them(self):
        """PUT holds a player's hero to so many letters, and to fewer in texts with links. This road wrote past both."""
        self.shop(stock=[{**ROPE, "qty": 99}])
        for text, many in (("x" * 90_000, 20), ("[a](b) " * 12_000, 3)):
            thing = {"name": "Rope", "kind": "gear", "text": text}
            res = self.buy(key="k1", thing=thing, more=[{"priceCp": 100}] * (many - 1))
            self.assertEqual((res.status, self.has(), self.sales()), (413, (200000, []), []), many)
            self.assertIn("too long", res.body["error"])
        self.assertEqual(self.buy(key="k1", thing=thing).status, 200, "one of them has room")
        self.assertEqual(self.buy(key="k1", thing=thing, more=[{"priceCp": 100}] * 2, token=self.dm).status, 200, "the DM saves what they like")
        self.assertEqual([self.buy(key="k1", thing=thing).status, self.buy(key="k1").status], [413, 200], "past the limit no more links, and still a rope")

    def test_a_thing_no_pack_could_hold_is_not_sold(self):
        for odd in ({"effects": [5]}, {"damage": [1]}):
            got = self.buy(thing={"name": "Plate Armor", "kind": "armor", **odd})
            self.assertEqual((got.status, self.has()), (400, (200000, [])), got.raw)
        self.assertEqual(self.buy().status, 200)

    def test_with_no_table_open(self):
        self.assertEqual(self.post("/api/table/close", {}, token=self.dm).status, 200)
        self.assertEqual([self.buy(token="none").status for _ in range(2)], [200, 409])
        self.assertEqual(self.sales()[0]["payload"]["day"], 12)


class AtTheButton(Screens):
    """The press on a wide screen, where the line is bad. A phone asks in a sheet: InTheHand."""

    def stall(self):
        page = self.page(token=self.kim, last="kim")
        page.set_viewport_size({"width": 1300, "height": 900})
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#shop")
        page.wait_for_selector("main [data-rendered='shop'] button:visible")
        self.press(page, "Wick's")
        page.wait_for_selector(".stall")
        return page

    def setUp(self):
        super().setUp()
        self.keep("shops", {**SHOP, "custom": {"on": False, "from": 0}, "stock": [{**ROPE, "qty": 1}, PLATE]})
        self.keep("characters", {**hero("bo", "Bo Reed"), "currency": {"gp": 50}, "inventory": []})
        self.host()
        self.kim, self.bo = self.seat("Kim", claim="kim"), self.seat("Bo", claim="bo")

    BUY = "button[aria-label='Buy Rope for 1 GP']"

    def owns(self, hid):
        rec = self.disk("characters", hid)
        return rec["currency"].get("gp", 0) + 10 * (rec["currency"].get("pp") or 0), [i["name"] for i in rec["inventory"]].count("Rope")

    def bo_buys(self):
        res = self.post("/api/buy", {"act": "it-bo-buys-1", "hero": "bo", "shop": "s1", "key": "k1", "priceCp": 100, "thing": {"name": "Rope"},
                                     "said": {"good": "rope", "regionId": "r1"}}, token=self.bo)
        self.assertEqual(res.status, 200, res.raw)

    def test_too_late_by_a_moment(self):
        page = self.stall()
        # Bo has it between the look at the shelf and the asking.
        page.route("**/api/buy", lambda r: (self.bo_buys(), r.continue_()))
        page.click(self.BUY)
        self.shows(page, "The last Rope has been sold", "#toast")
        self.assertEqual((self.owns("kim"), self.owns("bo"), len(self.story("purchase"))), ((50, 0), (49, 1), 1))
        self.shows(page, "50 GP", ".purse-bar")
        self.assertTrue(page.is_disabled("button[aria-label^='Buy Rope']"))
        self.assertEqual(page.crashed, [])

    def test_the_answer_is_lost_and_it_is_pressed_again(self):
        page = self.stall()
        asked = []

        def lose(r):
            asked.append(r.request.post_data_json["act"])
            if len(asked) < 5:
                r.fetch()
                r.abort()
            else:
                r.continue_()
        page.route("**/api/buy", lose)
        for road in ("changes", "characters", "events"):       # the whole line is down, and what is on the screen is old
            page.route(f"**/api/{road}**", lambda r: r.abort())
        page.click(self.BUY)
        self.shows(page, "However often you press, it is bought once", "#toast")
        self.assertEqual(self.owns("kim"), (49, 1), "it had arrived")
        page.wait_for_timeout(1500)                               # the purse may say so by now, and the button is there still
        page.click(self.BUY)
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        self.assertEqual((len(asked), len(set(asked))), (5, 1))
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((49, 1), 1))
        self.assertEqual(page.crashed, [])

    def three_and_a_bad_line(self):
        """Three of each on the shelf. The first purchase arrives, and nobody hears of it until `page.down` is off."""
        self.keep("shops", {**SHOP, "custom": {"on": False, "from": 0}, "stock": [ROPE, {**ROPE, "key": "k9", "name": "Lamp"}]})
        page = self.stall()
        page.down, page.asked = True, []

        def lose(r):
            page.asked.append(r.request.post_data_json["act"])
            if len(page.asked) <= 3:
                r.fetch()
                r.abort()
            else:
                r.continue_()
        page.route("**/api/buy", lose)
        for road in ("changes", "characters", "events"):
            page.route(f"**/api/{road}**", lambda r: r.abort() if page.down else r.continue_())
        page.click(self.BUY)
        self.shows(page, "However often you press, it is bought once", "#toast")
        self.assertEqual((self.owns("kim"), len(page.asked)), ((49, 1), 3), "it had arrived")
        return page

    def test_lost_and_dearer_by_the_next_press(self):
        page = self.three_and_a_bad_line()
        page.down = False
        dearer = "button[aria-label='Buy Rope for 1 GP, 1 SP']"
        page.wait_for_selector(dearer, timeout=20000)             # the line is back, and their own purchase made it dearer
        page.click(dearer)
        self.shows(page, "Bought Rope for 1 GP. Press Buy again if you want one more", "#toast")
        self.assertEqual((self.owns("kim"), len(self.story("purchase")), len(set(page.asked))), ((49, 1), 1, 1))
        page.click(dearer)                                        # and that one is meant
        self.shows(page, "Bought Rope for 1 GP, 1 SP", "#toast")
        self.assertEqual((self.owns("kim")[1], len(self.story("purchase"))), (2, 2))
        self.assertEqual(page.crashed, [])

    def test_it_never_arrived_and_is_dearer_by_the_next_press(self):
        page = self.stall()
        page.route("**/api/buy", lambda r: r.abort())
        page.click(self.BUY)
        self.shows(page, "However often you press", "#toast")
        page.unroute("**/api/buy")
        dearer = {**self.disk("shops", "s1"), "stock": [{**ROPE, "priceCp": 200}, PLATE]}
        self.assertEqual(self.put("/api/shops/s1", dearer, token=self.dm).status, 200)
        page.click("button[aria-label='Buy Rope for 2 GP']")
        self.shows(page, "Bought Rope for 2 GP", "#toast")
        self.assertNotIn("one more", page.inner_text("#toast"))
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((48, 1), 1))

    def test_lost_and_another_thing_bought_in_between(self):
        page = self.three_and_a_bad_line()
        page.click("button[aria-label^='Buy Lamp']")
        self.shows(page, "Bought Lamp", "#toast")
        page.click("button[aria-label^='Buy Rope']")
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        self.assertEqual((self.owns("kim")[1], len(self.story("purchase")), len(set(page.asked))), (1, 2, 2))
        self.assertEqual(page.crashed, [])

    def test_lost_and_the_table_closed_before_the_next_press(self):
        page = self.three_and_a_bad_line()
        self.assertEqual(self.post("/api/table/close", {}, token=self.dm).status, 200)
        page.click(self.BUY)                                      # the server knows nobody by that seat now
        self.shows(page, "already asked", "#toast")
        page.down = False
        page.wait_for_selector("button[aria-label='Buy Rope for 1 GP, 1 SP']", timeout=20000)
        page.click("button[aria-label^='Buy Rope']")
        self.shows(page, "Bought Rope for 1 GP. Press Buy again", "#toast")
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((49, 1), 1))
        self.assertEqual(page.crashed, [])

    def test_what_you_bought_yourself_is_no_news(self):
        page = self.stall()
        # The news of it overtakes the answer.
        page.evaluate("""() => { const real = window.fetch; window.fetch = async (...a) => { const r = await real(...a);
            if (String(a[0]).includes('/api/buy')) await new Promise((done) => setTimeout(done, 1500)); return r; }; }""")
        page.click(self.BUY)
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(".card-up").all_inner_texts(), [])
        # What somebody else puts there is.
        kim = self.disk("characters", "kim")
        kim["inventory"].append({"id": "it-lamp", "name": "Old Lamp", "qty": 1})
        self.assertEqual(self.put("/api/characters/kim", kim, token=self.dm).status, 200)
        self.shows(page, "New in your pack: Old Lamp", ".card-up")

    def test_the_answer_is_lost_and_the_pack_has_it(self):
        page = self.stall()
        page.route("**/api/buy", lambda r: (r.fetch(), r.abort()))
        page.click(self.BUY)
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((49, 1), 1))

    def test_the_page_is_closed_before_the_answer(self):
        page = self.stall()
        page.route("**/api/buy", lambda r: r.fetch())            # it arrives, and no answer ever comes
        page.click(self.BUY)
        self.came(lambda: len(self.story("purchase")), 1)
        page.close()
        page = self.stall()
        self.shows(page, "9 GP", ".purse-bar")
        self.assertTrue(page.is_disabled("button[aria-label^='Buy Rope']"))
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((49, 1), 1))

    def test_a_plain_purchase_reads_in_the_story(self):
        page = self.stall()
        page.click(self.BUY)
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        self.shows(page, "9 GP", ".purse-bar")
        said = self.story("purchase")[0]
        self.assertEqual((said["payload"]["good"], said["payload"]["regionId"], said["payload"]["price"], said["characterId"]), ("rope", "r1", "1 GP", "kim"))
        self.assertEqual(self.disk("characters", "kim")["inventory"][-1]["costCp"], 100)
        page.goto(f"{self.base}/#chronicle")
        self.shows(page, "Bought Rope for 1 GP", "main")
        self.assertEqual(page.crashed, [])


class InTheHand(Screens):
    """The same on a phone, where a sheet asks how many: they are one act, all of them or none."""
    GO = "[data-keep='buy']"
    owns, bo_buys = AtTheButton.owns, AtTheButton.bo_buys

    def setUp(self):
        super().setUp()
        self.keep("shops", {**SHOP, "custom": {"on": False, "from": 0}, "stock": [ROPE]})
        self.keep("characters", {**hero("bo", "Bo Reed"), "currency": {"gp": 50}, "inventory": []})
        self.host()
        self.kim, self.bo = self.seat("Kim", claim="kim"), self.seat("Bo", claim="bo")

    def sheet(self, n=1):
        page = self.page(token=self.kim, last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.set_viewport_size({"width": 360, "height": 640})
        page.goto(f"{self.base}/#shop")
        pack.shop(page, "Wick's")
        pack.ware(page, "Rope")
        for _ in range(n - 1):
            page.click("[aria-label='One more']")
        return page

    def spent(self):
        return sum(e["payload"]["priceCp"] for e in self.story("purchase"))

    def coin(self):
        purse = self.disk("characters", "kim")["currency"]
        return sum((purse.get(c) or 0) * n for c, n in (("pp", 1000), ("gp", 100), ("ep", 50), ("sp", 10), ("cp", 1)))

    def test_three_are_one_act_and_no_news(self):
        page = self.sheet(3)
        asked = []
        page.route("**/api/buy", lambda r: (asked.append(r.request.post_data_json), r.continue_()))
        page.route("**/api/characters/*", lambda r: (asked.append("saved the hero") if r.request.method == "PUT" else None, r.continue_()))
        page.click(self.GO)
        page.wait_for_selector(pack.OWN, state="detached")
        self.assertEqual((len(asked), len(asked[0]["more"])), (1, 2), asked)
        said = self.story("purchase")
        self.assertEqual(len(said), 3)
        self.assertGreater(said[2]["payload"]["priceCp"], said[0]["payload"]["priceCp"], "each one makes the next dearer")
        self.assertEqual([e["summary"] for e in said], [f"Bought Rope for {e['payload']['price']}" for e in said])
        self.assertEqual((self.owns("kim")[1], 5000 - self.coin()), (3, self.spent()))
        self.assertEqual(len({i["id"] for i in self.disk("characters", "kim")["inventory"]}), len(self.disk("characters", "kim")["inventory"]))
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(".card-up").all_inner_texts(), [])
        self.assertEqual(page.crashed, [])

    def test_two_wanted_and_one_left(self):
        self.keep("shops", {**SHOP, "custom": {"on": False, "from": 0}, "stock": [{**ROPE, "qty": 2}]})
        page = self.sheet(2)
        # Bo has one between the look at the shelf and the asking.
        page.route("**/api/buy", lambda r: (self.bo_buys(), r.continue_()))
        page.click(self.GO)
        self.shows(page, "There is only 1 left", "#toast")
        self.assertEqual((self.owns("kim"), self.owns("bo"), len(self.story("purchase"))), ((50, 0), (49, 1), 1))
        self.assertTrue(page.locator(pack.OWN).count(), "the question is open still")
        self.assertEqual(page.crashed, [])

    def test_the_sheet_is_opened_again_while_the_first_is_on_its_way(self):
        page = self.sheet()
        held = []
        page.route("**/api/buy", lambda r: held.append(r))
        page.click(self.GO)
        self.came(lambda: len(held), 1)
        page.click(".sheet-x")
        page.wait_for_selector(pack.OWN, state="detached")
        pack.ware(page, "Rope")
        page.click(self.GO)
        self.shows(page, "still being bought", "#toast")
        self.until(page, "() => /^Buy 1/.test(document.querySelector('[data-keep=buy]').innerText)")
        held[0].continue_()
        page.unroute("**/api/buy")
        self.shows(page, "Bought Rope for 1 GP", "#toast")
        self.assertEqual((self.owns("kim"), len(self.story("purchase"))), ((49, 1), 1))
        page.click(self.GO)                                       # and another one is meant
        page.wait_for_selector(pack.OWN, state="detached")
        self.assertEqual((self.owns("kim")[1], page.crashed), (2, []))

    def test_the_answer_is_lost_and_it_is_pressed_again(self):
        page = self.sheet(2)
        asked = []

        def lose(r):
            asked.append(r.request.post_data_json["act"])
            if len(asked) <= 3:
                r.fetch()
                r.abort()
            else:
                r.continue_()
        page.route("**/api/buy", lose)
        for road in ("changes", "characters", "events"):       # the whole line is down, and what is on the screen is old
            page.route(f"**/api/{road}**", lambda r: r.abort())
        page.click(self.GO)
        self.shows(page, "However often you press, it is bought once", "#toast")
        self.assertEqual(self.owns("kim")[1], 2, "it had arrived")
        self.until(page, "() => !document.querySelector('[data-keep=buy]').disabled")
        # One this time: what is settled is the press before it, of two.
        page.click("[aria-label='One fewer']")
        page.click(self.GO)
        self.shows(page, "Bought 2 \u00d7 Rope for", "#toast")
        self.shows(page, "Press Buy again if you want one more", "#toast")
        self.assertEqual((len(asked), len(set(asked))), (4, 1))
        self.assertEqual((self.owns("kim")[1], len(self.story("purchase")), 5000 - self.coin()), (2, 2, self.spent()))
        self.assertTrue(page.locator(pack.OWN).count(), "and whether one more is wanted is asked still")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
