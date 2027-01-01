"""What a casting asks before it is paid for (3.10), on the player's own screen.

One sheet holds every question, and until each has its yes nothing is saved,
rolled or written. One tap is one casting, however slow the phone. A Ritual, a
costly material, the slot of this turn, a smite and the Font of Magic are each
pressed here as a player presses them, against a real server.
"""
from __future__ import annotations

import os
import re

import tests.test_words as words
from tests.doors import hero_page
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SHEET = ".action-sheet"
TURN = "f1|1|c1"
FIGHT = {"id": "current", "started": True, "round": 1, "turn": 0, "edit": 1, "by": "x", "fightId": "f1", "combatants": [
    {"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim Ironhand", "side": "ally", "ac": 12, "hp": 28, "hpMax": 28,
     "temp": 0, "init": 20, "conditions": []},
    {"id": "c2", "kind": "monster", "name": "Cultist", "side": "enemy", "ac": 12, "hp": 60, "hpMax": 60, "temp": 0, "init": 9,
     "conditions": []}]}
FALLS = """(x) => { Math.random = () => x; crypto.getRandomValues = (a) => a.fill(
    Math.floor(x * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1))); }"""


def shoot(page, name, sizes=(390, 360)):
    """A picture at each width, when CAST_SHOTS names a folder."""
    if os.environ.get("CAST_SHOTS"):
        for w in sizes:
            page.set_viewport_size({"width": w, "height": 844})
            page.wait_for_timeout(200)
            page.screenshot(path=f"{os.environ['CAST_SHOTS']}/{name}-{w}.png")


class Casting(Screens):
    def caster(self, cls, level, prepared, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": cls, "subclass": None, "level": level}],
                                 "abilities": {"str": 16, "dex": 10, "con": 14, "int": 16, "wis": 16, "cha": 16},
                                 "spells": {"known": [], "prepared": prepared},
                                 "inventory": [{"id": "pouch", "name": "Component Pouch", "qty": 1}], **more})

    def kim(self):
        return self.disk("characters", "kim")

    def book(self, token=None, door="spells"):
        """The Hero on a phone, at one of its doors, once it has saved what a first look at a hero saves."""
        page = self.open("sheet", token=token)
        page.evaluate(FALLS, 0.6)
        if door:
            hero_page(page, door)
        page.wait_for_timeout(300)
        return page

    def table(self):
        self.host()
        token = self.seat("Kim", "kim")
        self.keep("encounters", FIGHT)
        return token

    def row(self, page, spell):
        return page.locator("main .f-row.spell", has=page.locator(f"strong:text-is('{spell}')"))

    def card(self, page, spell, way=None):
        """Its card, where the ways to pay for it stand, and one of them chosen."""
        self.row(page, spell).click()
        page.wait_for_selector(f"{SHEET} .f-card")
        if way:
            page.click(f"{SHEET} .f-ways button:has-text('{way}')")

    def cast(self, page, spell, way=None):
        self.card(page, spell, way)
        page.click(f"{SHEET} .f-main")

    def slots(self, page, level):
        """The stones of one level, on the page of the spells."""
        fold = page.locator("main details[data-keep='fold:slots']")
        if fold.get_attribute("open") is None:
            fold.locator("> summary").click()
        return fold.locator(".stone-line", has_text=f"Level {level}")

    def asked(self, page):
        page.wait_for_selector(f"{SHEET} .cast-asks")
        return page.locator(f"{SHEET} .cast-asks li").all_inner_texts()

    def answer(self, page, text):
        page.click(f"{SHEET} button:text-is(\"{text}\")")
        page.wait_for_selector(SHEET, state="detached")

    def spells(self):
        return [e["payload"] for e in self.story("spell_cast")]

    def fits(self, page, where):
        """Nothing sideways at 360 and 390, and every button under a thumb."""
        for w in (390, 360):
            page.set_viewport_size({"width": w, "height": 844})
            page.wait_for_timeout(100)
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), w)
            wide, low = page.evaluate("""(at) => { const all = [...document.querySelectorAll(at)].flatMap((n) => [n, ...n.querySelectorAll('*')])
                .filter((n) => n.checkVisibility()); const says = (n) => `${n.tagName} ${n.innerText?.slice(0, 40)}`;
              return [all.filter((n) => n.getBoundingClientRect().right > innerWidth + 0.5 || n.scrollWidth > n.clientWidth + 1 && n.clientWidth).map(says),
                all.filter((n) => n.matches('button') && n.getBoundingClientRect().height < 43.5).map(says)]; }""", where)
            self.assertEqual((wide, low), ([], []), f"{where} at {w}")


