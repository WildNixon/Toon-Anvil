"""What a player may not read, asked for by hand on every route there is.

People the DM has not shown, lines somebody kept to themselves, and a rule for
every kind of record (3.5 plan, A1, A2, A7). A hidden thing is ABSENT: the
tests look for its words, its name and its id in the raw bytes.
"""
from __future__ import annotations

import http.client
import json
import re
import unittest
from unittest import mock
from urllib.parse import quote

from tests._harness import ROOT, LiveServer, serve, table

WORDS = "Bo is the thief"


def line(i, kind="secret_learned", hero="ann", **more):
    return {"id": f"e{i}", "ts": f"2026-12-24T10:00:{i:02d}.000Z", "type": kind, "characterId": hero,
            "campaignId": "camp-x", "v": 2, "summary": f"Learned: {WORDS} {i}",
            "payload": {"what": f"{WORDS} {i}", "threadKey": "k"}, **more}


def moved(i, to, hero="ann", at=59):
    return {"id": "m", "ts": f"2026-12-24T11:00:{at:02d}.000Z", "type": "readers_changed",
            "characterId": hero, "payload": {"id": f"e{i}", "ts": line(i)["ts"], "for": to}}


class Seated(LiveServer):
    def setUp(self):
        super().setUp()
        self.open()

    def open(self):
        got = self.open_table("DM")
        self.code, self.dm = got["code"], got["token"]
        self.ann, self.bo = self.sit("Ann", "ann"), self.sit("Bo", "bo")

    def sit(self, name, hero):
        got = self.join(self.code, name)
        table.set_owner(got["profile"]["id"], hero)
        return got["token"]

    def seen(self, token=None, extra="", path="/api/events?limit=0"):
        res = self.get(path + extra, token=token)
        self.assertEqual(res.status, 200, res.raw[:200])
        rows = res.body["events"] if isinstance(res.body, dict) else res.body
        return [e["id"] for e in rows]


class EveryKind(LiveServer):
    def test_every_kind_says_what_a_player_sees(self):
        self.assertEqual(serve.KINDS - set(table.PLAYER_SEES), set(),
                         "say what a player sees of these in PLAYER_SEES, tools/table.py")
        self.assertEqual(set(table.PLAYER_SEES) - serve.KINDS, set(), "rules for no kind")
        self.assertLessEqual(table.HIDES_WHOLE, serve.KINDS)
        for kind, rule in table.PLAYER_SEES.items():
            self.assertTrue(rule == table.OPEN or callable(rule), kind)

    def test_a_kind_without_a_rule_is_not_read(self):
        self.sandbox.write_record("handouts", "h", {"id": "h", "text": WORDS})
        dm = self.open_table("DM")
        kim = self.join(dm["code"], "Kim")["token"]
        with mock.patch.object(serve, "KINDS", serve.KINDS | {"handouts"}):
            for token in (kim, dm["token"], None):
                for path in ("/api/handouts", "/api/handouts/h"):
                    res = self.get(path, token=token)
                    self.assertEqual(res.status, 403, path)
                    self.assertNotIn(WORDS.encode(), res.raw)


