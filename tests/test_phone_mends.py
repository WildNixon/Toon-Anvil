"""Faults that a second reading of the player's phone found, one test for each."""
from __future__ import annotations

import json
import subprocess
import unittest

from tests._harness import ROOT
from tests.doors import hub
from tests.test_check_call import called, closed
from tests.test_fight_room import setUpModule, tearDownModule  # noqa: F401
from tests.test_items import NODE
from tests.test_phone_play import Play

GO, SCENE = "[data-keep='ready:go']", ".frame .scene"
FOCUS = "() => document.activeElement.dataset.keep || document.activeElement.tagName"


class Slots(Play):
    def wizard(self, level=5, **more):
        self.caster(classes=[{"class": "wizard", "level": level}], **more)

    def at(self, place=0, mode="now"):
        page = self.phone(mode, size=(360, 640))
        page.wait_for_selector(".act-bar")
        return page

    def pick(self, page, name):
        page.click("[data-keep='cmd:more']")
        page.click(f".f-more-name:has(strong:text-is('{name}'))")
        page.wait_for_selector(GO)
        page.wait_for_timeout(300)

    def on(self, page):
        return page.locator(".f-act .f-ways [aria-pressed='true'] strong").inner_text().strip()

    def test_a_spell_with_no_slot_left_says_so_and_the_screen_stands(self):
        self.wizard(slotState={"1": 4, "2": 3, "3": 2}, pins=["spell:magic-missile", "", ""])
        page = self.at()
        self.ready(page)
        self.assertTrue(page.locator(GO).is_disabled())
        self.assertIn("No slot left", page.inner_text(GO))
        page.click("[data-keep='ready:back']")
        page.wait_for_selector(".act-bar")
        self.assertEqual(page.crashed, [])

    def test_the_last_slot_goes_while_the_spell_stands_ready(self):
        self.wizard(slotState={"1": 4, "2": 3, "3": 1})
        page = self.at()
        self.pick(page, "Fireball")
        self.assertFalse(page.locator(GO).is_disabled())
        self.put("/api/characters/kim", {**self.disk("characters", "kim"), "slotState": {"1": 4, "2": 3, "3": 2}}, token=self.dm)
        self.shows(page, "No slot left", GO)
        self.assertEqual(page.crashed, [])

    def test_the_slot_that_was_chosen_is_the_slot_that_goes(self):
        self.wizard(slotState={"1": 3})
        page = self.at()
        self.pick(page, "Magic Missile")
        page.click(".f-ways button:has-text('Level 2')")
        self.assertIn("Level 2", self.on(page))
        self.put("/api/characters/kim", {**self.disk("characters", "kim"), "slotState": {"1": 4}}, token=self.dm)
        self.until(page, "() => ![...document.querySelectorAll('.f-ways button')].some((b) => b.innerText.includes('Level 1'))")
        self.assertIn("Level 2", self.on(page))
        page.wait_for_timeout(300)
        page.click(GO)
        self.came(lambda: self.disk("characters", "kim").get("slotState"), {"1": 4, "2": 1})

    def test_a_ritual_needs_no_slot(self):
        self.wizard(slotState={"1": 4, "2": 3, "3": 2})
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "spells": {**hero["spells"], "prepared": ["detect-magic"]}})
        page = self.at()
        self.pick(page, "Detect Magic")
        self.assertFalse(page.locator(GO).is_disabled())
        self.assertIn("As a Ritual, no slot", page.inner_text(GO))

    def test_what_was_called_off_took_no_action(self):
        self.wizard(concentration="Fly", concentrationId="fly")
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "spells": {**hero["spells"], "prepared": ["hold-person"]}})
        page = self.at()
        self.fight()
        self.in_room(page)
        self.quiet(page)
        used = "() => document.querySelector('.left-one').getAttribute('aria-pressed')"
        self.pick(page, "Hold Person")
        self.assertIn("Fly", page.inner_text(".f-say"))
        page.click(GO)
        self.press(page, "Not now", ".action-sheet")
        page.wait_for_selector(".action-sheet", state="detached")
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate(used), "false")
        self.assertNotIn("Action used", page.inner_text(".act-bar"))
        # And one that was done does.
        self.pick(page, "Dagger")
        page.click(GO)
        self.until(page, "() => document.querySelector('.left-one').getAttribute('aria-pressed') === 'true'")

    def test_what_the_spell_card_changes_stands_in_the_forecast(self):
        self.wizard()
        page = self.at()
        self.pick(page, "Fire Bolt")
        page.click("[data-keep='ready:card']")
        page.click(".action-sheet button:text-is('Disadvantage')")
        page.click(".sheet-x")
        self.shows(page, "isadvantage", ".f-say")

    def test_a_slot_that_needs_no_concentration_warns_of_none(self):
        self.wizard(9, concentration="Fly", concentrationId="fly")
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "spells": {**hero["spells"], "prepared": ["bestow-curse"]}})
        page = self.at()
        self.pick(page, "Bestow Curse")
        self.shows(page, "concentrating on Fly", ".f-say")
        page.click(".f-act .f-ways button:has-text('Level 5')")
        self.until(page, "() => !document.querySelector('.f-say').innerText.includes('concentrating on Fly')")

    def test_nine_slots_leave_the_scene_its_height(self):
        self.wizard(17)
        page = self.at()
        self.fight()
        self.in_room(page)
        self.quiet(page)
        self.pick(page, "Magic Missile")
        self.assertEqual(page.locator(".f-act .f-ways button").count(), 9)
        self.assertGreater(page.locator(SCENE).bounding_box()["height"], 100)
        page.click(".f-act .f-ways button:has-text('Level 9')")
        self.until(page, """() => { const r = document.querySelector('.f-act .f-ways').getBoundingClientRect(); const b = document.querySelector(".f-act .f-ways [aria-pressed='true']");
          const q = b.getBoundingClientRect(); return b.innerText.includes('Level 9') && q.left >= r.left - 1 && q.right <= r.right + 1; }""")
        self.fits(page, "nine slots")


