"""Effects between heroes (3.7), in a browser: two phones and the DM's desk on one server.

Ann casts Bless and picks who gets it. It arrives by itself, is rolled with,
counts down with the DM's turns, and ends for everybody with her concentration.
"""
from __future__ import annotations

import os

import tests.test_words as words
from tests.doors import Doors, check_page, hero_page, hub, roll_check, you
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

PANEL = "main .effects"
FALLS = """(x) => { Math.random = () => x; crypto.getRandomValues = (a) => a.fill(
    Math.floor(x * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1))); }"""


def row(i, hid=None, **more):
    return {"id": f"c{i}", "kind": "pc" if hid else "monster", "name": (hid or f"goblin {i}").title(), "side": "ally" if hid else "enemy",
            **({"characterId": hid} if hid else {}), "ac": 12, "hp": 20, "hpMax": 20, "temp": 0, "init": 30 - i, "conditions": [], **more}


class Effects(Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", {**hero("ann", "Ann"), "classes": [{"class": "cleric", "level": 5}],
                                 "spells": {"known": [], "prepared": ["bless", "bane", "aid"]}, "hasMaterials": ["bless", "focus"], "hp": {"current": 20, "max": 38, "temp": 0}})
        self.keep("characters", hero("bob", "Bob"))
        self.keep("characters", hero("kim", "Kim"))

    def shoot(self, page, name, where=None):
        folder = os.environ.get("EFFECT_SHOTS")
        if not folder:
            return
        was = page.viewport_size
        for w, h in ((390, 844), (1300, 900)):
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(250)
            if where:
                page.locator(where).first.scroll_into_view_if_needed()
            page.screenshot(path=f"{folder}/{name}-{w}.png")
        page.set_viewport_size(was)

    def table(self, turn=1):
        self.host()
        self.ann, self.bob = self.seat("Ann", "ann"), self.seat("Bob", "bob")
        self.seat("Kim", "kim")
        self.keep("encounters", {"id": "current", "started": True, "round": 1, "turn": turn, "edit": 1, "by": "x", "fightId": "f1",
                                 "combatants": [row(1), row(2, "ann"), row(3, "bob"), row(4, "kim"), row(5)]})

    def seen(self, page, who, text):
        page.locator(".combatant, .fighter", has_text=who).filter(has_text=text).first.wait_for()

    def desk(self, mode="dm-stage"):
        dm = self.open(mode, role="dm", token=self.dm)
        dm.set_viewport_size({"width": 1300, "height": 900})
        dm.wait_for_selector(".combatant")
        return dm

    # A hero on a phone, a spell from its card, and the page that says what lies on them.
    phone, cast, overview = Doors.phone, Doors.cast, Doors.overview

    def anyway(self, page):
        """Yes to what a cast asks first: the spell they hold, and a second slot in one turn."""
        page.locator(".action-sheet:has(.cast-asks) button:not(.sheet-x)").first.click()

    def pick(self, page, *names):
        for n in names:
            page.click(f".action-sheet .give-one:has-text('{n}')")
        page.locator(".action-sheet button:text-is('Give it')").last.click()       # the sheet on top

    def has(self, who):
        return [e["name"] for e in self.disk("characters", who).get("effects") or [] if not e.get("over")]

    def next(self, dm, n=1):
        for _ in range(n):
            dm.click("button[data-keep='fight:next']")


