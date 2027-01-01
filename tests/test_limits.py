"""What a player picks or pays has a limit, and at the limit the rest is locked.

Build: class skills, Expertise, spells, scores, levels, the starting package.
The Market: the purse. The DM's word on the campaign lifts what Build locks.
And two things that had gone missing: the flask of hit points on a phone, and
what Set up and Run are for.
"""
from __future__ import annotations

import tests.test_screen as screen
import tests.test_words as words
from tests import _phone_pack as pack
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Limits(Screens):
    def build(self, token=None, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "species": "orc", "background": "soldier", "skills": ["perception"], **more})
        page = self.open("build", token=token)
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_selector("[data-choice=skills]")
        return page

    def kim(self):
        return self.disk("characters", "kim")

    def tick(self, page, skill):
        return page.locator(".skill-pick", has_text=skill).locator("input")

    def seated(self):
        self.host()
        return self.seat("Ann", claim="kim")

    def test_class_skills_lock_at_their_number(self):
        page = self.build()
        self.assertTrue(self.tick(page, "Arcana").is_disabled())          # no skill of a fighter
        self.tick(page, "Insight").check()
        self.shows(page, "2 of 2 class skills chosen. The rest is locked.", "[data-choice=skills]")
        self.assertTrue(self.tick(page, "Survival").is_disabled())
        self.tick(page, "Insight").uncheck()
        self.shows(page, "1 of 2 class skills chosen.", "[data-choice=skills]")
        self.tick(page, "Survival").check()
        self.came(lambda: sorted(self.kim()["skills"]), ["perception", "survival"])
        self.assertEqual(page.crashed, [])

    def test_two_quick_ticks_are_one_when_one_is_left(self):
        page = self.build()
        page.evaluate("""() => { for (const s of ['Insight', 'Survival', 'History'])
          [...document.querySelectorAll('.skill-pick')].find((r) => r.textContent.includes(s)).querySelector('input').click(); }""")
        self.shows(page, "2 of 2 class skills chosen.", "[data-choice=skills]")
        page.wait_for_timeout(300)
        self.assertEqual(sorted(self.kim()["skills"]), ["insight", "perception"])

    def test_expertise_has_as_many_places_as_the_class_gives(self):
        page = self.build()
        self.assertEqual(page.locator(".skill-pick button").count(), 0)     # a fighter has none
        page = self.build(classes=[{"class": "rogue", "level": 1, "subclass": None}], skills=["perception", "stealth", "insight", "deception"])
        for skill in ("Perception", "Stealth"):
            page.locator(".skill-pick", has_text=skill).locator("button").click()
            page.wait_for_selector(f".skill-pick:has-text('{skill}') button:text-is('EXP')")
        self.assertTrue(page.locator(".skill-pick", has_text="Insight").locator("button").is_disabled())
        self.assertFalse(page.locator(".skill-pick", has_text="Stealth").locator("button").is_disabled())

    def test_the_dm_lifts_the_limits_and_puts_them_back(self):
        page = self.build(skills=["perception", "insight"])
        self.assertTrue(self.tick(page, "Survival").is_disabled())
        desk = self.open("dm-setup", role="dm")
        desk.click("[data-keep='loose-build']")
        self.came(lambda: self.disk("campaigns", "c").get("looseBuild"), True)
        page.wait_for_selector(".skill-pick:has-text('Arcana') input:enabled")
        self.tick(page, "Arcana").check()
        self.came(lambda: "arcana" in self.kim()["skills"], True)
        desk.click("[data-keep='loose-build']")
        page.wait_for_selector(".skill-pick:has-text('Survival') input:disabled")
        self.assertIn("arcana", self.kim()["skills"])                      # nothing is taken away
        self.assertFalse(self.tick(page, "Arcana").is_disabled())

    def spell(self, page, name):
        page.fill("input[aria-label='Search spells']", name)
        return page.locator(".pick-row", has_text=name).last

    def test_spells_stop_at_the_number_and_at_the_slots(self):
        four = ["shield", "sleep", "mage-armor"]
        page = self.build(classes=[{"class": "wizard", "level": 1, "subclass": None}], skills=[], spells={"known": [], "prepared": four})
        row = self.spell(page, "Fireball")
        self.assertIn("needs a level 3 slot", row.inner_text())
        self.assertTrue(row.locator("button").is_disabled())
        self.spell(page, "Magic Missile").locator("button").click()
        self.shows(page, "Prepared 4 of 4", "[data-choice=spells]")
        self.assertTrue(self.spell(page, "Burning Hands").locator("button").is_disabled())
        self.shows(page, "All your prepared spells are chosen. Drop one to pick another.", "[data-choice=spells]")
        self.assertEqual(len(self.kim()["spells"]["prepared"]), 4)

    def test_scores_are_rolled_once(self):
        page = self.build(skills=[])
        page.click("button:text-is('Roll 4d6')")
        page.wait_for_selector("input[aria-label='Strength score']:disabled")
        page.click("button:text-is('Roll 4d6 drop lowest')")
        page.wait_for_selector("select[aria-label='Strength assigned value']")
        self.assertEqual(page.locator("button:text-is('Roll 4d6 drop lowest')").count(), 0)
        kim = self.kim()
        self.assertEqual(sorted(kim["abilityRolls"]), sorted(kim["abilities"].values()))
        page.reload()
        self.shows(page, f"You rolled {', '.join(map(str, kim['abilityRolls']))}.")

    def test_two_rolled_scores_change_places(self):
        rolled = [8, 15, 13, 12, 10, 9]
        names = ("str", "dex", "con", "int", "wis", "cha")
        page = self.build(skills=[], abilityMethod="roll", abilityRolls=rolled, abilities=dict(zip(names, rolled)))
        page.select_option("select[aria-label='Strength assigned value']", "15")
        self.came(lambda: [self.kim()["abilities"][n] for n in names], [15, 8, 13, 12, 10, 9])

    def test_levels_stop_at_twenty_and_a_class_is_had_once(self):
        page = self.build(classes=[{"class": "fighter", "level": 18, "subclass": None}])
        page.click("button:text-is('+ Multiclass')")
        self.assertEqual(page.locator("[data-second='fighter']").count(), 0)
        page.click("[data-second]:enabled >> nth=0")
        page.click(".second-class button:text-matches('^Take ')")
        self.came(lambda: len(self.kim()["classes"]), 2)
        self.assertNotEqual(self.kim()["classes"][1]["class"], "fighter")
        level = page.locator(".class-row input[type=number]").nth(1)
        self.assertEqual(level.get_attribute("max"), "2")
        level.fill("9")
        level.press("Tab")
        self.came(lambda: [c["level"] for c in self.kim()["classes"]], [18, 2])
        page.wait_for_selector("button:text-is('+ Multiclass'):disabled")
        self.assertEqual(page.crashed, [])

    def test_a_subclass_waits_for_its_level(self):
        page = self.build(classes=[{"class": "fighter", "level": 2, "subclass": None}])
        self.assertTrue(page.locator("[data-choice='subclass:0'] select").is_disabled())
        level = page.locator(".class-row input[type=number]")
        level.fill("3")
        level.press("Tab")
        page.wait_for_selector("[data-choice='subclass:0'] select:enabled")

    def test_one_starting_package_however_fast(self):
        page = self.build()
        page.wait_for_selector("button:has-text('Take option')")
        page.evaluate("() => [...document.querySelectorAll('button')].filter((b) => /^Take option [AB]$/.test(b.textContent)).forEach((b) => b.click())")
        self.shows(page, "Took option A.")
        page.wait_for_timeout(300)
        self.assertEqual((self.kim()["startingEquipment"], len(self.story("journal"))), ("a", 1))

    def test_at_a_table_what_the_rules_do_not_count_is_the_dms(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        token = self.seated()
        page = self.build(token=token, abilityMethod="manual", skills=[], ownerId=self.kim().get("ownerId"))
        self.assertEqual(page.locator("input[aria-label='Other bonuses']").count(), 0)
        score = page.locator("input[aria-label='Strength score']")
        self.assertEqual(score.get_attribute("max"), "18")
        score.fill("30")
        score.press("Tab")
        self.came(lambda: self.kim()["abilities"]["str"], 18)

    def test_the_market_sells_nothing_you_cannot_pay(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"sp": 9}, "inventory": []})
        page = self.open("shop")
        pack.shop(page)
        self.shows(page, "short", ".goods-rows .is-dear")
        pack.ware(page, "Rope")
        page.wait_for_selector("button[aria-label^='Buy Rope']:disabled")
        self.shows(page, "Out of reach", pack.OWN)
        # And nobody loses more than there is.
        pack.shut(page)
        page.click(".p-purse")
        self.press(page, "Lose")
        self.told(page, "You do not have that much")
        self.assertEqual((self.kim()["currency"], self.story("gold_change")), ({"sp": 9}, []))

    def test_a_purse_emptied_meanwhile_buys_nothing(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 1}, "inventory": []})
        page = self.open("shop")
        pack.shop(page)
        pack.ware(page, "Rope")
        buy = page.locator("button[aria-label^='Buy Rope']")
        buy.wait_for()
        # Two presses that both saw the one coin.
        page.evaluate("() => { const b = document.querySelector(\"button[aria-label^='Buy Rope']\"); b.click(); b.click(); }")
        page.wait_for_selector(".action-sheet", state="detached")
        pack.ware(page, "Rope")
        page.wait_for_selector("button[aria-label^='Buy Rope']:disabled")
        page.wait_for_timeout(300)
        self.assertEqual((len(self.kim()["inventory"]), len(self.story("purchase"))), (1, 1))
        self.assertTrue(all(n >= 0 for n in self.kim()["currency"].values()))

    def test_at_a_table_coin_comes_from_the_dm(self):
        token = self.seated()
        page = self.open("shop", token=token)
        page.click(".p-purse")
        page.wait_for_selector(".purse-adjust")
        self.assertEqual(page.locator(".purse-adjust button").all_text_contents(), ["Lose"])


