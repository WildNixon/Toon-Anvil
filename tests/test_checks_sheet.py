"""A check on the player's own sheet (3.13): tools, chances, another ability, and second tries.

Played in a browser, with the dice made to fall where the test wants them. What
reaches the record is read from the log itself: a DC must never be in it.
"""
from __future__ import annotations

import json
import os
import unittest

import tests.test_words as words
from tests._harness import hp_box
from tests.doors import check_page, hero_page, hub
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_v37_fix_screens import DIE
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

ROGUE = {"classes": [{"class": "rogue", "subclass": None, "level": 7}], "background": "criminal",
         "abilities": {"str": 10, "dex": 16, "con": 12, "int": 12, "wis": 10, "cha": 14},
         "skills": ["stealth", "sleight of hand", "deception"], "expertise": ["stealth"]}
FIGHTER = {"classes": [{"class": "fighter", "subclass": None, "level": 2}]}
BARBARIAN = {"classes": [{"class": "barbarian", "subclass": None, "level": 3}], "toggles": {"rage": "raging"}, "skills": ["intimidation"]}
BARD = {"classes": [{"class": "bard", "subclass": None, "level": 2}], "background": "acolyte", "choices": {"tool-bard-1": "lute"},
        "abilities": {"str": 8, "dex": 14, "con": 12, "int": 10, "wis": 10, "cha": 16}, "skills": ["performance"]}
MONK = {"classes": [{"class": "monk", "subclass": None, "level": 1}], "choices": {"tool-monk": "smith-s-tools"}}
# The next dice, by their faces. What is not a die of this list falls as it likes.
FALL = """async (faces) => { const { defaultRng } = await import('/core/rng.js');
  window.own ??= defaultRng.die.bind(defaultRng); const next = [...faces];
  defaultRng.die = (sides) => (next.length ? next.shift() : window.own(sides)); }"""
CARDS = "#rollcards .rollcard"
READY = ".action-sheet .f-check"


class Models(unittest.TestCase):
    @unittest.skipUnless(NODE, "Node is not installed")
    def test_only_an_attack_and_a_death_save_are_critical(self):
        got = ask("""
globalThis.document = { createElement: () => ({}) };
const { cardModel } = await import(app + 'ui/components/rollcard.js');
const { earnedDeeds } = await import(app + 'core/deeds.js');
const at = (kind, nat) => { const m = cardModel({ label: 'x', kind, roll: { faces: [nat], nat, total: nat, isCrit: nat === 20, isFumble: nat === 1 } });
  return [m.crit, m.fumble, m.natural]; };
const deed = (payload) => earnedDeeds([{ id: 'e', ts: '2026-01-01T00:00:00Z', type: 'roll', payload }]).map((d) => d.id);
console.log(JSON.stringify([...['skill', 'tool', 'check', 'save', 'initiative', 'attack', 'spell', 'death'].map((k) => [at(k, 20), at(k, 1)]),
  deed({ kind: 'skill', nat: 20, crit: false }), deed({ kind: 'skill', nat: 1 }), deed({ kind: 'skill', nat: 19 })]));""")
        plain = [[False, False, 20], [False, False, 1]]
        real = [[True, False, None], [False, True, None]]
        self.assertEqual(got[:8], [plain] * 5 + [real] * 3)
        # The die came up twenty all the same, and that is what the deed is for.
        self.assertEqual(got[8:], [["natural_twenty"], ["natural_one"], []])

    @unittest.skipUnless(NODE, "Node is not installed")
    def test_a_lifted_die_says_by_what_and_a_dc_says_the_verdict(self):
        got = ask("""
globalThis.document = { createElement: () => ({}) };
const { cardModel } = await import(app + 'ui/components/rollcard.js');
const roll = { faces: [1], nat: 1, total: 15, lifted: { from: 1, to: 10 } };
const m = (more) => cardModel({ label: 'x', kind: 'skill', roll, ...more });
console.log(JSON.stringify([m({ floor: { at: 10, from: 'Reliable Talent' } }).lines, m({}).natural, m({ dc: 15 }).verdict, m({ dc: 16 }).verdict, m({}).verdict]));""")
        self.assertEqual(got, [["1 counts as 10: Reliable Talent"], None, {"dc": 15, "passed": True}, {"dc": 16, "passed": False}, None])


