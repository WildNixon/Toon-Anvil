"""The screens a player holds in a fight and between fights: one frame, 360 by 640, and nothing moves in it."""
from __future__ import annotations

import unittest

from tests.test_cards import CALL
from tests.test_fight_room import Room, setUpModule, tearDownModule  # noqa: F401

SMALL = {"width": 360, "height": 640}
# What a thumb meets, and what an eye reads. `within` is a part of the page.
SIZES = """(within) => { const seen = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const words = (e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  const all = [...document.querySelectorAll(within)].flatMap((x) => [...x.querySelectorAll('*')]).filter(seen);
  return { low: all.filter((e) => e.matches('button, input:not([type=checkbox]), select, a[href], summary')).map((e) => [e.innerText || e.ariaLabel || e.tagName, e.getBoundingClientRect()])
      .filter(([, r]) => Math.min(r.width, r.height) < 43.5).map(([t, r]) => `${t.slice(0, 24)} ${Math.round(r.width)}x${Math.round(r.height)}`),
    fonts: [...new Set(all.filter((e) => words(e) && !e.closest('.vh')).map((e) => getComputedStyle(e).fontSize))].sort(),
    page: [document.documentElement.scrollWidth, document.documentElement.scrollHeight] }; }"""
LETTERS = {"13px", "15px", "18px", "22px", "27px", "34px"}


class Play(Room):
    def caster(self, **more):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "classes": [{"class": "wizard", "level": 5}],
                                 "spells": {"known": ["fire-bolt"], "prepared": ["magic-missile", "shield", "fireball", "misty-step"], "slotsUsed": {}},
                                 "inventory": [{"id": "pouch", "name": "Component Pouch", "qty": 1}, {"id": "i1", "name": "Potion of Healing", "qty": 2}, {"id": "i2", "name": "Dagger", "kind": "weapon", "qty": 1, "equipped": True}], **more})

    def fits(self, page, what):
        got = page.evaluate(SIZES, "main .frame, .action-sheet")
        self.assertEqual(got["page"], [360, 640], what)
        self.assertEqual(got["low"], [], what)
        self.assertLessEqual(set(got["fonts"]), LETTERS, what)

    def quiet(self, page):
        self.until(page, "() => !document.querySelector('.moment-fight')")

    def rows(self, page):
        return page.evaluate("() => Object.fromEntries(['f-top', 'scene', 'f-tabs', 'act-bar', 'f-foot'].map((c) => { const r = document.querySelector(`.frame .${c}`).getBoundingClientRect(); return [c, [Math.round(r.top), Math.round(r.bottom)]]; }))")

    def ready(self, page, place=0):
        page.click(f"[data-keep='cmd:{place}']")
        page.wait_for_selector("[data-keep='ready:go']")
        page.wait_for_timeout(300)             # longer than a thumb that bounces