class Scene(Play):
    def test_twenty_foes_can_all_be_pressed(self):
        for n in (16, 20):
            with self.subTest(n):
                page = self.phone("now", size=(360, 640))
                self.fight(fightId=f"f-{n}")
                fight = self.disk("encounters", "current")
                more = [{**fight["combatants"][-1], "id": f"x{i}", "name": f"Reed Stalker {i}", "init": 1} for i in range(n - 4)]
                self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "combatants": [*fight["combatants"], *more]}, token=self.dm).status, 200)
                self.in_room(page)
                self.quiet(page)
                self.until(page, "(n) => document.querySelectorAll('.scene-side.is-foes .room-one').length === n", n)
                out = page.evaluate("""() => { const side = document.querySelector('.scene-side.is-foes'); return [...side.querySelectorAll('.room-one')].filter((b) => {
                  b.scrollIntoView({ block: 'nearest' }); const r = b.getBoundingClientRect(); return !b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }).map((b) => b.ariaLabel); }""")
                self.assertEqual(out, [])
                self.assertEqual(page.crashed, [])
                self.over()
                self.shows(page, "The fight is ", "main")

    def test_the_number_of_two_of_a_kind_is_never_cut_off(self):
        """Two, four and twelve of them: three sizes of a figure. The number is seen whole, and the kind still begins."""
        page = self.phone("now", size=(360, 640))
        self.fight()
        fight = self.disk("encounters", "current")
        self.in_room(page)
        self.quiet(page)
        for n in (2, 4, 12):
            foes = [{**fight["combatants"][-1], "id": f"g{i}", "name": f"Goblin Warrior {i}", "init": 1} for i in range(1, n + 1)]
            party = [c for c in fight["combatants"] if c.get("side") != "enemy"]
            self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "combatants": [*party, *foes]}, token=self.dm).status, 200)
            self.until(page, "(n) => document.querySelectorAll('.scene-side.is-foes .room-one').length === n", n)
            got = page.evaluate("""() => [...document.querySelectorAll('.scene-side.is-foes .room-one')].map((b) => {
              const [name, kind, no] = ['.room-name', '.room-kind', '.room-no'].map((s) => b.querySelector(s)); const [r, k, q] = [name, kind, no].map((x) => x.getBoundingClientRect());
              return [name.textContent, b.ariaLabel.startsWith(name.textContent + ','), q.left >= r.left - 1 && q.right <= r.right + 1 && no.scrollWidth <= no.offsetWidth, k.width >= 20, r.height < 24]; })""")
            self.assertEqual(got, [[f"Goblin Warrior {i}", True, True, True, True] for i in range(1, n + 1)])
        self.assertEqual(page.crashed, [])

    def test_what_waits_covers_no_row_of_a_list(self):
        self.caster()
        self.assertEqual(self.request("POST", "/api/table/grant", {"characterId": "kim", "level": 6}, token=self.dm).status, 200)
        page = self.phone("now", size=(360, 640))
        page.wait_for_selector(".frame-asks")
        for tab, first in (("Checks", ".f-pages button"), ("Items", ".f-pad button"), ("Powers", ".f-pad button")):
            page.click(f".f-tabs .tab:has-text('{tab}')")
            page.wait_for_selector(first)
            self.assertTrue(page.locator(".frame-asks").is_visible(), tab)
            under = page.evaluate("""(q) => [...document.querySelectorAll(q)].slice(0, 4).filter((b) => { b.scrollIntoView({ block: 'nearest' }); const r = b.getBoundingClientRect();
              return !b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }).map((b) => b.innerText)""", first)
            self.assertEqual(under, [], tab)

    def test_a_check_asked_after_the_fight_is_heard(self):
        for size in ((360, 640), (1200, 900)):
            with self.subTest(size):
                page = self.phone("now", size=size)
                self.fight(fightId=f"f-{size[0]}")
                self.in_room(page)
                self.quiet(page)
                self.over()
                self.shows(page, "The fight is ", "main")
                call = f"chk-{size[0]:012d}"
                self.assertIn(self.request("POST", "/api/events", [called("kim", call)], token=self.dm).status, (200, 201))
                self.shows(page, "The DM asks for a check", ".card-up")
                self.request("POST", "/api/events", [closed("kim", call)], token=self.dm)
                page.close()


