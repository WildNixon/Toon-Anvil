"""What the effect editor lets a DM say, the sheet does: any number on the d20,
every way of moving, and disadvantage as well as advantage.
"""
from __future__ import annotations

import json
import unittest

from tests import test_words as words
from tests.doors import hero_page, hub
from tests.test_link import hero
from tests.test_v36_homebrew import GUARD, Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401
import extras

LUCK = {"type": "roll_table", "name": "Luck", "die": "d1", "entries": [{"n": 1, "text": "a coin", "tone": None}]}


def guard(*effects):
    old = json.loads(json.dumps(GUARD))
    old["features"][1].update(effects=list(effects), mappingStatus="hand")
    return old


class Form(Bench):
    """Written on the bench, read on the hero's own sheet."""

    def rule(self, page, kind):
        self.unfold(page, "Old Oath").get_by_text("Add a rule").click()
        page.click(f".rule-kinds button:has(strong:text-is('{kind}'))")
        page.wait_for_selector(".rule-form .rule-live")

    def speeds(self, page):
        """The other ways they move, one tap on the figure away."""
        page.click("[data-keep='hero:who']")
        page.wait_for_selector(".action-sheet")
        said = page.locator(".action-sheet p:text-matches('^Speed')").all_inner_texts()
        page.click(".sheet-x")
        page.wait_for_selector(".action-sheet", state="detached")
        return said

    def field(self, page, name):
        return page.locator(f".rule-form [data-keep$=':{name}']")

    def test_flying_as_far_as_walking(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.rule(page, "Speed")
        how = self.field(page, "value-how")
        self.assertFalse(how.is_visible(), "nobody walks as far as they walk")
        self.field(page, "mode").select_option(label="Flying")
        how.select_option(label="as far as walking")
        self.shows(page, "fly speed equal to walking", ".rule-live")
        self.assertFalse(page.locator(".rule-form .is-idle").is_visible())
        # Back to walking, that is no answer any more.
        self.field(page, "mode").select_option(label="Walking")
        self.shows(page, "Say how many feet", ".rule-form")
        self.field(page, "mode").select_option(label="Flying")
        how.select_option(label="as far as walking")
        self.press(page, "Add this rule")
        self.rule(page, "Speed")
        self.field(page, "mode").select_option(label="Climbing")
        self.field(page, "value").fill("20")
        self.press(page, "Add this rule")
        self.press(page, "Save changes")
        self.came(lambda: [(e["mode"], e["value"]) for e in self.effects(1) if e["type"] == "speed_grant"],
                  [("fly", "equal"), ("climb", 20)])
        self.assertEqual(self.on_sheet(".h-number:has-text('Speed')", door=None).lower(), "speed feet 30")
        kim = self.page(role="player", last="kim")
        kim.goto(f"{self.base}/#sheet")
        self.assertEqual(self.speeds(kim), ["Speed fly 30 feet", "Speed climb 20 feet"])
        self.assertEqual(page.crashed, [])

    def test_two_numbers_on_the_d20(self):
        self.keep("homebrew", guard(LUCK))
        page = self.bench()
        self.edit(page)
        self.rule(page, "Something that happens on a natural 1")
        box = self.field(page, "natRange")
        box.fill("1, 30")
        self.shows(page, "Numbers from 1 to 20", ".rule-form")
        box.fill("1-2")
        self.shows(page, "On a natural 1 or 2", ".rule-live")
        self.assertFalse(page.locator(".rule-form .is-idle").is_visible())
        self.press(page, "Add this rule")
        self.press(page, "Save changes")
        self.came(lambda: [e.get("natRange") for e in self.effects(1)], [None, [1, 2]])

    def test_disadvantage_says_so(self):
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.rule(page, "Advantage or disadvantage")
        self.field(page, "mode").select_option(label="Disadvantage")
        self.field(page, "on").fill("Initiative")
        self.shows(page, "disadvantage on Initiative", ".rule-live")
        self.assertFalse(page.locator(".rule-form .is-idle").is_visible())
        self.press(page, "Add this rule")
        self.press(page, "Save changes")
        self.came(lambda: [(e.get("mode"), e.get("on")) for e in self.effects(1)], [("disadvantage", "Initiative")])
        self.assertIn("disadvantage", self.on_sheet("[data-keep='hero:Initiative']", door=None))


    def test_help_for_friends_is_written_in_plain_words(self):
        """For the test fights alone, and the form says so. It is saved as it was typed."""
        self.keep("homebrew", GUARD)
        page = self.bench()
        self.edit(page)
        self.rule(page, "Help for friends")
        form = ".rule-form"
        self.shows(page, "The sheet does nothing with it. It counts in the test fights", form)
        types = page.locator(f"{form} fieldset:has-text('Types of damage')")
        self.assertFalse(types.is_visible(), "asked only where Resistance is given")
        self.field(page, "gives").select_option(label="Resistance to damage")
        self.assertTrue(types.is_visible())
        self.field(page, "gives").select_option(label="An attack at once")
        self.field(page, "amount").fill("1d8, 10: 1d10")
        self.field(page, "when").select_option(label="In place of one of the hero's attacks")
        self.field(page, "to").fill("some")
        self.shows(page, 'A number, "all", or a sum such as pb', form)
        self.field(page, "to").fill("2")
        self.shows(page, "Help for up to 2 friends: An attack at once (1d8, 1d10 from level 10). In place of one of the hero's attacks", ".rule-live")
        page.set_viewport_size({"width": 360, "height": 800})
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 360)
        self.press(page, "Add this rule")
        self.press(page, "Save changes")
        self.came(lambda: [(e["gives"], e["amount"], e["to"], e["when"]) for e in self.effects(1) if e["type"] == "friend_help"],
                  [("strike", [[1, "1d8"], [10, "1d10"]], 2, "forgo")])
        self.assertEqual(page.crashed, [])


