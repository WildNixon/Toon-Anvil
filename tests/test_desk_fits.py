"""The DM's Screen is made for a PC: what is needed at the table is in sight at 1366 by 768, on every tab.

    python3 -m unittest tests.test_desk_fits -v
"""
from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

import tests.test_life as life
import tests.test_words as words
from tests.test_campaign_heights import FOLK, GUILD, MAP, QUEST, WATCH, WORLD
from tests.test_link import hero
from tests.test_screen import Bell, page as book_page

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
SHOTS = os.environ.get("DM_SHOTS")          # a folder: then a picture of every tab is kept for a person to look at
TABS = {"main": "Main", "combat": "Combat", "out": "Out of combat", "talk": "Talk", "campaign": "Campaign"}
LAPTOP, LARGE = (1366, 768), (1920, 1080)
# What a browser leaves of such a screen: its tabs, its address and the bar of the system take the rest.
WINDOWS = ((1366, 650), (1280, 680), (1920, 950))

ALOUD = ("Salt wind blows through a cracked bell. Something shuffles in the dark below, stops, and shuffles again. The floor is wet, and the wet has a smell of old iron and of fish.\n\n"
         "Above you the tower goes up into a grey light. A rope as thick as a wrist hangs down the middle of it and ends a little too high to reach. The stair along the wall has lost every third step, "
         "and where the steps are gone somebody has laid planks. The planks are new.\n\nOn the far side stands a door of ship's timber, banded with green copper. Salt has grown over the hinges like frost. "
         "Through the gap under it comes a light that moves, as if somebody walked up and down behind it with a lamp, and a voice that counts under its breath: eleven, twelve, eleven, twelve.\n\n"
         "The bell itself lies on its side in the middle of the room. It is taller than you are. A crack runs from the lip to the crown, and somebody has begun to fill it with lead.")
BEHIND = ("The tower was built by the Salt Folk in the year the harbour froze, and it has been a lighthouse, a prison and a store for salt. " * 6
          + "\n\nTwo Goblin Warriors and an [Ogre](monsters/ogre) sleep in the room behind the door. " + "The lamp is an old ship's lamp and burns fish oil. " * 5)
CHECKS = "\n\n".join([
    "A character who makes a successful DC 14 Dexterity (Acrobatics) check swings across on the rope. On a failed check, the character falls and takes 7 (2d6) bludgeoning damage.",
    "A DC 12 Intelligence (History) check tells whose bell it was, and who took it out of the sea.",
    "A successful DC 15 Wisdom (Perception) check hears that there are two voices behind the door, and that one of them is a child's.",
    "A DC 13 Strength (Athletics) check rolls the bell aside. On a failed check, it rings, and everybody in the tower is awake.",
    "A DC 16 Intelligence (Investigation) check finds the wax tablets that somebody hid under the lead.",
    "A DC 13 Charisma (Persuasion) check gets the woman with the lamp to open the door by herself."])
FOLKS = [("orla", "Orla Venn", "She sold the bell and has been sorry ever since."), ("tam", "Tam Reed", "He counts the tides and trusts nobody who does not."),
         ("mott", "Old Mott", "Keeper of the lamp. He is deaf in one ear and says so when it suits him."), ("sela", "Sela Quick", "A diver of the Tide Guild, paid by the day."),
         ("brand", "Brother Brand", "He wants the bell to ring once more before he dies.")]
WHO = " ".join(f"[{name}](people/{pid}) is here." for pid, name, _ in FOLKS)
TRAP = ("Trap. The third step is trapped. A successful DC 15 Wisdom (Perception) check shows a wire, and a DC 13 Dexterity (Sleight of Hand) check cuts it. "
        "When somebody steps on it, a grate falls: DC 13 Dexterity saving throw, or 10 (3d6) piercing damage.")
SCENE = book_page("full", "The Bell Tower", 5, {"text": ALOUD, "as": "read"}, {"text": BEHIND}, {"text": CHECKS}, {"text": TRAP}, {"text": WHO}, {"text": "If the party rings the bell, two more goblins arrive on round 3.\n\nIf they knock, the counting stops."},
                  run={"lines": [{"id": "l1", "tab": "out", "kind": "own", "when": "they wait until dark", "text": "The lamp goes out, and whoever carried it comes up the stair to look.", "by": "dm"},
                                 {"id": "l2", "tab": "talk", "kind": "own", "when": "they ask about the lead", "text": "Mott bought it from the guild and will not say what for.", "by": "dm"},
                                 {"id": "l3", "tab": "combat", "kind": "lost", "when": "the party loses", "text": "The goblins take the lamp and shut the door behind them.", "by": "dm"}]})
