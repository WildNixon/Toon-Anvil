"""A check the DM asks for, at the server: who writes its lines and who reads them.

Three kinds of line carry it: check_called, check_answered, check_closed, one
for each hero asked. A DC the DM keeps is never sent: a kept call that holds
one is refused, so there is nothing to hide afterwards. Whether a total passed
is in no line. The tests send what a browser would, and what a player would
forge by hand.

Run: python3 -m unittest tests.test_check_call
"""
from __future__ import annotations

import http.client
import json
import re
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from tests._harness import ROOT, serve, table
from tests.test_private import Seated

CALL, NEXT = "chk-000000000001", "chk-000000000002"
KEPT = re.compile(r"\b87\b")                     # the DC that is kept, in every test of it
OVER = "This check is over."
NO_CHECK = "That is no check anybody can roll."
NO_TOTAL = "A check is a whole number, for the check that was asked."
ONLY_DM = "Only the DM asks for a check."
NOT_YOURS = "Only the player of that hero answers for them."
KEPT_DC = "A DC that is kept is not sent."
SENT = "That one was sent already."
THROWN = "You have sent a total for this already."
DM_HAS = "The DM has a total for this already."
CHECKS = "check_called,check_answered,check_closed"
DM = object()                                    # "as the DM", where None is a phone with no seat


def called(hero="ann", call=CALL, **said):
    payload = {"call": call, "skill": "stealth", "tool": None, "ability": "", "save": None,
               "said": False, "dc": None, "group": False, **said}
    return {"id": f"{call}.{hero}", "type": "check_called", "characterId": hero, "payload": payload}


def answered(hero="ann", call=CALL, i=1, **said):
    payload = {"call": call, "throw": "t-1", "n": 0, "total": 17, "nat": 12, "by": "player", "with": None, **said}
    return {"id": f"ans-{hero}-{i}", "type": "check_answered", "characterId": hero, "payload": payload}


def typed(hero="ann", call=CALL, i=1, **said):
    return answered(hero, call, f"dm-{i}", **{"throw": None, "by": "dm", "nat": None, **said})


def closed(hero="ann", call=CALL):
    return {"id": f"{call}.{hero}.end", "type": "check_closed", "characterId": hero, "payload": {"call": call}}


class Checks(Seated):
    def setUp(self):
        super().setUp()
        self.cy = self.sit("Cy", "cy")
        for hero in ("ann", "bo", "cy", "dee"):          # nobody plays Dee
            self.sandbox.write_record("characters", hero, {"id": hero, "name": hero.title()})

    def send(self, *events, token=None):
        return self.post("/api/events", list(events), token=token or self.dm)

    def taken(self, *events, token=None, written=None):
        res = self.send(*events, token=token)
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(res.body["written"], len(events) if written is None else written, res.raw)
        return res.body

    def refused(self, why, *events, token=None, status=403):
        res = self.send(*events, token=token)
        self.assertEqual((res.status, res.body.get("error")), (status, why), res.raw)
        self.assertNotRegex(res.raw.decode(), r"passed|failed|\bDC \d")
        return res

    def lines(self, token=DM, extra=""):
        """The check lines this reader is given, oldest first. None is a phone with no seat."""
        res = self.get(f"/api/events?type={CHECKS}&limit=0{extra}", token=self.dm if token is DM else token)
        self.assertEqual(res.status, 200, res.raw)
        return res.body

    def ids(self, token=DM, extra=""):
        return [e["id"] for e in self.lines(token, extra)]

    def files(self):
        """Every byte the server keeps, as one text."""
        return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(self.sandbox.data.rglob("*")) if p.is_file())


