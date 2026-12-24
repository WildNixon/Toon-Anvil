"""Telling somebody a secret, and seeing the game as a player does (3.5 plan,
B4 and B5). First by hand, on every route there is; then on the screens."""
from __future__ import annotations

import json
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import serve, table
from tests.test_link import hero
from tests.test_private import Seated, line
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SECRET = "The bell is hollow"


def part(pid, text, who="dm", **more):
    return {"id": pid, "text": text, "who": who, **more}


def page(pid="pg-x", shown=False, parts=None, **more):
    return {"id": pid, "campaignId": "camp-x", "kind": "lore", "name": "The Bell", "shown": shown,
            "parts": parts or [part("pt-a", SECRET)], **more}


def told(i, who, pid="pg-x", ptid="pt-a", **more):
    return {"id": f"n{i}", "ts": f"2026-12-24T12:00:{i:02d}.000Z", "type": "note_shown", "cat": "world",
            "characterId": None, "campaignId": "camp-x", "v": 2, "summary": "From the DM: The Bell",
            "for": who, "payload": {"pageId": pid, "partId": ptid, "name": "The Bell"}, **more}


class Table(Seated):
    def file(self, kind="pages", rec=None, **more):
        rec = rec or page(**more)
        self.assertEqual(self.put(f"/api/{kind}/{rec['id']}", rec, token=self.dm).status, 200)

    def log(self, *events, token=None):
        res = self.post("/api/events", list(events), token=token or self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def notes(self, token, q="limit=0"):
        got = self.get(f"/api/events?{q}", token=token).body
        return [e for e in (got["events"] if isinstance(got, dict) else got) if e["type"] == "note_shown"]


class WhoIsTold(Table):
    def tell(self, who, i=1, **more):
        self.file(shown=who if isinstance(who, list) else True, parts=[part("pt-a", SECRET, who)], **more)
        self.log(told(i, who))

    def test_a_page_opened_for_one_hero_is_not_there_for_the_other(self):
        self.tell(["ann"])
        self.assertEqual(self.get("/api/pages", token=self.ann).body, [
            {"id": "pg-x", "campaignId": "camp-x", "kind": "lore", "name": "The Bell", "shown": True,
             "parts": [part("pt-a", SECRET, ["ann"])]}])
        missing = self.get("/api/pages/pg-none", token=self.bo).raw
        for token in (self.bo, None):
            self.assertEqual(self.get("/api/pages", token=token).body, [])
            self.assertEqual(self.get("/api/pages?light=1", token=token).body, [])
            self.assertEqual(self.get("/api/pages/pg-x", token=token).raw, missing)
        for odd in ([], [["ann"]], {"ann": 1}, "ann", ["zed"]):
            self.file(shown=odd, parts=[part("pt-a", SECRET, "party")])
            self.assertEqual(self.get("/api/pages", token=self.ann).body, [], odd)

    def everything(self, token):
        paths = ["/api/events", "/api/events?limit=1", "/api/events?type=note_shown", "/api/health", "/api/table",
                 *(f"/api/{k}" for k in sorted(serve.KINDS)), "/api/pages?light=1", "/api/pages/pg-x", "/api/pages/pg-y"]
        out = {p: self.get(p, token=token).raw for p in paths}
        out.pop("/api/health")
        out["cursor"] = {k: v for k, v in self.get("/api/events?cursor=", token=token).body.items() if k != "cursor"}
        return out

    def notices(self, token, since):
        got = self.get(f"/api/changes?since={since}", token=token).body
        return got["rev"] - since, [{k: v for k, v in c.items() if k not in ("rev", "at")} for c in got["changes"]]

    def test_nobody_else_learns_of_it_by_any_route(self):
        """What Bo gets when Ann is told is what he gets when the DM fixes a comma."""
        open_ = [part("pt-o", "For all", "party"), part("pt-a", SECRET)]
        for i, (shown, now) in enumerate(((False, ["ann"]), (True, True)), 2):
            with self.subTest(shown=shown):
                self.file(shown=shown, parts=open_)
                self.log(line(1, "roll"))
                before = self.everything(self.bo)
                cursor = self.get("/api/events?cursor=", token=self.bo).body["cursor"]
                at = serve._rev
                self.file(shown=shown, parts=[open_[0], part("pt-a", SECRET + ".")])
                usual = self.notices(self.bo, at)
                at = serve._rev
                self.file(shown=now, parts=[open_[0], part("pt-a", SECRET, ["ann"], names={"ann": "Ann"})])
                self.log(told(i, ["ann"]))
                self.assertEqual(self.notices(self.bo, at), usual)
                self.assertEqual(self.everything(self.bo), before)
                after = self.get(f"/api/events?cursor={cursor}", token=self.bo).body
                self.assertEqual((after["events"], after["reset"]), ([], False))
                self.assertEqual(len(self.notes(self.ann)), 1)
                self.assertIn(SECRET.encode(), self.get("/api/pages", token=self.ann).raw)

    def test_the_line_is_for_whom_it_told_and_does_not_name_the_rest(self):
        self.tell(["ann", "zed"])
        self.assertEqual([e["for"] for e in self.notes(self.ann)], [["ann"]])
        self.assertNotIn(b"zed", self.get("/api/events", token=self.ann).raw)
        self.assertEqual([e["for"] for e in self.notes(self.dm)], [["ann", "zed"]])
        self.assertEqual((self.notes(self.bo), self.notes(None)), ([], []))
        self.tell("party", 2)
        for token in (self.ann, self.bo):
            self.assertEqual([(e["id"], e["for"]) for e in self.notes(token)], [("n2", "party")], "told twice, said once")
        self.assertEqual(self.notes(None), [])

    def test_taken_back_the_line_is_gone_and_told_again_it_is_there(self):
        self.tell(["ann"])
        for q in ("limit=0", "limit=1", "cursor="):
            self.assertEqual(len(self.notes(self.ann, q)), 1)
        cursor = self.get("/api/events?cursor=", token=self.ann).body["cursor"]
        self.assertFalse(self.get(f"/api/events?cursor={cursor}", token=self.ann).body["reset"])
        self.file()
        for q in ("limit=0", "cursor="):
            for token in (self.ann, self.dm):
                self.assertEqual(self.notes(token, q), [])
        self.assertTrue(self.get(f"/api/events?cursor={cursor}", token=self.ann).body["reset"], "forget what was read")
        self.tell(["ann"], 3)
        self.assertEqual([e["id"] for e in self.notes(self.ann)], ["n3"])
        self.delete("/api/pages/pg-x", token=self.dm)
        self.assertEqual(self.notes(self.ann), [])
        self.assertEqual(len(self.notes(self.dm, "limit=0&own=*")), 2, "a backup has them as written")
        self.assertNotIn("", self.get("/api/events?cursor=", token=self.dm).body["held"], "and it is nobody's private line")
        self.assertEqual(self.get("/api/events?cursor=", token=self.dm).body["held"], {})

    def test_a_hero_takes_what_they_were_told_along(self):
        self.tell(["ann"])
        bo = next(p["id"] for p in table.read()["profiles"].values() if p["name"] == "Bo")
        cursor = self.get("/api/events?cursor=", token=self.bo).body["cursor"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "ann", "profileId": bo}, token=self.dm).status, 200)
        self.assertEqual((self.notes(self.ann), self.get("/api/pages", token=self.ann).body), ([], []))
        self.assertEqual(len(self.notes(self.bo)), 1)
        self.assertEqual(len(self.notes(self.bo, f"cursor={cursor}")), 1)
        self.assertEqual(self.get("/api/pages", token=self.bo).body[0]["parts"][0]["text"], SECRET)

    def test_only_the_dm_says_so(self):
        self.assertEqual(self.post("/api/events", [told(1, "party")], token=self.ann).status, 403)
        for who in (None, [], "me", "dm", [1], {"ann": 1}):
            self.assertEqual(self.post("/api/events", [told(1, who)], token=self.dm).status, 403, who)

    def test_a_player_gets_no_more_of_the_line_than_it_says(self):
        self.file(shown=True, parts=[part("pt-a", SECRET, "party")])
        ev = told(1, "party")
        ev["payload"]["also"] = "SECRETALSO"
        self.log(ev)
        self.assertNotIn(b"SECRETALSO", self.get("/api/events", token=self.ann).raw)