class Flask(Screens):
    """Hit points are on every screen: a flask on a wide one, the bar at the top on a phone, never both and never none."""
    def told(self, page):
        return page.evaluate("() => [document.querySelectorAll('.flask').values().filter((e) => e.offsetParent).toArray().length, document.querySelector('#ribbon .rb-num')?.offsetParent ? 1 : 0]")

    def test_it_is_there_on_a_phone(self):
        for mode in ("now", "sheet"):
            page = self.open(mode)
            for width, flasks in ((360, 0), (1300, 1), (360, 0)):
                page.set_viewport_size({"width": width, "height": 800})
                self.until(page, "(n) => [...document.querySelectorAll('.flask')].filter((e) => e.offsetParent).length === n", flasks)
                self.assertEqual(self.told(page), [flasks, 1], f"{mode} at {width}")
            self.assertEqual(page.crashed, [])

    def test_it_follows_the_hit_points_and_comes_back_from_nothing(self):
        page = self.open("now")
        page.set_viewport_size({"width": 390, "height": 844})
        for amount, press, says, word in (("500", "Damage", "0/28", "You are down."), ("500", "Heal", "28/28", "Tap a command")):
            page.click("#ribbon .rb-hp")
            page.fill("#hp-amount", amount)
            page.click(f"#rb-hp button:text-is('{press}')")
            self.shows(page, says, "#ribbon .rb-num")
            self.shows(page, says, ".scene .is-me")
            self.shows(page, word, ".f-say")
            page.keyboard.press("Escape")

    def test_it_is_still_there_when_a_sandbox_is_left(self):
        self.keep("characters", hero("ann", "Ann Reed"))
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("async () => (await import('/app.js')).selectCharacter('kim')")
        # It goes to another address, and a page that has gone cannot answer: the press is made, and the new page is waited for.
        with page.expect_navigation(url="**storage=memory**"):
            page.evaluate("() => { import('/app.js').then((m) => m.startSandbox()); }")
        page.wait_for_selector("#sandbox-bar")
        page.evaluate("""async (h) => { await (await import('/core/db.js')).db.put('characters', h);
          const app = await import('/app.js'); await app.refreshChrome(); await app.selectCharacter(h.id); }""", hero("tmp", "Sandy Sand"))
        page.once("dialog", lambda d: d.accept())
        page.click("text=Leave sandbox")
        self.shows(page, "Kim Ironhand", "#ribbon")                       # the hero who was in hand
        page.wait_for_selector(".hero-vitals")
        self.assertEqual(self.told(page), [0, 1])
        page.set_viewport_size({"width": 1300, "height": 800})
        page.wait_for_selector(".flask")
        self.assertEqual(self.told(page)[0], 1)


