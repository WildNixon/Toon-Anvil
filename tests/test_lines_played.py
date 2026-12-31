"""The DM's spoken lines on the screen: in a talk, in a shop and in Settings, played on the DM's computer alone."""
import json
import os
import unittest
from pathlib import Path

import tests.test_words as words
import tests.test_desk_fits as desk
from tests.test_soundpack import HEAR, MP3, OTHER
from tests.test_voicelines import Made
from tests.test_words import Screens
import voicelines

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
SHOTS = os.environ.get("DM_SHOTS")
FULL = desk.Fits.__mro__[1]        # the full evening, without the tests of that file


class Lines(Made, Screens):
    def recorded(self, **files):
        here = self.sandbox.data / "lines"
        here.mkdir(exist_ok=True)
        for name, body in files.items():
            (here / f"{name.replace('_', '-')}.mp3").write_bytes(body)

    def shot(self, page, name):
        if SHOTS:
            page.screenshot(path=str(Path(SHOTS) / f"lines-{name}.png"))


class InATalk(Lines, FULL):
    def test_whoever_is_there_has_words_and_a_voice(self):
        self.recorded(sailor_meet_1=MP3, sailor_meet_2=OTHER)
        page = self.full("talk")
        page.evaluate(HEAR)
        box = "[aria-label='What they say'] .lines-host"
        who, moment = f"{box} label:has-text('sounds like') select", f"{box} label:has-text('The moment') select"
        self.shows(page, "Orla Venn sounds like", box)
        page.select_option(who, "sailor")
        self.shows(page, "Permission to come aboard?", box)
        self.assertEqual(page.locator(f"{box} .line-row button").count(), 2)
        page.click(f"{box} .line-row button >> nth=0")
        self.until(page, "() => window.played.length === 1")
        page.select_option(moment, "cross")
        self.shows(page, "Tide does not wait", box)
        self.shows(page, "read it out", box)
        self.assertEqual(page.locator(f"{box} .line-row button").count(), 0)
        # What a talk needs comes first, and nothing is left out.
        kinds = page.evaluate("(s) => [...document.querySelectorAll(s)[1].options].map((o) => o.value)", f"{box} select")
        self.assertEqual((kinds[0], set(kinds)), ("meet", set(voicelines.book()["speakers"]["sailor"]["lines"])))
        self.assertLess(kinds.index("bye"), kinds.index("order"))
        page.select_option(moment, "order")
        self.shows(page, "Hard over!", box)
        page.select_option(moment, "meet")
        self.shot(page, "talk")
        # The choice is kept for that person, on this computer.
        page.reload()
        page.wait_for_selector(box)
        self.until(page, "(s) => document.querySelector(s)?.value === 'sailor'", f"{box} select")
        self.assertEqual(page.crashed, [])


class InAShop(Lines):
    def test_a_smith_has_a_smiths_words(self):
        self.recorded(smith_haggle_1=MP3, smith_haggle_2=OTHER)
        self.sandbox.write_record("shops", "s1", {"id": "s1", "name": "Iron and Ash", "type": "smith", "size": "town", "campaignId": "c", "stock": []})
        self.host()
        page = self.open("dm-world", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.evaluate(HEAR)
        page.click("[role='tab']:has-text('Shops')")
        page.click("[data-shop='s1'] > summary")
        page.click("[data-shop='s1'] summary:text-is('What they say')")
        box = "[data-shop='s1'] .lines-host"
        self.shows(page, "Iron and Ash sounds like", box)
        self.assertEqual(page.input_value(f"{box} select"), "smith")
        page.click(f"{box} button:text-is('Haggling')")
        self.shows(page, "That price? For this?", box)
        page.click(f"{box} button:text-is('Play any of these')")
        self.until(page, "() => window.played.length === 1")
        self.shot(page, "shop")
        self.assertEqual(page.crashed, [])


class WhoSoundsLikeWhom(Lines):
    def test_by_what_is_written_of_them(self):
        self.host()
        page = self.open("settings", role="dm", token=self.dm)
        want = {"Lord Harrow": "lord", "Lady Harrow": "noble", "The barkeep": "barkeep", "A village healer": "healer", "Sir Ambrose, a knight": "knight", "Gnome tinker": "tinker",
                "Orc warchief": "orc", "Count Orlo, a vampire": "vampire", "The necromancer": "lich", "Stone golem": "golem", "An old farmer": "farmer", "City clerk": "clerk",
                "Elf ranger": "ranger", "A captive": "prisoner", "A guard": "guard", "Red dragon": "dragon", "Mira": "innkeeper"}
        got = page.evaluate("async (names) => { const { soundsLike } = await import('/modes/dm/lines.js'); return Object.fromEntries(names.map((name) => [name, soundsLike({ name })])); }", list(want))
        self.assertEqual(got, want)
        self.assertLessEqual(set(got.values()), set(voicelines.book()["speakers"]))


class InSettings(Lines):
    def test_voices_chosen_and_lines_recorded(self):
        self.host()
        page = self.open("settings", role="dm", token=self.dm)
        page.evaluate(HEAR)
        page.click("summary:text-is('Spoken lines')")
        self.shows(page, "0 of 927 lines are recorded")
        self.assertEqual(self.eleven.said, [])
        page.click("[data-does='look']")
        self.shows(page, "100,000 credits left")
        page.select_option("[data-does='voice:hag']", "voice00004")
        self.until(page, "() => document.querySelector(\"[data-does='voice:hag']\").value === 'voice00004' && !document.querySelector(\"[data-does='try:hag']\").disabled")
        page.click("[data-does='try:hag']")
        page.wait_for_selector("[data-does='hear:hag']")
        self.assertIn("voice00004", self.eleven.said[0][0])
        page.click("[data-does='hear:hag']")
        self.until(page, "() => window.played.length === 1")
        self.shot(page, "settings")
        page.click("[data-does='firsts']")
        self.shows(page, "41 of 927 lines are recorded")
        self.assertEqual(len(self.eleven.said), 41)
        # The credits run out in the middle: it stops, and says so.
        self.eleven.used = self.eleven.limit - 150
        page.click("[data-does='all']")
        self.shows(page, "too few for this line")
        self.assertLessEqual(self.eleven.used, self.eleven.limit)
        self.assertEqual(json.loads((self.sandbox.data / "lines" / "cast.json").read_text())["hag"]["id"], "voice00004")
        self.assertEqual(page.crashed, [])

    def test_a_player_has_none_of_it(self):
        self.host()
        kim = self.join(self.code, "Kim")["token"]
        page = self.open("settings", token=kim)
        self.shows(page, "Sound with no key and no network")
        self.assertEqual(page.locator("text=Spoken lines").count(), 0)


if __name__ == "__main__":
    unittest.main()
