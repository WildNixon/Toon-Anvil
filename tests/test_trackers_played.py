"""A count of the DM's own, from the form on the page Mechanics to every screen it stands on.

One server, the DM's browser and a player's phone that is open all the while.
What a count comes to in numbers is in tests/test_trackers.py.
"""
from __future__ import annotations

import json
import unittest

from tests import _phone_pack as pack
from tests.doors import hero_page
from tests.test_link import hero
from tests.test_mechanics_played import Played
from tests.test_v37_fight import setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)

SIDE = ".mech-side"


class Counts(Played):
    def own(self):
        return (self.disk("campaigns", "c").get("tableRules") or {}).get("own") or []

    def counts(self):
        f = self.sandbox.data / "rule-counts/c.json"
        return self.disk("rule-counts", "c")["counts"] if f.exists() else {}

    def make(self, name, *steps, press="Make it and turn it on", top="10", kind=None, says=None, each=None, secret=False):
        """As a DM does it: the button, the words, the numbers. `steps` are (from, words, effect, how much)."""
        page = self.mech()
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", name)
        if says:
            page.fill("[data-keep='form:says']", says)
        if kind:
            page.click(f".mech-form label:has-text({json.dumps(kind)})")
        page.fill("[aria-label='It goes from 0 to']", top)
        if each:
            page.select_option("[aria-label='For each point: what it does']", label=each[0])
            page.select_option("[aria-label='For each point: how much']", each[1])
        for i, (n, words, what, much) in enumerate(steps, 1):
            page.click("[data-keep='form:add']")
            page.fill(f"[aria-label='Height {i}: from which number']", str(n))
            page.fill(f"[aria-label='Height {i}: its words']", words)
            if what:
                page.select_option(f"[aria-label='Height {i}: what it does']", label=what)
                page.select_option(f"[aria-label='Height {i}: how much']", much)
        if secret:
            page.click(".mech-form label:has-text('Only you see it')")
        self.foot(page, press)
        page.wait_for_selector(f"{SIDE} h3:text-is({json.dumps(name)})")

    def more(self, page, name, who="", by="more", times=1):
        for _ in range(times):
            page.click(f"button[aria-label='{name}, {who + ', ' if who else ''}one {by}']")

    def screen(self):
        dm = self.open("dm-screen", role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1280, "height": 900})
        dm.evaluate("() => { location.hash = '#dm-screen/campaign'; }")
        return dm

    def look(self, kim):
        """The counts of a hero stand on the first screen of the Hero, and in a sheet behind that line."""
        kim.click(".h-counts")
        kim.wait_for_selector(".counts")

    def speed(self, page):
        return page.evaluate("async () => (await import('/core/store.js')).getState().derived.speeds.walk")


