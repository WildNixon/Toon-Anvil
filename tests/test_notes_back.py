"""A copy of the world brought back in after the world went on (review 2,
findings 1 and 2): only what was edited in a file changes here, nothing newer is
replaced unsaid, and nothing is opened to players."""
from __future__ import annotations

import re
import shutil
import unittest
import zipfile

import tests.test_markdown as md
import tests.test_words as words
from tests.test_markdown import PNG, page

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
QUEST, VEX, HAND, MARSH = ("Quests/The Flood part 1 2.md", "People/Baron Vex.md", "Factions/The Veiled Hand.md", "Regions/Salt March.md")
OTHER = PNG[:-8] + "AAAAAAA="


class Back(md.OutAndIn.__bases__[0]):
    def out(self):
        """Take a copy out of the full world, and unpack it."""
        self.world()
        folder = self.tmp / "copy"
        with zipfile.ZipFile(self.take_out(self.desk())) as z:
            z.extractall(folder)
        return folder

    def edit(self, folder, name, *pairs):
        path = folder / name
        text = path.read_bytes().decode("utf-8")
        for old, new in pairs:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        path.write_bytes(text.encode("utf-8"))

    def look(self, what, readers=False):
        screen = self.desk()
        self.bring(screen, what, folder=not isinstance(what, list))
        if readers:
            screen.locator(".notes-tick", has_text="who can read what").click()
        return screen

    def take(self, screen, n):
        screen.locator(".notes-tick", has_text="Also bring in").click()
        self.shows(screen, f"Bring in {n} note", ".notes-acts")
        self.go(screen)
        self.assertEqual(screen.crashed, [])

    def row(self, screen, name):
        return screen.locator(".notes-row", has_text=name).first.inner_text()

    def went_on(self):
        """An evening of play after the copy was taken."""
        vex = self.disk("npcs", "npc-baron-vex")
        vex.update(notes=[*vex["notes"], "WRITTEN IN PLAY"], disposition=5, ties=[
            {"id": "tie-x", "to": {"kind": "people", "id": "npc-z"}, "words": "hates", "way": "out", "feeling": -2, "shown": False}])
        self.keep("npcs", vex)
        quest = self.disk("pages", "pg-1")
        quest.update(state="done", picture=OTHER)
        quest["steps"] = [{**quest["steps"][0], "done": False}, {"id": "n", "text": "NEWSTEP", "done": True, "shown": True}]
        self.keep("pages", quest)
        camp = self.disk("campaigns", "c")
        camp["factions"][0].update(standing=4, ties=[{"id": "t", "to": {"kind": "people", "id": "npc-z"}}])
        self.keep("campaigns", camp)
        return self.everything()


class Pictures(Back):
    def test_a_note_without_its_picture_keeps_the_one_here(self):
        folder = self.out()
        shutil.rmtree(folder / "Pictures")
        self.edit(folder, QUEST, ("For Kim", "For Kim, now longer"))
        before = self.everything()
        for what in ([folder / QUEST], folder):
            screen = self.look(what)
            self.assertIn("Its picture was not among the files. The one here stays.", self.row(screen, "The Flood"))
            self.shot(screen, "no-picture")
        self.take(screen, 1)
        want = {**before, "pages/pg-1": {**before["pages/pg-1"]}}
        want["pages/pg-1"]["parts"] = [{**p, "text": "For Kim, now longer", "who": "dm"} if p["text"] == "For Kim" else p for p in want["pages/pg-1"]["parts"]]
        self.assertEqual(self.everything(), want)

    def test_a_new_one_without_its_picture_says_so(self):
        folder = self.out()
        shutil.rmtree(folder / "Pictures")
        (self.sandbox.data / "pages/pg-1.json").unlink()
        self.assertIn("Its picture was not among the files. It comes in without one.", self.row(self.look(folder), "The Flood"))

    def test_another_picture_in_the_folder_is_an_edit(self):
        folder = self.out()
        (folder / "Pictures/The Flood part 1 2 picture.png").write_bytes(md.base64.b64decode(OTHER.split(",")[1]))
        screen = self.look(folder)
        self.assertIn("Changes the picture.", self.row(screen, "The Flood"))
        self.take(screen, 1)
        got = self.disk("pages", "pg-1")
        self.assertEqual((got["picture"], got["pictureWho"], got["shown"], got["state"]), (OTHER, "dm", False, "open"))
        self.assertEqual(self.disk("npcs", "npc-baron-vex")["portrait"], PNG)


