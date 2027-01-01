"""A second class: asked for, looked at, and only then taken. In a browser, and what the table holds to."""
from __future__ import annotations

import json
import os

import tests.test_words as words
from tests.test_link import hero
from tests.test_table import KIM, WithTable, table
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SCORES = {"str": 8, "dex": 14, "con": 14, "int": 16, "wis": 12, "cha": 10}
ONE = {"v": 1, "seen": 7, "set": {"second-class": {"on": False}}, "own": []}


class Taking(Screens):
    def wizard(self, level=4, token=None, scores=None, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "abilities": scores or SCORES,
                                 "classes": [{"class": "wizard", "subclass": None, "level": level}], **more})

    def classes(self):
        return [(c["class"], c["level"]) for c in self.disk("characters", "kim")["classes"]]

    def ask(self, page):
        page.click("button:text-is('+ Multiclass')")
        page.wait_for_selector(".second-class [data-second]")

    def shoot(self, page, name):
        if os.environ.get("SUB_SHOTS"):
            page.wait_for_timeout(300)
            page.screenshot(path=f"{os.environ['SUB_SHOTS']}/{name}.png")

    def test_a_granted_level_is_spent_on_the_class_that_was_picked(self):
        self.host()
        self.wizard()
        token = self.seat("Ann", claim="kim")
        self.post("/api/table/forge", {"open": False}, token=self.dm)
        self.post("/api/table/grant", {"characterId": "kim", "level": 5}, token=self.dm)
        page = self.open("build", token=token)
        self.ask(page)
        self.shoot(page, "second-list")
        page.click("[data-second='rogue']")
        page.wait_for_selector("button:text-is('Take Rogue 1')")
        self.shoot(page, "second-look")
        self.shows(page, "Sneak Attack", ".second-class")
        self.shows(page, "This takes a level your DM granted", ".second-class")
        self.assertEqual(self.classes(), [("wizard", 4)], "looking takes nothing")
        page.click(".second-class button:text-is('Another class')")
        page.wait_for_selector("[data-second='rogue']")
        page.keyboard.press("Escape")
        page.wait_for_selector(".second-class", state="detached")
        self.assertEqual(self.classes(), [("wizard", 4)])
        self.assertIn("kim", table.read()["grants"])
        self.ask(page)
        page.click("[data-second='rogue']")
        page.click("button:text-is('Take Rogue 1')")
        self.came(self.classes, [("wizard", 4), ("rogue", 1)])
        self.came(lambda: "kim" in table.read()["grants"], False)
        self.came(lambda: [e["payload"].get("class") for e in self.story("level_up")], ["rogue"])
        self.assertEqual(page.crashed, [])

    def test_a_class_that_is_closed_says_why(self):
        self.wizard()
        page = self.open("build")
        self.ask(page)
        card = lambda c: page.locator(f"[data-second='{c}']")
        self.assertEqual(card("wizard").count(), 0)
        for closed, why in (("cleric", "Needs Wisdom 13. You have 12."), ("paladin", "Needs Strength and Charisma 13. You have 8 and 10."), ("ranger", "Needs Wisdom 13. You have 12.")):
            self.assertTrue(card(closed).is_disabled(), closed)
            self.assertIn(why, card(closed).inner_text())
        self.assertTrue(card("fighter").is_enabled(), "Dexterity will do")
        self.assertTrue(card("rogue").is_enabled())

    def test_the_class_they_have_asks_for_it_too(self):
        self.wizard(scores={**SCORES, "int": 11})
        page = self.open("build")
        self.ask(page)
        self.assertEqual(page.locator("[data-second]:enabled").count(), 0)
        self.shows(page, "Your Wizard needs Intelligence 13. You have 11.", ".second-class")

    def test_the_dm_lifts_the_limits(self):
        self.keep("campaigns", {**CAMPAIGN, "looseBuild": True})
        self.wizard(scores={**SCORES, "int": 11})
        page = self.open("build")
        page.wait_for_function("async () => (await (await fetch('/api/campaigns/c')).json()).looseBuild")
        page.wait_for_timeout(400)
        self.ask(page)
        self.assertEqual(page.locator("[data-second]:disabled").count(), 0)

    def test_the_other_class_cannot_be_turned_into_a_closed_one(self):
        self.wizard()
        kim = self.disk("characters", "kim")
        self.keep("characters", {**kim, "classes": [*kim["classes"], {"class": "rogue", "subclass": None, "level": 1}]})
        page = self.open("build")
        second = page.locator(".class-row select[aria-label='Class']").nth(1)
        offered = second.locator("option").evaluate_all("all => all.map((o) => o.value)")
        self.assertIn("fighter", offered)
        self.assertNotIn("cleric", offered)
        self.assertEqual(second.input_value(), "rogue")

    def test_a_table_with_one_class_each(self):
        self.keep("campaigns", {**CAMPAIGN, "tableRules": ONE})
        self.wizard()
        page = self.open("build")
        self.shows(page, "Heroes at this table have one class each.")
        self.assertEqual(page.locator("button:text-is('+ Multiclass')").count(), 0)


class Held(WithTable):
    """The table itself, whatever a phone sends."""

    def ask(self, now, was, rules, exists=True):
        self.open(forge=True)
        folder = table.ROOT / "data" / "campaigns"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "c.json").write_text(json.dumps({"id": "c", "name": "C", "active": True, "tableRules": rules}), encoding="utf-8")
        row = lambda ids: [{"class": c, "subclass": None, "level": 1} for c in ids]
        old = {"id": "kim-1", "ownerId": KIM["id"], "classes": row(was)}
        return table.may_write(KIM, "characters", "kim-1", old if exists else None, exists, {**old, "classes": row(now)})

    def test_off_is_off(self):
        ok, why = self.ask(["wizard", "rogue"], ["wizard"], ONE)
        self.assertFalse(ok)
        self.assertIn("one class each", why)
        self.assertFalse(self.ask(["wizard", "rogue"], [], ONE, exists=False)[0], "a new hero")
        self.assertFalse(self.ask(["wizard", "rogue", "bard"], ["wizard", "rogue"], ONE)[0], "a third")
        self.assertTrue(self.ask(["wizard", "rogue"], ["wizard", "rogue"], ONE)[0], "who has two keeps both")
        self.assertEqual(self.ask(["bard"], ["wizard"], ONE), (True, ""), "another first class")

    def test_on_is_on(self):
        for rules in (None, {"set": {}}, {"set": {"second-class": {"on": True}}}, {"set": "x"}, {"set": {"second-class": 3}}):
            self.assertTrue(self.ask(["wizard", "rogue"], ["wizard"], rules)[0], rules)
        self.assertFalse(self.ask(["wizard", "rogue"], ["wizard"], {"set": {"second-class": {"on": True, "not": ["kim-1"]}}})[0])
