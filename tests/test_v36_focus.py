"""Concentration and the volume (3.6), in a browser.

A hit on somebody who concentrates asks for the save on the hero's own screen
and in the DM's line of them, and stays there until one of the two answers.
However the spell ends, it ends once and is told once. And the volume in
Settings is heard at once, stays on the device, and can be nothing at all.
"""
from __future__ import annotations

import os
import unittest

import tests.test_words as words
from tests import doors
from tests._harness import table, hp_box, hurt
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

NOTE = "main .focus-note"
FIGHT = {"id": "current", "started": True, "round": 1, "turn": 0, "edit": 1, "by": "x", "fightId": "f1", "combatants": [
    {"id": "c1", "kind": "pc", "characterId": "kim", "name": "Kim Ironhand", "side": "ally", "ac": 12, "hp": 28, "hpMax": 28,
     "temp": 0, "init": 20, "conditions": []},
    {"id": "c2", "kind": "monster", "name": "Cultist", "side": "enemy", "ac": 12, "hp": 60, "hpMax": 60, "temp": 0, "init": 9,
     "conditions": [], "concentrating": "Hold Person", "conSave": 0}]}
FALLS = """(x) => { Math.random = () => x; crypto.getRandomValues = (a) => a.fill(
    Math.floor(x * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1))); }"""
LOW, HIGH = 0.06, 0.93      # a 2 and a 19 on the d20


def shoot(page, name, where=None, sizes=((390, 844), (1300, 900))):
    folder = os.environ.get("FOCUS_SHOTS")
    if not folder:
        return
    was = page.viewport_size
    for w, h in sizes:
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(200)
        page.locator(where or NOTE).first.scroll_into_view_if_needed()
        page.screenshot(path=f"{folder}/{name}-{w}.png")
    page.set_viewport_size(was)


class Held:
    """What both kinds of test ask."""

    def holds(self, spell="Bless", **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "concentration": spell, **more})

    def ended(self):
        return [e["summary"] for e in self.story("concentration_broken")]

    def owed(self):
        return [x["dc"] for x in ((self.disk("characters", "kim").get("concentrationSaves") or {}).get("due") or [])]

    def spell(self):
        return self.disk("characters", "kim").get("concentration")

    def hurt(self, page, n):
        hurt(page, n)
        page.keyboard.press("Escape")           # the box for hit points hangs open over what is asked


