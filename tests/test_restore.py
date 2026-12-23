"""Putting a backup's Story back: nothing lost, doubled, or rewritten."""
from __future__ import annotations

import unittest
from urllib.parse import quote

from tests._harness import LiveServer, Sandbox, serve, table


def ev(ts, i="e1", **k):
    return {"id": i, "type": "roll", "ts": ts, **k}


class RestoreEvents(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)

    def all(self):
        return [e["ts"][:10] for e in serve.read_events(lambda _: True, 0)]

    def test_history_goes_first_and_the_live_log_is_untouched(self):
        live = '{"id": "e1", "type": "roll", "ts": "2026-03-01T00:00:00Z"}\n'
        serve.EVENT_LOG.write_text(live, encoding="utf-8")
        old = [ev("2026-02-01T00:00:00Z"), ev("2026-01-01T00:00:00Z")]
        self.assertEqual(serve.restore_events(old), 2)
        self.assertEqual(self.all(), ["2026-01-01", "2026-02-01", "2026-03-01"])
        self.assertEqual(serve.EVENT_LOG.read_text(encoding="utf-8"), live)

    def test_twice_is_once(self):
        old = [ev("2026-01-01T00:00:00Z"), ev("2026-01-08T00:00:00Z")]
        self.assertEqual(serve.restore_events(old), 2)
        self.assertEqual(serve.restore_events(old), 0)
        self.assertEqual(len(self.all()), 2)

    def test_a_strange_date_cannot_choose_the_path(self):
        serve.restore_events([ev("../../../etc/x"), ev(None, "e2")])
        self.assertEqual(len(list(self.box.data.glob("events-*.jsonl"))), 1)
        self.assertEqual(len(serve.read_events(lambda _: True, 0)), 2)


class RestoreRoute(LiveServer):
    def test_a_reader_starts_over_and_an_open_table_refuses(self):
        self.post("/api/events", [ev("2026-03-01T00:00:00Z")])
        first = self.get("/api/events?cursor=").body
        out = self.post("/api/events/restore", [ev("2026-01-01T00:00:00Z")])
        self.assertEqual((out.status, out.body["added"]), (200, 1))
        then = self.get(f"/api/events?cursor={quote(first['cursor'])}").body
        self.assertTrue(then["reset"])
        self.assertEqual(len(then["events"]), 2)
        again = self.get(f"/api/events?cursor={quote(then['cursor'])}").body
        self.assertEqual((again["reset"], again["events"]), (False, []))
        self.assertEqual(self.post("/api/events/restore", raw=b'"nope"').status, 400)
        dm = self.open_table()
        for token in (None, dm["token"]):
            res = self.post("/api/events/restore", [ev("x")], token=token)
            self.assertEqual(res.status, 403)


class TwoHandsOnOneHero(LiveServer):
    """The player takes a hit while the DM hands out loot."""

    def setUp(self):
        super().setUp()
        self.hero = {"id": "kim", "hp": {"current": 20}, "currency": {"gp": 1}, "notes": "x"}
        self.put("/api/characters/kim", self.hero)

    def test_each_writes_only_what_they_changed(self):
        self.put("/api/characters/kim?changed=hp", {**self.hero, "hp": {"current": 5}})
        res = self.put("/api/characters/kim?changed=currency",
                       {**self.hero, "currency": {"gp": 900}})
        self.assertEqual(res.body["record"]["hp"], {"current": 5})
        kept = self.get("/api/characters/kim").body
        self.assertEqual((kept["hp"], kept["currency"]), ({"current": 5}, {"gp": 900}))

    def test_a_field_that_was_removed_goes(self):
        self.put("/api/characters/kim?changed=notes", {"id": "kim"})
        kept = self.get("/api/characters/kim").body
        self.assertNotIn("notes", kept)
        self.assertEqual(kept["currency"], {"gp": 1})

    def test_the_merged_record_is_the_one_judged(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        self.post("/api/table/claim", {"characterId": "kim"}, token=kim["token"])
        table.set_forge(False)
        res = self.put("/api/characters/kim?changed=classes",
                       {**self.hero, "classes": [{"class": "wizard", "level": 20}]},
                       token=kim["token"])
        self.assertEqual(res.status, 403)
        stranger = self.join(dm["code"], "Ren")
        res = self.put("/api/characters/kim?changed=hp", self.hero, token=stranger["token"])
        self.assertEqual(res.status, 403)
        self.assertIn("somebody else", res.body["error"])


if __name__ == "__main__":
    unittest.main()
