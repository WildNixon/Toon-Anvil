"""The DM's page "Mechanics" and the players' "House rules at this table", in a browser.

No rule that is built moves a number on a sheet yet. The desk here is given a
file in which one does, and a sheet that it slows, so that the page is tried as
it will be used and not only as it stands today. The rules that are built are
played from this page to a phone in tests/test_mechanics_played.py.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import tests.test_link as link
from tests._harness import ROOT
from tests.test_items import data
from tests.test_link import Browser, hero

FILE = data("table-rules.json")
NAMES = ["Ann", "Borin", "Cass", "Dov", "Esme", "Finn", "Gale", "Hob"]
BUILT = ("minions", "carrying-by-steps")
OWN = {"id": "own-ritual1", "family": "journey", "name": "The ritual", "kind": "words", "carried": "words",
       "says": "Something nears its end.", "source": {"from": "own"}}


def unbuilt(rid, key=None):
    """The file with one rule, or one setting of it, not built yet. Which ones those are changes as they are built."""
    book = copy.deepcopy(FILE)
    rule = next(r for r in book["rules"] if r["id"] == rid)
    (next(s for s in rule["settings"] if s["key"] == key) if key else rule)["waits"] = "P9"
    return book


def built():
    """The file as it will be once these are built."""
    book = copy.deepcopy(FILE)
    for r in book["rules"]:
        if r["id"] in BUILT:
            r.pop("waits", None)
            r["since"] = 1
            for s in r.get("settings", []):
                s.pop("waits", None)
    return book


# Carrying by steps takes 10 feet, as it will when the sheet's sums know it.
SLOWED = """
export function derive(hero, sources) {
  const d = bareDerive(hero, sources);
  if (sources?.tableRules?.get('carrying-by-steps')?.state.on && hero.id !== 'ann') d.speeds.walk -= 10;
  return d;
}"""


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


class Desk(Browser):
    size = {"width": 1200, "height": 900}

    def camp(self, **rules):
        self.sandbox.write_record("campaigns", "camp", {"id": "camp", "name": "Camp", "active": True, "day": 14,
                                                        "tableRules": {"v": 1, "seen": FILE["version"], "set": {}, "own": [], **rules}})

    def heroes(self, n=5):
        for name in NAMES[:n]:
            self.sandbox.write_record("characters", name.lower(), hero(name.lower(), name))
        (self.sandbox.data / "characters" / "kim.json").unlink(missing_ok=True)

    def open(self, rich=True, *, book=None, size=None, hash_="dm-mechanics", **kw):
        page = self.page(role=kw.pop("role", "dm"), **kw)
        page.set_viewport_size(size or self.size)
        self.faults = []
        page.on("pageerror", lambda e: self.faults.append(str(e)))
        if book:
            page.route("**/table-rules.json", lambda r: r.fulfill(json=book))
        if rich:
            page.route("**/table-rules.json", lambda r: r.fulfill(json=built()))
            text = (ROOT / "app" / "core" / "derive.js").read_text(encoding="utf-8")
            self.assertIn("export function derive(", text)
            page.route("**/core/derive.js", lambda r: r.fulfill(content_type="text/javascript",
                                                                body=text.replace("export function derive(", "function bareDerive(") + SLOWED))
        page.goto(f"{self.base}/#{hash_}")
        page.wait_for_selector(f"[data-rendered='{hash_}'] :is(.mech, .panel, .frame)")
        return page

    def rule(self, page, rid, family=None):
        """Open one rule as a DM does: its family, then its row."""
        if page.locator(".mech.is-open .mech-back button:visible").count():
            page.click(".mech-side .mech-back button")
        row = f".mech-row[data-rule='{rid}']"
        if family and not page.locator(row).count():
            page.click(f".mech-family > summary:has(.mech-name:text-is({json.dumps(family)}))")
        if not page.locator(row).is_visible():
            page.click(".mech-family[open] .mech-later > summary")
        page.click(row)
        page.wait_for_selector(".mech-side h3")

    def foot(self, page, words):
        self.tap(page, f".mech-foot button:text-is({json.dumps(words)})")

    def tap(self, page, what):
        """A press that is no bounce of the one before: this test is quicker than any thumb."""
        page.wait_for_selector(what)
        page.evaluate("async () => (await import('/ui/taps.js')).newTap('dm-mechanics')")
        page.click(what)

    def set_now(self):
        return self.get("/api/campaigns/camp").body["tableRules"]["set"]

    def side(self, page):
        return page.inner_text(".mech-side")

    def wide(self, page):
        return page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")


class ThePage(Desk):
    def setUp(self):
        super().setUp()
        self.heroes()
        self.camp()

    def test_the_families_stand_in_order_with_their_counts_and_fold(self):
        page = self.open(rich=False)
        names = page.eval_on_selector_all(".mech-family .mech-name", "(n) => n.map((x) => x.textContent)")
        self.assertEqual(names, [f["name"] for f in FILE["families"]])
        self.assertEqual(page.locator(".mech-row").count(), 0, "a folded family draws no rows")
        fight = page.locator(".mech-family", has=page.locator(".mech-name:text-is('Fighting')"))
        self.assertIn("10 on", fight.locator("> summary .mech-count").inner_text())
        fight.locator("> summary").click()
        ready = [r["id"] for r in FILE["rules"] if r["family"] == "fighting" and not r.get("waits")]
        self.assertEqual(fight.locator(".mech-row").count(), len(ready), "what is not built has a fold of its own")
        fight.locator(".mech-later > summary").click()
        self.assertEqual(fight.locator(".mech-row").count(), sum(r["family"] == "fighting" for r in FILE["rules"]))
        # Left open, it is open again after another screen.
        page.evaluate("() => { location.hash = '#dm-prep'; }")
        page.wait_for_selector("[data-rendered='dm-prep']")
        page.evaluate("() => { location.hash = '#dm-mechanics'; }")
        page.wait_for_selector(".mech-row[data-rule='opportunity-attacks']")
        self.assertEqual(self.faults, [])

    def test_no_row_has_a_switch_and_what_changes_stands_before_the_press(self):
        page = self.open()
        self.rule(page, "carrying-by-steps", "Gear and loads")
        self.assertEqual(page.locator(".mech-list :is([role=switch], input:not([type=search]), .act)").count(), 0)
        text = self.side(page)
        self.assertIn("Borin: Speed from 30 ft to 20 ft", text)
        self.assertIn("Ann: nothing changes.", text)
        self.assertIn("No table is open. These are all the heroes on this computer.", text)
        self.assertLess(text.index("If you turn it on"), text.index("Turn it on", text.index("If you turn it on") + 20))
        self.assertEqual(self.set_now(), {}, "nothing is written by looking")
        self.foot(page, "Turn it on")
        self.until(page, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it off'")
        self.assertTrue(self.set_now()["carrying-by-steps"]["on"])
        self.shows(page, "In use at this table (1)", ".mech-tabs")
        text = self.side(page)
        self.assertIn("Who it touches right now", text)
        self.assertIn("Borin: Speed from 20 ft to 30 ft", text)      # if it is turned off
        self.assertIn("Day 14", text)
        self.tap(page, ".mech-side .mech-history button:text-is('Undo')")
        self.until(page, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it on'")
        self.assertFalse(self.set_now()["carrying-by-steps"]["on"])

    def test_a_setting_redraws_what_it_changes_and_nothing_is_saved_until_the_press(self):
        page = self.open()
        self.rule(page, "rests", "Rest")
        self.assertIn("The book says: All", self.side(page))
        self.assertNotIn("Back to the book", self.side(page))
        page.click(".mech-options label:has-text('Half')")
        self.shows(page, "Half of all, at least 1, the largest first, not All", ".mech-dry")
        page.wait_for_selector(".mech-link:text-is('Back to the book')")
        self.assertEqual(self.set_now(), {})
        self.foot(page, "Change")
        self.until(page, "() => !document.querySelector('.mech-dry').textContent")
        self.assertEqual(self.set_now()["rests"]["settings"]["hitDice"], "half")
        self.shows(page, "As the 2024 rules, with 1 change", ".mech-sum")
        # A number stays in its bounds, and the way back is read before it is pressed too.
        box = page.locator(".mech-number input").first
        box.fill("99")
        box.press("Tab")
        self.assertEqual(box.input_value(), box.get_attribute("max"))
        page.click(".mech-foot button:text-is('Leave it as it was')")
        page.click(".mech-foot button:text-is('All settings back to the book')")
        self.shows(page, "All, not Half of all", ".mech-dry")
        self.assertEqual(self.set_now()["rests"]["settings"]["hitDice"], "half")
        self.foot(page, "Change")
        self.shows(page, "As the 2024 rules", ".mech-sum")
        self.until(page, "() => !document.querySelector('.mech-sum').textContent.includes('change')")

    def test_the_search_looks_in_all_families_and_the_box_is_never_rebuilt(self):
        page = self.open(rich=False)
        page.evaluate("() => { window.box = document.querySelector('.mech input[type=search]'); }")
        page.type(".mech input[type=search]", "hit dice")
        self.shows(page, "famil", ".mech-found")
        self.assertTrue(page.evaluate("() => window.box === document.querySelector('.mech input[type=search]') && document.activeElement === window.box"))
        self.assertGreater(page.locator(".mech-row[data-rule='rests']").count(), 0)
        page.fill(".mech input[type=search]", "zzz")
        self.shows(page, 'No rule has "zzz" in it.', ".mech-found")
        page.fill(".mech input[type=search]", "")
        page.select_option(".mech-filters select >> nth=0", "on")
        self.assertEqual(page.locator(".mech-later").count(), 0)
        on = sum(r["book"]["on"] and not r.get("waits") for r in FILE["rules"])
        self.shows(page, f"{on} rules in ", ".mech-found")

    def test_what_cannot_be_pressed_says_why(self):
        page = self.open(rich=False, book=unbuilt("attunement", "limit"))
        for rid, family, words in (("hit-points", "The base of the game", "This cannot be switched off"), ("minions", "Monsters", "there is nothing to switch"),
                                   ("trading", "The table", "It is under \"The table\", beside every tab of the Screen"), ("attunement", "Magic items", "Changing this is not built yet")):
            with self.subTest(rid):
                if page.locator(".mech-row[data-rule]").count():
                    page.evaluate("() => document.querySelectorAll('.mech-family[open] > summary').forEach((s) => s.click())")
                    page.wait_for_timeout(100)
                self.rule(page, rid, family)
                self.assertIn(words, self.side(page))
                self.assertEqual(page.locator(".mech-foot").count(), 0)

    def test_a_row_that_is_not_built_says_what_the_table_can_do_meanwhile(self):
        page = self.open(rich=False)
        page.fill(".mech input[type=search]", "disease")
        self.shows(page, "Poison and oil on a weapon", ".mech-list")
        page.fill(".mech input[type=search]", "")
        self.rule(page, "move-an-enchantment", "Magic items")
        text = self.side(page)
        self.assertIn("Not built yet", text)
        self.assertIn("For now: Change the item by hand in the pack.", text)
        self.assertEqual(page.locator(".mech-foot").count(), 0)
        self.assertEqual(self.faults, [])

    def test_opportunity_attacks_as_the_page_stands_today(self):
        page = self.open(rich=False)
        self.rule(page, "opportunity-attacks", "Fighting")
        self.assertIn("Nothing in what the sheets work out changes for any hero.", self.side(page))
        self.foot(page, "Turn it off")
        self.until(page, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it on'")
        lines = [e["summary"] for e in self.get("/api/events").body if e["type"] == "rule_changed"]
        self.assertEqual(lines, ["The DM turned Opportunity attacks off"])
        self.assertEqual(self.faults, [])

    def test_two_quick_taps_are_one_change(self):
        page = self.open()
        self.rule(page, "flanking", "Fighting")
        page.locator(".mech-foot button").first.dblclick()
        self.until(page, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it off'")
        page.wait_for_timeout(200)
        self.assertTrue(self.set_now()["flanking"]["on"])
        # The same thumb, still bouncing when "Turn it off" has come where "Turn it on" was.
        page.evaluate("async () => { (await import('/ui/taps.js')).tapped('dm-mechanics');"
                      " document.querySelector('.mech-foot button').click(); }")
        page.wait_for_timeout(300)
        self.assertTrue(self.set_now()["flanking"]["on"])
        self.assertEqual(len([e for e in self.get("/api/events").body if e["type"] == "rule_changed"]), 1)

    def test_opening_a_rule_with_eight_heroes_is_quick(self):
        self.heroes(8)
        page = self.open()
        self.rule(page, "carrying-by-steps", "Gear and loads")
        took = page.evaluate("""async () => { const times = [];
          for (let i = 0; i < 6; i += 1) for (const id of ['carrying', 'carrying-by-steps']) {
            const row = document.querySelector(`.mech-row[data-rule='${id}']`); const at = performance.now(); row.click();
            void document.body.offsetHeight; if (id === 'carrying-by-steps') times.push(performance.now() - at);
            await new Promise((ok) => requestAnimationFrame(ok)); }
          return times.sort((a, b) => a - b)[3]; }""")
        print(f"\n  a rule opens over eight heroes in {took:.0f} ms (the middle of six)")
        self.assertLess(took, 150, "the bar the plan set")

    def test_what_the_book_has_and_this_table_never_used_is_offered_once(self):
        self.camp(seen=0)
        page = self.open()
        self.shows(page, "In use at this table (16)", ".mech-tabs")
        offered = page.eval_on_selector_all(".mech-row[data-rule]", "(rows) => rows.map((r) => r.dataset.rule)")
        self.assertEqual(sorted(offered), sorted(r["id"] for r in FILE["rules"] if r.get("since")), "what the book has on and came after this table")
        page.click(".mech-row[data-rule='instant-death']")
        self.foot(page, "Leave it off, and do not offer it again")
        self.until(page, "() => !document.querySelector('.mech-side').textContent.includes('do not offer')")
        self.assertIs(self.set_now()["instant-death"]["on"], False)
        self.shows(page, "Changed", ".mech-side")       # it is off, and the book has it on
        self.assertNotIn("curses", self.set_now(), "the other one is still asked")
        self.assertIn("New to your table", page.inner_text(".mech-row[data-rule='curses']"))

    def test_with_no_campaign_it_says_where_to_start(self):
        (self.sandbox.data / "campaigns" / "camp.json").unlink()
        page = self.open()
        self.shows(page, "Rules belong to a campaign", "main")


class SetsAndFiles(Desk):
    def setUp(self):
        super().setUp()
        self.heroes()
        self.camp()

    def test_a_set_is_read_first_taken_once_and_undone_once(self):
        page = self.open()
        page.click(".mech-line button:text-is('Sets')")
        page.click("button[aria-label='Look at Gritty']")
        text = self.side(page)
        self.assertRegex(text, r"This changes \d rules and moves 4 numbers on 4 heroes")
        self.assertIn("System shock", text)
        self.assertNotIn("Not built yet", text)
        self.assertEqual(self.set_now(), {})
        self.foot(page, "Take this set")
        self.until(page, "() => /with \\d changes/.test(document.querySelector('.mech-sum').textContent)")
        self.assertTrue(self.set_now()["carrying-by-steps"]["on"])
        # The DM's own, by a name.
        page.click(".mech-line button:text-is('Sets')")
        page.fill("input[aria-label='A name for the set']", "Our winter")
        self.tap(page, "button:text-is('Save this as a set')")
        page.wait_for_selector("button[aria-label='Look at Our winter']")
        page.click(".mech-line button:text-is('What changed')")
        self.tap(page, ".mech-side button:has-text('Undo all')")
        self.until(page, "() => !document.querySelector('.mech-sum').textContent.includes('change')")

    def test_a_set_says_what_it_has_to_leave_out(self):
        page = self.open(rich=False, book=unbuilt("carrying-by-steps"))
        page.click(".mech-line button:text-is('Sets')")
        page.click("button[aria-label='Look at Gritty']")
        text = self.side(page)
        self.assertIn("and no number on any sheet", text)
        self.assertRegex(text, r"Not built yet, so left out\s+Carrying by steps")

    def test_rules_go_out_to_a_file_and_come_in_after_they_are_read(self):
        self.camp(set={"flanking": {"on": True, "settings": {"gives": "adv"}}, OWN["id"]: {"on": True}}, own=[OWN])
        page = self.open()
        page.click(".mech-line button:text-is('Sets')")
        with page.expect_download() as got:
            page.click("button:text-is('Export the rules')")
        out = json.loads(Path(got.value.path()).read_text(encoding="utf-8"))
        self.assertEqual(sorted(out["set"]), ["flanking", OWN["id"]])
        self.assertEqual([r["name"] for r in out["own"]], ["The ritual"])
        out["set"]["from-tomorrow"] = {"on": True}
        out["own"].append({**OWN, "id": "flanking", "name": "Not so"})
        self.camp()
        page.reload()
        page.wait_for_selector(".mech")
        page.click(".mech-line button:text-is('Sets')")
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(out, f)
            f.flush()
            page.set_input_files("input[type=file]", f.name)
            page.wait_for_selector(".mech-foot button:text-is('Take these rules')")
        text = self.side(page)
        for words in ("comes in, switched on", "1 rule in this file is not in this version of the app: from-tomorrow", "Not so: it has the id of a rule of the app."):
            self.assertIn(words, text)
        self.assertEqual(self.set_now(), {})
        self.foot(page, "Take these rules")
        self.until(page, "() => /with 2 changes/.test(document.querySelector('.mech-sum').textContent)")
        self.assertTrue(self.set_now()["flanking"]["on"])


class AtATable(Desk):
    def setUp(self):
        super().setUp()
        self.heroes()
        self.camp()
        out = self.post("/api/table/open", {"name": "DM", "campaignId": "camp"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)

    def fight(self):
        self.assertIn(self.put("/api/encounters/current", {"id": "current", "started": True, "fightId": "f-1", "round": 3, "turn": 0, "combatants": [
            {"id": "c1", "name": "Borin", "kind": "pc", "characterId": "borin", "hp": 20, "maxHp": 28, "initiative": 15}]}, token=self.dm).status, (200, 201))

    def test_a_change_waits_for_the_fight(self):
        ann = self.seat("Ann", "ann")
        self.fight()
        page = self.open(token=self.dm)
        self.shows(page, "A fight is on: round 3, Borin's turn.", ".mech-fight")
        self.rule(page, "initiative", "Fighting")
        page.click(".mech-options label:has-text('Each side once')")
        self.assertEqual(page.eval_on_selector_all(".mech-foot button", "(n) => n.map((b) => b.textContent)")[:2],
                         ["Change when this fight ends", "Change now"])
        self.foot(page, "Change when this fight ends")
        page.wait_for_selector(".mech-wait")
        self.shows(page, "Waiting for the fight to end", ".mech-list .mech-row[data-rule='initiative']")
        self.assertEqual(self.set_now_as(self.dm), {})
        # It ends, and the page is told.
        self.delete("/api/encounters/current", token=self.dm)
        self.until(page, "() => /with 1 change/.test(document.querySelector('.mech-sum').textContent)")
        self.assertEqual(self.set_now_as(self.dm)["initiative"]["settings"]["rolls"], "sides")
        self.assertTrue(ann)

    def set_now_as(self, token):
        return self.get("/api/campaigns/camp", token=token).body["tableRules"]["set"]

    def test_the_players_read_what_they_were_shown_and_no_secret(self):
        ann = self.seat("Ann", "ann")
        desk = self.open(token=self.dm)
        self.rule(desk, "minions", "Monsters")
        self.tap(desk, ".mech-side button:text-is('Keep it to yourself')")
        desk.wait_for_selector(".mech-side button:text-is('Show it to the players')")
        self.foot(desk, "Turn it on")
        self.until(desk, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it off'")
        self.rule(desk, "flanking", "Fighting")
        self.foot(desk, "Turn it on")
        self.until(desk, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it off'")
        self.rule(desk, "opportunity-attacks")
        self.foot(desk, "Turn it off")
        self.until(desk, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it on'")

        for size in ({"width": 390, "height": 844}, {"width": 360, "height": 740}):
            phone = self.open(token=ann, role="player", last="ann", hash_="sheet", size=size)
            phone.click("button:text-is('House rules at this table (2)')")
            self.shows(phone, "What changed lately", ".house")
            text = phone.inner_text(".house")
            self.assertIn("Rules your DM has shown you: 2.", text)
            self.assertIn("What flanking gives: +2 to hit.", text)
            self.assertIn("No opportunity attacks", text)
            self.assertEqual(phone.eval_on_selector_all(".house-name", "(n) => n.map((x) => x.textContent)"), ["Fighting"])
            self.assertNotIn("inion", phone.inner_text("body"))
            self.assertLessEqual(self.wide(phone), 0)
        # It follows the table while it is open.
        self.foot(desk, "Turn it on")
        self.shows(phone, "Rules your DM has shown you: 1.", ".house")
        phone.click(".action-sheet button:text-is('Close')")
        phone.evaluate("() => { location.hash = '#settings'; }")
        phone.click("button:text-is('Read the house rules')")
        self.shows(phone, "Rules your DM has shown you: 1.", ".house")

    def test_whose_phone_is_behind(self):
        self.seat("Borin", "borin")
        page = self.open(token=self.dm)
        self.rule(page, "flanking", "Fighting")
        self.foot(page, "Turn it on")
        self.until(page, "() => document.querySelector('.mech-foot button')?.textContent === 'Turn it off'")
        self.assertEqual(page.locator(".mech-behind").count(), 0)
        page.wait_for_timeout(1100)     # the server counts in whole seconds
        self.post("/api/events", {"type": "roll", "characterId": "borin", "payload": {"total": 7}, "campaignId": "camp", "rules": "older"}, token=self.dm)
        self.shows(page, "Borin's phone has not got the last change yet.", ".mech-behind")


class OnAPhone(Desk):
    size = {"width": 360, "height": 740}

    def test_it_is_one_press_from_the_stage_and_back(self):
        self.heroes()
        self.camp()
        page = self.open(hash_="dm-stage")
        page.click("main button:text-is('Mechanics')")
        page.wait_for_selector(".mech")
        self.assertLessEqual(self.wide(page), 0)

    def test_an_open_rule_takes_the_screen_and_back_goes_where_it_was(self):
        self.heroes()
        self.camp()
        page = self.open()
        self.assertLessEqual(self.wide(page), 0)
        page.click(".mech-family > summary:has(.mech-name:text-is('Fighting'))")
        # Clear of the menu at the foot, or the press itself would scroll first.
        page.locator(".mech-row[data-rule='flanking']").evaluate("(n) => n.scrollIntoView({ block: 'center' })")
        at = page.evaluate("() => window.scrollY")
        page.click(".mech-row[data-rule='flanking']")
        self.assertFalse(page.locator(".mech-list").is_visible())
        self.assertLessEqual(self.wide(page), 0)
        small = page.eval_on_selector_all(".mech-side :is(button, label, select, input[type=number])",
                                          "(n) => n.filter((x) => x.offsetParent && x.offsetHeight < 43).map((x) => x.textContent)")
        self.assertEqual(small, [], "too small for a finger")
        page.click(".mech-side .mech-back button")
        self.assertTrue(page.locator(".mech-row[data-rule='flanking']").is_visible())
        self.assertLess(abs(page.evaluate("() => window.scrollY") - at), 60)
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.rule"), "flanking")
        for tab in ("Sets", "What changed"):
            page.click(f".mech-line button:text-is({json.dumps(tab)})")
            self.assertLessEqual(self.wide(page), 0)
            page.click(".mech-side .mech-back button")


if __name__ == "__main__":
    unittest.main()
