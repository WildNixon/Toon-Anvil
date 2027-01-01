"""The heroes' packs in the DM's hand: give, take, change and put back, things and
coins, from a button that stands in sight. What a phone did meanwhile stands.

PICTURES=<folder> also leaves a picture of the window, wide and at 390 px.
"""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests.test_items import NODE, ask
from tests.test_v37_trade_screens import Trading as _Trading, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

CORE = """const P = await import(app + 'core/packhand.js'); const say = (x) => console.log(JSON.stringify(x));
  const hero = { id: 'h', currency: { gp: 2, sp: 5 }, inventory: [{ id: 'a', name: 'Arrow', kind: 'gear', qty: 20 }, { id: 'w', name: 'Longsword', kind: 'weapon', qty: 1, equipped: true }] };
  const qty = (h) => h.inventory.map((x) => [x.id, x.qty]);"""


@unittest.skipUnless(NODE, "needs node")
class TheHand(unittest.TestCase):
    def test_put_in_take_out_and_back(self):
        got = ask(CORE + """const put = P.putThing(hero, { id: 'r', name: 'Rope' }, 3); const one = P.takeThing(hero, 'a', 5); const all = P.takeThing(hero, 'w'); const more = P.takeThing(hero, 'a', 99);
          say([qty(put.hero), P.putThing(put.hero, { id: 'r', name: 'Rope' }).done, [0, -1, 1.5, NaN, 10000].map((n) => P.putThing(hero, { id: 'z', name: 'Z' }, n).done),
            qty(one.hero), one.took.qty, qty(all.hero), qty(more.hero), P.takeThing(hero, 'nobody').why, [0, -2, 1.5].map((n) => P.takeThing(hero, 'a', n).done),
            qty(P.putBack(one.hero, one.took).hero), P.putBack(all.hero, all.took).hero.inventory.at(-1).equipped, qty(hero)])""")
        whole = [["a", 20], ["w", 1]]
        self.assertEqual(got, [[*whole, ["r", 3]], False, [False] * 5, [["a", 15], ["w", 1]], 5, [["a", 20]], [["w", 1]], "gone", [False] * 3, whole, True, whole])

    def test_a_thing_by_another_name_keeps_the_books_numbers(self):
        got = ask(CORE + """const h = { id: 'h', inventory: [...hero.inventory, { id: 'p', name: 'Potion of Healing', kind: 'gear', qty: 1 }, { id: 'v', name: 'A dull ring', kind: 'magic', veil: 'tok', qty: 1 }] };
          const it = (id, to, more) => P.editThing(h, id, to, more).it; const sword = it('w', { name: ' Dawnbringer ' }, { inBook: true }); const again = P.editThing({ inventory: [sword] }, 'w', { name: 'Dusk' }, { inBook: true }).it;
          say([[sword.name, sword.base, sword.equipped], [again.name, again.base], it('p', { name: 'Red vial' }, { inBook: true }).magic, it('w', { name: 'My find' }).base ?? null,
            [it('v', { name: 'A bright ring' }, { inBook: true })].map((x) => [x.magic ?? null, x.base ?? null, x.veil])[0], P.editThing(h, 'w', { name: '  ' }).why, P.editThing(h, 'w', { qty: 0 }).why,
            P.editThing(h, 'w', { charges: { left: 1, day: 1 } }).why, it('w', { text: 'Warm.', attuned: true, equipped: false }), 'text' in P.editThing({ inventory: [{ id: 'w', name: 'X', text: 'old' }] }, 'w', { text: ' ' }).it])""")
        self.assertEqual(got, [["Dawnbringer", "Longsword", True], ["Dusk", "Longsword"], "Potion of Healing", None, [None, None, "tok"], "name", "count", "charges",
                               {"id": "w", "name": "Longsword", "kind": "weapon", "qty": 1, "equipped": False, "text": "Warm.", "attuned": True}, False])

    def test_coins_in_and_out_with_change(self):
        got = ask(CORE + """const f = (coins, out) => { const r = P.moveCoins(hero, coins, out); return [r.done, r.why ?? r.cp, r.hero.currency]; };
          say([f({ gp: 3, cp: 7 }), f({ gp: 1 }, true), f({ cp: 30 }, true), f({ gp: 9 }, true), f({}), f({ gp: -1 }), f({ gp: 1.5 })])""")
        was = {"gp": 2, "sp": 5}
        self.assertEqual(got[0], [True, 307, {"gp": 5, "sp": 5, "cp": 7}])
        self.assertEqual(got[1], [True, -100, {"gp": 1, "sp": 5}])
        self.assertEqual(got[2][:2], [True, -30])
        self.assertEqual(sum(got[2][2].get(c, 0) * n for c, n in (("pp", 1000), ("gp", 100), ("ep", 50), ("sp", 10), ("cp", 1))), 220)
        self.assertEqual(got[3:], [[False, "poor", was], [False, "count", was], [False, "count", was], [False, "count", was]])


