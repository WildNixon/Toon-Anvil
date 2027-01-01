"""The small menu of a fighter, the order over the fight and the bar under it, the keys of the desk, and the picture over a talk.

    python3 -m unittest tests.test_fight_menu -v
"""

import json
import os
import unittest
from pathlib import Path

import tests.test_life as life
import tests.test_words as words
from tests._harness import table
from tests.test_link import hero, place
from tests.test_screen import Bell, page as book_page
from tests.test_social import talk

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
SHOTS = os.environ.get("DM_SHOTS")          # a folder: then a few pictures are kept for a person to look at
TWO = {"id": "current", "fightId": "x1", "name": "The Salt Cellar", "started": True, "round": 2, "turn": 0, "edit": 3, "by": "x"}
HEROES = (("kim", "Kim Ironhand"), ("bo", "Bo Reed"), ("ada", "Ada Reed"))
FOES = (("Goblin Warrior 1", "goblin-warrior", 7, 10, []), ("Goblin Warrior 2", "goblin-warrior", 0, 10, []), ("Goblin Warrior 3", "goblin-warrior", 10, 10, []),
        ("Ogre", "ogre", 41, 68, ["Prone"]), ("Bandit Captain", "bandit-captain", 52, 52, []))
OGRE = ".combatant:has-text('Ogre')"
FOCUS = "(k) => document.activeElement?.dataset.keep === k"


def eight():
    return ([{"id": f"p{i}", "name": name, "side": "ally", "kind": "pc", "characterId": cid, "ac": 15, "hp": 28, "hpMax": 28, "init": 18 - i, "conditions": []} for i, (cid, name) in enumerate(HEROES)]
            + [{"id": f"f{i}", "name": name, "side": "enemy", "kind": "monster", "monsterId": mid, "ac": 15, "hp": hp, "hpMax": most, "init": 9 - i, "conditions": has} for i, (name, mid, hp, most, has) in enumerate(FOES)])


class Fight(Bell):
    running, played = life.Row.running, life.Row.played

    def fight(self, scene="cellar", **more):
        for cid, name in HEROES[1:]:
            self.keep("characters", hero(cid, name))
        self.keep("encounters", {**TWO, "combatants": eight(), **more})
        self.host()
        self.played()
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.select_option("[data-keep='scr:scene']", scene)
        self.until(page, "(s) => document.querySelector(\"[data-keep='scr:scene']\").value === s", scene)
        if not self.running(page):
            page.click("[data-keep='scr:run']")
        self.tab(page, "Combat")
        page.wait_for_selector(f"{OGRE} [data-who='f3']")
        page.evaluate("() => document.activeElement.blur()")
        return page

    def hand(self, page, sel):
        """A press as a hand makes it: down, a moment, up, with no look in between at where the thing is now."""
        b = place(page, sel)
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        page.mouse.down()
        page.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        page.mouse.up()

    def stands_at(self, page, sel):
        """For a failure: is the page painted at all, and does the button stand still?"""
        return page.evaluate("""async (sel) => { let frames = 0, on = true; const f = () => { frames++; if (on) requestAnimationFrame(f); }; requestAnimationFrame(f);
          const at = new Set(); for (let i = 0; i < 20; i++) { const r = document.querySelector(sel)?.getBoundingClientRect(); at.add(r ? [r.x, r.y, r.width, r.height].map(Math.round).join() : 'gone'); await new Promise((ok) => setTimeout(ok, 50)); }
          on = false; return JSON.stringify({ frames, at: [...at].slice(0, 6), seen: document.visibilityState, moves: document.getAnimations().length, bar: document.querySelector('[data-fight-bar]')?.offsetHeight, width: innerWidth, inner: document.documentElement.clientWidth }); }""", sel)

    def clear_of_the_bar(self, page):
        self.until(page, """() => { const row = document.querySelector('.combatant.is-picked').getBoundingClientRect(), bar = document.querySelector('[data-fight-bar]').getBoundingClientRect();
          return row.top >= 0 && row.bottom <= bar.top + 1; }""")

    def stood(self, page):
        """For a failure: who is picked, and where their row, the bar and the page stand."""
        return page.evaluate("""() => { const box = (s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r ? [r.top, r.bottom].map(Math.round) : null; };
          return JSON.stringify({ row: box('.combatant.is-picked'), bar: box('[data-fight-bar]'), at: Math.round(scrollY), long: document.documentElement.scrollHeight, who: document.querySelector('.combatant.is-picked')?.innerText.slice(0, 30) }); }""")

    def second(self):
        """Another window of the DM's, on the same fight."""
        other = self.open("dm-screen", role="dm", token=self.dm)
        self.tab(other, "Combat")
        other.wait_for_selector("[data-keep='who:f3']")
        other.evaluate("() => document.activeElement.blur()")
        return other

    def fighter(self, i):
        return next(c for c in self.disk("encounters", "current")["combatants"] if c["id"] == i)

    def picked(self, page, name):
        self.until(page, "(n) => document.querySelector('.combatant.is-picked')?.innerText.includes(n) && document.querySelector('[data-fight-bar] strong').innerText.includes(n)", name)

    def shots(self, page, name, again=None):
        if not SHOTS:
            return
        for w, h in ((1366, 768), (1920, 1080)):
            page.set_viewport_size({"width": w, "height": h})
            for theme in ("light", "dark"):
                page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
                if again:          # a menu goes when the window changes
                    again()
                page.screenshot(path=str(Path(SHOTS) / f"d5-{name}-{w}-{theme}.png"))
        page.set_viewport_size({"width": 1366, "height": 768})
        page.evaluate("() => { document.documentElement.dataset.theme = 'light'; }")