class Ways(Play):
    """Pages, sheets, Back and the keyboard."""

    def test_the_focus_goes_along(self):
        self.caster()
        page = self.phone("now", size=(360, 640))

        def enter(keep, then):
            page.focus(f"main [data-keep='{keep}']")
            page.keyboard.press("Enter")
            self.until(page, f"(k) => ({FOCUS})() === k", then)

        enter("cmd:1", "ready:go")
        enter("ready:back", "cmd:1")
        # The same where a sheet stood between: More, and the card of a spell.
        page.focus("[data-keep='cmd:more']")
        page.keyboard.press("Enter")
        page.focus(".f-more-name:has(strong:text-is('Magic Missile'))")
        page.keyboard.press("Enter")
        self.until(page, f"() => ({FOCUS})() === 'ready:go'")
        page.focus("[data-keep='ready:card']")
        page.keyboard.press("Enter")
        page.focus(".action-sheet .f-main")
        page.keyboard.press("Enter")
        self.until(page, f"() => ({FOCUS})() === 'cmd:more'")
        page.click("#modes [data-place='hero']")
        page.wait_for_selector("[data-door='checks']")
        enter("door:checks", "page:back")
        enter("page:back", "door:checks")
        enter("door:spells", "page:back")
        page.go_back()
        self.until(page, f"() => ({FOCUS})() === 'door:spells'")

    def test_back_takes_one_thing_at_a_time_after_a_command_was_left_ready(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        self.ready(page)
        page.click("#modes [data-place='hero']")
        page.click("[data-door='checks']")
        page.click("[data-keep='skill:stealth']")
        page.wait_for_selector(".action-sheet .f-check")
        page.go_back()
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual(page.locator(".f-back").count(), 1)
        page.go_back()
        page.wait_for_selector("[data-door='checks']")
        self.assertIn("#sheet", page.url)
        page.go_back()
        self.until(page, "() => location.hash === '#now'")

    def test_a_key_held_down_casts_nothing(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        page.focus("[data-keep='cmd:0']")
        page.keyboard.down("Enter")
        page.wait_for_selector(GO)
        page.wait_for_timeout(400)
        for _ in range(20):
            page.keyboard.down("Enter")             # down again without up is a repeat
            page.wait_for_timeout(33)
        page.keyboard.up("Enter")
        page.wait_for_timeout(300)
        self.assertEqual(self.disk("characters", "kim").get("slotState", {}), {})
        self.assertEqual(page.locator(GO).count(), 1)

    def test_a_slot_chosen_for_one_spell_is_not_the_next_ones(self):
        self.caster()
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "spells": {**hero["spells"], "prepared": ["magic-missile", "burning-hands"]}})
        page = self.phone("now", size=(360, 640))
        page.click("[data-keep='cmd:more']")
        page.click(".f-more-name:has(strong:text-is('Magic Missile'))")
        page.click(".f-ways button:has-text('Level 3')")
        page.click("#modes [data-place='hero']")
        page.click("[data-door='spells']")
        page.click("[data-keep='spell:burning-hands']")
        self.shows(page, "Cast at level 1", ".action-sheet .f-main")

    def test_a_page_opens_at_its_top(self):
        self.caster()
        page = self.phone("sheet", size=(360, 640))
        page.click("[data-door='features']")
        page.evaluate("() => { document.querySelector('.f-look').scrollTop = 300; }")
        self.until(page, "() => document.querySelector('.f-look').scrollTop > 100")
        page.wait_for_timeout(100)
        hub(page)
        page.click("[data-door='features']")
        page.wait_for_selector(".f-back")
        page.wait_for_timeout(100)
        self.assertEqual(page.evaluate("() => document.querySelector('.f-look').scrollTop"), 0)

    def test_a_tablet_is_turned_while_somebody_writes(self):
        page = self.phone("rp", size=(1200, 820))
        page.click("button:has-text('Made a promise')")
        page.wait_for_selector("main .beat-form input[type=text]")
        page.locator("main .beat-form input[type=text]").first.fill("The ferryman")
        page.set_viewport_size({"width": 820, "height": 1180})
        self.until(page, "() => [...document.querySelectorAll('.action-sheet input')].some((i) => i.value === 'The ferryman')")
        page.click(".sheet-x")
        page.set_viewport_size({"width": 1200, "height": 820})
        page.evaluate("() => { location.hash = 'chronicle'; }")
        page.fill("main [data-keep^='chronicle:journal']", "The bell is cracked")
        page.set_viewport_size({"width": 820, "height": 1180})
        self.shows(page, "The bell is cracked", "main .frame")
        page.set_viewport_size({"width": 1200, "height": 820})
        page.wait_for_selector("main .chron-side")
        self.assertEqual(page.input_value("main [data-keep^='chronicle:journal']"), "The bell is cracked")
        self.assertEqual(page.crashed, [])

    def test_older_words_do_not_come_back_with_a_turn(self):
        page = self.phone("rp", size=(820, 1180))
        field = ".beat-form input[type=text]"
        page.click("button:has-text('Made a promise')")
        page.locator(field).first.fill("OLD")
        page.click(".sheet-x")
        page.set_viewport_size({"width": 1200, "height": 820})
        page.wait_for_selector("main .beat-tiles")
        page.click("button:has-text('Made a promise')")
        page.wait_for_selector(f"main {field}")
        self.assertEqual(page.locator(field).first.input_value(), "OLD")
        page.locator(field).first.fill("NEW")
        page.set_viewport_size({"width": 820, "height": 1180})
        page.wait_for_selector(f".action-sheet {field}")
        self.assertEqual(page.locator(field).first.input_value(), "NEW")

    def test_a_journal_half_written_is_its_heros_own(self):
        self.assertEqual(self.request("POST", "/api/table/close", {}, token=self.dm).status, 200)
        page = self.phone("chronicle", size=(1200, 820))
        field = "main [data-keep^='chronicle:journal']"

        def to(who):
            page.evaluate("() => { location.hash = 'sheet'; }")
            page.wait_for_selector("main .hero-vitals")
            page.evaluate("async (id) => { await (await import('/app.js')).selectCharacter(id); }", who)
            page.evaluate("() => { location.hash = 'chronicle'; }")
            page.wait_for_selector(f"main [data-keep='chronicle:journal:{who}']")
            page.wait_for_timeout(200)
            return page.input_value(field)

        self.assertEqual(to("bo"), "")
        page.fill(field, "BO DRAFT")
        self.assertTrue(page.evaluate("() => !dispatchEvent(new Event('beforeunload', { cancelable: true }))"), "a reload asks first")
        self.assertEqual(to("kim"), "")
        self.assertEqual(to("bo"), "BO DRAFT")
        page.click("button:text-is('Add entry')")
        self.until(page, "() => document.querySelector(\"main [data-keep='chronicle:journal:bo']\").value === ''")
        self.assertEqual((to("kim"), to("bo")), ("", ""))
        self.assertFalse(page.evaluate("() => !dispatchEvent(new Event('beforeunload', { cancelable: true }))"))

    def test_the_words_of_a_wide_screen_are_the_whole_words(self):
        self.fight()
        page = self.phone("fight", size=(1200, 900))
        page.wait_for_selector(".left-one")
        self.assertEqual(page.locator(".left-one").all_inner_texts(), ["Action", "Bonus action", "Movement", "Reaction"])


class Sums(unittest.TestCase):
    def node(self, script):
        out = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_an_item_of_a_thousand_dice_holds_nobody_up(self):
        """A player writes the damage of their own weapon, and the DM's page works the odds out of it."""
        got = self.node("""const { spread } = await import('./app/core/fight.js');
          const t = performance.now(); const a = spread('9999d6+3'); const b = spread('9999d6', { crit: true });
          const edge = [spread('200d6'), spread('201d6')].map((x) => [x.min, x.max, Math.round(x.mean * 2) / 2]);
          console.log(JSON.stringify({ ms: performance.now() - t, a: [a.min, a.max, a.mean], b: b.max, edge }));""")
        self.assertLess(got["ms"], 3000)
        self.assertEqual(got["a"], [10002, 59997, 34999.5])
        self.assertEqual(got["b"], 119988)
        self.assertEqual(got["edge"], [[200, 1200, 700], [201, 1206, 703.5]])


if __name__ == "__main__":
    unittest.main()
