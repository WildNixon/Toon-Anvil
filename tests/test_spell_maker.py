"""World, "Spells", in a browser: a spell is made, cast, changed, hidden, named
otherwise, packed and removed. The rules behind it are in test_spell_craft.py.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests import test_asks as asks
from tests import test_words as words
from tests.doors import cast, hero_page
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

STORM = {"id": "brass-storm", "name": "Brass Storm", "level": 1, "school": "Evocation", "classes": ["Wizard"], "castingTime": "Action", "range": "60 feet",
         "components": "V, S", "material": None, "duration": "Instantaneous", "concentration": False, "ritual": False, "text": "Hot brass falls.",
         "higherLevel": None, "cantripUpgrade": None, "source": None, "custom": True,
         "how": {"save": "dex", "half": True, "damage": [{"dice": "3d1", "type": "fire"}]}}
STORM["how"]["damage"][0]["dice"] = "3d6"
COAT = {**STORM, "id": "oak-coat", "name": "Oak Coat", "duration": "1 hour", "text": "Bark covers a friend.",
        "how": {"lays": {"who": "friend", "ends": "spell", "time": {"minutes": 60}, "says": "+2 AC.", "rules": [{"type": "ac_bonus", "value": 2}]}}}
MOSS = {"id": "circle-of-moss", "name": "Circle of Moss", "kind": "subclass", "parentClass": "wizard", "features": [
    {"name": "Moss Spells", "level": 3, "effects": [{"type": "always_prepared_spells", "byLevel": {"3": ["Moss Bed", "Old Fire"]}}]}]}


class Maker(Screens):
    def spells(self):
        page = self.open("dm-world", role="dm")
        page.click("button:text-is('Spells')")
        page.wait_for_selector(".spell-make")
        return page

    def wizard(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "wizard", "subclass": None, "level": 3}],
                                 "spells": {"known": [], "prepared": ["brass-storm"]}, **more})

    def files(self):
        return sorted(p.stem for p in (self.sandbox.data / "custom-spells").glob("*.json"))


class Making(Maker):
    def test_a_spell_is_made_by_hand_and_cast(self):
        page = self.spells()
        box = page.locator(".spell-make")
        put = box.locator("[data-put]")
        self.assertTrue(put.is_disabled())
        box.locator("[aria-label='Its name']").fill("Brass Storm")
        self.shows(page, "stop it from being kept", ".spell-make")
        box.locator("[aria-label='School']").select_option("Evocation")
        box.locator("label:has-text('Wizard') input").check()
        box.locator("[aria-label='What the players read']").fill("Hot brass falls.")
        box.locator("[aria-label='How it lands']").select_option("save")
        box.locator("[aria-label='Damage dice']").press_sequentially("3d6")
        self.assertEqual(box.locator("[aria-label='Damage dice']").input_value(), "3d6")
        box.locator("[aria-label='Damage type']").select_option("fire")
        self.shows(page, "makes a Dexterity save", "[data-does]")
        self.assertIsNone(put.get_attribute("disabled"))
        put.click()
        self.told(page, "Brass Storm is kept")
        self.shows(page, "Your spells (1)")
        rec = self.disk("custom-spells", "brass-storm")
        self.assertEqual(rec["how"], STORM["how"])
        self.assertEqual({k: rec[k] for k in STORM}, STORM)
        self.wizard()
        sheet = self.open("sheet")
        hero_page(sheet, "spells")
        cast(sheet, "Brass Storm")
        self.until(sheet, "() => window.said.some((t) => t.includes('Brass Storm'))")
        self.came(lambda: (self.disk("characters", "kim").get("slotState") or {}).get("1"), 1)
        self.assertEqual(sheet.crashed, [])

    def test_pasted_words_fill_the_form_and_ask_to_be_looked_over(self):
        page = self.spells()
        page.click("summary:has-text('Paste its words')")
        page.fill("[aria-label='The words of the spell']", "Copper Rain\nLevel 3 Evocation (Wizard)\nCasting Time: Action\nRange: 120 feet\nComponents: V, S\n"
                  "Duration: Instantaneous\n\nEach creature in a 20-foot-radius Sphere makes a Dexterity saving throw, taking 7d6 Fire damage on a failed save or half as much damage on a successful one.")
        self.press(page, "Read the words")
        self.assertEqual(page.input_value("[aria-label='Its name']"), "Copper Rain")
        self.assertEqual(page.input_value("[aria-label='Damage dice']"), "7d6")
        self.assertGreater(page.locator(".spell-make .chip:has-text('Look this over')").count(), 3)
        self.press(page, "I have looked them all over")
        self.until(page, "() => !document.querySelector('.spell-make .chip')")
        page.click("[data-put]")
        self.told(page, "Copper Rain is kept")
        self.assertNotIn("look", self.disk("custom-spells", "copper-rain"))

    def test_one_is_copied_from_the_book_and_needs_a_name_of_its_own(self):
        page = self.spells()
        page.fill("[aria-label='Start from a spell']", "fireball")
        self.press(page, "Copy it")
        self.assertEqual(page.input_value("[aria-label='Damage dice']"), "8d6")
        page.fill("[aria-label='Its name']", "Fireball")
        self.shows(page, "The books have a spell of this name", ".spell-make")
        self.assertTrue(page.locator("[data-put]").is_disabled())
        page.fill("[aria-label='Its name']", "Blue Fireball")
        page.click("[data-put]")
        self.told(page, "Blue Fireball is kept")
        self.assertEqual(self.disk("custom-spells", "blue-fireball")["how"]["up"], {"damage": "1d6"})

    def test_a_change_that_is_lost_stays_in_the_form(self):
        self.keep("custom-spells", STORM)
        self.wizard()
        page = self.spells()
        page.click("[aria-label='Change: Brass Storm']")
        page.fill("[aria-label='Damage dice']", "4d6")
        self.cut(page)
        page.click("[data-put]")
        self.told(page, words.SILENT)
        self.assertEqual(page.input_value("[aria-label='Damage dice']"), "4d6")
        self.mend(page)
        page.click("[data-put]")
        self.told(page, "Brass Storm is changed")
        self.assertEqual(self.disk("custom-spells", "brass-storm")["how"]["damage"][0]["dice"], "4d6")

    def test_a_box_that_is_gone_does_not_stop_it(self):
        page = self.spells()
        box = page.locator(".spell-make")
        box.locator("[aria-label='Its name']").fill("Brass Storm")
        box.locator("[aria-label='School']").select_option("Evocation")
        box.locator("[aria-label='What the players read']").fill("Hot brass falls.")
        box.locator("[aria-label='How it lands']").select_option("sure")
        box.locator("[aria-label='Healing']").press_sequentially("2d8")
        box.locator("[aria-label='How it lands']").select_option("save")
        box.locator("[aria-label='Damage dice']").press_sequentially("3d6")
        self.assertEqual(box.locator("[aria-label='Healing']").count(), 0)
        self.assertFalse(page.locator("[data-put]").is_disabled())
        page.click("[data-put]")
        self.told(page, "Brass Storm is kept")
        self.assertNotIn("healing", self.disk("custom-spells", "brass-storm")["how"])

    def test_half_a_spell_is_not_thrown_away_unasked(self):
        self.keep("custom-spells", STORM)
        self.keep("custom-spells", COAT)
        self.keep("homebrew", MOSS)
        page = self.spells()
        name = "() => document.querySelector(\"[aria-label='Its name']\").value"
        page.click("[aria-label='Change: Brass Storm']")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\").value === 'Brass Storm'")
        page.click("[aria-label='Change: Oak Coat']")     # nothing was typed: no question
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\").value === 'Oak Coat'")
        self.press(page, "Leave it as it was")
        page.fill("[aria-label='Its name']", "Half Typed")
        for press in ("Change: Oak Coat", "Copy: Oak Coat", "Make it: Moss Bed"):
            page.click(f"[aria-label='{press}']")
            self.shows(page, "Half Typed is not kept yet", "body")
            self.press(page, "Stay with it")
            self.assertEqual(page.evaluate(name), "Half Typed")
        page.keyboard.press("Control+k")
        page.fill("input[aria-label='Find anything']", "Zzyx Lantern")
        page.click("button:has-text('Make a spell called \"Zzyx Lantern\"')")
        self.shows(page, "Half Typed is not kept yet", "body")
        self.press(page, "Go on without it")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\")?.value === 'Zzyx Lantern'")
        self.assertEqual(page.crashed, [])

    def test_a_copy_has_the_half_and_the_price(self):
        page = self.spells()
        page.fill("[aria-label='Start from a spell']", "thunderwave")
        self.press(page, "Copy it")
        self.shows(page, "a made one half", "[data-does]")
        page.fill("[aria-label='Start from a spell']", "revivify")
        self.press(page, "Copy it")
        self.until(page, "() => document.querySelector(\"[aria-label='Its price in gold pieces, if the spell names one']\")?.value === '300'")


WARD = {"id": "salt-ward", "name": "Salt Ward", "level": 3, "school": "Abjuration", "classes": ["Cleric", "Ranger"], "castingTime": "Action", "range": "60 feet",
        "components": "V, S, M", "material": "a pinch of grey salt", "duration": "Concentration, up to 1 minute", "concentration": True, "ritual": False,
        "text": "Each creature in a 20-foot-radius Sphere makes a Constitution saving throw, taking 4d8 Cold damage on a failed save or half as much damage on a successful one.",
        "higherLevel": "The damage increases by 1d8 for each spell slot level above 3.", "cantripUpgrade": None, "source": "weir"}


def block(record, **more):
    return {"title": record["name"], "text": record["text"], "page": 7, "chars": len(record["text"]), "kind": "spell", "record": record, "missing": [], **more}


BOOK = [block(WARD, missing=["classes"]), block({**WARD, "id": "fireball", "name": "Fireball"}), block({**WARD, "id": "reed-song", "name": "Reed Song", "school": "Chronurgy"}),
        block({**WARD, "id": "moss-bed", "name": "Moss Bed", "level": 1, "duration": "Instantaneous", "concentration": False, "text": "Moss grows where you point.", "higherLevel": None})]


class Strength(Maker):
    """The measure of homebrew/spell-power.js under the card, and the one question only it asks."""

    def storm(self, page, level="1"):
        box = page.locator(".spell-make")
        box.locator("[aria-label='Its name']").fill("Brass Storm")
        box.locator("[aria-label='Level']").select_option(level)
        box.locator("[aria-label='School']").select_option("Evocation")
        box.locator("[aria-label='What the players read']").fill("Hot brass falls.")
        box.locator("[aria-label='How it lands']").select_option("save")
        box.locator("[aria-label='Damage dice']").press_sequentially("8d6")
        box.locator("[aria-label='Damage type']").select_option("fire")
        return box

    def test_it_says_how_strong_it_is_and_stops_nothing(self):
        page = self.spells()
        self.assertEqual(page.locator(".spell-power").count(), 0)
        box = self.storm(page)
        self.shows(page, "How strong it is: Plays like level", ".spell-power")
        said = page.locator(".spell-power").inner_text()
        self.assertIn("You set it to 1.", said)
        self.assertRegex(said, r"To play like level 1 it would roll about \dd6")
        self.assertEqual(page.locator(".spell-power").get_attribute("data-power"), "over")
        self.assertIsNone(box.locator("[data-put]").get_attribute("disabled"))
        # Numbers nobody read out of words need no warning.
        self.assertNotIn("read out of the words by a machine", said)
        self.assertEqual(page.crashed, [])

    def test_whether_it_comes_again_is_asked_of_what_lasts_and_kept(self):
        page = self.spells()
        box = self.storm(page, "3")
        ask = "[aria-label='Does the damage come again on later turns?']"
        self.assertEqual(box.locator(ask).count(), 0)                       # over at once: it comes once
        box.locator("[aria-label='Duration']").select_option("minutes")
        self.assertEqual(box.locator(ask).input_value(), "")
        before = page.locator(".spell-power").inner_text()
        self.assertNotIn("comes again", before)
        box.locator(ask).select_option("yes")
        self.shows(page, "The damage comes again on later turns", ".spell-power")
        box.locator("[data-put]").click()
        self.told(page, "Brass Storm is kept")
        self.assertIs(self.disk("custom-spells", "brass-storm")["how"]["again"], True)
        self.press(page, "Change")
        self.assertEqual(page.locator(f".spell-make {ask}").input_value(), "yes")
        page.locator(f".spell-make {ask}").select_option("")
        page.click("[data-put]")
        self.told(page, "Brass Storm is changed")
        self.assertNotIn("again", self.disk("custom-spells", "brass-storm")["how"])

    def test_all_of_them_stand_beside_the_books(self):
        self.keep("custom-spells", STORM)
        self.keep("custom-spells", {**STORM, "id": "big-storm", "name": "Big Storm", "level": 1, "how": {**STORM["how"], "damage": [{"dice": "20d8", "type": "lightning"}]}})
        page = self.spells()
        fold = page.locator("[data-keep='spells:beside']")
        fold.locator("> summary").click()
        over = fold.locator("[data-group='over']").inner_text()
        self.assertIn("Big Storm", over)
        said = fold.inner_text()
        self.assertIn("2 of 2 could be measured", said)
        self.assertEqual(sorted(fold.locator("li strong").all_inner_texts()), ["Big Storm", "Brass Storm"], "the book's are the measure, and are not judged")
        page.click("[aria-label='Look at it: Big Storm']")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\").value === 'Big Storm'")
        self.assertEqual(page.crashed, [])

    def test_what_a_machine_read_is_to_be_looked_over_first(self):
        page = self.spells()
        page.click("summary:has-text('Paste its words')")
        page.fill("[aria-label='The words of the spell']", "Copper Rain\nLevel 3 Evocation (Wizard)\nCasting Time: Action\nRange: 120 feet\nComponents: V, S\n"
                  "Duration: Instantaneous\n\nEach creature in a 20-foot-radius Sphere makes a Dexterity saving throw, taking 7d6 Fire damage on a failed save or half as much damage on a successful one.")
        self.press(page, "Read the words")
        self.shows(page, "Some numbers were read out of the words by a machine. Look them over before you change a spell.", ".spell-power")
        self.press(page, "I have looked them all over")
        self.until(page, "() => !/by a machine/.test(document.querySelector('.spell-power').innerText)")


class OutOfABook(Maker):
    """The spells a reader of PDFs found: one into the maker from its own record, and all of them kept at one press (LIB-25)."""

    def workshop(self):
        page = self.page(role="dm", last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.route("**/api/library*", lambda r: r.fulfill(json={
            "inboxDir": "inbox", "accepts": [".pdf"], "inbox": [], "corpus": [], "justSplit": [], "news": "run-1", "reading": [],
            "documents": [{"document": "weir", "contents": {"spell": len(BOOK)}, "subclasses": [],
                           "other": {"spell": [{"title": b["title"], "chars": b["chars"], "page": b["page"]} for b in BOOK]}}]}))
        page.route("**/library/extracted/weir/spell.json", lambda r: r.fulfill(json=BOOK))
        page.goto(f"{self.base}/#dm-setup")
        page.wait_for_selector(".hb-drop")
        page.evaluate("""() => { window.said = []; new MutationObserver(() => { const t = document.querySelector('#toast');
          if (t && !t.hidden) window.said.push(t.innerText.trim()); }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        self.press(page, "Open library")
        page.click(".hb-library span:text-is('weir')")
        self.shows(page, "Spells (4)", ".hb-library")
        return page

    def test_all_spells_of_a_book_are_kept_at_one_press(self):
        self.keep("custom-spells", {**WARD, "id": "moss-bed", "name": "Moss Bed", "text": "Mine says this.", "custom": True})
        page = self.workshop()
        self.assertEqual(self.files(), ["moss-bed"])
        page.click("button:text-is('Keep all 4 spells')")
        self.shows(page, "1 spell kept.", ".hb-library")
        said = page.locator(".hb-library").inner_text()
        self.assertIn("1 spell is here already and stayed as it is: Moss Bed.", said)
        self.assertIn("Fireball: The books have a spell of this name.", said)
        self.assertIn("Reed Song: Choose its school.", said)
        self.assertEqual(self.files(), ["moss-bed", "salt-ward"])
        kept = self.disk("custom-spells", "salt-ward")
        self.assertEqual((kept["classes"], kept["material"], kept["source"], kept["custom"]), (["Cleric", "Ranger"], "a pinch of grey salt", "weir, page 7", True))
        self.assertNotIn("how", kept)
        self.assertEqual(self.disk("custom-spells", "moss-bed")["text"], "Mine says this.")
        # A second press takes nothing twice.
        page.click("button:text-is('Keep all 4 spells')")
        self.shows(page, "No spell was kept.", ".hb-library")
        self.assertEqual(self.files(), ["moss-bed", "salt-ward"])
        self.assertEqual(page.crashed, [])

    def test_one_goes_into_the_maker_as_the_reader_took_it(self):
        page = self.workshop()
        page.click("button[aria-label='Open Salt Ward in the spell maker']")
        page.wait_for_selector(".spell-make")
        box = page.locator(".spell-make")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\")?.value === 'Salt Ward'")
        self.assertEqual((box.locator("[aria-label='Level']").input_value(), box.locator("[aria-label='School']").input_value(), box.locator("[aria-label='The material']").input_value()),
                         ("3", "Abjuration", "a pinch of grey salt"))
        self.assertTrue(box.locator("label:has-text('Cleric') input").is_checked() and box.locator("label:has-text('Ranger') input").is_checked())
        # How it works stands on no page: it is read from the words, and marked.
        self.assertEqual((box.locator("[aria-label='Damage dice']").input_value(), box.locator("[aria-label='Which save']").input_value()), ("4d8", "con"))
        marked = page.eval_on_selector_all(".spell-make fieldset:has(.chip.warn)", "(all) => all.map((f) => f.dataset.part)")
        self.assertEqual(sorted(marked), ["classes", "how", "up"])
        self.shows(page, "read out of the words by a machine", ".spell-power")
        self.assertEqual(self.files(), [])                                   # nothing is kept until it is pressed
        self.press(page, "I have looked them all over")
        page.click("[data-put]")
        self.told(page, "Salt Ward is kept")
        self.assertEqual(self.disk("custom-spells", "salt-ward")["how"]["damage"], [{"dice": "4d8", "type": "cold"}])


    def test_one_that_was_kept_already_is_opened_for_change(self):
        """After "Keep all" a spell has no workings yet: the same press says how it works, and it can be kept."""
        page = self.workshop()
        page.click("button:text-is('Keep all 4 spells')")
        self.shows(page, "2 spells kept.", ".hb-library")
        self.assertNotIn("how", self.disk("custom-spells", "salt-ward"))
        page.click("button[aria-label='Open Salt Ward in the spell maker']")
        page.wait_for_selector(".spell-make")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\")?.value === 'Salt Ward'")
        self.shows(page, "Change Salt Ward", ".spell-make")
        self.assertNotIn("You have a spell of this name already.", page.locator(".spell-make").inner_text())
        self.press(page, "I have looked them all over")
        page.click("[data-put]")
        self.told(page, "Salt Ward is changed")
        self.assertEqual(self.disk("custom-spells", "salt-ward")["how"]["damage"], [{"dice": "4d8", "type": "cold"}])
        self.assertEqual(self.files(), sorted(self.files()))
        self.assertEqual(page.crashed, [])