class AKeptDc(Checks):
    ROUTES = ("/api/events", "/api/events?limit=0", "/api/events?cursor=", "/api/events?own=*", "/api/events?own=ann",
              "/api/events?character=ann", "/api/events?character=ann&type=" + CHECKS, "/api/events?type=" + CHECKS,
              "/api/events?type=" + CHECKS + "&cursor=", "/api/events?type=check_called&own=*&limit=0",
              "/api/changes?since=0", "/api/characters", "/api/characters/ann", "/api/table", "/api/copies", "/api/pages",
              "/api/pages?whole=1", "/api/scenes", "/api/npcs", "/api/campaigns", "/api/encounters", "/api/drawer", "/api/preps")

    def everybody(self):
        seats = [("Ann, who was asked", self.ann, ""), ("Bo", self.bo, ""), ("Cy", self.cy, ""), ("no seat", None, ""),
                 ("the DM as Ann", self.dm, "as=ann"), ("the DM as Bo", self.dm, "as=bo"), ("the DM as everybody", self.dm, "as=p-everybody")]
        for seat, token, look in seats:
            for path in self.ROUTES:
                yield seat, token, path + (("&" if "?" in path else "?") + look if look else "")

    def test_a_kept_call_with_a_dc_is_refused_and_the_dc_is_nowhere(self):
        for said in (False, None, 0, "", "no", "true", 1, [True]):
            with self.subTest(said=said):
                res = self.refused(KEPT_DC, called(dc=87, said=said))
                self.assertNotRegex(res.raw.decode(), KEPT)
        # Together with honest lines: none of them is written.
        self.refused(KEPT_DC, called("bo"), called(dc=87), {"type": "journal", "characterId": "dee", "payload": {"text": "a line"}})
        self.assertEqual(self.get("/api/events?limit=0&own=*", token=self.dm).body, [])
        self.assertNotRegex(self.files(), KEPT)
        # The same check, kept as it should be, and played to its end.
        self.taken(called(), called("bo"))
        self.taken(answered(total=21), token=self.ann)
        self.taken(typed("bo", total=9), closed(), closed("bo"))
        self.assertNotRegex(self.files(), KEPT)
        self.assertNotRegex(self.files(), r"passed|failed|\"dc\": ?\d")
        for seat, token, path in self.everybody():
            with self.subTest(seat=seat, path=path):
                res = self.get(path, token=token)
                self.assertIn(res.status, (200, 401, 403, 404), path)
                self.assertNotRegex(res.raw.decode(), KEPT)
                self.assertNotRegex(res.raw.decode(), r"\"dc\": ?\d|passed|failed")

    def test_a_dc_that_was_said_is_the_asked_players_and_the_dms(self):
        self.taken(called(dc=87, said=True))
        said = re.compile(r"\"dc\": ?87\b")
        found = set()
        for seat, token, path in self.everybody():
            raw = self.get(path, token=token).raw.decode()
            if said.search(raw):
                found.add(seat)
            elif seat not in ("Ann, who was asked", "the DM as Ann"):
                with self.subTest(seat=seat, path=path):
                    self.assertNotRegex(raw, KEPT)
                    self.assertNotIn("check_called", raw)
        self.assertEqual(found, {"Ann, who was asked", "the DM as Ann"})
        self.assertRegex(self.get("/api/events?type=check_called", token=self.dm).raw.decode(), said)

    def test_the_stream_says_it_to_nobody_else(self):
        self.taken(called(dc=87, said=True))
        for seat, token in (("Bo", self.bo), ("no seat", None)):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("GET", "/api/stream?since=0", headers={"X-Toon-Token": token} if token else {})
            res = conn.getresponse()
            self.addCleanup(conn.close)
            got = b""
            for _ in range(40):
                got = res.fp.readline()
                if got.startswith(b"data: "):
                    break
            with self.subTest(seat=seat):
                self.assertTrue(got.startswith(b"data: "))
                self.assertNotRegex(got.decode(), KEPT)
                self.assertNotIn("check", got.decode())


class ALinePutBack(Checks):
    """A backup is put back with the table closed, and nothing asks then what its
    lines hold. So a check is read out as if it had been asked: a second lock."""

    def test_a_kept_dc_in_a_backup_reaches_no_phone(self):
        table.close_table()
        forged = [{**called(dc=87, passed=True), "ts": "2026-12-01T10:00:00.000Z", "summary": "DC 87"},
                  {**called("bo", dc=87, said="yes"), "ts": "2026-12-01T10:00:01.000Z"},
                  {**called("cy", NEXT, dc=87, said=True), "ts": "2026-12-01T10:00:02.000Z"},
                  {**answered(passed=True, verdict="failed"), "ts": "2026-12-01T10:00:03.000Z", "summary": "passed"},
                  {**closed(), "ts": "2026-12-01T10:00:04.000Z", "payload": "DC 87"}]
        self.assertEqual(self.post("/api/events/restore", forged).body["added"], 5)
        self.open()
        self.cy = self.sit("Cy", "cy")
        for token, look in ((self.ann, ""), (self.bo, ""), (None, ""), (self.dm, "&as=ann"), (self.dm, "&as=bo"), (self.dm, "&as=p-everybody")):
            for path in ("/api/events?limit=0&type=" + CHECKS, "/api/events?cursor=&type=" + CHECKS, "/api/events?limit=0&own=*", "/api/events?limit=0"):
                with self.subTest(seat=token == self.ann, path=path + look):
                    raw = self.get(path + look, token=token).raw.decode()
                    self.assertNotRegex(raw, KEPT)
                    self.assertNotRegex(raw, "passed|failed|verdict|summary")
        mine = self.lines(self.ann)
        self.assertEqual([e["payload"] for e in mine], [
            {"call": CALL, "skill": "stealth", "tool": None, "ability": "", "save": None, "said": False, "dc": None, "group": False},
            {"call": CALL, "throw": "t-1", "n": 0, "total": 17, "nat": 12, "by": "player", "with": None}, {}])
        # One that was said is still said, to the hero it was said to.
        self.assertEqual([e["payload"]["dc"] for e in self.lines(self.cy)], [87])
        self.assertEqual([e["payload"]["dc"] for e in self.lines(self.dm)[:3]], [87, 87, 87], "the DM's own backup is the DM's")


    def test_a_hero_that_is_not_a_word_stops_no_check(self):
        """Such a line is nobody's. It was read as if it could be somebody's, and every check after it got no reply."""
        table.close_table()
        odd = [{"id": f"x{i}", "type": kind, "characterId": hero, "ts": f"2026-12-01T10:00:0{i}.000Z", "payload": {"call": CALL}}
               for i, (kind, hero) in enumerate((("check_answered", ["ann"]), ("check_called", {"ann": 1}), ("check_closed", None),
                                                 ("check_answered", 7), ("check_called", [["ann"]])))]
        self.assertEqual(self.post("/api/events/restore", odd).body["added"], 5)
        self.open()
        self.taken(called())
        self.taken(answered(), token=self.ann)
        self.taken(closed())
        self.assertEqual(self.ids(self.ann), [f"{CALL}.ann", "ans-ann-1", f"{CALL}.ann.end"])
        self.assertEqual(self.ids(None), [])

    def test_what_stands_beside_the_payload_reaches_no_phone(self):
        """A line is read out from the fields a check has, each as a check has it: not as all but one."""
        table.close_table()
        at = "2026-12-01T10:00:0%d.000Z"
        forged = [{**called(dc=87, skill="passed, the DC was 87", ability=["DC 87"], group="failed"), "ts": at % 0, "verdict": "passed",
                   "note": "the DC was 87", "summary": "DC 87", "dc": 87, "passed": True, "cat": {"dc": 87}, "sessionId": ["DC 87"], "v": 2},
                  {**answered(total="87 passed", nat={"dc": 87}, throw=["failed"], by="passed"), "ts": at % 1, "verdict": "failed", "margin": 87,
                   "campaignId": "the DC was 87", "fightId": "f 87"},
                  {**closed(), "ts": "the DC was 87", "why": "failed against DC 87", "payload": {"call": CALL, "passed": False}}]
        self.assertEqual(self.post("/api/events/restore", forged).body["added"], 3)
        self.open()
        for path in ("/api/events?limit=0&type=" + CHECKS, "/api/events?cursor=&type=" + CHECKS, "/api/events?limit=0&own=*", "/api/events?limit=0"):
            for token, look in ((self.ann, ""), (self.dm, "&as=ann")):
                with self.subTest(path=path + look):
                    raw = self.get(path + look, token=token).raw.decode()
                    self.assertNotRegex(raw, KEPT)
                    self.assertNotRegex(raw, "passed|failed|verdict|note|margin|why")
        mine = self.lines(self.ann)
        self.assertEqual([sorted(e) for e in mine], [["characterId", "id", "payload", "ts", "type", "v"],
                                                     ["characterId", "id", "payload", "ts", "type"], ["characterId", "id", "payload", "type"]])
        self.assertEqual([e["payload"] for e in mine], [
            {"call": CALL, "skill": None, "tool": None, "ability": "", "save": None, "said": False, "dc": None, "group": False},
            {"call": CALL, "throw": None, "n": 0, "total": None, "nat": None, "by": None, "with": None}, {"call": CALL}])


