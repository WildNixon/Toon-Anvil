"""Faster and safer, all its groups (docs/ACTION-PLAN-FASTER-SAFER.md): wrong results, seats, and copies."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import tests.test_words as words
from tests import _features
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
                # Somebody else's roll draws the fight again, and the tick stays.
                dm.evaluate("async () => { const s = await import('/core/store.js'); s.setState({ characters: [...s.getState().characters] }); }")
                dm.wait_for_timeout(300)
                self.assertTrue(row.locator(".crit-tick input").is_checked())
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
        # The dice that fell stay with their own kind, and the new ones are of that kind as well.
        kinds = dm.evaluate('''async () => { const { critAgain } = await import('/modes/dm/fightdesk.js'); const { roll } = await import('/core/dice.js');
          const plain = roll('2d6+1d10+3', { rng: { die: (n) => n } });
          return ['double', 'most'].map((way) => critAgain('2d6+1d10+3', plain, way, { die: () => 1 }).rolls.map((g) => g.values)); }''')
        self.assertEqual(kinds, [[[6, 6, 1, 1], [10, 1]], [[6, 6, 6, 6], [10, 10]]])
        self.assertEqual(dm.crashed, [])


class SetupSendsToTheLevels(Table):
    def test_the_words_and_the_button_lead_to_the_levels(self):
        self.request("POST", "/api/table/forge", {"open": False}, token=self.dm)
        dm = self.open("dm-setup", role="dm", token=self.dm)
        dm.click("button:text-is('Grant levels')")
        dm.wait_for_selector("button:text-matches('^Grant level [0-9]'):visible")
        self.assertIn("dm-screen/main", dm.url)


class FromAfar(Table):
    def far(self, method, path, body, token=None):
        """The same as from a phone: serve.py asks whether the caller is this computer."""
        was = serve.Handler._is_local
        serve.Handler._is_local = lambda handler: False
        try:
            return self.request(method, path, body, token=token)
        finally:
            serve.Handler._is_local = was


class SeatsThatWereLost(FromAfar):
    def seats(self, token=None):
        return self.get("/api/table", token=token or self.dm).body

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

    def test_no_name_that_somebody_points_at_this_computer_gets_it(self):
        for host in ("foo.local", "laptop", "192.0.2.7"):
            self.assertEqual(self.ask_as(host).status, 403, host)
        self.assertEqual(self.ask_as("localhost").status, 200)
        said = self.far("POST", "/api/table/reseat", {}).body["error"]
        self.assertIn(f"http://localhost:{self.port}", said, "somebody who opened it by the computer's name reads where to go")

    def ask_as(self, host):
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", self.port)) as c:
            at = f"{host}:{self.port}"
            c.request("POST", "/api/table/reseat", b"{}", {"Host": at, "Origin": f"http://{at}", "Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            return r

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

    def test_the_answer_comes_to_the_door_they_joined_at(self):
        code = self.seats()["code"]
        phone = self.open("lobby")
        for yes in (False, True):
            if not yes:
                phone.fill(".welcome .join-code", code)
                phone.fill(".welcome .join-name", "Newcomer")
                phone.click(".welcome button:text-matches('^(Take|Join|Sit)')")
                phone.click(".welcome summary:has-text('My hero is not in the list')")
            phone.locator(".welcome button:has-text('Ask for Kim Ironhand')").click()
            phone.wait_for_selector(".welcome .seat-asked")
            pid = self.seats()["asks"][0]["seat"]
            self.request("POST", "/api/table/answer", {"profileId": pid, "characterId": "kim", "yes": yes}, token=self.dm)
            if not yes:
                phone.wait_for_selector(".welcome [role=alert]:has-text('did not give you')")
                phone.click(".welcome summary:has-text('My hero is not in the list')")
        phone.wait_for_selector(".welcome", state="detached")
        phone.wait_for_function("() => location.hash.includes('now')")
        self.assertEqual(phone.crashed, [])

    def test_an_ask_that_was_settled_otherwise_does_not_come_back(self):
        new = self.join("Somebody")
        pid = new["profile"]["id"]
        self.request("POST", "/api/table/ask", {"characterId": "kim"}, token=new["token"])
        self.request("POST", "/api/table/free", {"profileId": self.seats(self.kim)["me"]["id"]}, token=self.dm)
        self.request("POST", "/api/table/claim", {"characterId": "kim"}, token=new["token"])
        self.assertEqual(self.seats(new["token"])["me"]["characterIds"], ["kim"])
        self.request("POST", "/api/table/claim", {"characterId": "kim", "profileId": self.seats(self.ann)["me"]["id"]}, token=self.dm)
        self.assertEqual(self.seats()["asks"], [], pid)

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

    def test_one_that_stopped_halfway_is_finished_by_the_same_file(self):
        folder = serve.DATA / "studio/bell"
        rows = [(f"studio/bell/{n}.mp3", self.SOUND + n.encode()) for n in ("talk-a", "talk-b")]
        raw = self.zip_of([*rows, ("studio/bell/sounds.json", {"talk-a": {"words": "A"}, "talk-b": {"words": "B"}})])
        self.put("studio/bell/sounds.json", {"mine": {"words": "M"}})
        put = recordings._put
        with mock.patch.object(recordings, "_put", side_effect=lambda p, b: put(p, b) if p.name != "talk-b.mp3" else (_ for _ in ()).throw(PermissionError(13, "held"))):
            self.assertEqual(self.request("POST", "/api/recordings", raw=raw, token=self.dm).status, 507)
        self.assertEqual(self.request("POST", "/api/recordings", raw=raw, token=self.dm).body["added"], 1)
        self.assertEqual(sorted(json.loads((folder / "sounds.json").read_text())), ["mine", "talk-a", "talk-b"])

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
        # It is taken away right after the answer.
        end = time.monotonic() + 5
        while (left := [p.name for p in serve.DATA.glob(".recordings-*")]) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(left, [])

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

    def test_a_damaged_recording_keeps_no_good_one_out_of_the_file_or_out_of_this_computer(self):
        good = b"ID3" + bytes(40)
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            (Path(a) / "lines").mkdir()
            for name, body in (("hit.mp3", good), ("empty.mp3", b""), ("lines.json", b'{"hit": {"s')):
                (Path(a) / "lines" / name).write_bytes(body)
            out = io.BytesIO()
            self.assertEqual(recordings.pack(Path(a), out), (1, ["lines/empty.mp3", "lines/lines.json"]))
            file = Path(b) / "in.zip"
            with zipfile.ZipFile(file, "w") as z:
                z.writestr("lines/hit.mp3", good)
                z.writestr("lines/broken.mp3", b"no sound")
            self.assertEqual(recordings.unpack(Path(b), file), {"added": 1, "kept": 0, "bad": 1})
            self.assertEqual([p.name for p in (Path(b) / "lines").iterdir()], ["hit.mp3"])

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


class LinesThatWait(FromAfar):
    def story(self, text):
        return [e for e in serve.read_events(lambda _: True, 0) if text in json.dumps(e)]

    def test_a_note_written_without_a_line_goes_out_once_and_a_die_does_not_wait(self):
        page = self.open("sheet", token=self.kim)
        write = """async ([type, text]) => { const { log } = await import('/core/events.js');
          try { await log(type, { text, what: text }, { characterId: 'kim' }); return 'kept'; } catch (e) { return 'refused'; } }"""
        page.route("**/api/events*", lambda r: r.abort())
        self.assertEqual(page.evaluate(write, ["promise_made", "I owe the miller"]), "kept")
        self.assertEqual(page.evaluate(write, ["journal", "Rain again"]), "kept")
        self.assertEqual(page.evaluate(write, ["roll", "a seven"]), "refused")
        self.assertEqual(page.evaluate(write, ["turn_done", "done"]), "refused")
        self.assertEqual(self.story("miller"), [])
        # It was written and only the answer was lost: then it is not written twice.
        wait = page.evaluate("JSON.parse(localStorage.getItem('toonanvil.outbox'))")
        self.request("POST", "/api/events", [wait[0]["ev"]], token=self.kim)
        page.unroute("**/api/events*")
        page.reload()
        self.came(lambda: page.evaluate("localStorage.getItem('toonanvil.outbox')"), None)
        self.assertEqual((len(self.story("miller")), len(self.story("Rain again"))), (1, 1))
        self.assertEqual(page.crashed, [])

    def waits(self, rid, ts, **more):
        return {"id": rid, "ts": ts, "type": "journal", "cat": "rp", "v": 2, "characterId": "kim", "payload": {"text": f"note {rid}"}, "waited": True, **more}

    def test_one_that_waited_is_written_once_and_into_its_own_evening(self):
        self.request("POST", "/api/events", [self.waits("here", "2026-01-01T00:00:00Z", waited=False)], token=self.kim)
        here = self.story("note here")[0].get("campaignId")
        with serve._write_lock:
            serve.append_events([{"id": i, "ts": ts, "type": "journal", "sessionId": s, "campaignId": c, "payload": {}} for i, ts, s, c in (
                ("o", "2026-01-05T20:00:00.000Z", "s-old", here), ("x", "2026-01-05T20:10:00.000Z", "s-theirs", "another"), ("n", "2026-01-12T20:00:00.000Z", "s-new", here))])
        # One after the other, as a phone sends them: each late line then stands last in the file.
        for rid, ts in (("w1", "2026-01-05T20:30:00.000Z"), ("w2", "2026-01-12T20:30:00.000Z"), ("w3", "2026-01-09T20:30:00.000Z"), ("w1", "2026-01-05T20:30:00.000Z")):
            self.assertEqual(self.request("POST", "/api/events", [self.waits(rid, ts)], token=self.kim).status, 200)
        got = [(e["id"], e["sessionId"], e["fightId"], "waited" in e) for e in self.story("note w")]
        self.assertEqual(got, [("w1", "s-old", None, False), ("w2", "s-new", None, False), ("w3", None, None, False)])

    def test_only_what_may_wait_says_when_it_was(self):
        with serve._write_lock:
            serve.append_events([{"id": "o", "ts": "2026-01-05T20:00:00.000Z", "type": "journal", "sessionId": "s-old", "payload": {}}])
        self.request("POST", "/api/events", [self.waits("g", "2026-01-05T20:30:00.000Z", type="gold_gained")], token=self.kim)
        self.assertNotIn("s-old", [e.get("sessionId") for e in self.story("note g")])
        # What is no name and no time stops nobody, here or in the file already.
        for odd in ([1], {"a": 1}, None, 7):
            self.assertEqual(self.request("POST", "/api/events", [self.waits(odd, odd)], token=self.kim).status, 200, odd)
        with serve._write_lock:
            serve.append_events([{"id": ["x"], "ts": {"y": 1}, "type": "journal", "sessionId": "s", "payload": {}}])
        self.assertEqual(self.request("POST", "/api/events", [self.waits("after", "2026-01-05T20:30:00.000Z")], token=self.kim).status, 200)
        # A line with no time in the file, and somebody asks for what came since then.
        got = self.get("/api/events?since=2026-01-01T00:00:00Z", token=self.dm)
        self.assertEqual((got.status, "after" in got.raw.decode()), (200, True))
        js = (ROOT / "app" / "core" / "outbox.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"'(\w+)'", re.search(r"WAITS = new Set\((.*?)\)", js, re.S)[1])), set(serve.WAITED))

    def test_one_that_is_refused_does_not_stand_in_front_of_the_others(self):
        page = self.open("sheet", token=self.kim)
        out = page.evaluate("""async () => { const o = await import('/core/outbox.js'); const went = [], no = [];
          for (const id of ['a', 'b']) o.putBy({ id, ts: id, type: 'journal', payload: {} });
          const n = await o.sendWaiting({ appendEvents: async ([e]) => { if (e.id === 'a') throw Object.assign(new Error('no'), { status: 403 }); went.push(e.id); } }, () => true, (e) => no.push(e.id));
          return [n, went, no, o.waiting().length]; }""")
        self.assertEqual(out, [1, ["b"], ["a"], 0])

    def test_when_the_table_is_closed_it_waits_for_the_next_one(self):
        self.request("POST", "/api/table/close", {}, token=self.dm)
        res = self.far("POST", "/api/events", [self.waits("z", "2026-01-05T20:30:00.000Z")], self.kim)
        self.assertEqual((res.status, res.body.get("waiting")), (403, True))
        page = self.open("sheet")
        shut = json.dumps(res.body)
        page.route("**/api/events*", lambda r: r.fulfill(status=403, content_type="application/json", body=shut) if r.request.method == "POST" else r.fallback())
        out = page.evaluate("""async () => { const [o, { db }] = [await import('/core/outbox.js'), await import('/core/db.js')]; const no = [];
          for (const id of ['a', 'b']) o.putBy({ id, ts: '2026-01-01T10:00:00Z', type: 'journal', payload: {} });
          const n = await o.sendWaiting(db, () => true, (e) => no.push(e.id));
          return [n, no, o.waiting().length]; }""")
        self.assertEqual(out, [0, [], 2])

    def test_another_seat_on_this_phone_does_not_say_it(self):
        page = self.open("sheet", token=self.ann)
        page.evaluate("""async () => { const o = await import('/core/outbox.js');
          o.putBy({ id: 'x1', ts: '2026-01-01T10:00:00Z', type: 'journal', characterId: 'kim', payload: { text: 'Not Anns' } }, false); }""")
        page.reload()
        page.wait_for_timeout(1500)
        self.assertEqual(self.story("Not Anns"), [])
        page.evaluate("(t) => localStorage.setItem('toonanvil.token', t)", self.kim)
        page.reload()
        self.came(lambda: len(self.story("Not Anns")), 1)


class TheClockAndThePort(LiveServer):
    def test_a_save_after_the_clock_was_set_back_is_newer(self):
        later = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
        self.put_later = self.request("PUT", "/api/characters/kim", hero("kim", "Kim"))
        path = serve.DATA / "characters" / "kim.json"
        path.write_text(json.dumps({**hero("kim", "Kim"), "updatedAt": later}), encoding="utf-8")
        os.utime(path, (time.time() + 5 * 3600,) * 2)
        was, serve._last_stamp = serve._last_stamp, ""
        self.addCleanup(setattr, serve, "_last_stamp", was)
        serve.after_the_clock()
        stamps = [serve.write_stamp() for _ in range(3)]
        self.assertGreater(stamps[0], later)
        self.assertEqual(stamps, sorted(set(stamps)))
        # A clock that was years off is not followed.
        path.write_text(json.dumps({"id": "kim", "updatedAt": "2099-01-01T00:00:00+00:00"}), encoding="utf-8")
        os.utime(path, (time.time() + 9e8,) * 2)
        serve._last_stamp = ""
        serve.after_the_clock()
        self.assertLess(serve.write_stamp(), "2090")

    def test_it_stays_so_at_the_start_after_that(self):
        later = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
        was, serve._last_stamp = serve._last_stamp, later
        self.addCleanup(setattr, serve, "_last_stamp", was)
        first = serve.write_stamp()
        serve._last_stamp = ""
        serve.after_the_clock()
        self.assertGreater(serve.write_stamp(), first)

    def test_a_mark_leads_nowhere_else(self):
        got = self.get("/~000000000000//evil.example/..%2fcore")
        self.assertFalse((got.headers.get("Location") or "/core").startswith("//"), got.headers)
        self.assertEqual(self.request("HEAD", f"/~{serve.app_mark()}/app.js").status, 200)

    def test_a_second_start_ends_nothing_of_the_first(self):
        did = []
        with mock.patch.object(serve, "finish_acts", lambda: did.append(1)), mock.patch.object(serve, "Server", side_effect=OSError("in use")), \
                mock.patch.object(sys, "argv", ["serve.py", "--port", str(self.port)]), self.assertRaises(OSError):
            serve.main()
        self.assertEqual(did, [])


class WhatAPlayerIsSentOfACampaign(unittest.TestCase):
    """Written down field by field: one nobody has decided about stays with the DM, and is red here."""
    KIM = {"id": "p", "role": "player", "characterIds": ["kim"]}

    def test_a_field_nobody_knows_stays_with_the_dm(self):
        table = serve.table
        odd = {"zzz": "SECRET"}
        out = table.redact_campaign({"id": "c", "name": "N", "day": 2, **odd, "regions": [{"id": "r", "name": "R", **odd}, "SECRET"],
                                     "factions": [{"id": "f", "name": "F", "public": True, **odd}], "clocks": [{"id": "k", "public": True, **odd}]}, self.KIM)
        self.assertNotIn("SECRET", json.dumps(out))
        self.assertEqual((out["regions"], out["factions"]), ([{"id": "r", "name": "R"}], [{"id": "f", "name": "F", "public": True}]))

    def test_every_field_the_app_writes_has_been_decided(self):
        table = serve.table
        known = {*table.CAMPAIGN_FIELDS, *table.CAMPAIGN_CUT, *table.CAMPAIGN_KEPT}
        self.assertEqual(len(known), len(table.CAMPAIGN_FIELDS) + len(table.CAMPAIGN_CUT) + len(table.CAMPAIGN_KEPT), "one list each")
        found = set()
        for path in (ROOT / "app").rglob("*.js"):
            if "sim" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            for m in re.finditer(r"(?:changeCampaign|amend|amendAndDraw)\([^;{]*?\((\w+)\) => \{(.{0,400}?)\}\)", text, re.S):
                found |= set(re.findall(rf"\b{m[1]}\.(\w+) (?:=|\|\|=|\?\?=) ", m[2]))
            if path.name == "campaign.js" and path.parent.name == "core":
                new = text.split("export function newCampaign")[1].split("\n}")[0]
                found |= set(re.findall(r"^    (\w+)[:,]", new, re.M))
        self.assertGreater(len(found), 15)
        self.assertEqual(found - known, set())


class During:
    def during(self, ctx):
        """Hold it until the test is over: enterContext() came with Python 3.11."""
        got = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        return got


class AFileIsKeptUntilThereIsAnotherVersion(During, LiveServer):
    def setUp(self):
        super().setUp()
        self.app = Path(self.during(tempfile.TemporaryDirectory())) / "app"
        (self.app / "core").mkdir(parents=True)
        (self.app / "data").mkdir()
        shutil.copy(ROOT / "app" / "index.html", self.app)
        shutil.copy(ROOT / "app" / "data" / "social-dm.json", self.app / "data")
        (self.app / "core" / "a.js").write_text("export const a = 1;\n" * 90, encoding="utf-8")
        for name, now in (("APP", self.app), ("_mark", "")):
            self.during(mock.patch.object(serve, name, now))
        self.during(mock.patch.object(serve.Handler, "DMS_FILES", (self.app / "data" / "social-dm.json",)))

    def ask(self, path, **headers):
        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", self.port)) as c:
            c.request("GET", path, headers=headers)
            r = c.getresponse()
            return r.status, r.headers, r.read().decode("utf-8", "replace")

    def test_the_page_names_every_file_with_the_mark_and_a_change_makes_another(self):
        with mock.patch.object(serve.Handler, "directory", str(self.app), create=True), mock.patch.object(
                serve.Handler, "translate_path", lambda _, p: str(self.app / p.split("?")[0].lstrip("/"))):
            _, head, page = self.ask("/")
            mark = re.search(r"/~([0-9a-f]{12})/app\.js", page)[1]
            self.assertEqual(head["Cache-Control"], "no-cache")
            self.assertNotRegex(page, r'(stylesheet|modulepreload|preload)"[^>]*href="\./')
            self.assertLess(page.index("importmap"), page.index("modulepreload"))
            self.assertIn("immutable", self.ask(f"/~{mark}/core/a.js")[1]["Cache-Control"])
            self.assertEqual(self.ask("/core/a.js")[1]["Cache-Control"], "no-cache")
            self.assertEqual(self.ask("/", **{"If-None-Match": head["ETag"]})[0], 304)
            # What is the DM's is asked for each time, and what is not there is not kept as missing.
            self.assertEqual(self.ask(f"/~{mark}/data/social-dm.json")[1]["Cache-Control"], "no-cache")
            status, lost, _ = self.ask(f"/~{mark}/core/none.js")
            self.assertEqual((status, lost["Cache-Control"]), (404, "no-cache"))
            self.assertEqual(self.ask(f"/~{mark}/api/characters")[0], 200 if (self.app / "api").exists() else self.ask("/nothing/characters")[0])
            (self.app / "core" / "a.js").write_text("export const a = 2;", encoding="utf-8")
            status, _, page = self.ask("/", **{"If-None-Match": head["ETag"]})
            self.assertEqual(status, 200)
            self.assertNotIn(mark, page)
            # One that is held for a moment is not missing for a year.
            at, really = f"/~{re.search(r'/~([0-9a-f]{12})/', page)[1]}/core/a.js", open
            held = mock.Mock(side_effect=lambda f, *a, **k: really(f, *a, **k) if not str(f).endswith("a.js") else (_ for _ in ()).throw(PermissionError("held")))
            with mock.patch("builtins.open", held):
                status, lost, _ = self.ask(at)
            self.assertEqual((status, lost["Cache-Control"], lost["ETag"]), (404, "no-cache", None))
            self.assertIn("immutable", self.ask(at)[1]["Cache-Control"])
            # A page from before the change gets what there is now, and does not keep it.
            _, old, text = self.ask(f"/~{mark}/core/a.js")
            self.assertEqual((old["Cache-Control"], text), ("no-cache", "export const a = 2;"))


class TheStoryIsReadOnce(words.Screens):
    def lines(self, n):
        with serve._write_lock:
            serve.append_events([{"id": f"e{i}", "ts": f"2026-01-05T20:{i // 60:02d}:{i % 60:02d}.000Z", "type": ("journal", "promise_made", "roll")[i % 3],
                                  "characterId": "kim", "summary": f"Line {i}.", "payload": {"text": f"Line {i}.", "what": f"Line {i}."}} for i in range(n)])

    def test_books_opened_in_one_moment_are_read_in_one_go_and_each_has_its_own(self):
        self.lines(9)
        page = self.open("now")
        asked = []
        page.on("request", lambda r: asked.append(r.url) if "/api/events?cursor=&" in r.url and "roll" in r.url or "promise_made" in r.url else None)
        out = page.evaluate("""async () => { const { logOf } = await import('/core/events.js');
          const got = await Promise.all([logOf(['promise_made']), logOf(['roll', 'journal']), logOf(['roll'])]);
          return got.map((rows) => rows.map((e) => e.id).join()); }""")
        self.assertEqual(out, ["e1,e4,e7", "e0,e2,e3,e5,e6,e8", "e2,e5,e8"])
        self.assertEqual(len(asked), 1, asked)
        # What comes later goes into each.
        self.request("POST", "/api/events", [{"id": "new", "ts": "2026-01-06T20:00:00Z", "type": "promise_made", "payload": {"what": "x"}}])
        self.assertEqual(page.evaluate("""async () => { const { logOf } = await import('/core/events.js');
          return [(await logOf(['promise_made'])).at(-1).id, (await logOf(['roll'])).at(-1).id]; }"""), ["new", "e8"])

    def test_one_answer_for_two_who_ask_at_once_and_a_new_one_after_a_save(self):
        page = self.open("now")
        out = page.evaluate("""async () => { const { db } = await import('/core/db.js'); const real = window.fetch; let n = 0;
          window.fetch = (url, o) => { if (String(url).endsWith('/api/npcs')) n += 1; return real(url, o); };
          const [a, b] = await Promise.all([db.list('npcs'), db.list('npcs')]); a.push('mine');
          const one = [n, b.includes('mine')]; n = 0;
          const old = db.list('npcs'); await db.put('npcs', { id: 'oda', name: 'Oda' }); const now = await db.list('npcs'); await old;
          window.fetch = real; return [...one, n, now.some((x) => x.id === 'oda')]; }""")
        self.assertEqual(out, [1, False, 2, True])

    def test_what_happened_last_stands_there_while_the_old_nights_come(self):
        self.lines(900)
        page = self.open("now")
        held, free = [], []
        page.route("**/api/events?cursor=*", lambda r: r.continue_() if free else held.append(r))
        page.evaluate("location.hash = '#chronicle'")
        page.wait_for_selector("text=The older nights are being read")
        self.assertIn("Line 898", page.inner_text("main"))
        free.append(True)
        for r in held:
            r.continue_()
        self.came(lambda: "being read" in page.inner_text("main"), False)
        self.assertEqual(page.crashed, [])


class LongScreens(words.Screens):
    BUILD_WAY = None
    UNFOLDED = ()

    def shut(self, page):
        page.evaluate("() => { localStorage.removeItem('toonanvil.settings.part'); }")
        page.reload()
        page.wait_for_selector(".settings-parts")

    def height(self, page):
        return page.evaluate("document.scrollingElement.scrollHeight / innerHeight")

    def test_settings_shows_one_part_and_finds_in_all_of_them(self):
        page = self.open("settings")
        self.shut(page)
        heads = lambda: page.locator("main .panel:visible h3").all_inner_texts()
        self.assertIn("Parchment or candlelight", heads())
        self.assertNotIn("Keep a copy of everything", heads())
        self.assertLess(self.height(page), 4)
        page.click("[data-part=copies]")
        self.assertIn("Keep a copy of everything", heads())
        page.click("[data-part=keys]")
        self.assertEqual(page.locator(".job-row:visible").count(), 0)
        page.fill("[data-keep='settings:find']", "candlelight")
        self.assertEqual(heads(), ["Parchment or candlelight"])
        page.fill("[data-keep='settings:find']", "zzz")
        self.assertTrue(page.is_visible("text=No setting has that word in it"))
        # An answer that comes late draws the page again, in the middle of a word.
        page.fill("[data-keep='settings:find']", "")
        page.click("[data-keep='settings:find']")
        page.keyboard.type("candle")
        page.evaluate("""async () => { const { keepingFocus } = await import('/modes/settings/keys.js'); const was = document.querySelector("[data-keep='settings:find']");
          keepingFocus(document.querySelector('main'), () => { const now = was.cloneNode(); now.value = was.value; was.replaceWith(now); }); }""")
        page.keyboard.type("light")
        self.assertEqual(page.input_value("[data-keep='settings:find']"), "candlelight")
        page.reload()
        page.wait_for_selector("[data-part=copies]")
        page.focus("[data-part=copies]")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("document.activeElement.dataset.part"), "copies")
        page.click("[data-part=keys]")
        # It is remembered, and all of it can stand on one page.
        page.reload()
        page.wait_for_selector("[data-part=keys][aria-current=page]")
        page.click("[data-part=all]")
        self.assertIn("Keep a copy of everything", heads())
        # What leads to another part of it from the menu, while it is open.
        page.click("[data-part=device]")
        for _ in range(2):
            page.evaluate("async () => (await import('/app.js')).go('settings/keys')")
            page.wait_for_selector("[data-part=keys][aria-current=page]")
            page.click("[data-part=device]")
        # What leads here because of a key comes to the keys.
        page.click("[data-part=device]")
        page.evaluate("location.hash = '#now'")
        page.wait_for_selector("main [data-rendered=now], [data-rendered=now]")
        page.evaluate("async () => (await import('/app.js')).go('settings/keys')")
        page.wait_for_selector("[data-part=keys][aria-current=page]")
        self.assertEqual(page.crashed, [])

    def test_the_world_shows_one_part_or_all_of_them(self):
        self.keep("campaigns", {**words.CAMPAIGN, "regions": [{"id": "r1", "name": "Salt March", "terrain": "marsh"}],
                                "clocks": [{"id": "k1", "label": "The tide", "size": 4, "filled": 2}]})
        page = self.page(role="dm")
        page.set_viewport_size({"width": 1366, "height": 680})
        page.goto(f"{self.base}/#dm-screen/campaign/world")
        rooms = lambda: sorted(set(page.locator("[data-room]").evaluate_all("(all) => all.map((r) => r.dataset.room)")))
        page.click("[data-keep='open:calendar']")
        page.wait_for_selector("[data-room=calendar]")
        self.assertEqual(page.locator("[data-region='r1']").count(), 0)
        page.click("[data-keep='open:house']")
        page.wait_for_selector("[data-room=house]")
        self.assertEqual(rooms(), ["house"])
        page.click("[data-keep='open:all']")
        page.wait_for_selector("[data-region='r1']")
        page.click("[data-keep='open:calendar']")
        page.wait_for_selector("[data-room=calendar]")
        self.assertEqual(rooms(), ["calendar", "house"])
        page.click("[data-keep='open:all']")
        self.came(lambda: len(rooms()), 1)
        page.click("[data-keep='open:world']")
        page.wait_for_selector("[data-region='r1']")
        self.assertEqual(rooms(), [])
        # What leads to the clocks comes to them, whatever part was left open.
        page.click("[data-keep='open:maps']")
        page.wait_for_selector("[data-room=maps]")
        page.evaluate("async () => (await import('/app.js')).go('dm-screen/main')")
        move = page.locator("button:has-text('Move them')")
        move.wait_for(state="attached")
        for fold in page.locator("details:has(button:has-text('Move them')):not([open]) > summary").all():
            fold.click()
        move.click()
        page.wait_for_selector(".clock-row")

    def test_build_is_step_by_step_on_a_phone_unless_it_was_chosen_otherwise(self):
        page = self.open("build")
        page.wait_for_selector(".build-way button:has-text('Step by step')[aria-pressed=true]")
        page.click(".build-way button:has-text('All on one page')")
        page.reload()
        page.wait_for_selector(".build-way button:has-text('All on one page')[aria-pressed=true]")


class TheMissingJoins(_features.Ways):
    """Group H: what stood on two screens and did not know of each other."""

    def desk(self, address, scene="cellar"):
        self.stand("alone")
        camp = self.disk("campaigns", "c")
        self.keep("campaigns", {**camp, "screen": {"scene": scene, "mode": "setup", "house": [
            {"id": "h1", "text": "Everybody rolls for initiative in groups", "on": True}]}})
        page = self.device("alone")
        page.goto(f"{self.base}/#{address}")
        return page

    def test_the_foes_of_a_scene_can_be_tried_out(self):
        page = self.desk("dm-screen/combat")
        page.wait_for_selector("[data-keep='scr:foes']", state="attached")
        # How the book sounds is worked out by itself after a campaign is opened, and may be saved at any moment here.
        kept = lambda: {k: v for k, v in self.disk("campaigns", "c").items() if k not in ("voice", "updatedAt")}  # noqa: E731
        before = kept()
        for fold in page.locator("details:has([data-keep='scr:foes']):not([open]) > summary").all():
            fold.click()
        page.locator("[data-keep^='scr:foe+:']").first.click()
        page.click("[data-keep='scr:try']")
        page.wait_for_selector("text=/Tried \\d+ times with four heroes of level \\d/")
        self.assertTrue(page.is_visible("text=A trial, not a promise"))
        # Other foes are another fight, and the old answer does not stand under them.
        page.locator("[data-keep^='scr:foe+:']").first.click()
        page.wait_for_selector("text=/Tried \\d+ times/", state="detached")
        self.assertEqual(kept(), before, "a trial writes nothing")
        self.assertEqual(page.crashed, [])

    def test_a_house_rule_leads_to_the_rule_it_is_about(self):
        page = self.desk("dm-screen/campaign/world")
        page.click("[data-keep='open:house']")
        pick = page.locator("[data-keep='scr:house-tie:h1']")
        pick.wait_for()
        likely = pick.locator("option").all_inner_texts()
        self.assertEqual(likely[0], "Only a reminder")
        rule = pick.locator("option").nth(1)
        name, rid = rule.inner_text(), rule.get_attribute("value")
        pick.select_option(rid)
        page.wait_for_selector(f"[data-keep='scr:house-rule:h1']:has-text('Open {name}')")
        self.came(lambda: self.disk("campaigns", "c")["screen"]["house"][0].get("rule"), rid)
        page.click("[data-keep='scr:house-rule:h1']")
        self.until(page, "() => location.hash.startsWith('#dm-mechanics')")
        page.wait_for_selector(f"main [data-rendered='dm-mechanics'] :text('{name}')")
        page.goto(f"{self.base}/#dm-screen/campaign/world")
        page.click("text=Untie")
        self.came(lambda: self.disk("campaigns", "c")["screen"]["house"][0].get("rule"), None)
        self.assertEqual(page.crashed, [])

    def test_the_stage_has_a_button(self):
        page = self.desk("dm-screen/main")
        page.click("#modes :text('Workshop')")
        page.click("#modes :text-is('Stage')")
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        self.assertEqual(page.crashed, [])


class AStartAsksForNothingTwice(words.Screens):
    def test_the_second_start_of_a_phone_asks_only_for_the_page_and_what_is_live(self):
        page = self.open("now")
        page.wait_for_load_state("networkidle")
        asked, real = [], serve.Handler.send_head
        with mock.patch.object(serve.Handler, "send_head", lambda h: (asked.append(h.path), real(h))[1]):
            page.reload()
            page.wait_for_selector("main button:visible")
            page.wait_for_timeout(800)
        self.assertLess(len([a for a in asked if a not in ("/", "/sw.js")]), 12, asked[:30])
        self.assertEqual(page.evaluate("async () => (await import('/core/store.js')) === (await import(document.querySelector('script[type=module]').src.replace('app.js', 'core/store.js')))"), True)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
