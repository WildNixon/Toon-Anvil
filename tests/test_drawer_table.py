"""One evening with the drawer: a DM's computer and two phones at one server.

The DM makes a thing and hands it over by its look, one player trades it to
the other, and the DM says what it is. Every byte that the server sends to
anybody but the DM is kept, and no true word may stand in it before then.

PICTURES=<folder> also leaves a picture of each step.
"""
from __future__ import annotations

import json
import re
import unittest
from unittest import mock

import serve
from tests import _phone_pack as pack
from tests import _harness
from tests.test_v37_trade_screens import Trading
from tests.test_words import setUpModule, tearDownModule   # noqa: F401  # they open and shut the browser

RING = "Watchful Ring of the Gecko"
SWORD = "Truehoned Longsword"
# The name whole and in pieces, its rules, its words and its quirk. The books that every phone
# has say some of these too, so they are looked for in what comes out of the records.
TELLS = {RING: ["watchful", "gecko", "ward-1", "ac_bonus", "speed_grant", "bonus to armor class", "climb speed", "low note"],
         SWORD: ["truehoned", "edge-1", "attack rolls and damage rolls", "salt fall"]}


class Kept:
    """The way out of the server, with a copy of all that goes."""

    def __init__(self, out, handler, sent):
        self.out, self.handler, self.sent = out, handler, sent

    def write(self, data):
        headers = getattr(self.handler, "headers", None)
        self.sent.append((headers.get("X-Toon-Token") if headers else None, getattr(self.handler, "path", ""), bytes(data)))
        return self.out.write(data)

    def __getattr__(self, name):
        return getattr(self.out, name)


