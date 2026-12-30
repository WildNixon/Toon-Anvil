"""Rules that the table plays and the app only says: the form for one, the ready
ones that others are made from, and what a check and a leap come to (P5 of
docs/ACTION-PLAN-MECHANICS.md).

First in node, on every row of the file. Then one server, the DM's page and a phone.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_mechanics_played import Played
from tests.test_tablerules import DESK
from tests.test_v37_fight import setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)
from tests._harness import ROOT

FILE = json.loads((ROOT / "app/data/table-rules.json").read_text(encoding="utf-8"))
MAKES = {r["id"]: r for r in FILE["rules"] if r.get("makes")}
IN_WORDS = {i for i, r in MAKES.items() if r["makes"].get("kind") == "words"}
SIDE = ".mech-side"
DESK = DESK.replace("json: async () => ruled", "json: async () => book")      # the shipped rules, not the little file of that test
FORM = "const F = await import(app + 'modes/dm/rule-form.js');\n"


@unittest.skipUnless(NODE, "needs node")
class EveryReadyOne(unittest.TestCase):
    def test_each_is_a_rule_as_it_stands(self):
        """Opened, named and made, with nothing else typed: it is saved whole, in its own family, and may be secret when it moves no number."""
        got = ask(DESK + FORM + """
          const out = {};
          for (const r of desk.book.rules.filter((x) => x.makes && x.makes.on !== 'item')) {
            const d = F.draftOf({ ...r.makes, like: r.id }); const bare = F.wrongWith(d); d.name ||= 'Mine'; const wrong = F.wrongWith(d);
            const rec = { ...F.recordFrom(d), id: `own-${String(Object.keys(out).length).padStart(6, '0')}` };
            desk = await D.saveOwn(desk, rec, { on: true, secret: d.secret }); const at = desk.rules.get(rec.id); const kept = D.recordOf(desk, rec.id);
            out[r.id] = { bare, wrong, on: at.state.on, secret: Boolean(at.secret), family: kept.family, like: kept.like, says: kept.says, hush: 'hush' in kept, kind: kept.kind };
          }
          say(out);""")
        self.assertGreater(len(got), 40)
        for rid, r in got.items():
            made = MAKES[rid]["makes"]
            with self.subTest(rid):
                self.assertIn(r["bare"], (None, "Give it a name first."))
                self.assertEqual((r["wrong"], r["on"], r["secret"], r["like"], r["hush"]), (None, True, bool(made.get("hush")), rid, False))
                self.assertEqual(r["says"], made.get("says", ""), "nothing of it is cut")
                if rid in IN_WORDS:
                    self.assertEqual((r["kind"], r["family"]), ("words", MAKES[rid]["family"]))

    def test_the_words_are_plain_and_enough_to_play_by(self):
        self.assertGreaterEqual(len(IN_WORDS), 37)
        for rid in IN_WORDS:
            text = MAKES[rid]["makes"]["says"]
            with self.subTest(rid):
                self.assertNotRegex(text, r"[—–;]| - |!")
                self.assertTrue(80 < len(text) <= 600 and text.endswith("."), len(text))

    def test_a_page_of_words_is_kept_and_a_count_is_short(self):
        got = ask(DESK + FORM + """const long = 'word '.repeat(900);
          const make = async (id, record) => { desk = await D.saveOwn(desk, { id, name: 'A', ...record }, { on: true }); return D.recordOf(desk, id).says.length; };
          say([await make('own-aaaa', { kind: 'words', says: long }), await make('own-bbbb', { kind: 'tracker', range: [0, 3], says: long }),
            T.playerView(desk.campaign, desk.book).own.map((r) => r.says.length)])""")
        self.assertEqual(got, [3000, 600, [3000, 600]])

    def test_what_a_check_comes_to(self):
        got = ask(DESK + """const laid = (settings, on = true) => T.joinRules(desk.book, { v: 1, seen: 5, set: { degrees: { on, settings } }, own: [] });
          const of = (rules, total, dc, passed = total >= dc, nat = null, naturals = false) => T.degreeOf(rules, passed, { total, nat }, dc, naturals);
          const r = laid({ price: 2, well: 5 });
          say([[12, 13, 14, 15, 19, 20].map((n) => of(r, n, 15)), of(laid({ price: 0, well: 0 }), 14, 15), of(laid({ price: 0, well: 0 }), 30, 15), of(laid({}, false), 14, 15), of(null, 14, 15),
            // A 1 that fails by itself is no near miss, and a 20 that passed under the DC is no great one.
            of(r, 16, 15, false, 1, true), of(r, 14, 15, false, 1, true), of(r, 12, 15, true, 20, true), of(r, 14, null, false)])""")
        self.assertEqual(got, [[None, "price", "price", None, None, "well"], None, None, None, None, None, None, None, None])

    def test_how_far_a_leap_goes(self):
        got = ask("""const R = await import(app + 'core/rules2024.js'); const d = (str, walk = 30) => ({ speeds: { walk }, abilities: { str }, mods: { str: R.abilityMod(str) } });
          console.log(JSON.stringify([R.leapOf(d(15)), R.leapOf(d(3)), R.leapOf(d(1)), R.leapOf(d(15, 0)), R.leapSays(d(15, 0))]))""")
        self.assertEqual(got, [{"far": 15, "high": 5}, {"far": 3, "high": 0}, {"far": 1, "high": 0}, None, None])


class AtTheTable(Played):
    def own(self):
        return (self.disk("campaigns", "c").get("tableRules") or {}).get("own") or []

    def make(self, page, rid, family):
        if not page.locator(".mech-tabs button[aria-selected=true]:text-is('All rules')").count():
            page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, rid, family)
        self.tap(page, f"{SIDE} button:text-is('Make one')")

    def read(self, kim):
        kim.evaluate("async () => { (await import('/modes/sheet/houserules.js')).openHouseRules(); }")
        kim.wait_for_selector(".house")

    def test_one_of_the_ready_ones_is_changed_and_played(self):
        page, kim = self.mech(), self.phone()
        self.make(page, "object-handling", "The table")
        self.assertEqual(page.input_value("[data-keep='form:name']"), "Handling things on a turn")
        self.assertIn("one small thing for nothing", page.input_value("[data-keep='form:says']"))
        self.assertEqual(page.locator(".mech-form [aria-label='It goes from 0 to']").count(), 0)
        page.fill("[data-keep='form:says']", "Two small things for nothing on your turn.")
        self.shows(page, "Players read it on their page", ".mech-dry")
        shoot(page, "words-form")
        self.foot(page, "Make it and turn it on")
        self.came(lambda: [(r["name"], r["like"], r["kind"], r["family"]) for r in self.own()], [("Handling things on a turn", "object-handling", "words", "table")])
        self.read(kim)
        self.shows(kim, "Two small things for nothing on your turn.", ".house")
        # Changed, it is changed for them. Turned off, it goes.
        self.tap(page, f"{SIDE} button:text-is('Change it')")
        page.fill("[data-keep='form:says']", "Three of them.")
        self.foot(page, "Save the change")
        self.shows(kim, "Three of them.", ".house")
        self.foot(page, "Turn it off")
        self.until(kim, "() => !document.querySelector('.house').innerText.includes('Three of them.')")
        self.assertEqual(page.crashed + kim.crashed, [])

    def test_a_rule_of_ones_own_for_one_hero(self):
        page, kim = self.mech(), self.phone()
        page.click(".mech-top button:text-is('Write a rule')")
        self.shows(page, "Give it a name first.", ".mech-dry")
        page.fill("[data-keep='form:name']", "A debt")
        self.shows(page, "Say in a few words what the table does.", ".mech-dry")
        page.fill("[data-keep='form:says']", "The ferryman may ask one thing.")
        self.foot(page, "Make it and turn it on")
        page.wait_for_selector(f"{SIDE} h3:text-is('A debt')")
        page.locator(f"{SIDE} .mech-part:has(h4:text-is('For whom')) label:has-text('Ann')").click()
        self.foot(page, "Change")
        self.read(kim)
        self.shows(kim, "The ferryman may ask one thing. Not for", ".house")

    def test_what_only_the_dm_shall_see_starts_so_and_is_sent_to_nobody(self):
        page, kim = self.mech(), self.phone()
        self.make(page, "foretelling", "Journey and world")
        self.assertTrue(page.is_checked("[data-keep='form:secret:true']"))
        page.fill("[data-keep='form:name']", "The drowned bell")
        self.foot(page, "Make it and turn it on")
        page.wait_for_selector(f"{SIDE} h3:text-is('The drowned bell')")
        for path in ("/api/campaigns", "/api/events"):
            self.assertNotIn(b"drowned bell", self.get(path, token=self.kim).raw)
        self.assertEqual(self.own(), [])
        self.assertEqual(kim.crashed + page.crashed, [])

    def test_a_blessing_is_given_by_one_press(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page, kim = self.mech(), self.phone()
        saves = "async () => (await import('/core/store.js')).getState().derived.saves.wis.mod"
        was = kim.evaluate(saves)
        self.make(page, "supernatural-gifts", "Minds, souls and standing")
        page.fill("[data-keep='form:name']", "The river's favor")
        self.foot(page, "Make it and turn it on")
        self.tap(page, "button[aria-label=\"The river's favor, Kim Ironhand, one more\"]")
        self.until(kim, f"async () => (await ({saves})()) === {was + 1}")

    def test_the_page_on_a_phone(self):
        page = self.mech()
        page.set_viewport_size({"width": 360, "height": 740})
        page.click(".mech-top button:text-is('Write a rule')")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)
        shoot(page, "words-form-360")


if __name__ == "__main__":
    unittest.main()
