"""One damaged file harms only itself, is never saved over, and has a copy.

A power cut, a bad disk or a hand edit. One wrong byte in one hero used to
stop the app for everybody, and saving over a file of zeros left a hero with
hit points and nothing else.
"""
from __future__ import annotations

import errno
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer, QuietHandler, Sandbox, serve, table
import shelf

DAY = 86400
BAD = {
    "one wrong byte": b'{"id": "bad", "name": "K\xffm"}',
    "zeros": bytes(400),
    "empty": b"",
    "cut short": b'{"id": "bad", "name": "Ki',
    "not a record": b"[1, 2]",
    "a number no browser reads": b'{"id": "bad", "hp": NaN}',
    "endless nesting": b'{"a":' * 100000,
    "half an emoji": b'{"id": "bad", "name": "\\ud83d"}',
}


class DamagedRecords(LiveServer):
    def bad(self, kind, data):
        path = self.sandbox.write_record(kind, "bad", {})
        path.write_bytes(data)
        return path

    def test_it_harms_only_itself_and_is_never_saved_over(self):
        for kind in sorted(serve.KINDS):
            self.sandbox.write_record(kind, "good", {"id": "good", "name": "Good"})
            for what, data in BAD.items():
                with self.subTest(kind=kind, what=what):
                    path = self.bad(kind, data)
                    rows = self.get(f"/api/{kind}")
                    self.assertEqual(rows.status, 200)
                    self.assertEqual([(r["id"], r.get("_error")) for r in rows.body],
                                     [("bad", "unreadable"), ("good", None)])
                    self.assertIn("damaged", rows.body[0]["name"])
                    self.assertEqual(self.get(f"/api/{kind}/bad").status, 500)
                    for query in ("", "?changed=hp"):
                        res = self.put(f"/api/{kind}/bad{query}", {"id": "bad", "hp": {"current": 1}})
                        self.assertEqual(res.status, 409)
                        self.assertIn("damaged", res.body["error"])
                        self.assertNotIn("record", res.body)
                    self.assertEqual(path.read_bytes(), data)
                    self.assertEqual(self.put(f"/api/{kind}/good", {"id": "good", "name": "Good"}).status, 200)

    def test_insides_that_break_a_redactor_are_one_damaged_entry(self):
        self.sandbox.write_record("encounters", "bad", {"id": "bad", "started": True, "combatants": 7})
        self.sandbox.write_record("encounters", "good", {"id": "good", "started": True})
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        rows = self.get("/api/encounters", token=kim["token"])
        self.assertEqual([r.get("_error") for r in rows.body], ["unreadable", None])

    def test_the_table_does_not_ask_a_stranger_in_through_a_damaged_hero(self):
        self.bad("characters", bytes(9))
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        table.set_owner(kim["profile"]["id"], "bad")
        self.assertEqual(self.put("/api/characters/bad", {"id": "bad"}).status, 401)
        self.assertEqual(self.put("/api/characters/bad", {"id": "bad"}, token=kim["token"]).status, 409)

    def test_deleting_one_keeps_what_was_in_it(self):
        self.bad("characters", BAD["cut short"])
        self.assertEqual(self.delete("/api/characters/bad").status, 200)
        kept = list((self.sandbox.data / "copies/damaged").iterdir())
        self.assertEqual([p.read_bytes() for p in kept], [BAD["cut short"]])

    def test_damaged_story_lines_harm_only_themselves(self):
        lines = [b'{"id": "a", "type": "roll"}', *(b.replace(b"\n", b"") for b in BAD.values()),
                 b'{"id": "z", "type": "roll"}']
        serve.EVENT_LOG.write_bytes(b"\n".join(lines) + b"\n")
        for path in ("/api/events", "/api/events?limit=0"):
            self.assertEqual([e["id"] for e in self.get(path).body], ["a", "z"], path)

    def test_every_record_is_on_the_disk_before_the_swap(self):
        order = []
        real_sync, real_swap = os.fsync, Path.replace
        with mock.patch.object(os, "fsync", lambda fd: (order.append("sync"), real_sync(fd))), \
                mock.patch.object(Path, "replace", lambda s, t: (order.append("swap"), real_swap(s, t))[1]):
            self.put("/api/characters/new", {"id": "new"})
        self.assertEqual(order[:2], ["sync", "swap"])