class OnTheDesk(_Trading):
    def opened(self, mode="dm-screen", name="Ann Vell"):
        page = self.desk(mode)
        page.wait_for_selector(".party-open")
        self.shoot(page, f"road-{mode}")
        page.click(f".party-open button:text-is('{name}')")
        page.wait_for_selector(".packdesk .pd-has")
        return page

    def pack(self, hid="ann"):
        return {i["id"]: i for i in self.disk("characters", hid)["inventory"]}

    def names(self, hid="ann"):
        return [(i["name"], i["qty"]) for i in self.disk("characters", hid)["inventory"]]

    def shoot(self, page, name):
        if os.environ.get("PICTURES"):
            page.wait_for_timeout(300)
            page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def give(self, page, what, many=1):
        page.fill("[data-keep='packdesk:name']", what)
        page.fill("[data-keep='packdesk:many']", str(many))
        page.click("[data-keep='packdesk:give']")

    def test_give_and_the_phone_has_it(self):
        phone = self.phone("ann")
        dm = self.opened()
        # It opens at its top, with the hand where a name is typed.
        self.assertEqual(dm.evaluate("() => [document.querySelector('.action-sheet').scrollTop, document.activeElement.dataset.keep]"), [0, "packdesk:name"])
        self.give(dm, "Rope", 2)
        self.came(lambda: self.names()[-1], ("Rope", 2))
        phone.wait_for_selector(".p-thing:has-text('Rope')")
        dm.wait_for_function("() => document.querySelector('[data-keep=\"packdesk:name\"]').value === '' && document.querySelector('[data-keep=\"packdesk:many\"]').value === '1'")
        self.came(lambda: [(e["characterId"], e["payload"]["items"]) for e in self.story("item_gained")], [("ann", ["Rope x2"])])
        # No book has it: asked about once, and then it is a plain thing.
        self.give(dm, "A silver key")
        dm.wait_for_selector(".pd-ask:has-text('No book has \"A silver key\"')")
        self.assertEqual(len(self.pack()), 4)
        self.shoot(dm, "pack-wide")
        dm.click("[data-keep='packdesk:plain']")
        self.came(lambda: self.names()[-1], ("A silver key", 1))
        # A sword of a book comes with its dice, and goes to whoever is chosen above.
        dm.click("[data-keep='packdesk:who:bob']")
        self.give(dm, "longsword")
        self.came(lambda: self.disk("characters", "bob")["inventory"][-1].get("damage", "").split(" ")[0], "1d8")
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_take_and_put_back(self):
        dm = self.opened()
        dm.click("[data-keep='packdesk:take:arr:1']")
        self.came(lambda: self.pack()["arr"]["qty"], 19)
        dm.click("[data-keep='packdesk:take:sw:all']")
        self.came(lambda: "sw" in self.pack(), False)
        self.came(lambda: [e["payload"]["item"] for e in self.story("item_lost")], ["Arrow", "Moonblade"])
        dm.click("[data-keep='packdesk:back']")
        self.came(lambda: [self.pack().get("sw", {}).get(k) for k in ("equipped", "attuned", "costCp")], [True, True, 500000])
        dm.wait_for_selector(".pd-ask:has-text('You took Arrow.')")
        # Not in the Story, when the DM says so.
        dm.click("[data-keep='packdesk:story']")
        dm.click("[data-keep='packdesk:take:anvil:all']")
        self.came(lambda: "anvil" in self.pack(), False)
        dm.wait_for_timeout(300)
        self.assertEqual(len(self.story("item_lost")), 2)
        self.assertEqual(dm.crashed, [])

    def test_change_keeps_what_the_phone_did_meanwhile(self):
        dm = self.opened()
        fold = ".pd-change[data-keep='packdesk:ann:arr']"
        dm.click(f"{fold} summary")
        dm.fill("[data-keep='packdesk:ann:arr:name']", "Silvered arrow")
        dm.fill("[data-keep='packdesk:ann:arr:text']", "It shines <b>faintly</b>.")
        # Three are shot while the DM writes. What was typed stays, and so does the count.
        ann = self.disk("characters", "ann")
        ann["inventory"][1]["qty"] = 17
        self.assertEqual(self.request("PUT", "/api/characters/ann", ann, token=self.seats["ann"]).status, 200)
        dm.wait_for_selector("li[data-thing='arr'] .pd-name:has-text('x17')")
        self.assertEqual(dm.input_value("[data-keep='packdesk:ann:arr:name']"), "Silvered arrow")
        dm.click("[data-keep='packdesk:ann:arr:save']")
        self.came(lambda: [self.pack()["arr"].get(k) for k in ("name", "qty", "text")], ["Silvered arrow", 17, "It shines <b>faintly</b>."])
        dm.click(".pd-change[data-keep='packdesk:ann:sw'] summary")
        dm.uncheck("[data-keep='packdesk:ann:sw:worn']")
        self.shoot(dm, "pack-change")
        dm.click("[data-keep='packdesk:ann:sw:save']")
        self.came(lambda: [self.pack()["sw"].get(k) for k in ("equipped", "attuned")], [False, True])
        self.assertEqual(dm.crashed, [])

    def test_coins(self):
        dm = self.opened()
        dm.fill("[data-keep='packdesk:coin:gp']", "8")
        dm.click("[data-keep='packdesk:coins:give']")
        self.came(lambda: self.disk("characters", "ann")["currency"]["gp"], 20)
        dm.wait_for_function("() => document.querySelector('[data-keep=\"packdesk:coin:gp\"]').value === ''")
        dm.fill("[data-keep='packdesk:coin:gp']", "500")
        dm.click("[data-keep='packdesk:coins:take']")
        dm.wait_for_selector("#toast:has-text('They do not have that much coin')")
        dm.fill("[data-keep='packdesk:coin:gp']", "5")
        dm.click("[data-keep='packdesk:coins:take']")
        self.came(lambda: self.disk("characters", "ann")["currency"]["gp"], 15)
        self.came(lambda: [e["payload"]["delta"] for e in self.story("gold_change")], [800, -500])
        self.assertEqual(dm.crashed, [])

    def test_every_road_leads_to_it(self):
        dm = self.desk("dm-stage")
        dm.click(".party-open button:text-is('Bob Tarn')")
        dm.wait_for_selector("[data-keep='packdesk:who:bob'][aria-pressed='true']")
        dm.keyboard.press("Escape")
        dm.wait_for_selector(".packdesk", state="detached")
        dm = self.desk("dm-screen")
        dm.click("[data-keep='hero:ann']")
        dm.click("[data-keep='about:pack:ann']")
        dm.wait_for_selector("[data-keep='packdesk:who:ann'][aria-pressed='true']")
        dm = self.desk("dm-story")
        dm.click("[data-keep='trades:packs']")
        dm.wait_for_selector(".packdesk .pd-has")
        dm.click(".packdesk button:text-is('Roll treasure')")
        dm.click("[data-keep='loot:packs']")
        dm.wait_for_selector(".packdesk .pd-has")
        dm.keyboard.press("Escape")
        # A hoard that was rolled is still there after a walk to it.
        dm.click("main button:text-is('Roll')")
        was = dm.inner_text("main h3:has-text('gp total')")
        dm.click("[data-keep='loot:packs']")
        dm.click(".packdesk button:text-is('Roll treasure')")
        dm.wait_for_selector(".packdesk", state="detached")
        dm.wait_for_function("(was) => [...document.querySelectorAll('main h3')].some((h) => h.innerText === was)", arg=was)
        self.assertEqual(dm.crashed, [])

    def test_veiled_and_the_charges_that_are_left(self):
        phone = self.phone("ann")
        dm = self.opened()
        self.give(dm, "Cloak of Invisibility")
        self.came(lambda: self.names()[-1][0], "Cloak of Invisibility")
        cloak = self.disk("characters", "ann")["inventory"][-1]["id"]
        dm.click(f"li[data-thing='{cloak}'] .pd-change summary")
        left = f"[data-keep='packdesk:ann:{cloak}:left']"
        dm.wait_for_selector(left)
        self.assertEqual(dm.input_value(left), "3")
        dm.fill(left, "9")
        dm.click(f"[data-keep='packdesk:ann:{cloak}:save']")
        dm.wait_for_selector("#toast:has-text('It does not hold that many charges')")
        dm.fill(left, "1")
        dm.click(f"[data-keep='packdesk:ann:{cloak}:save']")
        self.came(lambda: [self.pack()[cloak].get("charges", {}).get(k) for k in ("left", "day", "campaign")], [1, 12, "c"])
        # Veiled: the phone is never sent what it is.
        dm.fill("[data-keep='packdesk:name']", "Ring of Protection")
        dm.click("[data-keep='packdesk:veil']")
        dm.fill("input[aria-label='What it looks like, in a name']", "A dull ring")
        dm.click("button:text-is('Give it as this')")
        self.came(lambda: self.names()[-1][0], "A dull ring")
        self.assertNotIn("Ring of Protection", json.dumps(self.disk("characters", "ann")))
        phone.wait_for_selector(".p-thing:has-text('A dull ring')")
        dm.wait_for_selector(".packdesk .pd-name:has-text('Veiled')")
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_find_opens_it(self):
        dm = self.desk("dm-screen")
        dm.keyboard.press("Control+k")
        dm.fill(".find-top input", "Bob Tarn")
        dm.click(".find-row:has-text('Bob Tarn')")
        dm.click(".find-acts button:text-is('Open the pack')")
        dm.wait_for_selector("[data-keep='packdesk:who:bob'][aria-pressed='true']")
        self.assertEqual(dm.crashed, [])

    def test_it_fits_a_phone(self):
        dm = self.opened("dm-stage")
        dm.set_viewport_size({"width": 390, "height": 844})
        self.shoot(dm, "pack-390")
        wide = dm.evaluate("() => { const s = document.querySelector('.action-sheet:has(.packdesk)'); return [s.scrollWidth - s.clientWidth, innerWidth - s.getBoundingClientRect().right]; }")
        self.assertLessEqual(wide[0], 0)
        self.assertGreaterEqual(wide[1], 0)

    def test_a_player_has_no_such_button(self):
        phone = self.phone("ann")
        phone.evaluate("() => { location.hash = 'table'; }")
        phone.wait_for_selector("main [data-rendered='table']")
        self.assertEqual(phone.locator(".party-open").count(), 0)


if __name__ == "__main__":
    unittest.main()