class WhoReads(Checks):
    def test_their_own_lines_and_nobody_elses(self):
        self.taken(called(said=True, dc=14), called("bo", said=True, dc=14), called("dee"))
        self.taken(answered(), token=self.ann)
        self.taken(answered("bo", total=3), token=self.bo)
        self.taken(typed("dee", total=11), closed("bo"))
        mine = {self.ann: [f"{CALL}.ann", "ans-ann-1"], self.bo: [f"{CALL}.bo", "ans-bo-1", f"{CALL}.bo.end"], self.cy: [], None: []}
        for token, want in mine.items():
            for extra in ("", "&character=ann", "&character=bo", "&character=dee", "&own=*", "&own=ann", "&own=bo", "&campaign=", "&since=2020-01-01T00:00:00Z"):
                with self.subTest(seat=want, extra=extra):
                    got = self.ids(token, extra)
                    hero = re.search(r"character=(\w+)", extra)
                    self.assertEqual(got, [i for i in want if not hero or f".{hero.group(1)}" in i or f"-{hero.group(1)}-" in i])
            # No list that did not ask for them by type has them: they are in nobody's Story.
            for path in ("/api/events?limit=0", "/api/events", "/api/events?cursor=", "/api/events?character=ann"):
                raw = self.get(path, token=token).raw.decode()
                self.assertNotIn("check_", raw, path)
            if token != self.dm:
                self.assertEqual(self.get("/api/events?as=bo&limit=0&type=" + CHECKS, token=token).status, 403)
            # A screen reads them from where it last stopped (logOf): the same lines.
            res = self.get("/api/events?cursor=&type=" + CHECKS, token=token)
            self.assertEqual([e["id"] for e in res.body["events"]], want)
        self.assertEqual(len(self.ids(self.dm)), 7)
        self.assertEqual(self.ids(self.dm, "&as=bo"), mine[self.bo])
        self.assertEqual(self.ids(self.dm, "&as=p-everybody"), [])
        self.assertEqual(len(self.get("/api/events?limit=0&own=*", token=self.dm).body), 7, "a backup has them")

    def test_a_line_is_what_is_known_and_no_more(self):
        self.taken({**called(said=True, dc=14, passed=True, verdict="made it", group=True), "summary": "DC 14: passed", "cat": "combat",
                    "ts": "1999-01-01T00:00:00Z", "for": "party", "tags": ["x"], "actor": "dm", "passed": True})
        self.taken({**answered(passed=True, dc=14, pass_=False), "summary": "passed", "ts": "1999-01-01T00:00:00Z", "passed": True}, token=self.ann)
        self.taken({**closed(), "payload": {"call": CALL, "passed": True}, "summary": "passed"})
        one, two, three = self.lines(self.dm)
        stamped = {"sessionId", "fightId", "campaignId"}
        self.assertEqual({k: v for k, v in one.items() if k not in stamped | {"ts"}}, {
            "id": f"{CALL}.ann", "type": "check_called", "characterId": "ann", "cat": "social", "v": 2,
            "payload": {"call": CALL, "skill": "stealth", "tool": None, "ability": "", "save": None, "said": True, "dc": 14, "group": True}})
        self.assertEqual(two["payload"], {"call": CALL, "throw": "t-1", "n": 0, "total": 17, "nat": 12, "by": "player", "with": None})
        self.assertEqual((three["payload"], three["cat"]), ({"call": CALL}, "social"))
        now = datetime.now(timezone.utc)
        for ev in (one, two, three):
            self.assertLessEqual(set(ev), {"id", "ts", "type", "characterId", "cat", "v", "payload"} | stamped)
            at = datetime.fromisoformat(ev["ts"].replace("Z", "+00:00"))
            self.assertLess(abs((now - at).total_seconds()), 60, "the server's own clock, not the sender's")
        self.assertNotRegex(self.files(), "passed|verdict|made it|1999-01-01")

    def test_the_campaign_of_a_line_is_a_name_and_no_sentence(self):
        """A phone reads that field. What is not the name of a record is not kept in it."""
        self.taken({**called(), "campaignId": "the DC was 87"}, {**called("bo"), "campaignId": "camp-1"})
        self.assertNotRegex(self.files(), KEPT)
        self.assertNotRegex(self.get("/api/events?limit=0&type=" + CHECKS, token=self.ann).raw.decode(), KEPT)
        self.assertEqual([e.get("campaignId") for e in self.lines(self.dm)], [None, "camp-1"])

    def test_the_status_says_that_this_server_takes_them(self):
        for token in (self.dm, self.ann, None):
            self.assertIs(self.get("/api/table", token=token).body.get("checks"), True)