class Asked(Casting):
    def test_three_questions_are_one_sheet_and_not_now_is_nothing(self):
        self.caster("cleric", 11, ["find-the-path"], concentration="Bless", slotTurn={"turn": TURN, "spells": ["Guiding Bolt"]})
        page = self.book(self.table())
        before, fight = self.kim(), self.disk("encounters", "current")
        self.cast(page, "Find the Path")
        said = self.asked(page)
        self.assertEqual(len(said), 3, said)
        for part in ("concentrating on Bless", "Guiding Bolt with a slot this turn", "100"):
            self.assertIn(part, " ".join(said))
        self.assertEqual(page.locator(f"{SHEET} button:not(.sheet-x)").all_inner_texts(),
                         ["Cast it anyway, and let Bless go", "I have it: do not ask again, and cast it", "Not now"])
        shoot(page, "three-questions")
        self.fits(page, SHEET)
        self.answer(page, "Not now")
        page.wait_for_timeout(500)
        self.assertEqual((self.kim(), self.story(), self.disk("encounters", "current")), (before, [], fight))
        self.assertEqual(page.locator("#rollcards .rollcard").count(), 0)
        # Called off, the next tap asks again; and one yes answers all three.
        self.cast(page, "Find the Path")
        self.asked(page)
        self.answer(page, "Cast it anyway, and let Bless go")
        self.came(lambda: self.kim().get("concentration"), "Find the Path")
        self.assertEqual(self.kim()["slotState"], {"6": 1})
        self.assertEqual(self.kim()["slotTurn"], {"turn": TURN, "spells": ["Guiding Bolt", "Find the Path"]})
        self.came(lambda: [e["type"] for e in self.story()], ["spell_cast", "effect_given", "concentration_broken"])
        self.assertEqual(page.crashed, [])

    def test_nothing_to_ask_asks_nothing(self):
        self.caster("cleric", 5, ["cure-wounds", "bless"], concentration="Bless")
        page = self.book()
        self.cast(page, "Cure Wounds", "Level 1")
        # Who it heals is all that is asked, and of nothing it would cost.
        page.wait_for_selector(f"{SHEET} .give-who")
        self.assertEqual(page.locator(f"{SHEET} .cast-asks").count(), 0)
        page.locator(f"{SHEET} .give-one:has-text('Kim Ironhand') input").check()
        page.click(f"{SHEET} button:text-is('Heal')")
        self.came(lambda: [p["spell"] for p in self.spells()], ["Cure Wounds"])
        page.wait_for_selector(SHEET, state="detached")
        self.assertEqual((page.locator(SHEET).count(), self.kim()["concentration"]), (0, "Bless"))

    def test_the_same_spell_again_says_that_the_first_one_ends(self):
        self.caster("wizard", 3, ["detect-magic"], concentration="Detect Magic")
        page = self.book()
        self.cast(page, "Detect Magic")
        self.asked(page)
        self.answer(page, "Cast it, and let the first one go")
        self.came(lambda: [e["payload"]["to"] for e in self.story("concentration_broken")], ["Detect Magic"])

    def test_another_device_between_the_question_and_the_yes(self):
        self.caster("wizard", 5, ["fly"], concentration="Bless")
        page = self.book()
        self.cast(page, "Fly")
        self.assertIn("Bless", self.asked(page)[0])
        # Kept from this screen, as on a phone that has lost touch for a moment.
        page.route("**/api/characters*", lambda r: r.abort() if r.request.method == "GET" else r.fallback())
        self.keep("characters", {**self.kim(), "concentration": "Haste"})
        before = self.kim()
        page.click(f"{SHEET} button:has-text('let Bless go')")
        page.click(f"{SHEET} button:text-is('Give it')")       # only Kim is here, and ticked
        page.wait_for_selector(f"{SHEET} :text('Something changed')")
        self.assertIn("Haste", self.asked(page)[0])
        self.assertEqual((self.kim(), self.story()), (before, []))
        self.answer(page, "Cast it, and let Haste go")
        self.came(lambda: [e["payload"]["spell"] for e in self.story("concentration_broken")], ["Haste"])
        self.assertEqual((self.kim()["concentration"], self.kim()["slotState"]), ("Fly", {"3": 1}))


