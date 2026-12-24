"""Markdown notes in and out (3.5 plan, C7): the round trip, an Obsidian
folder, what a hostile file can do, and that whatever comes in is hidden."""
from __future__ import annotations

import base64
import json
import os
import random
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import tests.test_words as words
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + bytes(range(256))).decode()
VEX = "[Baron Vex](people/npc-baron-vex)"
CAMP = {**CAMPAIGN, "currentRegionId": "r1",
        "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1.2, "note": f"Ruled by {VEX}", "sky": [{"day": 3, "text": "Fog"}]}],
        "factions": [{"id": "fac-1", "name": "The Veiled Hand", "standing": -2, "agenda": f"Crown {VEX}", "public": True, "colour": "#105810"}]}
NASTY = ("", "\n", "\n\nx\n\n", "one\n\ntwo\n", "---\nid: x\n---", "###### Only the DM reads this ^part-1", "\\###### x ^part-2\n###### y ^part-9",
         "[[Baron Vex]] and \\[[x]] \\\\[[y|z]]", f"[[{VEX}]] \\{VEX} [{VEX} {VEX}{VEX}", "[gone](people/npc-gone) [Kim](heroes/kim)", "a\r\nb", "tab\there  ",
         "<script>alert(1)</script> ![[pic.png]] ```\n[[Baron Vex]]\n```", "\u2028 \U0001f409 e\u0301", "%% note %%", "[Old | name](people/npc-baron-vex)", "[](pages/pg-2)")


def page(rid, name, *parts, **more):
    return {"id": rid, "campaignId": "c", "kind": "lore", "name": name, "shown": False, "createdAt": "2026-01-01T00:00:00+00:00",
            "parts": [{"id": f"pt-{rid}-{i}", "text": t, "who": who} for i, (t, who) in enumerate(parts)], **more}