class TheShelf(unittest.TestCase):
    def test_a_damaged_list_of_books_is_answered_from_the_last_good_one(self):
        with tempfile.TemporaryDirectory(prefix="toon-anvil-test-") as tmp:
            man = Path(tmp) / "_manifest.json"
            with mock.patch.object(serve, "MANIFEST", man), mock.patch.object(serve, "LIBRARY", Path(tmp)):
                self.assertEqual(serve.read_manifest(), {"processed": {}})
                serve.write_manifest({"processed": {"a": {"file": "A.pdf"}}})
                serve.write_manifest({"processed": {"a": {"file": "A.pdf"}, "b": {"file": "B.pdf"}}})
                for what, data in BAD.items():
                    man.write_bytes(data)
                    self.assertEqual(set(serve.read_manifest()["processed"]), {"a"}, what)
                now = shelf.read_manifest({"manifest": man})
                now["processed"]["c"] = {"file": "C.pdf"}
                shelf.write_manifest(now, {"manifest": man})
                self.assertEqual(set(serve.read_manifest()["processed"]), {"a", "c"})
                self.assertEqual([p.read_bytes() for p in (Path(tmp) / "damaged").iterdir()], [data])


class DailyCopies(LiveServer):
    def setUp(self):
        super().setUp()
        self.copies = self.sandbox.data / "copies"

    def age(self, path, days):
        then = time.time() - days * DAY
        os.utime(path, (then, then))
        return serve.day_of(then)

    def record(self, rid="kim", kind="characters"):
        return self.sandbox.data / kind / f"{rid}.json"

    def listed(self, **kw):
        return self.get("/api/copies", **kw).body["copies"]

    def restore(self, day, rid="kim", kind="characters", time="", **kw):
        return self.post("/api/copies/restore",
                         {"kind": kind, "id": rid, "day": day, "time": time}, **kw)

    def two_days(self):
        """Yesterday Kim had 30 hit points. Today she has 5."""
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 20}})
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 30}})
        yesterday = self.age(self.record(), 1)
        for p in self.copies.glob("*/characters/kim.json"):
            p.unlink()                                   # nothing was kept that day
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 5}})
        return yesterday

    def test_yesterdays_hero_comes_back_over_a_damaged_one(self):
        yesterday = self.two_days()
        self.record().write_bytes(bytes(200))
        row = self.listed()[0]
        self.assertEqual((row["id"], row["now"], row["name"]), ("kim", "damaged", "Kim"))
        self.assertIn(yesterday, [d["day"] for d in row["days"]])
        rev = serve._rev
        res = self.restore(yesterday)
        self.assertEqual(res.status, 200, res.raw)
        self.assertGreater(serve._rev, rev, "every screen is told")
        kim = self.get("/api/characters/kim").body
        self.assertEqual(kim["hp"], {"current": 30})
        self.assertGreater(kim["updatedAt"][:10], yesterday, "newer than what a phone holds")
        self.assertEqual([p.read_bytes() for p in (self.copies / "damaged").iterdir()], [bytes(200)])

    def test_what_a_restore_replaces_can_be_had_back(self):
        yesterday = self.two_days()
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 4}})
        self.assertEqual(self.restore(yesterday).status, 200)
        # Play goes on, past the time a copy of today is written over.
        for copy in self.copies.glob("*/characters/kim*.json"):
            os.utime(copy, (1, 1))
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 29}})
        kept = [d for d in self.listed()[0]["days"] if d.get("time")]
        self.assertEqual([d["day"] for d in kept], [serve.day_of(time.time())])
        self.assertEqual(self.restore(kept[0]["day"], time=kept[0]["time"]).status, 200)
        self.assertEqual(self.get("/api/characters/kim").body["hp"], {"current": 4})

    def test_a_restore_that_cannot_keep_what_it_replaces_is_refused(self):
        yesterday = self.two_days()
        real = serve.write_whole

        def full(path, *args, **kw):
            if "~" in path.name:
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(path, *args, **kw)
        with mock.patch.object(serve, "write_whole", full):
            res = self.restore(yesterday)
        self.assertEqual((res.status, res.body["error"]), (500, "not saved: the disk is full"))
        self.assertEqual(self.get("/api/characters/kim").body["hp"], {"current": 5})

    def test_a_deleted_hero_comes_back(self):
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim"})
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim", "hp": {"current": 3}})
        self.delete("/api/characters/kim")
        row = self.listed()[0]
        self.assertEqual((row["now"], row["name"]), ("gone", "Kim"))
        self.assertEqual(self.restore(row["days"][0]["day"]).status, 200)
        self.assertEqual(self.get("/api/characters/kim").body["hp"], {"current": 3},
                         "as it was last saved, not as it was when today's copy was made")
        self.assertEqual(self.listed(), [], "nothing differs any more")

    def test_each_kind_of_record(self):
        for kind in sorted(serve.COPY_KINDS):
            self.put(f"/api/{kind}/x", {"id": "x", "name": kind})
            self.record("x", kind).write_bytes(b"{")
        rows = {r["kind"]: r for r in self.listed()}
        self.assertEqual(set(rows), set(serve.COPY_KINDS))
        for kind, row in rows.items():
            self.assertEqual(self.restore(row["days"][0]["day"], "x", kind).status, 200, kind)
            self.assertEqual(self.get(f"/api/{kind}/x").body["name"], kind)

    def test_one_campaign_is_being_played(self):
        self.put("/api/campaigns/old", {"id": "old", "active": True})
        self.delete("/api/campaigns/old")
        self.put("/api/campaigns/now", {"id": "now", "active": True})
        self.assertEqual(self.restore(serve.day_of(time.time()), "old", "campaigns").status, 200)
        self.assertEqual({c["id"]: c["active"] for c in self.get("/api/campaigns").body},
                         {"now": True, "old": False})

    def test_only_the_dm_or_somebody_alone(self):
        day = self.two_days()
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for token, status in ((None, 401), (kim["token"], 403), (dm["token"], 200)):
            self.assertEqual(self.get("/api/copies", token=token).status, status)
            self.assertEqual(self.restore(day, token=token).status, status)

    def test_nonsense_is_refused(self):
        self.two_days()
        for body in ({}, {"kind": "characters", "id": "kim", "day": "../../x"},
                     {"kind": "profiles", "id": "kim", "day": "2026-01-01"},
                     {"kind": ["a"], "id": "kim", "day": "2026-01-01"},
                     {"kind": "characters", "id": "kim", "day": "2026-01-01", "time": "../../x"},
                     {"kind": "characters", "id": "../kim", "day": "2026-01-01"}):
            self.assertEqual(self.post("/api/copies/restore", body).status, 400, body)
        self.assertEqual(self.restore("2020-01-01").status, 404)

    def test_no_list_and_no_backup_reads_a_copy(self):
        self.two_days()
        self.assertEqual([h["id"] for h in self.get("/api/characters").body], ["kim"])
        self.assertEqual(self.get("/api/health").body["counts"]["characters"], 1)
        self.assertEqual(serve.event_files(), [])

    def test_a_record_in_play_is_copied_now_and_then_not_every_time(self):
        with mock.patch.object(serve, "write_whole", wraps=table.write_whole) as wrote:
            for n in range(20):
                self.put("/api/characters/kim", {"id": "kim", "hp": {"current": n}})
            self.assertEqual(wrote.call_count, 21)
            day = serve.day_of(time.time())
            copy = self.copies / day / "characters/kim.json"
            then = time.time() - serve.COPY_EVERY - 1
            os.utime(copy, (then, then))
            self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 99}})
        self.assertEqual(json.loads(copy.read_text("utf-8"))["hp"], {"current": 99})

    def test_a_copy_that_fails_does_not_fail_the_save(self):
        self.copies.write_text("in the way")
        self.assertEqual(self.put("/api/characters/kim", {"id": "kim"}).status, 200)
        self.assertEqual(self.get("/api/characters/kim").status, 200)

    def test_starting_copies_whatever_has_none(self):
        self.sandbox.write_record("characters", "old", {"id": "old"})
        self.sandbox.write_record("characters", "bad", {}).write_bytes(b"{")
        month = self.age(self.record("old"), 40)
        serve.copy_all()
        self.assertTrue((self.copies / month / "characters/old.json").exists(),
                        "the only copy of a hero stays, however old")
        self.assertEqual(list(self.copies.glob("*/characters/bad.json")), [])

    def test_two_weeks_and_a_size(self):
        self.put("/api/characters/kim", {"id": "kim"})
        for p in self.copies.glob("2*"):
            serve.shutil.rmtree(p)
        with serve._write_lock:
            for days in range(30):
                serve.keep_copy("characters", "kim", "x" * 1000, time.time() - days * DAY)
                serve.keep_copy("characters", "deleted", "x" * 1000, time.time() - days * DAY)
        while serve._tidying.locked():
            time.sleep(.01)
        serve.tidy_copies(self.sandbox.data)
        oldest = min(day for day, *_ in serve.copy_files(self.sandbox.data))
        self.assertEqual(oldest, serve.day_of(time.time() - 14 * DAY))
        self.assertEqual(len(list(self.copies.glob("2*"))), 15, "today and 14 days before it")
        with mock.patch.object(serve, "COPY_BYTES", 4000):
            serve.tidy_copies(self.sandbox.data)
        left = [(day, rid) for day, _, rid, _ in serve.copy_files(self.sandbox.data)]
        self.assertEqual(len(left), 4)
        self.assertIn((serve.day_of(time.time()), "kim"), left, "the newest is the last to go")