class SlowPhone(Casting):
    """A tap that seems to do nothing is pressed again. It is one casting."""

    def test_every_part_of_it_slow_and_pressed_five_times(self):
        self.caster("wizard", 5, ["fireball"])
        page = self.book()

        def late(route):
            page.wait_for_timeout(700)
            route.fallback()
        for path in ("**/spell-mechanics.json*", "**/api/characters/kim*", "**/api/events"):
            page.route(path, late)
        # Its row, however often, opens one card; and then the button of the card, and the row and the button again.
        page.evaluate("""async () => { const press = (at) => document.querySelector(at).click();
          for (let i = 0; i < 5; i += 1) { press('main .f-row.spell'); await new Promise((r) => { setTimeout(r, 100); }); } }""")
        page.wait_for_selector(f"{SHEET} .f-main")
        page.wait_for_timeout(1000)
        self.assertEqual(page.locator(SHEET).count(), 1)
        page.evaluate("""async () => { const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
          for (let i = 0; i < 5; i += 1) {
            if (!document.querySelector('.action-sheet .f-main')) document.querySelector('main .f-row.spell').click();
            while (!document.querySelector('.action-sheet .f-main')) await wait(20);
            document.querySelector('.action-sheet .f-main').click(); await wait(500);
          } }""")
        self.until(page, "() => window.said.some((t) => t.includes('Fireball cast at level 3'))")
        page.wait_for_timeout(1500)
        self.assertEqual(self.kim()["slotState"], {"3": 1})
        self.assertEqual(len(self.spells()), 1)
        self.assertIn("Still casting Fireball", page.evaluate("() => window.said"))

    def test_saved_and_never_told_so_it_is_not_paid_again(self):
        self.caster("wizard", 5, ["fireball"])
        page = self.book()
        lost = [True]

        def silence(route):
            if not lost[0]:
                return route.fallback()
            if route.request.method == "PUT":
                route.fetch()                    # it reaches the server
            return route.abort()                 # and neither the answer nor the look after it comes back
        page.route("**/api/characters/kim*", silence)
        self.cast(page, "Fireball")
        self.until(page, "() => window.said.some((t) => t.startsWith('Not saved'))")
        self.assertEqual((self.kim()["slotState"], self.spells()), ({"3": 1}, []), "paid, and this phone does not know")
        lost[0] = False
        self.heard_all(page)
        self.cast(page, "Fireball")
        self.came(lambda: [p["level"] for p in self.spells()], [3])
        self.assertEqual(self.kim()["slotState"], {"3": 1})
        # The one after it is a new one.
        page.wait_for_timeout(600)
        self.cast(page, "Fireball")
        self.came(lambda: len(self.spells()), 2)
        self.assertEqual(self.kim()["slotState"], {"3": 2})

    def test_the_minute_runs_from_being_told_and_not_from_the_press(self):
        self.caster("wizard", 5, ["fireball"])
        page = self.book()
        lost = [True]

        def silence(route):
            if not lost[0]:
                return route.fallback()
            if route.request.method == "PUT":
                route.fetch()
                # The answer hangs for longer than the minute, and is lost.
                page.evaluate("() => { const now = Date.now; Date.now = () => now() + 61000; }")
            return route.abort()
        page.route("**/api/characters/kim*", silence)
        self.cast(page, "Fireball")
        self.until(page, "() => window.said.some((t) => t.startsWith('Not saved'))")
        self.assertEqual(self.kim()["slotState"], {"3": 1})
        lost[0] = False
        self.heard_all(page)
        self.cast(page, "Fireball")
        self.came(lambda: [p["level"] for p in self.spells()], [3])
        self.assertEqual(self.kim()["slotState"], {"3": 1})

    def refused(self):
        """A Fireball that never reached the server, and a server that is back."""
        self.caster("wizard", 5, ["fireball"])
        page = self.book()
        page.route("**/api/characters/kim*", lambda r: r.abort())
        self.cast(page, "Fireball")
        self.until(page, "() => window.said.some((t) => t.startsWith('Not saved'))")
        page.unroute("**/api/characters/kim*")
        self.heard_all(page)
        self.assertEqual((self.kim().get("slotState") or {}, self.spells()), ({}, []))
        return page

    def test_a_slot_tapped_away_does_not_pay_for_a_refused_one(self):
        page = self.refused()
        self.slots(page, 3).locator("button:not(.stone-back)").first.click()
        self.came(lambda: self.kim().get("slotState"), {"3": 1})
        page.wait_for_timeout(600)
        self.cast(page, "Fireball")
        self.came(lambda: [p.get("spell") for p in self.spells()], [None, "Fireball"])
        self.assertEqual(self.kim()["slotState"], {"3": 2})

    def test_a_slot_tapped_away_while_the_cast_hangs(self):
        self.caster("wizard", 5, ["fireball"])
        page = self.book()
        held, down = [], [True]

        def hang(route):
            if not down[0]:
                return route.fallback()
            if route.request.method == "PUT" and not held:
                held.append(route)
                return None
            return route.abort()
        page.route("**/api/characters/kim*", hang)
        self.cast(page, "Fireball")
        self.came(lambda: page.wait_for_timeout(20) or len(held), 1)
        self.slots(page, 3).locator("button:not(.stone-back)").first.click()
        page.wait_for_timeout(200)
        down[0] = False
        held[0].abort()                          # it never reached the server; the tap after it does
        self.came(lambda: page.wait_for_timeout(20) or self.kim().get("slotState"), {"3": 1})
        page.wait_for_timeout(800)
        self.cast(page, "Fireball")
        self.came(lambda: [p.get("spell") for p in self.spells()], [None, "Fireball"])
        self.assertEqual(self.kim()["slotState"], {"3": 2})

    def test_after_a_minute_a_refused_one_is_forgotten(self):
        page = self.refused()
        self.keep("characters", {**self.kim(), "slotState": {"3": 1}})          # spent on another device
        self.heard_all(page)
        page.evaluate("() => { const now = Date.now; Date.now = () => now() + 61000; }")
        self.cast(page, "Fireball")
        self.came(lambda: [p.get("spell") for p in self.spells()], ["Fireball"])
        self.assertEqual(self.kim()["slotState"], {"3": 2})


