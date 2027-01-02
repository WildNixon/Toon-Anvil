"""Telling somebody a secret, and seeing the game as a player does (3.5 plan,
B4 and B5). First by hand, on every route there is; then on the screens."""
from __future__ import annotations

import json
import os
import re
import time
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import serve, table
from tests.test_handouts import data_url, png
from tests.test_link import hero
from tests.test_private import Seated, line
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SECRET = "The bell is hollow"
PNG = "data:image/png;base64,iVBORw0KGgo="


def part(pid, text, who="dm", **more):
    return {"id": pid, "text": text, "who": who, **more}


def page(pid="pg-x", shown=False, parts=None, **more):
    return {"id": pid, "campaignId": "camp-x", "kind": "lore", "name": "The Bell", "shown": shown,
            "parts": parts or [part("pt-a", SECRET)], **more}


def told(i, who, pid="pg-x", ptid="pt-a", **more):
    return {"id": f"n{i}", "ts": f"2026-12-24T12:00:{i:02d}.000Z", "type": "note_shown", "cat": "world",
            "characterId": None, "campaignId": "camp-x", "v": 2, "summary": "From the DM: The Bell",
            "for": who, "payload": {"pageId": pid, "what": [ptid], "name": "The Bell"}, **more}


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
        self.file("characters", {"id": "ann", "name": "Ann"})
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
        self.assertEqual([set(e["payload"]) for e in self.notes(self.ann)], [{"pageId", "name"}], "nor which things on the page")