class Checks(Screens):
    def sheet(self, who, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **who, **more})
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        return page

    def fall(self, page, *faces):
        page.evaluate(FALL, list(faces))

    def rolls(self, label=None):
        return [e["payload"] for e in self.story("roll") if label in (None, e["payload"]["label"])]

    def total(self, page):
        """Every total on the cards: there must be one for each roll."""
        return page.evaluate("(w) => [...document.querySelectorAll(`${w} .rc-total`)].map((x) => Number(x.textContent))", CARDS)

    def skill(self, page, name):
        return page.locator("button.skill", has_text=name)

    def checks(self, page, which="Skills"):
        """The page of a phone that has them, behind the door Checks."""
        if not page.locator(".f-pages").count():
            hero_page(page, "checks")
        check_page(page, which)

    def ready(self, page, key, dc=None, ability=None):
        """Open the sheet that makes a roll ready, and say there what the DM said. Nothing is rolled yet."""
        page.click(f'main [data-keep="{key}"]')
        self.say(page, dc, ability)

    def say(self, page, dc=None, ability=None):
        page.wait_for_selector(READY)
        if ability is not None:
            page.select_option("[data-keep='check:ability']", ability)
        if dc is not None:
            page.fill("[data-keep='check:dc']", str(dc))

    def chance(self, page):
        return page.locator(f"{READY} .f-odds").text_content()

    def go(self, page):
        page.click(".action-sheet .f-main")
        page.wait_for_selector(READY, state="detached")

    def back(self, page):
        page.click(".action-sheet button:text-is('Back')")
        page.wait_for_selector(READY, state="detached")

    def odds(self, page, said):
        if page.locator(f"{CARDS} .rc-more:visible").count():
            page.click(f"{CARDS} .rc-more")
        page.wait_for_selector(f"{CARDS} .rc-tries p")
        self.assertEqual(page.locator(f"{CARDS} .rc-tries p").last.text_content(), said)

    def no_dc_told(self):
        for e in self.story():
            self.assertNotRegex(json.dumps(e["payload"]), r"(?i)\bdc\b|passed|failed|verdict", e["type"])

    def shoot(self, page, name, where="main .skills"):
        folder = os.environ.get("CHECK_SHOTS")
        if not folder:
            return
        was = page.viewport_size
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            for w in (360, 1300):
                page.set_viewport_size({"width": w, "height": 844})
                page.locator(where).first.evaluate("(n) => n.scrollIntoView({ block: 'start' })")
                page.evaluate("() => scrollBy(0, -175)")
                page.wait_for_timeout(250)
                page.screenshot(path=f"{folder}/{name}-{scheme}-{w}.png")
        page.emulate_media(color_scheme="light")
        page.set_viewport_size(was)


class Tools(Checks):
    def test_a_tool_opens_to_its_roll_its_tasks_and_a_skill(self):
        page = self.sheet(ROGUE)
        self.checks(page, "Tools")
        fold = page.locator("details[data-keep=\"tool:Thieves' Tools\"]")
        self.assertEqual(page.locator("main .tools li").all_inner_texts(), ["Thieves' Tools\nRogue, Background (Criminal)"])
        fold.locator("summary").first.click()
        self.assertIn("Dexterity", fold.inner_text())
        self.assertIn("+3 DEX +3 prof", fold.inner_text())
        # A task is made ready against its own DC, and a 9 counts as 10.
        self.assertRegex(fold.locator(".tool-task", has_text="Pick a lock").text_content(), r"DC 15 100%, certain")
        self.fall(page, 9)
        fold.locator(".tool-task", has_text="Pick a lock").click()
        self.assertEqual((page.input_value("[data-keep='check:dc']"), self.chance(page)), ("15", "100%, certain,against DC 15"))
        self.assertEqual(self.rolls(), [], "the first press rolls nothing")
        self.go(page)
        for said in ("Thieves' Tools", "9 counts as 10: Reliable Talent", "Passed against DC 15"):
            self.shows(page, said, CARDS)
        self.assertEqual(self.total(page), [16])
        self.came(lambda: [(r["kind"], r["total"], r["nat"]) for r in self.rolls("Thieves' Tools")], [("tool", 16, 9)])
        # A skill they are proficient in gives advantage, and the screen says why. It stays open.
        fold.locator("select").select_option(label="Sleight of Hand, gives advantage")
        self.shows(page, "Advantage, because you are proficient in Sleight of Hand too", "main .tools")
        page.evaluate("() => document.querySelector('#rollcards').replaceChildren()")
        self.fall(page, 4, 17)
        fold.locator(".tool-roll button").click()
        self.shows(page, "Advantage: ", READY)
        self.go(page)
        self.shows(page, "Sleight of Hand too", CARDS)
        self.assertEqual(self.total(page), [23])
        self.came(lambda: [(r["advantage"], r["faces"]) for r in self.rolls("Thieves' Tools with Sleight of Hand")], [(True, [4, 17])])
        fold.locator("select").select_option(label="Nature")
        self.shows(page, "No advantage: you are not proficient in Nature.", "main .tools")
        self.no_dc_told()
        self.assertEqual(page.crashed, [])

    def test_what_a_tool_makes(self):
        page = self.sheet({"classes": [{"class": "druid", "subclass": None, "level": 1}]})
        self.checks(page, "Tools")
        page.locator("details[data-keep='tool:Herbalism Kit'] > summary").click()
        inner = page.locator("details[data-keep='tool:Herbalism Kit:makes']")
        inner.locator("summary").click()
        self.assertIn("Potion of Healing\n25 GP of materials, 1 day", inner.inner_text())
        self.assertIn("halves the time", inner.inner_text())
        # Each priced thing can be begun (tests/test_crafting.py); nothing else is a button here.
        self.assertEqual(inner.locator("button:not(.make-it)").count(), 0)
        # A redraw keeps both open.
        page.select_option("[data-keep='tool:Herbalism Kit:skill']", "nature")
        self.shows(page, "in Nature", "main .tools")
        self.assertTrue(inner.locator("dl").is_visible())