class AtTheTable(Effects):
    def test_bless_to_two_others_to_its_end(self):
        self.table()
        ann, bob, dm = self.phone("ann", self.ann), self.phone("bob", self.bob), self.desk()
        self.overview(bob)
        self.cast(ann, level=1)
        self.shoot(ann, "who-gets-it")
        self.pick(ann, "Bob", "Kim")
        self.told(ann, "Bless given")
        self.came(lambda: (self.has("bob"), self.has("kim"), self.has("ann")), (["Bless"], ["Bless"], []))
        # It is on Bob's phone, and nobody touched that phone.
        self.told(bob, "Bless from Ann")
        for words_ in ("Bless", "from Ann", "10 rounds left", "Add 1d4 to attack rolls and saving throws."):
            self.shows(bob, words_, PANEL)
        self.shoot(bob, "bob-has-it", PANEL)
        self.overview(ann)
        self.shows(ann, "Your Bless is on Bob and Kim.", PANEL)
        # And in the fight itself, behind her own figure.
        ann.click("#modes [data-place='now']")
        you(ann)
        self.shows(ann, "Your Bless is on Bob and Kim.", ".action-sheet .effects")
        self.seen(dm, "Bob", "Bless, 10 rounds left")
        self.shoot(dm, "dm-rows", ".combatant")
        # Bob's save has the die on the card, by its name.
        bob.evaluate(FALLS, 0.5)
        hero_page(bob, "checks")
        check_page(bob, "Saves")
        roll_check(bob, "save:wis")
        bob.locator("#rollcards .rc-added", has_text="Bless").wait_for()
        total, face, die = bob.evaluate("""() => ['.rc-total', '.rc-faces', '.rc-added .face']
          .map((w) => Number(document.querySelector(`#rollcards ${w}`).textContent))""")
        self.assertIn(die, (1, 2, 3, 4))
        self.assertEqual(total, face + die, "Bob has no Wisdom bonus")
        self.overview(bob)
        # Five fighters: one round on, and back again.
        self.next(dm, 5)
        self.shows(bob, "9 rounds left", PANEL)
        dm.click("button[data-keep='fight:back']")
        self.shows(bob, "10 rounds left", PANEL)
        self.next(dm, 46)
        self.told(bob, "Bless has ended")
        self.until(bob, "(w) => !document.querySelector(w)", PANEL)
        self.came(lambda: [e["payload"]["why"] for e in self.story("effect_ended")], ["time", "time"])
        dm.click("button[data-keep='fight:back']")
        self.shows(bob, "1 round left", PANEL)

    def test_with_the_keyboard_alone(self):
        self.table()
        ann = self.phone("ann", self.ann)
        self.cast(ann, level=1)
        ann.wait_for_selector(".action-sheet .give-one input")
        for key in ("Tab", "Space", "Tab", "Tab", "Enter"):     # past Ann, Bob, past Kim, Give it
            ann.keyboard.press(key)
        self.told(ann, "Bless given")
        self.assertEqual([w for w in ("ann", "bob", "kim") if self.has(w)], ["bob"])

    def test_it_ends_with_the_givers_concentration_and_comes_back_with_it(self):
        self.table()
        ann, bob = self.phone("ann", self.ann), self.phone("bob", self.bob)
        self.cast(ann, level=1)
        self.pick(ann, "Bob")
        self.overview(bob)
        self.shows(bob, "Bless", PANEL)
        ann.click("#modes [data-place='now']")
        you(ann)
        self.press(ann, "Let it go", ".action-sheet")
        self.told(bob, "Bless has ended: Ann stopped concentrating")
        self.assertEqual(self.has("bob"), [])
        # Bob may hear it before Ann's own phone is done. Only then is a tap no bounce any more.
        self.came(lambda: len(self.story("concentration_broken")), 1)
        self.shows(ann, "I still have it", ".action-sheet")
        ann.keyboard.press("Escape")
        ann.wait_for_selector(".action-sheet", state="detached")
        # Shut, it is asked on the scene, where she looks.
        self.shows(ann, "I still have it", "main .focus-note")
        ann.wait_for_timeout(500)
        self.press(ann, "I still have it", "main")
        self.told(bob, "Bless is still there")
        self.came(lambda: self.has("bob"), ["Bless"])

    def test_the_keys_stay_with_the_sheet_when_its_button_is_gone(self):
        self.table()
        ann = self.phone("ann", self.ann)
        self.cast(ann, level=1)
        self.pick(ann, "Bob")
        ann.click("#modes [data-place='now']")
        you(ann)
        self.shows(ann, "Let it go", ".action-sheet")
        # The focus is lost just while the press is being done: the note stands in the sheet and on the page behind it.
        ann.wait_for_selector(".action-sheet button:text-is('Let it go')")
        ann.evaluate("""() => { const b = [...document.querySelectorAll('.action-sheet button')].find((n) => n.innerText.trim() === 'Let it go');
          b.addEventListener('click', () => setTimeout(() => document.activeElement.blur())); b.focus(); b.click(); }""")
        self.shows(ann, "I still have it", ".action-sheet")
        ann.wait_for_timeout(300)
        self.assertFalse(ann.evaluate("Boolean(document.activeElement.closest('main'))"), "the keys went behind the sheet")
        ann.keyboard.press("Escape")
        ann.wait_for_selector(".action-sheet", state="detached", timeout=3000)

    def test_escape_shuts_a_sheet_when_the_focus_fell_behind_it(self):
        self.table()
        ann = self.phone("ann", self.ann)
        ann.click("#modes [data-place='now']")
        you(ann)
        ann.evaluate("document.querySelector('main button, #modes button').focus()")
        ann.keyboard.press("Escape")
        ann.wait_for_selector(".action-sheet", state="detached", timeout=4000)

    def test_the_focus_is_not_given_back_to_what_lies_behind_a_sheet(self):
        self.table()
        ann = self.phone("ann", self.ann)
        ann.click("#modes [data-place='now']")
        ann.wait_for_selector("main .scene .room-one.is-me")
        ann.wait_for_selector("main button")
        ann.evaluate("""async () => { const kit = await import('/ui/kit.js');
          const b = document.querySelector('main button'); b.focus(); window.back = kit.holdFocus(b); b.blur(); }""")
        you(ann)
        behind = "() => { document.activeElement.blur(); window.back(); return Boolean(document.activeElement.closest('main')); }"
        self.assertFalse(ann.evaluate(behind))
        ann.keyboard.press("Escape")
        ann.wait_for_selector(".action-sheet", state="detached")
        self.assertTrue(ann.evaluate(behind), "with nothing over it, it is")

    def test_the_reply_is_lost_and_it_still_arrives_once(self):
        self.table()
        ann, bob = self.phone("ann", self.ann), self.phone("bob", self.bob)
        lost = []

        def swallow(route):
            if len(lost) < 4:
                lost.append(route.request.post_data)
                if len(lost) == 1:
                    route.fetch()
                route.abort()
            else:
                route.fallback()
        ann.route("**/api/give", swallow)
        self.cast(ann, "Aid", level=2)
        self.pick(ann, "Bob")
        self.shows(ann, "Sent again, it still counts only once", ".action-sheet")
        ann.click(".action-sheet button:text-is('Try again')")
        self.told(ann, "Aid given")
        self.assertEqual(len({b for b in lost}), 1, "the same act each time")
        self.came(lambda: self.disk("characters", "bob")["hp"], {"current": 33, "max": 33, "temp": 0})
        self.shows(bob, "33/33", ".rb-num")
        self.overview(bob)
        self.press(bob, "Take it off", PANEL)
        self.came(lambda: self.disk("characters", "bob")["hp"], {"current": 28, "max": 28, "temp": 0})
        self.came(lambda: len(self.story("effect_gained")), 1)

    def test_the_dm_gives_their_own_and_a_bad_one_and_a_player_may_not(self):
        self.table()
        bob, dm = self.phone("bob", self.bob), self.desk()
        self.overview(bob)
        dm.click("button[data-keep='fight:give']")
        dm.fill(".give-form label:has-text('Name') input", "Blessing of the well")
        dm.fill(".give-grid label:has-text('AC') input", "2")
        dm.select_option(".give-form label:has-text('How long?') select", "r")
        self.shoot(dm, "dm-own", ".give-form")
        self.pick(dm, "Bob")
        self.told(bob, "Blessing of the well from the DM")
        self.shows(bob, "+2 AC", PANEL)
        self.shows(bob, "3 rounds left", PANEL)
        self.shows(bob, "Armor Class 13", "main")
        # From the row of the goblin itself, and only the DM sees what is on it.
        goblin = dm.locator(".combatant", has_text="Goblin 5")
        goblin.locator("button[data-keep='more:c5']").click()
        goblin.locator("button[data-keep='give:c5']").click()
        dm.select_option(".give-what", label="Bane")
        dm.click(".action-sheet button:text-is('Give it')")
        self.seen(dm, "Goblin 5", "Bane, 10 rounds left")
        self.shoot(dm, "dm-foe", ".combatant:has-text('Goblin 5')")
        for door in ("defences", "features", "spells", "attacks"):
            hero_page(bob, door)
            self.assertEqual(bob.locator("main button:has-text('Give an effect')").count(), 0, door)

    def test_the_dm_writes_a_condition_and_keeps_it(self):
        self.table()
        dm = self.desk()
        dm.click("button[data-keep='fight:give']")
        dm.select_option(".give-form label:has-text('Start from') select", "Shackled")
        self.assertEqual(dm.input_value(".give-form label:has-text('Name') input"), "Shackled")
        ticked = lambda: dm.locator(".give-does label:has(input:checked)").all_inner_texts()
        self.assertEqual(ticked(), ["Disadvantage on attacks", "Disadvantage on Dexterity saves"])
        self.shoot(dm, "dm-shackled", ".give-form")
        self.pick(dm, "Bob")
        self.came(lambda: [(e["name"], e.get("harm"), [r["type"] for r in e["rules"]]) for e in self.disk("characters", "bob").get("effects") or []],
                  [("Shackled", True, ["advantage_rule", "advantage_rule"])])
        bob = self.phone("bob", self.bob)
        self.assertEqual(bob.evaluate("""async () => { const { derive } = await import('/core/derive.js'); const s = await import('/core/store.js');
          const on = derive(s.getState().character, s.sources()); return [on.speeds.walk, on.attacks[0].disadvantage === true || JSON.stringify(on).includes('Shackled')]; }"""), [30, True])
        # It is kept with the campaign, no player is sent it, and the next time it is one press on a row.
        self.came(lambda: [e["name"] for e in self.disk("campaigns", "c").get("ownEffects") or []], ["Shackled"])
        sent = self.request("GET", "/api/campaigns/c", token=self.bob)
        self.assertEqual((sent.status, "ownEffects" in sent.body), (200, False))
        goblin = dm.locator(".combatant", has_text="Goblin 5")
        goblin.locator("button[data-keep='more:c5']").click()
        mine = dm.locator("button[data-keep='own:c5:Shackled']")
        mine.click()
        self.until(dm, "() => document.querySelector(\"[data-keep='own:c5:Shackled']\")?.getAttribute('aria-pressed') === 'true'")
        mine.click()
        self.until(dm, "() => document.querySelector(\"[data-keep='own:c5:Shackled']\")?.getAttribute('aria-pressed') === 'false'")
        # Opened again it is as it was written, and one that stops them says so.
        dm.click("button[data-keep='fight:give']")
        dm.select_option(".give-what", label="Shackled")
        self.assertEqual(ticked(), ["Disadvantage on attacks", "Disadvantage on Dexterity saves"])
        dm.click(".give-form button:has-text('Take it out of your list')")
        self.came(lambda: self.disk("campaigns", "c").get("ownEffects"), [])

    def test_a_die_to_spend_is_offered_at_the_roll(self):
        self.table()
        self.keep("characters", {**self.disk("characters", "bob"), "effects": [{"id": "x", "key": "bardic-inspiration", "name": "Bardic Inspiration",
            "says": "Once.", "from": {"name": "Ann", "hero": "ann"}, "one": True, "time": {"minutes": 60},
            "rules": [{"type": "roll_die", "dice": "1d8", "on": "D20 Tests"}]}]})
        bob = self.phone("bob", self.bob)
        self.overview(bob)
        self.shows(bob, "1 hour", PANEL)
        bob.evaluate(FALLS, 0.5)
        hub(bob)
        bob.click("[data-keep='hero:Initiative']")
        self.shows(bob, "Add 1d8: Bardic Inspiration", "#rollcards")
        self.shoot(bob, "offer", "#rollcards")
        bob.click("#rollcards button:has-text('Add 1d8')")
        self.shows(bob, "Initiative, with Bardic Inspiration", "#rollcards")
        self.came(lambda: self.has("bob"), [])
        self.overview(bob)
        self.until(bob, "(w) => !document.querySelector(w)", PANEL)

    def test_a_feature_for_the_others_is_given_from_its_text(self):
        self.keep("characters", {**hero("ann", "Ann"), "classes": [{"class": "paladin", "level": 6}],
                                 "abilities": {**hero("ann", "Ann")["abilities"], "cha": 16}, "hp": {"current": 20, "max": 38, "temp": 0}})
        self.table()
        ann, bob = self.phone("ann", self.ann), self.phone("bob", self.bob)
        hero_page(ann, "features")
        ann.locator("main summary", has_text="Aura of Protection").click()
        ann.click("main button:text-is('Give Aura of Protection')")
        self.assertEqual(ann.locator(".action-sheet .give-one", has_text="Ann").count(), 0, "her own is counted already")
        self.assertEqual(ann.locator(".action-sheet .give-field select").count(), 0, "her Charisma says how much")
        self.pick(ann, "Bob")
        self.told(bob, "Aura of Protection from Ann")
        hero_page(bob, "checks")
        check_page(bob, "Saves")
        self.assertRegex(bob.locator("main [data-keep='save:wis']").inner_text(), r"\+3")
        self.came(lambda: [(e["amount"], e["time"]) for e in self.disk("characters", "bob")["effects"]], [(3, {})])

    def test_a_foe_who_is_held_holds_nobody(self):
        self.table()
        fight = self.disk("encounters", "current")
        fight["combatants"][0].update(concentrating="Hold Person", concentrationId="g-1")
        self.keep("encounters", fight)
        dm = self.desk()
        goblin = fight["combatants"][0]["id"]
        for act, by, to in (("act-held-1", goblin, {"hero": "bob"}), ("act-held-2", None, {"row": goblin})):
            out = self.post("/api/give", {"act": act, "do": "give", "key": "hold-person", "level": 2, "by": by, "to": [to]}, token=self.dm)
            self.assertEqual(out.status, 200, out.body)
        self.seen(dm, "Goblin 1", "Paralyzed")
        self.next(dm, 2)
        self.came(lambda: self.has("bob"), [])
        self.assertIsNone(self.disk("encounters", "current")["combatants"][0]["concentrating"])
        self.assertEqual(dm.locator(".combatant", has_text="Goblin 1").filter(has_text="conc:").count(), 0)

    def test_after_its_minute_there_is_nothing_left_to_give(self):
        self.table()
        ann, dm = self.phone("ann", self.ann), self.desk()
        self.cast(ann, level=3)
        ann.wait_for_selector(".action-sheet .give-one")
        ann.click(".action-sheet button:text-is('Cast it for nobody here')")
        ann.click("#modes [data-place='now']")
        you(ann)
        ann.click(".action-sheet .effects button:text-is('Give it')")
        self.pick(ann, "Bob")
        self.came(lambda: [(e["name"], e["level"]) for e in self.disk("characters", "bob").get("effects") or []], [("Bless", 3)])
        self.next(dm, 50)
        self.came(lambda: self.has("bob"), [])
        self.came(lambda: self.disk("characters", "ann")["concentration"], None)
        self.shows(ann, "The time of Bless is over", "main .focus-note")
        self.assertEqual(ann.locator("button:text-is('Give it'), button:text-is('I still have it')").count(), 0)

    def test_the_dm_turns_it_off_for_players(self):
        self.table()
        ann, dm = self.phone("ann", self.ann), self.desk()
        dm.locator("main button[aria-expanded]", has_text="At the table").click()
        row_ = dm.locator(".desk-row", has_text="Giving effects: on")
        row_.locator("button").click()
        self.shows(dm, "Giving effects: off")
        self.cast(ann, level=1)
        self.pick(ann, "Bob")
        self.told(ann, "The DM")
        self.assertEqual(self.has("bob"), [])