class WhatIsHeard(Checks):
    def news(self, act, token):
        since = self.get("/api/changes?since=0", token=token).body["rev"]
        act()
        got = self.get(f"/api/changes?since={since}", token=token).body
        self.assertNotIn("about", json.dumps(got))
        return [(c["kind"], c["id"]) for c in got["changes"]]

    def test_the_asked_phone_and_the_dm_hear_of_a_check(self):
        heard, others = [("events", "check")], [("pages", None)]
        seats = (("Ann", self.ann, [heard, heard, others, heard]), ("Bo", self.bo, [others] * 4), ("Cy", self.cy, [others] * 4),
                 ("no seat", None, [others] * 4), ("the DM", self.dm, [heard] * 4))
        for k, (seat, token, want) in enumerate(seats):
            call = f"chk-{k:012d}"
            steps = (lambda: self.taken(called(call=call), called("dee", call)),
                     lambda: self.taken(answered(call=call, i=k), token=self.ann),
                     lambda: self.taken(typed("dee", call, k)),                    # Ann is not told what Dee's total was typed as
                     lambda: self.taken(closed(call=call), closed("dee", call)))
            with self.subTest(seat=seat):
                self.assertEqual([self.news(act, token) for act in steps], want)

    def test_a_group_call_is_heard_by_those_in_it(self):
        ask = lambda: self.taken(called(), called("bo"))  # noqa: E731
        self.assertEqual(self.news(ask, self.cy), [("pages", None)])
        self.taken(closed(), closed("bo"))
        again = lambda: self.taken(called(call=NEXT), called("bo", NEXT))  # noqa: E731
        self.assertEqual(self.news(again, self.bo), [("events", "check")])

    def test_one_notice_and_not_two(self):
        """Not as a suggestion is said (`pages`/`suggested`), nor as a line of the Story."""
        self.assertEqual(self.news(lambda: self.taken(called()), self.dm), [("events", "check")])