class Chances(Checks):
    def test_a_dc_shows_the_chance_and_goes_nowhere(self):
        page = self.sheet(ROGUE)
        self.checks(page)
        self.ready(page, "skill:stealth")
        dc = page.locator("[data-keep='check:dc']")
        self.assertEqual((dc.input_value(), self.chance(page)), ("", "+9on the d20"))
        # Stealth +9 needs an 11, Nature +1 a 19. A tool +6 needs a 14, and 10 is not enough.
        self.say(page, 20)
        self.assertEqual(self.chance(page), "50%, about even,against DC 20")
        self.back(page)
        self.ready(page, "skill:nature", 20)
        self.assertEqual(self.chance(page), "10%, very unlikely,against DC 20")
        self.back(page)
        self.checks(page, "Tools")
        page.locator(".tools summary").first.click()
        page.click(".tool-roll button")
        self.say(page, 20)
        self.assertEqual(self.chance(page), "35%, unlikely,against DC 20")
        self.back(page)
        self.checks(page)
        self.ready(page, "skill:stealth", 20)
        page.click(".action-sheet button:text-is('Advantage')")
        self.assertEqual(self.chance(page), "75%, likely,against DC 20")
        self.shoot(page, "chances", READY)
        # The hero is drawn again under it, and what was typed stays.
        self.keep("characters", {**self.disk("characters", "kim"), "conditions": ["Prone"]})
        page.evaluate("async () => (await import('/core/hand.js')).readHeroes()")
        self.until(page, "async () => (await import('/core/store.js')).getState().character.conditions?.length")
        self.assertEqual(self.chance(page), "75%, likely,against DC 20")
        self.assertEqual(self.rolls(), [], "until now nothing was rolled")
        self.fall(page, 5, 6)
        self.go(page)
        self.shows(page, "Failed against DC 20", CARDS)
        # Rolled, the armed mode is spent, and the chance says so. Another ability has a chance of its own, and the DC stays.
        self.ready(page, "skill:stealth", 20)
        self.assertEqual(self.chance(page), "50%, about even,against DC 20")
        page.select_option("[data-keep='check:ability']", "str")
        self.assertEqual((dc.input_value(), self.chance(page)), ("20", "35%, unlikely,against DC 20"))
        dc.fill("")
        self.assertNotIn("%", page.inner_text(READY))
        self.back(page)
        self.came(lambda: len(self.rolls("Stealth")), 1)
        self.no_dc_told()
        page.reload()
        self.checks(page)
        self.ready(page, "skill:stealth")
        self.assertEqual(dc.input_value(), "")

    def test_a_die_in_hand_says_what_it_would_add(self):
        page = self.sheet(BARD, effects=[DIE])
        self.checks(page, "Tools")
        page.locator("details[data-keep='tool:Lute'] > summary").click()
        page.click("[data-keep='tool:Lute:roll']")
        self.assertNotIn("Bardic Inspiration", page.inner_text(READY))
        self.say(page, 15)
        # +5: 11 in 20 alone; with 1d8 more, (11 + 12 + ... + 19 without the first) over 20.
        self.assertEqual(self.chance(page), "55%, about even,against DC 15")
        self.assertIn("78% with Bardic Inspiration", page.inner_text(READY))
        self.back(page)
        self.checks(page)
        self.fall(page, 5)
        self.ready(page, "skill:performance", 15)
        self.go(page)
        self.odds(page, "To pass: 50% (about even) with Bardic Inspiration")                # 10, and a 5 to an 8 is enough

    def test_another_ability_is_for_one_roll(self):
        page = self.sheet(BARD)
        self.checks(page)
        # Jack of All Trades: half of 2 on what they do not know.
        self.ready(page, "skill:intimidation")
        self.assertIn("half prof", page.inner_text(READY))
        self.say(page, ability="str")
        self.assertIn("-1 STR, +1 half prof", page.inner_text(READY))
        self.fall(page, 20)
        self.go(page)
        self.shows(page, "Intimidation with Strength", CARDS)
        self.shows(page, "Natural 20", CARDS)
        self.assertNotIn("Critical", page.locator(CARDS).inner_text())
        self.ready(page, "skill:intimidation")
        self.assertEqual(page.locator("[data-keep='check:ability']").input_value(), "")
        self.assertIn("+3 CHA", page.inner_text(READY))
        self.back(page)
        self.came(lambda: [(r["total"], r["crit"], r["nat"]) for r in self.rolls("Intimidation with Strength")], [(20, False, 20)])

    def test_a_raging_barbarian_has_strength_beside_five_skills(self):
        page = self.sheet(BARBARIAN)
        self.checks(page)
        self.assertEqual(sorted(t.split("\n")[0] for t in page.locator("main .skill", has_text="or as Strength").all_inner_texts()),
                         ["Acrobatics", "Intimidation", "Perception", "Stealth", "Survival"])
        self.shoot(page, "raging", ".f-checks")
        self.fall(page, 3, 12)
        self.ready(page, "skill:intimidation")
        self.assertIn("You can make it as a Strength check: Primal Knowledge.", page.inner_text(READY))
        self.say(page, ability="str")
        self.assertEqual(self.chance(page), "+5on the d20")
        self.assertIn("Advantage: ", page.inner_text(READY))
        self.go(page)
        self.shows(page, "Intimidation with Strength", CARDS)
        self.shows(page, "advantage", CARDS)                                           # Rage, on a Strength check
        self.assertEqual(self.total(page), [17])


