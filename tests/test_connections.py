"""Sleeping laptops, restarts, many phones at once, and how much is sent."""
from __future__ import annotations

import gzip
import http.client
import json
import socket
import threading
import time
import unittest
from unittest import mock
from urllib.parse import quote

from tests._harness import LiveServer, Sandbox, serve


class Sleep(unittest.TestCase):
    """The watchdog with a clock and a nap of our own."""

    def watch(self, naps, seated=True):
        """Take these naps one after another. True if the server was stopped."""
        now, stopped = [1000.0], threading.Event()
        left = list(naps)

        class Over(Exception):
            pass

        def nap(_):
            if not left:
                raise Over
            now[0] += left.pop(0)
        srv = mock.Mock(shutdown=stopped.set)
        with mock.patch.object(serve.time, "time", lambda: now[0]), \
                mock.patch.object(serve.time, "sleep", nap), \
                mock.patch.object(serve, "LAST_SEEN", now[0]), \
                mock.patch.object(serve, "_players_seated", lambda: seated):
            try:
                serve._idle_watch(srv, 120)
                return stopped.wait(2)
            except Over:
                return False

    def test_a_laptop_that_slept_through_dinner_goes_on(self):
        for seated in (True, False):
            self.assertFalse(self.watch([5, 5, 2700, 5, 5], seated))

    def test_a_clock_that_is_set_goes_on(self):
        self.assertFalse(self.watch([5, 86400, 5], False))
        self.assertFalse(self.watch([5, -86400, 5], False))

    def test_real_silence_still_stops_it(self):
        self.assertTrue(self.watch([5] * 30, seated=False))
        self.assertFalse(self.watch([5] * 30, seated=True))
        self.assertTrue(self.watch([5] * 400, seated=True))
        self.assertTrue(self.watch([5, 2700] + [5] * 30, seated=False))
        # and after a clock set back, silence is counted from there
        self.assertTrue(self.watch([5, -86400] + [5] * 30, seated=False))