class OneEvening(Trading):
    def setUp(self):
        self.sent = sent = []
        first, parse = _harness.QuietHandler.setup, _harness.QuietHandler.parse_request

        def setup(handler):
            first(handler)
            handler.wfile = Kept(handler.wfile, handler, sent)

        def plain(handler):
            ok = parse(handler)
            if ok:
                del handler.headers["Accept-Encoding"]      # packed, a word could not be found
            return ok
        for name, fn in (("setup", setup), ("parse_request", plain)):
            patch = mock.patch.object(_harness.QuietHandler, name, fn)
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()

    def ask_everything(self):
        """What a page asks for and what it never would, by both players and by a device with no seat."""
        ids = [p.stem for p in (self.sandbox.data / "drawer").glob("*.json")]
        for token in (*self.seats.values(), None):
            for kind in serve.KINDS:
                for tail in ("", "?light=1", "?whole=1"):
                    self.get(f"/api/{kind}{tail}", token=token)
            for path in ("events", "changes?since=0", "health", "copies", "table", "trades/x", *(f"drawer/{i}" for i in ids)):
                self.get(f"/api/{path}", token=token)
            for hid in ("ann", "bob"):
                self.get(f"/api/characters/{hid}", token=token)

    def nobody_knows(self, what):
        self.ask_everything()
        ids = [p.stem.lower() for p in (self.sandbox.data / "drawer").glob("*.json")]
        # One request may be answered in more than one piece.
        got, asked = {}, 0
        for token, path, data in list(self.sent):
            if token == self.dm:
                continue
            asked += 1
            if path.startswith("/api/"):
                got[path] = got.get(path, b"") + data
            else:
                self.assertNotIn(what.lower(), data.decode("utf-8", "replace").lower(), path)
        self.assertGreater(asked, 100)
        self.assertIn(b"Scratched grey band", got["/api/characters/ann"] + got["/api/characters/bob"])
        for path, data in got.items():
            words = data.decode("utf-8", "replace").lower()
            for w in TELLS[what]:
                self.assertNotIn(w, words, path)
            for i in ids:
                # The refusal of a request may say again what was asked for.
                self.assertTrue(i not in words or path.endswith(i), path)

    def make(self, dm, *picks):
        for label, value in picks:
            dm.select_option(f"main select[aria-label='{label}']", value)
        self.press(dm, "Put it in the drawer")

    def give(self, dm, what, to, name, words):
        card = dm.locator(".drawer-thing").filter(has_text=what)
        card.locator("select").select_option(label=to)
        card.locator("button:text-is('Give veiled')").click()
        dm.fill(".action-sheet input", name)
        dm.fill(".action-sheet textarea", words)
        self.fits(dm)
        self.picture(dm, f"2-cover-{to.split()[-1]}")
        self.press(dm, "Give it as this", ".action-sheet")

    def say(self, dm, what):
        if not dm.locator("details[data-keep='fold:drawer-out']").evaluate("(n) => n.open"):
            dm.click("summary:has-text('Out in the world')")
        dm.locator(".drawer-thing").filter(has_text=what).locator("button:text-is('Say what it is')").click()

    def armor_class(self, page):
        """It is in the bar at the top, over every screen of a phone."""
        page.wait_for_timeout(200)
        return int(re.search(r"\d+", page.inner_text("#ribbon .rb-ac")).group())

    def drawer(self):
        return {r["thing"]["name"]: r for r in (json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "drawer").glob("*.json"))}

    def test_made_given_by_its_look_traded_and_told(self):
        dm = self.desk("dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        self.make(dm, ("What it is", "ring"), ("What it does", "ward-1"), ("And", "climb"), ("Its quirk", "hums"))
        self.shows(dm, "Rare, 4,000 GP, asks for attunement.", ".drawer-list")
        self.picture(dm, "1-made")
        ann, bob = self.phone("ann"), self.phone("bob")
        self.give(dm, RING, "Ann Vell", "Scratched grey band", "Cold to the touch.")
        self.shows(dm, "Out in the world (1)", "main")
        self.shows(ann, "Scratched grey band", "main")
        self.shows(ann, "Nobody has said what this is", "main")
        self.assertEqual(pack.thing(ann, "Scratched grey band").locator("button:has-text('Attun')").count(), 0)
        pack.shut(ann)
        before = self.armor_class(ann)
        pack.thing(ann, "Scratched grey band", "Scratched grey band equipped")
        self.until(ann, "() => [...document.querySelectorAll('.p-thing.is-on')].some((n) => /Scratched grey band[^]*In use/.test(n.innerText))")
        self.assertEqual(self.armor_class(ann), before)
        self.fits(ann)
        self.picture(ann, "3-look")
        self.nobody_knows(RING)

        pack.trades(ann)
        self.press(ann, "Trade or give")
        ann.select_option(".trade-whos select", "bob")
        ann.click(".trade-thing label:has-text('Scratched grey band')")
        self.picture(ann, "4-offer")
        ann.click("button:text-is('Offer this gift')")
        self.shows(bob, "Ann Vell offers you a trade.", ".trade-word")
        self.press(bob, "Look")
        self.shows(bob, "Nobody has said what this is", ".trade-one")
        self.picture(bob, "5-asked")
        self.press(bob, "Yes, trade", ".sheet-backdrop")
        self.shows(dm, "want to trade", ".trade-word")
        self.press(dm, "Look")
        self.picture(dm, "6-approve")
        self.press(dm, "Approve", ".sheet-backdrop")
        self.until(bob, "() => [...document.querySelectorAll('.p-thing')].some((n) => /Scratched grey band[^]*Nobody has said what this is/.test(n.innerText))")
        self.picture(bob, "7-bob-has-it")
        self.nobody_knows(RING)
        self.assertEqual(self.drawer()[RING]["to"], "ann", "it says who had it first")

        dm.wait_for_function("() => !document.querySelector('.action-sheet')")
        self.go(dm, "dm-story")
        self.go(dm, "dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        dm.click("summary:has-text('Out in the world')")
        self.shows(dm, 'Veiled: Bob Tarn has "Scratched grey band"', "main")
        self.picture(dm, "8-where")
        bare = self.armor_class(bob)
        self.say(dm, RING)
        self.shows(dm, "Said what it is", "main")
        self.picture(dm, "9-said")
        self.shows(bob, RING, "main")
        self.assertEqual(bob.locator(".p-thing:has-text('Nobody has said')").count(), 0)
        pack.thing(bob, RING, f"{RING} equipped")
        self.shows(bob, "Worn", ".p-thing.is-on")
        self.assertEqual(self.armor_class(bob), bare, "it asks to be attuned to first")
        pack.thing(bob, RING, "Attune")
        self.shows(bob, "Attuned", ".p-thing.is-on .p-marks")
        self.picture(bob, "10-told")
        self.assertEqual(self.armor_class(bob), bare + 1)
        thing = next(i for i in self.disk("characters", "bob")["inventory"] if i["name"] == RING)
        self.assertEqual((thing.get("veil"), thing["made"], thing["attuned"]), (None, True, True))
        self.assertEqual([e["payload"]["was"] for e in self.story("item_known")], ["Scratched grey band"])
        told = self.phone("bob", "chronicle")
        self.shows(told, f"Scratched grey band is {RING}", "main")
        self.picture(told, "11-story")

    def test_sold_as_it_looks_and_the_drawer_says_so(self):
        dm = self.desk("dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        self.make(dm, ("What it is", "ring"), ("What it does", "ward-1"), ("And", "climb"), ("Its quirk", "hums"))
        self.shows(dm, "Rare, 4,000 GP, asks for attunement.", ".drawer-list")
        card = dm.locator(".drawer-thing").filter(has_text=RING)
        card.locator("select").select_option(label="Ann Vell")
        card.locator("button:text-is('Give veiled')").click()
        dm.fill("[aria-label='What it looks like, in a name']", "Scratched grey band")
        self.assertIn("no shop buys it", dm.inner_text(".action-sheet"))
        worth, give = dm.locator("[aria-label='What it looks to be worth']"), dm.locator(".action-sheet button:text-is('Give it as this')")
        worth.fill("0.001")
        self.shows(dm, "nothing smaller than a copper piece", ".action-sheet")
        self.assertTrue(give.is_disabled())
        worth.fill("2.5")
        self.assertTrue(give.is_enabled())
        self.fits(dm)
        self.picture(dm, "s1-worth")
        give.click()
        self.shows(dm, "Out in the world (1)", "main")
        self.assertEqual([i["costCp"] for i in self.disk("characters", "ann")["inventory"] if i.get("veil")], [250])
        self.assertEqual(self.drawer()[RING]["cover"]["worthCp"], 250)

        self.sandbox.write_record("shops", "s1", {"id": "s1", "name": "Wick's", "type": "general", "size": "town", "campaignId": "c",
                                                  "vendor": "Tobias", "standing": 0, "factionId": None, "stock": []})
        ann, had = self.phone("ann", "shop"), self.bag("ann")[1]
        pack.shop(ann, "Wick's")
        ann.click("[data-door='sell-here']")
        row = ann.locator(".sell-rows li", has_text="Scratched grey band")
        self.assertIn("Nobody has said what this is.", row.inner_text())
        row.scroll_into_view_if_needed()
        self.picture(ann, "s2-row")
        self.fits(ann)
        self.nobody_knows(RING)
        row.locator("button").click()
        self.picture(ann, "s3-asked")
        self.assertEqual(self.story("sale"), [])
        ann.click("button[aria-label='Sell Scratched grey band as it looks for 1 GP, 2 SP, 5 CP']")
        self.came(lambda: len(self.story("sale")), 1)
        self.assertNotIn("Scratched grey band", self.bag("ann")[0])
        self.assertEqual(self.bag("ann")[1] - had, 125)
        self.nobody_knows(RING)

        self.go(dm, "dm-story")
        self.go(dm, "dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        dm.click("summary:has-text('Out in the world')")
        self.shows(dm, "Sold as", "[data-where]")
        day = self.disk("campaigns", "c")["day"]
        self.assertEqual(dm.inner_text("[data-where]"), f'Sold as "Scratched grey band" at Wick\'s on day {day} for 1 GP, 2 SP, 5 CP. Nobody holds it.')
        self.picture(dm, "s4-where")
        self.press(dm, "Take it back into the drawer", "main")
        self.press(dm, "Take it back", ".action-sheet")
        self.came(lambda: self.drawer()[RING]["state"], "waiting")

    def test_out_of_the_party_chest(self):
        """The chest is a pack that everybody reads: a look goes in, comes out, and is told where it lies then."""
        dm = self.desk("dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        self.make(dm, ("What it is", "longsword"), ("What it does", "edge-1"), ("Its quirk", "salt"))
        self.shows(dm, "Uncommon, 415 GP", ".drawer-list")
        ann = self.phone("ann")
        self.give(dm, SWORD, "The party chest", "Scratched grey band", "An old sword.")
        self.shows(dm, "Out in the world (1)", "main")
        self.assertEqual([i["name"] for i in self.disk("chests", "c")["inventory"]], ["Scratched grey band"])
        pack.trades(ann)
        self.press(ann, "Party chest")
        ann.click(".trade-thing label:has-text('Scratched grey band')")
        self.shows(ann, "Nobody has said what this is", ".trade-cols")
        self.picture(ann, "c1-chest")
        self.press(ann, "Ask the DM")
        self.shows(dm, "Ann Vell", ".trade-word")
        self.press(dm, "Look")
        self.press(dm, "Approve", ".sheet-backdrop")
        pack.back(ann)
        self.until(ann, "() => [...document.querySelectorAll('.p-thing')].some((n) => /Scratched grey band[^]*Nobody has said what this is/.test(n.innerText))")
        self.nobody_knows(SWORD)
        dm.wait_for_function("() => !document.querySelector('.action-sheet')")
        self.say(dm, SWORD)
        self.shows(ann, SWORD, "main")
        thing = next(i for i in self.disk("characters", "ann")["inventory"] if i["name"] == SWORD)
        self.assertEqual((thing["damage"], thing["bonus"], thing.get("veil")), ("1d8 Slashing", 1, None))
        # First the thing is itself, then the drawer knows it, and then the Story says so.
        self.came(lambda: [e["characterId"] for e in self.story("item_known")], ["ann"])

    def test_the_shelf_desk_goes_by_the_table_as_the_drawer_does(self):
        """The table is open for one campaign while another is the active one."""
        self.sandbox.write_record("campaigns", "c", {**self.disk("campaigns", "c"), "active": False})
        self.sandbox.write_record("campaigns", "d", {"id": "d", "name": "Another road", "active": True, "day": 1})
        dm = self.desk("dm-world")
        dm.get_by_role("tab", name="The drawer").click()
        self.make(dm, ("What it is", "longsword"), ("What it does", "edge-1"), ("Its quirk", "salt"))
        self.shows(dm, "Uncommon, 415 GP", ".drawer-list")
        self.assertEqual(self.drawer()[SWORD]["campaignId"], "c")
        self.press(dm, "Put on a shelf")
        self.press(dm, "Stock a shop")
        self.shows(dm, "It leaves the drawer when the shop opens", "[data-out-of-drawer]")
        self.assertEqual(dm.locator("[data-out-of-drawer] select option").all_inner_texts(), [SWORD])
        # A draft costs nothing: it still waits, and at a real server it can be thrown away.
        dm.get_by_role("tab", name="The drawer").click()
        self.press(dm, "Throw away")
        self.press(dm, "Throw it away", ".action-sheet")
        self.shows(dm, "Nothing is in the drawer", "main")
        self.assertEqual(self.drawer(), {})


if __name__ == "__main__":
    unittest.main()