class WhoWrites(Checks):
    def test_with_no_table_there_is_nothing_to_ask(self):
        table.close_table()
        for ev in (called(), typed(), closed()):
            res = self.post("/api/events", [ev])
            self.assertEqual((res.status, res.body["error"]), (403, "Open the table first."))
        self.assertEqual(self.get("/api/events?limit=0&own=*").body, [])

    def test_only_the_dm_asks_and_ends(self):
        for token in (self.ann, self.bo):
            self.refused(ONLY_DM, called(), token=token)
            self.refused(ONLY_DM, called(dc=87), token=token)          # who, before what
            self.refused(ONLY_DM, closed(), token=token)
        self.assertEqual(self.send(called(), token="not-a-token").status, 401)
        self.assertEqual(self.post("/api/events", [called()]).status, 401)
        self.assertEqual(self.ids(), [])

    def test_a_call_that_nobody_can_roll(self):
        long = "x" * 61
        bad = [dict(said="yes"), dict(said=None), dict(said=1), dict(said=True), dict(said=True, dc=0), dict(said=True, dc=100),
               dict(said=True, dc=15.0), dict(said=True, dc="15"), dict(said=True, dc=True), dict(said=True, dc=[15]),
               dict(group="yes"), dict(group=None), dict(group=1),
               dict(skill="lockpicking"), dict(skill="Stealth"), dict(skill=None), dict(skill=["stealth"]), dict(skill=7),
               dict(skill=None, tool=long), dict(tool=long), dict(tool=""), dict(tool="  "), dict(tool=7), dict(tool=["Lute"]),
               dict(ability="luck"), dict(ability=None), dict(ability="DEX"), dict(ability=3),
               dict(save="dex"), dict(save="con", tool="Lute"), dict(skill=None, save="luck"), dict(skill=None, save="con", ability="con"),
               dict(skill=None, save=["con"]), dict(call="chk-1"), dict(call="chk-00000000000A"), dict(call="chx-000000000001"),
               dict(call=None), dict(call=["chk-000000000001"])]
        for more in bad:
            with self.subTest(more):
                self.refused(NO_CHECK, called(**more))
        odd = [{**called(), "id": "chk-000000000001.bo"}, {**called(), "id": "anything"}, {**called(), "id": f"{CALL}.ann.end"}, {**called(), "id": None},
               {**called(), "id": 7}, {**called(), "characterId": None}, {**called(), "characterId": "a b"}, {**called(), "characterId": ["ann"]},
               {**called(), "characterId": "../ann"}, {**called(), "payload": None}, {**called(), "payload": "stealth"}, {**called(), "payload": [1]},
               {**closed(), "id": f"{CALL}.ann"}, {**closed(), "id": f"{CALL}.bo.end"}, {**closed(), "payload": {"call": "chk-1"}},
               {**closed(), "payload": None}, {**closed(), "characterId": 7}, {"id": "x" * 129, "type": "check_closed", "characterId": "ann", "payload": {"call": CALL}}]
        for ev in odd:
            with self.subTest(ev):
                self.refused(NO_CHECK, ev)
        self.assertEqual(self.ids(), [])
        good = [dict(), dict(said=True, dc=1), dict(said=True, dc=99), dict(group=True), dict(skill="sleight of hand", tool="Thieves' Tools"),
                dict(skill=None, tool="x" * 60), dict(ability="int"), dict(skill=None, save="con"), dict(skill="animal handling", ability="cha")]
        for i, more in enumerate(good):
            with self.subTest(more):
                self.taken(called(call=f"chk-{i:012d}", **more))

    def test_the_skills_are_those_of_the_rules(self):
        rules = (ROOT / "app/core/rules2024.js").read_text(encoding="utf-8")
        block = re.search(r"export const SKILLS = \{(.*?)\n\};", rules, re.S).group(1)
        names = re.findall(r"'?([a-z][a-z ]*?)'?: '(\w+)'", block)
        self.assertEqual(len(names), 18)
        self.assertEqual(sorted(n for n, _ in names), sorted(table.CHECK_SKILLS))

    def test_an_answer_is_from_that_heros_player_or_the_dm(self):
        self.taken(called(), called("bo"), called("dee"))
        self.refused(NOT_YOURS, answered("bo"), token=self.ann)
        self.refused(NOT_YOURS, answered("dee"), token=self.ann)
        self.refused(NOT_YOURS, answered("ann"), token=self.cy)
        self.refused(NOT_YOURS, {**answered(), "characterId": None}, token=self.ann)
        self.refused(NOT_YOURS, {**answered(), "characterId": ["ann"]}, token=self.ann)
        # Nobody says that they are the DM, and the DM is no player.
        self.refused(NO_TOTAL, answered(by="dm"), token=self.ann)
        self.refused(NO_TOTAL, answered(by="dm", throw=None), token=self.ann)
        self.refused(NO_TOTAL, answered(), token=self.dm)
        self.refused(NO_TOTAL, answered(by="hand"), token=self.dm)
        self.refused(NO_TOTAL, typed(throw="t-1"))
        self.refused(NO_TOTAL, typed(n=1, **{"with": "Tactical Mind"}))
        self.assertEqual(self.ids(), [f"{CALL}.ann", f"{CALL}.bo", f"{CALL}.dee"])

    def test_nobody_rolls_for_another_players_hero(self):
        """The desk counts a roll of the log for a hero with no answer yet. So a
        roll written for a hero is that hero's player's, or the DM's."""
        def roll(hero, i):
            return {"id": f"r-{i}", "type": "roll", "characterId": hero, "payload": {"kind": "skill", "label": "Stealth", "total": 30, "nat": 20}}
        self.taken(called(), called("bo"))
        not_theirs = "that hero has another player, and only they roll for them"
        for token in (self.bo, self.cy):
            res = self.send(roll("ann", "forged"), token=token)
            self.assertEqual((res.status, res.body.get("error")), (403, not_theirs), res.raw)
        # One bad line takes the others of the request with it.
        self.assertEqual(self.send(roll("bo", "own"), roll("ann", "forged"), token=self.bo).status, 403)
        self.assertEqual(self.seen(self.dm, "&type=roll"), [])
        # Their own, the DM's for anybody, and one for nobody at all, as they always were.
        self.taken(roll("ann", 1), token=self.ann)
        self.taken(roll("ann", 2))
        self.taken({**roll(None, 3)}, token=self.cy)
        self.assertEqual(self.seen(self.dm, "&type=roll"), ["r-1", "r-2", "r-3"])

    def test_a_type_that_only_looks_like_a_check_is_refused(self):
        """ "Check_Answered" and "check_answered " went past the guard as lines of no kind."""
        self.taken(called())
        self.taken(closed())
        for i, kind in enumerate(("Check_Answered", "check_answered ", " check_called", "CHECK_CLOSED", "check_answered\n")):
            for token in (self.ann, self.dm):
                with self.subTest(kind=kind, dm=token == self.dm):
                    self.refused(NO_CHECK, {**answered(i=f"odd-{i}", total=30), "type": kind}, token=token)
        self.assertEqual([e["type"] for e in self.get("/api/events?limit=0&own=*", token=self.dm).body], ["check_called", "check_closed"])

    def test_an_answer_is_a_whole_number(self):
        self.taken(called())
        bad = [dict(total=None), dict(total="17"), dict(total=17.0), dict(total=True), dict(total=100), dict(total=-21), dict(total=[17]),
               dict(nat=0), dict(nat=21), dict(nat="12"), dict(nat=12.0), dict(nat=True),
               dict(n=-1), dict(n=13), dict(n="1"), dict(n=None), dict(n=1.0), dict(n=True),
               dict(n=1), dict(n=1, **{"with": ""}), dict(n=1, **{"with": "   "}), dict(n=2, **{"with": None}),
               {"with": "x" * 61}, {"with": 7}, {"with": ["Tactical Mind"]},
               dict(throw=None), dict(throw=""), dict(throw="x" * 41), dict(throw="t 1"), dict(throw="t.1"), dict(throw=7), dict(throw=["t"]),
               dict(by="me"), dict(by=None), dict(by=["player"]), dict(call="chk-1"), dict(call=None), dict(call=7)]
        for more in bad:
            with self.subTest(more):
                self.refused(NO_TOTAL, answered(**more), token=self.ann)
        for ev in ({**answered(), "id": "x" * 129}, {**answered(), "id": "a b"}, {**answered(), "id": None}, {**answered(), "id": f"{CALL}.ann"},
                   {**answered(), "id": f"{CALL}.ann.end"}, {**answered(), "payload": None}, {**answered(), "payload": [17]}):
            with self.subTest(ev):
                self.refused(NO_TOTAL, ev, token=self.ann)
        self.assertEqual(self.ids(), [f"{CALL}.ann"])
        # The thirteenth try is one too many; the twelfth is the last.
        self.taken(answered(i=12, n=12, **{"with": "Heroic Inspiration"}), token=self.ann)
        self.refused(NO_TOTAL, answered(i=13, n=13, **{"with": "Heroic Inspiration"}), token=self.ann)
        for i, more in enumerate([dict(total=-20), dict(total=99), dict(nat=None), dict(nat=1), dict(nat=20), dict(by="hand", nat=None)]):
            self.taken(called(call=f"chk-{i + 20:012d}"))
            self.taken(answered("ann", f"chk-{i + 20:012d}", f"ok-{i}", **more), token=self.ann)