class Rituals(Casting):
    def test_with_no_slot_left(self):
        self.caster("wizard", 3, ["detect-magic", "find-familiar", "magic-missile"], slotState={"1": 4, "2": 2})
        page = self.book()
        ways = lambda: page.locator(f"{SHEET} .f-ways strong").all_inner_texts()  # noqa: E731
        # Each row says that there is no slot, and the card what there is instead.
        for spell, left in (("Detect Magic", ["Ritual, 10 minutes"]), ("Find Familiar", ["Ritual, 70 minutes"]), ("Magic Missile", [])):
            self.assertIn("No slot left", self.row(page, spell).inner_text())
            self.card(page, spell)
            self.assertEqual([t.strip() for t in ways()], left)
            self.assertEqual(page.locator(f"{SHEET} .f-main").count(), len(left))
            page.click(f"{SHEET} button:text-is('Back')")
        self.fits(page, "main .f-rows")
        self.card(page, "Detect Magic")
        shoot(page, "ritual")
        self.fits(page, SHEET)
        page.click(f"{SHEET} button:text-is('Cast it as a Ritual')")
        self.told(page, "Detect Magic cast as a Ritual, 10 minutes")
        self.came(lambda: [(p["spell"], p["level"], p["ritual"], p["minutes"]) for p in self.spells()], [("Detect Magic", 1, True, 10)])
        self.assertEqual((self.kim()["slotState"], self.kim()["concentration"]), ({"1": 4, "2": 2}, "Detect Magic"))

    def test_a_long_casting_ends_what_is_held(self):
        self.caster("wizard", 3, ["identify"], concentration="Bless", hasMaterials=["identify"])
        page = self.book()
        self.cast(page, "Identify", "Ritual")
        self.assertEqual(len(self.asked(page)), 1)
        self.answer(page, "Cast it, and let Bless go")
        self.came(lambda: self.kim()["concentration"], None)

    def test_plant_growth_says_what_its_other_way_needs(self):
        self.caster("druid", 5, ["plant-growth"])
        page = self.book()
        self.card(page, "Plant Growth")
        page.click(f"{SHEET} .fold summary")
        self.shows(page, "Its 8 hours need Concentration", SHEET)


