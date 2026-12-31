"""Names written in more than one way, and words a reading program got wrong: found, corrected everywhere, undone.

The book is invented, and so are its misprints.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_words as words
from tests.test_v361_adventure import MILL, Mill, beast, part, text

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
PICTURES = os.environ.get("PICTURES")
ROOT = Path(__file__).resolve().parents[1]

LEAD = "The road is long and the night is cold. They walk to the mill, and that is where the guard waits. The hall of the king is dark. "


def ask(code, given):
    head = """import fs from 'node:fs';
      const { alike, speller, correctReview, pairKey, tidyFixes } = await import('./app/core/spellings.js');
      const { misread } = await import('./app/core/misread.js');
      const right = new Set(JSON.parse(fs.readFileSync('app/data/words.json', 'utf8')).words.split(' '));
      const given = JSON.parse(fs.readFileSync(0, 'utf8'));"""
    done = subprocess.run(["node", "--input-type=module", "-e", head + code], cwd=ROOT, input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Finding(unittest.TestCase):
    def names(self, *said, **more):
        rows = [{"text": s, "page": i + 1} if isinstance(s, str) else s for i, s in enumerate(said)]
        got = ask("console.log(JSON.stringify(alike(given.rows, { known: given.known || [], not: given.not || [], real: right })))", {"rows": rows, **more})
        return {g["keep"]: {f["text"]: f["sure"] for f in g["forms"][1:]} for g in got}

    def words(self, said):
        got = ask("console.log(JSON.stringify(misread([{ text: given, page: 4 }], right)))", said)
        return {w["from"]: (w["to"], w["sure"]) for w in got}

    MANY = "It lies past Thornwick. We saw Thornwick burn. Nobody leaves Thornwick now."

    def test_a_name_that_was_misread(self):
        self.assertEqual(self.names(self.MANY, "Then in Thomwick it rains."), {"Thornwick": {"Thomwick": True}})
        self.assertEqual(self.names(self.MANY, {"text": "1. Thomwick Keep", "page": 9, "title": True}), {"Thornwick": {"Thomwick": True}})

    def test_a_sign_a_capital_or_a_space(self):
        self.assertEqual(self.names("We saw Va\u00ebl. We saw Vael and Vael."), {"Vael": {"Va\u00ebl": True}})
        self.assertEqual(self.names(self.MANY, "Here Thorn wick ends."), {"Thornwick": {"Thorn wick": False}})
        self.assertEqual(self.names("We saw Crow Yard. In Crow Yard it rains.", "Then CrowYard fell."), {"Crow Yard": {"CrowYard": True}})

    def test_one_that_is_only_close_is_asked_about(self):
        self.assertEqual(self.names("Then Ellison left. We met Ellison. He is Ellison.", "Later Elison fled."), {"Ellison": {"Elison": False}})

    def test_a_long_name_met_far_more_often_is_sure(self):
        self.assertEqual(self.names(*["We saw Vizeron again."] * 12, "Then Vixeron spoke."), {"Vizeron": {"Vixeron": True}})
        # With another first letter it may be a brother.
        self.assertEqual(self.names(*["We saw Sarithel again."] * 12, "Then Zarithel spoke."), {"Sarithel": {"Zarithel": False}})

    def test_two_people_are_left_alone(self):
        self.assertEqual(self.names("We met Brennan and Brennar. Then Brennan left. We saw Brennan."), {}, "in one breath")
        self.assertEqual(self.names("We met Carlotta. Then Carlotta left.", "We met Carlotto. Then Carlotto left."), {}, "met as often")

    def test_what_is_made_of_a_name_is_no_misprint(self):
        self.assertEqual(self.names("We saw Barovar. In Barovar. Of Barovar.", "The Barovarian lords. These Barovars. In Barovar's hall."), {})

    def test_words_of_the_rules_are_no_names(self):
        self.assertEqual(self.names("Roll Perception. Use Perception. Then Perception.", "Roll Deception."), {})

    def test_what_the_dm_said_is_two_names(self):
        self.assertEqual(self.names(self.MANY, "Then in Thomwick it rains.", **{"not": ["Thomwick / Thornwick"]}), {})

    def test_the_smallest_words(self):
        got = self.words(LEAD * 2 + "Tbe door opens. He sees tlie lamp and thc guard, in the hall ofthe king. Tliat is wliere it ends.")
        for wrong, right in {"Tbe": "The", "tlie": "the", "thc": "the", "ofthe": "of the", "Tliat": "That", "wliere": "where"}.items():
            self.assertEqual(got.get(wrong), (right, True), wrong)

    def test_words_that_are_right_and_words_of_its_own(self):
        self.assertEqual(self.words(LEAD + "The colour of my mother's armour. Roll 2d6 and 1d8 for the 3rd time, 30 ft away. The umbrak sleeps. Go, e.g. home. The guard's house."), {})

    def test_another_language_says_nothing(self):
        said = " ".join(f"der m\u00fcller geht zum wasser und sieht dort {w} am ufer stehen" for w in ("einen", "keinen", "seinen", "meinen", "deinen", "kleinen", "gro\u00dfen", "alten"))
        self.assertEqual(self.words(said + " und dann kommt wieder jemand vorbei der etwas sucht oder findet weil es nachts regnet aber niemand wei\u00df warum"), {})

    def put(self, said, *fixes):
        return ask("console.log(JSON.stringify(speller(given.fixes)(given.said)))", {"said": said, "fixes": fixes})

    def test_it_is_written_right_and_nothing_else_is(self):
        fix = {"from": "Thomwick", "to": "Thornwick"}
        self.assertEqual(self.put("Thomwick's THOMWICK, the Thomwicks. Thomwicken. [Thomwick guard](monsters/Thomwick)", fix),
                         "Thornwick's THORNWICK, the Thornwicks. Thomwicken. [Thornwick guard](monsters/Thomwick)")
        self.assertEqual(self.put("data:image/png;base64,/Thomwick/", fix), "data:image/png;base64,/Thomwick/")

    def test_a_longer_name_is_not_put_twice(self):
        fix = {"from": "Thorn", "to": "Thorn Keep"}
        self.assertEqual(self.put("Thorn and Thorn Keep", fix), "Thorn Keep and Thorn Keep")

    def test_a_word_is_put_right_only_as_it_was_written(self):
        self.assertEqual(self.put("tbe Tbe tbes, tbe.", {"from": "tbe", "to": "the", "word": True}), "the Tbe tbes, the.")

    def test_two_of_one_faction_become_one(self):
        got = ask("""const f = (name, ...ties) => ({ key: name, name, agenda: '', on: true, ties: ties.map((to) => ({ to, words: 'rival of', feeling: -1 })) });
          const r = { title: 'x', rows: [], monsters: [], items: [], world: { factions: [f('Black Guild'), f('Blaek Guild', 'Watch'), f('Watch', 'Blaek Guild')], regions: [],
            quests: [{ key: 'q', name: 'q', text: '', reward: '', helps: 'Watch', crosses: 'Blaek Guild', region: null }] } };
          console.log(JSON.stringify(correctReview(r, [{ from: 'Blaek', to: 'Black' }]).world));""", {})
        self.assertEqual([f["name"] for f in got["factions"]], ["Black Guild", "Watch"])
        self.assertEqual(got["factions"][1]["ties"][0]["to"], "Black Guild")
        self.assertEqual(got["quests"][0]["crosses"], "Black Guild")


WRONG = "Tbe lamp burns in Thomwick. Then Elison Marsh spoke."
BOOK = {**MILL, "sections.json": [*MILL["sections.json"],
        part("thornwick", "3. Thomwick Keep", 5, text(LEAD * 2 + "It lies past Thornwick. We saw Thornwick burn. Nobody leaves Thornwick now. " + " ".join(f"On day {n} they reach Thornwick." for n in range(9))), text(WRONG)),
        part("marsh", "4. The Marsh", 6, text("Then Ellison left. We met Ellison. He is Ellison."))],
        "monster.json": [*MILL["monster.json"], {"id": "tw", "title": "Thomwick Guard", "page": 8, "text": beast("Thomwick Guard", "Medium humanoid (human), neutral", 11, 32, "1/2")}]}


class OnTheScreen(Mill):
    def shelve(self, read, doc="drowned-mill"):
        super().shelve(BOOK if read is MILL else read, doc)

    def says(self, name):
        """The words of a page as they are read, without where its links lead."""
        return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", " ".join(p["text"] for p in self.one(name)["parts"]))

    def test_before_it_is_brought_in(self):
        page = self.review()
        box = page.locator(".names-check")
        if PICTURES:
            box.screenshot(path=f"{PICTURES}/spelling.png")
        box.get_by_role("button", name="sure one").click()
        self.until(page, "() => [...document.querySelectorAll('.adv-tick span')].some((x) => x.textContent === '3. Thornwick Keep')")
        self.assertIn("Thornwick Guard", page.locator(".adv").inner_text())
        # Undone, and done again.
        box.get_by_role("button", name="Undo the last correction").click()
        self.until(page, "() => [...document.querySelectorAll('.adv-tick span')].some((x) => x.textContent === '3. Thomwick Keep')")
        box.get_by_role("button", name="sure one").click()
        # The one it asks about.
        row = page.locator("[data-name='Ellison']")
        self.assertIn("Elison", row.inner_text())
        row.get_by_role("button", name="Write Ellison everywhere").click()
        row.wait_for(state="detached")
        if PICTURES:
            page.locator(".names-check").screenshot(path=f"{PICTURES}/spelling-after.png")
        self.bring(page)
        self.assertIn("The lamp burns in Thornwick. Then Ellison Marsh spoke.", self.says("3. Thornwick Keep"))
        self.assertIn("Thornwick Guard", [m["name"] for m in self.all("custom-monsters")])
        root = next(p for p in self.all("pages") if p.get("adventure") and not p.get("within"))
        self.assertIn({"from": "Thomwick", "to": "Thornwick"}, root["spellings"])
        self.assertEqual(page.crashed, [])

    def test_after_it_was_brought_in_and_undone(self):
        page = self.brought()
        page.get_by_text("Check the spelling", exact=True).first.click()
        box = page.locator(".names-check")
        box.get_by_role("button", name="sure one").click()
        box.get_by_text("Put right in").wait_for()
        self.assertIn("The lamp burns in Thornwick.", self.says("3. Thornwick Keep"))
        self.assertIn("Thornwick Guard", [m["name"] for m in self.all("custom-monsters")])
        box.get_by_role("button", name="Undo the last correction").click()
        box.get_by_text("The old spelling is back in").wait_for()
        self.assertIn("Tbe lamp", self.says("3. Thomwick Keep"))
        # What was only spelled right is no work of the DM's: it all goes when it is taken back.
        box.get_by_role("button", name="sure one").click()
        box.get_by_text("Put right in").wait_for()
        page.get_by_role("button", name="Take it all back").click()
        self.until(page, "() => !document.querySelector('.adv-contents')")
        self.assertEqual(self.pages(), [])
        self.assertEqual(page.crashed, [])

    def test_two_names_and_a_right_word_are_not_asked_again(self):
        page = self.brought()
        page.get_by_text("Check the spelling", exact=True).first.click()
        row = page.locator("[data-name='Ellison']")
        row.get_by_role("button", name="are different names").click()
        row.wait_for(state="detached")
        page.reload()
        page.locator(".names-check, .adv-contents").first.wait_for()
        if not page.locator(".names-check").count():
            page.get_by_text("Check the spelling", exact=True).first.click()
        page.locator(".names-check").wait_for()
        self.assertEqual(page.locator("[data-name='Ellison']").count(), 0)

    def test_any_name_everywhere(self):
        page = self.brought()
        page.get_by_text("Check the spelling", exact=True).first.click()
        box = page.locator(".names-check")
        box.get_by_text("Change any name everywhere").click()
        box.get_by_label("It says").fill("Mill Thug")
        box.get_by_label("It should say").fill("Weir Thug")
        box.get_by_role("button", name="Change it everywhere").click()
        box.get_by_text("Put right in").wait_for()
        self.assertIn("Weir Thug", [m["name"] for m in self.all("custom-monsters")])

    def test_a_player_is_sent_none_of_it(self):
        page = self.review()
        page.locator(".names-check").get_by_role("button", name="sure one").click()
        self.bring(page)
        root = next(p for p in self.all("pages") if p.get("adventure") and not p.get("within"))
        import table
        seen = table.redact_page({**root, "shown": True}, {"id": "p1", "role": "player", "characterIds": ["c1"]}) or {}
        self.assertFalse({"spellings", "twoNames"} & set(seen))


if __name__ == "__main__":
    unittest.main()
