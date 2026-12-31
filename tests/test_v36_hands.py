"""What is in a hero's hands: a weapon's words on a tap, on the sheet and in
the Market and with no network, and the tools a hero is proficient with, from
whom, with the ones that are theirs to choose."""
from __future__ import annotations

import unittest

import tests.test_words as words
from tests import _phone_pack as pack
from tests.doors import check_page, hero_page
from tests.test_link import hero
from tests.test_words import SHOP, Screens
import extras

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SWORD = {"id": "s1", "name": "Longsword", "kind": "weapon", "qty": 1, "equipped": True, "category": "Martial Melee Weapons",
         "damage": "1d8 Slashing", "properties": "Versatile (1d10)", "mastery": "Sap"}
DAGGER = {"id": "d1", "name": "Dagger", "kind": "weapon", "qty": 1, "equipped": True, "category": "Simple Melee Weapons",
          "damage": "1d4 Piercing", "properties": "Finesse, Light, Thrown (Range 20/60)", "mastery": "Nick"}
ODD = {"id": "o1", "name": "Singing Whip", "kind": "weapon", "qty": 1, "equipped": True, "category": "Martial Melee Weapons",
       "damage": "1d4 Slashing", "properties": "Humming, Light", "mastery": "Shatter"}
VERSATILE = "can be used with one or two hands"
SAP = "Disadvantage on its next attack roll"


def one(cls, background=None, **more):
    return {**hero("kim", "Kim Ironhand"), "background": background,
            "classes": [{"class": cls, "subclass": None, "level": 1}], **more}


def said(page):
    """The words that are open, all of them on the screen."""
    return page.evaluate("() => [...document.querySelectorAll('.weapon-said')].filter((n) => n.checkVisibility()).map((n) => n.innerText).join('|')")