class Said(Casting):
    def test_the_slots_say_how_many_targets(self):
        self.caster("wizard", 5, ["hold-person", "fly"])
        page = self.book()
        self.card(page, "Hold Person")
        self.assertEqual(page.locator(f"{SHEET} .f-ways small").all_inner_texts(), ["1 target, WIS save DC 14", "2 targets, WIS save DC 14"])
        shoot(page, "targets")
        page.click(f"{SHEET} .f-ways button:has-text('Level 3')")
        page.click(f"{SHEET} button:text-is('Cast at level 3')")
        # Nobody runs a fight, so the player says it.
        self.told(page, "Hold Person cast at level 3. Tell the DM: WIS save DC 14, 2 targets")
        self.assertEqual((self.spells()[0]["targets"], self.spells()[0]["ask"]["save"]), (2, "wis"))
        # One slot fits, so there was no choice to read it from.
        self.cast(page, "Fly")
        self.asked(page)
        page.click(f"{SHEET} button:has-text('let Hold Person go')")
        page.click(f"{SHEET} button:text-is('Give it')")       # only Kim is here, and ticked
        self.told(page, "Fly cast at level 3, 1 target")

    def test_a_spell_that_rolls_to_hit_can_be_given_advantage(self):
        self.caster("wizard", 3, ["ray-of-sickness"])
        page = self.book()
        way = lambda: page.locator(f"{SHEET} .f-switch [aria-pressed=true]").inner_text()  # noqa: E731
        self.card(page, "Ray of Sickness", "Level 1")
        page.click(f"{SHEET} button:text-is('Advantage')")
        self.assertEqual(way(), "Advantage")
        # Put away uncast, the next roll of anything is a plain one.
        page.click(f"{SHEET} button:text-is('Back')")
        self.card(page, "Ray of Sickness", "Level 1")
        self.assertEqual(way(), "Normal")
        page.click(f"{SHEET} button:text-is('Advantage')")
        page.click(f"{SHEET} .f-main")
        self.came(lambda: len(self.spells()), 1)
        self.shows(page, "advantage", "#rollcards")
        self.assertEqual(page.evaluate("async () => (await import('/modes/sheet/rollmode.js')).armed()"), None)

    def test_in_a_fight_the_dm_is_asked_or_the_player_is_told_he_was_not(self):
        self.caster("wizard", 5, ["fireball"])
        page = self.book(self.table())
        fight = self.disk("encounters", "current")
        self.cast(page, "Fireball")
        self.told(page, "The DM is asked: DEX save DC 14")
        self.assertEqual(self.spells()[0]["ask"]["dc"], 14)
        self.assertEqual(self.disk("encounters", "current"), fight, "a phone writes no fight")
        page.wait_for_timeout(600)
        page.route("**/api/events", lambda r: r.abort() if r.request.method == "POST" else r.fallback())
        self.cast(page, "Fireball")
        self.asked(page)
        self.answer(page, "Cast anyway")
        self.until(page, "() => window.said.some((t) => t.includes('The DM was not told. Say it: DEX save DC 14'))")


