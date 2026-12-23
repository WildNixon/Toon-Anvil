"""Reading the event log: what a campaign's totals are made of.

NIGHT-1 from the soak: every count was quietly a count of the last N events.
"""
from __future__ import annotations

import json
import unittest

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
        path.write_text("\n".join(want) + "\n", encoding="utf-8")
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
        self.assertEqual(self.follow(at), ([], at, False))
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
        for junk in ("x", "all|", "all|9:9", "all|-1:0", "all|0:-5", "|||"):
            self.assertEqual(self.follow(junk)[::2], (["e0"], True), junk)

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


if __name__ == "__main__":
    unittest.main()