class SeeItAs(Table):
    """What the DM is shown is what that seat is given, byte for byte."""

    def setUp(self):
        super().setUp()
        # A phone is not the DM's computer, and both sides of this are asked as phones.
        # The phones are away. A look keeps the rule as it is, at the DM's own computer.
        real = serve.Handler._is_local
        away = mock.patch.object(serve.Handler, "_is_local", lambda h: bool(h._as) and real(h))
        away.start()
        self.addCleanup(away.stop)
        for hid in ("ann", "bo", "cy"):
            self.sandbox.write_record("characters", hid, hero(hid, hid.title()))
        self.ids = {k: [] for k in serve.KINDS}
        self.fill("campaigns", {**CAMPAIGN, "id": "camp-x", "lore": [{"title": "x", "text": SECRET}], "mapId": "m1",
                                "factions": [{"id": "f1", "name": "Veil", "agenda": SECRET, "public": True},
                                             {"id": "f2", "name": SECRET}],
                                "clocks": [{"id": "k1", "label": SECRET, "size": 4, "filled": 1}],
                                "nextSession": {"id": "ns-1", "at": "2027-01-08T18:00:00.000Z", "note": SECRET},
                                "encounterTemplates": [{"id": "t", "name": SECRET}]})
        self.fill("npcs", {"id": "n1", "name": "Ilse", "shown": True, "notes": [SECRET]}, {"id": "n2", "name": SECRET, "shown": False})
        self.fill("pages", page("p1", True, [part("a", "All", "party"), part("b", "ANNONLY", ["ann"]), part("c", SECRET)]),
                  page("p2", ["ann"], [part("a", "ANNONLY", ["ann"])]), page("p3", ["bo"], [part("a", "BOONLY", ["bo"])]), page("p4"),
                  # A handout for Ann, with its picture; one for both, whose picture is Bo's; one nobody has yet.
                  page("h1", ["ann"], [part("a", "ANNONLY", ["ann"]), part("b", SECRET)], kind="handout", picture=PNG, pictureWho=["ann"],
                       names={"ann": SECRET}, tonight=True, given={"id": "gv-1", "at": "2026-12-24T12:00:00.000Z", "who": ["ann"]}),
                  page("h2", True, [part("a", "All", "party", names={"bo": SECRET})], kind="handout", picture=PNG, pictureWho=["bo"],
                       given={"id": "gv-2", "at": "2026-12-24T12:00:00.000Z", "who": "party"}, source=SECRET),
                  page("h3", kind="handout", picture=PNG, pictureWho="party", tonight=True, name=SECRET),
                  page("q1", ["ann"], [part("a", "ANNONLY", "party")], kind="quest", state="open", told=["reward", "state", "giver"],
                       reward="50 gp", giverId="n1", steps=[{"id": "s1", "text": "Go", "shown": True}, {"id": "s2", "text": SECRET}]),
                  page("q2", True, [part("a", SECRET)], kind="quest", state="open", reward=SECRET, told=[], giverId="n2",
                       steps=[{"id": "s1", "text": "Go", "done": True, "shown": True}]))
        table._given["gv-1"] = table._given["gv-2"] = 100.0
        clock = mock.patch.object(table, "time", mock.Mock(wraps=time, monotonic=lambda: 107.0))
        clock.start()
        self.addCleanup(clock.stop)
        self.addCleanup(table._given.clear)
        pins = [{"id": "x", "x": .1, "y": .1, "revealed": True, "note": SECRET, "linkKind": "page", "linkId": "p2"},
                {"id": "y", "x": .1, "y": .1, "tell": SECRET}]
        png = "data:image/png;base64,iVBORw0KGgo="
        self.fill("maps", {"id": "m1", "name": "Marsh", "image": png, "pins": pins, "campaignId": "camp-x"},
                  {"id": "m2", "name": SECRET, "image": png, "shown": False, "pins": []})
        self.fill("encounters", {"id": "current", "started": True, "round": 1, "combatants": [
            {"id": "g", "name": "Gob", "kind": "monster", "hp": 3, "hpMax": 9, "xp": 50}]})
        self.fill("preps", {"id": "prep-1", "campaignId": "camp-x", "n": 1, "shown": True, "lines": [{"id": "l", "step": "clues", "text": SECRET}]})
        for tid, a, b in (("tr-1", "ann", "cy"), ("tr-2", "cy", "zed")):
            self.fill("trades", {"id": tid, "state": "open", "sides": [{"hero": h, "name": h, "items": [], "coins": {}} for h in (a, b)],
                                 "log": [{"what": SECRET}]})
        self.fill("chests", {"id": "camp-x", "inventory": [], "currency": {"gp": 3}})
        self.fill("drawer", {"id": "mk-1", "campaignId": "camp-x", "state": "veiled", "to": "ann", "shopId": None, "veil": SECRET, "day": 1,
                             "thing": {"name": SECRET, "kind": "magic", "text": SECRET}, "cover": {"name": SECRET, "text": SECRET}})
        self.fill("scenes", {"id": "scn-1", "campaignId": "camp-x", "title": "At the mill", "state": "live", "cast": ["n1", "n2"], "speaker": "n1", "interest": 3,
                             "objections": [{"id": "o1", "text": SECRET, "tags": [], "shown": False}], "people": {"n1": {"name": SECRET, "reply": SECRET}},
                             "tokens": [{"id": "t1", "heroId": h, "kind": "prep", "text": f"{h.upper()}ONLY"} for h in ("ann", "bo")]},
                  {"id": "scn-2", "campaignId": "camp-x", "title": SECRET, "state": "ready", "cast": ["n1"]})
        self.fill("rules-dm", {"id": "camp-x", "hidden": {"set": {}, "own": [{"id": "own-aaaa", "name": SECRET}]}, "counts": {"own-aaaa": {"table": 2}}})
        self.fill("rule-counts", {"id": "camp-x", "counts": {"own-aaaa": {"table": 2}}})
        self.fill("realms", {"id": "realm-1", "name": SECRET, "shown": True, "year": SECRET, "sources": [{"id": "own", "kind": "own", "name": SECRET, "on": True}],
                             "facts": [{"id": "f1", "kind": "place", "name": SECRET, "says": [{"from": "own", "text": SECRET}]}]})
        for kind in ("shops", "homebrew", "custom-monsters", "custom-items", "custom-spells", "profiles"):
            self.fill(kind, {"id": f"{kind}-1", "name": f"A {kind}"})
        self.ids["characters"] = ["ann", "bo", "cy"]
        self.log(told(1, ["ann"], "p2", "a"), told(2, "party", "p1", "a"), told(3, ["bo"], "p3", "a"),
                 {"id": "w1", "ts": "2026-12-24T12:01:00.000Z", "type": "section_filed", "payload": {"title": SECRET}})
        self.log(line(1, **{"for": "dm"}), line(2, "roll"), token=self.ann)
        self.log(line(3, hero="bo", **{"for": "dm"}), token=self.bo)
        self.log(told(4, ["ann"], "q1", "page", summary="From the DM"), told(5, ["bo"], "h2", "picture"),
                 told(6, "party", "h2", "a"), told(7, ["ann"], "h3", "picture"))
        for who, token in (("ann", self.ann), ("bo", self.bo)):
            self.log({"id": f"sa-{who}", "ts": "2026-12-24T12:02:00.000Z", "type": "session_answer", "characterId": who, "campaignId": "camp-x",
                      "payload": {"nextId": "ns-1", "answer": "yes", "word": f"{who.upper()}ONLY is late"}}, token=token)
            self.log({"id": f"sg-{who}", "ts": "2026-12-24T12:03:00.000Z", "type": "suggestion", "characterId": who,
                      "campaignId": "camp-x", "payload": {"text": f"{who.upper()}ONLY thinks"}}, token=token)
        self.log({"id": "an-1", "ts": "2026-12-24T12:04:00.000Z", "type": "suggestion_answered", "characterId": "ann",
                  "payload": {"id": "sg-ann", "ts": "2026-12-24T12:03:00.000Z", "as": "kept"}})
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
        yield from (f"/api/pages/{i}/picture" for i in [*self.ids["pages"], "nobody"])
        yield from (f"/api/pages?kind={k}" for k in (*table.PAGE_KINDS, "x"))
        yield from ("/api/pages?tonight=1", "/api/pages?whole=1", "/api/maps?whole=1", "/api/pages?light=1&kind=quest",
                    "/api/events?type=session_answer", "/api/events?type=suggestion", "/api/events?type=suggestion,suggestion_answered")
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
                    self.assertNotIn(b"BOONLY" if token == self.ann else b"ANNONLY", seen.raw)
            real, seen = (self.get(f"/api/events?cursor={q}", token=t).body for q, t in (("", token), (f"&as={as_}", self.dm)))
            self.assertEqual({**real, "cursor": 0}, {**seen, "cursor": 0})
        dm = self.get("/api/pages", token=self.dm).raw
        self.assertIn(SECRET.encode(), dm, "and the next answer is the DM's own again")
        self.assertNotEqual(self.get("/api/pages?as=ann", token=self.dm).raw, self.get("/api/pages?as=bo", token=self.dm).raw)

    def test_what_the_look_is_sent_of_the_new_kinds(self):
        """The same as the seat is not enough when both are nothing."""
        ann, bo = ({p["id"]: p for p in self.get(f"/api/pages?as={h}", token=self.dm).body} for h in ("ann", "bo"))
        self.assertEqual((sorted(ann), sorted(bo)), (["h1", "h2", "p1", "p2", "q1", "q2"], ["h2", "p1", "p3", "q2"]))
        self.assertEqual((ann["h1"]["given"]["ago"], "picture" in ann["h2"], "picture" in bo["h2"]), (7, False, True))
        self.assertEqual((ann["q1"]["reward"], ann["q1"]["giverId"], [s["id"] for s in ann["q1"]["steps"]]), ("50 gp", "n1", ["s1"]))
        self.assertEqual([k for k in ("reward", "giverId", "state") if k in ann["q2"]], [])
        for page_ in (*ann.values(), *bo.values()):
            self.assertEqual({"names", "tonight", "pictureWho", "source", "told"} & set(page_), set(), page_["id"])
        got = {q: self.get(f"/api/pages/{q}/picture?as=bo", token=self.dm).status for q in ("h1", "h2", "h3")}
        self.assertEqual(got, {"h1": 404, "h2": 200, "h3": 404})
        said = lambda h: [(e["type"], e["characterId"]) for e in self.get(     # noqa: E731
            f"/api/events?type=suggestion,suggestion_answered&as={h}", token=self.dm).body]
        self.assertEqual((said("ann"), said("bo")), ([("suggestion", "ann"), ("suggestion_answered", "ann")], [("suggestion", "bo")]))
        notes = lambda h: {(e["payload"]["pageId"], *e["for"]) if isinstance(e["for"], list) else e["payload"]["pageId"]     # noqa: E731
                           for e in self.get(f"/api/events?type=note_shown&as={h}", token=self.dm).body}
        self.assertEqual((notes("ann"), notes("bo")), ({("p2", "ann"), "p1", ("q1", "ann"), "h2"}, {("p3", "bo"), "p1", ("h2", "bo"), "h2"}))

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

    def test_a_refusal_does_not_break_the_line_off(self):
        # With the body unread the line is broken off, and Windows loses the answer with it.
        import socket
        body = b'{"id": "e", "text": "' + b"x" * 5000 + b'"}'
        for path, more, status in (("/api/pages/p1?as=ann", "", b"403"), ("/api/pages/p1", "Origin: http://elsewhere.example\r\n", b"403"),
                                   ("/api/nothing/p1", "Connection: close\r\n", b"404")):
            with socket.create_connection(("127.0.0.1", self.port), timeout=8) as line:
                line.sendall(f"PUT {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n{more}Content-Length: {len(body)}\r\n\r\n".encode())
                for part in (body[:3000], body[3000:]):    # over a slow line; the second fails where it was broken off
                    time.sleep(0.2)
                    line.sendall(part)
                got = b""
                while more_of_it := line.recv(65536):      # an end, and not a ConnectionResetError
                    got += more_of_it
            self.assertEqual(got.split()[1], status, path)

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