class SecondTries(Checks):
    def sheet(self, who, **more):
        page = super().sheet(who, **more)
        page.set_viewport_size({"width": 1000, "height": 844})
        return page

    def test_only_the_newest_card_offers_and_a_phones_stack_stays_small(self):
        page = self.sheet(FIGHTER, inspiration=True)
        page.set_viewport_size({"width": 360, "height": 740})
        self.checks(page)
        for name in ("athletics", "nature", "stealth", "religion"):
            self.ready(page, f"skill:{name}")
            self.go(page)
        self.until(page, "(w) => document.querySelectorAll(w).length === 4", CARDS)
        shown = page.locator(f"{CARDS} button:visible")
        self.assertEqual(shown.all_inner_texts(), ["A second try"])
        self.assertEqual(page.locator(CARDS).last.locator("button:visible").count(), 1)
        # Only the button takes a tap: a skill beside it can still be pressed.
        self.assertEqual(page.evaluate("""(w) => { const card = [...document.querySelectorAll(w)].at(-1);
          return [getComputedStyle(card.querySelector('.rc-tries')).pointerEvents, getComputedStyle(card.querySelector('.rc-tries button')).pointerEvents]; }""", CARDS), ["none", "auto"])
        self.assertGreaterEqual(page.evaluate("() => document.querySelector('#rollcards').getBoundingClientRect().top"), 0)
        shown.click()
        self.assertTrue(self.disk("characters", "kim")["inspiration"], "the first press spends nothing")
        self.assertEqual(shown.all_inner_texts(), ["Add 1d10: Tactical Mind", "Roll again: Heroic Inspiration"])
        self.assertEqual(page.evaluate("() => document.activeElement.textContent"), "Add 1d10: Tactical Mind")
        self.assertGreaterEqual(page.evaluate("() => document.querySelector('#rollcards').getBoundingClientRect().top"), 0)
        page.click(f"{CARDS} button:has-text('Roll again')")
        self.came(lambda: self.disk("characters", "kim")["inspiration"], False)

    def test_what_cannot_pass_is_not_offered(self):
        # Nature +1. A 3 against 25: neither, nor both together (20 + 1 + 10 is enough, so against 32).
        for dc, inspired, want in ((25, True, ["Add 1d10: Tactical Mind", "Roll again: Heroic Inspiration"]), (32, True, []), (25, False, [])):
            with self.subTest((dc, inspired)):
                page = self.sheet(FIGHTER, inspiration=inspired)
                page.fill("[data-keep='check:dc']", str(dc))
                self.fall(page, 3)
                self.skill(page, "Nature").click()
                self.shows(page, f"Failed against DC {dc}", CARDS)
                self.assertEqual(page.locator(f"{CARDS} button:visible").all_inner_texts(), want)
                page.close()
        # A 20 is on the table already: only the d10 can still lift it.
        page = self.sheet(FIGHTER, inspiration=True)
        page.fill("[data-keep='check:dc']", "25")
        self.fall(page, 20)
        self.skill(page, "Nature").click()
        self.shows(page, "Failed against DC 25", CARDS)
        self.assertEqual(page.locator(f"{CARDS} button:visible").all_inner_texts(), ["Add 1d10: Tactical Mind"])
        page.close()
        # A bard has no Tactical Mind, so 21 is the most there is.
        page = self.sheet({**FIGHTER, "classes": [{"class": "bard", "subclass": None, "level": 1}]}, inspiration=True)
        page.fill("[data-keep='check:dc']", "25")
        self.fall(page, 3)
        self.skill(page, "Nature").click()
        self.shows(page, "Failed against DC 25", CARDS)
        self.assertEqual(page.locator(f"{CARDS} button:visible").count(), 0)

    def test_a_blow_between_the_two_tries_still_counts(self):
        page = self.sheet(FIGHTER, hp={"current": 0, "max": 28, "temp": 0}, inspiration=True)
        self.fall(page, 5, 15)
        page.click(".death-panel button")
        self.came(lambda: (self.disk("characters", "kim").get("deathSaves") or {}).get("failures"), 1)
        rec = self.disk("characters", "kim")
        self.keep("characters", {**rec, "deathSaves": {"successes": 0, "failures": 2}})
        page.evaluate("async () => (await import('/core/hand.js')).readHeroes()")
        page.click(f"{CARDS} button:has-text('Roll again')")
        self.came(lambda: self.disk("characters", "kim")["deathSaves"], {"successes": 1, "failures": 1})

    def left(self):
        return self.disk("characters", "kim").get("resourceState", {}).get("Second Wind")

    def test_tactical_mind_costs_a_use_only_when_it_passes(self):
        page = self.sheet(FIGHTER)
        page.fill("[data-keep='check:dc']", "15")
        self.fall(page, 5, 2)
        self.skill(page, "Athletics").click()                                          # 5 + 3, and 2
        self.odds(page, "To pass: 40% (unlikely) with Tactical Mind")
        self.shoot(page, "mind", CARDS)
        page.click(f"{CARDS} button:has-text('Add 1d10: Tactical Mind')")
        self.shows(page, "No use of Second Wind is spent", CARDS)
        self.assertEqual((self.total(page), self.left()), ([10], None))
        self.assertEqual(page.locator(f"{CARDS} button").count(), 0, "the die falls once")
        page.evaluate("() => document.querySelector('#rollcards').replaceChildren()")
        self.fall(page, 5, 7)
        self.skill(page, "Athletics").click()
        page.evaluate("(w) => { const b = document.querySelector(`${w} .rc-tries button:not(.rc-more)`); b.click(); b.click(); }", CARDS)
        self.shows(page, "Passed against DC 15", CARDS)
        self.shows(page, "One use of Second Wind is spent", CARDS)
        self.assertEqual(self.total(page), [15])
        self.came(self.left, 1)
        self.came(lambda: [(r["kind"], r["total"], "faces" in r) for r in self.rolls("Athletics")],
                  [("skill", 8, True), ("skill", 10, False), ("skill", 8, True), ("skill", 15, False)])
        self.came(lambda: len(self.story("resource_spent")), 1)
        self.no_dc_told()
        # The list of last rolls has the one total too.
        self.assertEqual(page.evaluate("async () => (await import('/ui/components/rollcard.js')).rollHistory().map((x) => x.total)"), [10, 15])

    def test_with_no_dc_the_player_says_if_that_made_it(self):
        for said, left in (("Yes", 1), ("No", None)):
            with self.subTest(said):
                page = self.sheet(FIGHTER, resourceState={})
                self.fall(page, 9, 4)
                page.locator(".ability-check", has_text="STR").click()
                page.click(f"{CARDS} button:has-text('Tactical Mind')")
                self.shows(page, "Did that make it?", CARDS)
                self.assertEqual((self.total(page), self.left()), ([16], None))
                # It asks for as long as it takes, while other rolls come and go.
                for _ in range(5):
                    page.locator(".ability-save").first.click()
                page.wait_for_timeout(3200)
                page.click(f"{CARDS} button:text-is('{said}')")
                self.came(self.left, left)
                self.until(page, "() => !document.body.innerText.includes('Did that make it?')")
                page.close()

    def test_a_save_and_a_spent_wind_are_offered_nothing(self):
        page = self.sheet(FIGHTER, resourceState={"Second Wind": 0})
        page.locator(".ability-save").first.click()
        self.skill(page, "Athletics").click()
        self.until(page, "(w) => document.querySelectorAll(w).length === 2", CARDS)
        self.assertEqual(page.locator(f"{CARDS} button").count(), 0)

    def test_a_refused_save_spends_nothing_and_the_die_stays_what_it_was(self):
        page = self.sheet(FIGHTER, inspiration=True)
        page.fill("[data-keep='check:dc']", "15")
        self.fall(page, 5, 7)
        self.skill(page, "Athletics").click()
        self.cut(page)
        page.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.told(page, words.SILENT)
        page.wait_for_selector(f"{CARDS} button:enabled:has-text('Tactical Mind')")
        page.click(f"{CARDS} button:has-text('Heroic Inspiration')")
        page.wait_for_selector(f"{CARDS} button:enabled:has-text('Heroic Inspiration')")
        self.assertEqual(self.total(page), [8])
        self.assertTrue(self.disk("characters", "kim")["inspiration"])
        page.unroute("**/api/**")
        page.click(f"{CARDS} button:has-text('Tactical Mind')")                        # the 7 it was, not a better one
        self.shows(page, "Passed against DC 15", CARDS)
        self.assertEqual(self.total(page), [15])

    def test_inspiration_rolls_the_lowest_die_again_for_better_or_worse(self):
        who = {**ROGUE, "classes": [{"class": "rogue", "subclass": None, "level": 5}], "skills": ["stealth", "acrobatics"]}     # Acrobatics +6
        # The 3 falls again. With advantage the better of 9 and 14 counts; with disadvantage the worse of
        # 11 and 17, which an 11 lets pass; and one die alone is what it is now, a 2 for a 12.
        for mode, faces, again, dc, chance, total in (("adv", (3, 9), 14, 20, "35% (unlikely)", 20), ("dis", (3, 11), 17, 12, "75% (likely)", 17),
                                                      ("", (12,), 2, 20, "35% (unlikely)", 8)):
            with self.subTest(mode or "plain"):
                page = self.sheet(who, inspiration=True)
                page.fill("[data-keep='check:dc']", str(dc))
                if mode:
                    page.click(f"#rollmode button[data-mode='{mode}']")
                self.fall(page, *faces, again)
                before = len(self.rolls("Acrobatics"))
                self.skill(page, "Acrobatics").click()
                self.shows(page, f"Failed against DC {dc}", CARDS)
                self.odds(page, f"To pass: {chance} with Heroic Inspiration")
                page.evaluate("(w) => { const b = document.querySelector(`${w} .rc-tries button:not(.rc-more)`); b.click(); b.click(); }", CARDS)
                self.shows(page, "Heroic Inspiration: the", CARDS)
                self.came(lambda: self.disk("characters", "kim")["inspiration"], False)
                self.assertEqual(self.total(page), [total])
                # One die fell again, so one face is on the record for it.
                self.came(lambda: [(r["faces"], r["total"]) for r in self.rolls("Acrobatics")[before + 1:]], [([again], total)])
                self.assertEqual(page.locator(f"{CARDS} button").count(), 0)
                page.close()
        self.assertEqual(len(self.story("inspiration_spent")), 3)

    def test_inspiration_spent_elsewhere_leaves_the_card(self):
        page = self.sheet(ROGUE, inspiration=True)
        self.skill(page, "Nature").click()
        page.wait_for_selector(f"{CARDS} button:has-text('Roll again')")
        page.click("[data-keep='inspire']")
        self.until(page, "(w) => !document.querySelector(`${w} button`)", CARDS)

    def test_all_three_on_one_roll_leave_one_total(self):
        page = self.sheet(FIGHTER, inspiration=True, effects=[DIE])
        page.fill("[data-keep='check:dc']", "30")
        self.fall(page, 5, 4, 8, 15)
        self.skill(page, "Athletics").click()                                          # 8
        page.click(f"{CARDS} button:has-text('Tactical Mind')")                        # 12
        self.shows(page, "No use of Second Wind is spent", CARDS)
        page.click(f"{CARDS} button:has-text('Bardic Inspiration')")                   # 20
        self.shows(page, "Athletics, with Tactical Mind and Bardic Inspiration", CARDS)
        self.assertEqual(self.total(page), [20])
        self.assertIsNone(self.left())
        self.shoot(page, "all-three", CARDS)
        page.click(f"{CARDS} button:has-text('Roll again')")                           # 30, and now the d10 is paid for
        self.shows(page, "Passed against DC 30", CARDS)
        self.assertEqual(self.total(page), [30])
        self.came(self.left, 1)
        self.assertEqual(self.rolls("Athletics")[-1]["total"], 30)
        self.assertEqual(self.disk("characters", "kim")["effects"], [])
        self.no_dc_told()

    def test_a_death_save_rolled_again(self):
        down = {"hp": {"current": 0, "max": 28, "temp": 0}, "inspiration": True}
        for first, then, saves, hp in ((1, 12, {"successes": 1, "failures": 2}, 0), (5, 1, {"successes": 0, "failures": 3}, 0),
                                       (5, 20, {"successes": 0, "failures": 0}, 1)):
            with self.subTest((first, then)):
                before = {"successes": 0, "failures": 2 if first == 1 else 1}
                page = self.sheet(FIGHTER, **down, deathSaves=before)
                self.fall(page, first, then)
                page.click(".death-panel button")
                self.came(lambda: self.disk("characters", "kim")["deathSaves"]["failures"], min(3, before["failures"] + (2 if first == 1 else 1)))
                page.click(f"{CARDS} button:has-text('Roll again')")
                self.came(lambda: self.disk("characters", "kim")["deathSaves"], saves)
                self.assertEqual(self.disk("characters", "kim")["hp"]["current"], hp)
                page.close()