class Materials(Casting):
    GEMS = [{"id": "big", "name": "Diamond", "kind": "gem", "qty": 1, "valueGp": 5000},
            {"id": "fit", "name": "Diamond", "kind": "gem", "qty": 1, "valueGp": 300}]

    def sells(self, page):
        """On another device: the whole pack is gone."""
        self.assertEqual(self.put("/api/characters/kim", {**self.kim(), "inventory": []}).status, 200)
        self.heard_all(page)

    def test_a_diamond_is_asked_for_and_used_up(self):
        self.caster("cleric", 5, ["revivify"], inventory=self.GEMS)
        page = self.book()
        before = self.kim()
        self.cast(page, "Revivify")
        self.assertIn("uses up", self.asked(page)[0])
        self.answer(page, "Not now")
        self.assertEqual((self.kim(), self.story()), (before, []))
        self.cast(page, "Revivify")
        self.asked(page)
        self.answer(page, "Cast it")
        self.came(lambda: len(self.spells()), 1)
        self.assertEqual([x["id"] for x in self.kim()["inventory"]], ["big"], "the cheapest that will do")
        self.assertEqual(self.spells()[0]["used"], [{"name": "Diamond", "qty": 1}])
        # The next one has the dear one; and with none, it warns and goes on.
        page.wait_for_timeout(600)
        self.sells(page)
        self.cast(page, "Revivify")
        self.assertIn("300", self.asked(page)[0])
        self.assertEqual(page.locator(f"{SHEET} button:not(.sheet-x)").all_inner_texts(), ["Cast anyway", "Not now"])
        self.answer(page, "Cast anyway")
        self.came(lambda: len(self.spells()), 2)
        self.assertEqual(len(self.spells()[1]["without"]), 1)

    def test_the_question_names_each_heap(self):
        self.caster("wizard", 7, ["stoneskin"], inventory=[
            {"id": "a", "name": "Diamond Dust", "kind": "gem", "qty": 1, "valueGp": 30},
            {"id": "b", "name": "Powdered Diamond", "kind": "gem", "qty": 4, "valueGp": 24}])
        page = self.book()
        self.cast(page, "Stoneskin")
        self.assertEqual(self.asked(page), ["This uses up: Diamond Dust (30 GP) and 3 x Powdered Diamond (24 GP each)."])
        shoot(page, "heaps")
        self.fits(page, SHEET)
        page.click(f"{SHEET} button:text-is('Cast it')")
        # And then who it is for.
        page.locator(f"{SHEET} .give-one:has-text('Kim Ironhand') input").check()
        self.answer(page, "Give it")
        self.came(lambda: len(self.spells()), 1)
        self.assertEqual([(x["id"], x["qty"]) for x in self.kim()["inventory"]], [("b", 1)])
        self.assertEqual(self.spells()[0]["used"], [{"name": "Diamond Dust", "qty": 1}, {"name": "Powdered Diamond", "qty": 3}])
        self.assertEqual(page.crashed, [])

    def test_a_heap_that_shrank_before_the_yes_is_asked_again(self):
        dust = [{"id": "a", "name": "Diamond Dust", "kind": "gem", "qty": 2, "valueGp": 20},
                {"id": "b", "name": "Diamond Dust", "kind": "gem", "qty": 3, "valueGp": 30}]
        self.caster("wizard", 7, ["stoneskin"], inventory=dust)
        page = self.book()
        self.cast(page, "Stoneskin")
        self.assertEqual(self.asked(page), ["This uses up: 2 x Diamond Dust (20 GP each) and 2 x Diamond Dust (30 GP each)."])
        less = [{**dust[0], "qty": 1}, dust[1]]
        self.assertEqual(self.put("/api/characters/kim", {**self.kim(), "inventory": less}).status, 200)
        page.click(f"{SHEET} button:text-is('Cast it')")
        # It is paid for once they have said who it is for.
        page.locator(f"{SHEET} .give-one:has-text('Kim Ironhand') input").check()
        page.click(f"{SHEET} button:text-is('Give it')")
        page.wait_for_selector(f"{SHEET}:has-text('Something changed while you were asked')")
        self.assertEqual(self.asked(page), ["This uses up: Diamond Dust (20 GP) and 3 x Diamond Dust (30 GP each)."])
        self.assertEqual((self.kim()["inventory"], self.spells()), (less, []))
        self.answer(page, "Not now")

    def test_a_pearl_is_asked_about_once(self):
        self.caster("wizard", 5, ["identify"])
        page = self.book()
        self.cast(page, "Identify", "Ritual")
        self.asked(page)
        shoot(page, "pearl")
        self.answer(page, "I have it: do not ask again")
        self.came(lambda: self.kim().get("hasMaterials"), ["identify"])
        self.came(lambda: len(self.spells()), 1)
        page.wait_for_timeout(600)
        self.cast(page, "Identify", "Ritual")
        self.came(lambda: len(self.spells()), 2)
        self.assertEqual(page.locator(SHEET).count(), 0)
        self.assertEqual([s for s in self.spells() if "without" in s], [], "they have it, the first time too")


