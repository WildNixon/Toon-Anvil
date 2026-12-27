"""A word to one person: the two of them read it, the DM sees that it was sent,
and a third player is told nothing by any road."""
from __future__ import annotations

import json
import unittest

from tests.test_v37_trade import Table

SECRET = "The baker lies about the well"


class Words(Table):
    keeps = False

    def word(self, who, to, text=SECRET, **more):
        ev = {"id": f"e-{self.id()[-6:]}{self.n}", "type": "word", "characterId": who if who in self.seats else None,
              "payload": {"to": to, "text": text, "junk": "x"}, "summary": text, **more}
        self.n += 1
        return self.request("POST", "/api/events", ev, token=self.seats.get(who, self.dm))

    def log(self, who, query=""):
        token = self.dm if who == "dm" else self.seats[who]
        body = self.get(f"/api/events{query}", token=token).body
        return [e for e in (body if isinstance(body, list) else body["events"]) if e["type"] == "word"]

    def test_the_two_of_them_read_it_and_nobody_else(self):
        self.assertEqual(self.word("ann", "bob").status, 200)
        for who in ("ann", "bob"):
            self.assertEqual([e["payload"] for e in self.log(who)], [{"to": "bob", "text": SECRET}])
        self.assertEqual(self.log("cid"), [])
        for q in ("?type=word", "?cursor=", "?limit=0", "?character=ann", "?own=*", "?own=ann"):
            self.assertEqual(self.log("cid", q), [], q)

    def test_the_dm_sees_that_it_was_sent_and_not_what(self):
        self.word("ann", "bob")
        for q in ("", "?type=word", "?cursor=", "?own=*", "?own=ann", "?as=ann", "?as=bob&type=word"):
            res = self.get(f"/api/events{q}", token=self.dm)
            self.assertEqual(res.status, 200, q)
            self.assertNotIn(SECRET, json.dumps(res.body), q)
        self.assertEqual([(e["characterId"], e["payload"]) for e in self.log("dm")], [("ann", {"to": "bob", "closed": True})])

    def test_a_word_to_nobody_readable_is_refused_and_answered(self):
        for to in (["bob"], {"a": 1}, None, 7):
            res = self.request("POST", "/api/events", {"id": "w-odd", "type": "word", "payload": {"to": to, "text": "x"}}, token=self.dm)
            self.assertEqual(res.status, 403, to)
        # A hero in the DM's own hand has no player: the DM could not read what was sent.
        self.request("PUT", "/api/characters/eve", {"id": "eve", "name": "Eve"}, token=self.dm)
        self.send("/api/table/claim", {"characterId": "eve"}, self.dm)
        self.assertEqual(self.word("ann", "eve").status, 403)

    def test_a_second_sending_beside_a_check_writes_no_second_word(self):
        call = {"call": "chk-000000000001", "skill": "stealth", "tool": None, "ability": "", "save": None, "said": False, "dc": None, "group": False}
        self.send("/api/events", [{"id": "chk-000000000001.ann", "type": "check_called", "characterId": "ann", "payload": call}], self.dm)
        both = [{"id": "w-1", "type": "word", "characterId": "ann", "payload": {"to": "bob", "text": f"{SECRET}  ", "odd": 1}},
                {"id": "ans-12345678901234", "type": "check_answered", "characterId": "ann",
                 "payload": {"call": "chk-000000000001", "throw": "t-123456789012", "n": 0, "total": 12, "nat": 7, "by": "player", "with": None}}]
        for _ in range(2):
            self.send("/api/events", both, self.seats["ann"])
        self.assertEqual(len(self.log("bob")), 1)

    def test_with_the_table_closed_it_stays_theirs(self):
        self.word("ann", "bob")
        self.send("/api/table/close", {}, self.dm)
        self.assertNotIn(SECRET, json.dumps(self.get("/api/events?own=*").body))

    def test_a_backup_put_back_makes_no_second_line_and_takes_no_text(self):
        self.word("ann", "bob")
        held = self.get("/api/events?own=*", token=self.dm).body
        held = held if isinstance(held, list) else held["events"]
        self.send("/api/table/close", {}, self.dm)
        res = self.request("POST", "/api/events/restore", held)
        self.assertEqual((res.status, res.body.get("added")), (200, 0), res.body)
        kept = [json.loads(x) for f in self.sandbox.data.glob("events*.jsonl") for x in f.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["payload"]["text"] for e in kept if e["type"] == "word"], [SECRET])

    def test_a_recap_for_everybody_reads_no_word_to_one(self):
        self.word("ann", "bob")
        self.word("ann", "dm", "I took the ring")
        self.word("dm", "bob", "You are followed")
        self.word("dm", "party", "A bell rings")
        got = self.log("dm", "?as=p-everybody&limit=0")
        self.assertEqual([e["payload"].get("text") for e in got], [], "and it asks for none")

    def test_the_feed_says_nothing_to_a_third(self):
        rev = self.get("/api/changes?since=0", token=self.seats["cid"]).body["rev"]
        self.word("ann", "bob")
        kinds = lambda who: [c["kind"] for c in self.get(f"/api/changes?since={rev}", token=self.seats[who]).body["changes"]]  # noqa: E731
        self.assertEqual((kinds("bob"), kinds("cid")), (["events"], ["pages"]))

    def test_a_word_stays_with_the_two_people_and_not_with_the_hero(self):
        self.word("ann", "bob")
        self.word("dm", "bob", "You are followed")
        kept = [json.loads(x) for x in (self.sandbox.data / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all(e["seats"] for e in kept if e["type"] == "word"))
        for who in ("ann", "bob", "dm"):
            self.assertTrue(all("seats" not in e for e in self.log(who)), who)
        # The DM hands Bob to Cid, and Bob's player still has what was said to them.
        cid = next(p["id"] for p in self.get("/api/table", token=self.dm).body["profiles"] if "cid" in p["characterIds"])
        self.send("/api/table/claim", {"characterId": "bob", "profileId": cid}, self.dm)
        self.assertEqual((len(self.log("cid")), len(self.log("bob"))), (0, 2))

    def test_the_next_evening_reads_none_of_the_last(self):
        self.word("ann", "bob")
        self.send("/api/table/close", {}, self.dm)
        dm = self.open_table()
        # The same name again, and the same hero: it may be anybody.
        for name in ("Bob", "bob", "Ann"):
            seat = self.join(dm["code"], name)["token"]
            self.post("/api/table/claim", {"characterId": name.lower()}, token=seat)
            self.assertNotIn(SECRET, json.dumps(self.get("/api/events", token=seat).body), name)

    def test_no_hero_is_called_everybody(self):
        for rid in ("party", "Party"):
            self.assertEqual(self.request("PUT", f"/api/characters/{rid}", {"id": rid, "name": "P"}, token=self.seats["ann"]).status, 400)

    def test_what_only_looks_like_a_word(self):
        for kind in ("Word", "word ", " WORD"):
            self.assertEqual(self.word("ann", "bob", type=kind).status, 403, kind)

    def test_a_name_that_comes_round_again_is_another_person(self):
        self.word("ann", "bob")
        bob = self.seats["bob"]
        self.send("/api/table/leave", {}, bob)
        # As when two hundred others have left since, and the name is free.
        path = self.sandbox.data / "table.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "left": []}), encoding="utf-8")
        code = self.get("/api/table", token=self.dm).body.get("code") or json.loads(path.read_text(encoding="utf-8"))["code"]
        seat = self.join(code, "Bob")
        self.assertEqual(seat["profile"]["id"], "p-bob")
        self.post("/api/table/claim", {"characterId": "bob"}, token=seat["token"])
        self.assertNotIn(SECRET, json.dumps(self.get("/api/events", token=seat["token"]).body))

    def test_a_word_to_everybody_is_for_that_evening(self):
        self.word("dm", "party", "A bell rings")
        self.assertEqual([e["wrote"] for e in self.log("bob")], [False])
        self.send("/api/table/close", {}, self.dm)
        seat = self.join(self.open_table()["code"], "Bob")["token"]
        self.post("/api/table/claim", {"characterId": "bob"}, token=seat)
        self.assertNotIn("A bell rings", json.dumps(self.get("/api/events", token=seat).body))

    def test_who_wrote_it_is_told_and_no_token_stands_in_the_log(self):
        self.word("ann", "bob")
        self.assertEqual([[e["wrote"] for e in self.log(w)] for w in ("ann", "bob")], [[True], [False]])
        text = (self.sandbox.data / "events.jsonl").read_text(encoding="utf-8")
        self.assertFalse([t for t in self.seats.values() if t in text])

    def test_a_player_cannot_name_the_seats(self):
        self.word("ann", "bob", seats=["x|p-cid"])
        kept = json.loads((self.sandbox.data / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(len(kept["seats"]), 2)
        self.assertEqual(self.log("cid"), [])

    def test_to_the_dm_and_from_the_dm(self):
        self.word("ann", "dm")
        self.assertEqual([e["payload"]["text"] for e in self.log("dm")], [SECRET])
        self.assertEqual(self.log("bob"), [])
        self.word("dm", "cid", "You feel watched")
        self.assertEqual([len(self.log(w)) for w in ("ann", "bob", "cid")], [1, 0, 1])
        self.word("dm", "party", "A bell rings")
        self.assertEqual([len(self.log(w)) for w in ("ann", "bob", "cid")], [2, 1, 2])

    def test_what_is_refused(self):
        for who, to, text in (("ann", "eve", "x"), ("ann", "ann", "x"), ("ann", "party", "x"), ("ann", "bob", "  "), ("ann", "bob", "x" * 301), ("dm", "dm", "x"), ("dm", "eve", "x")):
            self.assertEqual(self.word(who, to, text).status, 403, (who, to))
        # Not in another hero's name, and not with no table open.
        self.assertEqual(self.word("ann", "cid", characterId="bob").status, 403)
        self.assertEqual(self.word("ann", "cid", characterId=None).status, 403)

    def test_the_dm_turns_them_off(self):
        self.assertEqual(self.request("POST", "/api/table/words", {"open": False}, token=self.seats["ann"]).status, 403)
        self.send("/api/table/words", {"open": False}, self.dm)
        self.assertEqual(self.word("ann", "bob").status, 403)
        self.assertEqual((self.word("ann", "dm").status, self.word("dm", "bob").status), (200, 200))
        self.assertIs(self.get("/api/table", token=self.seats["bob"]).body["words"], False)


if __name__ == "__main__":
    unittest.main()