class AtTheTable(Held, Screens):
    """The DM's desk and a player's phone, on one real server."""

    def setUp(self):
        super().setUp()
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.host()
        self.kim, self.ann = self.seat("Kim", "kim"), self.seat("Ann", "ann")
        self.holds()
        self.keep("encounters", FIGHT)

    def desk(self, mode):
        desk = self.open(mode, role="dm", token=self.dm)
        desk.set_viewport_size({"width": 1280, "height": 900})
        return desk

    def both(self):
        dm = self.desk("dm-stage")
        dm.wait_for_selector(".combatant")
        return dm, self.open("sheet", token=self.kim)

    def line(self, dm, who="Kim Ironhand"):
        return dm.locator(".combatant", has_text=who)

    def hits(self, dm, n, who="Kim Ironhand"):
        row = self.line(dm, who)
        row.locator("input[type=number]").first.fill(str(n))
        row.locator("button:text-is('Hit')").click()

    def test_the_dms_hit_asks_the_player_and_a_failed_roll_ends_it_with_a_way_back(self):
        dm, kim = self.both()
        self.assertIsNone(self.disk("characters", "kim").get("concentrationSaves"), "opening an older hero changes nothing")
        kim.evaluate(FALLS, LOW)
        self.hits(dm, 5)
        self.shows(kim, "DC 10 Constitution save to keep Bless", NOTE)
        self.shows(dm, "DC 10 Constitution save to keep Bless", ".combatant .focus-note")
        shoot(kim, "sheet-due")
        shoot(dm, "stage-due", ".combatant .focus-note")
        kim.click(f"{NOTE} button:has-text('Roll it +4')")
        self.shows(kim, "Lost Concentration on Bless: rolled 6 against DC 10", NOTE)
        self.shows(dm, "Lost Concentration on Bless: rolled 6 against DC 10", ".combatant .focus-note")
        shoot(kim, "sheet-lost")
        self.told(kim, "You lose Bless: 6 against DC 10")
        self.came(self.ended, ["Lost Concentration on Bless: rolled 6 against DC 10"])
        line = self.story("concentration_broken")[0]
        self.assertEqual((line["characterId"], line["payload"]["why"]), ("kim", "save"))
        self.assertIsNone(self.spell())
        # The Story has it, on the DM's screen and on the player's.
        story = self.desk("dm-story")
        self.shows(story, "Lost Concentration on Bless: rolled 6 against DC 10", "main")
        kim.wait_for_timeout(500)
        self.press(kim, "I still have it")
        doors.hero_page(kim, "defences")
        self.shows(kim, "Concentrating on Bless", NOTE)
        self.came(self.spell, "Bless")
        self.came(lambda: [e["summary"] for e in self.story("concentration_back")], ["Still concentrating on Bless after all"])
        self.assertEqual(self.owed(), [])

    def test_one_save_for_each_hit_and_they_are_there_after_a_reload(self):
        dm, kim = self.both()
        self.hits(dm, 5)
        self.came(self.owed, [10])
        self.hurt(kim, 21)
        self.came(self.owed, [10, 10])
        self.shows(kim, "2 Constitution saves to keep Bless, one for each hit: DC 10, then DC 10", NOTE)
        kim.reload()
        self.shows(kim, "2 Constitution saves", NOTE)
        kim.evaluate(FALLS, HIGH)
        kim.click(f"{NOTE} button:has-text('Roll it')")
        self.told(kim, "You keep Bless: 23 against DC 10") if kim.evaluate("() => Boolean(window.said)") else None
        self.shows(kim, "DC 10 Constitution save to keep Bless", NOTE)
        # The DM heard the other one said out loud.
        self.shows(dm, "DC 10 Constitution save to keep Bless", ".combatant .focus-note")
        self.press(dm, "Kept it", ".combatant")
        self.came(self.owed, [])
        kim.wait_for_selector(NOTE, state="detached")
        doors.hero_page(kim, "defences")
        self.shows(kim, "Concentrating on Bless", NOTE)
        self.assertNotIn("save", kim.inner_text(NOTE))
        self.assertEqual((self.spell(), self.ended()), ("Bless", []))

    def test_the_dm_and_the_player_answer_in_the_same_moment(self):
        dm, kim = self.both()
        self.hits(dm, 5)
        self.shows(kim, "I lost it", NOTE)
        self.shows(dm, "Lost it", ".combatant .focus-note")
        first = []

        def late(route):
            """The player's answer is on its way when the DM's gets there."""
            if route.request.method == "PUT" and not first:
                first.append(1)
                self.press(dm, "Lost it", ".combatant")
                end = words.link.time.monotonic() + 8
                while self.spell() and words.link.time.monotonic() < end:
                    dm.wait_for_timeout(30)
            route.fallback()
        kim.route("**/api/characters/kim*", late)
        self.press(kim, "I lost it")
        self.told(kim, "That was already settled")
        self.assertEqual(first, [1])
        kim.wait_for_timeout(500)
        self.assertEqual(self.ended(), ["Lost Concentration on Bless: failed a save of DC 10"])

    def test_it_ends_by_itself_and_is_told_once(self):
        dm, kim = self.both()
        row = self.line(dm)
        row.locator("button:text-is('More')").click()
        row.locator("button:text-is('Stunned')").click()
        self.shows(kim, "Lost Concentration on Bless: Stunned", NOTE)
        self.came(self.ended, ["Lost Concentration on Bless: Stunned"])
        self.press(kim, "OK")
        self.came(lambda: self.disk("characters", "kim").get("concentrationLast"), None)
        # The DM says what they hold now, and hits them to nothing.
        row.locator("button:text-is('conc')").click()
        dm.fill(".action-sheet input", "Fly")
        self.press(dm, "OK", ".action-sheet")
        doors.hero_page(kim, "defences")
        self.shows(kim, "Concentrating on Fly", NOTE)
        doors.hub(kim)
        self.hits(dm, 60)
        self.shows(kim, "Lost Concentration on Fly at 0 hit points", NOTE)
        self.assertEqual(kim.locator(f"{NOTE} button:text-is('I still have it')").count(), 0)
        self.came(lambda: len(self.ended()), 2)
        kim.wait_for_timeout(500)
        self.assertEqual(self.ended()[1:], ["Lost Concentration on Fly at 0 hit points"])
        self.assertEqual((dm.crashed, kim.crashed), ([], []))

    def test_a_foe_has_the_same_and_no_player_reads_its_numbers(self):
        dm = self.desk("dm-stage")
        dm.wait_for_selector(".combatant")
        dm.evaluate(FALLS, LOW)
        self.hits(dm, 30, "Cultist")
        self.shows(dm, "DC 15 Constitution save to keep Hold Person", ".focus-note.is-due")
        self.came(lambda: "concentrationSaves" in str(self.disk("encounters", "current")), True)
        seen = self.get("/api/encounters/current", token=self.kim).body["combatants"][1]
        self.assertEqual({k for k in seen if k in ("conSave", "concentrationSaves", "concentrationLast")}, set())
        self.assertEqual(seen["concentrating"], "Hold Person")
        dm.click(".focus-note button:has-text('Roll it +0')")
        self.shows(dm, "Lost Concentration on Hold Person: rolled 2 against DC 15", ".combatant:has(.is-foe)")
        self.came(lambda: self.disk("encounters", "current")["combatants"][1]["concentrating"], None)
        self.assertEqual(self.ended(), [], "the Story is about the heroes")

    def test_another_player_cannot_answer_for_them(self):
        now = {**self.disk("characters", "kim"), "concentration": None}
        self.assertEqual(self.put("/api/characters/kim?changed=concentration", now, token=self.ann).status, 403)
        self.assertEqual(self.put("/api/characters/kim?changed=concentration", now, token=self.kim).status, 200)

    def test_the_volume_with_both_connected(self):
        """Each device has its own, and one heard now follows at once."""
        dm, kim = self.desk("settings"), self.open("settings", token=self.kim)
        dm.fill("#volume", "20")
        self.assertEqual(kim.input_value("#volume"), "80")
        kim.fill("#volume", "0")
        self.assertEqual((dm.input_value("#volume"), kim.input_value("#volume")), ("20", "0"))
        for page, says in ((dm, "20 percent"), (kim, "silent")):
            page.reload()
            page.wait_for_selector("#volume")
            self.assertEqual(page.get_attribute("#volume", "aria-valuetext"), says)