class WhoseCheck(Checks):
    def test_the_dc_and_the_ability_are_for_one_hero(self):
        self.keep("characters", hero("ann", "Ann Reed"))
        page = self.sheet(ROGUE)
        said = lambda: tuple(page.locator(f"[data-keep='check:{x}']").input_value() for x in ("dc", "ability"))  # noqa: E731
        self.checks(page)
        self.ready(page, "skill:nature", 18, "cha")
        self.back(page)
        page.evaluate("() => { location.hash = 'build'; }")
        page.wait_for_selector("main [data-rendered='build'] button:visible")
        page.evaluate("() => { location.hash = 'sheet'; }")
        page.wait_for_selector("main [data-rendered='sheet'] [data-door='checks']")
        self.checks(page)
        self.ready(page, "skill:nature")
        self.assertEqual(said(), ("", ""))
        page.select_option("[data-keep='check:ability']", "cha")
        page.click("[data-keep='check:dc']")
        page.keyboard.type("18")
        self.assertEqual(self.chance(page), "25%, unlikely,against DC 18")
        self.back(page)
        page.evaluate("async () => { await (await import('/app.js')).selectCharacter('ann'); }")
        hub(page)
        self.shows(page, "Ann Reed", "main")
        self.checks(page)
        self.ready(page, "skill:nature")
        self.assertEqual(said(), ("", ""))
        self.assertNotIn("%", page.inner_text(READY))

    def test_the_focus_stays_where_the_roll_was(self):
        page = self.sheet(ROGUE)
        for at in ("skill:nature", "tool:Thieves' Tools:roll", "tool:Thieves' Tools:task:0"):
            with self.subTest(at):
                before = len(self.rolls())
                self.checks(page, "Skills" if at.startswith("skill") else "Tools")
                if at.endswith("roll"):
                    page.locator("details[data-keep=\"tool:Thieves' Tools\"] > summary").click()
                page.focus(f'[data-keep="{at}"]')
                page.keyboard.press("Enter")
                self.say(page, ability="str")
                page.focus(".action-sheet .f-main")
                page.keyboard.press("Enter")
                self.came(lambda: len(self.rolls()), before + 1)
                page.wait_for_selector(READY, state="detached")
                self.until(page, "(at) => document.activeElement.dataset.keep === at", at)
                page.keyboard.press("Enter")
                page.wait_for_selector(READY)
                self.assertEqual(page.input_value("[data-keep='check:ability']"), "")
                page.keyboard.press("Escape")
                page.wait_for_selector(READY, state="detached")
                self.assertEqual(page.evaluate("() => document.activeElement.dataset.keep"), at)

    def test_a_rule_that_no_chance_has_in_it_is_named(self):
        page = self.sheet({**BARBARIAN, "classes": [{"class": "barbarian", "subclass": None, "level": 18}], "toggles": {},
                           "abilities": {"str": 20, "dex": 12, "con": 12, "int": 10, "wis": 10, "cha": 10}})
        self.checks(page)
        self.ready(page, "skill:athletics", 20)
        self.assertIn("Not counted: Indomitable Might.", page.inner_text(READY))
        self.fall(page, 2)
        self.go(page)
        self.shows(page, "Not counted: Indomitable Might", CARDS)

    def test_the_numbers_stand_in_one_line_and_help_is_under_the_tools(self):
        self.keep("characters", hero("ann", "Ann Reed"))
        page = self.sheet(ROGUE)
        self.checks(page)
        edges = page.evaluate("() => [...document.querySelectorAll('main .skill strong')].map((n) => Math.round(n.getBoundingClientRect().right))")
        self.assertEqual((len(edges), len(set(edges))), (18, 2), edges)                  # the two columns
        self.checks(page, "Tools")
        self.assertTrue(page.evaluate("() => Boolean(document.querySelector('.tools').compareDocumentPosition(document.querySelector('.help-out')) & 4)"))

    def test_a_tool_no_book_has_takes_the_ability_that_is_chosen(self):
        tool = {"id": "f", "name": "Odd hands", "effects": [{"type": "proficiency", "kind": "tool", "values": ["Moon Harp"]}]}
        page = self.sheet(FIGHTER, customFeatures=[tool])
        self.checks(page, "Tools")
        page.locator("details[data-keep='tool:Moon Harp'] > summary").click()
        self.shows(page, "Choose one as you roll", "main .tools")
        page.click("[data-keep='tool:Moon Harp:roll']")
        self.assertNotIn("usual ability", page.locator("[data-keep='check:ability'] option").all_inner_texts())
        self.say(page, ability="cha")
        self.fall(page, 11)
        self.go(page)
        self.shows(page, "Moon Harp", CARDS)
        self.came(lambda: [r["kind"] for r in self.rolls()], ["tool"])