class Restart(LiveServer):
    def test_a_phone_that_slept_through_one_is_told(self):
        """It last saw change 7. The new run has passed 7, so the number alone
        looks ordinary, and two changes to Kim were never mentioned."""
        for n in range(7):
            serve.bump("events")
        phone = self.get("/api/changes?since=0").body
        serve._changes.clear()
        with mock.patch.object(serve, "_rev", 0), mock.patch.object(serve, "RUN", "another"):
            for n in range(10):
                serve.bump("characters", "kim")
            place = f"since={phone['rev']}&run={phone['run']}"
            now = self.get(f"/api/changes?{place}").body
            self.assertEqual((now["gap"], now["run"]), (True, "another"))
            self.assertIs(self.hello(place)["gap"], True)
            quiet = self.hello("since=10&run=another")
            self.assertEqual((quiet["gap"], quiet["changes"]), (False, []))
            old = self.get(f"/api/changes?since={phone['rev']}").body
            self.assertIs(old["gap"], False, "a page from before this asks as it always did")

    def hello(self, place):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(f"GET /api/stream?{place} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
            got = b""
            while b"\n\n" not in got.partition(b"\r\n\r\n")[2]:
                got += s.recv(65536)
        return json.loads(got.partition(b"data: ")[2].partition(b"\n\n")[0])


class Stream(LiveServer):
    def test_a_change_made_while_the_last_is_told_is_told_too(self):
        """Nobody was waiting for the bell when it rang, so the phone heard of
        it with the next change, or after 20 seconds."""
        real, late = serve.Handler._changes, ["frightened"]

        def telling(handler, items, client):
            if items and late:
                serve.bump("characters", late.pop())
            return real(handler, items, client)
        with mock.patch.object(serve.Handler, "_changes", telling), \
                socket.create_connection(("127.0.0.1", self.port), timeout=3) as s:
            s.sendall(b"GET /api/stream?since=0 HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            got = b""
            while b"hello" not in got:
                got += s.recv(65536)
            serve.bump("characters", "stunned")
            while b"frightened" not in got:
                try:
                    got += s.recv(65536)
                except socket.timeout:
                    self.fail(f"never told of the second change: {got[-300:]!r}")
        self.assertIn(b"stunned", got)
        self.assertEqual(late, [])


class Arriving(unittest.TestCase):
    def test_forty_phones_at_once(self):
        """Nobody is answered yet, so all of them stand in the queue."""
        with Sandbox():
            srv = serve.Server(("127.0.0.1", 0), serve.Handler)
            took, socks = [], []

            def phone():
                begin = time.monotonic()
                s = socket.create_connection(srv.server_address, timeout=5)
                took.append(time.monotonic() - begin)
                socks.append(s)
            try:
                phones = [threading.Thread(target=phone) for _ in range(40)]
                for t in phones:
                    t.start()
                for t in phones:
                    t.join()
            finally:
                for s in socks:
                    s.close()
                srv.server_close()
        self.assertEqual(len(took), 40)
        self.assertLess(max(took), .9)


class Smaller(LiveServer):
    def fetch(self, path, **kw):
        return self.get(path, headers={"Accept-Encoding": "gzip, br"}, **kw)

    def test_compressed_when_asked_and_worth_it(self):
        self.put("/api/campaigns/c", {"id": "c", "lore": [{"text": "The winch house. " * 200}]})
        plain, small = self.get("/api/campaigns/c"), self.fetch("/api/campaigns/c")
        self.assertNotIn("Content-Encoding", plain.headers)
        self.assertEqual(small.headers["Content-Encoding"], "gzip")
        for res in (plain, small):
            self.assertIn("Accept-Encoding", res.headers["Vary"])
        self.assertLess(len(small.raw), len(plain.raw) / 5)
        self.assertEqual(json.loads(gzip.decompress(small.raw)), plain.body)
        self.assertNotIn("Content-Encoding", self.fetch("/api/table").headers, "under a kilobyte")

    def test_a_small_answer_is_not_held_back(self):
        """Its two halves used to wait for each other, 40 ms every time."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        took = []
        for _ in range(15):
            begin = time.perf_counter()
            conn.request("GET", "/api/table")
            conn.getresponse().read()
            took.append(time.perf_counter() - begin)
        conn.close()
        self.assertTrue(serve.Handler.disable_nagle_algorithm)
        self.assertLess(sorted(took)[7], .03)

    def test_a_refusal_is_the_same_either_way(self):
        self.open_table()
        self.assertEqual(self.fetch("/api/copies").status, 401)


class Filters(LiveServer):
    def setUp(self):
        super().setUp()
        self.log = [
            {"id": "a", "type": "roll", "sessionId": "s-1", "ts": "2026-03-01T19:00:00Z"},
            {"id": "b", "type": "purchase", "sessionId": "s-1", "ts": "2026-03-01T19:00:00.500+00:00"},
            {"id": "c", "type": "roll", "sessionId": "s-2", "ts": "2026-03-08T21:00:00+02:00"},
            {"id": "d", "type": "roll", "ts": "whenever"},
            {"id": "e", "type": "clock_advanced", "sessionId": "s-2", "campaignId": "camp",
             "ts": "2026-03-08T20:00:00Z", "payload": {"clockId": "k", "clock": "SECRET"}},
        ]
        serve.EVENT_LOG.write_text("".join(json.dumps(e) + "\n" for e in self.log), "utf-8")

    def ids(self, query, **kw):
        return "".join(e["id"] for e in self.get(f"/api/events?{query}", **kw).body)

    def test_since_and_session(self):
        for query, want in (
                ("", "abcde"), ("session=s-1", "ab"), ("session=nope", ""), ("since=", "abcde"),
                ("since=2026-03-01T19:00:00Z", "abce"), ("since=2026-03-01T19:00:00.1Z", "bce")
                if serve.sys.version_info >= (3, 11) else ("since=2026-03-01T19:00:00.100Z", "bce"),
                ("since=2026-03-08T19:00:00Z", "ce"), ("since=2026-03-08T19:00:01Z", "e"),
                ("since=2026-03-08T21:00:00%2B02:00", "ce"), ("since=2026-03-08T21:00:00+02:00", "ce"),
                ("since=2026-03-01T19:00:00Z&type=roll", "ac"),
                ("since=2026-03-01T19:00:00Z&limit=2", "ce"), ("session=s-2&limit=0", "ce")):
            self.assertEqual(self.ids(query), want, query)
        self.assertEqual(self.get("/api/events?since=yesterday").status, 400)

    def test_a_cursor_takes_the_same_filters(self):
        first = self.get("/api/events?cursor=&type=purchase").body
        self.assertEqual([e["id"] for e in first["events"]], ["b"])
        self.post("/api/events", [{"id": "f", "type": "roll"}, {"id": "g", "type": "purchase"}])
        then = self.get(f"/api/events?cursor={quote(first['cursor'])}&type=purchase").body
        self.assertEqual((then["reset"], [e["id"] for e in then["events"]]), (False, ["g"]))
        self.assertEqual(len(self.get("/api/events?cursor=").body["events"]), 7)

    def test_a_filter_never_shows_more(self):
        self.sandbox.write_record("campaigns", "camp", {
            "id": "camp", "clocks": [{"id": "k", "label": "SECRET", "public": False}]})
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")["token"]
        for query in ("session=s-2", "since=2026-03-08T00:00:00Z", "type=clock_advanced",
                      "cursor=&session=s-2", "cursor=&since=2026-03-08T00:00:00Z"):
            self.assertNotIn(b"SECRET", self.get(f"/api/events?{query}", token=kim).raw, query)
            self.assertIn(b"SECRET", self.get(f"/api/events?{query}", token=dm["token"]).raw, query)


if __name__ == "__main__":
    unittest.main()