class TheMenu(Fight):
    def test_the_right_button_opens_it_with_six(self):
        page = self.fight()
        page.click(f"{OGRE} .c-hp", button="right")
        items = page.locator(".row-menu [role=menuitem]")
        self.assertEqual([t.split() for t in items.all_inner_texts()], [["Harm", "D"], ["Heal", "H"], ["Condition", "C"], ["Reaction", "R"], ["Move", "M"], ["Notes", "O"]])
        head = page.inner_text(".row-menu-who")
        for part in ("Ogre", "HP 41/68", "AC", "Speed 40 ft.", "Prone", "Greatclub +6"):
            self.assertIn(part, head)
        self.picked(page, "Ogre")
        again = lambda: (page.keyboard.press("Escape"), page.click(f"{OGRE} .c-hp", button="right"))          # noqa: E731
        self.shots(page, "menu", again)
        again()
        items.first.click()
        self.until(page, FOCUS, "amount:f3")
        page.keyboard.type("11")
        page.keyboard.press("Enter")
        self.came(lambda: self.fighter("f3")["hp"], 30)
        self.assertEqual(page.crashed, [])

    def test_a_press_on_the_name_and_the_window_holds_it(self):
        page = self.fight()
        page.click(f"{OGRE} [data-who]")
        page.wait_for_selector(".row-menu")
        page.mouse.click(5, 400)
        self.assertEqual(page.locator(".row-menu").count(), 0, "a press beside it shuts it")
        # In the corner it still stands inside the window.
        page.set_viewport_size({"width": 1366, "height": 560})
        page.locator(".combatant").last.scroll_into_view_if_needed()
        box = page.locator(".combatant .c-act").last.bounding_box()
        page.mouse.click(box["x"] + box["width"] - 2, box["y"] + 2, button="right")
        r = page.locator(".row-menu").bounding_box()
        self.assertTrue(r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["width"] <= 1366 and r["y"] + r["height"] <= 560, r)
        self.assertEqual(page.crashed, [])

    def test_the_browsers_own_menu_elsewhere_and_with_shift(self):
        page = self.fight()
        page.evaluate("() => { window.own = []; window.addEventListener('contextmenu', (e) => window.own.push(!e.defaultPrevented)); }")
        page.click(".fight-head h3", button="right")
        page.click(f"{OGRE} .c-ac", button="right", modifiers=["Shift"])
        self.assertEqual((page.evaluate("window.own"), page.locator(".row-menu").count()), ([True, True], 0))
        page.click(f"{OGRE} .c-ac", button="right")
        self.assertEqual((page.evaluate("window.own"), page.locator(".row-menu").count()), ([True, True, False], 1))
        # In the field that has the hand it is the browser's: to paste.
        page.keyboard.press("Escape")
        page.click(f"{OGRE} [data-keep='amount:f3']")
        page.click(f"{OGRE} [data-keep='amount:f3']", button="right")
        self.assertEqual((page.evaluate("window.own.at(-1)"), page.locator(".row-menu").count()), (True, 0))

    def test_by_the_keyboard_alone(self):
        page = self.fight()
        page.focus("[data-keep='who:f3']")
        for key in ("Shift+F10", "ContextMenu"):
            page.keyboard.press(key)
            page.wait_for_selector(".row-menu")
            self.assertEqual(page.evaluate("document.activeElement.innerText.split(/\\s/)[0]"), "Harm")
            page.keyboard.press("Escape")
            self.assertEqual(page.locator(".row-menu").count(), 0)
            self.assertTrue(page.evaluate(FOCUS, "who:f3"), "the focus goes back")
        page.keyboard.press("Enter")
        page.wait_for_selector(".row-menu")
        seen = []
        for key in ("ArrowRight", "ArrowDown", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowUp", "End", "Home"):
            page.keyboard.press(key)
            seen.append(page.evaluate("document.activeElement.innerText.split(/\\s/)[0]"))
        self.assertEqual(seen, ["Heal", "Reaction", "Notes", "Heal", "Harm", "Move", "Notes", "Harm"])
        self.picked(page, "Ogre")          # the arrows were the menu's, and picked nobody else
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        self.came(lambda: bool(self.fighter("f3").get("reacted")), True)
        self.until(page, FOCUS, "who:f3")
        self.assertEqual(page.crashed, [])

    def test_move_a_place_and_a_note_that_is_the_dms(self):
        page = self.fight()
        page.click(f"{OGRE} [data-who]")
        page.click(".row-menu [role=menuitem]:has-text('Move')")
        order = lambda: [c["id"] for c in self.disk("encounters", "current")["combatants"]]          # noqa: E731
        self.assertIn("7th of 8", page.inner_text(".row-menu-who"))
        page.click(".row-menu [role=menuitem]:has-text('Earlier')")
        self.until(page, "() => document.querySelector('.row-menu-who').innerText.includes('6th of 8')")
        page.keyboard.press("Enter")          # it stays open, with the hand on the same one
        self.until(page, "() => document.querySelector('.row-menu-who').innerText.includes('5th of 8')")
        page.keyboard.press("Escape")
        self.came(order, ["p0", "p1", "p2", "f0", "f3", "f1", "f2", "f4"])
        page.keyboard.press("o")
        page.fill(".action-sheet textarea", "Holds the key to the bell")
        page.click(".action-sheet button:text-is('Keep it')")
        self.came(lambda: self.fighter("f3").get("dmNote"), "Holds the key to the bell")
        self.until(page, "() => /note/.test(document.querySelector(\"[data-keep='who:f3']\").closest('.combatant').innerText) && document.querySelector('[data-fight-bar]').innerText.includes('Holds the key')")
        self.assertEqual(page.crashed, [])

    def test_a_note_is_kept_however_the_sheet_is_left(self):
        page = self.fight()
        for n, leave in enumerate((lambda: page.mouse.click(5, 5), lambda: page.keyboard.press("Escape"))):
            page.click(f"{OGRE} .c-hp")
            page.evaluate("() => document.activeElement.blur()")
            page.keyboard.press("o")
            page.fill(".action-sheet textarea", f"Long note {n}")
            leave()
            self.came(lambda: self.fighter("f3").get("dmNote"), f"Long note {n}")
        # Only read, it writes nothing over what another window wrote.
        page.keyboard.press("o")
        page.wait_for_selector(".action-sheet textarea")
        other = self.second()
        other.click(f"{OGRE} .c-hp")
        other.evaluate("() => document.activeElement.blur()")
        other.keyboard.press("o")
        other.fill(".action-sheet textarea", "From the other one")
        other.keyboard.press("Escape")
        self.until(page, "() => document.querySelector('[data-fight-bar]').innerText.includes('From the other one')")
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        page.keyboard.press("r")
        self.came(lambda: (bool(self.fighter("f3").get("reacted")), self.fighter("f3").get("dmNote")), (True, "From the other one"))
        self.assertEqual(page.crashed + other.crashed, [])

    def test_an_open_menu_hears_the_other_window(self):
        page = self.fight()
        other = self.second()
        head = "(t) => document.querySelector('.row-menu-who')?.innerText.includes(t)"
        page.click(f"{OGRE} [data-who]")
        self.until(page, head, "HP 41/68")
        other.fill("[data-keep='amount:f3']", "9")
        other.click("[data-keep='hit:f3']")
        self.until(page, head, "HP 32/68")
        other.evaluate("() => document.activeElement.blur()")
        other.keyboard.press("r")
        self.until(page, "() => /used/.test(document.querySelector('.row-menu').innerText)")
        page.keyboard.press("Escape")
        # And where they stand: first now, so there is no Earlier, and the hand goes on to what there is.
        page.click("[data-keep='who:p1']")
        page.keyboard.press("m")
        self.until(page, head, "2nd of 8")
        self.assertEqual(page.evaluate("document.activeElement.innerText"), "Earlier")
        other.click("[data-keep='who:p1']")
        other.keyboard.press("m")
        other.click(".row-menu [role=menuitem]:has-text('Earlier')")
        self.until(page, head, "1st of 8")
        self.assertEqual(page.locator(".row-menu [role=menuitem]:disabled").all_inner_texts(), ["Earlier"])
        self.assertEqual(page.evaluate("document.activeElement.innerText"), "Later")
        self.assertEqual(page.crashed + other.crashed, [])

    def test_the_numbers_over_a_name(self):
        page = self.fight()
        page.hover(f"{OGRE} [data-who]")
        page.wait_for_selector(".who-tip")
        self.assertIn("HP 41/68", page.inner_text(".who-tip"))
        self.shots(page, "tip", lambda: (page.mouse.move(5, 5), page.hover(f"{OGRE} [data-who]"), page.wait_for_selector(".who-tip")))
        page.mouse.move(5, 400)
        self.until(page, "() => !document.querySelector('.who-tip')")

    def test_nothing_of_a_note_goes_to_a_player(self):
        for started in (True, False):
            got = table.redact_encounter({**TWO, "started": started, "showMonsterHp": True, "combatants": [{**c, "dmNote": "WAXSEAL"} for c in eight()]},
                                         {"id": "p", "role": "player", "characterIds": ["kim"]})
            self.assertTrue(got["combatants"])
            self.assertNotIn("WAXSEAL", json.dumps(got))


class TheDice(Fight):
    def test_any_die_and_what_a_foe_rolls(self):
        page = self.fight(turn=6)
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("q")
        page.wait_for_selector(".dm-dice-out")
        self.assertIn("Roll for Ogre", page.inner_text(".action-sheet"))
        page.click("button[aria-label^='Dexterity save']")
        self.assertRegex(page.inner_text(".behind-list li"), r"^\d+ Ogre, Dexterity save: d20 ")
        page.fill(".dm-dice-how label:has-text('How many') input", "2")
        page.fill(".dm-dice-how label:has-text('Add') input", "3")
        page.click("button[aria-label='Roll d6']")
        first = page.locator(".behind-list li").first.inner_text()
        self.assertRegex(first, r"^\d+ 2d6: [1-6], [1-6] \+3$")
        total, a, b = int(first.split()[0]), int(first.split(": ")[1][0]), int(first.split(", ")[1][0])
        self.assertEqual(total, a + b + 3)
        self.shots(page, "dice")
        self.assertEqual(page.crashed, [])

    def test_a_foe_with_no_stat_block_gets_an_attack(self):
        rows = eight()
        rows[7] = {**rows[7], "name": "Jailer", "kind": "custom", "monsterId": None, "stat": None}
        page = self.fight(turn=7, combatants=rows)
        page.click("[data-fight-bar] button:has-text('Write its attack')")
        page.fill(".dm-dice-write label:has-text('Name') input", "Chain")
        page.fill(".dm-dice-write label:has-text('To hit') input", "+5")
        page.fill(".dm-dice-write label:has-text('Damage') input", "lots")
        page.click(".action-sheet button:has-text('Keep it')")
        self.assertIn("1d8+2", page.inner_text(".action-sheet [role=alert]"))
        page.fill(".dm-dice-write label:has-text('Damage') input", "2d4 - 1")
        page.click(".action-sheet button:has-text('Keep it')")
        page.click("[data-fight-bar] button[aria-label='Chain, +5 to hit']")
        self.until(page, "() => /\\d+ to hit/.test(document.querySelector('.swing')?.innerText || '')")
        self.assertEqual(page.inner_text(".swing .roll-seen"), page.inner_text(".swing").split(" to hit")[0].split()[-1], "the roll stands first, and large")
        self.shots(page, "written")
        self.assertEqual(page.crashed, [])

    def test_a_spell_says_what_casting_it_needs(self):
        page = self.fight(turn=6)
        got = page.evaluate("""async () => { const { castNeeds } = await import('/ui/forecast.js');
          const all = await (await fetch('/data/compendium/spells.json')).json();
          return [castNeeds({ components: 'V, S, M', material: 'a pinch of sand' }), castNeeds({ components: 'S' }), castNeeds({ components: 'V, M (a bell)' }), castNeeds({}), all.filter((s) => /Not written/.test(castNeeds(s))).length]; }""")
        self.assertEqual(got, ["Spoken words, a gesture with a free hand, this: a pinch of sand", "A gesture with a free hand", "Spoken words, this: a bell", "Not written down for this spell", 0])


class TheOrderAndTheBar(Fight):
    def test_eight_and_the_bar_are_in_sight(self):
        page = self.fight(turn=6)
        got = page.evaluate("""() => { const r = (n) => n.getBoundingClientRect(); const bar = r(document.querySelector('[data-fight-bar]'));
          return { rows: [...document.querySelectorAll('.combatant')].map((n) => [r(n).top, r(n).bottom]), bar: [bar.top, bar.bottom], strip: r(document.querySelector('.turn-order')).top }; }""")
        self.assertEqual(len(got["rows"]), 8)
        self.assertLess(got["strip"], got["rows"][0][0])
        self.assertLessEqual(max(b for _, b in got["rows"]), got["bar"][0] + 1, "no row is under the bar")
        self.assertLessEqual(got["bar"][1], 768)
        self.assertEqual(page.locator(".turn-order li").count(), 8)
        self.assertIn("Ogre", page.inner_text(".turn-order [aria-current=true]"))
        self.assertIn("down", page.inner_text(".turn-one.is-down"))
        self.shots(page, "fight")
        self.assertEqual(page.crashed, [])

    def test_a_press_in_a_row_is_not_lost_to_the_bar(self):
        page = self.fight()
        for w, i, turn in ((1366, "f4", 0), (1366, "f3", 0), (1000, "p1", 6), (1180, "p1", 7), (1000, "f4", 0), (700, "p1", 7)):
            with self.subTest(w=w, who=i):
                self.keep("encounters", {**TWO, "fightId": f"w{w}{i}", "turn": turn, "combatants": eight()})
                page.set_viewport_size({"width": w, "height": 768})
                page.reload()
                hit = f"[data-keep='hit:{i}']"
                page.wait_for_selector(f".has-bar {hit}")
                page.evaluate("() => document.fonts.ready")
                # Each looks its thing up and uses it in one go. A locator takes two steps, and just after a reload the
                # screen draws itself again between them: the 3 went into a box that was gone, and the press hit for nothing.
                page.evaluate("(s) => { document.querySelector(s).value = '3'; }", f"[data-keep='amount:{i}']")
                page.evaluate("(s) => document.querySelector(s).scrollIntoViewIfNeeded()", hit)
                had = int(page.inner_text(f".turn-one[data-who='{i}'] small").split("/")[0])
                self.hand(page, hit)
                try:
                    self.until(page, "([i, hp]) => document.querySelector(`.turn-one[data-who='${i}'] small`).innerText.startsWith(`${hp}/`)", [i, had - 3])
                except AssertionError as err:
                    self.fail(f"{err} {self.stands_at(page, hit)}")          # seen on GitHub now and then: say where it stands
                try:
                    self.clear_of_the_bar(page)
                except AssertionError as err:
                    self.fail(f"{err} {self.stood(page)}")
        self.assertEqual(page.crashed, [])

    def test_in_a_long_fight_the_picked_one_stands_clear_of_the_bar(self):
        more = [{**eight()[3 + i % 2], "id": f"g{i}", "name": f"Goblin Warrior {10 + i}", "init": 0, "hp": 10, "hpMax": 10} for i in range(12)]
        page = self.fight(combatants=eight() + more)
        for _ in range(12):
            page.keyboard.press("ArrowDown")
            self.clear_of_the_bar(page)
        page.keyboard.press("d")
        self.until(page, FOCUS, "amount:g4")
        self.assertTrue(page.evaluate("() => { const r = document.activeElement.getBoundingClientRect(); return document.elementFromPoint(r.x + 5, r.y + 5) === document.activeElement; }"))
        # Tab goes on through the rows by itself, and stops above it too.
        for _ in range(12):
            page.keyboard.press("Tab")
            self.until(page, "() => { const n = document.activeElement; return !n.closest('.combatant') || n.getBoundingClientRect().bottom <= document.querySelector('[data-fight-bar]').getBoundingClientRect().top + 1; }")
        self.assertEqual(page.crashed, [])

    def test_on_a_narrow_screen_the_list_is_in_sight(self):
        page = self.fight()
        page.keyboard.press("ArrowUp")
        for _ in range(7):
            page.keyboard.press("ArrowDown")
        self.picked(page, "Bandit Captain")
        seen = "() => { const top = document.querySelector('[data-fight-bar]').getBoundingClientRect().top; return [...document.querySelectorAll('.combatant')].filter((n) => n.getBoundingClientRect().bottom <= top + 1).length; }"
        for w, least in ((1000, 6), (1180, 6), (800, 1)):
            page.set_viewport_size({"width": w, "height": 768})
            page.evaluate("() => scrollTo(0, 0)")
            self.assertGreaterEqual(page.evaluate(seen), least, w)
            if SHOTS:
                page.screenshot(path=str(Path(SHOTS) / f"d5-narrow-{w}.png"))
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), w)
        self.assertEqual(page.crashed, [])

    def test_the_bar_is_about_who_is_picked(self):
        page = self.fight()
        self.picked(page, "Kim Ironhand")
        for _ in range(6):
            page.keyboard.press("ArrowDown")
        self.picked(page, "Ogre")
        bar = page.locator("[data-fight-bar]")
        self.assertIn("Greatclub", bar.inner_text())
        self.assertEqual(page.locator(".combatant .acts").count(), 0, "what it can do stands in one place")
        bar.get_by_role("button", name="Greatclub").click()
        self.until(page, "() => document.querySelector('[data-fight-bar] .swings li')")
        bar.get_by_role("button", name="Harm").click()
        self.until(page, FOCUS, "amount:f3")
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("n")
        self.picked(page, "Bo Reed")          # the next turn is about the next one
        page.click(".turn-order button:has-text('Ogre')")
        page.wait_for_selector(".row-menu")
        self.picked(page, "Ogre")
        self.assertEqual(page.crashed, [])