class Shelf(Maker):
    def test_find_offers_to_make_it(self):
        page = self.open("dm-world", role="dm")
        page.keyboard.press("Control+k")
        page.fill("input[aria-label='Find anything']", "Zzyx Lantern")
        page.click("button:has-text('Make a spell called \"Zzyx Lantern\"')")
        page.wait_for_selector(".spell-make")
        self.until(page, "() => document.querySelector(\"[aria-label='Its name']\")?.value === 'Zzyx Lantern'")
        self.assertEqual(page.crashed, [])

    def test_what_is_missing_is_named_otherwise_and_the_sheet_has_it(self):
        self.keep("homebrew", MOSS)
        self.wizard(classes=[{"class": "wizard", "subclass": "circle-of-moss", "level": 3}])
        page = self.spells()
        self.shows(page, "Missing spells (2)")
        self.shows(page, "Named by Circle of Moss.")
        page.click("[aria-label='It is called ...: Old Fire']")
        page.fill("[aria-label='The spell it is']", "burning hands")
        self.press(page, "That is the one")
        self.told(page, "Old Fire is Burning Hands from now on")
        self.shows(page, "Missing spells (1)")
        self.assertEqual(self.disk("custom-spells", "called-old-fire")["sameAs"], "Burning Hands")
        page.click("[aria-label='Make it: Moss Bed']")
        self.assertEqual(page.input_value("[aria-label='Its name']"), "Moss Bed")
        sheet = self.open("sheet")
        hero_page(sheet, "spells")
        self.until(sheet, "() => [...document.querySelectorAll('.spell')].some((s) => s.innerText.includes('Burning Hands'))")
        self.assertNotIn("Old Fire", sheet.inner_text("main"))
        self.assertEqual(self.disk("homebrew", "circle-of-moss"), MOSS)

    def test_what_is_missing_is_left_out_for_good_and_asked_for_again(self):
        self.keep("homebrew", MOSS)
        self.wizard(classes=[{"class": "wizard", "subclass": "circle-of-moss", "level": 3}])
        page = self.spells()
        page.click("[aria-label='Leave it out: Old Fire']")
        self.told(page, "Old Fire is left out. No feature waits for it any more")
        self.shows(page, "Missing spells (1)")
        self.assertIs(self.disk("custom-spells", "called-old-fire")["leftOut"], True)
        self.shows(page, "Left out for good", "section[aria-label='Your spells']")
        page.click("[aria-label='Leave it out: Moss Bed']")
        self.shows(page, "No spell is missing. 2 are left out, see below.", "section[aria-label='Missing spells']")
        page.click("[aria-label='Ask for it again: Moss Bed']")
        self.shows(page, "Missing spells (1)")
        self.assertNotIn("Old Fire is Old Fire", page.inner_text("main"))
        sheet = self.open("sheet")
        hero_page(sheet, "spells")
        self.until(sheet, """async () => { const { getState } = await import('/core/store.js');
          return getState().derived?.grantedSpells.map((x) => x.name).join() === 'Moss Bed'; }""")
        self.assertEqual(sheet.crashed, [])
        self.assertEqual(self.disk("homebrew", "circle-of-moss"), MOSS)
        page.click("[aria-label='Ask for it again: Old Fire']")
        self.shows(page, "Missing spells (2)")
        self.assertEqual(self.files(), [])

    def test_a_name_and_back_again(self):
        """Renamed, and renamed back: no name is left that leads to itself, and a sheet that is open comes to rest."""
        self.keep("homebrew", MOSS)
        self.keep("custom-spells", {**STORM, "id": "moss-bed", "name": "Moss Bed"})
        self.wizard(classes=[{"class": "wizard", "subclass": "circle-of-moss", "level": 3}])
        page = self.spells()
        for was, now in (("Moss Bed", "Moss Mat"), ("Moss Mat", "Moss Bed")):
            page.click(f"[aria-label='Change: {was}']")
            page.fill("[aria-label='Its name']", now)
            page.click("[data-put]")
            self.told(page, f"{now} is changed")
            self.shows(page, now, "[data-spell='moss-bed']")
            if now == "Moss Mat":
                self.assertEqual(self.disk("custom-spells", "called-moss-bed")["sameAs"], "Moss Mat")
        self.assertEqual(self.files(), ["moss-bed"])
        # One that is there from before does no harm either.
        self.keep("custom-spells", {"id": "called-moss-bed", "name": "Moss Bed", "sameAs": "Moss Bed", "custom": True})
        sheet = self.open("sheet")
        hero_page(sheet, "spells")
        self.until(sheet, "() => [...document.querySelectorAll('.spell')].some((s) => s.innerText.includes('Moss Bed'))")
        sheet.wait_for_timeout(1000)
        asked = []
        sheet.on("request", lambda r: asked.append(r.url) if "custom-spells" in r.url else None)
        sheet.wait_for_timeout(2000)
        self.assertLess(len(asked), 5)

    def test_a_name_that_is_corrected_reaches_a_sheet_that_is_open(self):
        self.keep("homebrew", MOSS)
        self.keep("custom-spells", {"id": "called-old-fire", "name": "Old Fire", "sameAs": "Fireball", "custom": True})
        self.wizard(classes=[{"class": "wizard", "subclass": "circle-of-moss", "level": 3}])
        has = "() => [...document.querySelectorAll('.spell')].some((s) => s.innerText.includes('%s'))"
        sheet = self.open("sheet")
        hero_page(sheet, "spells")
        self.until(sheet, has % "Fireball")
        page = self.spells()
        page.click("[aria-label='Forget this name: Old Fire']")
        page.click("[aria-label='It is called ...: Old Fire']")
        page.fill("[aria-label='The spell it is']", "burning hands")
        self.press(page, "That is the one")
        self.told(page, "Old Fire is Burning Hands from now on")
        self.until(sheet, has % "Burning Hands")
        self.assertFalse(sheet.evaluate(has % "Fireball"))
        # A spell that has the name by itself comes first, and the page says so.
        page.fill("[aria-label='Its name']", "Old Fire")
        self.shows(page, "Old Fire is another name for Burning Hands now.", ".spell-make")
        page.locator("[aria-label='School']").select_option("Evocation")
        page.fill("[aria-label='What the players read']", "An old one.")
        page.locator("[aria-label='How it lands']").select_option("words")
        page.click("[data-put]")
        self.told(page, "is no longer another name for Burning Hands")
        self.assertEqual(self.files(), ["old-fire"])
        self.until(sheet, has % "Old Fire")

    def test_a_pack_does_not_hide_a_spell_a_hero_has(self):
        self.keep("custom-spells", STORM)
        self.wizard()
        page = self.spells()
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pack.json"
            file.write_text(json.dumps([{**STORM, "text": "The file says this.", "dmOnly": True}, {**COAT, "dmOnly": True}]), encoding="utf-8")
            page.set_input_files("[aria-label='A file of spells']", str(file))
            self.shows(page, "Yours they can see, and that stays so.", ".spell-pack")
        self.shows(page, "The players do not see it until you show it to them.", ".spell-pack")
        page.locator(".spell-pack label:has-text('Brass Storm') input").check()
        page.click("[data-take]")
        self.told(page, "2 spells kept")
        rec = self.disk("custom-spells", "brass-storm")
        self.assertEqual((rec["text"], "dmOnly" in rec), ("The file says this.", False))
        self.assertTrue(self.disk("custom-spells", "oak-coat")["dmOnly"])

    def test_one_is_kept_from_the_players_until_it_is_shown(self):
        """That the server keeps it is in test_spell_craft.AtTheTable."""
        self.keep("custom-spells", {**STORM, "dmOnly": True})
        page = self.spells()
        self.shows(page, "The players do not see it.")
        page.click("[aria-label='Show it to the players: Brass Storm']")
        self.told(page, "can read and choose Brass Storm now")
        self.assertNotIn("dmOnly", self.disk("custom-spells", "brass-storm"))

    def test_one_a_hero_has_is_not_hidden_and_not_removed_unasked(self):
        self.keep("custom-spells", STORM)
        self.wizard()
        page = self.spells()
        page.click("[aria-label='Change: Brass Storm']")
        page.locator("label:has-text('Keep it from the players') input").check()
        page.click("[data-put]")
        self.told(page, "Kim Ironhand has this spell")
        self.assertNotIn("dmOnly", self.disk("custom-spells", "brass-storm"))
        page.click("[aria-label='Remove: Brass Storm']")
        self.shows(page, "Kim Ironhand has it.", "body")
        self.press(page, "Leave it")
        self.assertEqual(self.files(), ["brass-storm"])
        page.click("[aria-label='Remove: Brass Storm']")
        self.press(page, "Remove it")
        self.told(page, "Brass Storm is removed")
        self.assertEqual(self.files(), [])

    def test_what_comes_out_with_a_removal_is_said_first(self):
        """Gone, it is no secret any more: the class that names it is sent to the players with its name."""
        self.keep("custom-spells", {**STORM, "dmOnly": True})
        self.keep("custom-spells", {"id": "called-old-fire", "name": "Old Fire", "sameAs": "Brass Storm", "dmOnly": True, "custom": True})
        self.keep("homebrew", {**MOSS, "spellTable": {"byLevel": {"5": ["Brass Storm"]}}})
        page = self.spells()
        for press, stay in (("Forget this name: Old Fire", "called-old-fire"), ("Remove: Brass Storm", "brass-storm")):
            page.click(f"[aria-label='{press}']")
            self.shows(page, "Once it is gone, they can read it in Circle of Moss.", "body")
            self.press(page, "Leave it")
            self.assertIn(stay, self.files())
        page.click("[aria-label='Forget this name: Old Fire']")
        self.press(page, "Forget it")
        self.came(lambda: self.files(), ["brass-storm"])
        self.assertEqual(page.crashed, [])

    def test_a_pack_is_looked_at_and_writes_nothing_over(self):
        self.keep("custom-spells", {**STORM, "text": "Mine says this."})
        page = self.spells()
        self.assertFalse(page.is_visible("[aria-label='A file of spells']"), "one button opens a file, not two")
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pack.json"
            file.write_text(json.dumps([STORM, COAT, {**COAT, "id": "x", "name": "Fireball"}]), encoding="utf-8")
            page.set_input_files("[aria-label='A file of spells']", str(file))
            self.shows(page, "New here (1)", ".spell-pack")
        self.shows(page, "Write over yours: Brass Storm", ".spell-pack")
        self.shows(page, "The books have a spell of this name.", ".spell-pack")
        self.assertEqual(self.files(), ["brass-storm"])
        page.click("[data-take]")
        self.told(page, "1 spell kept")
        self.assertEqual(self.files(), ["brass-storm", "oak-coat"])
        self.assertEqual(self.disk("custom-spells", "brass-storm")["text"], "Mine says this.")
        with page.expect_download() as got:
            self.press(page, "Save mine to a file")
        out = json.loads(Path(got.value.path()).read_text(encoding="utf-8"))
        self.assertEqual(sorted(r["id"] for r in out["records"]["custom-spells"]), ["brass-storm", "oak-coat"])

    def test_it_fits_a_phone(self):
        self.keep("custom-spells", COAT)
        page = self.spells()
        page.set_viewport_size({"width": 375, "height": 800})
        page.click("[aria-label='Change: Oak Coat']")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 375)
        small = page.evaluate("""() => [...document.querySelectorAll('.spells :is(button, select, input[type=text], textarea, summary)')].filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => n.textContent || n.ariaLabel)""")
        self.assertEqual(small, [])