class OneSlotATurn(Casting):
    def test_the_bar_says_it_the_second_asks_and_one_back_forgets(self):
        self.caster("wizard", 5, ["fireball", "magic-missile"])
        page = self.book(self.table())
        page.click("#modes [data-place='now']")

        def act(spell, way=None):
            """From the commands under the scene: ready, a way to pay for it, and go."""
            page.locator(".f-cmd", has_text=spell).click()
            if way:
                page.click(f".f-ways button:has-text('{way}')")
            page.wait_for_timeout(300)                         # sooner it is a bounce of the thumb
            page.click("[data-keep='ready:go']")
        page.wait_for_selector(".left-bar")
        self.assertEqual(page.locator(".left-slot").count(), 0)
        act("Fireball")
        self.shows(page, "Spell slot: used on Fireball", ".left-bar")
        shoot(page, "slot-of-the-turn")
        self.fits(page, ".left-bar")
        act("Magic Missile", "Level 2")
        self.assertIn("Fireball", self.asked(page)[0])
        self.answer(page, "Not now")
        self.assertEqual((self.kim()["slotState"], len(self.spells())), ({"3": 1}, 1))
        # The slot given back was a slip, so this turn has had none.
        page.click(".f-tabs .tab:has-text('Powers')")
        page.locator("main .stone-line", has_text="Level 3").locator(".stone-back").click()
        page.wait_for_selector(".left-slot", state="detached")
        page.click(".f-tabs .tab:has-text('Act')")
        act("Magic Missile", "Level 2")
        self.shows(page, "Spell slot: used on Magic Missile", ".left-bar")
        # The next round is another turn.
        self.assertEqual(self.put("/api/encounters/current", {**FIGHT, "round": 2}, token=self.dm).status, 200)
        page.wait_for_selector(".left-slot", state="detached")

    def smite(self, page):
        page.click("main button[aria-label='Roll Unarmed Strike']")
        page.click(f"{SHEET} .f-main")
        self.pay(page)

    def pay(self, page):
        """After the hit: the smite is asked for on the card of the roll."""
        page.click(".rc-damage button:text-is('Divine Smite')")
        page.click(f"{SHEET} button:has-text('Level 1 slot')")

    def test_a_smite_is_asked_about_before_the_dice(self):
        self.caster("paladin", 5, ["divine-smite"], resourceState={"Free Divine Smite": 0},
                    slotTurn={"turn": TURN, "spells": ["Bless"]})
        page = self.book(self.table(), door="attacks")
        before = self.kim()
        self.smite(page)
        self.assertIn("Bless", self.asked(page)[0])
        self.answer(page, "Not now")
        page.wait_for_timeout(400)
        self.assertEqual((self.kim(), self.spells(), self.story("attack_damage")), (before, [], []))
        self.pay(page)
        self.asked(page)
        self.answer(page, "Cast anyway")
        self.shows(page, "Divine Smite, 2d8 goes with it", ".rc-damage")
        self.assertEqual((self.kim()["slotState"], self.kim()["slotTurn"]["spells"]), ({"1": 1}, ["Bless", "Divine Smite"]))
        self.assertEqual([p["spell"] for p in self.spells()], ["Divine Smite"])

    def test_a_smite_that_misses_costs_nothing_and_counts_for_nothing(self):
        self.caster("paladin", 5, ["divine-smite"], resourceState={"Free Divine Smite": 0})
        page = self.book(self.table(), door="attacks")
        page.evaluate(FALLS, 0)
        before = self.kim()
        page.click("main button[aria-label='Roll Unarmed Strike']")
        page.click(f"{SHEET} .f-main")
        self.shows(page, "Fumble", "#rollcards")
        self.assertEqual(page.locator("#rollcards button:text-is('Divine Smite')").count(), 0)
        self.assertEqual((self.kim(), self.spells()), (before, []))