class Notes(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", CAMP)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def world(self):
        self.keep("npcs", {"id": "npc-baron-vex", "campaignId": "c", "name": "Baron Vex", "where": f"With {VEX}", "want": "", "disposition": -3,
                           "notes": ["Fears the bell.", "Second\n\nnote"], "shown": True, "portrait": PNG, "voice": {"pitch": 0.8}})
        self.keep("npcs", {"id": "npc-z", "campaignId": "c", "name": "Baron Vex", "notes": [], "shown": False})
        self.keep("npcs", {"id": "npc-3", "name": "aux", "campaignId": "c", "notes": ["x", 3]})
        self.keep("pages", page("pg-1", "The Flood: part 1/2?", (f"Sent by {VEX} and [Vex](people/npc-z).", "party"), ("For Kim", ["kim"]), ("Mine", "dm"), shown=True,
                                kind="quest", state="open", steps=[{"id": "s", "text": f"Ask {VEX}", "done": True, "shown": True}], told=["state"], giverId="npc-baron-vex",
                                tags=["mine"], picture=PNG, pictureWho="party", **{"odd key: \n": {"deep": [1, None, "z"]}}))
        self.keep("pages", page("pg-2", "the flood  part 1 2", *((t, "dm") for t in NASTY)))
        self.keep("pages", page("pg-3", "", kind="place", regionId="r1"))
        self.keep("pages", page("pg-4", "..", ("x", "dm"), parts2=1, order=2.5))

    def desk(self, mode="dm-book", token=None):
        got = self.open(mode, role="dm", token=token)
        got.set_viewport_size({"width": 1280, "height": 900})
        return got

    def everything(self):
        """All that is on disk, but for when it was saved."""
        out = {}
        for kind in ("npcs", "pages", "campaigns"):
            for path in sorted((self.sandbox.data / kind).glob("*.json")):
                rec = json.loads(path.read_text(encoding="utf-8"))
                rec.pop("updatedAt", None)
                out[f"{kind}/{path.stem}"] = rec
        return out

    def take_out(self, screen, name="out.zip"):
        self.press(screen, "Take a copy out")
        with screen.expect_download() as got:
            self.press(screen, "Save the copy", ".action-sheet")
        path = self.tmp / name
        got.value.save_as(path)
        return path

    def bring(self, screen, what, folder=False):
        if not screen.locator(".notes-io").count():
            self.press(screen, "Bring in notes")
            screen.wait_for_selector(".notes-io")
        with screen.expect_file_chooser() as chooser:
            self.press(screen, "Choose a folder" if folder else "Choose files or a zip", ".notes-io")
        chooser.value.set_files(what)
        self.until(screen, "() => document.querySelector('.notes-acts, .notes-wrong')")

    def go(self, screen, label="Bring in "):
        screen.locator(".notes-acts button", has_text=label).first.click()
        self.until(screen, "() => /came in/.test(document.querySelector('.notes-sum')?.innerText || '')")

    def shut(self, screen):
        screen.locator(".action-sheet > .sheet-act").last.click()

    def folder(self, files):
        root = self.tmp / "Vault"
        for path, text in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return root

    def zipped(self, files, name="in.zip", how=zipfile.ZIP_DEFLATED):
        with zipfile.ZipFile(self.tmp / name, "w", how) as z:
            for path, text in files:
                z.writestr(path, text)
        return self.tmp / name

    def shot(self, screen, name):
        shots = os.environ.get("NOTE_SHOTS")
        for size, wide in (("desk", 1280), ("phone", 390)) if shots else ():
            screen.set_viewport_size({"width": wide, "height": 844})
            for scheme in ("light", "dark"):
                screen.evaluate("(s) => { document.documentElement.dataset.theme = s; }", scheme)
                screen.wait_for_timeout(250)
                screen.screenshot(path=f"{shots}/{name}-{size}-{scheme}.png")
            self.assertLessEqual(screen.evaluate("() => document.documentElement.scrollWidth"), wide)
        screen.set_viewport_size({"width": 1280, "height": 900})


class OutAndIn(Notes):
    def test_out_and_back_in_is_the_same_world(self):
        self.world()
        before = self.everything()
        screen = self.desk()
        path = self.take_out(screen)
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            quest = z.read("Quests/The Flood part 1 2.md").decode("utf-8")
            about = z.read("About this copy.md").decode("utf-8")
        self.assertEqual(sorted(names), sorted([
            "About this copy.md", "People/Baron Vex.md", "People/Baron Vex (2).md", "People/_aux.md", "Quests/The Flood part 1 2.md",
            "Lore/the flood part 1 2 (2).md", "Places/No name.md", "Lore/No name (2).md", "Regions/Salt March.md", "Factions/The Veiled Hand.md",
            "Pictures/Baron Vex portrait.png", "Pictures/The Flood part 1 2 picture.png"]))
        self.assertIn("###### The whole party reads this ^part-1\n\nSent by [[Baron Vex]] and [[Baron Vex (2)|Vex]].\n", quest)
        self.assertIn("###### Kim Ironhand reads this ^part-2\n", quest)
        self.assertIn("DM's copy", about)

        # Here already: nothing to do, whichever way it is asked.
        self.bring(screen, path)
        self.shows(screen, "9 are here already", ".notes-io")
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        screen.locator(".notes-tick").click()
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        self.shut(screen)

        # Gone, and brought back with who can read what. The campaign's order
        # of regions and factions is one list each, so it is the same too.
        for key in before:
            if not key.startswith("campaigns/"):
                (self.sandbox.data / f"{key}.json").unlink()
        self.keep("campaigns", {**CAMP, "regions": [], "factions": []})
        screen = self.desk()
        self.bring(screen, path)
        screen.locator(".notes-tick").click()
        self.shows(screen, "Bring in 9 notes", ".notes-acts")
        self.go(screen)
        self.assertEqual(self.everything(), before)
        self.shut(screen)
        self.bring(screen, path)
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        self.assertEqual(screen.crashed, [])

    def test_it_is_all_hidden_unless_the_dm_asks(self):
        self.world()
        screen = self.desk()
        path = self.take_out(screen)
        for key in self.everything():
            if not key.startswith("campaigns/"):
                (self.sandbox.data / f"{key}.json").unlink()
        self.keep("campaigns", {**CAMP, "regions": [], "factions": []})
        screen = self.desk()
        self.bring(screen, path)
        self.go(screen)
        self.assertEqual(self.disk("campaigns", "c")["regions"], [], "players see the name of a region")
        self.assertEqual([f["public"] for f in self.disk("campaigns", "c")["factions"]], [False])
        got = self.disk("pages", "pg-1")
        self.assertEqual((got["shown"], [p["who"] for p in got["parts"]], got["pictureWho"], got["told"], got["steps"][0]["shown"]),
                         (False, ["dm"] * 3, "dm", [], False))
        self.host()
        kim = self.seat("Kim", "kim")
        for kind in ("npcs", "pages"):
            self.assertEqual(self.get(f"/api/{kind}", token=kim).body, [])
        self.assertEqual(self.get("/api/campaigns/c", token=kim).body["factions"], [])

    def test_written_on_in_obsidian(self):
        self.world()
        screen = self.desk()
        path = self.take_out(screen)
        with zipfile.ZipFile(path) as z:
            quest, vex = (z.read(f).decode() for f in ("Quests/The Flood part 1 2.md", "People/Baron Vex.md"))
        # Obsidian writes the lines at the top its own way, and a DM writes above the first heading.
        head, body = quest.split("\n---\n", 1)
        sections = 'sections:\n  - id: pt-pg-1-0\n    who: party\n  - id: pt-pg-1-1\n    who:\n      - kim\n  - id: pt-pg-1-2\n    who: dm'
        head = "\n".join(sections if line.startswith("sections:") else line for line in head.split("\n"))
        quest = f"{head}\n---\nNew on top.\n\n{body.replace('For Kim', 'For Kim, from [[Salt March]] and [[Nobody]]')}"
        with zipfile.ZipFile(path) as z:
            edited = self.zipped([(n, quest if "Flood part" in n and n.startswith("Quests") else vex.replace("\n", "\r\n") if n.endswith("Vex.md") else z.read(n)) for n in z.namelist()])
        self.bring(screen, edited)
        self.shows(screen, "1 name leads nowhere", ".notes-io")
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        screen.locator(".notes-tick").nth(1).click()
        screen.locator(".notes-tick").nth(0).click()
        self.shows(screen, "Bring in 1 note", ".notes-acts")
        self.shot(screen, "changed")
        was = self.disk("pages", "pg-1")
        self.go(screen, "Bring in 1 note")
        now = self.disk("pages", "pg-1")
        self.assertEqual([(p["text"], p["who"]) for p in now["parts"]], [
            ("New on top.", "dm"), (was["parts"][0]["text"], "party"), ("For Kim, from [Salt March](places/r1) and [[Nobody]]", ["kim"]), ("Mine", "dm")])
        self.assertEqual({k: v for k, v in now.items() if k not in ("parts", "updatedAt")}, {k: v for k, v in was.items() if k not in ("parts", "updatedAt")})

    def test_into_another_campaign_of_this_computer(self):
        self.world()
        path = self.take_out(self.desk())
        before = self.everything()
        self.keep("campaigns", {**CAMP, "active": False})
        self.keep("campaigns", {**CAMP, "id": "c2", "name": "Two", "active": True, "regions": [], "factions": []})
        for turn in (1, 2):
            screen = self.desk()
            self.bring(screen, path)
            screen.locator(".notes-tick").first.click()
            if turn == 1:
                self.go(screen)
            else:
                self.shows(screen, "Nothing to bring in", ".notes-acts")
        after = self.everything()
        for key in before:
            if not key.startswith("campaigns"):
                self.assertEqual(after[key], before[key])
        new = [r for k, r in after.items() if k not in before and r.get("campaignId") == "c2"]
        self.assertEqual(len(new), 7)
        quest = next(r for r in new if r.get("kind") == "quest")
        vex = next(r for r in new if r.get("portrait"))
        self.assertEqual(quest["parts"][0]["text"].split("]")[1].split(" ")[0], f"(people/{vex['id']})")
        self.assertEqual((quest["giverId"], quest["steps"][0]["text"]), (vex["id"], f"Ask [Baron Vex](people/{vex['id']})"))

    def test_two_thousand_pages_twice(self):
        rnd = random.Random(3)
        some = ["ka", "ren", "vol", "tis", "mar", "gor", "Vex", "bell"]
        for i in range(2000):
            others = [f"[x{j}](pages/pg-n{j})" for j in rnd.sample(range(2000), 3)]
            self.keep("pages", page(f"pg-n{i}", " ".join(rnd.choices(some, k=2)), *(
                (" ".join(rnd.choices(some, k=60) + others), rnd.choice(("dm", "party", ["kim"]))) for _ in range(2)), shown=i % 3 == 0))
        before = self.everything()
        screen = self.desk()
        at = [time.monotonic()]
        path = self.take_out(screen)
        at.append(time.monotonic())
        self.bring(screen, path)
        at.append(time.monotonic())
        self.shows(screen, "2,002 are here already", ".notes-io")
        self.shut(screen)
        for i in range(2000):
            (self.sandbox.data / f"pages/pg-n{i}.json").unlink()
        screen = self.desk()
        screen.set_default_timeout(90000)
        self.bring(screen, path)
        screen.locator(".notes-tick").first.click()
        screen.locator(".notes-acts button").first.click()
        at.append(time.monotonic())
        screen.wait_for_function("() => /2,000 notes came in/.test(document.querySelector('.notes-sum')?.innerText || '')", timeout=90000)
        if os.environ.get("NOTE_SHOTS"):
            print("out", at[1] - at[0], "preview", at[2] - at[1], "saving", time.monotonic() - at[3])
        self.assertEqual(self.everything(), before)
        self.shut(screen)
        self.bring(screen, path)
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        self.assertEqual(screen.crashed, [])

    def test_a_picture_the_server_hands_over_by_address(self):
        self.keep("maps", {"id": "m1", "name": "Coast", "image": PNG, "pins": []})
        light = self.get("/api/maps/m1").body["picture"]
        self.keep("pages", page("pg-1", "Letter", ("x", "dm"), kind="handout", picture=light))
        screen = self.desk()
        path = self.take_out(screen)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.read("Pictures/Letter picture.png"), base64.b64decode(PNG.split(",")[1]))
        self.bring(screen, path)
        self.shows(screen, "Nothing to bring in", ".notes-acts")

    def test_only_me_and_the_story_stay_out(self):
        self.world()
        ev = {"id": "e1", "ts": "2026-05-01T10:00:00Z", "type": "journal", "cat": "journal", "v": 2, "characterId": "kim", "campaignId": "c",
              "summary": "MINEONLY", "payload": {"text": "MINEONLY"}, "for": "me"}
        (self.sandbox.data / "events.jsonl").write_text(json.dumps(ev) + "\n", encoding="utf-8")
        with zipfile.ZipFile(self.take_out(self.desk())) as z:
            for name in z.namelist():
                self.assertNotIn(b"MINEONLY", z.read(name))

    def test_from_settings(self):
        screen = self.desk("settings")
        self.shows(screen, "Bring in notes", "main")
        self.press(screen, "Take the world out as notes")
        with screen.expect_download() as got:
            self.press(screen, "Save the copy", ".action-sheet")
        self.assertRegex(got.value.suggested_filename, r"^The Drowned Bell \d{4}-\d\d-\d\d\.zip$")
        solo = self.open("settings")
        self.assertEqual(solo.locator("button", has_text="Bring in notes").count(), 0, "the player's side")
        self.host()
        phone = self.open("settings", token=self.seat("Kim", "kim"))
        self.assertEqual(phone.locator("button", has_text="Bring in notes").count(), 0)