class HiddenPeople(Seated):
    VEX = {"id": "npc-baron-vex", "name": "Baron Vex", "want": "the crown", "shown": False}

    def file(self, **more):
        rec = {**self.VEX, **more}
        self.assertEqual(self.put("/api/npcs/npc-baron-vex", rec, token=self.dm).status, 200)

    def assertNoVex(self, res):
        self.assertNotRegex(res.raw.decode(), re.compile("vex|crown", re.I))

    def test_a_hidden_person_is_not_there(self):
        self.file()
        for token in (self.ann, None):
            self.assertEqual(self.get("/api/npcs", token=token).body, [])
            missing = self.get("/api/npcs/nobody", token=token)
            res = self.get("/api/npcs/npc-baron-vex", token=token)
            self.assertEqual((res.status, res.raw), (404, missing.raw))
        self.assertEqual(len(self.get("/api/npcs", token=self.dm).body), 1)
        self.assertEqual(self.get("/api/npcs/npc-baron-vex", token=self.dm).status, 200)

    def test_only_a_plain_yes_shows_them(self):
        for value, there in ((True, 1), (False, 0), (None, 0), ("false", 0), (0, 0)):
            self.file(shown=value)
            self.assertEqual(len(self.get("/api/npcs", token=self.ann).body), there, value)

    def test_people_from_before_are_as_they_were(self):
        old = {k: v for k, v in self.VEX.items() if k != "shown"}
        self.sandbox.write_record("npcs", old["id"], {**old, "notes": ["DM"]})
        self.assertEqual(self.get("/api/npcs", token=self.ann).body, [old])

    def test_a_damaged_file_does_not_name_them(self):
        self.file()
        (self.sandbox.data / "npcs/npc-baron-vex.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.get("/api/npcs", token=self.ann).body, [])
        self.assertEqual(self.get("/api/npcs/npc-baron-vex", token=self.ann).status, 404)
        self.assertEqual(self.get("/api/npcs", token=self.dm).body[0]["_error"], "unreadable")

    def stream(self, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/api/stream?since=0", headers={"X-Toon-Token": token} if token else {})
        res = conn.getresponse()
        self.addCleanup(conn.close)

        def said():
            while True:
                got = res.fp.readline()
                if got.startswith(b"data: "):
                    return json.loads(got[6:])
        return said

    def test_a_change_notice_does_not_name_them(self):
        said = self.stream(self.ann)
        said()
        self.file()
        live = said()
        self.assertEqual([(c["kind"], c["id"]) for c in live["changes"]], [("npcs", None)])
        for token in (self.ann, None):
            res = self.get("/api/changes?since=0", token=token)
            self.assertNoVex(res)
            self.assertIn("npcs", [c["kind"] for c in res.body["changes"]])
            hello = self.stream(token)()
            self.assertNotIn("vex", json.dumps(hello))
        self.assertIn(b"npc-baron-vex", self.get("/api/changes?since=0", token=self.dm).raw)
        # Shown, they have a name again; removed, nobody can say, so they do not.
        self.file(shown=True)
        self.assertIn(b"npc-baron-vex", self.get("/api/changes?since=0", token=self.ann).raw)
        self.delete("/api/npcs/npc-baron-vex", token=self.dm)
        self.assertNoVex(self.get("/api/changes?since=0", token=self.ann))

    def test_a_player_cannot_write_or_feel_for_them(self):
        self.file()
        there, not_there = (self.put(f"/api/npcs/{i}", {"shown": True}, token=self.ann)
                            for i in ("npc-baron-vex", "npc-nobody"))
        self.assertEqual((there.status, there.raw), (not_there.status, not_there.raw))
        self.assertEqual(self.delete("/api/npcs/npc-baron-vex", token=self.ann).status, 403)
        self.assertEqual(self.get("/api/copies", token=self.ann).status, 403)


    def test_a_damaged_one_is_refused_like_nobody(self):
        self.file()
        self.sandbox.write_record("characters", "bo", {"id": "bo", "name": "Bo"})
        for path in ("npcs/npc-baron-vex", "characters/bo"):
            (self.sandbox.data / f"{path}.json").write_text("{", encoding="utf-8")
        for token, status in ((self.ann, 403), (None, 401)):
            for query in ("", "?changed=want"):
                there, not_there = (self.put(f"/api/npcs/{i}{query}", {"want": "x"}, token=token)
                                    for i in ("npc-baron-vex", "npc-nobody"))
                self.assertEqual((there.status, there.raw), (status, not_there.raw))
        self.assertEqual(self.put("/api/characters/bo", {}, token=self.ann).status, 403)
        # Whoever might have saved it hears what is wrong.
        for path, token in (("npcs/npc-baron-vex", self.dm), ("characters/bo", self.bo)):
            res = self.put(f"/api/{path}", {"want": "x"}, token=token)
            self.assertEqual((res.status, res.body["damaged"]), (409, True))


class PrivateLines(Seated):
    def setUp(self):
        super().setUp()
        self.post_ok([line(1, **{"for": "me"}), line(2, **{"for": "dm"}),
                      line(3, **{"for": "party"}), line(4)], self.ann)

    def post_ok(self, events, token):
        res = self.post("/api/events", events, token=token)
        self.assertEqual(res.status, 200, res.raw)

    PATHS = ("/api/events", "/api/events?limit=0", "/api/events?cursor=",
             "/api/events?limit=50&own=*", "/api/events?cursor=&own=*",
             "/api/events?limit=0&own=ann", "/api/events?cursor=&own=ann",
             "/api/events?limit=0&type=secret_learned", "/api/events?limit=0&character=ann",
             "/api/events?limit=0&campaign=camp-x", "/api/events?limit=0&since=2026-12-24T10:00:00Z")

    def test_every_way_of_asking(self):
        for path in self.PATHS:
            self.assertEqual(self.seen(self.ann, path=path), ["e1", "e2", "e3", "e4"], path)
            for token in (self.bo, None):
                self.assertEqual(self.seen(token, path=path), ["e3", "e4"], path)
                raw = self.get(path, token=token).raw.decode()
                self.assertNotIn(f"{WORDS} 1", raw)
                self.assertNotIn(f"{WORDS} 2", raw)
                self.assertNotIn("held", raw)
            self.assertEqual(self.seen(self.dm, path=path),
                             ["e1", "e2", "e3", "e4"] if "own=*" in path else ["e2", "e3", "e4"], path)
        night = self.get("/api/events?limit=1", token=self.dm).body[0]["sessionId"]
        self.assertEqual(self.seen(self.bo, f"&session={night}"), ["e3", "e4"])

    def test_the_limit_does_not_give_them_away(self):
        self.post_ok([line(5, **{"for": "me"})], self.ann)
        self.assertEqual(self.seen(self.bo, path="/api/events?limit=2"), ["e3", "e4"])

    def test_the_dm_is_told_how_many(self):
        got = self.get("/api/events?cursor=", token=self.dm).body
        self.assertEqual(got["held"], {"camp-x": 1})

    def test_the_hero_decides_and_not_the_seat(self):
        self.post("/api/table/leave", {}, token=self.ann)
        again = self.join(self.code, "Ann")
        self.assertEqual(self.seen(again["token"]), ["e3", "e4"])
        at = self.get("/api/events?cursor=", token=again["token"]).body["cursor"]
        table.set_owner(again["profile"]["id"], "ann")
        self.assertEqual(self.seen(again["token"]), ["e1", "e2", "e3", "e4"])
        # A screen that had read the log before claiming starts over.
        got = self.get(f"/api/events?cursor={quote(at)}", token=again["token"]).body
        self.assertEqual((len(got["events"]), got["reset"]), (4, True))

    def test_nobody_decides_for_another_hero(self):
        for ev in (line(8, hero="ann", **{"for": "me"}), line(8, hero="ann", **{"for": "party"}),
                   line(8, hero=None, **{"for": "dm"}), line(8, hero=["bo"], **{"for": "dm"}),
                   line(8, "roll", hero="bo", **{"for": "me"}),
                   line(8, "promise_made", hero="bo", **{"for": "dm"}),
                   line(8, hero="bo", **{"for": "everyone"}), line(8, hero="bo", **{"for": ["me"]}),
                   moved(1, "party"), moved(3, "me"), moved(1, "party", hero=None),
                   dict(moved(1, "all"), characterId="bo"), dict(moved(1, "me"), characterId="bo", payload=[])):
            res = self.post("/api/events", [line(9, hero="bo"), ev], token=self.bo)
            self.assertEqual(res.status, 403, ev)
        # Saying it is Bo's line does not make Ann's line Bo's.
        self.post_ok([moved(1, "party", hero="bo")], self.bo)
        self.assertEqual(self.seen(self.bo), ["e3", "e4"])
        self.assertEqual(self.post("/api/events", [moved(1, "dm")], token=self.dm).status, 403)

    def test_nobody_writes_as_another_hero(self):
        for kind in table.OWN_WORDS:
            res = self.post("/api/events", [line(9, hero="bo"), line(8, kind)], token=self.bo)
            self.assertEqual(res.status, 403, kind)
        self.assertEqual(self.seen(self.dm), ["e2", "e3", "e4"], "nothing of it was written")
        for kind in table.OWN_WORDS:
            for hero, token in (("bo", self.bo), ("ann", self.dm), (None, self.bo), ("new-hero", self.bo)):
                self.post_ok([line(8, kind, hero=hero)], token)
        self.post_ok([line(8, "damage_taken")], self.bo)      # a fight speaks about others
        # Handed over, the hero has another writer.
        table.set_owner(table.whoami(self.bo)["id"], "ann", force=True)
        self.post_ok([line(8, "journal")], self.bo)
        self.assertEqual(self.post("/api/events", [line(8, "journal")], token=self.ann).status, 403)

    def test_an_older_line_can_be_made_private(self):
        self.post_ok([moved(4, "me")], self.ann)
        self.assertEqual(self.seen(self.bo), ["e3"])
        self.assertEqual(self.seen(self.ann), ["e1", "e2", "e3", "e4"])

    def test_health_does_not_count_for_a_player(self):
        self.sandbox.write_record("npcs", "vex", {"id": "vex", "shown": False})
        for token in (self.ann, None, "made-up"):
            got = self.get("/api/health", token=token).body
            self.assertTrue(got["ok"])
            self.assertEqual({"counts", "events"} & set(got), set())
        got = self.get("/api/health", token=self.dm).body
        self.assertEqual((got["counts"]["npcs"], got["events"] > 0), (1, True))
        with mock.patch.object(serve.Handler, "_is_local", lambda self: False):
            self.assertNotIn("dataDir", self.get("/api/health", token=self.ann).body)
        table.close_table()
        self.assertEqual(self.get("/api/health").body["counts"]["npcs"], 1)

    def test_a_notice_names_its_writer_to_nobody_else(self):
        self.post("/api/events", [line(5, **{"for": "dm"})], token=self.ann, headers={"X-Toon-Client": "c-ann"})

        def by(client, **kw):
            asked = f"since=0&client={client}"
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("GET", f"/api/stream?{asked}")
            res = conn.getresponse()
            while not (said := res.fp.readline()).startswith(b"data: "):
                pass
            conn.close()
            feed = self.get(f"/api/changes?{asked}", **kw).body
            return feed["changes"][-1]["by"], json.loads(said[6:])["changes"][-1]["by"]
        self.assertEqual(by("c-ann"), ("c-ann", "c-ann"))
        for token in (self.bo, self.dm, None):
            self.assertEqual(by("c-bo", token=token), (None, None))
            self.assertIsNone(self.get("/api/changes?since=0", token=token).body["changes"][-1]["by"])

    def test_an_only_me_line_is_not_announced(self):
        def news():
            got = self.get("/api/changes?since=0", token=self.bo).body
            return got["rev"], len(got["changes"])
        before = news()
        self.post_ok([line(5, **{"for": "me"}), line(6, "journal", **{"for": "me"})], self.ann)
        self.assertEqual(news(), before)
        self.assertEqual(self.seen(self.ann), ["e1", "e2", "e3", "e4", "e5", "e6"])
        # The DM's Story listens for theirs, and for a change of mind.
        for n, ev in enumerate((line(7, **{"for": "dm"}), moved(3, "me")), 1):
            self.post_ok([ev], self.ann)
            self.assertEqual(news()[0], before[0] + n)

    def test_a_cursor_does_not_measure_the_log(self):
        def at():
            return self.get("/api/events?cursor=", token=self.bo).body["cursor"]
        size = str((self.sandbox.data / "events.jsonl").stat().st_size)
        one, same = at(), at()
        # It is sealed, in hex: one of them may have those digits by chance, but not every one.
        self.assertFalse(all(size in at() for _ in range(6)), "the size of the log can be read")
        self.assertNotEqual(one, same, "a different one would say that something was written")
        self.post_ok([line(5, **{"for": "me"}, note="x" * 5000)], self.ann)
        self.assertEqual(len(at()), len(one))
        got = self.get(f"/api/events?cursor={one}", token=self.bo).body
        self.assertEqual((got["events"], got["reset"]), ([], False))
        # Another seat's is no use, and says nothing about where it was.
        self.assertTrue(self.get(f"/api/events?cursor={one}", token=self.ann).body["reset"])

    def test_a_change_of_mind_reaches_everybody(self):
        def follow(token, at=""):
            got = self.get(f"/api/events?cursor={quote(at)}", token=token).body
            return [e["id"] for e in got["events"]], got["cursor"], got["reset"]
        _, bo, _ = follow(self.bo)
        _, dm, _ = follow(self.dm)
        self.post_ok([moved(1, "party"), moved(3, "me")], self.ann)
        ids, bo, reset = follow(self.bo, bo)
        self.assertEqual((ids, reset), (["e1", "e4"], True))
        self.assertEqual(follow(self.dm, dm)[::2], (["e1", "e2", "e4"], True))
        self.assertEqual(follow(self.bo, bo)[::2], ([], False))
        mine = {e["id"]: e.get("for") for e in self.get("/api/events", token=self.ann).body}
        self.assertEqual(mine, {"e1": "party", "e2": "dm", "e3": "me", "e4": None})
        self.post_ok([moved(1, "me")], self.ann)
        self.assertEqual(self.seen(self.bo), ["e4"])
        # The log set aside at 100 MB still says so.
        log = self.sandbox.data / "events.jsonl"
        log.rename(self.sandbox.data / "events-20261224-000000.jsonl")
        self.assertEqual(self.seen(self.bo), ["e4"])

    def test_a_word_nobody_knows_is_the_narrowest(self):
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(line(7, **{"for": "Party"})) + "\n")
        self.assertNotIn("e7", self.seen(self.bo))
        self.assertNotIn("e7", self.seen(self.dm))
        self.assertIn("e7", self.seen(self.ann))

    def test_with_no_table_a_hero_asks_for_their_own(self):
        self.post("/api/events", [line(6, hero="bo", **{"for": "me"})], token=self.bo)
        table.close_table()
        self.assertEqual(self.seen(), ["e2", "e3", "e4"])           # a DM's screen
        self.assertEqual(self.seen(extra="&own=ann"), ["e1", "e2", "e3", "e4"])
        self.assertEqual(self.seen(extra="&own=bo"), ["e2", "e3", "e4", "e6"])
        self.assertEqual(self.get("/api/events?cursor=").body["held"], {"camp-x": 2})

    def test_a_backup_holds_them_and_restores_once(self):
        self.post_ok([moved(3, "me")], self.ann)
        whole = self.get("/api/events?limit=0&own=*", token=self.dm).body
        self.assertEqual([e["id"] for e in whole], ["e1", "e2", "e3", "e4", "m"])
        self.assertEqual(whole[2]["for"], "party", "as it was written")
        table.close_table()
        self.assertEqual(self.post("/api/events/restore", whole).body["added"], 0)
        (self.sandbox.data / "events.jsonl").unlink()
        self.assertEqual(self.post("/api/events/restore", whole).body["added"], 5)
        self.assertEqual(self.get("/api/events?limit=0&own=*").body, whole)
        self.assertEqual(self.seen(), ["e2", "e4"])

    def test_the_browser_has_the_same_rule(self):
        db = (ROOT / "app/core/db.js").read_text(encoding="utf-8")
        events = (ROOT / "app/core/events.js").read_text(encoding="utf-8")
        said = re.search(r"HAS_READERS = \[(.*?)\]", db).group(1)
        self.assertEqual(set(re.findall(r"'(\w+)'", said)), set(table.HAS_READERS))
        self.assertIn(f"READERS_CHANGED = '{table.READERS_CHANGED}'", db)
        said = re.search(r"READERS = \[\[(.*?)\]\];", events).group(1)
        self.assertEqual(set(re.findall(r"'(me|dm|party)'", said)), set(table.READERS))


if __name__ == "__main__":
    unittest.main()