class FontOfMagic(Casting):
    def test_there_and_back(self):
        self.caster("sorcerer", 7, ["shield"], resourceState={"Sorcery Points": 5}, slotState={"4": 0})
        page = self.book()
        was = self.slots(page, 3).inner_text()
        hero_page(page, "features")
        before = self.kim()
        self.press(page, "Font of Magic")
        page.wait_for_selector(SHEET)
        shoot(page, "font-of-magic")
        self.fits(page, SHEET)
        offers = page.locator(f"{SHEET} button:not(.sheet-x)").all_inner_texts()
        self.assertIn("Level 2 slot into 2 points", offers)
        self.assertIn("Level 3 slot into 2 points (1 is lost: 7 is your most)", offers)
        self.assertIn("Make a level 3 slot: 5 points, a Bonus Action", offers)
        dear = page.locator(f"{SHEET} button", has_text="Make a level 4 slot")
        self.assertTrue(dear.is_disabled())
        self.assertIn("you have 5", dear.inner_text())
        self.assertIn("from sorcerer level 9", page.locator(f"{SHEET} button", has_text="Make a level 5 slot").inner_text())
        self.answer(page, "Not now")
        self.assertEqual((self.kim(), self.story()), (before, []))

        self.press(page, "Font of Magic")
        self.answer(page, "Make a level 3 slot: 5 points, a Bonus Action")
        self.came(lambda: (self.kim()["resourceState"]["Sorcery Points"], self.kim().get("madeSlots")), (0, {"3": 1}))
        hero_page(page, "spells")
        self.assertNotEqual(self.slots(page, 3).inner_text(), was)
        self.shows(page, "1 made, until a Long Rest", "main")
        hero_page(page, "features")
        self.press(page, "Font of Magic")
        self.answer(page, "Level 2 slot into 2 points")
        self.came(lambda: self.kim()["resourceState"]["Sorcery Points"], 2)
        self.came(lambda: [(e["payload"]["from"], e["payload"]["level"], e["payload"]["points"]) for e in self.story("magic_converted")],
                  [("points", 3, 5), ("slot", 2, 2)])
        self.assertEqual(self.kim()["slotState"].get("2"), 1)
        self.assertEqual(page.crashed, [])

    def test_only_for_who_has_the_points(self):
        self.caster("wizard", 7, ["shield"])
        page = self.book(door=None)
        for door in ("features", "spells"):
            hero_page(page, door)
            self.assertEqual(page.locator("text=Font of Magic").count(), 0)
            self.assertFalse(re.search("Sorcery", page.inner_text("main")))


if __name__ == "__main__":
    import unittest
    unittest.main()