VAULT = {
    "NPCs/Vex.md": "---\naliases: [The Baron, 'Lord V']\ntags:\n  - npc/villain\nage: 60\n---\nRules [[Salt Keep|the keep]].\r\n",
    "NPCs/Ilse.md": "Knows [[Vex]] and [[the baron]] and [[Vex#History]].",
    "NPCs/old/Vex.md": "Another Vex.",
    "Factions/Hand.md": "Led by [[NPCs/Vex|Baron]].",
    "Places/Salt Keep.md": "![[map.png|300]] ![a map](img/map%20two.png) See [Ilse](../NPCs/Ilse.md) and [web](https://example.com/a.md).",
    "Sessions/Session 1.md": "---\ntype: quest\nshown: true\nwho: party\n---\n[[Nobody]] [[Nobody|him]] `[[Vex]]`\n```\n[[Vex]]\n```\n#npc",
    "\u041b\u0435\u0441/\u0412\u0435\u0434\u044c\u043c\u0430.md": "\u041f\u043e\u0434\u0440\u0443\u0433\u0430 [[Vex]]",
    "\u9b54\u738b.md": "", "bad.md": "---\n: : [\n---\nText stays", "torn.md": b"caf\xe9 [[Vex]]",
    "map.png": b"\x89PNG", "img/map two.png": b"\x89PNG", "board.canvas": "{}", ".obsidian/app.json": "{}", ".trash/gone.md": "x",
}


