"""Ask a model about the rest, as the DM uses it: at a power, at a subclass or class, and in "Balance all".

(app/homebrew/ask-ui.js, and its places in homebrew-ui.js and balance-ui.js.)

The model is a stand-in that also lies, and every power is our own. Nothing leaves.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import tests._harness  # noqa: F401     first: it puts tools/ on the path
import asked
import lots
import tests.test_balance as balance
import tests.test_words as words
from tests.test_helper_books import Books
from tests.test_v36_homebrew import Bench

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
SHOTS = os.environ.get("SHOTS")

PLATE = "While you aren't wearing armor, your base AC equals 14 + your Dexterity modifier."
WICK = "You add 2 to every initiative roll you make."
CALLS = "You can call on the lamp three times, and you regain all uses when you finish a long rest. When you call on it as a bonus action, a creature within 30 feet of you regains 1d8 hit points."
TIDE = "Whenever a wave breaks near you, you and one ally each gain 1d4 on the next attack roll made before the tide turns."
OATH = "You swore to the lamp, and it listens."


def rule(kind, quote, **fields):
    return {"kind": kind, "fields": [{"name": k, "value": v} for k, v in fields.items()], "quote": quote}


INVENTED = rule("initiative_bonus", "You add 2 to every initiative roll you make", value="7")
SAYS = {
    "Slow Wick": [rule("initiative_bonus", "You add 2 to every initiative roll you make", value="2"), INVENTED],
    "Lamp Calls": [rule("resource", "You can call on the lamp three times, and you regain all uses when you finish a long rest", name="Lamp Calls", max="3", recharge="long"),
                   rule("friend_help", "When you call on it as a bonus action, a creature within 30 feet of you regains 1d8 hit points", gives="heal", amount="1d8", to="1", feet="30", when="bonus", cost="1 Lamp Calls")],
    "Frost Plate": [],
    "Tide Sense": [],
}


def lamp(name="Cold Lamp", powers=(("Frost Plate", PLATE), ("Slow Wick", WICK), ("Lamp Calls", CALLS), ("Tide Sense", TIDE), ("Old Oath", OATH)), cls="fighter", **more):
    return {"id": name.lower().replace(" ", "-"), "name": name, "kind": "subclass", "class": cls, "ruleset": "2024", "mapped": True, "sourceFile": "lamp.html", "features": [
        {"id": n.lower().replace(" ", "-"), "level": 3, "name": n, "text": text, "mappingStatus": "auto" if n == "Frost Plate" else "unmapped",
         "effects": [{"type": "ac_formula", "base": 14, "ability": "dex", "allowShield": False, "requiresNoArmor": True}] if n == "Frost Plate" else [{"type": "narrative_only"}]}
        for n, text in powers], **more}


def prompt_of(body):
    if "prompt" in body:
        return body["prompt"]
    said = body["messages"][-1]["content"]
    return said if isinstance(said, str) else said[-1]["text"]


def number_in(prompt):
    """The number the question gives the first rule that the app took."""
    return int(prompt.split("Taken by the app:\n")[1].split(".")[0])


class Asking(Books, Bench):
    library, all_in, done = balance.OnTheScreen.library, balance.OnTheScreen.all_in, balance.OnTheScreen.done
    press = words.Screens.press          # the one that Books has is for the server
    section, homebrew = balance.OnTheScreen.section, balance.OnTheScreen.homebrew

    def setUp(self):
        super().setUp()
        asked._here.update(path=None, answers={})
        self.addCleanup(lambda: asked._here.update(path=None, answers={}))
        self.shelf = self.sandbox.dir / "library"
        self.doubt = False
        self.box.says = self.says

    def says(self, _n, body):
        prompt = prompt_of(body)
        name = next((n for n in SAYS if f'The power, "{n}"' in prompt), None)
        doubts = [{"rule": number_in(prompt), "why": "It holds only without armour.", "quote": "While you aren't wearing armor"}] if self.doubt and name == "Frost Plate" else []
        return json.dumps({"rules": SAYS.get(name, []), "doubts": doubts, "words_only": not SAYS.get(name)})

    def workshop(self, *brews, books=None, edit=True, width=1300, **kw):
        for b in brews or (lamp(),):
            self.keep("homebrew", b)
        page = balance.OnTheScreen.bench(self, books=books or {}, **kw)
        page.set_viewport_size({"width": width, "height": 900})
        if edit:
            page.click(f"button[aria-label='Edit {(brews or (lamp(),))[0]['name']}']")
            page.wait_for_selector(".hb-review")
        return page

    def picture(self, page, name):
        if SHOTS:
            for w in (1300, 360):
                page.set_viewport_size({"width": w, "height": 900})
                page.wait_for_timeout(150)
                page.locator(".hb-balance" if name.startswith("balance") else ".hb-review").first.screenshot(path=str(Path(SHOTS) / f"{name}-{w}.png"))
            page.set_viewport_size({"width": 1300, "height": 900})

    def fits(self, page):
        page.set_viewport_size({"width": 360, "height": 800})
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        low = page.evaluate("""() => [...document.querySelectorAll('.hb-model button, .hb-asked button, .hb-doubt button')].filter((n) => n.getClientRects().length && n.getBoundingClientRect().height < 43).map((n) => n.textContent)""")
        self.assertEqual(low, [])
        page.set_viewport_size({"width": 1300, "height": 900})

    def rest(self, page, send=True):
        page.click(".hb-review button:text-is('Ask a model about the rest')")
        page.wait_for_selector("[data-keep='ask:send']:enabled")
        if send:
            page.click("[data-keep='ask:send']")

    def focused(self, page):
        return page.evaluate("() => document.activeElement.getAttribute('aria-label') || document.activeElement.textContent")

    def rules(self, name="cold-lamp"):
        return {f["name"]: [e["type"] for e in f["effects"] if e["type"] != "narrative_only"] for f in self.disk("homebrew", name)["features"]}


class AtThePowers(Asking):
    def test_the_rest_of_a_subclass_is_asked_looked_over_and_kept(self):
        self.pretend()
        page = self.workshop()
        self.shows(page, "3 powers have words the app could not read, or was not sure of.", ".hb-review")
        self.assertEqual(self.box.asked, [])
        self.rest(page, send=False)
        said = page.inner_text(".hb-askbox")
        for part in ("3 questions, one for each power, to small:1b on this computer. It costs nothing.", "Nothing leaves this computer.", "nothing counts until you keep it", "Ask 3 questions"):
            self.assertIn(part, said)
        page.click(".hb-askbox summary")
        self.assertIn(WICK, page.inner_text(".hb-askbox pre >> nth=0"))
        page.click("[data-keep='ask:next']")
        self.shows(page, "Question 2 of 3", ".hb-askbox")
        self.assertIn(CALLS, page.inner_text(".hb-askbox pre >> nth=0"))
        self.assertEqual(self.box.asked, [], "nothing is sent before the press")
        self.picture(page, "terms-here")
        self.fits(page)
        page.click("[data-keep='ask:send']")
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        self.shows(page, "The model has answered 3 of 3 questions.", ".hb-review")
        self.assertEqual(len(self.box.asked), 3)
        self.assertEqual(self.rules()["Slow Wick"], [], "nothing is saved")
        page.click("button:text-is('Look at the first')")
        self.assertEqual(self.focused(page), "Keep: +2 to Initiative")
        wick = page.locator(".hb-feature", has=page.locator("summary strong:text-is('Slow Wick')"))
        text = wick.inner_text()
        for part in ('It rests on: "You add 2 to every initiative roll you make"', "1 suggestion did not hold: a number that is not in the text.", "Asked: small:1b on this computer", "1 to look over"):
            self.assertIn(part.lower(), text.lower())
        self.assertNotIn("+7", text)
        self.unfold(page, "Lamp Calls")
        self.picture(page, "proposals")
        self.fits(page)
        # By the keyboard: Keep, and the focus goes on to the kept rule.
        page.focus("[aria-label='Keep: +2 to Initiative']")
        page.keyboard.press("Enter")
        self.told(page, "Kept. It counts once you save.")
        self.assertEqual(self.focused(page), "Change: +2 to Initiative")
        self.shows(page, "Added by you", ".hb-review")
        # What needs the pool takes it along.
        self.unfold(page, "Lamp Calls").locator("[aria-label^='Keep: Help for one friend']").click()
        self.told(page, "Kept, with 1 rule it needs.")
        self.assertEqual(page.locator(".is-proposed").count(), 0)
        self.shows(page, "You took over 3 answers of a model here.", ".hb-review")
        self.assertEqual(self.rules()["Lamp Calls"], [], "and still nothing is saved")
        self.press(page, "Save changes")
        self.came(lambda: self.rules(), {"Frost Plate": ["ac_formula"], "Slow Wick": ["initiative_bonus"], "Lamp Calls": ["resource", "friend_help"], "Tide Sense": [], "Old Oath": []})
        self.assertNotIn('"_', json.dumps(self.disk("homebrew", "cold-lamp")))
        self.came(lambda: sorted(h for a in asked._here["answers"].values() for h in a["marks"].values()), ["kept"] * 3)
        page.wait_for_selector(".hb-review", state="detached")
        self.edit_again(page)
        self.assertEqual(page.locator(".is-proposed").count(), 0, "what was kept is not proposed again")
        self.shows(page, "A model was asked about all that is left.", ".hb-review")
        self.assertEqual(page.crashed, [])

    def edit_again(self, page, name="Cold Lamp"):
        page.click(f"button[aria-label='Edit {name}']")
        page.wait_for_selector(".hb-review")
        page.wait_for_timeout(300)

    def test_not_this_stays_and_an_answer_outlives_a_reload(self):
        self.pretend()
        page = self.workshop()
        self.rest(page)
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        # The pool is not wanted: what is paid from it goes with it.
        self.unfold(page, "Lamp Calls").locator("[aria-label^='Not this: Resource']").click()
        self.shows(page, "A model proposes 1 rule.", ".hb-review")
        self.came(lambda: sorted(h for a in asked._here["answers"].values() for h in a["marks"].values()), ["no", "no"])
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.edit_again(page)
        self.shows(page, "A model proposes 1 rule.", ".hb-review")
        self.assertEqual(len(self.box.asked), 3, "a reload asks nobody")
        self.unfold(page, "Lamp Calls").locator("button:text-is('Show the 2 you put aside')").click()
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        # Kept and thrown away with the bench: it is offered again.
        self.unfold(page, "Slow Wick").locator("[aria-label='Keep: +2 to Initiative']").click()
        self.press(page, "Discard")
        self.edit_again(page)
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        self.assertEqual(page.crashed, [])

    def test_a_proposal_is_changed_first(self):
        self.pretend()
        page = self.workshop()
        self.rest(page)
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        wick = self.unfold(page, "Slow Wick")
        wick.locator("[aria-label='Change it first: +2 to Initiative']").click()
        page.wait_for_selector(".rule-form")
        self.press(page, "Save changes")
        self.told(page, 'A rule in "Slow Wick" is not finished.')
        page.fill(".rule-form [data-keep$=':value']", "3")
        self.press(page, "Add this rule")
        self.shows(page, "+3 to Initiative", ".hb-review")
        self.assertEqual(wick.locator(".is-proposed").count(), 0, "it is not proposed again as it was")
        page.click("button:text-is('Measure it again')")
        page.wait_for_selector(".hb-review button:text-is('Re-run analysis')", timeout=30000)
        self.press(page, "Save changes")
        self.came(lambda: self.rules()["Slow Wick"], ["initiative_bonus"])
        self.assertEqual(self.disk("homebrew", "cold-lamp")["features"][1]["effects"][0]["value"], 3)

    def test_what_was_taken_over_is_counted_as_it_stands(self):
        self.pretend()
        page = self.workshop()
        self.rest(page)
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        wick = self.unfold(page, "Slow Wick")
        wick.locator("[aria-label='Keep: +2 to Initiative']").click()
        self.shows(page, "You took over 1 answer of a model here.", ".hb-review")
        wick.locator("button:text-is('Remove')").click()
        self.until(page, "() => !document.querySelector('.hb-review').innerText.includes('You took over')")
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        self.assertEqual(page.crashed, [])

    def test_a_mended_rule_says_whose_place_it_takes(self):
        self.pretend()
        bell = "As a bonus action, you ring the bell, and a creature within 30 feet makes a Wisdom saving throw against DC 14 or is frightened."
        brew = lamp("Bell Lamp", (("Bell", bell),))
        brew["features"][0].update(mappingStatus="edited", effects=[{"type": "action_option", "name": "Ring", "action": "bonus"}])
        self.box.says = lambda _n, body: json.dumps({"rules": [rule("action_option", bell, name="Ring", action="bonus", save="wis, 14", conditions="frightened", range="30 feet")], "doubts": [], "words_only": False})
        page = self.workshop(brew)
        fold = self.unfold(page, "Bell")
        fold.locator("button:has-text('Ask a model')").first.click()
        page.wait_for_selector("[data-keep='ask:send']:enabled")
        page.click("[data-keep='ask:send']")
        self.shows(page, "It takes the place of:", ".is-proposed")
        self.shows(page, "Wisdom save against DC 14; the foe is frightened; range 30 feet", ".is-proposed")
        self.picture(page, "mended")
        self.fits(page)
        fold.locator("[aria-label^='Keep: ']").click()
        self.told(page, "Kept. It counts once you save.")
        self.press(page, "Save changes")
        self.came(lambda: [(e["name"], e.get("save", {}).get("dc")) for e in self.disk("homebrew", "bell-lamp")["features"][0]["effects"]], [("Ring", 14)])

    def test_a_doubt_stands_at_its_rule(self):
        self.pretend()
        self.doubt = True
        page = self.workshop()
        plate = self.unfold(page, "Frost Plate")

        def ask():
            plate.locator("button:has-text('Ask a model')").first.click()
            page.wait_for_selector("[data-keep='ask:send']:enabled")
            self.assertIn("1 question to small:1b", page.inner_text(".hb-askbox"))
            page.click("[data-keep='ask:send']")
        ask()
        self.shows(page, "A model doubts this: It holds only without armour.", ".hb-review")
        self.assertEqual(len(self.box.asked), 1, "one power is one question")
        self.shows(page, "A model doubts 1 rule the app took.", ".hb-review")
        self.picture(page, "doubt")
        self.fits(page)
        plate.locator("button:text-is('It is right')").click()
        self.assertEqual(plate.locator(".hb-doubt").count(), 0)
        self.assertIn("AC = 14", plate.inner_text())
        self.came(lambda: [h for a in asked._here["answers"].values() for h in a["marks"].values()], ["right"])
        asked._here["answers"].clear()
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.edit_again(page)
        plate = self.unfold(page, "Frost Plate")
        ask()
        plate.locator("button:text-is('Switch it off')").click()
        self.assertEqual(plate.locator(".hb-doubt").count(), 0)
        self.press(page, "Save changes")
        self.came(lambda: self.rules()["Frost Plate"], [])

    def test_a_class_of_the_dms_own(self):
        self.pretend()
        made = {"id": "lampwright", "kind": "class", "name": "Lampwright", "ruleset": "2024", "custom": True, "about": "", "primaryAbility": "Wisdom", "hitDie": 8, "savingThrows": ["wis", "dex"], "skillChoices": "",
                "weaponProficiencies": "Simple weapons", "toolProficiencies": "None", "armorTraining": "None", "startingEquipment": "", "subclassLevel": 3, "columns": [], "casting": {"castsAs": None, "ability": None, "points": None},
                "spellList": [], "options": {}, "subclasses": [], "progression": [], "features": [{"level": 2, "name": "Slow Wick", "text": WICK, "effects": []}]}
        self.keep("homebrew", made)
        page = self.workshop(made)
        self.rest(page)
        self.shows(page, "A model proposes 1 rule.", ".hb-review")
        page.click("button:text-is('Look at the first')")
        self.assertEqual(self.focused(page), "Keep: +2 to Initiative")
        page.keyboard.press("Enter")
        self.assertEqual(page.locator("button:text-is('Measure it again')").count(), 0)
        self.press(page, "Save", ".hb-review")
        self.came(lambda: self.rules("lampwright"), {"Slow Wick": ["initiative_bonus"]})
        self.assertNotIn('"_', json.dumps(self.disk("homebrew", "lampwright")))
        self.assertEqual(page.crashed, [])


class HowItGoes(Asking):
    def test_with_nobody_to_ask_the_press_says_what_is_missing(self):
        page = self.workshop()
        page.click(".hb-review button:text-is('Ask a model about the rest')")
        self.shows(page, "Settings", ".hb-askbox")
        self.assertEqual(page.locator("[data-keep='ask:send']").count(), 0)
        self.picture(page, "nobody")
        self.fits(page)
        # One is started meanwhile.
        self.pretend()
        page.click("[data-keep='ask:again']")
        page.wait_for_selector("[data-keep='ask:send']:enabled")
        page.click("[data-keep='ask:no']")
        self.assertEqual(self.focused(page), "Ask a model about the rest of Cold Lamp")
        lots.connectors._ollama_kept.clear()
        self.assertEqual(self.box.asked, [])
        self.assertEqual(page.crashed, [])

    def test_the_way_to_settings(self):
        self.give("anthropic")
        page = self.workshop()
        page.click(".hb-review button:text-is('Ask a model about the rest')")
        self.shows(page, "homebrew", ".hb-askbox [role=alert]")
        page.click("[data-keep='ask:settings']")
        self.shows(page, "Let a service read parts of my books and the text of my homebrew", "main")

    def test_a_service_is_named_with_its_price_and_what_leaves(self):
        self.give("anthropic")
        self.switch()
        page = self.workshop()
        self.rest(page, send=False)
        said = page.inner_text(".hb-askbox")
        self.assertRegex(said, r"3 questions, one for each power, to Anthropic \(.*\)\. It costs about [\d.$]+( cents?)?, and about [\d.$]+( cents?)? at the most\.")
        for part in ("The text of these powers leaves this computer.", "Send 3 questions to Anthropic"):
            self.assertIn(part, said)
        self.picture(page, "terms-away")
        self.assertEqual(self.streamed(), [])
        # The limit is reached between the terms and the press.
        self.spent_before(99.99)
        page.click("[data-keep='ask:send']")
        self.until(page, "() => document.querySelector('.hb-askbox [role=alert]')")
        self.assertEqual(self.streamed(), [])
        self.assertEqual(page.locator("[data-keep='ask:settings']").count(), 1)

    def test_the_limit_is_said_before_the_press(self):
        self.give("anthropic")
        self.switch()
        self.spent_before(99.99)
        page = self.workshop()
        page.click(".hb-review button:text-is('Ask a model about the rest')")
        self.until(page, "() => document.querySelector('.hb-askbox [role=alert]')")
        self.assertEqual(page.locator("[data-keep='ask:send']").count(), 0)
        self.assertEqual(page.locator("[data-keep='ask:settings']").count(), 1)
        self.assertEqual(self.streamed(), [])

    def test_what_another_page_asked_is_not_asked_again(self):
        self.pretend()
        page = self.workshop()
        self.rest(page, send=False)
        self.assertIn("Ask 3 questions", page.inner_text(".hb-askbox"))
        key = page.evaluate("""async () => (await (await import('/homebrew/ask-rules.js')).keysOf((await import('/core/store.js')).getState().homebrew[0]))[1]""")
        asked.keep(key, {"rules": [], "doubts": [], "words_only": True}, {"service": "ollama", "model": "small:1b"})
        page.click("[data-keep='ask:send']")
        self.shows(page, "1 of these was answered meanwhile", ".hb-askbox")
        self.shows(page, "Ask 2 questions", ".hb-askbox")
        self.assertEqual(self.box.asked, [])
        # The focus stands in the box, also after the workshop was drawn anew.
        self.assertTrue(page.evaluate("() => Boolean(document.activeElement.closest('.hb-askbox'))"))
        page.click("[data-keep='ask:send']")
        self.shows(page, "A model proposes 2 rules.", ".hb-review")
        self.assertEqual(len(self.box.asked), 2)
        # Opened again at a power that was asked: that is said.
        self.unfold(page, "Lamp Calls").locator("button:text-is('Ask a model again')").click()
        self.shows(page, "A model was asked about it before.", ".hb-askbox:not(.is-over)")
        self.assertEqual(page.crashed, [])

    def test_the_same_words_twice_are_one_question(self):
        self.pretend()
        page = self.workshop(lamp("Twin Lamp", (("Slow Wick", WICK), ("Slow Wick", WICK), ("Tide Sense", TIDE))))
        self.rest(page, send=False)
        self.shows(page, "Of these 3 powers some have the very same words. Those are asked about once.", ".hb-askbox")
        self.shows(page, "Ask 2 questions", ".hb-askbox")

    def test_what_was_said_goes_with_the_subclass(self):
        self.pretend()
        page = self.workshop(lamp(), lamp("Other Lamp", (("Slow Wick", WICK),)))
        self.rest(page)
        self.shows(page, "A model proposes 3 rules.", ".hb-review")
        self.assertEqual(len(asked._here["answers"]), 3)
        self.press(page, "Discard")
        page.evaluate("() => { window.confirm = () => true; }")
        page.locator(".hb-row", has_text="Cold Lamp").locator("button:text-is('Remove')").first.click()
        self.came(lambda: len(asked._here["answers"]), 1)      # the other one has the same power still

    def test_it_is_stopped_at_once_and_goes_on_without_the_page(self):
        self.pretend()

        def says(n, body):
            self.box.silent = len(self.box.asked) >= 2
            return self.says(n, body)
        self.box.says = says
        page = self.workshop()
        self.rest(page)
        self.shows(page, "1 of 3 answered", ".hb-askbox")
        self.picture(page, "at-work")
        self.fits(page)
        # Loaded again: the bench is empty, and the work is at the head of the workshop.
        page.reload()
        page.wait_for_selector(".hb-drop")
        self.shows(page, "1 of 3 answered", "[data-ask='top']")
        self.assertEqual(page.locator(".hb-review").count(), 0)
        page.click("[data-keep='ask:stop']")
        self.until(page, "() => !document.querySelector('.hb-askbox')")
        self.box.silent = False
        self.assertEqual((self.ended()["how"], len(self.box.asked)), ("stopped", 2))
        page.click("button[aria-label='Edit Cold Lamp']")
        self.shows(page, "A model proposes 1 rule.", ".hb-review")
        self.shows(page, "2 powers have words the app could not read", ".hb-review")
        self.assertEqual(page.crashed, [])

    def test_stop_beside_the_bench_says_where_it_ended(self):
        self.pretend()

        def says(n, body):
            self.box.silent = len(self.box.asked) >= 2
            return self.says(n, body)
        self.box.says = says
        page = self.workshop()
        self.rest(page)
        self.shows(page, "1 of 3 answered", ".hb-review")
        page.click("[data-keep='ask:stop']")
        self.shows(page, "Stopped after 1 of 3.", ".hb-review")
        self.box.silent = False
        self.shows(page, "A model proposes 1 rule.", ".hb-review")
        page.click("[data-keep='ask:close']")
        self.until(page, "() => !document.querySelector('.hb-askbox')")

    def test_one_that_fails_does_not_end_the_rest(self):
        self.pretend()
        self.box.says = lambda n, body: "What a fine lamp!" if len(self.box.asked) == 1 else self.says(n, body)
        page = self.workshop()
        self.rest(page)
        self.shows(page, "The model has answered 2 of 3 questions. 1 answer could not be used", ".hb-review")
        self.shows(page, "A model proposes 2 rules.", ".hb-review")
        self.shows(page, "1 power has words the app could not read", ".hb-review")

    def test_a_player_sees_nothing_of_it(self):
        self.keep("homebrew", lamp())
        page = self.page(role="player", last="kim")
        page.goto(f"{self.base}/#now")
        page.wait_for_selector("main button:visible")
        got = page.evaluate("""async (brew) => { const u = await import('/homebrew/ask-ui.js'); const { suggestAll } = await import('/homebrew/mapping.js');
          const b = { ...suggestAll(brew), _uid: 'x' }; b.features.forEach((f) => { f._asked = { proposals: [{ id: 'aaaaaaa' }], doubts: [{ at: 0 }], refused: [], key: 'aaaaaaa' }; });
          const f = b.features[1];
          return [u.askRest(b, () => 'x'), u.askFeature(b, f, 1, 'x'), u.askList([b]), u.atWork(), u.saysOf(b), u.chipOf(f), u.proposals(b, f, 'x', {}).length, u.doubts(b, f, 0, 'x', '').length]; }""", lamp())
        self.assertEqual(got, [None] * 6 + [0, 0])
        self.assertEqual(self.box.asked, [])


THIN = ("Thin Lamp", (("Slow Wick", WICK), ("Old Oath", OATH), ("Tide Sense", TIDE)))
BARE = ("Bare Lamp", (("Lamp Calls", CALLS), ("Old Oath", OATH)))


class InBalanceAll(Asking):
    def test_all_that_were_hardly_measured_are_asked_about_at_one_press(self):
        self.pretend()
        page = self.workshop(lamp("Full Lamp", (("Frost Plate", PLATE),)), lamp(*THIN), lamp(*BARE), edit=False)
        self.all_in(page, "your homebrew")
        self.shows(page, "Too little of 2 subclasses could be measured. 3 of their powers have words the app could not read", ".hb-balance")
        self.assertEqual(self.box.asked, [])
        page.click(".hb-balance button:text-is('Ask a model about the rest')")
        page.wait_for_selector("[data-keep='ask:send']:enabled")
        self.picture(page, "balance-terms")
        self.fits(page)
        page.click("[data-keep='ask:send']")
        self.shows(page, "A model proposes something for 2 subclasses.", ".hb-balance")
        self.assertEqual(len(self.box.asked), 3)
        self.assertIn("A model proposes 1 rule.", self.section(page, "Cannot be measured"))
        self.assertEqual({k: v for k, v in self.rules("thin-lamp").items() if v}, {}, "nothing is kept from the list")
        self.picture(page, "balance-after")
        self.fits(page)
        page.click("button[aria-label='Open and look: Thin Lamp']")
        page.wait_for_selector(".hb-review")
        self.assertEqual(self.focused(page), "Keep: +2 to Initiative")
        page.keyboard.press("Enter")
        self.press(page, "Save changes")
        self.came(lambda: self.rules("thin-lamp")["Slow Wick"], ["initiative_bonus"])
        self.shows(page, "It was saved with other rules since.", ".hb-balance")
        self.picture(page, "balance-newer")
        page.click("button[aria-label='Measure it again: Thin Lamp']")
        self.done(page)
        self.until(page, "() => !document.querySelector('.hb-balance').innerText.includes('saved with other rules since')")
        self.assertEqual(page.locator("[aria-label='Measure it again: Thin Lamp']").count(), 0)
        self.until(page, "() => document.querySelectorAll('.hb-balance .hb-row').length === 3")      # it takes its own place in the list
        self.assertEqual(page.crashed, [])

    def test_one_of_a_book_is_opened_and_looked_over(self):
        self.pretend()
        plain = balance.sub("Thin Lamp", "fighter", *({"id": f"p{i}", "level": 3, "name": n, "text": t, "mappingStatus": "unmapped", "effects": []} for i, (n, t) in enumerate(THIN[1])))
        page = self.workshop(lamp("Full Lamp", (("Frost Plate", PLATE),)), books={"Lamp Almanac": balance.book_of(plain, balance.sub("Hot Lamp", "fighter", balance.plate(14)), name="Lamp Almanac")}, edit=False)
        self.library(page)
        self.all_in(page, "Lamp Almanac")
        page.click(".hb-balance button:text-is('Ask a model about the rest')")
        page.wait_for_selector("[data-keep='ask:send']:enabled")
        page.click("[data-keep='ask:send']")
        page.wait_for_selector("button[aria-label='Open and look: Thin Lamp']:visible")      # its fold opens by itself
        page.click("button[aria-label='Open and look: Thin Lamp']")
        self.assertEqual(self.focused(page), "Keep: +2 to Initiative")
        page.keyboard.press("Enter")
        self.press(page, "Save to library")
        self.came(self.homebrew, ["full-lamp", "thin-lamp"])
        self.came(lambda: self.rules("thin-lamp")["Slow Wick"], ["initiative_bonus"])
        self.shows(page, "It was saved with other rules since.", ".hb-balance")

    def test_it_never_begins_by_itself(self):
        self.pretend()
        page = self.workshop(lamp(*THIN), edit=False)
        self.drop_page(page)
        page.wait_for_timeout(800)
        self.assertEqual(self.box.asked, [])
        self.assertIsNone(lots._now)