class Sheet(Bench):
    def test_each_list_has_its_own_name(self):
        self.keep("homebrew", guard({"type": "advantage_rule", "mode": "disadvantage", "on": "Persuasion checks"},
                                    {"type": "advantage_rule", "mode": "advantage", "on": "Stealth checks"}))
        page = self.page(role="player", last="kim")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("main [data-rendered='sheet'] .hero-vitals")
        hero_page(page, "features")
        self.shows(page, "You roll with disadvantage on")
        lists = page.evaluate("""() => [...document.querySelectorAll('main h3')].filter((h) => /^You roll with/.test(h.textContent))
          .map((h) => [h.textContent, h.nextElementSibling.textContent])""")
        self.assertEqual([(a, b.split(" Old")[0]) for a, b in lists],
                         [("You roll with advantage on", "Stealth checks"), ("You roll with disadvantage on", "Persuasion checks")])

    def test_a_dragonborn_opens_the_wings_and_a_walker_is_told_nothing(self):
        self.keep("homebrew", GUARD)
        kim = hero("kim", "Kim Ironhand")
        kim["species"] = "dragonborn"
        kim["classes"][0]["level"] = 5
        self.keep("characters", kim)
        for size in ({"width": 390, "height": 844}, {"width": 1300, "height": 900}):
            with self.subTest(size["width"]):
                self.keep("characters", kim)
                page = self.page(role="player", last="kim")
                page.set_viewport_size(size)
                page.goto(f"{self.base}/#sheet")
                page.wait_for_selector("main .hero-vitals")
                if size["width"] == 390:
                    self.assertEqual(page.locator("main .h-number:has-text('Speed') small").all_inner_texts(), ["feet"])
                    self.assertEqual(Form.speeds(self, page), [])
                    hero_page(page, "features")
                    page.locator("main :is(button, label):text-is('On')").first.click()
                    self.came(lambda: bool(self.disk("characters", "kim").get("toggles")), True)
                    hub(page)
                    self.assertEqual(Form.speeds(self, page), ["Speed fly 30 feet"])
                else:
                    self.assertEqual(page.locator("main .is-speed .sub").all_inner_texts(), ["feet"])
                    page.locator("main :is(button, label):text-is('On')").first.click()
                    page.wait_for_function("() => /fly 30/.test(document.querySelector('main .is-speed').textContent)")
                self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), size["width"])


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "reportlab is not installed")
class Pdf(words.link.LiveServer):
    def test_the_pdf_says_them_under_the_speed(self):
        import make_pdf                                          # noqa: PLC0415
        rows = []
        real = make_pdf.stat_row
        make_pdf.stat_row = lambda cells, st: rows.extend(c for c in cells if c[0] == "Speed") or real(cells, st)
        try:
            for other in (["fly 60", "climb <30"], [], None):
                res = self.post("/api/pdf", {"sheet": {"name": "Kim", "level": 3, "speed": 30, "otherSpeeds": other}})
                self.assertEqual(res.status, 200, res.raw[:200])
        finally:
            make_pdf.stat_row = real
        self.assertEqual([r[2] for r in rows], ["feet<br/>fly 60<br/>climb &lt;30", "feet", "feet"])


del Bench       # its own tests run in its own file

if __name__ == "__main__":
    unittest.main()