class SomebodysNotes(Notes):
    def seen(self):
        return {r["name"]: r for k, r in self.everything().items() if not k.startswith("campaigns")}

    def test_an_obsidian_folder(self):
        root = self.folder(VAULT)
        self.host()
        screen = self.desk(token=self.dm)
        self.bring(screen, root, folder=True)
        self.shows(screen, "hidden from players", ".notes-sum")
        for text in ("4 pictures are left out", "1 other file, not Markdown, is left out", "1 name leads nowhere", "Nobody, in Sessions/Session 1.md", "2 notes to look at",
                     "There is another person of this name in the files"):
            self.assertIn(text, screen.evaluate("() => document.querySelector('.notes-io').textContent"))
        self.shot(screen, "preview")
        # The DM knows better about one of them, and leaves one out.
        screen.locator("select[aria-label='What bad becomes']").select_option("skip")
        screen.locator("select[aria-label='What \u9b54\u738b becomes']").select_option("people")
        self.go(screen)
        self.shot(screen, "done")
        got = self.seen()
        self.assertEqual(set(got), {"Vex", "Ilse", "Salt Keep", "Session 1", "\u0412\u0435\u0434\u044c\u043c\u0430", "\u9b54\u738b", "torn"})
        people = [r for r in self.everything().values() if r.get("name") == "Vex"]
        self.assertEqual(sorted("notes" in r for r in people), [False, True])
        person = next(r for r in people if "notes" in r)
        vex = f"[Vex](people/{person['id']})"
        keep = f"[Salt Keep](pages/{got['Salt Keep']['id']})"
        ilse = f"[Ilse](people/{got['Ilse']['id']})"
        self.assertEqual(person["notes"], [f"Rules the keep ({keep}).\n\ntags: npc/villain\nage: 60"])
        self.assertEqual(got["Ilse"]["notes"], [f"Knows {vex} and {vex} and {vex} (History)."])
        self.assertEqual(got["Salt Keep"]["kind"], "place")
        self.assertEqual(got["Salt Keep"]["parts"][0]["text"], f"(picture: map.png) (picture: a map) See {ilse} and [web](https://example.com/a.md).")
        one = got["Session 1"]
        self.assertEqual((one["kind"], one["shown"], one["parts"][0]["who"]), ("quest", False, "dm"))
        self.assertEqual(one["parts"][0]["text"], "[[Nobody]] [[Nobody|him]] `[[Vex]]`\n```\n[[Vex]]\n```\n#npc\n\nshown: true\nwho: party")
        self.assertEqual(got["torn"]["parts"][0]["text"], f"caf\ufffd {vex}")
        hand = self.disk("campaigns", "c")["factions"][-1]
        self.assertEqual((hand["name"], hand["public"], hand["agenda"]), ("Hand", False, f"Led by Baron ({vex})."))
        # A player at the table is sent none of it, and no id of it.
        kim = self.seat("Kim", "kim")
        for path in ("npcs", "pages", "pages?light=1", "campaigns", "changes?since=0"):
            raw = self.get(f"/api/{path}", token=kim).raw
            for leak in ("Vex", "Ilse", "Salt Keep", "Session 1", self.disk("campaigns", "c")["factions"][-1]["id"], person["id"], got["Session 1"]["id"]):
                self.assertNotIn(leak.encode(), raw)
        # Again, as a zip of the same folder: nothing doubled, one that changed is offered.
        before = self.everything()
        self.shut(screen)
        files = {**VAULT, "NPCs/Ilse.md": "Is dead."}
        self.bring(screen, self.zipped([(f"Vault/{k}", v) for k, v in files.items() if k != "bad.md"]))
        self.shows(screen, "Nothing to bring in", ".notes-acts")
        self.assertEqual(self.everything(), before)
        screen.locator(".notes-tick").click()
        self.go(screen, "Bring in 1 note")
        self.assertEqual(self.disk("npcs", got["Ilse"]["id"])["notes"], [*got["Ilse"]["notes"], "Is dead."])
        self.assertEqual(screen.crashed, [])

    def test_some_files_and_what_is_here_already(self):
        self.world()
        root = self.folder({"a.md": "To [[The Veiled Hand]] and [[Baron Vex]] and [[A]]", "b.txt": "x"})
        screen = self.desk()
        self.bring(screen, [root / "a.md", root / "b.txt"])
        self.go(screen)
        a = self.seen()["a"]
        # Two people are called Baron Vex, so nobody can say which.
        self.assertEqual(a["parts"][0]["text"], f"To [The Veiled Hand](factions/fac-1) and [[Baron Vex]] and [a](pages/{a['id']})")

    def test_the_server_goes_away_half_way(self):
        screen = self.desk()
        files = [(f"n{i:03}.md", f"Text {i} [[n{(i + 1) % 60:03}]]") for i in range(60)]
        self.bring(screen, self.zipped(files))
        left = [20]

        def some(route):
            if route.request.method != "PUT":
                return route.fallback()
            left[0] -= 1
            return route.fallback() if left[0] >= 0 else route.abort()
        screen.route("**/api/**", some)
        screen.locator(".notes-acts button").first.click()
        self.shows(screen, "The rest is not saved", ".notes-io")
        self.shows(screen, "20 of 60 notes came in", ".notes-sum")
        self.assertGreaterEqual(left[0], -6, "a server that is gone is not asked for each of the rest")
        self.assertEqual(len(self.seen()), 20)
        self.shows(screen, "20 notes saved", ".notes-io")
        self.shot(screen, "stopped")
        screen.unroute("**/api/**")
        self.press(screen, "Try again", ".notes-io")
        self.shows(screen, "40 notes came in", ".notes-sum")
        got = self.seen()
        self.assertEqual(len(got), 60)
        for i in range(60):
            to = got[f"n{(i + 1) % 60:03}"]
            self.assertEqual(got[f"n{i:03}"]["parts"][0]["text"], f"Text {i} [{to['name']}](pages/{to['id']})")