class OnTheSheet(Held, Screens):
    """One player, with the server and with this browser's own storage."""

    def test_real_dice_and_letting_go(self):
        self.holds()
        page = self.open("sheet")
        self.hurt(page, 6)
        page.click(f"{NOTE} button:text-is('I kept it')")
        self.told(page, "You keep Bless")
        self.assertEqual((self.spell(), self.owed(), self.ended()), ("Bless", [], []))
        doors.hero_page(page, "defences")
        page.wait_for_timeout(500)
        # A thumb that bounces lets go, and does not take that back.
        page.evaluate("""async (w) => { const at = (t) => [...document.querySelectorAll(w + ' button')].find((b) => b.textContent === t);
          at('Let it go').click(); await new Promise((r) => { setTimeout(r, 600); }); at('I still have it')?.click(); }""", NOTE)
        self.came(self.ended, ["Let go of Bless"])
        self.shows(page, "I still have it", NOTE)
        page.wait_for_timeout(600)
        self.assertEqual((self.spell(), self.ended(), self.story("concentration_back")), (None, ["Let go of Bless"], []))

    def test_a_save_that_is_not_kept_loses_nothing(self):
        self.holds()
        page = self.open("sheet")
        self.hurt(page, 6)
        self.shows(page, "I lost it", NOTE)
        self.cut(page)
        self.press(page, "I lost it")
        self.told(page, words.SILENT)
        self.shows(page, "DC 10 Constitution save to keep Bless", NOTE)
        self.assertEqual((self.spell(), self.ended()), ("Bless", []))
        self.mend(page)
        page.wait_for_timeout(500)
        self.press(page, "I lost it")
        self.came(self.ended, ["Lost Concentration on Bless: failed a save of DC 10"])

    def test_the_armed_mode_the_other_tabs_and_the_keyboard(self):
        self.holds()
        page = self.open("sheet")
        self.hurt(page, 6)
        self.shows(page, "Roll it", NOTE)
        page.click("#rollmode button:text-is('Advantage')")
        doors.hero_page(page, "features")
        self.shows(page, "DC 10 Constitution save", NOTE)
        small = page.evaluate("""(w) => [...document.querySelectorAll(w + ' button')]
          .filter((b) => b.getBoundingClientRect().height < 44).map((b) => b.textContent)""", NOTE)
        self.assertEqual(small, [])
        page.evaluate(FALLS, HIGH)
        page.focus(f"{NOTE} button:has-text('Roll it')")
        page.keyboard.press("Enter")
        self.told(page, "You keep Bless")
        self.came(lambda: [(r["payload"]["label"], r["payload"]["advantage"]) for r in self.story("roll")], [("Save to keep Bless", True)])
        self.assertIsNone(page.evaluate("async () => (await import('/modes/sheet/rollmode.js')).armed()"), "spent")

    def test_another_spell_takes_its_place(self):
        self.holds("Bless", classes=[{"class": "wizard", "level": 5}], spells={"known": [], "prepared": ["fly"]}, inventory=[{"id": "pouch", "name": "Component Pouch", "qty": 1}],
                   concentrationSaves={"on": "Bless", "due": [{"id": "a", "dc": 12}]})
        page = self.open("sheet")
        doors.hero_page(page, "spells")
        before = self.disk("characters", "kim")
        doors.cast(page, "Fly")
        yes = page.locator(".action-sheet button:text-is('Cast it, and let Bless go')")
        yes.wait_for()
        self.assertEqual((self.disk("characters", "kim"), self.story()), (before, []), "asked first, and nothing is written")
        yes.click()
        # Asked first, and nothing is paid or given up until that is answered.
        page.wait_for_selector(".give-who")
        self.assertEqual(self.spell(), "Bless")
        page.click(".action-sheet button:text-is('Cast it for nobody here')")
        self.came(self.spell, "Fly")
        self.came(self.ended, ["Stopped concentrating on Bless to cast Fly"])
        self.assertEqual(self.owed(), [])

    def test_in_this_browsers_own_storage_and_in_solo_combat(self):
        page = self.page(role="player", last="kim")
        page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        page.goto(f"{self.base}/#lobby")
        page.wait_for_selector("main button:visible")
        self.assertEqual(page.evaluate(self.mode), "local")
        page.evaluate("""async (h) => { const { db } = await import('/core/db.js');
          await db.put('characters', h); }""", {**hero("kim", "Kim Ironhand"), "concentration": "Bless"})
        page.goto(f"{self.base}/#combat")
        page.reload()
        self.press(page, "New encounter")
        self.press(page, "Add Kim Ironhand")
        shoot(page, "combat-held")
        page.evaluate(FALLS, LOW)
        page.fill(".fighter input", "7")
        page.click(".fighter button:text-is('Hit')")
        self.shows(page, "DC 10 Constitution save to keep Bless", ".fighter .focus-note")
        shoot(page, "combat-due")
        page.click(".fighter .focus-note button:has-text('Roll it')")
        self.shows(page, "Lost Concentration on Bless: rolled 6 against DC 10", ".fighter .focus-note")
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate("""async () => (await (await import('/core/events.js'))
          .query({ type: 'concentration_broken' })).map((e) => [e.characterId, e.summary])"""),
                         [["kim", "Lost Concentration on Bless: rolled 6 against DC 10"]])
        page.goto(f"{self.base}/#sheet")
        self.shows(page, "Lost Concentration on Bless", NOTE)
        self.press(page, "I still have it")
        doors.hero_page(page, "defences")
        self.shows(page, "Concentrating on Bless", NOTE)