class OnlyWhatWasEdited(Back):
    def test_an_untouched_copy_changes_nothing_after_play(self):
        folder = self.out()
        before = self.went_on()
        for readers in (False, True):
            screen = self.look(folder, readers)
            self.shows(screen, "9 are here already", ".notes-io")
            self.shows(screen, "Nothing to bring in", ".notes-acts")
            self.assertEqual(screen.locator(".notes-tick", has_text="Also bring in").count(), 0)
            self.assertEqual(screen.locator(".notes-row").count(), 0)
        # Somebody renamed since: the file's link still leads by its old name.
        vex = {**self.disk("npcs", "npc-baron-vex"), "name": "Vex the Drowned"}
        self.keep("npcs", vex)
        self.shows(self.look(folder), "Nothing to bring in", ".notes-acts")
        self.assertEqual({**self.everything(), "npcs/npc-baron-vex": before["npcs/npc-baron-vex"]}, before)

    def test_one_edit_brings_that_and_leaves_the_rest(self):
        folder = self.out()
        self.edit(folder, VEX, ("Fears the bell.", "Fears the bell and the sea."))
        self.edit(folder, QUEST, ("For Kim", "For Kim, now longer"), ('state: "open"', 'state: "open"\nreward: "200 gp"'))
        self.edit(folder, HAND, ("Crown [[", "Burn, then crown [["))
        want = self.went_on()
        screen = self.look(folder, readers=True)
        self.assertIn("Changes the notes.", self.row(screen, "Baron Vex"))
        self.assertIn("Changes the reward and the text.", self.row(screen, "The Flood"))
        self.take(screen, 3)
        want["npcs/npc-baron-vex"]["notes"][0] = "Fears the bell and the sea."
        want["pages/pg-1"]["reward"] = "200 gp"
        want["pages/pg-1"]["parts"][1]["text"] = "For Kim, now longer"
        faction = want["campaigns/c"]["factions"][0]
        faction["agenda"] = faction["agenda"].replace("Crown", "Burn, then crown")
        self.assertEqual(self.everything(), want)
        self.shut(screen)
        self.shows(self.look(folder, readers=True), "Nothing to bring in", ".notes-acts")

    def test_changed_in_both_places(self):
        folder = self.out()
        self.edit(folder, VEX, ("disposition: -3", "disposition: 2"), ("Fears the bell.", "Fears nothing."), ('name: "Baron Vex"', 'name: "Baron Vexen"'))
        self.edit(folder, QUEST, ('state: "open"', 'state: "failed"'), ("Mine", "Mine, in the file"))
        self.went_on()
        vex = self.disk("npcs", "npc-baron-vex")
        vex["notes"][0] = "Fears the bell, and Kim."
        self.keep("npcs", {**vex, "name": "Lord Vex"})
        quest = self.disk("pages", "pg-1")
        quest["parts"][2]["text"] = "Mine, in the app"
        self.keep("pages", quest)
        screen = self.look(folder, readers=True)
        said = self.row(screen, "Baron Vexen")
        self.assertIn("Changed here too: the name and the notes. Both wordings stay.", said)
        self.assertIn("Changed here too, and stays as it is here: how they feel.", said)
        said = self.row(screen, "The Flood")
        self.assertIn("Changed here too: the text. Both wordings stay.", said)
        self.assertIn("stays as it is here: how it stands.", said)
        self.shot(screen, "both")
        self.take(screen, 2)
        now = self.disk("npcs", "npc-baron-vex")
        self.assertEqual((now["name"], now["disposition"], now["notes"]),
                         ("Lord Vex / Baron Vexen", 5, ["Fears the bell, and Kim.", "Second\n\nnote", "WRITTEN IN PLAY", "Fears nothing."]))
        now = self.disk("pages", "pg-1")
        self.assertEqual((now["state"], now["parts"][2]["text"]), ("done", "Mine, in the app\n\nThe other wording:\n\nMine, in the file"))
        # Again: nothing is doubled, and what stays is still said.
        self.shut(screen)
        screen = self.look(folder, readers=True)
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        self.assertIn("stays as it is here: how it stands.", self.row(screen, "The Flood"))

    def test_taken_out_in_the_file(self):
        folder = self.out()
        self.edit(folder, VEX, ("###### Note. Only the DM reads this ^part-3\n\nSecond\n\nnote\n", ""))
        text = (folder / QUEST).read_text(encoding="utf-8")
        (folder / QUEST).write_text(re.sub(r"###### Kim Ironhand reads this \^part-2\n\nFor Kim\n\n", "", text), encoding="utf-8")
        screen = self.look(folder)
        self.assertIn("Removes from the text what was taken out in the file.", self.row(screen, "The Flood"))
        self.take(screen, 2)
        self.assertEqual(self.disk("npcs", "npc-baron-vex")["notes"], ["Fears the bell."])
        self.assertEqual([p["text"] for p in self.disk("pages", "pg-1")["parts"]][1:], ["Mine"])

    def test_a_copy_without_marks_replaces_nothing(self):
        folder = self.out()
        for path in folder.rglob("*.md"):
            path.write_text(re.sub(r"(?m)^was: .*\n", "", path.read_bytes().decode("utf-8")), encoding="utf-8", newline="")
        before = self.went_on()
        vex = self.disk("npcs", "npc-baron-vex")
        self.keep("npcs", {**vex, "want": "The crown"})
        self.edit(folder, VEX, ('want: ""', 'want: "The bell"'))
        screen = self.look(folder)
        said = self.row(screen, "Baron Vex")
        self.assertIn("Reads differently here: what they want. Both wordings stay.", said)
        self.assertIn("Different here, and stays as it is here: how they feel.", said)
        self.assertIn("stays as it is here: the standing.", self.row(screen, "The Veiled Hand"))
        self.take(screen, 1)
        got = self.everything()
        self.assertEqual(got["npcs/npc-baron-vex"].pop("want"), "The crown\n\nThe other wording:\n\nThe bell")
        before["npcs/npc-baron-vex"].pop("want")
        self.assertEqual((got["npcs/npc-baron-vex"].pop("shown"), before["npcs/npc-baron-vex"].pop("shown")), (False, True))
        self.assertEqual(got, before)

    def test_a_note_of_somebodys_that_was_edited_here(self):
        path = self.folder({"Tide.md": "The tide is high."}) / "Tide.md"
        screen = self.look([path])
        self.go(screen)
        rid = next(k for k in self.everything() if k.startswith("pages/")).split("/")[1]
        rec = self.disk("pages", rid)
        rec["parts"][0].update(text="The tide is low.", who="party")
        self.keep("pages", rec)
        self.shows(self.look([path]), "Nothing to bring in", ".notes-acts")
        path.write_text("The tide is black.", encoding="utf-8")
        screen = self.look([path])
        self.assertIn("Changed here too: the text. Both wordings stay.", self.row(screen, "Tide"))
        self.take(screen, 1)
        part = self.disk("pages", rid)["parts"][0]
        self.assertEqual((part["text"], part["who"]), ("The tide is low.\n\nThe other wording:\n\nThe tide is black.", "dm"))
        self.shows(self.look([path]), "Nothing to bring in", ".notes-acts")


