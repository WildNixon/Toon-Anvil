"""The holes that docs/PROPOSAL-UNFINISHED.md lists under step 2: each was tried on a server first."""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import ROOT, LiveServer, serve, table

NODE = shutil.which("node")

FAR = "8.8.4.4"


class ThroughATunnel(LiveServer):
    """B7: a tunnel on the DM's computer calls from 127.0.0.1, like the DM."""

    def test_nothing_it_brings_is_answered(self):
        for name in (*serve.Handler.PASSED_ON, "X-Forwarded-Proto", "Cf-Ray", "Tailscale-User-Login",
                     "X-Cluster-Client-Ip", "Fastly-Client-IP", "X-Original-Forwarded-For", "X-Envoy-External-Address",
                     "X-Azure-ClientIP", "Ngrok-Auth-User-Email"):
            for ask in (lambda h: self.post("/api/table/open", {"name": "me"}, headers=h),
                        lambda h: self.post("/api/table/join", {"code": "x", "name": "me"}, headers=h),
                        lambda h: self.get("/", headers=h), lambda h: self.get("/api/characters", headers=h)):
                with self.subTest(name):
                    res = ask({name: FAR})
                    self.assertEqual((res.status, res.body), (403, {"error": serve.Handler.THROUGH}))
        self.assertFalse(table.read()["open"])

    def test_an_empty_or_a_local_claim_is_not_believed_either(self):
        for said in ("", "127.0.0.1", "localhost"):
            self.assertEqual(self.get("/api/health", headers={"X-Forwarded-For": said}).status, 403)

    def test_one_that_says_nothing_brings_another_address(self):
        for host in (f"{FAR}:{self.port}", FAR, f"[2001:4860:4860::8844]:{self.port}"):
            with self.subTest(host):
                self.assertEqual(self.post("/api/table/open", {}, headers={"Host": host}).status, 403)
        self.assertFalse(table.read()["open"])

    def test_this_computer_goes_on(self):
        for host in ("localhost", "127.0.0.1", "[::1]", "0.0.0.0", "192.168.1.20", "dm-laptop", "dm-laptop.local"):
            with self.subTest(host):
                self.assertEqual(self.get("/api/health", headers={"Host": f"{host}:{self.port}"}).status, 200)
        self.assertEqual(self.post("/api/table/open", {}).status, 200)

    def test_the_wifi_goes_on(self):
        """A phone calls from its own address, by the address or the name of this computer."""
        dm = self.open_table()
        with mock.patch.object(serve.Handler, "_is_local", lambda _: False):
            for host in ("192.168.1.20", "dm-laptop.local", "dm-laptop"):
                with self.subTest(host):
                    res = self.post("/api/table/join", {"code": dm["code"], "name": "Kim"}, headers={"Host": f"{host}:{self.port}"})
                    self.assertEqual(res.status, 200, res.raw)


