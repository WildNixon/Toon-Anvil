"""A character's PDF on the screens: a phone sends it, the DM answers, and the phone has the answer.

PICTURES=<folder> also leaves a picture of each step.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._flat_sheets import OSK, Sheet, framed
from tests._sheets import SHEET, sheet_pdf
from tests.test_words import Screens, setUpModule, tearDownModule   # noqa: F401  # they open and shut the browser
import handin
import pdf_guard
import serve

FILE = {"name": "ilse.pdf", "mimeType": "application/pdf", "buffer": sheet_pdf({})}


class Handing(Screens):
    def setUp(self):
        super().setUp()
        run = mock.patch.object(pdf_guard, "run", side_effect=lambda *a: {"boxes": self.sheet, "text": self.text, "pages": 1, **self.more})
        run.start()
        self.addCleanup(run.stop)
        self.sheet, self.text, self.more = {**SHEET}, "", {}
        serve._sheets_read.clear()

    def table(self):
        code = self.request("POST", "/api/table/open", {"name": "Dee", "campaignId": "c"}).body
        self.dm = code["token"]
        self.ann = self.request("POST", "/api/table/join", {"code": code["code"], "name": "Ann"}).body["token"]

    def lobby(self, role, token=None, wide=None):
        page = self.page(role=role, token=token)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        if wide:
            page.set_viewport_size(wide)
        page.goto(f"{self.base}/#lobby")
        page.wait_for_selector("main [data-rendered='lobby'] button:visible")
        return page

    def bring(self, page):
        page.set_input_files(".handin input[type=file]", FILE)
        page.wait_for_selector(".handin button:has-text('Leave it')")

    def picture(self, page, name):
        folder = os.environ.get("PICTURES")
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(300)
            page.screenshot(path=f"{folder}/{name}.png", full_page=True)

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        small = page.evaluate("""() => [...document.querySelectorAll('.handin :is(button, select, textarea, summary, input:not([type=checkbox]), .handin-tick, .handin-skills label)')]
          .filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => `${n.tagName} ${n.ariaLabel || n.innerText}`)""")
        self.assertEqual(small, [])

    def tearDown(self):
        for ctx in self.contexts:
            for page in ctx.pages:
                self.assertEqual(getattr(page, "crashed", []), [])
        super().tearDown()

    def heroes(self):
        return {p.stem for p in (self.sandbox.data / "characters").glob("*.json")}


class FromHandToHand(Handing):
    def test_a_sheet_that_breaks_the_rules_comes_back_fitted_with_the_dms_notes(self):
        self.sheet.update({"INT": "25", "INTmod": "+7", "Arcana": "+9", "History": "+9", "Investigation": "+9", "RACE": "Moonling", "MaxHP": "31",
                           "spellName3": "Cure Wounds", "spellSource3": "Wizard"})
        self.table()
        ann, dm = self.lobby("player", self.ann), self.lobby("dm", self.dm, {"width": 1300, "height": 900})
        self.assertEqual(dm.locator(".handin").count(), 0)
        self.bring(ann)
        # Asked is what could not be read, and no word of a broken rule: that is balanced.
        self.shows(ann, "This could not be read", ".handin")
        asked = ann.locator(".handin-asks").inner_text()
        self.assertIn("Species", asked)
        for word in ("Name", "Background ability", "is now", "rule"):
            self.assertNotIn(word, asked)
        self.shows(ann, "Not known here: Species: Moonling", ".handin")
        self.fits(ann)
        self.picture(ann, "1-player-looks-over")
        ann.select_option(".handin-asks select[aria-label='Species']", "human")
        ann.fill(".handin [aria-label='A word to the DM']", "She found a tome.")
        self.press(ann, "Hand it in to the DM")
        self.shows(ann, "Waits for the DM", ".handin-mine")
        self.assertEqual(self.heroes(), {"kim"})

        dm.wait_for_selector(".handin-desk")
        for words in ("Ilse Varrow", "She found a tome.", "Fitted to the rules", "Intelligence 25 is now", "Cure Wounds: not on the list", "Longsword, +1", "Their PDF says otherwise"):
            self.shows(dm, words, ".handin-desk")
        self.picture(dm, "2-dm-looks")
        dm.uncheck(".handin-magic label:has-text('Longsword') input")
        self.shows(dm, "Longsword, +1 left out.", ".handin-fit")
        dm.check(".handin-desk label:has-text('They rolled for it') input")
        dm.fill(".handin-desk [aria-label='Your notes for the player']", "Welcome. The tome is a story, not a score.")
        self.press(dm, "Approve")
        dm.wait_for_selector(".handin-desk", state="detached")

        self.shows(ann, "Approved by the DM", ".handin-mine")
        self.shows(ann, "The tome is a story, not a score.", ".handin-notes")
        self.fits(ann)
        self.picture(ann, "3-player-has-it-back")
        [made] = self.heroes() - {"kim"}
        hero = self.disk("characters", made)
        self.assertLessEqual(max(hero["abilities"].values()), 18)
        self.assertEqual({i["name"] for i in hero["inventory"]}, {"Dagger", "Aunt's letter"})
        self.assertEqual((hero["hp"]["override"], hero["currency"]), (31, {"gp": 42}))
        self.assertNotIn("cure-wounds", hero["spells"]["prepared"])
        with ann.expect_download() as got:
            self.press(ann, "Save the approved sheet")
        self.assertEqual(got.value.suggested_filename, "Ilse Varrow approved.pdf")
        self.press(ann, "Open my hero")
        ann.wait_for_selector("main [data-rendered='now']")
        self.shows(ann, "Ilse Varrow", "body")

    def test_the_dm_sends_it_back_and_the_player_hears_it_on_another_screen(self):
        self.table()
        ann, dm = self.lobby("player", self.ann), self.lobby("dm", self.dm, {"width": 1300, "height": 900})
        self.bring(ann)
        self.press(ann, "Hand it in to the DM")
        dm.wait_for_selector(".handin-desk")
        dm.fill(".handin-desk [aria-label='Your notes for the player']", "Half a note")
        ann.goto(f"{self.base}/#now")
        self.press(dm, "Send it back")
        ann.wait_for_selector(".handin-word")
        self.shows(ann, "The DM sent Ilse Varrow back, with a note.", ".handin-word")
        ann.click(".handin-word button:has-text('Look')")
        self.shows(ann, "Half a note", ".handin-notes")
        self.press(ann, "Change it")
        ann.wait_for_selector(".handin button:has-text('Hand it in to the DM')")

    def test_a_pdf_with_nothing_in_it_asks_for_everything_and_is_handed_in_all_the_same(self):
        self.sheet = {}
        self.table()
        ann = self.lobby("player", self.ann)
        self.bring(ann)
        self.assertTrue(ann.locator(".handin button:has-text('Hand it in')").is_disabled())
        self.fits(ann)
        ann.fill(".handin-asks [aria-label='Name']", "Bram")
        ann.press(".handin-asks [aria-label='Name']", "Tab")
        ann.select_option(".handin-asks select[aria-label='Class']", "fighter")
        for a in ("Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma"):
            ann.fill(f".handin-asks [aria-label='{a}']", "12")
            ann.press(f".handin-asks [aria-label='{a}']", "Tab")
        ann.wait_for_selector(".handin button:has-text('Hand it in'):not([disabled])")
        self.press(ann, "Hand it in to the DM")
        self.shows(ann, "Bram", ".handin-mine")


STORY = """Rowena Thatch was born to a family of millers. When the river dried up she left with one bag and a stolen mule.
For ten years she lived among smugglers on the coast, stealing what she could carry.
Now she is a halfling rogue, and her brother Tam is a paladin.