class NothingOpens(Back):
    def test_words_from_a_file_are_hidden_and_the_rest_stays_shown(self):
        folder = self.out()
        self.edit(folder, QUEST, ("Sent by [[", "FROMFILE sent by [["), ('"who":"dm"', '"who":"party"'), ('shown: true', 'shown: true\ngiven: {"id":"gv-x","at":"2026","who":"party"}'))
        self.edit(folder, MARSH, ('name: "Salt March"', 'name: "FROMFILE"'), ("Ruled by", "Once ruled by"))
        self.edit(folder, HAND, ('name: "The Veiled Hand"', 'name: "FROMFILE"'))
        screen = self.look(folder)
        self.assertIn("Players can see it now. What changes is hidden from them.", self.row(screen, "The Flood"))
        self.assertIn("comes only with who can read what", self.row(screen, "FROMFILERegions"))
        self.take(screen, 3)
        self.assertEqual(screen.locator(".notes-sum").inner_text(), "3 notes came in. The words from the files are hidden from players.")
        got = self.disk("pages", "pg-1")
        self.assertEqual(([p["who"] for p in got["parts"]], got["shown"], got["pictureWho"], got["steps"][0]["shown"]), (["dm", ["kim"], "dm"], True, "party", True))
        self.assertNotIn("given", got)
        camp = self.disk("campaigns", "c")
        self.assertEqual((camp["regions"][0]["name"], camp["regions"][0]["note"][:4], camp["factions"][0]["public"]), ("Salt March", "Once", False))
        self.host()
        kim = self.seat("Kim", "kim")
        for path in ("pages", "npcs", "campaigns", "campaigns/c"):
            self.assertNotIn(b"FROMFILE", self.get(f"/api/{path}", token=kim).raw)

    def test_what_was_hidden_here_since_stays_hidden(self):
        folder = self.out()
        self.edit(folder, QUEST, ("Mine", "Mine too"))
        quest = self.disk("pages", "pg-1")
        quest.update(shown=False, pictureWho="dm", told=[])
        quest["parts"][0]["who"] = "dm"
        self.keep("pages", quest)
        self.take(self.look(folder, readers=True), 1)
        got = self.disk("pages", "pg-1")
        self.assertEqual((got["shown"], got["pictureWho"], got["told"], [p["who"] for p in got["parts"]]), (False, "dm", [], ["dm", ["kim"], "dm"]))


del Back

if __name__ == "__main__":
    unittest.main()