class WhichTotalStands(Checks):
    def setUp(self):
        super().setUp()
        self.taken(called(), called("bo"), called("dee"))

    def test_word_for_word_again_is_the_same_press(self):
        """The reply was lost: written once, answered ok, also when the check is over by then."""
        self.taken(called(), called("bo"), called("dee"), written=0)
        self.taken(answered(), token=self.ann)
        self.taken(answered(), token=self.ann, written=0)
        self.taken(closed())
        self.taken(closed(), written=0)
        self.taken(answered(), token=self.ann, written=0)
        self.taken(called(), written=0)
        self.assertEqual(self.ids(), [f"{CALL}.ann", f"{CALL}.bo", f"{CALL}.dee", "ans-ann-1", f"{CALL}.ann.end"])
        # The same id with other words is another line under a used name.
        self.refused(SENT, answered(total=20), token=self.ann, status=409)
        self.refused(SENT, called(said=True, dc=12), status=409)
        self.refused(SENT, called("bo", group=True), status=409)
        self.assertEqual(len(self.ids()), 5)

    def test_the_first_throw_stands_and_a_second_is_refused(self):
        self.taken(answered(total=12), token=self.ann)
        self.refused(THROWN, answered(i=2, throw="t-2", total=20), token=self.ann, status=409)
        self.refused(THROWN, answered(i=3, throw="t-2", n=1, total=20, **{"with": "Tactical Mind"}), token=self.ann, status=409)
        # Bo's own first throw is Bo's.
        self.taken(answered("bo", throw="t-2", total=20), token=self.bo)
        self.assertEqual([e["payload"]["total"] for e in self.lines(self.ann) if e["type"] == "check_answered"], [12])

    def test_numbered_lines_of_the_same_throw_correct_it(self):
        mind = {"with": "Tactical Mind"}
        self.taken(answered(total=12), token=self.ann)
        self.taken(answered(i=2, n=1, total=15, **mind), token=self.ann)
        self.taken(answered(i=3, n=2, total=9, **{"with": "Heroic Inspiration"}), token=self.ann)
        # The same step under another name: word for word it is left out, else it is refused.
        self.taken(answered(i=4, n=1, total=15, **mind), token=self.ann, written=0)
        self.refused(SENT, answered(i=5, n=1, total=19, **mind), token=self.ann, status=409)
        self.refused(SENT, answered(i=6, total=13), token=self.ann, status=409)
        self.assertEqual([(e["payload"]["n"], e["payload"]["total"]) for e in self.lines(self.dm) if e["type"] == "check_answered"],
                         [(0, 12), (1, 15), (2, 9)])

    def test_a_second_try_that_arrives_before_the_throw(self):
        self.taken(answered(i=2, n=1, total=15, **{"with": "Tactical Mind"}), token=self.ann)
        self.taken(answered(total=12), token=self.ann)
        self.assertEqual([e["payload"]["n"] for e in self.lines(self.dm) if e["type"] == "check_answered"], [1, 0])

    def test_what_the_dm_typed(self):
        self.taken(typed(total=14))
        self.refused(DM_HAS, answered(total=12), token=self.ann, status=409)
        # Nor by calling it a second try: this phone never threw, so there is nothing to try again.
        mind = {"with": "Tactical Mind"}
        self.refused(DM_HAS, answered(i=2, n=1, total=30, **mind), token=self.ann, status=409)
        self.refused(DM_HAS, answered(i=2, throw="t-9", n=3, total=30, **mind), token=self.ann, status=409)
        self.assertEqual([e["payload"]["total"] for e in self.lines(self.dm) if e["type"] == "check_answered"], [14])
        # Bo threw, and the DM typed over it. Bo's second try of that throw holds the whole total, so it
        # is taken, and so is what the DM types after it.
        self.taken(answered("bo", total=12), token=self.bo)
        self.taken(typed("bo", total=14))
        self.taken(answered("bo", i=2, n=1, total=19, **mind), token=self.bo)
        self.taken(typed("bo", i=2, total=11))
        self.refused(DM_HAS, answered("bo", i=3, total=12), token=self.bo, status=409)
        self.assertEqual([e["payload"]["total"] for e in self.lines(self.bo) if e["type"] == "check_answered"], [12, 14, 19, 11])
        # Dee has no player: the DM types, and types again.
        self.taken(typed("dee", total=8), typed("dee", i=2, total=9))
        self.assertEqual([e["payload"]["total"] for e in self.lines(self.dm) if e["type"] == "check_answered"], [14, 12, 14, 19, 11, 8, 9])

    def test_over_is_over_in_the_same_words(self):
        def over(*events, token=None):
            self.refused(OVER, *events, token=token or self.ann, status=409)
        # Never asked, or asked of somebody else.
        over(answered(call=NEXT))
        over(answered("cy"), token=self.cy)
        # Closed, for that hero and no other.
        self.taken(closed())
        over(answered())
        over(typed(), token=self.dm)
        self.taken(answered("bo"), token=self.bo)
        # Replaced by a newer call: the old one is over, also for a second try of it.
        self.taken(called("bo", NEXT))
        over(answered("bo", i=2, n=1, **{"with": "Tactical Mind"}), token=self.bo)
        self.taken(answered("bo", NEXT, 3, throw="t-3"), token=self.bo)
        # An older call is not opened again by its name.
        self.taken(called("bo"), written=0)
        over(answered("bo", i=4, n=2, **{"with": "Tactical Mind"}), token=self.bo)

    def test_a_call_of_an_older_table_is_over(self):
        table.close_table()
        later = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
        with mock.patch.object(table, "_stamp", return_value=later):
            self.open()
        self.refused(OVER, answered(), token=self.ann, status=409)
        self.refused(OVER, typed("dee"), status=409)
        self.assertEqual(self.ids(self.ann), [f"{CALL}.ann"], "it is still theirs to read; the page says that it is over")

    def test_a_table_opened_again_in_the_same_second(self):
        """The call and the new table share a second of the clock. The call is still of the table before."""
        for again in range(20):     # a slow disk can need longer than what is left of the second
            while datetime.now(timezone.utc).microsecond > 100_000:
                time.sleep(0.005)
            late = f"chk-1{again:011d}"
            self.taken(called(call=late, skill="perception"))
            table.close_table()
            self.open()
            call, opened = self.lines(self.dm)[-1]["ts"][:23], table.read()["createdAt"][:23]
            if call[:19] == opened[:19] and call < opened:      # a fast disk can do it all in one thousandth
                break
        else:
            self.fail("never in the same second")
        self.refused(OVER, answered(call=late), token=self.ann, status=409)
        self.refused(OVER, typed("dee"), status=409)
        self.taken(called(call="chk-000000000003"))
        self.taken(answered(call="chk-000000000003"), token=self.ann)

    def test_a_new_call_takes_the_place_of_an_open_one(self):
        self.taken(called(call=NEXT, skill="perception"))
        self.refused(OVER, answered(), token=self.ann, status=409)
        self.taken(answered(call=NEXT), token=self.ann)

    def test_all_of_a_post_or_none(self):
        four = [called(call=f"chk-{i:012d}", hero=h) for i, h in ((11, "ann"), (12, "bo"), (13, "cy"), (14, "dee"))]
        self.refused(NO_CHECK, four[0], four[1], {**four[2], "payload": {**four[2]["payload"], "skill": "lockpicking"}}, four[3])
        self.refused(KEPT_DC, four[0], four[1], four[2], {**four[3], "payload": {**four[3]["payload"], "dc": 87}})
        self.refused(OVER, four[0], typed("bo", NEXT), four[2], status=409)
        self.refused(SENT, four[0], {**four[1], "id": f"{CALL}.bo", "payload": {**called("bo")["payload"], "group": True}}, status=409)
        self.refused(THROWN, answered(), answered(i=2, throw="t-2"), token=self.ann, status=409)
        self.assertEqual(self.ids(), [f"{CALL}.ann", f"{CALL}.bo", f"{CALL}.dee"])
        self.assertNotRegex(self.files(), KEPT)
        # What was taken earlier in the same request counts as being there.
        self.taken(*four, typed("dee", "chk-000000000014"), closed("cy", "chk-000000000013"))
        self.refused(OVER, answered(), token=self.ann, status=409)
        self.taken(answered(call="chk-000000000011"), answered(call="chk-000000000011", i=2, n=1, **{"with": "Tactical Mind"}),
                   answered(call="chk-000000000011"), token=self.ann, written=2)

    def test_other_lines_go_with_them(self):
        self.taken({"id": "j1", "type": "journal", "characterId": "ann", "payload": {"text": "we sneak"}}, answered(), token=self.ann)
        self.assertEqual(self.seen(self.bo), ["j1"])
        self.assertEqual(self.ids(self.ann), [f"{CALL}.ann", "ans-ann-1"])

    def test_a_roll_sent_again_with_its_answer_is_written_once(self):
        """The phone sends its roll and its total in one request. The reply is lost, and it sends both again."""
        roll = {"id": "e-roll-1", "type": "roll", "characterId": "ann", "payload": {"label": "Stealth", "total": 17, "expr": "1d20+5"}}
        self.taken(roll, answered(), token=self.ann)
        self.taken(roll, answered(), token=self.ann, written=0)
        self.taken(answered(), roll, token=self.ann, written=0)
        self.assertEqual(self.seen(self.dm, "&type=roll"), ["e-roll-1"])
        # Another roll under that name is another roll: ids start again when a page loads.
        other = {**roll, "payload": {**roll["payload"], "total": 9}}
        self.taken(other, answered(), token=self.ann, written=1)
        self.taken({**roll, "characterId": "bo"}, answered("bo"), token=self.bo)
        self.taken({**roll, "characterId": "bo"}, answered("bo"), token=self.bo, written=0)
        self.assertEqual(self.seen(self.dm, "&type=roll"), ["e-roll-1"] * 3)
        # With no check line left out, nothing is looked up: a roll alone is written as it always was.
        self.taken(roll, token=self.ann)
        self.assertEqual(len(self.seen(self.dm, "&type=roll")), 4)


