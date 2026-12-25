"""What the server tells a player of a shop, and what it takes from one (3.9).

The regard in effect is sent on every route, and how good custom is counted on
none. A made-up line at the counter is refused: a price nobody could ask, a
way nobody haggles, a loss called a win. An honest one always goes through.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

import serve
from tests._harness import LiveServer, table
from tests.test_link import hero

ROOT = Path(__file__).resolve().parent.parent
ROPE = {"key": "k1", "name": "Rope", "kind": "gear", "priceCp": 100, "qty": 3}
TWIG = {"key": "k2", "name": "Twig", "kind": "gear", "priceCp": 0, "qty": 3}
CLOAK = {"key": "k3", "name": "Cloak of Protection", "kind": "magic", "priceCp": 46000, "qty": 1, "reserve": True}
SHOP = {"id": "s1", "name": "Wick's", "type": "general", "size": "hamlet", "campaignId": "c", "vendor": "Tobias",
        "standing": 0, "factionId": None, "stock": [ROPE, TWIG, CLOAK]}
MARK = table.SHOP_MARK["hamlet"]
PLAYER = {"id": "p-kim", "role": "player", "characterIds": ["kim"]}


class TheRegardInEffect(unittest.TestCase):
    def test_good_custom_raises_it_by_one_step(self):
        for size, mark in table.SHOP_MARK.items():
            for was, now in ((-10, -10), (-6, -6), (-5, -1), (-2, -1), (-1, 2), (0, 2), (1, 2), (2, 6), (5, 6), (6, 6), (10, 10)):
                with self.subTest(size=size, was=was):
                    shop = {"size": size, "standing": was}
                    self.assertEqual(table.shop_regard(shop, mark - 1), was)
                    self.assertEqual(table.shop_regard(shop, mark), now)
                    self.assertEqual(table.shop_regard(shop, mark * 100), now)

    def test_the_dms_word_stops_it_or_starts_the_count_again(self):
        self.assertEqual(table.shop_regard({**SHOP, "custom": {"on": False}}, MARK), 0)
        self.assertEqual(table.shop_regard({**SHOP, "factionId": "f1"}, MARK), 0)
        late = {**SHOP, "custom": {"on": True, "from": 700}}
        self.assertEqual([table.shop_regard(late, MARK + n) for n in (699, 700)], [0, 2])

    def test_a_record_with_nonsense_in_it_is_read_as_the_app_reads_it(self):
        town = table.SHOP_MARK["town"]
        for size in (None, "", "keep", 4, ["city"], {"a": 1}):
            with self.subTest(size=size):
                self.assertEqual([table.shop_regard({"size": size}, town - 1), table.shop_regard({"size": size}, town)], [0, 2])
        for odd in (None, "on", [], 5, {"on": None}, {"on": 0}, {"from": "9999"}, {"from": True}, {"from": float("nan")}):
            with self.subTest(custom=odd):
                self.assertEqual(table.shop_regard({**SHOP, "custom": odd}, MARK), 2)

    def test_what_is_kept_for_friends_goes_by_the_dms_own_number(self):
        spent = table.shop_spent
        self.addCleanup(setattr, table, "shop_spent", spent)
        table.shop_spent = lambda _: 10 ** 9
        seen = table.redact_shop({**SHOP, "custom": {"on": True, "from": 3}, "regard": 9}, PLAYER)
        self.assertEqual((seen["standing"], seen["regard"], [i["key"] for i in seen["stock"]]), (0, 2, ["k1", "k2"]))
        self.assertNotIn("custom", seen)

    @unittest.skipUnless(shutil.which("node") and (ROOT / "app/modes/shop/market.js").exists(), "needs node and the market")
    def test_the_marks_and_the_steps_are_the_apps_own(self):
        out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", """