class Frame(Play):
    def test_nothing_moves_when_a_fight_begins_and_all_of_it_fits(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        page.wait_for_selector(".act-bar")
        self.fits(page, "now")
        before = self.rows(page)
        self.fight()
        self.in_room(page)
        self.quiet(page)
        self.assertEqual(self.rows(page), before)
        self.fits(page, "the fight")
        for tab in ("Powers", "Items", "Checks", "Act"):
            page.click(f".f-tabs .tab:has-text('{tab}')")
            self.fits(page, tab)
        for what in ("[data-keep='cmd:0']", "[data-keep='cmd:1']", "[data-keep='cmd:2']", "[data-keep='cmd:more']", ".end-turn"):
            self.assertGreaterEqual(page.locator(what).bounding_box()["height"], 48, what)
        self.assertEqual(page.crashed, [])

    def test_ready_shows_and_back_spends_nothing(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        self.ready(page)
        self.shows(page, "fire", ".f-say")
        self.fits(page, "ready")
        for back in (lambda: page.click("[data-keep='ready:back']"), page.go_back):
            back()
            page.wait_for_selector(".act-bar")
            self.assertIn("#now", page.url)
            self.assertEqual(page.locator("[data-keep='ready:go']").count(), 0)
            self.ready(page)
        self.assertEqual(self.disk("characters", "kim").get("slotState", {}), {})
        self.assertEqual(page.locator("#rollcards .rollcard").count(), 0)
        page.click("[data-keep='ready:go']")
        self.shows(page, "Fireball", "#rollcards")
        self.came(lambda: self.disk("characters", "kim").get("slotState"), {"3": 1})

    def test_a_thumb_that_bounces_rolls_nothing(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        page.evaluate("() => { document.querySelector(\"[data-keep='cmd:0']\").click(); document.querySelector(\"[data-keep='ready:go']\").click(); }")
        page.wait_for_timeout(300)
        self.assertEqual(page.locator("[data-keep='ready:go']").count(), 1)
        self.assertEqual(self.disk("characters", "kim").get("slotState", {}), {})

    def test_what_is_chosen_for_one_roll_ends_with_back(self):
        page = self.phone("now", size=(360, 640))
        self.ready(page)
        page.click("[data-keep='ready:change']")
        page.click(".action-sheet button:text-is('Advantage')")
        page.go_back()
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual(page.locator("[data-keep='ready:go']").count(), 1, "Back takes off one thing at a time")
        page.click("[data-keep='ready:back']")
        self.assertIsNone(page.evaluate("async () => (await import('/modes/sheet/rollmode.js')).armed()"))

    def test_a_pin_is_kept_with_the_hero_and_keeps_its_place(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        page.click("[data-keep='cmd:more']")
        self.fits(page, "More")
        page.click("[data-keep='pin:atk:Dagger']")
        page.click("[data-keep='slot:2']")
        self.came(lambda: self.disk("characters", "kim").get("pins"), ["", "", "atk:Dagger"])
        self.shows(page, "Unpin", "[data-keep='slot:2']")
        page.click(".sheet-x")
        self.shows(page, "Dagger", "[data-keep='cmd:2']")
        # The dagger is put away by somebody else: the place stays, and says so.
        now = self.disk("characters", "kim")
        self.keep("characters", {**now, "inventory": []})
        page.reload()
        self.shows(page, "Not ready now", "[data-keep='cmd:2']")
        self.assertIn("Dagger", page.locator("[data-keep='cmd:2']").inner_text())

    def test_what_the_table_wants_lies_on_the_scene_and_never_on_a_command(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        self.fight(turn=2, call=CALL)
        self.in_room(page)
        self.quiet(page)
        page.wait_for_selector(".frame-asks .save-ask")
        self.fits(page, "a save")
        self.assertEqual(page.locator(".card-up").count(), 0)
        ask, act = page.locator(".frame-asks").bounding_box(), page.locator(".act-bar").bounding_box()
        self.assertLessEqual(ask["y"] + ask["height"], act["y"])
        for tab in ("Powers", "Items", "Checks"):
            page.click(f".f-tabs .tab:has-text('{tab}')")
            self.assertTrue(page.locator(".save-ask").first.is_visible(), tab)

    def test_everybody_in_a_big_fight_can_be_pressed(self):
        page = self.phone("now", size=(360, 640))
        self.fight()
        fight = self.disk("encounters", "current")
        more = [{**fight["combatants"][-1], "id": f"x{i}", "name": f"Reed Stalker {i}", "init": 1} for i in range(4)]
        self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "combatants": [*fight["combatants"], *more]}, token=self.dm).status, 200)
        self.in_room(page)
        self.quiet(page)
        self.until(page, "() => document.querySelectorAll('.scene .room-one').length === 10")
        page.click(".room-one:has-text('Reed Stalker 3')")
        self.shows(page, "Reed Stalker 3", ".room-closer")
        self.fits(page, "ten of them")

    def test_less_motion_is_no_motion(self):
        page = self.phone("now", size=(360, 640))
        page.emulate_media(reduced_motion="reduce")
        self.fight()
        self.in_room(page)
        self.quiet(page)
        hero = self.disk("characters", "kim")
        self.put("/api/characters/kim?changed=hp", {**hero, "hp": {**hero["hp"], "current": 9}}, token=self.dm)
        self.shows(page, "takes", ".f-say")
        page.wait_for_selector(".room-pop")
        still = page.evaluate("() => [...document.querySelectorAll('.frame, .frame *')].filter((e) => getComputedStyle(e).animationName !== 'none').map((e) => e.className)")
        self.assertEqual(still, [])


class Hero(Play):
    def test_the_hub_fits_and_every_door_leads_somewhere_and_back(self):
        self.caster()
        page = self.phone("sheet", size=(360, 640))
        page.wait_for_selector(".hero-vitals")
        self.fits(page, "the hub")
        for door, words in (("checks", "Acrobatics"), ("attacks", "Dagger"), ("spells", "Fireball"), ("features", "What you can spend"), ("defences", "Hit dice")):
            for back in (page.go_back, lambda: page.click(".f-back")):
                page.click(f"[data-door='{door}']")
                self.shows(page, words, ".frame")
                self.fits(page, door)
                back()
                page.wait_for_selector("[data-door='rest']")
                self.assertIn("#sheet", page.url)
        page.click("[data-door='rest']")
        self.shows(page, "Short rest", ".action-sheet")
        self.fits(page, "rest")
        self.assertEqual(page.crashed, [])

    def test_an_attack_and_a_spell_are_ready_first_and_then_rolled(self):
        self.caster()
        page = self.phone("sheet", size=(360, 640))
        page.click("[data-door='attacks']")
        page.click("button[aria-label='Roll Dagger']")
        page.click(".action-sheet button:text-is('Disadvantage')")
        self.fits(page, "an attack")
        self.assertEqual(page.locator("#rollcards .rollcard").count(), 0)
        page.click(".action-sheet .f-main")
        self.shows(page, "Dagger", "#rollcards")
        self.shows(page, "isadvantage", "#rollcards")
        page.go_back()
        page.click("[data-door='spells']")
        page.click("[data-keep='spell:magic-missile']")
        self.shows(page, "force", ".action-sheet")
        self.fits(page, "a spell")
        page.click(".action-sheet .f-main")
        self.came(lambda: self.disk("characters", "kim").get("slotState"), {"1": 1})

    def test_a_check_against_what_the_dm_said(self):
        page = self.phone("sheet", size=(360, 640))
        page.click("[data-door='checks']")
        page.click("[data-keep='skill:stealth']")
        page.fill("[data-keep='check:dc']", "12")
        self.shows(page, "against DC 12", ".action-sheet")
        self.fits(page, "a check")
        page.click(".action-sheet .f-main")
        self.shows(page, "Stealth", "#rollcards")


class UnderTheThumb(Play):
    def press(self, page, what, meanwhile):
        """A finger goes down on it, something happens, and the finger is lifted."""
        at = page.locator(what).bounding_box()
        page.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        page.mouse.down()
        page.evaluate("(q) => { document.querySelector(q).mine = true; }", what)
        meanwhile()
        self.until(page, "(q) => !document.querySelector(q)?.mine", what)
        page.mouse.up()

    def test_a_press_outlives_the_drawing_of_the_screen(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        self.fight()
        self.in_room(page)
        self.quiet(page)
        pressed = "() => { window.made = 0; document.addEventListener('click', (e) => { if (e.target.closest('[data-keep]')) window.made += 1; }, true); }"
        page.evaluate(pressed)

        def wound():
            fight = self.disk("encounters", "current")
            rows = [{**c, "hp": c["hp"] - 1} if c.get("kind") == "monster" else c for c in fight["combatants"]]
            self.assertEqual(self.request("PUT", "/api/encounters/current", {**fight, "combatants": rows}, token=self.dm).status, 200)

        self.press(page, "[data-keep='cmd:0']", wound)
        page.wait_for_selector("[data-keep='ready:go']")
        page.wait_for_timeout(200)
        self.assertEqual(page.evaluate("window.made"), 1, "one press, once")

    def test_a_finger_that_slides_off_presses_nothing(self):
        self.caster()
        page = self.phone("now", size=(360, 640))
        self.press(page, "[data-keep='cmd:0']", lambda: (page.evaluate("() => { const b = document.querySelector(\"[data-keep='cmd:0']\"); b.replaceWith(b.cloneNode(true)); }"), page.mouse.move(180, 200)))
        page.wait_for_timeout(200)
        self.assertEqual(page.locator("[data-keep='ready:go']").count(), 0)

    def test_the_hit_point_box_shuts_for_the_save_a_hit_asks_for(self):
        self.caster(concentration="Fly")
        page = self.phone("sheet", size=(360, 640))
        page.wait_for_selector(".hero-vitals")
        page.click(".rb-hp")
        page.fill("#hp-amount", "2")
        page.click(".rb-adjust button:text-is('Damage')")
        self.until(page, "() => document.querySelector('#rb-hp').hidden")
        # The box shuts first and the look is drawn after it.
        self.until(page, "() => (document.querySelector('main .f-look')?.innerText || '').includes('save to keep Fly')")
        self.assertIn("save to keep Fly", page.inner_text("main .f-look"))
        # With nothing to ask, it stays for the next hit.
        page.click(".rb-hp")
        page.fill("#hp-amount", "2")
        page.click(".rb-adjust button:text-is('Heal')")
        page.wait_for_timeout(400)
        self.assertTrue(page.is_visible(".rb-adjust"))

    def test_a_card_leaves_the_doors_free(self):
        self.caster()
        page = self.phone("sheet", size=(360, 640))
        page.wait_for_selector(".f-doors")
        page.evaluate("async () => (await import('/ui/cards.js')).offer({ id: 'x', kind: 'item', title: 'New in your pack: a lamp', yes: { label: 'Look', run() {} } })")
        card = page.locator(".card-up").bounding_box()
        self.assertLessEqual(card["y"] + card["height"], page.locator(".f-doors").bounding_box()["y"] + 1)
        page.click("[data-door='checks']")
        page.wait_for_selector(".is-hero-checks")


if __name__ == "__main__":
    unittest.main()