class Hands(Checks):
    SMALL = """(w) => [...document.querySelectorAll(w)].filter((n) => { const r = n.getBoundingClientRect(); return r.width && (r.height < 44 || r.width < 44); }).map((n) => n.outerHTML.slice(0, 90))"""
    ZOOMS = "(w) => [...document.querySelectorAll(w)].filter((n) => parseFloat(getComputedStyle(n).fontSize) < 16).length"

    def fits(self, page, press, typed):
        self.assertEqual(page.evaluate(self.SMALL, press), [])
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.assertEqual(page.evaluate("() => [...document.querySelectorAll('.f-scroll, .action-sheet')].filter((n) => n.scrollWidth > n.clientWidth).length"), 0)
        self.assertEqual(page.evaluate(self.ZOOMS, typed), 0)

    def test_a_thumb_can_hit_it_all_and_nothing_scrolls_sideways(self):
        for who, name in ((ROGUE, "rogue"), (BARBARIAN, "barbarian"), (BARD, "bard"), (MONK, "monk")):
            with self.subTest(name):
                page = self.sheet(who, inspiration=True)
                self.fall(page, 2)
                self.checks(page)
                self.ready(page, "skill:nature", 15)
                for width in (360, 390):
                    page.set_viewport_size({"width": width, "height": 844})
                    self.fits(page, ".action-sheet :is(input, select, button)", ".action-sheet :is(input, select)")
                self.go(page)
                page.wait_for_selector(f"{CARDS} button")
                page.click(f"{CARDS} .rc-more")
                for width in (360, 390):
                    page.set_viewport_size({"width": width, "height": 844})
                    for which in ("Skills", "Abilities", "Saves", "Tools"):
                        self.checks(page, which)
                        page.evaluate("() => document.querySelectorAll('.tools details').forEach((d) => { d.open = true; })")
                        if name != "barbarian" and which == "Tools":
                            self.shoot(page, f"tools-{name}", "main .tools")
                        self.fits(page, "main .frame :is(summary, button, select, input), .rc-tries button", ".tool-skill select")
                # The same page on a wide screen has them all at once.
                page.set_viewport_size({"width": 1300, "height": 844})
                page.fill("main [data-keep='check:dc']", "15")
                page.evaluate("() => document.querySelectorAll('.tools details').forEach((d) => { d.open = true; })")
                self.shoot(page, f"skills-{name}", ".check-line")
                self.fits(page, ".check-line :is(input, select), .skill, .skill-other, .tools :is(summary, button, select), .rc-tries button", ".check-line :is(input, select), .tool-skill select")
                self.assertEqual(page.crashed, [])
                page.close()

    def test_the_damage_box_is_not_the_dc(self):
        """It stands at the top, opened by the hit points, and there it is the first number."""
        page = self.sheet(ROGUE)
        hp_box(page)
        self.assertEqual(page.evaluate("() => { const box = document.querySelector('#hp-amount'); return [!!box.closest('main'), box.parentElement.querySelector('input[type=number]').id]; }"),
                         [False, "hp-amount"])


if __name__ == "__main__":
    unittest.main()