STR 8 DEX 17 CON 13 INT 14 WIS 10 CHA 12
"""


class OutOfAStory(Handing):
    def test_what_the_pages_hint_at_is_asked_with_their_words(self):
        self.sheet, self.text = {}, STORY
        self.table()
        ann, dm = self.lobby("player", self.ann), self.lobby("dm", self.dm, {"width": 1300, "height": 900})
        self.bring(ann)
        asked = ann.locator(".handin-asks")
        self.assertIn("Your pages say: ", asked.inner_text())
        self.assertIn("lived among smugglers on the coast", asked.inner_text())
        box = asked.locator("select[aria-label='Background']")
        # Nothing is chosen for them, and the likely one stands first.
        self.assertEqual((box.input_value(), box.locator("option").nth(1).inner_text()), ("", "Criminal"))
        self.assertEqual((asked.locator("select[aria-label='Class']").input_value(), asked.locator("select[aria-label='Species']").count()), ("rogue", 0))
        self.fits(ann)
        self.picture(ann, "4-your-pages-say")
        asked.locator("button:has-text('Criminal')").click()
        self.until(ann, "() => document.querySelector(\".handin-asks select[aria-label='Background']\").value === 'criminal'")
        ann.select_option(".handin-asks select[aria-label='Level']", "3")
        ann.click(".handin summary:has-text('What was read')")
        self.assertIn("family of millers", ann.input_value(".handin [aria-label='Their story']"))
        self.fits(ann)
        self.press(ann, "Hand it in to the DM")
        dm.wait_for_selector(".handin-desk")
        dm.click(".handin-desk summary:has-text('Not said outright')")
        self.shows(dm, "Background: Criminal. The player says so", ".handin-desk")
        self.shows(dm, "smugglers on the coast", ".handin-desk q")
        dm.click(".handin-desk summary:has-text('Their story')")
        self.shows(dm, "family of millers", ".handin-desk blockquote")
        self.picture(dm, "5-dm-sees-the-words")
        self.press(dm, "Approve")
        dm.wait_for_selector(".handin-desk", state="detached")
        [made] = self.heroes() - {"kim"}
        hero = self.disk("characters", made)
        self.assertEqual((hero["name"], hero["background"], hero["species"], hero["classes"][0]["level"]), ("Rowena Thatch", "criminal", "halfling", 3))
        self.assertIn("one bag and a stolen mule", hero["story"])


class OutOfAPrintedForm(Handing):
    def test_a_number_that_nothing_bears_out_is_asked(self):
        # Class, level and hit dice were left empty, so nobody can say whether 66 hit points are theirs.
        with mock.patch.object(Sheet, "value", lambda s, x, y, words, size=10, how="left", put=Sheet.value: None if words in ("Rogue 9", "9d8") else put(s, x, y, words, size, how)):
            pdf = framed(OSK)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.pdf"
            path.write_bytes(pdf)
            self.more = handin.read_pdf(path, lambda _n: None)
        self.table()
        ann, dm = self.lobby("player", self.ann), self.lobby("dm", self.dm, {"width": 1300, "height": 900})
        self.bring(ann)
        asked = ann.locator(".handin-asks")
        self.assertIn("Hit Point Maximum: 66", asked.inner_text())
        self.assertEqual(asked.locator("input[aria-label='Hit points on the sheet']").input_value(), "")
        self.fits(ann)
        self.picture(ann, "6-a-number-is-asked")
        asked.locator("button:has-text('Hit points 66')").click()
        self.until(ann, "() => document.querySelector(\".handin-asks input[aria-label='Hit points on the sheet']\").value === '66'")
        ann.select_option(".handin-asks select[aria-label='Class']", "rogue")
        ann.select_option(".handin-asks select[aria-label='Level']", "9")
        self.press(ann, "Hand it in to the DM")
        dm.wait_for_selector(".handin-desk")
        dm.click(".handin-desk summary:has-text('Not said outright')")
        self.shows(dm, "Hit points: 66. The player says so", ".handin-desk")


READ = """async ([boxes, text]) => {
  const { readSheet, heroFrom } = await import('/core/sheetread.js');
  const { fitToRules, fitToPoints } = await import('/core/fitrules.js');
  const { derive } = await import('/core/derive.js');
  const { compendiumWithCustom } = await import('/core/db.js');
  const { getState, listsHere, sources } = await import('/core/store.js');
  const { thing } = await import('/ui/handin.js');
  await (await import('/app.js')).withSpells();
  const { compendium: c } = getState();
  const eq = c.equipment;
  const lists = { ...listsHere(), spells: c.spells, homebrew: [], items: [...eq.weapons, ...eq.armor, ...eq.gear, ...await compendiumWithCustom('magic-items')] };
  const read = readSheet({ boxes, text }, lists);
  const { hero, hidden } = heroFrom(read, sources(), lists, thing);
  const fit = fitToRules(hero, sources(), lists);
  const again = fitToRules(fit.hero, sources(), lists);
  return { read: { ...read, items: read.items.map((i) => [i.item.name, i.qty]) }, hero, hidden, scores: derive(hero, sources()).abilities, ac: derive(hero, sources()).ac,
    changes: fit.changes.map((x) => x.text), again: again.changes.length, points: fitToPoints(fit.hero, sources(), lists).hero.abilities };
}"""


class WhatASheetSays(Handing):
    """The reading and the fitting by themselves, on invented sheets with what real ones turned out to have."""

    def read(self, text="", drop=(), **boxes):
        if not getattr(self, "one", None):
            self.one = self.lobby("player")
        sheet = {} if text else {k: v for k, v in {**SHEET, **{k.replace("_", " "): v for k, v in boxes.items()}}.items() if k not in drop}
        return self.one.evaluate(READ, [sheet, text])

    def test_a_sheet_inside_the_rules_is_left_alone(self):
        got = self.read()
        self.assertEqual((got["read"]["missing"], got["read"]["strange"], got["changes"]), ([], [], []))
        self.assertEqual(got["scores"], {"str": 8, "dex": 14, "con": 14, "int": 17, "wis": 12, "cha": 10})
        self.assertEqual(sorted(got["read"]["skills"]), ["arcana", "history", "insight", "investigation", "medicine"])
        # What a staff casts is the staff's, and a comma is part of a name.
        self.assertEqual(got["read"]["spells"], ["shield", "fire-bolt"])
        self.assertEqual([(i["name"], i["qty"]) for i in got["hero"]["inventory"]], [("Dagger", 2), ("Longsword, +1", 1), ("Aunt's letter", 1)])

    def test_a_rich_hero_keeps_every_coin(self):
        self.assertEqual(self.read(GP="1,204", PP="50,000")["read"]["coins"], {"gp": 1204, "pp": 50000})

    def test_scores_and_modifiers_the_other_way_round_and_the_same_thing_twice(self):
        got = self.read(STR="-1", STRmod="8", INT="+3", INTmod="17", Eq_Name3="Dagger", Eq_Qty3="1")
        self.assertEqual((got["scores"]["str"], got["scores"]["int"]), (8, 17))
        self.assertIn(["Dagger", 3], got["read"]["items"])

    def test_a_score_that_levels_explain_is_not_cut(self):
        got = self.read(**{"CLASS  LEVEL": "Wizard 8", "INT": "20", "INTmod": "+5", "ProfBonus": "+3", "Arcana": "+8", "History": "+8", "Investigation": "+8", "Insight": "+4", "Medicine": "+4"})
        self.assertEqual((got["scores"]["int"], got["changes"]), (20, []))

    def test_what_gauntlets_give_is_not_the_heros_own(self):
        got = self.read(STR="19", STRmod="+4", Eq_Name3="Gauntlets of Ogre Power", Eq_Qty3="1", Attuned_Name1="Gauntlets of Ogre Power")
        self.assertEqual((got["hidden"], got["hero"]["abilities"]["str"], got["scores"]["str"]), (["str"], 10, 19))

    def test_what_breaks_the_rules_is_fitted_once_and_then_it_fits(self):
        got = self.read(**{"STR": "30", "STRmod": "+10", "DEX": "30", "DEXmod ": "+10", "Athletics": "+12", "Acrobatics": "+12", "Survival": "+3", "spellName3": "Wish", "spellSource3": "Wizard"})
        said = " ".join(got["changes"])
        for words in ("Strength 30 is now 18.", "Dexterity 30 is now 18.", "left out. 2 skills from the class", "Wish: too high for this level."):
            self.assertIn(words, said)
        self.assertEqual(got["again"], 0)
        cost = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
        self.assertLessEqual(sum(cost[v] for v in got["points"].values()), 27)

    def test_two_classes_and_a_sheet_that_is_only_words(self):
        self.assertEqual([(c["class"], c["level"]) for c in self.read(**{"CLASS  LEVEL": "Wizard 6 / Fighter 2"})["read"]["classes"]], [("wizard", 6), ("fighter", 2)])
        got = self.read(text="Mira Dunn\nLevel 2 Rogue\nSpecies: Halfling\nBackground: Criminal\n")["read"]
        self.assertEqual((got["classes"][0]["class"], got["classes"][0]["level"], got["species"], got["background"], got["missing"]), ("rogue", 2, "halfling", "criminal", ["scores", "skills", "name"]))


class Alone(Handing):
    def test_on_your_own_it_is_a_hero_at_once(self):
        page = self.lobby("player")
        self.bring(page)
        self.press(page, "Add to my heroes")
        page.wait_for_selector("main [data-rendered='build']")
        self.shows(page, "Ilse Varrow", "main")
        [made] = self.heroes() - {"kim"}
        hero = self.disk("characters", made)
        self.assertEqual((hero["classes"], hero["spells"]), ([{"class": "wizard", "subclass": None, "level": 3}], {"known": ["fire-bolt"], "prepared": ["shield"]}))
        self.assertEqual(list((self.sandbox.data / "handins").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