class NewsUnderTheFinger(Fight):
    """News from the table draws the fight again between down and up: the press still counts, once."""

    def under(self, page, sel):
        page.wait_for_timeout(700)                    # what draws by itself is over
        b = place(page, sel)
        page.locator(sel).evaluate("(n) => { window.old = n; }")
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        page.mouse.down()
        kim = self.disk("characters", "kim")
        left = {**kim, "hp": {**kim["hp"], "current": kim["hp"]["current"] - 1}}
        self.assertEqual(self.request("PUT", "/api/characters/kim?changed=hp", left, token=self.dm).status, 200)
        self.until(page, "() => !window.old.isConnected")
        page.mouse.up()

    def test_an_attack_in_the_bar(self):
        page = self.fight()
        page.click(OGRE + " .c-hp", position={"x": 2, "y": 2})
        self.picked(page, "Ogre")
        self.under(page, "[data-fight-bar] .acts-list button:has-text('Greatclub')")
        self.until(page, "() => document.querySelectorAll('.swing').length === 1")
        page.wait_for_timeout(600)
        self.assertEqual(page.locator(".swing").count(), 1, "once")
        self.assertEqual(page.crashed, [])

    def test_a_name_and_a_button_of_the_bar(self):
        page = self.fight()
        self.under(page, "[data-keep='who:f3']")
        page.wait_for_selector(".row-menu")
        page.keyboard.press("Escape")
        self.under(page, "[data-keep='bar:harm']")
        self.until(page, FOCUS, "amount:f3")
        self.assertEqual(page.crashed, [])