class NoRoom(LiveServer):
    """A full disk, imitated: writing raises what a full disk raises."""

    def full(self, only=""):
        real = Path.open

        def opened(path, mode="r", *args, **kw):
            fh = real(path, mode, *args, **kw)
            if only in path.name and ("w" in mode or "a" in mode):
                write, close = fh.write, fh.close
                fh = mock.MagicMock(wraps=fh)
                fh.__enter__.return_value = fh
                # Windows will not delete a file that is still open.
                fh.__exit__.side_effect = lambda *_: close()

                def half(data):
                    if len(data) > 40:
                        return write(data[:len(data) // 2])
                    raise OSError(errno.ENOSPC, "No space left on device")
                fh.write = half if "b" in mode else mock.Mock(
                    side_effect=OSError(errno.ENOSPC, "No space left on device"))
            return fh
        return mock.patch.object(Path, "open", opened)

    def test_a_record(self):
        self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 20}})
        with self.full():
            res = self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 5}})
        self.assertEqual((res.status, res.body["error"]), (500, "not saved: the disk is full"))
        self.assertEqual(self.get("/api/characters/kim").body["hp"], {"current": 20})
        self.assertEqual(list(self.sandbox.data.glob("characters/*.tmp")), [])

    def test_the_story_and_the_first_line_after_there_is_room(self):
        self.post("/api/events", [{"type": "roll", "id": "a"}])
        with self.full("events"):
            res = self.post("/api/events", [{"type": "journal", "id": "b", "summary": "x" * 500}])
        self.assertEqual((res.status, res.body["error"]), (500, "not saved: the disk is full"))
        self.assertTrue(serve.EVENT_LOG.read_bytes().endswith(b"}\n"), "no half line is left")
        self.assertEqual(self.post("/api/events", [{"type": "roll", "id": "c"}]).status, 200)
        self.assertEqual([e["id"] for e in self.get("/api/events").body], ["a", "c"])

    def test_the_table(self):
        with self.full("table"):
            res = self.post("/api/table/open", {})
        self.assertEqual(res.status, 500)
        self.assertIn("disk is full", res.body["error"])


class CutOff(LiveServer):
    def test_the_entry_after_half_a_line_is_kept(self):
        for torn in (b'{"id": "x", "type": "ro', b"\0" * 50, "é".encode()[:1]):
            serve.EVENT_LOG.write_bytes(b'{"id": "a", "type": "roll"}\n' + torn)
            res = self.post("/api/events", [{"id": "promise", "type": "journal"}])
            self.assertEqual(res.body["written"], 1)
            for path in ("/api/events", "/api/events?limit=0"):
                self.assertEqual([e["id"] for e in self.get(path).body], ["a", "promise"])
            got = self.get("/api/events?cursor=").body["events"]
            self.assertEqual([e["id"] for e in got], ["a", "promise"])


if __name__ == "__main__":
    unittest.main()