NEXT = book_page("after", "The Lead Room", 6, {"text": "The room behind the door is low and warm. " + ALOUD, "as": "read"}, {"text": BEHIND})
HEROES = [("kim", "Kim Ironhand"), ("bo", "Bo Reed"), ("ada", "Ada Thornbury"), ("lio", "Lio Marsh"), ("wren", "Wren of the Low Fields")]
FOES = [("Goblin Warrior 1", "goblin-warrior", 7, 10, []), ("Goblin Warrior 2", "goblin-warrior", 0, 10, []), ("Ogre", "ogre", 41, 68, ["Prone"])]


def fighters(foes=FOES):
    return ([{"id": f"p{i}", "name": name, "side": "ally", "kind": "pc", "characterId": cid, "ac": 15, "hp": 28 - 5 * i, "hpMax": 28, "init": 18 - i, "conditions": ["Poisoned"] if i == 3 else []} for i, (cid, name) in enumerate(HEROES)]
            + [{"id": f"f{i}", "name": name, "side": "enemy", "kind": "monster", "monsterId": mid, "ac": 15, "hp": hp, "hpMax": most, "init": 9 - i, "conditions": has} for i, (name, mid, hp, most, has) in enumerate(foes)])


class Desk(Bell):
    """A full evening: a scene with much in it, five heroes, five people, eight in the fight, a world with clocks."""
    running, played = life.Row.running, life.Row.played
    UNFOLDED = []

    def full(self, tab="main", size=LAPTOP, run=True, fight=True, foes=FOES, play=True):
        for cid, name in HEROES[1:]:
            self.keep("characters", hero(cid, name))
        for pid, name, note in FOLKS:
            self.keep("npcs", {"id": pid, "name": name, "campaignId": "c", "shown": False, "notes": [note], "disposition": 0})
        self.keep("campaigns", {**WORLD, "factions": [FOLK, GUILD, WATCH], "screen": {"root": "root", "scene": "full"}})
        self.keep("maps", MAP)
        self.keep("pages", QUEST)
        self.keep("pages", SCENE)
        self.keep("pages", NEXT)
        if fight:
            self.keep("encounters", {"id": "current", "fightId": "x1", "name": "The Bell Tower", "started": True, "round": 2, "turn": 0, "edit": 3, "by": "x", "combatants": fighters(foes)})
        if play:
            self.host()
            self.played()
        page = self.page(role="dm", last="kim", token=self.dm if play else None)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.set_viewport_size({"width": size[0], "height": size[1]})
        page.goto(f"{self.base}/#dm-screen/{tab}")
        page.wait_for_selector("main [data-rendered='dm-screen'] .desk")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\")?.value === 'full'")
        if self.running(page) != run:
            page.click("[data-keep='scr:run']")
            self.until(page, "(on) => document.querySelector(\"[data-keep='scr:run']\").getAttribute('aria-pressed') === String(on)", run)
        self.to(page, tab)
        return page

    def to(self, page, tab):
        page.click(f"#modes [data-place='{tab}']")
        page.wait_for_selector(f".scr-body[aria-label='{TABS[tab]}']")
        if tab == "campaign":
            page.wait_for_selector(".heights-host:not([aria-busy]) .heights")
        page.evaluate("() => document.fonts.ready.then(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))))")

    def shot(self, page, name):
        if not SHOTS:
            return
        for theme in ("light", "dark"):
            page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
            page.screenshot(path=str(Path(SHOTS) / f"d5a-{name}-{theme}.png"))
        page.evaluate("() => { document.documentElement.dataset.theme = 'light'; }")

    # What is on the screen now, for a tab that fits.
    LIES = """() => { const d = document.documentElement; const q = (s) => document.querySelector(s); const mid = q('.desk-middle');
      const shown = (n) => n && n.getClientRects().length;
      return { page: d.scrollHeight - innerHeight, wide: d.scrollWidth - innerWidth, middle: mid.scrollHeight - mid.clientHeight,
        columns: [...document.querySelectorAll('.desk > :is(.desk-middle, .desk-read, .desk-side)')].filter((n) => shown(n)).length, inWork: q('.fit-work') ? getComputedStyle(q('.fit-work')).gridTemplateColumns.split(' ').length : 0,
        small: [...document.querySelectorAll('.desk *')].filter((n) => shown(n) && !n.closest('svg') && [...n.childNodes].some((c) => c.nodeType === 3 && c.data.trim()) && parseFloat(getComputedStyle(n).fontSize) < 13).map((n) => n.outerHTML.slice(0, 80)),
        out: [...document.querySelectorAll('main *')].filter((n) => { const r = n.getBoundingClientRect(); if (!r.width || r.right <= innerWidth + 1) return false;
          for (let p = n.parentElement; p; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible') return false; return true; }).map((n) => n.outerHTML.slice(0, 80)) }; }"""
    # Wholly in the window, and not cut by a box that scrolls.
    SEEN = """(sel) => { const all = [...document.querySelectorAll(sel)].filter((n) => n.getClientRects().length); return all.length > 0 && all.every((n) => { let r = n.getBoundingClientRect(); r = { top: r.top, bottom: r.bottom, left: r.left, right: r.right };
      if (r.top < -1 || r.bottom > innerHeight + 1 || r.left < -1 || r.right > innerWidth + 1) return false;
      for (let p = n.parentElement; p; p = p.parentElement) { const o = getComputedStyle(p); if (o.overflowY === 'visible' && o.overflowX === 'visible') continue; const b = p.getBoundingClientRect();
        if (r.top < b.top - 1 || r.bottom > b.bottom + 1 || r.left < b.left - 1 || r.right > b.right + 1) return false; } return true; }); }"""
    # As wide as the widest letters another system may put in their place.
    OTHER_FONTS = "* { font-family: 'DejaVu Sans', Verdana, sans-serif !important; }"
    NEEDED = {"main": [".scr-tiles", ".desk-party .party-now"], "combat": [".turn-order", "[data-keep='fight:next']", ".call-start button", ".combatant", "[data-fight-bar]"],
              "out": [".scr-check-head", ".is-trap .scr-pair", ".desk-party .party-now"], "talk": ["[aria-label='What the book asks for'] .scr-check-head", ".desk-party .party-now"],
              "campaign": ["[data-fit='place']", ".desk-party .party-now"]}