class OnEveryScreen(Counts):
    def test_a_count_of_ones_own_goes_everywhere(self):
        kim = self.phone()
        self.assertEqual(kim.locator(".counts, .h-counts").count(), 0)
        was = self.speed(kim)
        self.make("Dread", (2, "Shaken: your hands are not still", "Speed, in feet", "-10"), (4, "Broken: you want to go home", "Checks", "-2"), top="5", says="It rises when you see what should not be.", each=("Checks", "-1"))
        page = self.mech()
        shoot(page, "count-rule-1200")
        self.assertIn("From 4: Broken", page.inner_text(SIDE))
        self.shows(kim, "Dread 0 of 5", ".h-counts")
        self.look(kim)
        self.assertIn("0 of 5", kim.inner_text(".counts"))
        self.assertIn("Your DM moves this.", kim.inner_text(".counts"))
        self.assertEqual(kim.locator(".counts button").count(), 0)
        self.more(page, "Dread", "Kim Ironhand", times=2)
        self.shows(kim, "2 of 5", ".counts")
        self.shows(kim, "Shaken: your hands are not still", ".counts")
        self.until(kim, f"async () => (await import('/core/store.js')).getState().derived.speeds.walk === {was - 10}")
        # A height that nobody has reached is in nothing a phone is sent.
        self.assertNotIn(b"you want to go home", self.get("/api/campaigns", token=self.kim).raw)
        self.assertNotIn("go home", kim.evaluate("async () => JSON.stringify((await import('/core/store.js')).getState().tableRules.list)"))
        self.assertEqual([e["payload"]["to"] for e in self.story("rule_step")], [1, 2])
        # Hero, Now: one line. The features name where it is from. House rules say where everybody stands.
        self.shows(kim, "Dread 2 of 5", ".h-counts")
        pack.shut(kim)
        hero_page(kim, "features")
        self.shows(kim, "Table rule", "main")
        kim.evaluate("() => { location.hash = '#now'; }")
        self.shows(kim, "Dread 2 of 5: -2 to checks, Speed -10 feet.", ".count-note")
        shoot(kim, "count-now")
        kim.evaluate("async () => { (await import('/modes/sheet/houserules.js')).openHouseRules(); }")
        self.shows(kim, "Kim Ironhand 2 of 5", ".house")
        self.shows(kim, "From 2: Shaken", ".house")

    def test_the_first_screen_of_a_phone_has_it_whole(self):
        kim = self.phone()
        kim.set_viewport_size({"width": 360, "height": 640})
        kim.wait_for_selector(".h-choices")
        self.make("Dread", (2, "Shaken: your hands are not still", None, None), top="5")
        self.make("The long patience of the river folk", top="20")
        self.shows(kim, "Dread 0 of 5", ".h-counts")
        cut = kim.evaluate("""() => ['.h-counts', '.h-choices'].filter((w) => { const e = document.querySelector(w); const r = e.getBoundingClientRect();
          const at = [[r.left + 3, r.top + 3], [r.right - 3, r.bottom - 3]].map(([x, y]) => document.elementFromPoint(x, y));
          return r.height < 44 || r.right > innerWidth || !at.every((x) => e.contains(x)); })""")
        shoot(kim, "count-hero-360")
        self.assertEqual(cut, [])
        self.look(kim)
        self.assertIn("The long patience of the river folk", kim.inner_text(".action-sheet"))

    def test_the_screen_moves_it_and_the_party_shows_it(self):
        self.make("Dread", (1, "Shaken: your hands are not still", None, None), top="5")
        dm = self.screen()
        dm.wait_for_selector(".count-row")
        self.more(dm, "Dread", "Ann Ashdown")
        self.came(self.counts, {self.own()[0]["id"]: {"heroes": {"ann": 1}}})
        dm.wait_for_selector(".count-row[data-hero=ann]:has-text('Shaken')")
        shoot(dm, "count-screen", ".count-row")
        dm.evaluate("() => { location.hash = '#dm-stage'; }")
        self.shows(dm, "Shaken", ".party")
        self.press(dm, "Everyone")
        self.shows(dm, "Shaken", ".c-stands")

    def test_one_only_the_dm_sees(self):
        kim = self.phone()
        kim.evaluate("""async () => { window.__heard = []; (await import('/core/live.js')).subscribe(['rule-counts', 'rules-dm', 'campaigns'], (x) => window.__heard.push(JSON.stringify(x))); }""")
        self.make("The marsh wakes", (2, "The lamps go blue", None, None), kind="The whole table has one", top="4", secret=True)
        self.more(self.mech(), "The marsh wakes", times=2)
        self.came(lambda: list(self.disk("rules-dm", "c")["counts"].values()), [{"table": 2}])
        self.assertIn("Secret", self.mech().inner_text(SIDE))
        kim.wait_for_timeout(600)
        self.assertEqual((kim.locator(".counts, .h-counts").count(), self.story("rule_step"), self.counts()), (0, [], {}))
        self.assertNotIn("marsh", "".join(kim.evaluate("() => window.__heard")))
        dm = self.screen()
        self.shows(dm, "Only you see this", ".count")

    def test_a_secret_one_that_is_shown_reaches_a_slow_phone(self):
        """Showing it is two saves. Between them the phone has begun to read, and the older answer comes last."""
        self.make("The marsh wakes", (2, "The lamps go blue", None, None), kind="The whole table has one", top="9", secret=True)
        page, kim = self.mech(), self.phone()
        self.more(page, "The marsh wakes", times=3)
        self.came(lambda: list(self.disk("rules-dm", "c")["counts"].values()), [{"table": 3}])
        page.evaluate("""() => { const real = window.fetch; let n = 0; window.fetch = async (u, o) => { if (o?.method === 'PUT') await new Promise((r) => setTimeout(r, [25, 425, 150][n++ % 3])); return real(u, o); }; }""")
        kim.evaluate("""() => { const real = window.fetch; let n = 0; window.fetch = async (u, o) => { const a = await real(u, o); if (/rule-counts|campaigns/.test(String(u))) await new Promise((r) => setTimeout(r, [300, 40, 200, 0][n++ % 4])); return a; }; }""")
        for n in range(3):
            self.tap(page, f"{SIDE} button:text-is('Show it to the players')")
            self.shows(kim, "3 of 9", ".counts" if n else ".h-counts")
            if not n:
                self.look(kim)
            self.shows(page, "3 of 9", SIDE)
            page.wait_for_selector(f"{SIDE} button:text-is('Keep it to yourself')")
            self.tap(page, f"{SIDE} button:text-is('Keep it to yourself')")
            self.until(kim, "() => !document.querySelector('.counts, .h-counts')")
            page.wait_for_selector(f"{SIDE} button:text-is('Show it to the players')")

    def press_on_an_old_screen(self, words, kind, before, secret):
        """One press on plus is saved, and the page still shows the number from before it when `words` is pressed."""
        self.make("The marsh wakes", (2, "The lamps go blue", None, None), kind="The whole table has one", top="9", secret=secret)
        page = self.mech()
        n = lambda: [c["table"] for c in (self.disk(kind, "c").get("counts") or {}).values()] if (self.sandbox.data / kind / "c.json").exists() else []
        for i in range(before):
            self.more(page, "The marsh wakes")
            self.shows(page, f"{i + 1} of 9", SIDE)
        self.heard_all(page)
        page.evaluate("""(kind) => { const real = window.fetch; window.fetch = async (u, o) => {
          if ((o?.method || 'GET') === 'GET' && String(u).includes(`/${kind}`)) await new Promise((r) => setTimeout(r, 3000)); return real(u, o); }; }""", kind)
        self.more(page, "The marsh wakes")
        self.came(n, [before + 1])
        self.assertIn(f"{before} of 9", page.inner_text(SIDE), "the page has not read it again")
        self.tap(page, f"{SIDE} button:text-is({json.dumps(words)})")
        return page

    def test_showing_it_right_after_a_press_keeps_that_press(self):
        page = self.press_on_an_old_screen("Show it to the players", "rules-dm", 2, secret=True)
        page.wait_for_selector(f"{SIDE} button:text-is('Keep it to yourself')")
        self.assertEqual((list(self.counts().values()), self.disk("rules-dm", "c")["counts"]), ([{"table": 3}], {}))

    def test_hiding_it_right_after_a_press_keeps_that_press(self):
        page = self.press_on_an_old_screen("Keep it to yourself", "rule-counts", 2, secret=False)
        page.wait_for_selector(f"{SIDE} button:text-is('Show it to the players')")
        self.assertEqual((list(self.disk("rules-dm", "c")["counts"].values()), self.counts()), ([{"table": 3}], {}))

    def test_hiding_it_right_after_the_first_press_of_all(self):
        """The page has read no count yet. Players must not keep what it came to."""
        page = self.press_on_an_old_screen("Keep it to yourself", "rule-counts", 0, secret=False)
        page.wait_for_selector(f"{SIDE} button:text-is('Show it to the players')")
        self.assertEqual((list(self.disk("rules-dm", "c").get("counts", {}).values()), self.counts()), ([{"table": 1}], {}))

    def test_undo_of_made_asks_when_something_was_counted(self):
        self.make("Harbour Guild", top="20")
        page = self.mech()
        self.more(page, "Harbour Guild", "Kim Ironhand", times=2)
        self.shows(page, "2 of 20", SIDE)
        self.tap(page, f"{SIDE} .mech-history button:text-is('Undo')")
        self.shows(page, "1 hero has a count. It goes with the rule. One Undo brings it back.", f"{SIDE} .mech-history")
        self.assertEqual(len(self.own()), 1)
        self.tap(page, f"{SIDE} .mech-history button:text-is('Keep it')")
        page.wait_for_selector(f"{SIDE} .mech-history button:text-is('Undo')")
        self.tap(page, f"{SIDE} .mech-history button:text-is('Undo')")
        self.tap(page, f"{SIDE} .mech-history button:text-is('Remove it')")
        self.came(lambda: (self.own(), self.counts()), ([], {}))
        self.shows(page, 'Removed "Harbour Guild"', ".mech-history")
        self.tap(page, ".mech-history button:text-is('Undo')")
        self.came(lambda: list(self.counts().values()), [{"heroes": {"kim": 2}}])

    def test_a_half_filled_form_is_kept_until_it_is_saved_or_dropped(self):
        page = self.mech()
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", "Harbour Guild")
        page.click("[data-keep='form:add']")
        page.fill("[aria-label='Height 1: its words']", "Trusted")
        page.keyboard.press("Escape")
        page.wait_for_selector(".mech-form", state="detached")
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "flanking", "Fighting")
        page.click(".mech-top button:text-is('Make a count')")
        self.assertEqual((page.input_value("[data-keep='form:name']"), page.input_value("[aria-label='Height 1: its words']")), ("Harbour Guild", "Trusted"))
        self.tap(page, ".mech-foot button:text-is('Never mind')")
        page.click(".mech-top button:text-is('Make a count')")
        self.assertEqual((page.input_value("[data-keep='form:name']"), page.locator(".form-height").count()), ("", 0))

    def elsewhere(self, page, change):
        """The DM's other screen changes the rules of the campaign, and this one has heard of it."""
        c = self.disk("campaigns", "c")
        change(c["tableRules"])
        self.assertEqual(self.request("PUT", "/api/campaigns/c", c, token=self.dm).status, 200)

    def test_a_rule_that_is_removed_elsewhere_takes_its_form_along(self):
        self.make("Dread", (2, "Shaken", None, None), top="5")
        page = self.mech()
        page.click(f"{SIDE} button:text-is('Change it')")
        page.fill("[data-keep='form:name']", "Dread and woe")
        self.elsewhere(page, lambda rules: rules.update(own=[], set={}))
        page.wait_for_selector(".mech-form", state="detached")
        self.shows(page, "This rule was removed on another screen.", "body")
        self.assertEqual((self.own(), page.crashed), ([], []))

    def test_a_form_begun_before_the_rule_changed_says_so(self):
        self.make("Dread", (2, "Shaken", None, None), top="5")
        page = self.mech()
        page.click(f"{SIDE} button:text-is('Change it')")
        self.elsewhere(page, lambda rules: rules["own"][0].update(says="It mounts."))
        page.wait_for_function("() => document.querySelector(\"[data-keep='form:says']\").value === 'It mounts.'")
        self.assertEqual(page.locator(".mech-moved").count(), 0, "nothing was typed, so it stands as the rule is now")
        page.fill("[aria-label='It goes from 0 to']", "6")
        page.click(".mech-top button:text-is('What changed')")
        self.elsewhere(page, lambda rules: rules["own"][0].update(says="New words"))
        page.click(".mech-tabs button >> nth=0")
        page.click(".mech-row:has-text('Dread')")
        self.shows(page, "New words", SIDE)
        page.click(f"{SIDE} button:text-is('Change it')")
        self.shows(page, "This rule was changed since you began. Here is what you had typed.", ".mech-moved")
        self.assertEqual(page.input_value("[aria-label='It goes from 0 to']"), "6")
        page.fill("[data-keep='form:name']", "Dread and woe")
        self.tap(page, ".mech-moved button:text-is('Start from the rule as it is now')")
        self.assertEqual((page.input_value("[aria-label='It goes from 0 to']"), page.input_value("[data-keep='form:says']"), page.locator(".mech-moved").count()), ("5", "New words", 0))
        self.assertEqual(page.input_value("[data-keep='form:name']"), "Dread")
        self.elsewhere(page, lambda rules: rules["own"][0].update(says="Newer words"))
        page.wait_for_function("() => document.querySelector(\"[data-keep='form:says']\").value === 'Newer words'")
        self.assertEqual(page.crashed, [])

    def test_change_remove_and_undo(self):
        self.make("Harbour Guild", (3, "Trusted: they lend you a boat", None, None), top="20")
        page, kim = self.mech(), self.phone()
        self.more(page, "Harbour Guild", "Kim Ironhand", times=6)
        self.shows(kim, "6 of 20", ".h-counts")
        self.look(kim)
        page.click(f"{SIDE} button:text-is('Change it')")
        page.fill("[aria-label='It goes from 0 to']", "4")
        self.shows(page, "Kim Ironhand stands at 6. The new top is 4.", ".mech-dry")
        self.foot(page, "Save, and put Kim Ironhand on 4")
        self.shows(kim, "4 of 4", ".counts")
        page.click(f"{SIDE} button:text-is('Remove it')")
        self.shows(page, "1 hero has a count. It goes with the rule.", SIDE)
        self.tap(page, f"{SIDE} .strip button:text-is('Remove it')")
        self.until(kim, "() => !document.querySelector('.counts, .h-counts')")
        self.came(self.counts, {})
        page.wait_for_function("() => !document.querySelector('.mech.is-open')")
        self.tap(page, ".mech-history button:text-is('Undo')")
        self.shows(kim, "4 of 4", ".counts")

    def test_what_is_not_built_says_what_to_do_instead(self):
        page = self.mech()
        page.click(".mech-tabs button:text-is('All rules')")
        self.rule(page, "stress", "Minds, souls and standing")
        self.assertIn("You can make this as a count of your own.", page.inner_text(SIDE))
        self.assertNotIn("the dm", page.inner_text(SIDE))
        page.click(f"{SIDE} button:text-is('Make it as a count')")
        self.assertEqual((page.input_value("[data-keep='form:name']"), page.input_value("[data-keep='form:says']"), page.locator(".form-height").count()), ("Stress", "", 0))
        page.click(".mech-foot button:text-is('Never mind')")
        self.rule(page, "renown", "Minds, souls and standing")
        self.tap(page, f"{SIDE} button:text-is('Make one')")
        self.assertEqual(page.locator(".form-height").count(), 3)
        self.shows(page, "Give it a name first.", ".mech-dry")
        page.fill("[data-keep='form:name']", "Harbour Guild")
        self.foot(page, "Make it and turn it on")
        self.came(lambda: [(r["name"], r["like"]) for r in self.own()], [("Harbour Guild", "renown")])


    def test_it_falls_at_a_rest_and_the_player_hears_of_it(self):
        page = self.mech()
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", "Sleepless")
        page.fill("[aria-label='At a long rest, by']", "2")
        self.foot(page, "Make it and turn it on")
        self.more(page, "Sleepless", "Kim Ironhand", times=3)
        kim = self.phone()
        self.look(kim)
        self.shows(kim, "Falls by 2 at a long rest.", ".counts")
        self.came(lambda: bool(self.disk("rule-counts", "c").get("heard")), True)
        kim.evaluate("async () => { const a = await import('/core/events.js'); await a.log('rest_long', {}, { characterId: 'kim', campaignId: 'c' }); }")
        self.shows(kim, "1 of 10", ".counts")
        self.shows(kim, "Sleepless: 3 to 1.", "body")
        self.shows(page, "1 of 10", SIDE)


