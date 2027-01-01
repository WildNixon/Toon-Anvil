"""What a crew of testers found in the fight and at the door, before 3.7's fight
was released: a press that counted twice, a Back that took too much, a hero
nobody could open, a picture out of the DM's computer.

Run: python3 -m unittest tests.test_v37_crew
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import tests.test_link as link
import tests.test_v37_fight as fight
import tests.test_words as words
from tests._harness import LiveServer
from tests.test_link import hero

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
Table, Screens = fight.Table, words.Screens
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import shape  # noqa: E402

APPLY = ".call-open button:text-matches('^Appl')"
# Every die falls low, so that nobody who rolls here makes the save.
LOW = "() => { crypto.getRandomValues = (a) => a.fill(0); }"


class Fight(Table):
    def setUp(self):
        super().setUp()
        self.dm_page = self.desk()

    def hp(self, who):
        return self.disk("characters", who)["hp"]["current"]

    def on(self, who):
        return self.disk("characters", who).get("conditions") or []

    def ask(self, damage="10", failed=("Kim Ironhand", "Ann Ashdown")):
        dm = self.dm_page
        self.press(dm, "Call for a save")
        self.press(dm, "Everyone", ".call-form")
        dm.fill("[data-keep^='call:dc']", "15")
        dm.fill("[data-keep^='call:damage']", damage)
        dm.click(".call-form button:text-matches('^Ask')")
        for who in failed:
            dm.click(f".call-open li:has-text('{who}') button:text-is('Failed')")

    def effect(self, who, name, ends):
        row = self.more(self.dm_page, who)
        row.locator("[data-keep^='effect-name']").fill(name)
        row.locator("[data-keep^='effect-ends']").select_option(label=ends)
        row.locator("button:text-is('Add effect')").click()
        self.came(lambda: any(t["name"] == name for t in self.shared().get("timers", [])), True)


class OnePressOneBlow(Fight):
    def test_apply_pressed_twice_is_one_blow(self):
        dm = self.dm_page
        dm.evaluate(LOW)
        self.fight(dm, ("Ogre", 1))
        ogre = self.shared()["combatants"][2]["hp"]
        self.ask()
        # Slow enough for the second press to fall while the first is saved.
        dm.route("**/api/land", lambda r: (dm.wait_for_timeout(200), r.continue_()))
        dm.dblclick(APPLY)
        self.came(lambda: (self.hp("kim") < 28, self.hp("ann") < 28), (True, True))
        self.came(lambda: self.shared().get("call"), None)
        dm.wait_for_timeout(600)
        self.assertEqual((self.hp("kim"), self.hp("ann")), (18, 18))
        self.assertEqual(self.shared()["combatants"][2]["hp"], ogre - 10)
        self.assertEqual(dm.crashed, [])

    def test_a_sheet_that_was_not_saved_is_the_only_one_still_asked(self):
        dm = self.dm_page
        dm.evaluate(LOW)
        self.fight(dm, ("Ogre", 1))
        ogre = self.shared()["combatants"][2]["hp"]
        self.ask()
        # Her file cannot be read: the act is asked again without her.
        ann = self.sandbox.data / "characters" / "ann.json"
        whole = ann.read_text(encoding="utf-8")
        ann.write_text(whole[:40], encoding="utf-8")
        dm.click(APPLY)
        self.shows(dm, "Apply to 1", ".call-open")
        self.told(dm, "Ann Ashdown: the sheet could not be saved")
        ann.write_text(whole, encoding="utf-8")
        self.assertEqual((self.hp("kim"), self.hp("ann")), (18, 28))
        dm.click(APPLY)
        self.came(lambda: self.hp("ann"), 18)
        self.came(lambda: self.shared().get("call"), None)
        self.assertEqual((self.hp("kim"), self.shared()["combatants"][2]["hp"]), (18, ogre - 10))

    def test_the_next_saves_form_keeps_what_was_typed(self):
        # With no server: one sheet is saved after the other there.
        dm = self.dm_page = self.alone(self.disk("characters", "kim"), self.disk("characters", "ann"))
        hp = lambda who: dm.evaluate("(id) => window.hpOf(id)", who)
        dm.evaluate(LOW)
        self.press(dm, "Everyone")
        self.press(dm, "Roll initiative & start")
        self.ask()
        dm.evaluate("() => { window.slow = true; }")
        dm.click(APPLY)
        self.until(dm, "() => window.out")
        self.press(dm, "Call for a save")                     # while Ann's sheet is on its way
        dm.fill("[data-keep^='call:dc']", "17")
        dm.fill("[data-keep^='call:damage']", "33")
        dm.select_option("[data-keep^='call:type']", "fire")
        dm.evaluate("() => { window.slow = false; }")
        self.shows(dm, "Apply to 1", ".call-open")            # the last save is back
        self.assertEqual((hp("kim"), hp("ann")), (18, 28))
        dm.click(APPLY)
        self.came(lambda: hp("ann"), 18)
        dm.wait_for_selector(".call-form")
        self.assertEqual([dm.input_value(f"[data-keep^='call:{k}:']") for k in ("dc", "damage", "type")], ["17", "33", "fire"])

    def test_a_concentrating_hero_who_falls_does_not_leave_the_save_open(self):
        # What Kim holds lies on the ogre, in the fight: when she falls it is the
        # server that ends it there, and the desk reads the fight anew.
        self.keep("characters", {**self.disk("characters", "kim"), "concentration": "Bane", "concentrationId": "b-1",
                                 "hp": {"max": 28, "current": 5, "temp": 0}})
        dm = self.dm_page = self.desk()
        self.fight(dm, ("Ogre", 1))
        ogre = self.shared()["combatants"][2]
        given = self.post("/api/give", {"act": "act-00000001", "do": "give", "key": "bane", "by": "kim",
                                        "to": [{"row": ogre["id"]}], "time": {"rounds": 10}}, token=self.dm)
        self.assertEqual(given.status, 200)
        self.shows(dm, "Bane", ".combatant:last-child")
        dm.evaluate(LOW)
        self.ask()
        dm.click(APPLY)
        self.came(lambda: self.hp("kim"), 0)
        self.came(lambda: self.hp("ann"), 18)
        self.came(lambda: self.shared().get("call"), None)
        dm.wait_for_timeout(500)
        self.assertEqual(dm.locator(APPLY).count(), 0)
        self.assertEqual(self.shared()["combatants"][2]["hp"], ogre["hp"] - 10)

    def test_an_attack_applied_twice_is_one_blow(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        # A natural 10 hits armour class 11, and the damage is what it is.
        dm.evaluate("() => { crypto.getRandomValues = (a) => a.fill(2 ** 31); }")
        row = self.line(dm, "Ogre")
        row.locator("button:text-is('Choose a target')").click()
        dm.click(".action-sheet button:has-text('Kim Ironhand, AC 11')")
        row.locator(".acts-list button.ghost").first.click()
        row.locator(".swing button:text-is('Roll the damage')").click()
        dm.route("**/api/characters/*", lambda r: (dm.wait_for_timeout(200), r.continue_()))
        row.locator(".swing button:text-matches('^Apply')").dblclick()
        self.sees(row, "landed on Kim Ironhand")
        dm.wait_for_timeout(500)
        blows = [e["payload"]["amount"] for e in self.story("damage_taken")]
        self.assertEqual(len(blows), 1)
        self.assertEqual(self.hp("kim"), 28 - blows[0])


class NewsUnderTheFinger(Fight):
    """Down on the button, news from the table that draws the fight again, and up."""

    def under(self, button, news):
        dm = self.dm_page
        dm.locator(button).scroll_into_view_if_needed()
        dm.wait_for_timeout(700)                      # what draws by itself is over
        at = link.place(dm, button)
        dm.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        dm.locator(button).evaluate("(n) => { window.old = n; }")
        dm.mouse.down()
        news()
        self.until(dm, "() => !window.old.isConnected")
        dm.mouse.up()

    def hurt(self, who, by=1):
        """As a phone does it: one field of the sheet."""
        kept = self.disk("characters", who)
        left = {**kept, "hp": {**kept["hp"], "current": kept["hp"]["current"] - by}}
        self.assertEqual(self.put(f"/api/characters/{who}?changed=hp", left, token=self.dm).status, 200)

    def test_apply_counts_once_when_a_hero_is_hurt_meanwhile(self):
        dm = self.dm_page
        dm.evaluate(LOW)
        self.fight(dm, ("Ogre", 1))
        self.ask()
        self.under(APPLY, lambda: self.hurt("ann"))
        self.came(lambda: (self.hp("kim"), self.hp("ann")), (18, 17))
        dm.wait_for_timeout(600)
        self.assertEqual((self.hp("kim"), self.hp("ann")), (18, 17), "once")
        self.assertEqual(dm.crashed, [])

    def test_the_turn_and_a_blow_count_too(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        up = lambda: self.shared()["turn"]
        was = up()
        self.under(".fight-head button:text-is('Next turn')", lambda: self.hurt("ann"))
        self.came(up, was + 1)
        dm.fill("[aria-label='Amount for Ogre']", "7")
        dm.select_option("[aria-label='Damage type for Ogre']", "fire")
        ogre = lambda: self.shared()["combatants"][2]["hp"]
        full = ogre()
        self.under("[data-keep^='hit:']:near([aria-label='Amount for Ogre'], 200) >> nth=0", lambda: self.hurt("ann"))
        self.came(ogre, full - 7)
        dm.wait_for_timeout(600)
        self.assertEqual((up(), ogre()), (was + 1, full - 7), "once")
        self.assertEqual(dm.crashed, [])

    def test_what_became_another_thing_is_not_pressed(self):
        """The turn moved on, or another answer came: the press was not about that."""
        dm = self.dm_page
        dm.evaluate(LOW)
        self.fight(dm, ("Ogre", 1))
        redraw = "() => document.querySelector(%r).click()"
        was = self.shared()["turn"]
        self.under(".fight-head button:text-is('Next turn')", lambda: dm.evaluate(redraw % "[data-keep='fight:next']"))
        self.came(lambda: self.shared()["turn"], was + 1)
        dm.wait_for_timeout(600)
        self.assertEqual(self.shared()["turn"], was + 1, "the one step, and not two")
        self.ask()
        self.under(APPLY, lambda: dm.evaluate(redraw % "[aria-label='Turn it over for Kim Ironhand']"))
        dm.wait_for_timeout(600)
        self.assertEqual((self.hp("kim"), self.hp("ann")), (28, 28))
        dm.click(APPLY)
        self.came(lambda: (self.hp("kim"), self.hp("ann")), (23, 18))

    def test_a_hit_for_one_of_two_of_the_same_name_is_not_given_to_the_other(self):
        dm = self.dm_page
        for _ in range(2):
            for what, value in (("name", "Bandit"), ("ac", "5"), ("hp", "15")):
                dm.fill(f"[data-keep='custom-{what}']", value)
            dm.click(".builder-line.is-custom button")
        for _ in range(2):
            dm.locator(".combatant:has-text('Bandit') button.chip:text-is('ally')").first.click()
        self.fight(dm)
        bandits = lambda: [c for c in self.shared()["combatants"] if c["name"] == "Bandit"]
        self.came(lambda: [c.get("side") for c in bandits()], ["enemy"] * 2)
        hit = {"weapon": "Longsword", "total": 15, "hit": True, "parts": [{"amount": 5, "type": "slashing"}]}
        self.post("/api/events", [{"id": "ev-hit1", "type": "attack", "characterId": "ann", "fightId": self.shared()["fightId"], "payload": hit}], token=self.dm)
        self.shows(dm, "Longsword", ".hit-call")
        # The second falls while the finger is on it, and the first is all that stands there now.
        second = bandits()[1]["id"]
        dm.fill(f"[data-keep='amount:{second}']", "15")
        self.under(".hit-call button >> nth=1", lambda: dm.evaluate("(id) => document.querySelector(`[data-keep='hit:${id}']`).click()", second))
        self.came(lambda: [c["hp"] for c in bandits()], [15, 0])
        dm.wait_for_timeout(600)
        self.assertEqual([c["hp"] for c in bandits()], [15, 0])
        self.shows(dm, "Longsword", ".hit-call")


class TheTurn(Fight):
    def test_back_takes_the_step_back_and_nothing_else(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.effect("Kim Ironhand", "Stunned", "end of their next turn")
        self.came(lambda: self.on("kim"), ["Stunned"])
        self.press(dm, "Back")
        self.shows(dm, "Kim Ironhand's turn", ".fight-now")
        self.assertEqual([t["name"] for t in self.shared()["timers"]], ["Stunned"])
        self.assertEqual(self.on("kim"), ["Stunned"])
        for _ in range(6):                    # the turn that was taken back, and her next
            self.press(dm, "Next turn")
        self.came(lambda: self.on("kim"), [])
        self.came(lambda: len(self.story("condition_cleared")), 1)   # or it falls into the next test

    def test_next_and_back_at_once_keep_the_end(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.effect("Ann Ashdown", "Stunned", "start of their next turn")
        self.came(lambda: self.on("ann"), ["Stunned"])
        dm.evaluate("""() => { const b = (t) => [...document.querySelectorAll('button')].find((x) => x.textContent === t);
          b('Next turn').click(); b('Back').click(); }""")
        # Both presses reach her sheet, one after the other: off, and on again.
        lines = lambda: [e["type"] for e in self.story() if e["type"].startswith("condition_")]  # noqa: E731
        self.came(lines, ["condition_gained", "condition_cleared", "condition_gained"])
        self.came(lambda: [t["name"] for t in self.shared()["timers"]], ["Stunned"])
        self.assertEqual(self.on("ann"), ["Stunned"])
        self.press(dm, "Next turn")
        self.came(lambda: self.on("ann"), [])

    def test_whoever_is_next_begins_when_the_one_who_is_up_leaves(self):
        dm = self.dm_page
        self.fight(dm, ("Adult Red Dragon", 1))
        self.press(dm, "Next turn")
        dragon = lambda: next(c for c in self.shared()["combatants"] if c["name"] == "Adult Red Dragon")  # noqa: E731
        self.line(dm, "Adult Red Dragon").locator(".uses button").first.click()
        self.came(lambda: dragon()["legendary"]["left"] < 3, True)
        self.effect("Adult Red Dragon", "Slowed", "start of their next turn")
        self.more(dm, "Ann Ashdown").locator("button[aria-label='Take Ann Ashdown out of the fight']").click()
        self.shows(dm, "Adult Red Dragon's turn", ".fight-now")
        self.came(lambda: (dragon()["legendary"]["left"], self.shared()["timers"], self.shared()["round"]), (3, [], 1))

    def test_a_new_round_begins_when_the_last_one_leaves_on_their_turn(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.more(dm, "Ogre").locator("button[aria-label='Take Ogre out of the fight']").click()
        self.shows(dm, "Kim Ironhand's turn", ".fight-now")
        self.came(lambda: (self.shared()["round"], self.shared()["turn"]), (2, 0))

    def test_what_the_fight_counted_ends_with_it(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.effect("Kim Ironhand", "Stunned", "end of their next turn")
        self.more(dm, "Ann Ashdown").locator("[data-keep^='effect-name']").fill("Poisoned")
        self.line(dm, "Ann Ashdown").locator("[data-keep^='effect-ends']").select_option(label="until removed")
        self.line(dm, "Ann Ashdown").locator("button:text-is('Add effect')").click()
        self.came(lambda: (self.on("kim"), self.on("ann")), (["Stunned"], ["Poisoned"]))
        self.press(dm, "Clear")
        self.came(lambda: self.on("kim"), [])
        self.assertEqual(self.on("ann"), ["Poisoned"])          # nobody said when that ends

    def test_a_breath_has_a_form_of_its_own(self):
        dm = self.dm_page
        self.fight(dm, ("Adult Red Dragon", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.press(dm, "Call for a save")
        dm.fill("[data-keep^='call:dc']", "12")
        dm.fill("[data-keep^='call:damage']", "5")
        dm.click("button[aria-label='Fire Breath: ask for the save']")
        self.shows(dm, "A save against Fire Breath", ".call-form")
        self.assertEqual(dm.input_value("[data-keep^='call:dc']"), "21")
        self.assertGreater(int(dm.input_value("[data-keep^='call:damage']")), 5)


class TheRollIsKept(Fight):
    def test_a_save_that_was_not_sent_is_sent_and_not_rolled_again(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        kim = self.open("sheet", token=self.kim)
        self.ask(failed=())
        lost = {"on": True}

        def door(route):
            if lost["on"] and "save_rolled" in (route.request.post_data or ""):
                return route.abort()
            return route.fallback()
        kim.route("**/api/events*", door)
        kim.click(".save-ask button:text-matches('^Roll it'):visible")
        self.shows(kim, "It has not reached the DM yet", ".card-up .save-ask")
        total = kim.inner_text(".card-up .save-ask p strong")
        self.assertEqual(kim.locator(".save-ask button:text-matches('^Roll it'):visible").count(), 0)
        kim.reload()                                                 # what a player tries first
        self.shows(kim, "It has not reached the DM yet", ".card-up .save-ask")
        self.assertEqual(kim.inner_text(".card-up .save-ask p strong"), total)
        lost["on"] = False
        self.press(kim, "Send it again", ".card-up .save-ask")
        kim.wait_for_selector(".card-up .save-ask", state="detached")
        kim.click("#modes [data-place='now']")
        self.shows(kim, f"save: {total}", ".save-said")
        self.came(lambda: [str(e["payload"]["total"]) for e in self.story("save_rolled")], [total])
        self.assertEqual(len([e for e in self.story("roll") if e.get("characterId") == "kim"]), 1)


    def test_a_twenty_on_a_save_is_no_critical(self):
        self.fight(self.dm_page, ("Ogre", 1))
        kim = self.open("now", token=self.kim)
        self.ask(failed=())
        kim.wait_for_selector(".save-ask button:text-matches('^Roll it')")
        kim.evaluate("async () => { (await import('/core/rng.js')).defaultRng.die = () => 20; }")
        kim.click(".save-ask button:text-matches('^Roll it')")
        self.shows(kim, "Natural 20", "#rollcards")
        self.assertNotIn("Critical", kim.inner_text("#rollcards"))
        self.came(lambda: [(e["payload"]["nat"], e["payload"]["crit"]) for e in self.story("roll") if e.get("characterId") == "kim"], [(20, False)])


ODD = [1, -1, "x", True, [], {}, [1], [None], [[]], ["x"], {"a": 1}, {"a": [1]}, [{}], [{"id": 1, "name": {}}], 1e300,
       {"toString": 1}, [{"toString": 1}]]
# The same for one rule of a thing or a feature, which has tables too.
ODD_RULE = [*ODD, [[1, 2]], [[1, [None]]], [[None, 1]], {"1": [None]}, {"1": "x"}, {"1": 5}, None]
RULES = {"save_bonus": "value", "initiative_bonus": "value", "ac_floor": "value min", "speed_grant": "value mode", "resource": "max name gives",
         "skill_bonus": "skills value ability", "chance_aside": "ability", "proficiency": "values kind", "ability_substitution": "scope with",
         "always_prepared_spells": "byLevel", "choice": "count options from", "toggle": "options key", "resistance": "types",
         "condition_immunity": "conditions", "roll_die": "one on dice", "advantage_rule": "on when", "ac_formula": "base",
         "roll_table": "entries", "action_option": "cost", "damage_rider": "dice", "unarmed_strike": "die types"}


def odd_heroes(base):
    """A hero with one part of a wrong kind, for every part that is read."""
    for key in [*shape.HERO, "species", "background", "concentration", "notes"]:
        for v in ODD:
            yield key, {**base, key: v}
    for key in ("hp", "abilities", "currency", "spells", "deathSaves"):
        for k in {**(base.get(key) or {}), "prepared": 1, "gp": 1}:
            for v in ODD:
                yield f"{key}.{k}", {**base, key: {**(base.get(key) or {}), k: v}}
    for v in ODD:
        for k in ("name", "kind", "qty", "ac", "damage", "properties", "bonus", "weight", "category", "effects"):
            item = {"id": "i1", "name": "Longsword", "kind": "weapon", "equipped": True, k: v}
            yield f"item.{k}", {**base, "inventory": [item]}
        for k in ("class", "subclass", "level"):
            yield f"class.{k}", {**base, "classes": [{"class": "fighter", "level": 3, k: v}]}
        for k in ("name", "level", "effects", "text", "id"):
            yield f"feature.{k}", {**base, "customFeatures": [{"name": "A", "level": 1, "effects": [], k: v}]}
    for kind, fields in RULES.items():
        for k in fields.split():
            for v in ODD_RULE:
                rule = {"type": kind, "kind": "skill", k: v}
                yield f"inventory.{kind}.{k}", {**base, "inventory": [{"id": "r", "name": "Ring", "equipped": True, "effects": [rule]}]}
                yield f"customFeatures.{kind}.{k}", {**base, "customFeatures": [{"name": "A", "level": 1, "effects": [rule]}]}


class AHeroNobodyCanOpen(Screens):
    def test_one_is_refused_and_one_from_before_stops_nobody(self):
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.host()
        kim = self.seat("Kim", "kim")
        ring = {"id": "r", "name": "Ring", "equipped": True}
        for odd in ({"inventory": [None]}, {"classes": [None]}, {"conditions": {"a": 1}}, {"name": {"toString": 1}},
                    {"inventory": [{**ring, "effects": [None]}]}, {"inventory": [{**ring, "effects": [{"type": "save_bonus", "value": [None]}]}]},
                    {"customFeatures": [{"name": "A", "effects": [{"type": "save_bonus", "value": []}]}]}):
            key = next(iter(odd))
            said = self.put(f"/api/characters/kim?changed={key}", odd, token=kim)
            self.assertEqual(said.status, 400, odd)
            self.assertIn(key, said.body["error"])
        before = self.disk("characters", "kim")
        self.assertEqual(self.put("/api/characters/kim?changed=notes", {"notes": "hi"}, token=kim).status, 200)
        self.assertEqual(self.disk("characters", "kim")["inventory"], before["inventory"])
        # Saved by 3.7.0, which did not ask.
        self.sandbox.write_record("characters", "kim", {**before, "inventory": [None, {**ring, "effects": [None]}], "classes": [None],
                                                        "conditions": {"a": 1}, "feats": 5})
        for place in ("dm-stage", "dm-prep", "dm-deck"):
            dm = self.open(place, role="dm", token=self.dm)
            self.assertNotIn("could not start", dm.inner_text("body"))
            self.assertGreater(len(dm.inner_text("main")), 100, place)
            self.assertEqual(dm.crashed, [], place)

    def test_every_odd_part_is_refused_or_can_be_opened(self):
        page = self.open("sheet")
        base = hero("kim", "Kim")
        all_of_them = list(odd_heroes(base))
        broke = page.evaluate("""async (all) => {
          const { derive } = await import('/core/derive.js'); const { sources } = await import('/core/store.js');
          const { soundHero } = await import('/core/db.js');
          const open = (h) => { try { String(h.name); derive(h, sources()); return null; } catch (e) { return String(e.message); } };
          return all.map(([what, h]) => [what, JSON.stringify(h[what.split('.')[0]]) || '', open(structuredClone(h)), open(soundHero(structuredClone(h)))]);
        }""", [[k, h] for k, h in all_of_them])
        self.assertGreater(sum(1 for b in broke if b[2]), 50)             # the list has teeth
        self.assertEqual([b for b in broke if b[3]], [])                  # read as it is now, each one opens
        self.assertEqual([(b[0], b[1][:80]) for b, (_, h) in zip(broke, all_of_them)
                          if b[2] and not shape.wrong_in_hero(h)], [])    # and what would break is not saved
        base["inventory"] = [{"id": "r", "name": "Ring", "equipped": True, "effects": [
            {"type": "save_bonus", "value": 1}, {"type": "hp_max", "value": [[1, 5], [9, 10]]}, {"type": "skill_bonus", "skills": ["stealth"], "value": "pb"}]}]
        self.assertIsNone(shape.wrong_in_hero(base))
        same = page.evaluate("async (h) => JSON.stringify((await import('/core/db.js')).soundHero(structuredClone(h))) === JSON.stringify(h)", base)
        self.assertTrue(same)                                             # a good hero is left as they are


class ThePdf(LiveServer):
    def test_a_sheets_words_are_words(self):
        try:
            import make_pdf
            from reportlab.platypus import paraparser
        except ImportError:
            self.skipTest("reportlab is not here")
        with tempfile.TemporaryDirectory() as tmp:
            bad = f'<img src="{tmp}/no-such.png" width="9" height="9"/> <b & </font>'
            sheet = {k: bad for k in ("name", "class", "level", "ruleset", "ac", "acSource", "hp", "hitDie", "initiative",
                                      "speed", "proficiencyBonus", "passivePerception")}
            sheet |= {"source": {"document": bad, "licenseUrl": bad}, "otherSpeeds": [bad], "tools": [bad],
                      "abilities": {a: {"score": bad, "mod": bad, "save": bad} for a in make_pdf.ABILITY_ORDER},
                      "spellcasting": {"saveDc": bad, "ability": bad, "attackBonus": bad, "slots": [2], "alwaysPrepared": [bad]},
                      "substitutions": {bad: {"with": bad, "replace": bad}},
                      "attacks": [{"name": bad, "bonus": bad, "damage": bad, "damageBonus": bad, "types": [bad], "mastery": bad}],
                      "riders": [{"dice": bad, "type": bad, "trigger": bad}],
                      "resources": [{"name": bad, "max": 2, "recharge": bad}],
                      "actions": [{"name": bad, "action": bad, "cost": bad}],
                      "toggles": [{"name": bad, "options": [bad]}], "features": [{"level": bad, "name": bad, "origin": bad}],
                      "rollTables": [{"name": bad, "die": bad, "entries": [{"n": 1, "text": bad}]}]}
            seen = []
            was = paraparser.ParaParser.start_img
            paraparser.ParaParser.start_img = lambda _self, attributes: seen.append(attributes)
            try:
                out = make_pdf.build(sheet, Path(tmp) / "a.pdf")
            finally:
                paraparser.ParaParser.start_img = was
            self.assertEqual(seen, [])
            self.assertTrue(out.read_bytes().startswith(b"%PDF"))

    def test_what_went_wrong_does_not_say_which_files_are_here(self):
        try:
            import reportlab  # noqa: F401
        except ImportError:
            self.skipTest("reportlab is not here")
        said = self.post("/api/pdf", {"sheet": {"name": "Kim", "attacks": [5]}})
        self.assertEqual((said.status, said.body), (500, {"error": "that sheet could not be made into a PDF"}))
        fine = self.post("/api/pdf", {"sheet": {"name": 'Kim <img src="/etc/hostname">'}})
        self.assertEqual(fine.status, 200)


class TheStory(Screens):
    def test_a_line_whose_summary_is_no_sentence_does_not_stop_prep(self):
        self.host()
        kim = self.seat("Kim", "kim")
        odd = {"id": "e1", "type": "promise_made", "ts": "2026-12-20T10:00:00.000Z", "characterId": "kim", "campaignId": "c",
               "summary": {"a": 1}, "payload": {"what": "a boat"}}
        self.assertEqual(self.post("/api/events", [odd], token=kim).status, 200)
        dm = self.open("dm-prep", role="dm", token=self.dm)
        self.shows(dm, "Ask who comes", "main")
        self.assertGreater(len(dm.inner_text("main")), 100)
        self.assertNotIn("[object", dm.inner_text("main"))
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