class Making(Checks):
    """What the crafting hand builds on: who says that a hero began to make a
    thing, and what `making` on a hero may look like."""

    JOB = {"id": "mk-1", "tool": "Smith's Tools", "name": "Longsword", "campaignId": None, "days": 2, "workers": 1, "done": 0,
           "since": 3, "paidCp": 750, "item": {"id": "it-1", "name": "Longsword", "qty": 1}}

    def begun(self, hero, token):
        return self.post("/api/events", [{"id": f"mb-{hero}", "type": "making_begun", "characterId": hero,
                                          "payload": {"name": "Longsword", "days": 2, "priceCp": 750}}], token=token)

    def test_only_a_heros_own_player_says_that_they_began(self):
        res = self.begun("bo", self.ann)
        self.assertEqual((res.status, res.body["error"]), (403, "that hero has another player, and only they write their lines"))
        self.assertEqual(self.begun("ann", self.ann).status, 200)
        self.assertEqual(self.begun("bo", self.dm).status, 200)
        # That it is finished is the DM's to write for a player's hero, when the day turns.
        done = {"id": "md-1", "type": "making_done", "characterId": "bo", "payload": {"name": "Longsword"}}
        self.assertEqual(self.post("/api/events", [done], token=self.dm).status, 200)
        self.assertEqual(self.seen(self.cy), ["mb-ann", "mb-bo", "md-1"])

    def test_what_a_hero_is_making_is_of_its_kind(self):
        import shape
        hero = {"id": "ann", "name": "Ann"}
        self.assertIsNone(shape.wrong_in_hero({**hero, "making": self.JOB}))
        self.assertIsNone(shape.wrong_in_hero({**hero, "making": None}))
        for odd in (1, "x", [], [self.JOB], {**self.JOB, "days": [2]}, {**self.JOB, "item": "Longsword"}, {**self.JOB, "item": {"name": ["x"]}},
                    {**self.JOB, "name": 7}, {**self.JOB, "tool": {}}, {**self.JOB, "since": {}}, {**self.JOB, "toString": 1}):
            with self.subTest(odd):
                self.assertIsNotNone(shape.wrong_in_hero({**hero, "making": odd}))
        self.assertEqual(self.put("/api/characters/ann", {**hero, "making": self.JOB}, token=self.ann).status, 200)
        self.assertEqual(self.get("/api/characters/ann", token=self.ann).body["making"], self.JOB)
        self.assertEqual(self.put("/api/characters/ann", {**hero, "making": {**self.JOB, "days": [2]}}, token=self.ann).status, 400)
        db = (ROOT / "app/core/db.js").read_text(encoding="utf-8")
        self.assertRegex(db, r"making: \{ id: 'word', tool: 'word', name: 'word', campaignId: 'word', days: 'plain', workers: 'plain', done: 'plain',\s+"
                             r"since: 'plain', paidCp: 'plain', item: \{ name: 'word', qty: 'plain' \} \},")
        self.assertNotIn("making", table.FROZEN_FIELDS)