class Alone(Effects):
    """No table open: the fight is on one screen, and so is its clock."""

    def solo(self, mode):
        page = self.open(mode, role="dm" if mode.startswith("dm") else "player")
        page.set_viewport_size({"width": 1300, "height": 900})
        return page

    def test_solo_combat_counts_the_rounds(self):
        page = self.solo("combat")
        self.haste_on_kim(page)
        self.told(page, "Haste has ended")

    def haste_on_kim(self, page):
        page.click("main button:text-is('New encounter')")
        page.click("main button:has-text('Add Kim')")
        page.click("main button:text-is('Roll initiative & start')")
        page.click(".fighter button[aria-label='More for Kim']")
        page.click(".action-sheet button:text-is('Give an effect')")
        page.select_option(".give-what", label="Haste")
        page.select_option(".give-form label:has-text('How long?') select", "r")
        page.fill(".give-form label:has-text('Rounds') input", "2")
        page.click(".action-sheet button:text-is('Give it')")
        self.shows(page, "Haste, 2 rounds left", ".fighter")
        self.shows(page, "AC 13", ".fighter")
        page.click("main button:text-is('Next turn')")
        self.shows(page, "Haste, 1 round left", ".fighter")
        page.click("main button:text-is('Next turn')")
        self.shows(page, "Worn out by Haste", ".fighter")
        self.shoot(page, "solo-combat", ".fighter")

    def test_the_stage_without_a_table(self):
        page = self.solo("dm-stage")
        page.evaluate("""(rows) => import('/modes/dm/runner.js').then((r) => { Object.assign(r.state, { combatants: rows, started: true,
          round: 1, turn: 0, fightId: 'solo' }); })""", [row(1, "bob"), row(2)])
        page.evaluate("() => { location.hash = '#dm-story'; }")
        page.wait_for_selector("main [data-rendered='dm-story']")
        page.evaluate("() => { location.hash = '#dm-stage'; }")
        page.wait_for_selector(".combatant")
        page.click("button[data-keep='fight:give']")
        page.select_option(".give-what", label="Bane")
        self.pick(page, "Bob", "Goblin 2")
        self.seen(page, "Bob", "Bane, 10 rounds left")
        self.seen(page, "Goblin 2", "Bane, 10 rounds left")
        self.next(page, 2)
        self.seen(page, "Goblin 2", "Bane, 9 rounds left")
        self.seen(page, "Bob", "Bane, 9 rounds left")

    def test_a_rest_ends_what_does_not_outlast_it(self):
        def on(name, **time):
            return {"id": name, "key": name, "name": name, "says": "Here.", "from": {"name": "Ann"}, "at": "", "time": time, "rules": []}
        self.keep("characters", {**self.disk("characters", "bob"), "effects": [
            on("Hour", minutes=60), on("Eight", minutes=480), on("Day", minutes=1440), on("Aura"), on("Sleepless", rest="long")]})
        page = self.phone("bob")
        page.click("[data-door='rest']")
        for button, left, over in (("Short rest", ["Eight", "Day", "Aura", "Sleepless"], "Over with it: Hour"),
                                   ("Long rest", ["Day", "Aura"], "Over with it: Eight and Sleepless")):
            page.click(f".action-sheet button:text-is('{button}')")
            self.came(lambda: self.has("bob"), left)
            self.told(page, over)
            page.wait_for_timeout(500)

    def alone(self, kind, *who):
        """This device's own storage, with these heroes in it."""
        page = self.page(role="player")
        page.set_viewport_size({"width": 1300, "height": 900})
        page.goto(f"{self.base}/?storage={kind}#combat")
        page.wait_for_selector("main button:text-is('New encounter')")
        page.evaluate("""async (heroes) => {
          const { db } = await import('/core/db.js');
          if (db.mode !== 'memory') throw new Error(db.mode);
          await db.put('campaigns', { id: 'camp', name: 'Camp', day: 4 });
          for (const h of heroes) await db.put('characters', h);
          (await import('/core/store.js')).setState({ characters: await db.list('characters') });
        }""", list(who))
        return page

    def test_a_short_rest_ends_what_others_have_from_it(self):
        ann = {**self.disk("characters", "ann"), "concentration": "Bless", "concentrationId": "b-1"}
        page = self.alone("memory", ann, {**self.disk("characters", "bob"), "campaignId": "camp"})
        has = """async () => { const { db } = await import('/core/db.js');
          return (await db.get('characters', 'bob')).effects.map((e) => [e.name, e.day, e.over?.why || null]); }"""
        page.evaluate("""async () => { const { hand } = await import('/core/hand.js');
          await hand({ do: 'give', key: 'bless', by: 'ann', level: 1, to: [{ hero: 'bob' }] }); }""")
        self.assertEqual(page.evaluate(has), [["Bless", 4, None]], "and it knows the day it was given")
        page.evaluate("""async () => {
          const { db, changeRecord } = await import('/core/db.js');
          const { shortRest } = await import('/core/engine.js');
          const { derive } = await import('/core/derive.js');
          const { sources } = await import('/core/store.js');
          await changeRecord('characters', await db.get('characters', 'ann'), (c) => ({ ...c,
            ...shortRest(c, derive(c, sources()), { spellOver: true }).patch }));
        }""")
        page.wait_for_timeout(500)
        self.assertEqual([x for x in page.evaluate(has) if not x[2]], [])
        self.assertIsNone(page.evaluate("async () => (await (await import('/core/db.js')).db.get('characters', 'ann')).concentrationId"))

    def test_without_a_server_it_is_the_same(self):
        for kind in ("memory", "local"):
            with self.subTest(kind):
                page = self.page(role="player")
                page.set_viewport_size({"width": 1300, "height": 900})
                if kind == "local":
                    page.route("**/api/**", lambda r: r.abort())
                page.goto(f"{self.base}/{'?storage=memory' if kind == 'memory' else ''}#combat")
                if kind == "local":
                    page.click("button:text-is('Work on this device only')")
                page.wait_for_selector("main button:text-is('New encounter')")
                page.evaluate("""async ([hero, kind]) => {
                  const { db } = await import('/core/db.js');
                  if (db.mode !== kind) throw new Error(db.mode);
                  await db.put('characters', hero);
                  (await import('/core/store.js')).setState({ characters: await db.list('characters') });
                  await (await import('/app.js')).selectCharacter('kim');
                  location.hash = '#sheet';
                }""", [self.disk("characters", "kim"), kind])
                page.wait_for_selector("main button:text-is('New encounter')", state="detached")
                page.evaluate("() => { location.hash = '#combat'; }")
                self.haste_on_kim(page)
                got = page.evaluate("""async () => { const { db } = await import('/core/db.js');
                  return (await db.get('characters', 'kim')).effects.filter((e) => !e.over).map((e) => e.name); }""")
                self.assertEqual(got, ["Worn out by Haste"])
                self.assertEqual(self.has("kim"), [], "and the server knows nothing of it")