class SeeItAs(Table):
    """What the DM is shown is what that seat is given, byte for byte."""

    def setUp(self):
        super().setUp()
        # A phone is not the DM's computer, and both sides of this are asked as phones.
        away = mock.patch.object(serve.Handler, "_is_local", lambda _self: False)
        away.start()
        self.addCleanup(away.stop)
        for hid in ("ann", "bo", "cy"):
            self.sandbox.write_record("characters", hid, hero(hid, hid.title()))
        self.ids = {k: [] for k in serve.KINDS}
        self.fill("campaigns", {**CAMPAIGN, "id": "camp-x", "lore": [{"title": "x", "text": SECRET}], "mapId": "m1",
                                "factions": [{"id": "f1", "name": "Veil", "agenda": SECRET, "public": True},
                                             {"id": "f2", "name": SECRET}],
                                "clocks": [{"id": "k1", "label": SECRET, "size": 4, "filled": 1}],
                                "encounterTemplates": [{"id": "t", "name": SECRET}]})
        self.fill("npcs", {"id": "n1", "name": "Ilse", "shown": True, "notes": [SECRET]}, {"id": "n2", "name": SECRET, "shown": False})
        self.fill("pages", page("p1", True, [part("a", "All", "party"), part("b", "ANNONLY", ["ann"]), part("c", SECRET)]),
                  page("p2", ["ann"], [part("a", "ANNONLY", ["ann"])]), page("p3", ["bo"], [part("a", "BOONLY", ["bo"])]), page("p4"))
        pins = [{"id": "x", "x": .1, "y": .1, "revealed": True, "note": SECRET, "linkKind": "page", "linkId": "p2"},
                {"id": "y", "x": .1, "y": .1, "tell": SECRET}]
        png = "data:image/png;base64,iVBORw0KGgo="
        self.fill("maps", {"id": "m1", "name": "Marsh", "image": png, "pins": pins, "campaignId": "camp-x"},
                  {"id": "m2", "name": SECRET, "image": png, "shown": False, "pins": []})
        self.fill("encounters", {"id": "current", "started": True, "round": 1, "combatants": [
            {"id": "g", "name": "Gob", "kind": "monster", "hp": 3, "hpMax": 9, "xp": 50}]})
        for kind in ("shops", "homebrew", "custom-monsters", "custom-items", "custom-spells", "profiles"):
            self.fill(kind, {"id": f"{kind}-1", "name": f"A {kind}"})
        self.ids["characters"] = ["ann", "bo", "cy"]
        self.log(told(1, ["ann"], "p2", "a"), told(2, "party", "p1", "a"), told(3, ["bo"], "p3", "a"),
                 {"id": "w1", "ts": "2026-12-24T12:01:00.000Z", "type": "section_filed", "payload": {"title": SECRET}})
        self.log(line(1, **{"for": "dm"}), line(2, "roll"), token=self.ann)
        self.log(line(3, hero="bo", **{"for": "dm"}), token=self.bo)
        self.post("/api/table/grant", {"characterId": "bo", "toLevel": 5}, token=self.dm)

    def fill(self, kind, *records):
        for r in records:
            self.sandbox.write_record(kind, r["id"], {"updatedAt": "2026-12-24T09:00:00+00:00", **r})
            self.ids[kind].append(r["id"])

    def routes(self):
        for kind in sorted(serve.KINDS):
            self.assertTrue(self.ids[kind], f"put a record of {kind} in this test")
            yield f"/api/{kind}"
            yield from (f"/api/{kind}/{i}" for i in [*self.ids[kind], "nobody"])
        yield from ("/api/pages?light=1", "/api/maps?light=1", "/api/maps/m1/picture", "/api/maps/m2/picture",
                    "/api/table", "/api/copies", "/api/library", "/api/shelf", "/library/corpus/x.json", "/drop/inbox/x.md",
                    "/api/samples", "/api/events", "/api/events?limit=2", "/api/events?type=note_shown", "/api/events?own=*",
                    "/api/events?own=bo", "/api/changes?since=0")

    def test_every_route_answers_as_it_answers_the_seat(self):
        """`every record kind` comes from the server's own list of them."""
        for name, token, as_ in (("Ann", self.ann, "ann"), ("Bo", self.bo, "bo"), ("Ann, by her seat", self.ann, "p-ann")):
            for path in self.routes():
                with self.subTest(name, path=path):
                    real = self.get(path, token=token)
                    seen = self.get(f"{path}{'&' if '?' in path else '?'}as={as_}", token=self.dm)
                    self.assertEqual((seen.status, seen.raw), (real.status, real.raw))
                    self.assertEqual(seen.headers.get("ETag"), real.headers.get("ETag"))
                    self.assertNotIn(SECRET.encode(), seen.raw)
            real, seen = (self.get(f"/api/events?cursor={q}", token=t).body for q, t in (("", token), (f"&as={as_}", self.dm)))
            self.assertEqual({**real, "cursor": 0}, {**seen, "cursor": 0})
        dm = self.get("/api/pages", token=self.dm).raw
        self.assertIn(SECRET.encode(), dm, "and the next answer is the DM's own again")
        self.assertNotEqual(self.get("/api/pages?as=ann", token=self.dm).raw, self.get("/api/pages?as=bo", token=self.dm).raw)

    def test_a_line_that_is_only_theirs_is_nowhere_and_nothing_says_so(self):
        asks = ("/api/events", "/api/events?limit=1", "/api/events?type=journal", "/api/events?own=ann", "/api/events?own=*",
                "/api/events?character=ann", "/api/events?cursor=")
        see = lambda: [{k: v for k, v in (b if isinstance(b, dict) else {"events": b}).items() if k != "cursor"}  # noqa: E731
                       for b in (self.get(f"{p}{'&' if '?' in p else '?'}as=ann", token=self.dm).body for p in asks)]
        before, rev = see(), serve._rev
        cursor = self.get("/api/events?cursor=&as=ann", token=self.dm).body["cursor"]
        self.log(line(7, "journal", summary="MINEALONE", payload={"text": "MINEALONE"}, **{"for": "me"}), token=self.ann)
        self.assertIn(b"MINEALONE", self.get("/api/events", token=self.ann).raw)
        self.assertEqual((see(), serve._rev), (before, rev))
        more = self.get(f"/api/events?cursor={cursor}&as=ann", token=self.dm).body
        self.assertEqual((more["events"], more["reset"], "held" in more), ([], False, False))
        # A line that was the DM's to read and is not any more goes as well.
        self.log({"id": "m", "ts": "2026-12-24T13:00:00.000Z", "type": "readers_changed", "characterId": "ann",
                  "payload": {"id": "e1", "ts": line(1)["ts"], "for": "me"}}, token=self.ann)
        self.assertNotIn("e1", [e["id"] for e in self.get("/api/events?as=ann", token=self.dm).body])
        self.assertIn("e1", [e["id"] for e in self.get("/api/events", token=self.ann).body])

    def test_only_the_dm_may_ask(self):
        for token, who in ((self.ann, "bo"), (self.ann, "ann"), (None, "ann")):
            for path in ("/api/pages", "/api/events", "/api/table", "/api/health", "/api/maps/m1/picture"):
                res = self.get(f"{path}?as={who}", token=token)
                self.assertEqual(res.status, 403, path)
                self.assertNotIn(b"ANNONLY", res.raw)
        for who in ("p-dm", "nobody", "", "../table", "%00"):
            self.assertEqual(self.get(f"/api/pages?as={who}", token=self.dm).status, 404, who)

    def test_nothing_can_be_written(self):
        before = {p: p.read_bytes() for p in self.sandbox.data.rglob("*") if p.is_file()}
        rev = serve._rev
        for method, path in (("PUT", "/api/pages/p1"), ("PUT", "/api/characters/ann"), ("DELETE", "/api/pages/p1"),
                             ("POST", "/api/events"), ("POST", "/api/table/close"), ("POST", "/api/table/claim")):
            for token in (self.dm, self.ann, None):
                res = self.request(method, f"{path}?as=ann", {"id": "e", "type": "roll"}, token=token)
                self.assertEqual(res.status, 403, (method, path))
        self.assertEqual({p: p.read_bytes() for p in self.sandbox.data.rglob("*") if p.is_file()}, before)
        self.assertEqual(serve._rev, rev)

    def test_the_connection_is_the_dms_again_after_it(self):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        raws = []
        for path in ("/api/pages?as=bo", "/api/pages"):
            conn.request("GET", path, headers={"X-Toon-Token": self.dm})
            raws.append(conn.getresponse().read())
        self.assertNotIn(SECRET.encode(), raws[0])
        self.assertIn(SECRET.encode(), raws[1])

    def test_a_hero_nobody_plays_yet(self):
        got = self.get("/api/table?as=cy", token=self.dm).body
        self.assertEqual((got["me"]["characterIds"], got["me"]["role"], got["playerCount"]), (["cy"], "player", 3))
        self.assertNotIn("code", got)
        real = self.sit("Cy", "cy")
        for kind in sorted(serve.KINDS):
            self.assertEqual(self.get(f"/api/{kind}?as=cy", token=self.dm).raw, self.get(f"/api/{kind}", token=real).raw)



class SeeItAtHome(Table):
    def test_the_dm_prepares_alone(self):
        self.sandbox.write_record("characters", "ann", hero("ann", "Ann"))
        self.file(shown=["ann"], parts=[part("a", "ANNONLY", ["ann"]), part("b", SECRET)])
        seat = self.get("/api/pages", token=self.ann).raw
        table.close_table()
        self.assertEqual(self.get("/api/pages?as=ann").raw, seat)
        got = self.get("/api/table?as=ann").body
        self.assertEqual((got["open"], got["started"], got["me"]["name"]), (True, True, "Ann"))
        self.assertFalse(self.get("/api/table").body["open"])
        self.assertEqual(self.get("/api/copies?as=ann").status, 403)
        with mock.patch.object(serve.Handler, "_is_local", lambda _self: False):
            self.assertEqual(self.get("/api/pages?as=ann").status, 403, "a phone on the wifi")


del Table, Seated          # so that nothing of theirs runs twice
