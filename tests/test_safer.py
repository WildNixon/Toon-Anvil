"""Faster and safer, groups A to C (docs/ACTION-PLAN-FASTER-SAFER.md): wrong results, seats, and copies."""
from __future__ import annotations

import io
import json
import shutil
import time
import unittest
import zipfile

import tests.test_words as words
from tests._harness import ROOT, LiveServer, serve
from tests.test_campaign_end import Two
from tests.test_link import hero
from tests.test_v37_fight import FALLS, Table

recordings = serve.recordings
setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class ShopsOfTheOthers(Two):
    def test_a_campaign_that_is_deleted_leaves_the_sales_of_the_others_as_they_were(self):
        """The Story was read anew, and what was sold was counted on top of what it was."""
        self.post("/api/events", [{"id": "s1", "ts": "2026-01-09T20:00:00Z", "type": "purchase", "cat": "play", "v": 2, "campaignId": "d",
                                   "payload": {"shopId": "b-shop", "stockKey": "rope", "day": 1, "priceCp": 100, "qty": 1}}])
        self.assertEqual(serve.shop_sold("b-shop"), {"rope": [1]})
        spent = serve.shop_spent("b-shop")
        self.ready()
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
        self.assertEqual((serve.shop_sold("b-shop"), serve.shop_spent("b-shop")), ({"rope": [1]}, spent))


class TheLibraryOfWhoRunsTheTests(LiveServer):
    def test_it_is_not_written_to(self):
        real = ROOT / "library" / "_vectors.json"
        was = real.read_bytes()
        res = self.request("POST", "/api/vectors", {"axes": ["a"], "vectors": [{"id": "x"}]})
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(real.read_bytes(), was)
        self.assertEqual(json.loads((serve.LIBRARY / "_vectors.json").read_text(encoding="utf-8"))["axes"], ["a"])
        self.assertIn(self.sandbox.dir, serve.SHELF.parents)


class StruckWhileDown(Table):
    """SRD 5.2.1: any damage at 0 is a failed death save, and a critical hit is two."""

    def down(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "hp": {"current": 0, "max": 28, "temp": 0}, "deathSaves": {"successes": 1, "failures": 0}, **more})

    def fails(self):
        return self.disk("characters", "kim")["deathSaves"]["failures"]

    def test_the_hand_of_the_player_has_a_tick_only_while_down(self):
        self.down()
        page = self.open("sheet", token=self.kim)
        page.set_viewport_size({"width": 360, "height": 740})
        page.click(".rb-hp")
        tick = page.locator(".rb-adjust .crit-tick")
        tick.wait_for()
        self.assertEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        tick.click()
        page.click(".rb-adjust button:text-is('Damage')")
        self.came(self.fails, 2)
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.open("sheet", token=self.kim)
        page.click(".rb-hp")
        page.wait_for_selector(".rb-adjust button:text-is('Damage')")
        self.assertEqual(page.locator(".crit-tick").count(), 0)

    def test_the_dm_ticks_it_and_it_belongs_to_that_hit_alone(self):
        self.down()
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        row = self.line(dm, "Kim Ironhand")
        for ticked, want in ((True, 2), (False, 3)):
            row.locator("input[aria-label='Amount for Kim Ironhand']").fill("3")
            if ticked:
                row.locator(".crit-tick input").check()
            row.locator("button:text-is('Hit')").click()
            self.came(self.fails, want)

    def test_a_hit_from_near_is_critical_when_the_dm_says_it_was_from_near(self):
        self.down()
        dm = self.desk()
        dm.evaluate(FALLS, 0.7)                             # a 15: a hit, and no natural 20
        self.fight(dm, ("Ogre", 1))
        for _ in range(2):
            self.press(dm, "Next turn")
        self.shows(dm, "Ogre's turn", ".fight-now")
        dm.click("button[aria-label='Who Ogre attacks']")
        dm.click(".action-sheet button:has-text('Kim Ironhand')")
        dm.click("button[aria-label^='Greatclub, ']")
        dm.click(".swings button:has-text('Roll the damage')")
        near = dm.locator("button:has-text('From within 5 feet?')")
        before = dm.locator(".swing").inner_text()
        near.click()
        after = dm.locator(".swing.is-crit").inner_text()
        harm = lambda t: int(t.split("Apply ")[1].split()[0])      # noqa: E731
        self.assertGreater(harm(after), harm(before))
        dm.click(".swings button:has-text('to Kim Ironhand')")
        self.came(self.fails, 2)
        self.shows(dm, "two failed death saves", ".swings")
        self.assertEqual(dm.crashed, [])