class SetUpAndRun(screen.Bell):
    def test_one_switch_beside_the_title_and_every_tab_answers(self):
        page = self.desk()
        page.select_option("[data-keep='scr:scene']", "ch1")
        self.assertEqual(page.locator("#seat + #standing button").all_text_contents(), ["Set up", "Run"])
        self.assertEqual(page.locator("main :text-is('Run')").count(), 0)
        for name in ("Main", "Combat", "Out", "Talk", "Campaign"):
            page.click("[data-keep='scr:setup']")
            self.tab(page, name)
            self.shows(page, "Setting up.")
            self.assertEqual(page.locator(".scr-switch").count(), 0)
            before = self.words(page)
            page.click("[data-keep='scr:run']")
            page.wait_for_selector(".scr-switch")                       # the scene and its fight, at the top while it runs
            self.assertEqual(page.get_attribute("[data-keep='scr:run']", "aria-pressed"), "true")
            self.assertNotEqual(before, self.words(page), name)
        self.tab(page, "Main")
        self.shows(page, "Playing now")
        self.shows(page, screen.READ)
        page.click("[data-keep='scr:setup']")
        page.click("[data-keep='scr:fold:numbers'] > summary")          # under the board, while it is got ready
        self.shows(page, "Still to do")
        self.assertEqual(page.crashed, [])

    def test_from_the_workshop_it_opens_the_screen_and_is_remembered(self):
        page = self.open("dm-world", role="dm")
        page.click("[data-keep='scr:run']")
        page.wait_for_selector("main [data-rendered='dm-screen']")
        page.wait_for_selector(".scr-switch")
        page.reload()
        page.wait_for_selector(".scr-switch")
        self.assertEqual(page.get_attribute("[data-keep='scr:run']", "aria-pressed"), "true")
        page.set_viewport_size({"width": 360, "height": 740})
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)

    def test_a_player_has_no_such_switch(self):
        page = self.open("now")
        self.assertFalse(page.locator("#standing").is_visible())

    def test_without_a_scene_it_says_so(self):
        for p in screen.BELL:
            (self.sandbox.data / "pages" / f"{p['id']}.json").unlink()
        page = self.desk()
        page.click("[data-keep='scr:run']")
        self.shows(page, "There is no scene to run yet.")
        self.assertEqual(page.crashed, [])