class TheNameOfTheAdventure(LiveServer):
    """B5: whoever has not joined does not learn what is played, by its name or by an id made of it."""

    ID, NAME = "camp-the-amber-throne-1a2b", "The Amber Throne"

    def setUp(self):
        super().setUp()
        keep = self.sandbox.write_record
        rule = {"id": "own-stress1", "family": "minds", "name": "Stress", "kind": "tracker", "says": "It mounts.", "scope": "hero",
                "source": {"from": "book", "file": f"{self.NAME}.pdf", "page": 4}, "steps": [{"from": 3, "says": "Shaken"}]}
        keep("campaigns", self.ID, {"id": self.ID, "name": self.NAME, "active": True, "day": 3,
                                    "sourceSlug": "the-amber-throne", "sourceName": self.NAME, "from": self.NAME,
                                    "regions": [{"id": "r", "name": "Coast", "terrain": "coast", "book": "the-amber-throne"}], "currentRegionId": "r",
                                    "tableRules": {"v": 1, "seen": 1, "set": {"own-stress1": {"on": True}}, "own": [rule]}})
        keep("rule-counts", self.ID, {"id": self.ID, "counts": {"own-stress1": {"heroes": {"ann": 3}}}})
        keep("custom-monsters", "eel", {"id": "eel", "name": "Eel", "book": "the-amber-throne", "source": {"document": self.NAME, "page": 9}})
        keep("characters", "ann", {"id": "ann", "name": "Ann", "campaignId": self.ID, "making": {"id": "m", "campaignId": self.ID}})
        keep("maps", "m1", {"id": "m1", "name": "Coast", "campaignId": self.ID})
        keep("shops", "s1", {"id": "s1", "name": "Smith", "campaignId": self.ID})
        self.dm = table.open_table("DM", self.ID, self.NAME)
        self.post("/api/events", [{"id": "e1", "type": "roll", "payload": {}, "campaignId": self.ID},
                                  {"id": "e2", "type": "campaign_founded", "campaignId": self.ID,       # as founding.js writes it
                                   "payload": {"name": self.NAME, "source": self.NAME}, "summary": f"{self.NAME} begins, from {self.NAME}"}],
                  token=self.dm["token"])
        self.counted(4)
        self.put(f"/api/campaigns/{self.ID}?changed=day", {"day": 4}, token=self.dm["token"])

    def counted(self, n):
        res = self.put(f"/api/rule-counts/{self.ID}?changed=counts", {"counts": {"own-stress1": {"heroes": {"ann": n}}}}, token=self.dm["token"])
        self.assertEqual(res.status, 200, res.raw)

    ASKED = ("table", "changes?since=0", "events", "events?cursor=", "health", "copies",
             *sorted(serve.KINDS), "characters/ann", "maps/m1", "shops/s1")

    def test_nor_on_the_roads_that_came_with_the_helpers(self):
        for path in ("lot", "models?rung=small", "providers", "spend", "appgym", "samples", "examples", "library", "shelf", "shelf/reading"):
            with self.subTest(path):
                raw = self.get(f"/api/{path}").raw.decode().lower()
                self.assertNotIn("amber", raw)
                self.assertNotIn(self.ID.lower(), raw)

    def test_a_stranger_does_not_hear_it(self):
        for path in self.ASKED:
            with self.subTest(path):
                res = self.get(f"/api/{path}")
                self.assertEqual(res.status, 401 if path == "copies" else 200)
                self.assertNotIn("amber", res.raw.decode().lower())
        for res in (self.get("/api/campaigns").body[0], self.get(f"/api/campaigns/{self.ID}").body):
            self.assertEqual((res["id"], res["name"], res["day"]), ("the-adventure", "The adventure", 4))
        self.assertEqual(self.get("/api/characters/ann").body["name"], "Ann", "the heroes are there to choose from")
        self.assertIn("campaigns", [c["kind"] for c in self.get("/api/changes?since=0").body["changes"]], "that something changed is said")

    def test_nor_by_the_map_of_an_older_campaign(self):
        """The first map of a campaign was once called after it, and so it is still in old folders."""
        old = f"map-{self.ID}"
        self.sandbox.write_record("characters", "bo", {"id": "bo", "name": "Bo", "mapId": old})
        self.put(f"/api/campaigns/{self.ID}?changed=mapId", {"mapId": old}, token=self.dm["token"])
        for there in (False, True):                # a map that is gone tells the name as well
            if there:
                self.assertEqual(self.put(f"/api/maps/{old}", {"id": old, "name": "Coast", "shown": True, "campaignId": self.ID, "pins": []},
                                          token=self.dm["token"]).status, 200)
            for path in (*self.ASKED, f"campaigns/{self.ID}", "characters/bo", "maps?light=1"):
                with self.subTest(path, there=there):
                    self.assertNotIn("amber", self.get(f"/api/{path}").raw.decode().lower())
        self.assertEqual([m["id"] for m in self.get("/api/maps").body], ["m1"])
        for path in ("", "/picture"):
            res, none = (self.get(f"/api/maps/{rid}{path}") for rid in (old, "map-none"))
            self.assertEqual((res.status, res.raw), (none.status, none.raw), "whether it is there is not said")
        self.assertIn("maps", [c["kind"] for c in self.get("/api/changes?since=0").body["changes"]], "that something changed is said")
        token = self.join(self.dm["code"], "Kim")["token"]
        self.assertEqual(self.get(f"/api/maps/{old}", token=token).body["id"], old)
        self.assertEqual(self.get(f"/api/campaigns/{self.ID}", token=token).body["mapId"], old)
        self.assertIn(old, [c["id"] for c in self.get("/api/changes?since=0", token=token).body["changes"]])

    def test_nor_by_the_name_of_a_damaged_file(self):
        (self.sandbox.data / "campaigns" / "camp-amber-broken.json").write_text('{"id": "camp-am', encoding="utf-8")
        for path in self.ASKED:
            with self.subTest(path):
                self.assertNotIn("amber", self.get(f"/api/{path}").raw.decode().lower())
        rows = self.get("/api/campaigns").body
        self.assertIn({"id": "the-adventure", "name": "The adventure (damaged file)", "_error": "unreadable"}, rows)
        self.assertEqual(len(rows), 2)
        self.assertIn("camp-amber-broken", [r["id"] for r in self.get("/api/campaigns", token=self.dm["token"]).body])

    def test_nor_from_what_stands_beside_it(self):
        """The book it began from, what was founded, and the counts, which go by the campaign's id."""
        for got in (self.get("/api/campaigns").body[0], self.get(f"/api/campaigns/{self.ID}").body):
            self.assertLessEqual(set(got), {"id", "name", "active", "day", "seed", "tableRules", "currentRegionId", "regions", "factions", "clocks",
                                            "createdAt", "updatedAt"}, "a new field is not told until it is on the list")
            self.assertEqual([r["id"] for r in got["tableRules"]["own"]], ["own-stress1"])
        for path in ("events", "events?limit=1"):
            self.assertEqual([e["id"] for e in self.get(f"/api/{path}").body], ["e1"], "and it takes no place of another line")
        self.assertEqual([e["id"] for e in self.get("/api/events?cursor=").body["events"]], ["e1"])
        self.assertEqual(self.get("/api/rule-counts").body, [])
        self.assertEqual(self.get(f"/api/rule-counts/{self.ID}").status, 404)
        self.assertEqual(self.get("/api/custom-monsters").body, [{"id": "eel", "name": "Eel"}])

    def test_a_seat_hears_that_a_count_moved(self):
        token = self.join(self.dm["code"], "Kim")["token"]
        rev = self.get("/api/changes?since=0", token=token).body["rev"]
        self.counted(5)
        self.assertEqual([(c["kind"], c["id"]) for c in self.get(f"/api/changes?since={rev}", token=token).body["changes"]],
                         [("rule-counts", self.ID)])
        self.assertEqual(self.get("/api/rule-counts", token=token).body[0]["counts"]["own-stress1"]["heroes"], {"ann": 5})
        self.assertEqual([(c["kind"], c["id"]) for c in self.get(f"/api/changes?since={rev}").body["changes"]], [("rule-counts", None)],
                         "the stream has no seat, and a phone reads the counts again when it says this")

    def test_a_seat_does(self):
        token = self.join(self.dm["code"], "Kim")["token"]
        self.assertEqual({e["id"] for e in self.get("/api/events", token=token).body}, {"e1", "e2"})
        self.assertEqual(self.get("/api/campaigns", token=token).body[0]["sourceName"], self.NAME)
        self.assertEqual(self.get("/api/custom-monsters", token=token).body[0]["book"], "the-amber-throne")
        said = self.get("/api/table", token=token).body
        self.assertEqual((said["campaignName"], said["campaignId"]), (self.NAME, self.ID))
        self.assertEqual(self.get("/api/campaigns", token=token).body[0]["name"], self.NAME)
        self.assertEqual(self.get("/api/characters/ann", token=token).body["campaignId"], self.ID)
        self.assertEqual(self.get("/api/events", token=token).body[0]["campaignId"], self.ID)


