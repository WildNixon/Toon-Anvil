"""Reading the event log: what a campaign's totals are made of.

NIGHT-1 from the soak: every count was quietly a count of the last N events.
"""
from __future__ import annotations

import json
import os
import sys
import time
import unittest
from unittest import mock

from tests._harness import LiveServer, serve


def line(i, kind="roll", **more):
    return {"id": f"e{i}", "ts": f"2026-01-01T00:00:{i % 60:02d}Z", "type": kind, **more}


class Log(LiveServer):
    def write(self, events, name="events.jsonl", tail=""):
        text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events) + tail
        (self.sandbox.data / name).write_text(text, encoding="utf-8")

    def ids(self, path, **kw):
        res = self.get(path, **kw)
        self.assertEqual(res.status, 200, res.raw[:200])
        return [e["id"] for e in res.body]

    def test_the_limit_counts_matches(self):
        self.write([line(0, "purchase", campaignId="c"), line(1, "purchase", campaignId="d")]
                   + [line(i) for i in range(2, 3000)])
        self.assertEqual(self.ids("/api/events?type=purchase&limit=5"), ["e0", "e1"])
        self.assertEqual(self.ids("/api/events?type=purchase&campaign=c&limit=5"), ["e0"])
        self.assertEqual(self.ids("/api/events?type=roll,purchase&limit=2"), ["e2998", "e2999"])
        self.assertEqual(len(self.ids("/api/events?limit=0")), 3000)
        self.assertEqual(len(self.ids("/api/events")), 2000)

    def test_the_log_set_aside_is_still_the_log(self):
        self.write([line(0), line(1)], "events-20260101-000000.jsonl")
        self.write([line(2)])
        self.assertEqual(self.ids("/api/events?limit=0"), ["e0", "e1", "e2"])
        self.assertEqual(self.ids("/api/events?limit=2"), ["e1", "e2"])

    def test_no_log_is_an_empty_one(self):
        self.assertEqual(self.ids("/api/events?limit=5"), [])
        got = self.get("/api/events?cursor=").body
        self.assertEqual((got["events"], got["reset"]), ([], True))
        self.post("/api/events", [line(1)])
        got = self.get(f"/api/events?cursor={got['cursor']}").body
        self.assertEqual([e["id"] for e in got["events"]], ["e1"])

    def test_reading_backwards_never_splits_a_line(self):
        want = [f"é{i}ß" * (i % 7 + 1) for i in range(200)]
        path = self.sandbox.data / "x.txt"
        # As bytes: written as text, Windows would end the lines with CRLF.
        path.write_bytes(("\n".join(want) + "\n").encode("utf-8"))
        for block in (1, 2, 7, 64, 65536):
            got = [b.decode("utf-8") for b in serve.lines_back(path, block)]
            self.assertEqual(got[::-1], want + [""], block)

    def follow(self, cursor, **kw):
        from urllib.parse import quote
        got = self.get(f"/api/events?cursor={quote(cursor)}", **kw).body
        return [e["id"] for e in got["events"]], got["cursor"], got["reset"]

    def test_a_cursor_brings_only_what_is_new(self):
        self.write([line(0), line(1)])
        ids, at, reset = self.follow("")
        self.assertEqual((ids, reset), (["e0", "e1"], True))
        self.assertEqual(self.follow(at)[::2], ([], False))
        self.post("/api/events", [line(2)])
        ids, at, reset = self.follow(at)
        self.assertEqual((ids, reset), (["e2"], False))
        # set aside at 100 MB: the place in it is still the same place
        (self.sandbox.data / "events.jsonl").rename(self.sandbox.data / "events-20260101-000000.jsonl")
        self.write([line(3)])
        ids, at, reset = self.follow(at)
        self.assertEqual((ids, reset), (["e3"], False))

    def test_a_line_still_being_written_is_read_once_whole(self):
        self.write([line(0)], tail='{"id": "e1", "ty')
        ids, at, _ = self.follow("")
        self.assertEqual(ids, ["e0"])
        self.write([line(0), line(1)])
        self.assertEqual(self.follow(at)[0], ["e1"])

    def test_a_shorter_log_or_a_bad_cursor_starts_over(self):
        self.write([line(i) for i in range(9)])
        _, at, _ = self.follow("")
        self.write([line(0)])
        self.assertEqual(self.follow(at)[::2], (["e0"], True))
        for junk in ("x", "all|", "all|9:9", "all|-1:0", "all|0:-5", "|||", "00" * 44, at + "00", at[:-2]):
            self.assertEqual(self.follow(junk)[::2], (["e0"], True), junk)

    def test_a_cursor_from_before_a_restart_starts_over(self):
        self.write([line(0)])
        _, at, _ = self.follow("")
        with mock.patch.object(serve, "_SEAL", bytes(32)):
            ids, at, reset = self.follow(at)
            self.assertEqual((ids, reset), (["e0"], True))
            self.assertEqual(self.follow(at)[::2], ([], False))

    def test_changing_seats_starts_over_and_stays_redacted(self):
        dm = self.open_table("DM")
        kim = self.join(dm["code"], "Kim")
        self.write([line(0), line(1, "section_filed", summary="SECRET")])
        ids, at, _ = self.follow("", token=dm["token"])
        self.assertEqual(ids, ["e0", "e1"])
        ids, mine, reset = self.follow(at, token=kim["token"])
        self.assertEqual((ids, reset), (["e0"], True))
        self.assertEqual(self.follow(mine, token=dm["token"])[::2], (["e0", "e1"], True))
        self.assertEqual(self.follow(at)[::2], (["e0"], True))     # nobody's seat

    # --- which campaign, which night, which fight --------------------------

    def last(self):
        return json.loads((self.sandbox.data / "events.jsonl")
                          .read_text(encoding="utf-8").splitlines()[-1])

    def test_the_table_says_where_an_event_belongs(self):
        dm = self.post("/api/table/open", {"name": "DM", "campaignId": "home"}).body
        kim = self.join(dm["code"], "Kim")
        self.post("/api/events", [line(1, campaignId="lies", sessionId="lies",
                                       fightId="lies")], token=kim["token"])
        first = self.last()
        self.assertEqual((first["campaignId"], first["fightId"]), ("home", None))
        self.assertRegex(first["sessionId"], r"^s-[0-9a-f]{12}$")
        self.post("/api/events", [line(2, campaignId="other")], token=dm["token"])
        self.assertEqual(self.last()["campaignId"], "other")      # the DM may
        self.post("/api/events", [line(3)], token=dm["token"])
        self.assertEqual((self.last()["campaignId"], self.last()["sessionId"]),
                         ("home", first["sessionId"]))
        self.put("/api/encounters/current",
                 {"id": "current", "started": True, "fightId": "f-1", "combatants": []},
                 token=dm["token"])
        self.post("/api/events", [line(4)], token=kim["token"])
        self.assertEqual(self.last()["fightId"], "f-1")

    def test_a_quiet_night_ends_the_session(self):
        dm = self.open_table("DM")
        self.post("/api/events", [line(1)], token=dm["token"])
        one = self.last()["sessionId"]
        log = self.sandbox.data / "events.jsonl"
        for hours, same in ((5, True), (7, False)):
            then = time.time() - hours * 3600
            os.utime(log, (then, then))
            self.post("/api/events", [line(2)], token=dm["token"])
            self.assertEqual(self.last()["sessionId"] == one, same, hours)

    def test_closing_up_the_morning_after_ends_last_night(self):
        dm = self.open_table("DM")
        self.post("/api/events", [line(1)], token=dm["token"])
        one = self.last()["sessionId"]
        log = self.sandbox.data / "events.jsonl"
        then = time.time() - 9 * 3600
        os.utime(log, (then, then))
        self.post("/api/events", [line(2, "session_end")], token=dm["token"])
        self.assertEqual(self.last()["sessionId"], one)

    def test_nobody_seated_is_nobodys_session(self):
        self.post("/api/events", [line(1)])
        self.assertNotIn("sessionId", self.last())
        # With a table open, a device without a seat does not write at all
        # (tests/test_waiting.py); it used to, as nobody's session.
        self.open_table("DM")
        self.assertEqual(self.post("/api/events", [line(2)]).status, 401)
        self.assertEqual(self.last()["id"], "e1")

    def test_players_never_learn_how_hard_a_fight_was(self):
        dm = self.open_table("DM")
        kim = self.join(dm["code"], "Kim")["token"]
        self.post("/api/events", [
            line(1, "encounter_start", payload={"combatants": 3, "xp": 900, "difficulty": "high"}),
            line(2, "encounter_end", summary="Encounter won after 2 rounds",
                 payload={"outcome": "won", "rounds": 2, "xp": 900, "difficulty": "high"}),
            line(3, "encounter_end", summary="The Vault",
                 payload={"name": "The Vault", "survivors": ["Lich"], "rounds": 1}),
        ], token=dm["token"])
        seen = self.get("/api/events", token=kim).body
        self.assertEqual([e["payload"] for e in seen],
                         [{"combatants": 3}, {"outcome": "won", "rounds": 2}, {"rounds": 1}])
        self.assertEqual([e.get("summary") for e in seen],
                         [None, "Encounter won after 2 rounds", None])
        self.assertEqual(self.get("/api/events", token=dm["token"]).body[0]["payload"]["xp"], 900)
        for shown in (False, True):
            self.put("/api/encounters/current",
                     {"id": "current", "showMonsterHp": shown, "gone": [{"xp": 5}],
                      "combatants": [{"kind": "monster", "hp": 1, "hpMax": 2, "xp": 5}]},
                     token=dm["token"])
            self.assertNotIn("xp", self.get("/api/encounters/current", token=kim).raw
                             if isinstance(self.get("/api/encounters/current", token=kim).raw, str)
                             else self.get("/api/encounters/current", token=kim).raw.decode())

    def test_a_blank_choice_can_be_filled_but_not_changed(self):
        dm = self.open_table("DM")
        kim = self.join(dm["code"], "Kim")["token"]
        hero = {"id": "k", "name": "K", "species": "dragonborn",
                "classes": [{"class": "fighter", "level": 1}]}
        self.put("/api/characters/k", hero, token=dm["token"])
        self.post("/api/table/claim", {"characterId": "k"}, token=kim)
        self.post("/api/table/forge", {"open": False}, token=dm["token"])

        def says(**choices):
            return self.put("/api/characters/k", dict(hero, choices=choices), token=kim).status

        self.assertEqual(says(dragon="red"), 200)
        self.assertEqual(says(dragon="red", affinity="cold"), 200)
        self.assertEqual(says(dragon="gold", affinity="cold"), 403)
        self.assertEqual(says(dragon="red"), 403)                 # nor taken back
        self.assertEqual(self.put("/api/characters/k", hero, token=kim).status, 403)
        self.assertEqual(self.put("/api/characters/k", dict(hero, choices=["x"]),
                                  token=kim).status, 400)         # no answers at all: tools/shape.py
        self.post("/api/table/forge", {"open": True}, token=dm["token"])
        self.assertEqual(says(dragon="gold"), 200)