class TheKeys(Fight):
    def test_reaction_move_and_the_scenes(self):
        page = self.fight()
        page.keyboard.press("ArrowDown")
        self.picked(page, "Bo Reed")
        page.keyboard.press("r")
        self.came(lambda: bool(self.fighter("p1").get("reacted")), True)
        page.keyboard.press("m")
        self.until(page, "() => document.querySelector('.row-menu-who')?.innerText.includes('Move Bo Reed')")
        page.keyboard.press("Escape")
        page.keyboard.press("]")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'fire'")
        page.keyboard.press("[")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'cellar'")
        page.keyboard.press("/")
        page.wait_for_selector(".find input")
        self.assertEqual(page.locator(".find").count(), 1)
        self.assertEqual(page.crashed, [])

    def test_no_key_while_typing_in_a_sheet_or_with_ctrl(self):
        page = self.fight()
        page.focus("[data-keep='amount:f3']")
        for key in ("r", "o", "m", "?", "]"):
            page.keyboard.press(key)
        page.evaluate("() => document.activeElement.blur()")
        for held in ("Control", "Alt", "Meta"):
            page.evaluate("(k) => { for (const key of ['r', 'o', 'm', ']']) document.body.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, [`${k}Key`]: true })); }",
                          {"Control": "ctrl", "Alt": "alt", "Meta": "meta"}[held])
        self.assertEqual(page.locator(".action-sheet, .row-menu").count(), 0)
        page.keyboard.press("?")
        page.wait_for_selector(".key-list")
        for key in ("r", "n", "]", "m"):
            page.keyboard.press(key)
        self.assertEqual(page.locator(".row-menu").count(), 0)
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.key-list')")
        # What was pressed did nothing: this is the first change.
        page.keyboard.press("ArrowDown")
        page.keyboard.press("r")
        self.came(lambda: bool(self.fighter("p1").get("reacted")), True)
        fight = self.disk("encounters", "current")
        self.assertEqual(([c["id"] for c in fight["combatants"] if c.get("reacted")], fight["turn"]), (["p1"], 0))
        self.assertEqual(page.input_value("[data-keep='scr:scene']"), "cellar")

    def test_the_brackets_that_a_mac_types_with_option(self):
        page = self.fight("fire")
        press = "(key) => !document.body.dispatchEvent(new KeyboardEvent('keydown', { key, altKey: true, bubbles: true, cancelable: true }))"
        on = "(it) => Object.defineProperty(navigator, 'platform', { get: () => it, configurable: true })"
        page.evaluate(on, "Win32")
        self.assertFalse(page.evaluate(press, "["), "Alt is held there")
        page.evaluate(on, "MacIntel")
        self.assertFalse(page.evaluate(press, "o"), "a letter with Option is no key of ours")
        self.assertTrue(page.evaluate(press, "["))
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'cellar'")
        self.assertEqual(page.crashed, [])

    def test_the_sheet_is_the_list_the_handler_goes_by(self):
        page = self.fight()
        page.keyboard.press("?")
        page.wait_for_selector(".key-list")
        shown = page.locator(".key-list dt").all_inner_texts()
        self.shots(page, "keys")
        got = page.evaluate("""async () => { const k = await import('/modes/dm/desk-keys.js'), d = await import('/modes/dm/draft-keys.js'); const all = k.allKeys();
          return { shows: all.map((x) => x.shows), idle: all.filter((x) => !x.run && !x.by).length, twice: k.KEYS.flatMap((x) => x.keys).filter((x, i, l) => l.indexOf(x) !== i), draft: d.DRAFT_KEYS.map((x) => x.shows || x.keys[0].toUpperCase()) }; }""")
        self.assertEqual(shown, got["shows"])
        self.assertEqual((got["idle"], got["twice"], got["draft"]), (0, [], ["Enter", "R", "Esc"]))
        for key in ("D", "H", "C", "R", "M", "O", "[", "]", "/", "?", "N", "S", "A", "E", "T", "Space"):
            self.assertIn(key, shown)
        self.assertEqual(page.crashed, [])

    def test_r_is_the_drafts_while_it_has_the_hand(self):
        page = self.fight()
        page.evaluate("""async () => { const { asDraft } = await import('/modes/dm/draft-keys.js'); window.did = [];
          const node = document.createElement('div'); node.textContent = 'A draft';
          document.querySelector('.desk-middle').prepend(asDraft(node, { key: 'x', name: 'x', keep: () => window.did.push('keep'), another: () => window.did.push('another'), drop: () => window.did.push('drop') }));
          node.focus(); }""")
        for key in ("r", "Enter", "Escape"):
            page.keyboard.press(key)
        self.assertEqual(page.evaluate("window.did"), ["another", "keep", "drop"])
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("r")
        self.came(lambda: bool(self.fighter("p0").get("reacted")), True)
        self.assertEqual(page.evaluate("window.did"), ["another", "keep", "drop"], "without the hand the draft is told nothing")