class Volume(Screens):
    GAIN = "async () => (await import('/core/audio.js')).master()?.gain.value"

    def near(self, page, want):
        self.until(page, f"async (n) => Math.abs((await ({self.GAIN})()) - n) < 0.01", want)

    def test_it_is_heard_at_once_and_nothing_is_nothing(self):
        page = self.open("settings")
        self.shows(page, "Sound effects are off. This still sets", "main")
        shoot(page, "settings-volume", "#volume")
        # What plays through the core, and what plays beside it.
        page.evaluate("""() => { window.Audio = class extends EventTarget { constructor() { super(); window.beside = this; }
          play() { return Promise.resolve(); } pause() {} }; }""")
        self.press(page, "Rain")
        self.near(page, 0.8)
        page.focus("#volume")
        for _ in range(4):
            page.keyboard.press("ArrowLeft")
        self.assertEqual((page.input_value("#volume"), page.get_attribute("#volume", "aria-valuetext")), ("60", "60 percent"))
        self.near(page, 0.6)
        page.keyboard.press("Home")
        self.near(page, 0)
        self.shows(page, "At 0 you hear nothing", "main")
        page.reload()
        page.wait_for_selector("#volume")
        self.assertEqual((page.input_value("#volume"), page.get_attribute("#volume", "aria-valuetext")), ("0", "silent"))
        self.press(page, "Rain")
        self.near(page, 0)
        self.assertEqual(page.crashed, [])

    def test_a_sample_when_it_is_let_go(self):
        page = self.open("settings")
        page.evaluate("""() => { window.started = []; const real = AudioBufferSourceNode.prototype.start;
          AudioBufferSourceNode.prototype.start = function (...a) { if (this.buffer.length > 1) window.started.push(this.buffer.length); return real.apply(this, a); }; }""")
        box = page.locator("#volume")
        # The cards of Settings that ask the server first are drawn when it has answered: not under the drag.
        page.wait_for_function("""() => { const now = document.querySelector('#volume'); if (window.wasBox !== now) { window.wasBox = now; window.since = performance.now(); }
          return performance.now() - window.since > 700; }""")

        def drag(to):
            box.scroll_into_view_if_needed()
            at = box.bounding_box()
            page.mouse.move(at["x"] + at["width"] * .8, at["y"] + at["height"] / 2)
            page.mouse.down()
            page.mouse.move(at["x"] + at["width"] * to, at["y"] + at["height"] / 2, steps=5)
        drag(.5)
        page.mouse.up()
        page.wait_for_timeout(500)
        self.assertEqual(page.evaluate("() => window.started.length"), 0, "sound is off")
        self.assertEqual(box.input_value(), "50")
        page.click("main .sound-toggle")
        self.shows(page, "Sound effects are on for this device.", "main")
        self.until(page, "() => window.started.length === 1")
        page.wait_for_timeout(600)
        drag(.3)
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("() => window.started.length"), 1, "not while it is held")
        page.mouse.up()
        self.until(page, "() => window.started.length === 2")

    def test_the_soundboard_follows_too(self):
        page = self.open("settings", role="dm")
        got = page.evaluate("""async () => {
          window.Audio = class extends EventTarget { constructor() { super(); window.beside = this; }
            play() { return Promise.resolve(); } pause() {} };
          const real = window.fetch;
          window.fetch = async (u, o) => (/sfx/.test(String(u)) ? new Response(JSON.stringify({ ok: true,
              results: [{ name: 'Gate', preview: 'https://x.test/a.mp3', attribution: 'x' }] }), { headers: { 'content-type': 'application/json' } })
            : /providers/.test(String(u)) ? new Response(JSON.stringify({ available: true, providers: { freesound: { configured: true } }, capabilities: [],
                willDo: { table_sfx: { find: { service: 'freesound', label: 'Freesound', model: null, cents: 0 } } } }),
              { headers: { 'content-type': 'application/json' } }) : real(u, o));
          const { soundboard } = await import('/modes/dm/soundboard.js');
          const audio = await import('/core/audio.js');
          (await import('/core/providers.js')).forget();
          const box = document.createElement('div'); document.body.append(box);
          const draw = () => box.replaceChildren(soundboard(draw));
          // The button itself, once it is there and can be pressed.
          const button = async (words) => {
            for (let i = 0; i < 200; i += 1) {
              const b = [...box.querySelectorAll('button')].find((x) => x.textContent === words && !x.disabled);
              if (b) return b;
              await new Promise((r) => { setTimeout(r, 50); });
            }
            throw new Error(`no button "${words}" in: ${box.textContent}`); };
          draw(); box.querySelector('button').click();
          const find = await button('Find one');
          box.querySelector('input').value = 'gate'; find.click();
          (await button('Play')).click();
          const before = window.beside.volume; audio.setVolume(0.25);
          return [before, window.beside.volume]; }""")
        self.assertEqual(got, [0.8, 0.25])


class WhatAPlayerIsSent(unittest.TestCase):
    def test_a_foes_saves_stay_with_the_dm(self):
        due = {"conSave": 3, "concentrationSaves": {"on": "Bless", "due": [{"id": "a", "dc": 17}]},
               "concentrationLast": {"id": "b", "on": "Fly", "why": "save", "dc": 17}}
        for show in (False, True):
            fight = {"started": True, "showMonsterHp": show, "combatants": [
                {"kind": "pc", "name": "Kim", "hp": 9, "hpMax": 9, **due}, {"kind": "monster", "name": "Ogre", "hp": 9, "hpMax": 9, **due}]}
            kim, ogre = table.redact_encounter(fight, {"id": "p", "role": "player"})["combatants"]
            self.assertEqual([k for k in due if k in ogre], [])
            self.assertEqual({k: kim.get(k) for k in due}, due)


if __name__ == "__main__":
    unittest.main()