class OddLines(LiveServer):
    """One line that cannot be read to a player is that line, not the Story."""
    ids = Log.ids

    def text(self, value):
        # json.dumps of what is this deep is refused by an older Python.
        return json.dumps(value).replace('"DEEP"', "[" * 1500 + "0" + "]" * 1500)

    ODD = [line(1, payload={"x": "DEEP"}), line(2, "journal", characterId="DEEP"), line(3, "spell_cast", payload="DEEP"),
           line(4, ["roll"]), line(5, {"a": 1}), line(6, "clock_advanced", campaignId=["c"], payload={}),
           line(7, "note_shown", payload={"pageId": "DEEP", "what": ["page"]}, **{"for": "party"})]

    def seats(self):
        dm = self.open_table()
        return dm["token"], self.join(dm["code"], "Kim")["token"]

    def odd_log(self):
        rows = [line(0), *self.ODD, line(9)]
        (self.sandbox.data / "events.jsonl").write_text("".join(self.text(r) + "\n" for r in rows), encoding="utf-8")

    def test_a_player_reads_the_lines_around_it(self):
        self.odd_log()
        _, kim = self.seats()
        for token in (kim, None):
            self.assertEqual(self.ids("/api/events", token=token), ["e0", "e9"])
            self.assertEqual(self.ids("/api/events?type=roll", token=token), ["e0", "e9"])
            self.assertEqual([e["id"] for e in self.get("/api/events?cursor=", token=token).body["events"]], ["e0", "e9"])
            self.assertEqual([e["id"] for e in self.get("/api/events?cursor=&type=roll", token=token).body["events"]], ["e0", "e9"])

    @unittest.skipIf(sys.version_info < (3, 12), "this Python cannot parse a line so deep for anybody")
    def test_the_dm_does_not_lose_it(self):
        self.odd_log()
        dm, _ = self.seats()
        every = ["e0", *(e["id"] for e in self.ODD), "e9"]
        self.assertEqual(self.ids("/api/events?own=*", token=dm), every)
        self.assertEqual(self.ids("/api/events", token=dm), [i for i in every if i != "e7"])     # its page is not there
        res = self.get("/api/events?cursor=&type=roll", token=dm)
        self.assertEqual([e["id"] for e in res.body["events"]], ["e0", "e1", "e9"])

    @unittest.skipIf(sys.version_info < (3, 12), "this Python cannot parse a line so deep for anybody")
    def test_a_backup_with_such_a_line_still_goes_back(self):
        raw = "[" + ",".join(self.text(r) for r in (line(0), *self.ODD, line(9))) + "]"
        res = self.post("/api/events/restore", raw=raw.encode())
        self.assertEqual((res.status, res.body), (200, {**(res.body or {}), "added": 9}))
        dm, kim = self.seats()
        self.assertEqual(len(self.ids("/api/events?own=*", token=dm)), 9)
        self.assertEqual(self.ids("/api/events", token=kim), ["e0", "e9"])

    @unittest.skipIf(sys.version_info < (3, 12), "this Python cannot parse a record so deep for anybody")
    def test_a_record_so_deep_is_one_damaged_entry(self):
        dm, kim = self.seats()
        for kind in sorted(serve.KINDS):
            with self.subTest(kind):
                folder = self.sandbox.data / kind
                folder.mkdir(exist_ok=True)
                (folder / "bad.json").write_text(self.text({"id": "bad", "name": "b", "notes": "DEEP", "x": "DEEP"}), encoding="utf-8")
                self.assertEqual(self.get(f"/api/{kind}", token=kim).status, 200)
                self.assertEqual([r["id"] for r in self.get(f"/api/{kind}", token=dm).body], ["bad"])
                res = self.put(f"/api/{kind}/bad", {"id": "bad", "name": "z"}, token=dm)
                self.assertIn(res.status, (200, 400), "a save that is not answered")


if __name__ == "__main__":
    unittest.main()