class TheTalk(Fight):
    def setUp(self):
        super().setUp()
        tie = lambda i, to, says, **more: {"id": f"tie-{i}", "to": {"kind": to[0], "id": to[1]}, "words": says, "way": "out", "feeling": 0, "shown": False, **more}          # noqa: E731
        self.keep("npcs", {"id": "orla", "name": "Orla Venn", "campaignId": "c", "shown": True, "notes": ["She sold the bell."], "disposition": 0,
                           "ties": [tie("a", ("people", "marl"), "sister of", feeling=1, shown=True), tie("b", ("people", "senn"), "owes", feeling=-1), tie("c", ("heroes", "kim"), "is afraid of", feeling=-1)]})
        self.keep("npcs", {"id": "marl", "name": "Old Marl", "campaignId": "c", "shown": True, "notes": [], "disposition": 2, "ties": [tie("d", ("people", "tam"), "hides")]})
        self.keep("npcs", {"id": "senn", "name": "Captain Senn", "campaignId": "c", "shown": False, "notes": [], "disposition": 0})
        self.keep("npcs", {"id": "tam", "name": "Tam", "campaignId": "c", "shown": False, "notes": [], "disposition": 0})
        self.keep("pages", book_page("tower2", "The Net Loft", 50, {"text": "[Orla Venn](people/orla) sleeps here."}))

    def middle(self, page, name):
        self.until(page, "(n) => document.querySelector('[data-talk-web] .web-node.is-middle')?.textContent === n", name)

    def test_who_is_on_stage_stands_in_the_middle(self):
        page = self.fight("fire")
        self.tab(page, "Talk")
        self.middle(page, "Orla Venn")
        web = page.locator("[data-talk-web]")
        self.assertEqual(sorted(web.locator(".web-node[data-key]").evaluate_all("l => l.map((n) => n.dataset.key)")),
                         ["heroes/kim", "people/marl", "people/orla", "people/senn", "places/fire", "places/tower2"])
        # What the DM alone knows says so: in the picture, and in words.
        self.assertEqual(web.locator(".web-tie .web-secret").count(), 2)
        self.assertEqual(web.locator(".talk-web-words .chip").all_inner_texts(), ["secret", "secret"])
        self.assertIn("is-hidden", web.locator(".web-node[data-key='people/senn']").get_attribute("class"))
        # The talk is under it, as it was.
        self.assertGreater(page.locator("[data-talk]").bounding_box()["y"], web.bounding_box()["y"])
        self.shots(page, "talk")
        web.locator(".web-node[data-key='people/marl']").click()
        self.middle(page, "Old Marl")
        self.assertEqual(web.locator(".web-node[data-key='people/tam']").count(), 1)
        page.click("[data-keep='talkweb:back']")
        self.middle(page, "Orla Venn")
        page.locator(".talk-web-words .web-name:text-is('Captain Senn')").focus()
        page.keyboard.press("Enter")
        self.middle(page, "Captain Senn")
        page.click("[data-keep='talkweb:steps']")
        self.until(page, "() => document.querySelector(\"[data-talk-web] .web-node[data-key='people/marl']\")")
        self.shots(page, "talk-far")
        self.assertEqual(page.crashed, [])

    def test_a_tie_added_there_is_in_the_picture(self):
        page = self.fight("fire")
        self.tab(page, "Talk")
        self.middle(page, "Orla Venn")
        page.click("[data-keep='talkweb:add']")
        page.click(".web [data-at='add']")
        page.select_option(".action-sheet select", "people/tam")
        page.click(".action-sheet button:text-is('Next')")
        page.fill(".action-sheet input[type=text]", "brother of")
        page.click(".action-sheet button:text-is('Add it')")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        page.click(".web button:text-is('Close')")
        self.until(page, "() => document.querySelector(\"[data-talk-web] .web-node[data-key='people/tam']\") && document.querySelector('.talk-web-words').innerText.includes('brother of Tam')")
        self.assertEqual(page.crashed, [])

    def test_a_page_that_names_somebody_is_said_as_that(self):
        self.keep("pages", book_page("tower2", "The Net Loft", 50, {"text": "Nobody here has ever met [Orla Venn](people/orla)."}))
        page = self.fight("fire")
        self.tab(page, "Talk")
        self.middle(page, "Orla Venn")
        said = page.inner_text(".talk-web-words")
        self.assertIn("Orla Venn is named on the page The Net Loft", said)
        self.assertNotIn("is at", said + " ".join(page.locator("[data-talk-web] .web-tie").evaluate_all("l => l.map((n) => n.dataset.says)")))

    def test_the_picture_follows_the_talk(self):
        page = self.fight("cellar")
        self.tab(page, "Talk")
        self.assertIn("Nobody is on stage", page.inner_text("[data-talk-web]"))
        self.keep("scenes", talk(cast=["marl", "orla"], speaker="marl"))
        page.reload()
        # While somebody talks the talk has the room, and the picture is behind its fold.
        page.click("[data-keep='scr:fold:talkweb'] > summary")
        self.middle(page, "Old Marl")
        self.assertIn("On stage now", page.inner_text("[data-talk-web]"))
        self.shows(page, "Old Marl sounds like", "[aria-label='What they say']")
        page.locator("[data-talk] .talk-who button").last.click()
        self.middle(page, "Orla Venn")
        self.shows(page, "Orla Venn sounds like", "[aria-label='What they say']")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