class Words(Screens):
    def fighter(self, *items, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": list(items), **more})

    def word(self, page, name):
        return page.locator(f":is(main, .action-sheet) button.weapon-word[aria-label='{name}']")

    def weapon(self, page, name):
        """The sheet of an attack, from the Attacks page. Its words stand under what it will do."""
        if page.locator(".action-sheet").count():
            page.click(".action-sheet button:text-is('Back')")
        if not page.locator("main .f-row.attack").count():
            hero_page(page, "attacks")
        page.click(f"main button[aria-label='Roll {name}']")
        page.wait_for_selector(".action-sheet .f-main")

    def test_a_tap_opens_the_words_and_another_closes_them(self):
        self.fighter(SWORD, DAGGER, {**DAGGER, "id": "d2"}, ODD, toggles={"weapon-mastery-fighter-1": "dagger"})
        page = self.open("sheet")
        self.weapon(page, "Longsword")
        sap = self.word(page, "Sap (not practised), Longsword")
        self.assertEqual((sap.inner_text(), sap.get_attribute("aria-expanded"), said(page)), ("Sap (not practised)", "false", ""))
        # Twice at once is one tap.
        sap.dblclick()
        self.assertIn(SAP, said(page))
        self.assertIn("You have not practised this mastery, so it does nothing for you. You can still choose a weapon", said(page))
        self.assertEqual(sap.get_attribute("aria-expanded"), "true")
        # Another word takes its place, and the range is explained with it.
        self.weapon(page, "Dagger")
        thrown = self.word(page, "Thrown (Range 20/60), Dagger")
        self.assertEqual((page.locator("main button[aria-label='Roll Dagger']").count(), thrown.count()), (1, 1), "two of the same are one row")
        thrown.click()
        self.assertIn("beyond normal range, you have Disadvantage", said(page))
        self.assertNotIn(SAP, said(page))
        self.assertEqual(page.locator(".weapon-said:visible").count(), 1)
        page.wait_for_timeout(500)
        thrown.click()
        self.assertEqual(said(page), "")
        # A mastery they have practised needs no more said.
        self.word(page, "Nick, Dagger").click()
        self.assertIn("extra attack of the Light property", said(page))
        self.assertNotIn("practised", said(page))
        # Nobody wrote rules for these two.
        self.weapon(page, "Singing Whip")
        whip = page.locator(".action-sheet")
        self.assertEqual(whip.locator("button.weapon-word").all_inner_texts(), ["Light"])
        self.assertIn("Shatter (not practised)", whip.inner_text())
        self.assertIn("Humming", whip.inner_text())
        self.assertEqual(page.crashed, [])

    def test_by_keyboard_and_through_a_redraw_and_roll_still_rolls(self):
        self.host()
        token = self.seat("Kim", claim="kim")
        self.fighter(SWORD, {**SWORD, "id": "s2"})
        page = self.open("sheet", token=token)
        here = "() => document.activeElement.dataset.keep || ''"
        self.weapon(page, "Longsword")
        self.word(page, "Sap (not practised), Longsword").focus()
        page.keyboard.press("Tab")
        self.assertIn("Versatile", page.evaluate(here))
        at = page.evaluate(here)
        page.keyboard.press("Enter")
        self.assertIn(VERSATILE, said(page))
        # The DM hits her: the whole sheet is drawn again under the reader.
        page.evaluate("() => { document.querySelector('.weapon-said').old = true; }")
        self.hit("kim", 11)
        self.until(page, "() => document.querySelector('.weapon-said') && !document.querySelector('.weapon-said').old")
        self.assertIn(VERSATILE, said(page))
        self.assertEqual(page.evaluate(here), at)
        page.click(".action-sheet .f-main")
        self.came(lambda: len(self.story("attack")), 1)
        self.weapon(page, "Longsword")
        self.assertIn(VERSATILE, said(page))
        page.locator(f"[data-keep='{at}']").focus()
        page.keyboard.press("Escape")
        self.assertEqual((said(page), page.evaluate(here)), ("", at))
        self.assertEqual(page.locator(".action-sheet").count(), 1, "the words shut, and the sheet does not")
        self.assertEqual(page.crashed, [])

    def test_without_the_little_file_the_words_are_still_named(self):
        self.fighter(SWORD)
        page = self.page(last="kim")
        lost = self.drop(page, r"/modes/sheet/words\.js", times=99)      # a sheet drawn again asks again
        page.goto(f"{self.base}/#sheet")
        self.weapon(page, "Longsword")
        self.shows(page, "Sap (not practised), Versatile (1d10)", ".action-sheet")
        self.assertTrue(lost)
        self.assertLess(len(lost), 10, "the page asks for it again and again")
        self.assertEqual(page.locator("button.weapon-word").count(), 0)

    def test_a_class_without_masteries_is_told_so(self):
        self.keep("characters", one("wizard", inventory=[DAGGER]))
        page = self.open("sheet")
        self.weapon(page, "Dagger")
        self.word(page, "Nick (not practised), Dagger").click()
        self.assertIn("Weapon mastery comes with some classes, and yours is not one of them.", said(page))

    def test_the_words_are_there_on_a_train(self):
        page = self.page(workers="allow")
        page.goto(self.base)
        page.wait_for_function("() => !!navigator.serviceWorker?.controller", timeout=60000)
        page.context.set_offline(True)
        page.reload()
        self.shows(page, "Working on this device only")
        kept = {**hero("ash", "Ash"), "inventory": [SWORD], "background": "criminal"}
        page.evaluate("async (h) => { await (await import('/core/db.js')).db.put('characters', h);"
                      "localStorage.setItem('toonanvil.lastCharacter', h.id); location.hash = 'sheet'; }", kept)
        page.reload()
        self.weapon(page, "Longsword")
        self.word(page, "Versatile (1d10), Longsword").click()
        self.assertIn(VERSATILE, said(page))
        page.click(".action-sheet button:text-is('Back')")
        hero_page(page, "checks")
        check_page(page, "Tools")
        self.assertIn("Thieves' Tools", page.locator("main .tools").inner_text())

    def test_the_market_has_them_too(self):
        self.keep("shops", {**SHOP, "stock": [
            {**{k: v for k, v in SWORD.items() if k not in ("id", "equipped")}, "key": "k0", "priceCp": 1500}, {**SHOP["stock"][0], "qty": 9}]})
        self.host()
        kim = self.seat("Kim", claim="kim")
        for token in (kim, None):
            with self.subTest("at a table" if token else "alone"):
                if not token:
                    self.post("/api/table/close", token=self.dm)
                page = self.open("shop", token=token)
                pack.shop(page)
                pack.ware(page, "Longsword")
                self.word(page, "Sap, Longsword").click()
                self.assertIn(SAP, said(page))
                self.assertNotIn("practised", said(page))
                self.assertEqual(page.locator(".action-sheet").count(), 1)
                # Rope is no weapon, and has no words of one.
                pack.ware(page, "Rope")
                self.assertEqual(page.locator(f"{pack.OWN} .weapon-word").count(), 0)
                page.locator("[aria-label^='Buy Rope']").click()
                self.told(page, "Bought Rope")
                # On a wide screen both stand in one table. Buying draws the stall again, and the words stay.
                page.set_viewport_size({"width": 1300, "height": 900})
                page.click("main .shop-sign button")
                self.word(page, "Sap, Longsword").wait_for()     # and what was open is open here too
                self.assertEqual(page.locator(".goods-words").count(), 1)
                self.assertIn(SAP, said(page))
                page.locator("[aria-label^='Buy Rope']").click()
                self.told(page, "Bought Rope")
                self.assertIn(SAP, said(page))

    def test_a_thumb_can_hit_them_and_nothing_scrolls_sideways(self):
        self.fighter(SWORD, DAGGER, ODD)
        page = self.open("sheet")
        for weapon in ("Longsword", "Singing Whip", "Dagger"):
            self.weapon(page, weapon)
            self.assertEqual(self.small(page), 0)
        self.word(page, "Thrown (Range 20/60), Dagger").click()
        self.assertEqual(self.small(page), 0)
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertEqual(page.evaluate("() => [...document.querySelectorAll('.action-sheet, .action-sheet *')].filter((n) => n.getBoundingClientRect().right > innerWidth + 0.5).length"), 0)
        page.click(".action-sheet button:text-is('Back')")
        for width in (390, 360, 1300):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        # A wide screen has them under each attack.
        self.word(page, "Thrown (Range 20/60), Dagger").wait_for()
        self.assertGreater(page.locator("main .attack button.weapon-word").count(), 4)

    def small(self, page):
        return page.evaluate("() => [...document.querySelectorAll('button.weapon-word')].map((n) => n.getBoundingClientRect())"
                              ".filter((r) => r.height < 44 || r.width < 44).length")


class Tools(Screens):
    def tools(self, page):
        """The page Tools behind the door Checks."""
        hero_page(page, "checks")
        check_page(page, "Tools")
        page.wait_for_selector("main .tools")
        return page.locator("main .tools li").all_inner_texts()

    def lines(self, page):
        return [t.replace("\n", ": ") for t in self.tools(page)]

    def test_a_rogue_is_told_of_thieves_tools_and_by_whom(self):
        self.keep("characters", one("rogue", "criminal"))
        before = self.disk("characters", "kim")
        page = self.open("sheet")
        self.assertEqual(self.lines(page), ["Thieves' Tools: Rogue, Background (Criminal)"])
        self.assertEqual(page.locator("text=Still to choose: ").count(), 0)
        self.assertNotIn("choices", {k for k in self.disk("characters", "kim") if k not in before})

    def test_a_bard_from_before_chooses_three_in_build(self):
        self.keep("characters", one("bard", "acolyte"))
        page = self.open("sheet")
        self.assertEqual(self.lines(page), ["Calligrapher's Supplies: Background (Acolyte)"])
        self.shows(page, "Still to choose: musical instrument (3 more), from Bard.", "main")
        self.assertNotIn("tool-bard-1", self.disk("characters", "kim").get("choices") or {})
        page.evaluate("() => { location.hash = 'build'; }")
        page.wait_for_selector("select[aria-label='Musical instrument 1']")
        for i, name in enumerate(("Lute", "Pan flute", "Drum"), 1):
            page.select_option(f"select[aria-label='Musical instrument {i}']", label=name)
            self.came(lambda n=i: len([k for k in self.disk("characters", "kim").get("choices") or {} if k.startswith("tool-")]), i)
        # One taken is not offered twice.
        self.assertNotIn("Lute", page.locator("select[aria-label='Musical instrument 2'] option").all_inner_texts())
        self.shows(page, "Lute (Bard); Pan flute (Bard); Drum (Bard)", "main")
        page.evaluate("() => { location.hash = 'sheet'; }")
        page.wait_for_selector("main [data-rendered='sheet'] [data-door='checks']")
        self.assertEqual(sorted(self.lines(page)), ["Calligrapher's Supplies: Background (Acolyte)", "Drum: Bard", "Lute: Bard", "Pan flute: Bard"])
        self.assertEqual(page.locator("text=Still to choose: musical").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_a_player_chooses_at_a_table_with_the_forge_closed(self):
        self.keep("characters", one("wizard", "soldier"))
        self.host()
        token = self.seat("Kim", claim="kim")
        self.assertEqual(self.post("/api/table/forge", {"open": False}, token=self.dm).status, 200)
        page = self.open("sheet", token=token)
        hero_page(page, "checks")
        check_page(page, "Tools")
        self.shows(page, "Still to choose: gaming set, from Background (Soldier).", "main")
        hero_page(page, "choices")
        pick = page.locator("select[aria-label='Gaming set']")
        if not pick.is_visible():
            page.click("details[data-keep='fold:choices'] > summary")
        self.assertEqual(pick.locator("option").all_inner_texts(),
                         ["Not chosen yet", "Dice", "Dragonchess", "Playing cards", "Three-dragon ante"])
        pick.select_option(label="Dragonchess")
        pick.locator("xpath=..").locator("button:text-is('Choose')").click()
        self.came(lambda: (self.disk("characters", "kim").get("choices") or {}).get("tool-background-soldier"), "dragonchess")
        self.assertEqual(self.lines(page), ["Dragonchess: Background (Soldier)"])
        rec = self.disk("characters", "kim")
        self.assertEqual(rec["choices"]["tool-background-soldier"], "dragonchess")
        # Theirs to fill in, and like every other such answer not to change.
        mine = {**self.get("/api/characters/kim", token=token).body}
        mine["choices"] = {**mine["choices"], "tool-background-soldier": "dice"}
        self.assertEqual(self.put("/api/characters/kim", mine, token=token).status, 403)
        other = self.seat("Ren")
        self.assertEqual(self.put("/api/characters/kim", rec, token=other).status, 403)
        self.assertEqual(page.crashed, [])

    def test_a_monks_kit_holds_the_tool_that_was_chosen(self):
        old = {"id": "old", "name": "Artisan's Tools or Musical Instrument chosen for the tool proficiency above", "kind": "gear", "qty": 1}
        self.keep("characters", one("monk", "soldier", inventory=[old]))
        page = self.open("build")
        self.shows(page, "chosen for the tool proficiency above", "main")
        page.select_option("select[aria-label=\"Artisan's tools or musical instrument\"]", label="Weaver's Tools")
        self.came(lambda: (self.disk("characters", "kim").get("choices") or {}).get("tool-monk"), "weaver-s-tools")
        page.select_option("select[aria-label='Gaming set']", label="Dice")
        self.came(lambda: self.disk("characters", "kim")["choices"].get("tool-background-soldier"), "dice")
        self.until(page, "() => !document.querySelector('main').innerText.includes('chosen for the tool proficiency above')")
        page.click("button:text-is('Take option A')")
        self.came(lambda: self.disk("characters", "kim").get("startingEquipment"), "a")
        page.click("button:text-is('Take background option A')")
        self.came(lambda: self.disk("characters", "kim").get("startingEquipmentBg"), "a")
        pack = {i["name"]: i for i in self.disk("characters", "kim")["inventory"]}
        self.assertEqual(pack["Weaver's Tools"]["costCp"], 100)
        self.assertIn("Dice", pack)
        self.assertFalse([n for n in pack if "same as above" in n or n == "Gaming Set"])
        # What an older monk was given is left as it was.
        self.assertEqual(pack[old["name"]], old)
        self.assertEqual(page.crashed, [])

    def test_the_printed_sheet_lists_them(self):
        page = self.open("sheet")
        out = page.evaluate("""async () => {
          const { sheetHtml, sheetJson } = await import('/homebrew/sheet.js');
          const { sources } = await import('/core/store.js');
          return ['rogue', 'bard', 'wizard'].map((c) => {
            const brew = { id: `x-${c}`, name: 'X', kind: 'subclass', class: c, features: [] };
            const html = new DOMParser().parseFromString(sheetHtml(brew, 3, sources()), 'text/html');
            const h = [...html.querySelectorAll('h2')].find((n) => n.textContent === 'Tools');
            return [h ? h.nextElementSibling.textContent : null, sheetJson(brew, 3, sources())];
          }); }""")
        self.assertEqual([o[0] for o in out], ["Thieves' Tools", "Musical instrument: choose 3", None])
        self.assertEqual([o[1]["tools"] for o in out], [["Thieves' Tools"], ["Musical instrument: choose 3"], []])


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "reportlab is not installed")
class Pdf(words.link.LiveServer):
    def test_the_pdf_has_a_line_of_tools(self):
        import make_pdf                                          # noqa: PLC0415
        heard = []
        real = make_pdf.escape
        make_pdf.escape = lambda t: heard.append(t) or real(t)
        try:
            for tools in (["Lute", "<b>Smith & Co"], [], None):
                res = self.post("/api/pdf", {"sheet": {"name": "Kim", "level": 3, "tools": tools}})
                self.assertEqual(res.status, 200, res.raw[:200])
        finally:
            make_pdf.escape = real
        self.assertEqual([h for h in heard if "Lute" in h], ["Lute · <b>Smith & Co"])