import { pathToFileURL } from 'node:url';
const { TRADE, WAYS, regardNow } = await import(pathToFileURL(process.argv[1] + '/app/modes/shop/market.js').href);
const { HAGGLE_DC } = await import(pathToFileURL(process.argv[1] + '/app/modes/shop/pricing.js').href);
const now = {};
for (const size of Object.keys(TRADE)) for (let n = -10; n <= 10; n += 1) for (const less of [1, 0]) {
  now[`${size} ${n} ${less}`] = regardNow({ id: 's', size, standing: n }, [{ type: 'purchase',
    payload: { shopId: 's', good: 'rope', priceCp: TRADE[size].custom - less } }]).now;
}
console.log(JSON.stringify({ marks: Object.fromEntries(Object.entries(TRADE).map(([k, t]) => [k, t.custom])),
  ways: Object.keys(WAYS), dc: HAGGLE_DC, now }));""", str(ROOT)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        app = json.loads(out.stdout)
        self.assertEqual((app["marks"], app["ways"], app["dc"]),
                         (table.SHOP_MARK, list(table.HAGGLE_WAYS), list(table.HAGGLE_DC)))
        for said, now in app["now"].items():
            size, n, less = said.split()
            with self.subTest(said):
                self.assertEqual(table.shop_regard({"size": size, "standing": int(n)}, table.SHOP_MARK[size] - int(less)), now)


class AtTheCounter(LiveServer):
    def setUp(self):
        super().setUp()
        self.shop()
        for hid, name in (("kim", "Kim Ironhand"), ("bo", "Bo Reed")):
            self.sandbox.write_record("characters", hid, hero(hid, name))
        got = self.post("/api/table/open", {"name": "DM"}).body
        self.dm, self.code = got["token"], got["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.kim = self.post("/api/table/join", {"code": self.code, "name": "Kim"}).body["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "kim"}, token=self.kim).status, 200)

    def shop(self, **more):
        self.sandbox.write_record("shops", "s1", {**SHOP, **more})

    def old(self, copper, **more):
        """A purchase already in the Story, put there by hand."""
        line = {"id": f"old-{copper}", "ts": "2026-01-01T00:00:00Z", "type": "purchase", "characterId": "bo",
                "payload": {"shopId": "s1", "stockKey": "k1", "good": "rope", "priceCp": copper, **more}}
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")

    @staticmethod
    def sale(**more):
        return {"type": "purchase", "characterId": "kim",
                "payload": {"shopId": "s1", "stockKey": "k1", "good": "rope", "priceCp": 100, "day": 3, **more}}

    @staticmethod
    def talk(**more):
        return {"type": "haggle", "characterId": "kim",
                "payload": {"shopId": "s1", "attitude": 7, "day": 3, "way": "deception", "roll": 16, "dc": 15,
                            "success": True, **more}}

    def say(self, *events, token=None):
        return self.post("/api/events", list(events), token=token or self.kim)

    def refused(self, res, why):
        self.assertEqual(res.status, 403, res.body)
        self.assertIn(why, res.body["error"])

    def seen(self, token=None):
        """The shop as a list, one record and a backup give it: one answer."""
        token = token or self.kim
        one = self.get("/api/shops/s1", token=token).body
        self.assertEqual(self.get("/api/shops", token=token).body, [one])
        self.assertEqual(self.get("/api/shops?own=*", token=token).body, [one])
        return one

    def test_the_regard_is_sent_on_every_route_and_the_count_on_none(self):
        self.shop(custom={"on": True, "from": 500})
        self.old(MARK + 499)
        self.assertEqual(self.seen()["regard"], 0)
        # The record does not change when somebody buys: the answer does.
        self.assertEqual(self.say(self.sale(priceCp=1)).status, 200)
        seen = self.seen()
        self.assertEqual((seen["regard"], seen["standing"]), (2, 0))
        for word in ("custom", "factionId", str(MARK + 500), "Cloak"):
            self.assertNotIn(word, json.dumps(seen))
        full = self.seen(self.dm)
        self.assertEqual(full, {**SHOP, "custom": {"on": True, "from": 500}})
        self.shop(custom={"on": False, "from": 500})
        self.assertEqual(self.seen()["regard"], 0)
        self.shop(factionId="fac-salt-guild", standing=-4)
        self.assertEqual(self.seen()["regard"], -4)

    def test_a_line_from_before_this_counts_for_nothing(self):
        self.old(MARK, good=None)
        self.old(MARK, shopId="s2")
        self.old(MARK, shopId=["s1"])
        self.old("99999999")
        self.old(True)
        self.assertEqual(self.seen()["regard"], 0)

    def test_the_story_is_read_once_and_topped_up(self):
        self.old(1000)
        self.assertEqual(serve.shop_spent("s1"), 1000)
        read, real = [], serve.parse_event
        self.addCleanup(setattr, serve, "parse_event", real)
        serve.parse_event = lambda line: read.append(line) or real(line)
        self.assertEqual((serve.shop_spent("s1"), serve.shop_spent("s2"), serve.shop_spent(["s1"]), read), (1000, 0, 0, []))
        self.old(500)
        self.assertEqual((serve.shop_spent("s1"), len(read)), (1500, 1))
        # A restored or shortened Story is another one, and is read from the start.
        (self.sandbox.data / "events.jsonl").write_text("", encoding="utf-8")
        self.assertEqual(serve.shop_spent("s1"), 0)
        self.old(20)
        self.assertEqual(serve.shop_spent("s1"), 20)

    def test_a_price_no_counter_could_ask_is_refused(self):
        for paid in (401, 10 ** 400, -1, 99.5, "100", None, True, [100], {"a": 1}):
            with self.subTest(paid=paid):
                self.refused(self.say(self.sale(priceCp=paid)), "not a price")
        self.refused(self.say(self.sale(stockKey="k2", priceCp=2)), "not a price")
        self.refused(self.say(self.sale(stockKey="k3", priceCp=46000)), "not on the shelf")
        self.assertEqual(serve.shop_spent("s1"), 0)
        self.assertEqual(self.seen()["regard"], 0)

    def test_a_price_a_counter_could_ask_goes_through(self):
        old = self.sale()
        del old["payload"]["priceCp"], old["payload"]["good"]
        for line in (*(self.sale(priceCp=n) for n in (0, 1, 70, 100, 100.0, 380, 400)),
                     self.sale(stockKey="k2", priceCp=1), old):
            with self.subTest(line["payload"]):
                self.assertEqual(self.say(line).status, 200)
        self.assertEqual(self.say(self.sale(priceCp=9999, stockKey="k3"), token=self.dm).status, 200)

    def test_haggling_that_does_not_add_up_is_refused(self):
        for more in ({"way": "bribery"}, {"way": ""}, {"way": None}, {"way": ["persuasion"]}, {"way": "Persuasion"}):
            with self.subTest(more):
                self.refused(self.say(self.talk(**more)), "nobody haggles")
        for more in ({"roll": 14}, {"success": False}, {"success": 1}, {"success": None}, {"dc": 4, "roll": 16}, {"dc": 31},
                     {"dc": "15"}, {"dc": True}, {"roll": "16"}, {"roll": 16.5}, {"roll": None}):
            with self.subTest(more):
                self.refused(self.say(self.talk(**more)), "how the haggling went")
        short = self.talk()
        del short["payload"]["success"]
        self.refused(self.say(short), "how the haggling went")
        self.refused(self.say(self.talk(attitude=21)), "further than")
        self.refused(self.say(self.talk(attitude=10 ** 400)), "further than")

    def test_honest_haggling_goes_through(self):
        old = self.talk()
        for key in ("way", "roll", "dc", "success"):
            del old["payload"][key]
        for line in (*(self.talk(way=w) for w in table.HAGGLE_WAYS), self.talk(roll=15), self.talk(roll=-2, success=False),
                     self.talk(roll=41, dc=30), self.talk(roll=5, dc=5), self.talk(way="intimidation", roll=3, success=False, attitude=-10),
                     old, {**old, "payload": {**old["payload"], "roll": 14, "dc": 13, "success": True}}):
            with self.subTest(line["payload"]):
                self.assertEqual(self.say(line).status, 200)
        self.assertEqual(self.say(self.talk(way="bribery"), token=self.dm).status, 200)

    def test_good_custom_opens_the_haggling_and_the_dms_switch_shuts_it(self):
        self.shop(standing=-2)
        self.refused(self.say(self.talk()), "does not haggle")
        self.old(MARK)
        self.assertEqual(self.say(self.talk()).status, 200)
        self.shop(standing=-2, custom={"on": False, "from": 0})
        self.refused(self.say(self.talk()), "does not haggle")
        self.shop(standing=-2, factionId="f1")
        self.refused(self.say(self.talk()), "does not haggle")
        self.shop(standing=-2, custom={"on": True, "from": MARK})
        self.refused(self.say(self.talk()), "does not haggle")
        self.shop(standing=-6)
        self.refused(self.say(self.talk()), "does not haggle")

    def test_a_batch_kept_on_a_phone_is_read_in_its_order(self):
        self.shop(standing=-2)
        self.old(MARK - 100)
        self.refused(self.say(self.talk(), self.sale()), "does not haggle")
        self.assertEqual(self.say(self.sale(), self.talk()).status, 200)


if __name__ == "__main__":
    unittest.main()