SCORES = {ab: 10 for ab in ("str", "dex", "con", "int", "wis", "cha")}
ANN = {"id": "ann", "name": "Ann", "classes": [{"class": "fighter", "level": 3}], "abilities": SCORES}


def app(script, *given):
    """What `script` says of the app's own module for files (t), run in node."""
    done = subprocess.run([NODE, "--input-type=module", "-e", """import { readFileSync } from 'node:fs';
        const [G] = [JSON.parse(readFileSync(0, 'utf8'))]; const t = await import(process.argv[1]);
        const say = (x) => console.log(JSON.stringify(x));""" + script, (ROOT / "app/core/transfer.js").as_uri()],
                          input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


# What is wrong, and what is said of it at the door.
IMPOSSIBLE = (
    ({"abilities": {**SCORES, "str": 99}}, "STR is 99, not 1 to 30"),
    ({"abilities": {**SCORES, "wis": 0}}, "WIS is 0, not 1 to 30"),
    ({"abilities": {**SCORES, "cha": "12"}}, "CHA is 12, not 1 to 30"),
    ({"classes": [{"class": "fighter", "level": 900}]}, "fighter level is 900, not 1 to 20"),
    ({"classes": [{"class": "fighter", "level": 2.5}]}, "fighter level is 2.5, not 1 to 20"),
    ({"classes": [{"class": "fighter", "level": 15}, {"class": "wizard", "level": 15}]}, "levels add up to 30, and 20 is the most"),
    ({"hp": {"max": "many", "current": 3}}, "hp (max) is not a number"),
)


class ImpossibleNumbers(LiveServer):
    """B4: one hero no rule allows made a whole backup unreadable, and nobody heard of it before."""

    def backup(self, *heroes):
        return {"format": "toon-anvil-backup", "version": 1, "events": [{"id": "e1", "type": "roll", "ts": "2026-01-01"}],
                "records": {"characters": list(heroes), "campaigns": [{"id": "camp", "name": "Tides"}]}}

    def test_the_door_refuses_them_and_says_which(self):
        self.sandbox.write_record("characters", "ann", ANN)
        for bad, why in IMPOSSIBLE:
            for path, body in (("/api/characters/ann", {**ANN, **bad}), (f"/api/characters/ann?changed={next(iter(bad))}", bad)):
                with self.subTest(why, path=path):
                    res = self.put(path, body)
                    self.assertEqual((res.status, res.body), (400, {"error": f"not saved: the hero's {why}"}))
        self.assertEqual(self.get("/api/characters/ann").body["abilities"], SCORES)

    def test_the_door_lets_every_real_hero_in(self):
        for more in ({}, {"abilities": {**SCORES, "str": 30, "dex": 1}}, {"abilities": None}, {"abilities": {}}, {"classes": []},
                     {"classes": [{"class": "fighter", "level": 19}, {"class": "wizard", "level": 1}]}, {"classes": [{"class": "x", "level": "5"}]},
                     {"hp": {"max": 10, "current": -3, "temp": None}}, {"currency": {"gp": 2.5}}):
            with self.subTest(more):
                self.assertEqual(self.put("/api/characters/bo", {**ANN, **more}).status, 200)

    def test_an_old_wrong_hero_still_plays_and_is_mended_bit_by_bit(self):
        ill = {**ANN, "abilities": {**SCORES, "str": 99, "dex": 99}, "hp": {"max": "30", "current": 9}, "currency": {"gp": "15", "cp": 1},
               "classes": [{"class": "fighter", "level": 40}, {"class": "wizard", "level": 40}]}
        self.sandbox.write_record("characters", "ann", ill)
        for field, now, status in (("hp", {"max": "30", "current": 4}, 200), ("currency", {"gp": "15", "cp": 0}, 200),
                                   ("abilities", {**SCORES, "str": 18, "dex": 99}, 200), ("abilities", {**SCORES, "str": 18, "dex": 98}, 400),
                                   ("classes", [{"class": "fighter", "level": 5}, {"class": "wizard", "level": 40}], 200),
                                   ("classes", [{"class": "fighter", "level": 6}, {"class": "wizard", "level": 40}], 400),
                                   ("classes", [{"class": "fighter", "level": 5}, {"class": "wizard", "level": 5}], 200)):
            with self.subTest(field, now=now):
                self.assertEqual(self.put(f"/api/characters/ann?changed={field}", {field: now}).status, status)

    @unittest.skipUnless(NODE, "node is not installed")
    def test_the_rest_of_the_backup_comes_back(self):
        ill = {**ANN, "id": "kim", "name": "Kim", "abilities": {**SCORES, "str": 99, "dex": "14", "con": None},
               "classes": [{"class": "fighter", "level": 900}, {"class": "wizard", "level": 0}], "hp": {"max": "30", "current": "x"}}
        torn = {**ANN, "id": "bo", "name": "Bo", "inventory": [None]}
        got = app("say(t.readFile(JSON.stringify(G[0])));", self.backup(ANN, ill, torn))
        self.assertNotIn("error", got)
        self.assertEqual([h["id"] for h in got["records"]["characters"]], ["ann", "kim"])
        self.assertEqual((got["records"]["campaigns"][0]["name"], len(got["events"])), ("Tides", 1))
        self.assertEqual(got["heroes"][0], ANN)
        kim = got["heroes"][1]
        self.assertEqual(kim["abilities"], {**SCORES, "str": 30, "dex": 14, "con": 10})
        self.assertEqual([c["level"] for c in kim["classes"]], [19, 1])
        self.assertEqual(kim["hp"], {"max": 30, "current": 0})
        said = got["warnings"]
        self.assertEqual(len(said), 2)
        self.assertTrue(said[0].startswith("Kim has numbers no hero can have. The fighter level was 900 and comes back as 19."), said)
        self.assertIn("STR was 99 and comes back as 30.", said[0])
        self.assertEqual(said[1], "Bo is damaged and is left out. Its inventory has a damaged item. The rest of the file is good.")

    @unittest.skipUnless(NODE, "node is not installed")
    def test_what_is_put_right_passes_the_door(self):
        for bad, why in IMPOSSIBLE:
            with self.subTest(why):
                back = app("const r = t.readFile(JSON.stringify(G[0])); say([r.records.characters, r.warnings, t.oddHeroes(G[0].records.characters)]);",
                           self.backup({**ANN, **bad}))
                self.assertEqual(len(back[1]), 1)
                self.assertEqual(back[1], back[2], "saving a copy says the same")
                self.assertEqual(self.put("/api/characters/ann", back[0][0]).status, 200)

    @unittest.skipUnless(NODE, "node is not installed")
    def test_only_broken_heroes_and_the_rest_still_opens(self):
        got = app("say(t.readFile(JSON.stringify(G[0])));", self.backup({"id": "bo", "name": "Bo"}))
        self.assertEqual((got["heroes"], list(got["records"])), ([], ["campaigns"]))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_a_file_with_nothing_good_in_it_is_refused(self):
        file = {**self.backup(), "events": [], "records": {"characters": [{"id": "bo", "name": "Bo"}]}}
        got = app("say(t.readFile(JSON.stringify(G[0])));", file)
        self.assertNotIn("heroes", got)
        self.assertRegex(got["error"], "^Bo is damaged[.] .* Nothing was changed[.]$")


class AnOldPage(LiveServer):
    """B6: a page from an older version sends the fight without the fields it never heard of."""

    FIGHT = {"id": "current", "fightId": "f1", "started": True, "round": 1, "turn": 0, "combatants": [], "timers": [{"id": "t"}],
             "casts": {"e-1": {"away": True}}, "early": ["e-1"], "newer": 5}

    def turn(self, *gone, knows=None, **more):
        """A turn by a page that has none of `gone`, which its save then names as changed."""
        self.sandbox.write_record("encounters", "current", self.FIGHT)
        body = {**{k: v for k, v in self.FIGHT.items() if k not in gone}, "round": 2, **more}
        keys = ["round", *gone, *more]
        body["_was"] = {k: self.FIGHT.get(k) for k in keys}
        if knows is not None:
            body["_knows"] = knows
        res = self.put(f"/api/encounters/current?changed={','.join(keys)}", body)
        self.assertEqual(res.status, 200, res.raw)
        on_disk = json.loads((self.sandbox.data / "encounters" / "current.json").read_text(encoding="utf-8"))
        self.assertEqual({k: v for k, v in on_disk.items() if k != "updatedAt"},
                         {k: v for k, v in res.body["record"].items() if k != "updatedAt"})
        self.assertNotIn("_knows", on_disk)
        self.assertEqual(on_disk["round"], 2)
        return {k for k in self.FIGHT if k in on_disk}

    def test_it_wipes_nothing(self):
        self.assertEqual(self.turn("timers", "casts", "early", "newer"), set(self.FIGHT))

    def test_a_page_of_today_takes_away_what_it_knows_and_only_that(self):
        self.assertEqual(self.turn("casts", "early", "newer", knows=["round", "casts", "early"]), set(self.FIGHT) - {"casts", "early"})

    def test_another_fight_takes_nothing_over(self):
        self.assertEqual(self.turn("timers", "casts", "early", "newer", fightId="f2"), set(self.FIGHT) - {"timers", "casts", "early", "newer"})

    def test_an_odd_list_is_no_list(self):
        for odd in ("casts", {"casts": 1}, 3):
            self.assertIn("casts", self.turn("casts", knows=odd))


class OtherCapitals(LiveServer):
    """B3: on Windows and macOS ann.json is found under ANN too. Imitated here: this disk tells the two apart."""

    def setUp(self):
        super().setUp()
        there, read = Path.exists, serve.read_record

        def real(path):
            names = os.listdir(path.parent) if there(path.parent) else []
            return path.parent / next((n for n in names if n.lower() == path.name.lower()), path.name)

        for what in (mock.patch.object(Path, "exists", lambda path, **more: there(real(path), **more)),
                     mock.patch.object(serve, "read_record", lambda path: read(real(path)))):
            what.start()
            self.addCleanup(what.stop)
        self.sandbox.write_record("characters", "ann", ANN)
        self.dm = self.open_table()
        self.kim, self.bob = (self.join(self.dm["code"], who)["token"] for who in ("Kim", "Bob"))

    def claim(self, hero, token):
        return self.post("/api/table/claim", {"characterId": hero}, token=token).status

    def owners(self):
        return [p["characterIds"] for p in table.read()["profiles"].values() if p["characterIds"]]

    def test_a_hero_has_one_player(self):
        self.assertEqual(self.claim("ann", self.kim), 200)
        for other in ("ANN", "Ann", "ann"):
            self.assertEqual(self.claim(other, self.bob), 409, other)
        self.assertEqual(self.owners(), [["ann"]])

    def test_nor_by_being_first(self):
        self.assertEqual(self.claim("ANN", self.bob), 409)
        self.assertEqual(self.claim("ann", self.kim), 200)
        self.assertEqual(self.owners(), [["ann"]])


class TheRestOfARequest(LiveServer):
    """What a refused request brought along was read as the next one, and done."""

    HIDDEN = b"POST /api/table/close HTTP/1.1\r\nHost: localhost\r\nContent-Length: 2\r\n\r\n{}"
    ASK = b"GET /api/health HTTP/1.1\r\nHost: localhost\r\n\r\n"

    def said(self, sent, wait=3.0):
        """The status of every answer on one line, until it closes or falls silent."""
        with socket.create_connection(("127.0.0.1", self.port)) as line:
            line.settimeout(wait)
            line.sendall(sent)
            got = b""
            try:
                while piece := line.recv(1 << 16):
                    got += piece
            except (TimeoutError, socket.timeout):       # two classes up to Python 3.9
                pass
        return [part[:3].decode() for part in got.split(b"HTTP/1.1 ")[1:]]

    def request_with(self, first, *heads, body=None):
        body = self.HIDDEN if body is None else body
        return b"\r\n".join([first, b"Host: localhost", *heads, b"", b""]) + body

    def test_nothing_inside_a_refused_one_is_done(self):
        size = b"Content-Length: %d" % len(self.HIDDEN)
        for first, heads, answers in (
                (b"DELETE /api/characters/nobody HTTP/1.1", [size], ["401"]),
                (b"GET /api/health HTTP/1.1", [size], ["200"]),
                (b"POST /api/events HTTP/1.1", [b"Content-Length: 40000000"], ["400"]),
                (b"POST /api/events HTTP/1.1", [b"Transfer-Encoding: chunked"], ["400"]),
                (b"POST /api/events HTTP/1.1", [b"Content-Length: many"], ["400"]),
                (b"POST /api/events HTTP/1.1", [b"Content-Length: -5"], ["400"]),
                (b"PUT /api/characters/a?as=b HTTP/1.1", [b"Content-Length: 40000000"], ["403"])):
            with self.subTest(first, heads=heads):
                dm = self.open_table()
                self.assertTrue(dm["ok"])
                self.assertEqual(self.said(self.request_with(first, *heads), wait=.7), answers)
                self.assertTrue(table.read()["open"], "the table was closed by a request inside a request")

    def test_the_line_goes_on_after_a_small_one(self):
        size = b"Content-Length: %d" % len(self.HIDDEN)
        sent = self.request_with(b"DELETE /api/characters/nobody HTTP/1.1", size) + self.ASK
        self.assertEqual(self.said(sent, wait=.7), ["404", "200"])

    def test_a_big_one_hears_why(self):
        """The answer arrives, although most of the body was never read."""
        res = self.put("/api/characters/ann", raw=b"[" + b" " * (33 * 1024 * 1024) + b"]")
        self.assertEqual((res.status, res.headers.get("Connection")), (400, "close"))


class ALineForTheStory(LiveServer):
    def line(self, letters):
        return {"id": "e1", "type": "journal", "payload": {"text": "x" * letters}}

    def test_a_player_sends_no_20_mb(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")["token"]
        for body in (self.line(20_000_000), [{**self.line(400_000), "id": f"e{n}"} for n in range(3)]):
            res = self.post("/api/events", body, token=kim)
            self.assertEqual((res.status, res.body), (413, {"error": "Not saved: that is too long for the Story."}))
        self.assertFalse(serve.EVENT_LOG.exists())
        self.assertEqual(self.post("/api/events", self.line(200_000), token=kim).status, 200, "a long evening's notes go in")
        self.assertEqual(self.post("/api/events", {**self.line(2_000_000), "id": "e2"}, token=dm["token"]).status, 200)


class Credits(LiveServer):
    def test_the_files_beside_the_app_are_everybodys_to_read(self):
        with mock.patch.object(serve.Handler, "_is_local", lambda _: False):
            for name in ("ATTRIBUTION.md", "NOTICE", "LICENSE"):
                res = self.get(f"/{name}")
                self.assertEqual((res.status, res.raw), (200, (ROOT / name).read_bytes()), name)
            for name in ("README.md", "secrets.json", "VERSION", "serve.py", "../NOTICE"):
                self.assertNotEqual(self.get(f"/{name}").raw, (ROOT / name).read_bytes() if (ROOT / name).exists() else b"", name)

    def test_the_notice_of_the_rules_is_the_one_in_the_file(self):
        """The licence of the SRD asks for these words, so they show with no server too."""
        code = (ROOT / "app/modes/settings/credits.js").read_text(encoding="utf-8")
        said = "".join(re.findall(r"'([^']*)'", code[code.index("RULES_NOTICE ="):code.index(";", code.index("RULES_NOTICE ="))]))
        self.assertNotIn("not built", (ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8"), "the page shows this file, so the page is there")
        asked = " ".join(line[1:].strip() for line in (ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8").splitlines() if line.startswith(">"))
        self.assertEqual(said, asked)


if __name__ == "__main__":
    unittest.main()