class Hostile(Notes):
    def test_a_zip_that_means_harm(self):
        own = '---\ntoonanvil: 1\nentry: "page"\nid: "pg-evil"\nname: "Evil"\nshown: true\npicture: "https://example.com/spy.png"\n' \
              '__proto__: {"polluted": 1}\nconstructor: {"prototype": {"polluted": 1}}\nsections: [{"id":"pt-1","who":"party"}]\n---\n###### x ^part-1\n\nhello\n'
        path = self.zipped([
            ("../../../../etc/evil.md", "up"), ("C:\\Windows\\win.md", "drive"), ("/root.md", "root"),
            ("proto.md", "---\n__proto__:\n  polluted: 1\nconstructor: {prototype: {polluted: 1}}\na: {__proto__: {polluted: 1}}\n---\nx"),
            ("own.md", own), ("script.md", "<script>window.hit = 1</script><img src=x onerror='window.hit = 1'> [x](javascript:alert(1))"),
            ("bomb.md", b"\0" * 80_000_000), ("deep.md", "---\na: " + "[" * 200000 + "\n---\nx"), ("slash.md", "\\" * 300000),
            ("ids.md", '---\ntoonanvil: 1\nentry: "page"\nid: "../../x"\nsections: []\n---\nx'),
            ("lists.md", "---\n" + "- " * 5000 + "a\n---\nx"), ("space.md", "---\nb" + " " * 300000 + "c\n---\nx")])
        # And one that lies about its size.
        raw = bytearray(path.read_bytes())
        at = raw.rindex(b"bomb.md") - 46
        self.assertEqual(raw[at:at + 4], b"PK\x01\x02")
        struct.pack_into("<I", raw, at + 24, 10)
        path.write_bytes(raw)
        screen = self.desk()
        screen.evaluate("""() => { window.came = 0; const own = ReadableStreamDefaultReader.prototype.read;
          ReadableStreamDefaultReader.prototype.read = async function read() { const got = await own.call(this); window.came += got.value?.length || 0; return got; }; }""")
        self.bring(screen, path)
        self.shows(screen, "1 file left out", ".notes-io")
        self.assertLess(screen.evaluate("() => window.came"), 8_000_000, "it stops at the limit, not after all 80 MB")
        self.assertIn("bomb.md: it is larger than 4 MB", screen.evaluate("() => document.querySelector('.notes-io').textContent"))
        self.go(screen)
        self.shut(screen)
        got = {r["name"]: r for k, r in self.everything().items() if k.startswith("pages")}
        self.assertEqual(set(got), {"evil", "win", "root", "proto", "Evil", "script", "deep", "slash", "ids", "lists", "space"})
        self.assertNotIn("picture", got["Evil"])
        self.assertEqual((got["Evil"]["shown"], got["Evil"]["parts"][0]["who"]), (False, "dm"))
        self.assertNotIn("polluted", json.dumps(got))
        self.assertTrue(all(p.stem.startswith("pg-") for p in (self.sandbox.data / "pages").glob("*")))
        screen.locator(".book-row", has_text="script").first.click()
        self.shows(screen, "script", ".book-pane h3")
        self.assertEqual(screen.evaluate("() => [window.hit, ({}).polluted]"), [None, None])
        self.assertEqual(screen.crashed, [])

    def test_too_much_and_not_a_zip(self):
        big = self.tmp / "big.md"
        with big.open("wb") as fh:
            fh.truncate(200 * 1024 * 1024)
        screen = self.desk()
        self.bring(screen, [big])
        self.assertIn("big.md: it is larger than 4 MB", screen.evaluate("() => document.querySelector('.notes-io').textContent"))
        self.press(screen, "Choose something else", ".notes-io")
        for name, data, says in (("no.zip", b"not a zip at all", "no.zip cannot be read. It is damaged"), ("cut.zip", None, "cut.zip cannot be read. It is damaged"),
                                 ("wide.zip", 10001, "That is 10,001 notes, and 10,000 is the most at a time"), ("none.zip", 0, "There are no Markdown notes")):
            path = self.tmp / name
            if isinstance(data, int):
                self.zipped([(f"d/{i}.md", "x") for i in range(data)] or [("a.txt", "x")], name, zipfile.ZIP_STORED)
            elif data is None:
                whole = self.zipped([(f"{i}.md", "text" * 50) for i in range(30)]).read_bytes()
                path.write_bytes(whole[:-600])
            else:
                path.write_bytes(data)
            self.bring(screen, path)
            self.shows(screen, says, ".notes-wrong")
        # Ten thousand files of every kind are looked at, and the notes found.
        self.bring(screen, self.zipped([(f"x/{i}.{'md' if i % 100 == 0 else 'bin'}", "x") for i in range(10000)], "many.zip", zipfile.ZIP_STORED))
        self.shows(screen, "100 lore pages will come in", ".notes-sum")
        self.assertEqual(screen.crashed, [])

    def test_damaged_and_locked_files_inside(self):
        path = self.zipped([("good.md", "fine"), ("torn.md", "words " * 100), ("locked.md", "x")])
        raw = bytearray(path.read_bytes())
        raw[raw.index(b"torn.md") + 7 + 4] ^= 0xFF
        at = raw.rindex(b"locked.md") - 46
        raw[at + 8] |= 1
        path.write_bytes(raw)
        screen = self.desk()
        self.bring(screen, path)
        text = screen.evaluate("() => document.querySelector('.notes-io').textContent")
        self.assertIn("torn.md: it is damaged", text)
        self.assertIn("locked.md: it is locked with a password", text)
        self.shows(screen, "1 lore page will come in", ".notes-sum")

    def test_front_matter(self):
        cases = [("a: 1\nb: 'it''s'\nc: \"q\\n\"\nd: 007\ne: [x, 'y, z', {k: v}]\nf:\n- 1\n- two # no\ng:\n  h:\n    - i: 1\n      j: 2\n    - k\nl: |\n  one\n   two\n\n  three\nm: >-\n  a\n  b\n\n  c\nn: 2024-01-02\no: http://x.y/z\np:\nq: ~\n\"r s\": true\n# x\nt: long\n  goes on",
                  {"a": 1, "b": "it's", "c": "q\n", "d": "007", "e": ["x", "y, z", {"k": "v"}], "f": [1, "two"], "g": {"h": [{"i": 1, "j": 2}, "k"]},
                   "l": "one\n two\n\nthree\n", "m": "a b\nc", "n": "2024-01-02", "o": "http://x.y/z", "p": None, "q": None, "r s": True, "t": "long goes on"}),
                 ("", {}), ("just words", None), ("a: [1", None), ("a: 1\n b: 2\nc", None), ("- a\n- b", None), ("a: \"x", None), ("\ta: 1", None)]
        screen = self.desk()
        got = screen.evaluate("async (all) => { const { yaml } = await import('/core/markdown.js'); return all.map((t) => yaml(t) ?? null); }", [c[0] for c in cases])
        for (text, want), have in zip(cases, got):
            self.assertEqual(have, want, text)

    def test_file_names(self):
        names = ["CON", "con.md", "a/b\\c:d*?\"<>|", "end. . ", ".hidden", "x#y^z[1]", "", "  ", "\u202egnp", "e\u0301", "\ud83d", "long " * 80, "LPT9.x", "nul x", "\u00e4 \u9b54\u738b", "a\nb"]
        screen = self.desk()
        got = screen.evaluate("async (all) => { const { fileName } = await import('/core/markdown.js'); return all.map(fileName); }", [n for n in names if n != "\ud83d"])
        for name in got:
            self.assertRegex(name, r'^[^\\/:*?"<>|#^\[\]\x00-\x1f]{1,61}$')
            self.assertEqual(name, name.strip(" .") or name)
            self.assertNotRegex(name.lower(), r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)")
        self.assertEqual(got[:3] + [got[4], got[6], got[9]], ["_CON", "_con.md", "a b c d", "hidden", "No name", "\u00e9"])


del Notes, Screens

if __name__ == "__main__":
    unittest.main()