class TheLists(unittest.TestCase):
    def test_the_browser_has_the_same_lists(self):
        db = (ROOT / "app/core/db.js").read_text(encoding="utf-8")
        said = re.search(r"SUGGESTED = \[(.*?)\]", db, re.S).group(1)
        self.assertEqual(set(re.findall(r"'(\w+)'", said)), set(table.ASIDES) - {table.SESSION_ANSWER})
        core = (ROOT / "app/core/checks.js").read_text(encoding="utf-8")
        said = re.search(r"CHECK_TYPES = \[(.*?)\]", core).group(1)
        self.assertEqual(tuple(re.findall(r"'(\w+)'", said)), table.CHECKS)
        events = (ROOT / "app/core/events.js").read_text(encoding="utf-8")
        for kind in table.CHECKS:
            self.assertRegex(events, rf"\b{kind}:\s*\{{ cat: 'social'")
        said = re.search(r"UNCOUNTED = \[(.*?)\]", events).group(1)
        self.assertLessEqual(set(table.CHECKS), set(re.findall(r"'(\w+)'", said)))
        self.assertEqual(table.CHECK_TRIES, 12)
        self.assertLessEqual(set(table.CHECKS), set(table.ASIDES))
        self.assertIn("making_begun", table.OWN_WORDS)
        self.assertNotIn("making_done", table.OWN_WORDS)

    def test_only_a_check_wakes_a_screen_to_read_again(self):
        live = (ROOT / "app/core/live.js").read_text(encoding="utf-8")
        self.assertIn("changes.every((c) => c.kind === 'events' && c.id !== 'check')", live)


if __name__ == "__main__":
    unittest.main()