class ThingsAndPoints(Counts):
    def test_a_thing_that_grows(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [{"id": "dp", "name": "Dawnpin", "kind": "gear", "equipped": True, "qty": 1}]})
        page, kim = self.mech(), self.open("pack", token=self.kim)
        ac = kim.evaluate("async () => (await import('/core/store.js')).getState().derived.ac")
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", "Dawnpin wakes")
        page.click(".mech-form label:has-text(\"A thing in somebody's pack grows\")")
        page.select_option("[data-keep='form:thing']", label="Dawnpin")
        for i, (words, what, much) in enumerate((("Awake: it is warm", "Armor Class", "1"), ("Shining: it lights the room", "Saving throws", "1")), 1):
            page.click("[data-keep='form:add']")
            page.fill(f"[aria-label='Height {i}: its words']", words)
            page.select_option(f"[aria-label='Height {i}: what it does']", label=what)
            page.select_option(f"[aria-label='Height {i}: how much']", much)
        page.fill("[aria-label='Height 1: from which level']", "1")
        page.click("[data-keep='form:add']")
        page.fill("[aria-label='Height 3: its words']", "Radiant: PLANTED")
        shoot(page, "grow-form")
        self.foot(page, "Make it and turn it on")
        self.shows(page, "Asleep", SIDE)
        self.shows(page, "Dawnpin can become more. Awake: it is warm", SIDE)
        pack.thing(kim, "Dawnpin")
        self.shows(kim, "nothing has woken yet", pack.OWN)
        dm = self.screen()
        self.shows(dm, "Dawnpin can become more. Awake", ".count-row.is-thing")
        self.tap(page, "button[aria-label='Dawnpin, Kim Ironhand: one height up']")
        self.shows(kim, "Awake: it is warm", pack.OWN)
        kim.evaluate("async () => { (await import('/modes/sheet/houserules.js')).openHouseRules(); }")
        self.shows(kim, "Awake: it is warm", ".house")
        pack.shut(kim)
        self.until(kim, f"async () => (await import('/core/store.js')).getState().derived.ac === {ac + 1}")
        dm.wait_for_function("() => !document.querySelector('.count-row.is-thing')")
        self.assertNotIn(b"lights the room", self.get("/api/campaigns", token=self.kim).raw)
        shoot(kim, "grow-pack")
        pack.thing(kim, "Dawnpin", "Dawnpin equipped")
        self.until(kim, f"async () => (await import('/core/store.js')).getState().derived.ac === {ac}")

    def test_a_thing_that_has_left_the_pack_makes_no_rule(self):
        pin = {"id": "dp", "name": "Dawnpin", "kind": "gear", "equipped": True, "qty": 1}
        kim = {**hero("kim", "Kim Ironhand"), "inventory": [pin, {"id": "x", "name": "Rope", "qty": 1}]}
        self.keep("characters", kim)
        page = self.mech()
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", "Dawnpin wakes")
        page.click(".mech-form label:has-text(\"A thing in somebody's pack grows\")")
        page.select_option("[data-keep='form:thing']", label="Dawnpin")
        page.click("[data-keep='form:add']")
        page.fill("[aria-label='Height 1: its words']", "Awake: it is warm")
        # Gone from the disk, and this page has not heard of it yet.
        self.sandbox.write_record("characters", "kim", {**kim, "inventory": kim["inventory"][1:]})
        self.foot(page, "Make it and turn it on")
        self.shows(page, "That thing is not in the pack any more.", "body")
        self.assertEqual(self.own(), [])
        self.request("PUT", "/api/characters/kim", {**kim, "inventory": kim["inventory"][1:]}, token=self.dm)
        self.shows(page, "Choose the thing.", ".mech-dry")
        self.assertEqual((page.is_disabled(".mech-foot button:text-is('Make it and turn it on')"), page.input_value("[data-keep='form:thing']")), (True, ""))

    def test_points_that_a_player_spends(self):
        page, kim = self.mech(), self.phone()
        page.click(".mech-top button:text-is('Make a count')")
        page.fill("[data-keep='form:name']", "Old friends")
        page.fill("[data-keep='form:says']", "Say whom you know here.")
        page.click(".mech-form label:has-text('Points that each player spends')")
        page.fill("[aria-label='How many']", "2")
        page.click(".mech-form label:has-text('With a new level')")
        self.foot(page, "Make it and turn it on")
        hero_page(kim, "features")
        self.shows(kim, "Old friends", "main")
        kim.click("main .stone-line:has-text('Old friends') button >> nth=0")
        rid = self.own()[0]["id"]
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {f"rule:{rid}:{sum(c['level'] for c in hero('kim', 'K')['classes'])}": 1})
        self.shows(kim, "Say whom you know here.", "body")


if __name__ == "__main__":
    unittest.main()
