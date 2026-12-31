"""A file somebody is reading: Windows refuses to replace, rename or delete it.

These raise the refusal by hand, because Linux never does. They show what the
server does about it, not that Windows behaves this way.
"""
from __future__ import annotations

import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import LiveServer, serve, table


def busy(name: str, times: int, only: str):
    """`Path.name` refuses `times` times for files whose name contains `only`."""
    real, asked = getattr(Path, name), []

    def act(self, *args, **kw):
        if only in self.name:
            asked.append(self.name)
            if len(asked) <= times:
                raise PermissionError(13, "Access is denied")
        return real(self, *args, **kw)
    return mock.patch.object(Path, name, act), asked


class BusyFiles(LiveServer):
    def setUp(self):
        super().setUp()
        self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 20}})

    def hp(self):
        return self.get("/api/characters/kim").body["hp"]["current"]

    def test_a_save_waits_for_the_reader_and_lands(self):
        patch, asked = busy("replace", 3, "kim")
        with patch:
            res = self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 5}})
        self.assertEqual((res.status, len(asked), self.hp()), (200, 4, 5))

    def test_a_file_that_stays_busy_is_an_error_and_keeps_the_old_hero(self):
        rev = serve._rev
        patch, asked = busy("replace", 999, "kim")
        with patch:
            res = self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 5}})
        self.assertGreater(len(asked), 3)
        self.assertEqual((res.status, self.hp(), serve._rev), (500, 20, rev))
        self.assertIn("not saved", res.body["error"])
        res = self.put("/api/characters/kim", {"id": "kim", "hp": {"current": 6}})
        self.assertEqual((res.status, self.hp()), (200, 6), "and the lock was let go")

    def test_no_reader_has_the_file_open_while_it_is_swapped(self):
        """Phones refresh the whole time. Counted here, because Linux allows it."""
        real_read, real_swap, reading, met = Path.read_text, Path.replace, [], []

        def read(path, *args, **kw):
            if path.name != "kim.json":
                return real_read(path, *args, **kw)
            reading.append(1)
            time.sleep(.002)
            try:
                return real_read(path, *args, **kw)
            finally:
                reading.pop()

        def swap(path, *args):
            met.append(len(reading))
            return real_swap(path, *args)

        done = threading.Event()
        served = []

        def phone():
            while not done.is_set():
                served.append(self.get("/api/characters/kim").status)
        with mock.patch.object(Path, "read_text", read), mock.patch.object(Path, "replace", swap):
            phones = [threading.Thread(target=phone) for _ in range(4)]
            for t in phones:
                t.start()
            saved = [self.put("/api/characters/kim", {"id": "kim", "hp": {"current": n}}).status
                     for n in range(30)]
            done.set()
            for t in phones:
                t.join()
        self.assertEqual((saved, met), ([200] * 30, [0] * 30))
        self.assertGreater(len(served), 30, "the phones really were reading")
        self.assertEqual(set(served), {200})

    def test_a_delete_does_the_same(self):
        patch, _ = busy("unlink", 2, "kim")
        with patch:
            self.assertEqual(self.request("DELETE", "/api/characters/kim").status, 200)
        self.assertEqual(self.get("/api/characters/kim").status, 404)
        self.put("/api/characters/kim", {"id": "kim"})
        patch, _ = busy("unlink", 999, "kim")
        with patch:
            self.assertEqual(self.request("DELETE", "/api/characters/kim").status, 500)
        self.assertEqual(self.get("/api/characters/kim").status, 200)

    def test_the_table_does_the_same(self):
        patch, _ = busy("replace", 2, "table")
        with patch:
            dm = self.open_table()
        self.assertTrue(table.read()["open"])
        patch, _ = busy("replace", 999, "table")
        with patch:
            res = self.post("/api/table/join", {"code": dm["code"], "name": "Kim"})
        self.assertEqual(res.status, 500)
        patch, _ = busy("read_text", 2, "table")
        with patch:
            self.assertTrue(table.read()["open"], "a busy table is not a closed one")

    def test_a_log_that_cannot_be_set_aside_keeps_its_events(self):
        self.post("/api/events", [{"type": "roll", "id": "a"}])
        patch, _ = busy("rename", 999, "events")
        with mock.patch.object(serve, "MAX_LOG_BYTES", 1), patch:
            self.assertEqual(self.post("/api/events", [{"type": "roll", "id": "b"}]).status, 200)
        self.assertEqual(len(serve.event_files()), 1)
        with mock.patch.object(serve, "MAX_LOG_BYTES", 1):
            self.post("/api/events", [{"type": "roll", "id": "c"}])
        self.assertEqual(len(serve.event_files()), 2)
        self.assertEqual([e["id"] for e in self.get("/api/events?limit=0").body], ["a", "b", "c"])

    def test_the_port_is_not_shared_on_windows(self):
        self.assertEqual(serve.Server.allow_reuse_address, serve.sys.platform != "win32")

    def test_the_start_asks_nobody_for_this_computers_name(self):
        """A Mac can take seconds to find that it has none."""
        with mock.patch("socket.getfqdn", side_effect=AssertionError("asked")):
            srv = serve.Server(("127.0.0.1", 0), serve.Handler)
        self.assertEqual((srv.server_name, srv.server_port), srv.server_address)
        srv.server_close()


if __name__ == "__main__":
    unittest.main()