class InAFight(asks.Table):
    """A phone and the DM's desk with the server between them."""

    def test_the_dm_is_asked_for_its_save_and_a_friend_gets_what_it_lays(self):
        for s in (STORM, COAT):
            self.keep("custom-spells", s)
        self.keep("characters", {**self.disk("characters", "kim"), "classes": [{"class": "wizard", "subclass": None, "level": 3}],
                                 "spells": {"known": [], "prepared": ["brass-storm", "oak-coat"]}})
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        kim = self.open("sheet", token=self.kim)
        hero_page(kim, "spells")
        cast(kim, "Brass Storm")
        self.shows(dm, "Kim Ironhand cast Brass Storm: DEX save", ".cast-call")
        ask = self.story("spell_cast")[-1]["payload"]["ask"]
        self.assertEqual((ask["save"], ask["half"], ask["damage"][0]["type"]), ("dex", True, "fire"))
        cast(kim, "Oak Coat")
        # A second slot in one turn is asked about first, as with the book's spells.
        kim.locator(".action-sheet:has(.cast-asks) .sheet-act").first.click()
        kim.click(".action-sheet .give-one:has-text('Ann')")
        kim.click(".action-sheet button:text-is('Give it')")
        self.came(lambda: [e["name"] for e in self.disk("characters", "ann").get("effects") or []], ["Oak Coat"])
        self.assertEqual(kim.crashed + dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