class OnTheScreens(Screens):
    """The DM's desk and two phones, on one real server."""

    def setUp(self):
        super().setUp()
        self.keep("characters", hero("ann", "Ann Ashdown"))
        self.host()
        self.kim, self.ann = self.seat("Kim", "kim"), self.seat("Ann", "ann")

    def bell(self, shown=False, parts=None, **more):
        self.keep("pages", page("pg-x", shown, parts, **{"campaignId": "c", **more}))

    def desk(self, mode="dm-book"):
        desk = self.open(mode, role="dm", token=self.dm)
        desk.set_viewport_size({"width": 1280, "height": 900})
        if mode == "dm-book":
            self.press(desk, "Pages 1")
            desk.click(".book-row:has-text('The Bell')")
            self.shows(desk, "Reveal", ".book-pane")
        return desk

    def now(self):
        return self.disk("pages", "pg-x")

    def shot(self, page, name, sizes=((390, 844), (1280, 900))):
        where = os.environ.get("REVEAL_SHOTS")
        if not where:
            return
        was = page.viewport_size
        for scheme in ("light", "dark"):
            page.emulate_media(color_scheme=scheme)
            for w, h in sizes:
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(250)
                page.screenshot(path=f"{where}/{name}-{w}-{scheme}.png")
        page.emulate_media(color_scheme="light")
        page.set_viewport_size(was)

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)

    def test_one_hero_is_told_and_the_other_learns_nothing(self):
        self.bell()
        kim, ann, desk = self.open("table", token=self.kim), self.open("sheet", token=self.ann), self.desk()
        heard = []
        kim.on("response", lambda r: heard.append(r) if "/api/" in r.url and "stream" not in r.url else None)
        desk.click("[aria-label='Reveal text']")
        self.shows(desk, "This page is hidden.", ".reveal-choice")
        desk.get_by_label("Ann Ashdown", exact=True).check()
        self.shot(desk, "book-choose")
        t = time.monotonic()
        self.press(desk, "Reveal to Ann Ashdown")
        self.shows(ann, "It is on Party, in Notes from the DM.", ".card-up")
        self.assertLess(time.monotonic() - t, 2.0, "within two seconds, on another screen than Party")
        if os.environ.get("REVEAL_SHOTS"):
            ann.screenshot(path=os.environ["REVEAL_SHOTS"] + "/phone-notice-390-light.png")
        self.assertNotIn("Bell", " ".join(ann.evaluate("() => window.said")), "a phone on a table is read by others")
        self.shows(desk, "Ann Ashdown can read this now.", ".reveal-done")
        self.shot(desk, "book-told")
        self.assertEqual((self.now()["shown"], self.now()["parts"][0]["who"]), (["ann"], ["ann"]))
        self.assertEqual(desk.locator(".book-pane .book-readers").all_inner_texts(),
                         ["Only Ann Ashdown can see this"] * 3, "no field she reads is called the DM's alone")
        self.came(lambda: [e["for"] for e in self.story("note_shown")], [["ann"]])
        ann.evaluate("() => { location.hash = 'table'; }")
        self.shows(ann, "1 new", "[data-door='notes']")
        ann.click("[data-door='notes']")
        self.shows(ann, "New", ".dm-notes")
        ann.click(".dm-notes summary")
        self.shows(ann, SECRET, ".dm-notes")
        self.fits(ann)
        self.shot(ann, "phone-note")
        ann.evaluate("() => { location.hash = 'chronicle'; }")
        self.shows(ann, "From the DM: The Bell", "main")
        kim.wait_for_timeout(1500)
        self.assertEqual(kim.evaluate("() => window.said"), [])
        self.assertNotIn("new", kim.inner_text("[data-door='notes']"))
        kim.click("[data-door='notes']")
        self.assertNotIn("Notes from the DM", kim.inner_text("main"))
        for r in heard:
            for word in ("pg-x", "Bell", "note_shown", "hollow"):
                self.assertNotIn(word, r.text(), r.url)
        self.assertEqual(desk.crashed + kim.crashed + ann.crashed, [])

    def test_undo_and_hide_again(self):
        self.bell(parts=[part("pt-a", SECRET, tonight=True)])
        ann, desk = self.open("table", token=self.ann), self.desk()
        ann.click("[data-door='notes']")
        desk.click("[aria-label='Reveal text']")
        self.press(desk, "Reveal to everybody")
        self.shows(ann, "Notes from the DM", "main")
        self.press(desk, "Undo")
        self.told(desk, "Taken back. They may have seen it for a moment.")
        self.until(ann, "() => !document.querySelector('main').innerText.includes('Notes from the DM')")
        self.assertEqual((self.now()["shown"], self.now()["parts"][0]["who"], self.now()["parts"][0]["tonight"]),
                         (False, "dm", True), "as it was, on the list for tonight and all")
        self.assertEqual(self.get("/api/events?limit=0", token=self.ann).raw.count(b"note_shown"), 0)
        desk.click("[aria-label='Reveal text']")
        self.press(desk, "Reveal to everybody")
        self.shows(ann, "Notes from the DM", "main")
        desk.wait_for_selector("[aria-label='Hide text again']", timeout=15000)     # the ten seconds are over
        self.assertEqual(desk.locator(".reveal-done").count(), 0)
        # The page's own listener says yes to everything, so the answers are given here.
        desk.evaluate("() => { window.asked = []; window.answer = false; window.confirm = (w) => { asked.push(w); return answer; }; }")
        desk.click("[aria-label='Hide text again']")
        asked = desk.evaluate("() => asked")
        self.assertIn("The players may have read it already.", asked[0])
        self.assertIn("The name of the page stays", asked[0])
        self.assertEqual(self.now()["parts"][0]["who"], "party", "no is no")
        desk.evaluate("() => { answer = true; }")
        desk.click("[aria-label='Hide text again']")
        self.came(lambda: self.now()["parts"][0]["who"], "dm")
        self.until(ann, "(w) => !document.querySelector('main').innerText.includes(w)", SECRET)

    def test_words_not_saved_yet_are_not_told_as_the_old_ones(self):
        self.bell()
        desk = self.desk()
        self.cut(desk)
        desk.get_by_label("Text", exact=True).fill("New words")
        desk.keyboard.press("Tab")
        self.shows(desk, "ot saved", ".book-pane")
        desk.click("[aria-label='Reveal text']")
        self.press(desk, "Reveal to everybody")
        self.told(desk, "What you typed here is not saved yet.")
        self.assertEqual(self.now()["shown"], False)
        self.assertEqual(desk.get_by_label("Text", exact=True).input_value(), "New words")

    def test_one_secret_told_quickly_to_one_hero_and_then_another(self):
        self.bell(parts=[part("pt-a", SECRET, tonight=True)])
        desk = self.open("dm-stage", role="dm", token=self.dm)
        desk.locator("[data-ready] button", has_text="Reveal").first.click()
        desk.evaluate("""() => { for (const who of ['Kim Ironhand', 'Ann Ashdown'])
            document.querySelector(`[data-ready] [aria-label="Only to ${who}"]`).click(); }""")
        self.came(lambda: self.now()["parts"][0]["who"], ["kim", "ann"])
        self.came(lambda: [e["for"] for e in self.story("note_shown")], [["kim"], ["ann"]])
        self.assertEqual(desk.crashed, [])

    def test_two_secrets_revealed_quickly_are_both_told(self):
        self.bell(parts=[part("pt-a", SECRET, tonight=True), part("pt-b", "The rope is cut", tonight=True)])
        desk = self.open("dm-stage", role="dm", token=self.dm)
        self.shows(desk, "The rope is cut", "[data-ready]")
        for n in (0, 1):
            desk.locator("[data-ready] button", has_text="Reveal").nth(n).click()
        desk.route("**/api/pages/**", lambda route: (desk.wait_for_timeout(400), route.continue_()))
        self.assertEqual(desk.evaluate("""() => { const all = [...document.querySelectorAll('[data-ready] button')]
            .filter((b) => b.textContent === 'To everybody'); all.forEach((b) => b.click()); return all.length; }"""), 2)
        self.came(lambda: [p["who"] for p in self.now()["parts"]], ["party", "party"])
        desk.unroute_all(behavior="wait")
        self.assertEqual(desk.crashed, [])

    def test_two_taps_from_the_fight(self):
        self.bell(parts=[part("pt-a", SECRET, tonight=True), part("pt-b", "Not pinned")])
        ann, desk = self.open("table", token=self.ann), self.desk("dm-stage")
        self.shows(desk, "Ready to reveal", "main")
        self.assertNotIn("Not pinned", desk.inner_text("[data-ready]"))
        self.assertEqual(desk.locator("[data-ready] input, [data-ready] select, [data-ready] textarea").count(), 0)
        self.shot(desk, "stage-ready")
        desk.click("[aria-label='Reveal The Bell']")
        self.shot(desk, "stage-choose")
        desk.click("[aria-label='Only to Ann Ashdown']")
        self.told(ann, "The DM has something for you, in Notes from the DM.")
        self.shows(desk, "Ann Ashdown can read this now.", "[data-ready]")
        self.fits(desk)
        # Pinned on another screen: here without a visit.
        self.put("/api/pages/pg-y", page("pg-y", campaignId="c", name="The Weir",
                                                          parts=[part("pt-c", "Rotten", tonight=True)]), token=self.dm)
        self.shows(desk, "The Weir", "[data-ready]")
        desk.evaluate("() => { location.hash = 'dm-deck'; }")
        self.shows(desk, "The Weir", "[data-ready]")
        self.shot(desk, "deck-ready")
        self.assertEqual(desk.crashed, [])

    def test_a_hero_who_left_is_named(self):
        self.bell(shown=["ann", "zed"], parts=[part("pt-a", SECRET, ["ann", "zed"], names={"zed": "Zed Moor"})])
        desk = self.desk()
        self.shows(desk, "Zed Moor (left the campaign)", ".book-pane")
        self.shows(desk, "Ann Ashdown", ".book-pane")

    def test_as_kim(self):
        self.bell(shown=True, parts=[part("pt-a", SECRET, ["kim"]), part("pt-b", "ONLYTHEDM")])
        self.keep("pages", page("pg-h", ["kim"], [part("h", "ONLYTHEDM")], campaignId="c", kind="handout", name="The letter",
                                picture=data_url(png(40, 30)), pictureWho=["kim"]))
        for i, (name, shown) in enumerate((("Lost keeper", ["kim"]), ("Toll at the ford", ["ann"]))):
            self.keep("pages", page(f"pg-q{i}", shown, [part("q", "ONLYTHEDM")], campaignId="c", kind="quest", name=name, state="open"))
        self.post("/api/events", [{"id": "sg", "ts": "2026-12-24T12:03:00.000Z", "type": "suggestion", "characterId": "kim",
                                   "campaignId": "c", "payload": {"text": "Kim suggested this"}}], token=self.kim)
        desk = self.desk("dm-deck")
        kept = desk.evaluate("() => JSON.stringify(Object.entries(localStorage).sort())")
        wrote, asked = [], []
        desk.on("request", lambda r: (asked.append(r.url), wrote.append(r.url) if r.method not in ("GET", "HEAD") else None)
                if r.frame != desk.main_frame else None)
        self.press(desk, "See it as a player")
        self.shows(desk, "You see what Kim sees", ".look-bar")
        self.shows(desk, "Only me", ".look-bar")
        seen = desk.frame_locator(".look-as iframe")
        seen.locator("details:has-text('The Bell') summary").first.click()
        seen.get_by_text(SECRET).first.wait_for()
        self.assertNotIn("ONLYTHEDM", seen.locator("body").inner_text())
        self.shot(desk, "look-as")
        seen.locator("#who").click()
        seen.locator("button:text-is('Try a sandbox')").click()
        seen.get_by_text("You are only looking.").first.wait_for()
        frame = [f for f in desk.frames if f != desk.main_frame][0]
        self.assertEqual(frame.evaluate("""async () => (await fetch('/api/pages/pg-x', { method: 'PUT', body: '{}' })).status"""), 403)
        # What came with handouts, quests and suggestions, as that seat gets it.
        seen.locator("details:has-text('The letter') summary").first.click()
        frame.wait_for_function("() => document.querySelector('.dm-notes .handout-thumb img')?.naturalWidth > 0")
        self.assertIn("Lost keeper", seen.locator(".party-quests").inner_text())
        self.assertNotIn("Toll at the ford", seen.locator("body").inner_text())
        self.assertIn("Kim suggested this", seen.locator(".suggested").inner_text())
        form = seen.locator(".dm-notes .suggest").first
        form.locator("summary").click()
        form.locator("textarea").fill("Not mine to send")
        form.locator("button:text-is('Send to the DM')").click()
        frame.wait_for_function("() => document.body.innerText.includes('You are only looking')")
        self.assertEqual([e["payload"]["text"] for e in self.story("suggestion")], ["Kim suggested this"])
        for mode in ("chronicle", "sheet", "shop"):
            frame.evaluate("(m) => { location.hash = m; }", mode)
            frame.wait_for_selector(f"main [data-rendered='{mode}']")
            frame.wait_for_timeout(300)
        self.assertEqual(wrote, [])
        for url in asked:
            if "/api/" in url and not re.search(r"/api/(changes|stream|health)", url):
                self.assertIn("as=", url)
        desk.select_option(".look-bar select", label="Ann (Ann Ashdown)")
        self.shows(desk, "You see what Ann sees", ".look-bar")
        self.press(desk, "Back to the desk")
        self.assertEqual(desk.locator(".look-as").count(), 0)
        self.assertEqual(desk.evaluate("() => JSON.stringify(Object.entries(localStorage).sort())"), kept, "the desk is as it was")
        self.assertEqual(desk.evaluate("() => [location.hash, document.querySelector('#app').inert]"), ["#dm-screen/campaign/world", False])
        self.assertEqual(desk.crashed, [])


del Screens
del Table, Seated          # so that nothing of theirs runs twice