class Fits(Desk):
    def heights(self, page):
        for h in ("world", "region", "place"):
            page.click(f"[data-keep='height:{h}']")
            page.wait_for_selector(f"[data-fit='{h}']")
            yield h

    def fits(self, page, where):
        got = page.evaluate(self.LIES)
        self.assertLessEqual(got["page"], 0, f"{where}: the page scrolls")
        self.assertLessEqual(got["wide"], 0, f"{where}: it is wider than the window")
        self.assertLessEqual(got["middle"], 1, f"{where}: the middle scrolls")
        self.assertEqual(got["out"], [], where)
        self.assertEqual(got["small"], [], f"{where}: letters under 13px")
        return got

    def test_every_tab_fits_while_a_session_runs(self):
        for size in (LAPTOP, LARGE):
            page = self.full(size=size)
            for tab in TABS:
                self.to(page, tab)
                got = self.fits(page, f"{tab} at {size}")
                # The work on a laptop is two columns beside the side, on a large screen one beside two.
                self.assertLessEqual(got["columns"] + max(got["inWork"], 1) - 1, 3, tab)
                self.assertEqual(got["columns"], 3 if size == LARGE else 2)
                for sel in self.NEEDED[tab]:
                    self.assertTrue(page.evaluate(self.SEEN, sel), f"{tab}: {sel} is not wholly in sight")
                self.shot(page, f"{tab}-{size[0]}")
            for h in self.heights(page):
                self.fits(page, f"{h} at {size}")
                self.shot(page, f"{h}-{size[0]}")
            self.assertEqual(page.crashed, [])
            page.context.close()

    def test_the_same_is_in_sight_in_the_window_a_browser_leaves(self):
        page = self.full()
        for size in WINDOWS:
            page.set_viewport_size({"width": size[0], "height": size[1]})
            for tab in TABS:
                self.to(page, tab)
                self.fits(page, f"{tab} at {size}")
                for sel in self.NEEDED[tab]:
                    self.assertTrue(page.evaluate(self.SEEN, sel), f"{tab} at {size}: {sel} is not wholly in sight")
                self.shot(page, f"{tab}-{size[0]}x{size[1]}")

    CAMP = {**WORLD, "factions": [FOLK, GUILD, WATCH], "screen": {"root": "root", "scene": "full"}, "active": True}

    def at_rest(self, state, scene="full", fight=None, play=True, needs=(), **camp):
        """Every tab in Run, with no fight that goes on."""
        page = self.full("combat", fight=False, play=play)
        if fight is not None:
            self.keep("encounters", {"id": "current", "fightId": "x1", "name": "The Bell Tower", "started": False, "round": 0, "turn": 0, "edit": 3, "by": "x", "combatants": fight})
        self.keep("campaigns", {**self.CAMP, **camp})
        if scene is None:
            for file in (self.sandbox.data / "pages").glob("*.json"):
                file.unlink()
        page.evaluate("(id) => localStorage.setItem('toonanvil.readaway', id)", self.CAMP["id"])
        page.reload()
        page.wait_for_selector("main [data-rendered='dm-screen'].is-fit .desk")
        self.until(page, "(id) => (document.querySelector(\"[data-keep='scr:scene']\")?.value ?? null) === id", scene)
        for size in (LAPTOP, (1366, 650), (1280, 680), LARGE):
            page.set_viewport_size({"width": size[0], "height": size[1]})
            for tab in TABS:
                self.to(page, tab)
                self.shot(page, f"{state}-{tab}-{size[0]}x{size[1]}")
                # At its end Main is the board of the end, a page to read.
                if tab == "main" and not play:
                    continue
                self.fits(page, f"{state}: {tab} at {size}")
                for sel in needs if tab == "combat" else ():
                    self.assertTrue(page.evaluate(self.SEEN, sel), f"{state} at {size}: {sel} is not wholly in sight")
            for h in self.heights(page) if scene else ():
                self.fits(page, f"{state}: {h} at {size}")
        self.assertEqual(page.crashed, [])

    def test_every_tab_fits_before_the_foes_are_in(self):
        self.at_rest("waits", needs=("[data-keep='scr:foes']",))

    def test_every_tab_fits_with_only_the_heroes_in(self):
        self.at_rest("heroes", fight=fighters([]), needs=("[data-keep='scr:foes']",))

    def test_every_tab_fits_before_anybody_rolled(self):
        self.at_rest("rolls", fight=fighters(), needs=(".fight-head button",))

    def test_every_tab_fits_in_a_scene_with_no_foes(self):
        self.keep("pages", book_page("quiet", "The Long Stair", 7, {"text": ALOUD, "as": "read"}, {"text": "Nobody is here."}))
        self.at_rest("quiet", scene="quiet", screen={"root": "root", "scene": "quiet"})

    def test_what_foes_are_added_with_stays_until_the_fight_begins(self):
        self.keep("pages", book_page("quiet", "The Long Stair", 7, {"text": ALOUD, "as": "read"}, {"text": "Nobody is here."}))
        page = self.full("combat", fight=False)
        page.select_option("[data-keep='scr:scene']", "quiet")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'quiet' && !document.querySelector(\"[data-fit='combat']\")")
        self.to(page, "combat")
        for n, name in enumerate(("Ogre", "Wolf"), 1):
            page.fill(".fit-work [data-keep='monster-search']", name)
            page.click(f".fit-work .builder-found button:text-matches('^{name} \\\\(')")
            self.until(page, "(n) => document.querySelectorAll('.combatant').length === n", n)
            self.fits(page, f"{n} added by hand")
        page.get_by_role("button", name="Roll initiative & start").click()
        self.until(page, "() => !document.querySelector('.fit-work .builder') && document.querySelector('.fit-folds .builder')")
        self.fits(page, "the fight is on")
        self.assertEqual(page.crashed, [])

    def test_every_tab_fits_with_no_scene(self):
        self.at_rest("bare", scene=None)

    def test_every_tab_fits_in_a_campaign_that_is_finished(self):
        self.at_rest("over", play=False, life={"finishedAt": "2026-01-02T00:00:00Z"})

    def test_every_tab_fits_in_a_campaign_that_is_put_away(self):
        self.at_rest("away", play=False, active=False, life={"finishedAt": "2026-01-02T00:00:00Z", "putAwayAt": "2026-01-03T00:00:00Z"})

    def test_whoever_is_up_is_in_sight_in_a_long_fight(self):
        many = [(f"Goblin Warrior {i}", "goblin-warrior", 10, 10, []) for i in range(1, 12)]
        page = self.full("combat", foes=many)
        up = "() => document.querySelector('.turn-one[data-who]') && document.querySelector('.turn-order [aria-current=true] .turn-name').textContent"
        list_at = "() => document.querySelector('.order').scrollTop"
        seen = "() => (" + self.SEEN + ")('.combatant.is-active')"
        for _ in range(15):
            was = page.evaluate(up)
            page.keyboard.press("n")
            self.until(page, "(was) => document.querySelector('.turn-order [aria-current=true] .turn-name').textContent !== was", was)
            self.until(page, seen)
        self.assertEqual(page.evaluate(up), "Goblin Warrior 11")
        # Looking at somebody else is not taken back by a drawing in the same turn.
        self.assertGreater(page.evaluate(list_at), 0)
        page.evaluate("() => { document.querySelector('.order').scrollTop = 0; }")
        self.to(page, "talk")
        self.to(page, "combat")
        self.assertEqual(page.evaluate(list_at), 0)

    def test_the_next_scene_is_read_from_its_beginning(self):
        page = self.full("out")
        at = "(name) => document.querySelector(`[aria-label='${name}']`).scrollTop"
        for tab, name in (("out", "Read aloud"), ("main", "Playing now")):
            self.to(page, tab)
            page.evaluate("(name) => { const b = document.querySelector(`[aria-label='${name}']`); b.scrollTop = b.scrollHeight; }", name)
            was = page.evaluate(at, name)
            self.assertGreater(was, 20)
            page.keyboard.press("]")
            self.until(page, "(name) => document.querySelector(`[aria-label='${name}']`).innerText.includes('low and warm')", name)
            self.assertEqual(page.evaluate(at, name), 0)
            page.keyboard.press("[")
            self.until(page, "(name) => !document.querySelector(`[aria-label='${name}']`).innerText.includes('low and warm')", name)
            self.assertEqual(page.evaluate(at, name), was)

    def test_it_fits_with_the_wider_letters_of_another_system(self):
        page = self.full()
        page.add_style_tag(content=self.OTHER_FONTS)
        for size in (LAPTOP, LARGE):
            page.set_viewport_size({"width": size[0], "height": size[1]})
            for tab in TABS:
                self.to(page, tab)
                got = page.evaluate(self.LIES)
                self.assertLessEqual(max(got["page"], got["wide"]), 0, f"{tab} at {size}")
                self.assertLessEqual(got["middle"], 1, f"{tab} at {size}")
                self.assertEqual(got["out"], [], tab)
            self.to(page, "combat")
            self.assertTrue(page.evaluate(self.SEEN, "[data-fight-bar]"))

    def test_nothing_is_cut_off_in_a_narrower_window(self):
        page = self.full()
        for width in (1920, 1800, 1799, 1200, 1199, 1100, 1000, 800):
            page.set_viewport_size({"width": width, "height": 768})
            for tab in TABS:
                self.to(page, tab)
                got = page.evaluate(self.LIES)
                self.assertLessEqual(got["wide"], 0, f"{tab} at {width}")
                self.assertEqual(got["out"], [], f"{tab} at {width}")
                self.assertEqual(page.locator(".is-fit").count(), 1 if width >= 1200 else 0)
                if tab == "combat" and width >= 1200:
                    self.assertLessEqual(page.evaluate("() => { const o = document.querySelector('.order'); return o.scrollWidth - o.clientWidth; }"), 1, f"a row of the fight is cut at {width}")
                if width < 1200:
                    self.assertFalse(page.locator(".desk-handle").first.is_visible())
                    under = page.evaluate("() => document.querySelector('.desk-party').getBoundingClientRect().top >= document.querySelector('.scr-body').getBoundingClientRect().bottom - 1")
                    self.assertTrue(under, f"{tab} at {width}: the side goes under the work")

    def test_set_up_is_the_long_page_it_was(self):
        page = self.full("out", run=False)
        self.assertEqual(page.locator(".fit").count(), 0)
        got = page.evaluate(self.LIES)
        self.assertGreater(got["page"], 0)
        self.assertLessEqual(got["wide"], 0)

    def test_set_up_on_a_large_screen_has_its_width_for_the_work(self):
        page = self.full("main", size=LARGE, run=False)
        for tab in ("main", "combat", "out", "talk"):
            self.to(page, tab)
            self.assertEqual(page.locator(".desk-read").count(), 0)
            # Beside the work stand its own boxes, and beside those the side: three.
            self.assertEqual(page.evaluate("() => getComputedStyle(document.querySelector('.cockpit')).gridTemplateColumns.split(' ').length"), 2, tab)
        self.to(page, "out")
        self.assertIn("Salt Folk", page.locator(".scr-body").inner_text())
        page.click("[data-keep='scr:run']")
        page.wait_for_selector(".desk-read")

    def test_a_fold_says_what_is_in_it_and_opens_in_sight(self):
        page = self.full("combat")
        says = {s.split("\n")[0]: s for s in page.locator(".tuck > summary").all_inner_texts()}
        folds = page.evaluate("() => [...document.querySelectorAll('.tuck')].map((d) => [d.querySelector('strong').textContent, d.querySelector('summary span')?.textContent || '', d.open])")
        self.assertTrue(says)
        for name, what, is_open in folds:
            self.assertTrue(what, f"{name} says nothing of what is in it")
            self.assertFalse(is_open, name)
        self.assertIn(["When it turns", "If the party rings the bell, two more goblins arrive on round 3, If the party loses", False], folds)
        page.click("[data-keep='scr:fold:turns'] > summary")
        self.until(page, "() => { const r = document.querySelector('[data-keep=\"scr:fold:turns\"] .panel').getBoundingClientRect(); return r.height > 0 && r.top < innerHeight; }")
        self.assertEqual(page.evaluate("() => document.documentElement.scrollHeight - innerHeight"), 0)

    def test_the_third_column_is_what_is_read(self):
        page = self.full("out", size=LARGE)
        read = page.locator(".desk-read")
        self.assertIn("Salt wind blows", read.inner_text())
        self.assertNotIn("Salt wind blows", page.locator(".desk-middle").inner_text())
        self.assertIn("Fold the side column", read.inner_text())
        # What was looked up stands there too, and nowhere else.
        page.click(".desk-party [data-tells='hero:ada']")
        page.wait_for_selector(".desk-read .beside:not([hidden])")
        self.assertEqual(page.locator(".beside").count(), 1)
        self.assertIn("Passive Perception", page.locator(".desk-read .beside").inner_text())
        most = page.evaluate("""() => { const p = document.querySelector('.desk-read .scr-aloud p, .desk-read .scr-aloud'); const t = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); let n; let most = 0; const r = document.createRange();
          while ((n = t.nextNode())) { let top = null; let run = 0; for (let i = 0; i < n.length; i += 1) { r.setStart(n, i); r.setEnd(n, i + 1); const y = r.getBoundingClientRect().top; if (y !== top) { top = y; run = 0; } most = Math.max(most, run += 1); } } return most; }""")
        self.assertGreater(most, 20)
        self.assertLessEqual(most, 78)
        page.set_viewport_size({"width": 1790, "height": 1000})
        self.until(page, "() => !document.querySelector('.desk-read') && document.querySelector('.desk-middle').innerText.includes('Salt wind blows')")

    def test_columns_are_dragged_moved_by_keys_put_back_and_remembered(self):
        page = self.full()
        side = lambda: round(page.locator(".desk-side").bounding_box()["width"])
        handle = page.locator(".desk-handle[data-column='side']")
        usual = side()

        def drag(by):
            b = handle.bounding_box()
            x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + by / 2, y)
            page.mouse.move(x + by, y)
            page.mouse.up()
        drag(-60)
        self.assertEqual(side(), usual + 60)
        self.assertEqual(handle.get_attribute("aria-valuenow"), str(usual + 60))
        handle.press("ArrowRight")
        self.assertEqual(side(), usual + 44)
        # Never so narrow or so wide that something breaks.
        for by in (900, -900):
            drag(by)
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
            self.assertGreaterEqual(side(), 270)
            self.assertGreaterEqual(page.locator(".desk-middle").bounding_box()["width"], 700)
        drag(500)
        handle.press("ArrowLeft")
        kept = side()
        page.reload()
        page.wait_for_selector(".desk-handle")
        self.until(page, "(w) => Math.round(document.querySelector('.desk-side').getBoundingClientRect().width) === w", kept)
        # A large screen has widths of its own.
        page.set_viewport_size({"width": LARGE[0], "height": LARGE[1]})
        page.wait_for_selector(".desk-read")
        self.assertEqual((side(), round(page.locator(".desk-read").bounding_box()["width"])), (340, 460))
        page.locator(".desk-handle[data-column='read']").press("ArrowLeft")
        self.assertEqual(round(page.locator(".desk-read").bounding_box()["width"]), 476)
        page.set_viewport_size({"width": LAPTOP[0], "height": LAPTOP[1]})
        self.until(page, "() => !document.querySelector('.desk-read')")
        self.assertEqual(side(), kept)
        handle.dblclick()
        self.assertEqual(side(), usual)

    def test_the_side_stays_under_the_head_whatever_rows_stand_in_it(self):
        page = self.full("main", run=False)
        under = "() => { const h = document.querySelector('.chrome').getBoundingClientRect().bottom, s = document.querySelector('.desk-side').getBoundingClientRect(); return scrollY > 300 && s.top >= h && s.top <= h + 24 && s.bottom <= innerHeight; }"
        title = "() => { const b = document.querySelector('[data-keep=\"helper:fold\"]'), r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }"
        clock = "(off) => { document.querySelector('.world-clock').hidden = off; }"
        for size in (LAPTOP, (1366, 650), LARGE):
            page.set_viewport_size({"width": size[0], "height": size[1]})
            for tab in TABS:
                with self.subTest(size=size, tab=tab):
                    self.to(page, tab)
                    self.assertTrue(page.is_visible(".world-clock"))
                    page.evaluate("() => { document.querySelector('.desk').style.minHeight = '2400px'; window.scrollTo(0, 600); }")
                    self.until(page, under)
                    self.assertTrue(page.evaluate(title), "its title can be read and pressed")
                    # A row goes, and comes back.
                    page.evaluate(clock, True)
                    self.until(page, under)
                    page.evaluate(clock, False)
                    self.until(page, under)

    def test_two_windows_do_not_take_each_others_widths(self):
        small = self.full()
        large = small.context.new_page()
        large.set_viewport_size({"width": LARGE[0], "height": LARGE[1]})
        large.goto(f"{self.base}/#dm-screen/main")
        large.wait_for_selector(".desk-read")
        large.locator(".desk-handle[data-column='read']").press("ArrowLeft")
        small.locator(".desk-handle[data-column='side']").press("ArrowLeft")
        self.assertEqual(small.evaluate("() => JSON.parse(localStorage.getItem('toonanvil.desk'))"), {"large": {"read": 476}, "laptop": {"side": 336}})

    def test_space_is_the_next_thing_after_a_column_was_dragged(self):
        page = self.full("combat")
        b = page.locator(".desk-handle[data-column='side']").bounding_box()
        page.mouse.move(b["x"] + 8, b["y"] + 200)
        page.mouse.down()
        page.mouse.move(b["x"] - 32, b["y"] + 200)
        page.mouse.up()
        page.wait_for_selector(".life:not([data-waits]) .life-go")
        page.keyboard.press("Space")
        self.until(page, "() => document.querySelector('.turn-order [aria-current=true] .turn-name').textContent === 'Bo Reed'")

    def test_space_is_the_next_thing_in_a_box_with_nothing_to_scroll(self):
        # Tall enough that the people of the scene, who stand over this box, leave it nothing to scroll.
        page = self.full("out", size=(1366, 2000))
        page.wait_for_selector(".life:not([data-waits]) .life-go")
        self.assertTrue(page.evaluate("() => { const b = document.querySelector('[aria-label=\"If they...\"]'); b.tabIndex = 0; b.focus(); return b === document.activeElement && b.scrollHeight <= b.clientHeight; }"))
        page.keyboard.press("Space")
        self.until(page, "() => document.querySelector('.life-next').textContent.includes('Bo Reed')")

    def test_what_is_called_for_is_seen_though_the_side_was_folded(self):
        page = self.full("out", size=LARGE)
        page.keyboard.press("b")
        self.assertFalse(page.locator(".desk-side").is_visible())
        # What is looked up stands in the third column, so the side stays folded.
        page.click(".scr-check [data-tells='check:0']")
        page.wait_for_selector(".desk-read .beside:not([hidden])")
        self.assertFalse(page.locator(".desk-side").is_visible())
        # A table is open, so the check goes to the phones and its answers stand on the tab itself: the side stays folded.
        page.click(".scr-check:has([data-tells='check:0']) button:has-text('Ask')")
        page.wait_for_selector(".scr-asked")
        self.assertTrue(page.evaluate(self.SEEN, ".scr-asked-head"))
        self.assertFalse(page.locator(".desk-side").is_visible())
        # A total that is typed is typed in the fold, and that brings the side back.
        page.click("[data-keep='scr:asked:type']")
        page.wait_for_selector(".desk-side", state="visible")

    def test_the_side_is_folded_by_a_press_and_a_key(self):
        page = self.full("combat")
        side = page.locator(".desk-side")
        page.click("[data-keep='scr:side']")
        self.assertFalse(side.is_visible())
        self.assertEqual(page.locator("[data-keep='scr:side']").get_attribute("aria-expanded"), "false")
        self.assertIn("Show the side", page.locator("[data-keep='scr:side']").inner_text())
        page.reload()
        page.wait_for_selector(".desk.is-side-shut")
        page.keyboard.press("b")
        self.assertTrue(side.is_visible())
        page.keyboard.press("b")
        self.assertFalse(side.is_visible())
        # What was asked for is not put where nobody sees it.
        page.keyboard.press("a")
        self.assertTrue(side.is_visible())
        page.keyboard.press("Escape")
        page.locator("body").focus()
        page.evaluate("document.activeElement.blur()")
        page.keyboard.press("b")
        self.assertFalse(side.is_visible())
        self.to(page, "out")
        page.click(".scr-check [data-tells='check:0']")
        page.wait_for_selector(".desk-side .beside:not([hidden])")
        self.assertTrue(side.is_visible())

    def test_a_tab_keeps_its_place_and_what_was_open(self):
        page = self.full("out")
        page.click("[data-keep='scr:fold:sound'] > summary")
        page.click("[data-keep='scr:fold:text'] > summary")
        # A fold that is opened comes into sight a frame later.
        frames = "() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))"
        page.evaluate(frames)
        page.evaluate("() => { document.querySelector('.fit-col [aria-label=\"Read aloud\"], [aria-label=\"Read aloud\"]').scrollTop = 40; document.querySelector('.desk-middle').scrollTop = 25; }")
        self.until(page, "() => document.querySelector('[aria-label=\"Read aloud\"]').scrollTop === 40 && document.querySelector('.desk-middle').scrollTop === 25")
        page.evaluate(frames)
        for other in ("campaign", "combat"):
            self.to(page, other)
            self.assertEqual(page.evaluate("document.querySelector('.desk-middle').scrollTop"), 0)
        self.to(page, "out")
        self.until(page, """() => document.querySelector('[data-keep="scr:fold:sound"]').open && document.querySelector('[aria-label="Read aloud"]').scrollTop === 40
          && document.querySelector('.desk-middle').scrollTop === 25""")
        # Campaign is read again each time it is opened.
        self.to(page, "campaign")
        page.click("[data-keep='scr:fold:chapters'] > summary")
        self.to(page, "main")
        self.to(page, "campaign")
        self.until(page, "() => document.querySelector('[data-keep=\"scr:fold:chapters\"]')?.open")

    def test_the_world_book_and_back_leaves_a_tab_as_it_was(self):
        folds = "() => Object.fromEntries(['sound', 'text'].map((k) => [k, document.querySelector(`[data-keep='scr:fold:${k}']`)?.open]))"
        page = self.full("out")
        page.click("[data-keep='scr:fold:sound'] > summary")
        self.to(page, "talk")
        self.to(page, "out")
        page.click("[data-keep='scr:fold:sound'] > summary")
        page.click("[data-keep='scr:fold:text'] > summary")
        self.there_and_back(page)
        self.assertEqual(page.evaluate(folds), {"sound": False, "text": True})
        # The long page of Set up, and how far down it was.
        page.click("[data-keep='scr:setup']")
        self.until(page, "() => !document.querySelector('.is-fit')")
        page.evaluate("window.scrollTo(0, 300)")
        page.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        self.there_and_back(page)
        self.until(page, "() => Math.round(scrollY) === 300")

    def there_and_back(self, page):
        page.evaluate("location.hash = '#dm-book'")
        page.wait_for_selector("main [data-rendered='dm-book'] input")
        page.go_back()
        page.wait_for_selector("main [data-rendered='dm-screen'] .desk")

    def test_a_map_that_is_opened_from_another_tab_is_in_sight(self):
        page = self.full("out", run=False)
        page.evaluate("(id) => import('/modes/dm/shared.js').then((m) => m.openOnDeck(id, null))", MAP["id"])
        page.wait_for_selector(".heights-host:not([aria-busy]) .map-frame")
        page.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))")
        self.assertGreater(page.evaluate("scrollY"), 0)
        self.assertTrue(page.evaluate(self.SEEN, ".map-frame"))

    def test_the_long_page_of_set_up_keeps_its_place_too(self):
        page = self.full("out", run=False)
        page.evaluate("window.scrollTo(0, 400)")
        page.keyboard.press("2")
        page.wait_for_selector(".scr-body[aria-label='Combat']")
        self.assertEqual(page.evaluate("Math.round(scrollY)"), 0)
        page.keyboard.press("3")
        page.wait_for_selector(".scr-body[aria-label='Out of combat']")
        self.until(page, "() => Math.round(scrollY) === 400")

    def test_pointing_at_a_name_shows_its_numbers_and_a_press_shows_the_same(self):
        page = self.full("combat")

        def both(sel, *words):
            page.mouse.move(2, 400)
            page.locator(sel).first.hover()
            page.wait_for_selector(".who-tip")
            tip = page.locator(".who-tip").inner_text()
            for w in words:
                self.assertIn(w, tip)
            page.locator(sel).first.click()
            page.wait_for_selector(".beside:not([hidden])")
            self.until(page, "(all) => all.every((w) => document.querySelector('.beside').innerText.includes(w))", list(words))
        both(".desk-party [data-tells='hero:kim']", "Kim Ironhand", "AC ", "Passive Perception")
        page.click("[data-keep='turn:f2']")
        page.keyboard.press("Escape")
        both("[data-fight-bar] [data-tells='rule:prone']", "Prone", "Attack")
        page.click("[data-keep='scr:fold:foes'] > summary")
        both("[data-tells='foe:ogre']", "Ogre", "AC 11")
        self.to(page, "talk")
        both("[data-tells='person:mott']", "Old Mott", "Standing: Neutral (0)", "deaf in one ear")
        self.to(page, "out")
        both("[data-tells='check:0']", "DC 14 Acrobatics", "swings across", "Kim Ironhand: ")
        # What a trap asks for has the same behind it.
        both("[data-tells='check:0.spot']", "DC 15 Perception", "Wren of the Low Fields: ", "One of them making it: ")
        both("[data-tells='check:0.save']", "DC 13 Dexterity save", "Wren of the Low Fields: ")

    def test_a_card_beside_the_work_says_the_numbers_of_now(self):
        page = self.full("combat")
        page.click(".desk-party [data-tells='hero:kim']")
        page.wait_for_selector(".beside:not([hidden])")
        self.assertIn("HP 28/28", page.locator(".beside").inner_text())
        page.fill("[data-keep='amount:p0']", "5")
        page.click("[data-keep='hit:p0']")
        self.until(page, "() => document.querySelector('.desk-party').innerText.includes('23/28')")
        self.until(page, "() => document.querySelector('.beside').innerText.includes('HP 23/28')")


del Desk, Bell


if __name__ == "__main__":
    unittest.main()