class SetupSendsToTheLevels(Table):
    def test_the_words_and_the_button_lead_to_the_levels(self):
        self.request("POST", "/api/table/forge", {"open": False}, token=self.dm)
        dm = self.open("dm-setup", role="dm", token=self.dm)
        dm.click("button:text-is('Grant levels')")
        dm.wait_for_selector("button:text-matches('^Grant level [0-9]'):visible")
        self.assertIn("dm-screen/main", dm.url)


class SeatsThatWereLost(Table):
    def seats(self, token=None):
        return self.get("/api/table", token=token or self.dm).body

    def far(self, method, path, body, token=None):
        """The same as from a phone: serve.py asks whether the caller is this computer."""
        was = serve.Handler._is_local
        serve.Handler._is_local = lambda handler: False
        try:
            return self.request(method, path, body, token=token)
        finally:
            serve.Handler._is_local = was

    def join(self, name):
        return self.post("/api/table/join", {"code": self.seats()["code"], "name": name}).body

    def test_the_dm_gets_the_seat_back_and_nobody_loses_theirs(self):
        was = {p["id"]: p["characterIds"] for p in self.seats()["profiles"]}
        page = self.open("settings", role="player")
        page.click(".welcome button:text-is('I am the DM: take my seat back')")
        page.wait_for_function("() => location.hash.includes('dm-screen')")
        new = page.evaluate("localStorage.getItem('toonanvil.token')")
        self.assertNotEqual(new, self.dm)
        self.assertEqual(self.seats(new)["me"]["role"], "dm")
        self.assertEqual(self.seats(self.dm)["me"]["role"], "dm", "the page that was open still goes on")
        self.assertEqual({p["id"]: p["characterIds"] for p in self.seats(new)["profiles"]}, was)
        self.assertEqual(page.crashed, [])

    def test_no_other_computer_gets_it(self):
        for token in (None, self.kim, self.dm):
            res = self.far("POST", "/api/table/reseat", {}, token)
            self.assertEqual(res.status, 403, res.raw)
            self.assertNotIn("token", res.body)
        phone = self.open("settings", token=self.kim)
        self.assertEqual(phone.locator("button:has-text('I am the DM')").count(), 1, "this one runs on the computer of the game")

    def test_a_player_seat_in_that_browser_is_given_up_for_it(self):
        res = self.request("POST", "/api/table/reseat", {}, token=self.kim)
        self.assertEqual(res.status, 200, res.raw)
        names = [p["name"] for p in self.seats(res.body["token"])["profiles"]]
        self.assertEqual(len(names), 2)
        self.assertEqual(self.get("/api/table", token=self.kim).body["me"], None)
        self.assertEqual(self.disk("characters", "kim")["name"], "Kim Ironhand")

    def test_a_player_with_a_new_phone_gets_the_hero_when_the_dm_says_yes(self):
        name = next(p["name"] for p in self.seats()["profiles"] if "kim" in p["characterIds"])
        dm = self.desk()
        new = self.join(name.lower())
        phone = self.open("lobby", token=new["token"])
        phone.set_viewport_size({"width": 360, "height": 740})
        phone.click("button:has-text('Ask for Kim Ironhand')")
        phone.wait_for_selector(".seat-asked")
        self.assertEqual(phone.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        # Nobody else reads who asks, and nobody else answers.
        self.assertNotIn("asks", self.seats(self.ann))
        ask = {"profileId": new["profile"]["id"], "characterId": "kim", "yes": True}
        for token in (self.ann, new["token"]):
            self.assertEqual(self.request("POST", "/api/table/answer", ask, token=token).status, 403)
        dm.wait_for_selector(".card-up[data-kind='seat']")
        dm.click(".card-up[data-kind='seat'] button:text-is('Yes')")
        self.came(lambda: [p["characterIds"] for p in self.seats()["profiles"] if p["id"] == new["profile"]["id"]], [["kim"]])
        self.came(lambda: [p["name"] for p in self.seats()["profiles"]].count(name), 0)
        self.assertEqual(self.get("/api/table", token=self.kim).body["me"], None, "the lost phone has no seat")
        phone.wait_for_selector("button:has-text('Look at my sheet')")
        self.assertEqual((dm.crashed, phone.crashed), ([], []))

    def test_no_leaves_everything_as_it_was(self):
        new = self.join("Somebody")
        pid = new["profile"]["id"]
        self.assertEqual(self.request("POST", "/api/table/ask", {"characterId": "kim"}, token=new["token"]).status, 200)
        self.assertEqual(self.seats()["asks"], [{"seat": pid, "hero": "kim"}])
        self.assertEqual(self.request("POST", "/api/table/answer", {"profileId": pid, "characterId": "ann", "yes": True}, token=self.dm).status, 409)
        self.assertEqual(self.request("POST", "/api/table/answer", {"profileId": pid, "characterId": "kim", "yes": False}, token=self.dm).status, 200)
        self.assertEqual(self.seats()["asks"], [])
        self.assertEqual(self.seats(self.kim)["me"]["characterIds"], ["kim"])
        for bad in ("nobody", "../table", 7):
            self.assertIn(self.request("POST", "/api/table/ask", {"characterId": bad}, token=new["token"]).status, (400, 409))

    def test_the_dm_frees_a_seat_and_the_hero_is_kept(self):
        pid = self.seats(self.kim)["me"]["id"]
        for token in (self.ann, self.kim):
            self.assertEqual(self.request("POST", "/api/table/free", {"profileId": pid}, token=token).status, 403)
        self.assertEqual(self.request("POST", "/api/table/free", {"profileId": "p-dm"}, token=self.dm).status, 409)
        dm = self.desk()
        dm.evaluate("location.hash = '#dm-screen/main'")
        dm.click("[data-keep='stage:table']")
        dm.click(f"[data-keep='seat:free:{pid}']")
        dm.click(".action-sheet button:text-is('Free the seat')")
        self.came(lambda: [p["id"] for p in self.seats()["profiles"] if p["id"] == pid], [])
        self.assertEqual(self.get("/api/table", token=self.kim).body["me"], None)
        self.assertEqual(self.disk("characters", "kim")["name"], "Kim Ironhand")
        self.assertEqual(dm.crashed, [])


class CopiesOfEverything(Table):
    SOUND = b"ID3" + b"\0" * 60

    def put(self, name, body):
        path = serve.DATA / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body if isinstance(body, bytes) else json.dumps(body).encode())
        return path

    def zip_of(self, rows):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, body in rows:
                z.writestr(name, body if isinstance(body, bytes) else json.dumps(body))
        return out.getvalue()

    def test_the_recordings_go_out_and_come_back(self):
        names = ["sounds/hit.mp3", "sounds/sounds.json", "sounds/old/hit-1.mp3", "lines/a-1.mp3", "studio/bell/aloud-abcd.mp3", "held-fights/bell.json"]
        for name in names:
            self.put(name, self.SOUND if name.endswith("mp3") else {"hit": {"volume": 2}})
        self.put("sounds/secrets.txt", b"no")
        told = self.get("/api/recordings", token=self.dm).body
        self.assertEqual((told["recordings"], told["fights"]), (3, 1))
        res = self.get("/api/recordings/file", token=self.dm)
        self.assertEqual(res.status, 200)
        self.assertEqual(sorted(zipfile.ZipFile(io.BytesIO(res.raw)).namelist()), sorted(names))
        for top in recordings.FOLDERS:
            shutil.rmtree(serve.DATA / top)
        mine = self.put("sounds/miss.mp3", self.SOUND + b"mine")
        self.put("sounds/sounds.json", {"miss": {"volume": 3}})
        back = self.request("POST", "/api/recordings", raw=res.raw, token=self.dm)
        self.assertEqual((back.status, back.body["added"], back.body["kept"]), (200, 5, 0), back.raw)
        self.assertEqual(json.loads((serve.DATA / "sounds/sounds.json").read_text()), {"miss": {"volume": 3}, "hit": {"volume": 2}})
        self.assertTrue(mine.read_bytes().endswith(b"mine"))
        # Again changes nothing, and what is different here stays.
        (serve.DATA / "lines/a-1.mp3").write_bytes(self.SOUND + b"newer")
        back = self.request("POST", "/api/recordings", raw=res.raw, token=self.dm)
        self.assertEqual((back.body["added"], back.body["kept"]), (0, 1))
        self.assertTrue((serve.DATA / "lines/a-1.mp3").read_bytes().endswith(b"newer"))

    def test_no_zip_writes_outside_of_its_folders(self):
        good = ("sounds/hit.mp3", self.SOUND)
        for bad in ("../evil.mp3", "sounds/../../evil.mp3", "/etc/evil.json", "sounds\\evil.mp3", "characters/kim.json", "table.json", "sounds/x.html",
                    "sounds/CON.mp3", "studio/../table.json", "sounds/deep/er/x.mp3"):
            res = self.request("POST", "/api/recordings", raw=self.zip_of([good, (bad, {"a": 1})]), token=self.dm)
            self.assertEqual(res.status, 400, bad)
            self.assertFalse((serve.DATA / "sounds/hit.mp3").exists(), bad)
        for raw in (b"PK no zip", self.zip_of([("sounds/hit.mp3", b"<html>")]), self.zip_of([good, ("sounds/HIT.mp3", self.SOUND)]),
                    self.zip_of([("sounds/hit.mp3", self.SOUND + b"0" * recordings.MOST_ONE)])):
            self.assertEqual(self.request("POST", "/api/recordings", raw=raw, token=self.dm).status, 400)
        self.assertEqual([p.name for p in serve.DATA.glob(".recordings-*")], [])

    def test_a_player_gets_none_of_it(self):
        self.put("sounds/hit.mp3", self.SOUND)
        for token in (self.kim, None):
            for path in ("/api/recordings", "/api/recordings/file"):
                self.assertIn(self.get(path, token=token).status, (401, 403))
            for path, raw in (("/api/recordings", self.zip_of([("sounds/miss.mp3", self.SOUND)])), ("/api/copies/story", b'{"day":"2026-01-01","look":true}')):
                self.assertIn(self.request("POST", path, raw=raw, token=token).status, (401, 403))
        self.assertFalse((serve.DATA / "sounds/miss.mp3").exists())

    def test_the_story_has_a_copy_for_each_day_and_gives_back_what_was_lost(self):
        self.request("POST", "/api/table/close", {}, token=self.dm)
        lines = [{"id": f"e{i}", "ts": f"2026-01-0{i}T20:00:00Z", "type": "note", "cat": "play", "payload": {"text": f"Night {i}"}} for i in range(1, 5)]
        self.post("/api/events", lines)
        serve.keep_story()
        day = serve.day_of(time.time())
        log = serve.EVENT_LOG
        whole = log.read_text(encoding="utf-8").splitlines(True)
        log.write_text("".join(x for x in whole if "Night 2" not in x and "Night 3" not in x), encoding="utf-8")
        serve.keep_story()                                          # the fuller copy of the day stays
        self.assertEqual(self.get("/api/copies").body["story"], [day])
        self.assertEqual(self.post("/api/copies/story", {"day": day, "look": True}).body["missing"], 2)
        page = self.open("settings", role="dm")
        page.on("dialog", lambda d: d.accept())
        page.click("button:text-is('Show daily copies')")
        page.click("button:text-is('Look for lost lines')")
        self.came(lambda: sum("Night" in json.dumps(e) for e in serve.read_events(lambda _: True, 0)), 4)
        self.assertEqual(self.post("/api/copies/story", {"day": day}).body["added"], 0)
        self.assertEqual(self.post("/api/copies/story", {"day": "2026-01-01"}).status, 404)
        self.assertEqual(self.post("/api/copies/story", {"day": "../x"}).status, 400)
        for n in range(1, 12):
            self.put(f"copies/2025-01-{n:02d}/story.jsonl.gz", b"")
        log.write_text("".join(whole) * 2, encoding="utf-8")
        serve.keep_story()
        self.assertEqual(len(serve.story_copies()), serve.STORY_DAYS)

    def test_one_damaged_record_does_not_keep_the_rest_from_being_saved(self):
        self.request("POST", "/api/table/close", {}, token=self.dm)
        (serve.DATA / "characters" / "ann.json").write_text("{ broken", encoding="utf-8")
        page = self.open("settings", role="dm")
        page.click("button:text-is('Save a backup')")
        page.wait_for_selector(".backup-odd li:has-text('hero \"ann\"')")
        with page.expect_download() as got:
            page.click("button:text-is('Save without it')")
        data = json.loads(open(got.value.path(), encoding="utf-8").read())
        self.assertEqual(data["missing"], [{"kind": "characters", "id": "ann"}])
        self.assertEqual([h["id"] for h in data["records"]["characters"]], ["kim"])
        read = page.evaluate("async (t) => (await import('/core/transfer.js')).readFile(t).warnings", json.dumps(data))
        self.assertIn('hero "ann" could not be read and is not in it', " ".join(read))
        self.assertEqual(page.crashed, [])

    def test_after_three_evenings_the_lobby_asks_for_a_backup(self):
        page = self.open("settings", role="dm", token=self.dm)
        got = page.evaluate("""async () => { const b = await import('/core/backup-due.js'); const out = [];
          for (let i = 0; i < 3; i += 1) { b.eveningOver(); out.push(b.backupState().due); } b.backupSaved('2026-01-05T10:00:00Z'); out.push(b.backupState()); return out; }""")
        self.assertEqual(got, [False, False, True, {"at": "2026-01-05T10:00:00Z", "evenings": 0, "due": False}])


if __name__ == "__main__":
    unittest.main()
