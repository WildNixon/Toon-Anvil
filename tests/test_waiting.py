"""The other devices on the wifi while no table is open.

"No table" used to mean solo play for everybody: once the DM closed up, any
phone could take the DM's seat, read the secrets and delete the campaign.
"""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import run
from tests._harness import ROOT, LiveServer, QuietHandler, serve, table

FAR = {"X-Test-Far": "1"}
CAMPAIGN = {"id": "c", "name": "C", "lore": [{"title": "SECRET"}],
            "factions": [{"id": "f", "name": "SECRET", "public": False}],
            "clocks": [{"id": "k", "label": "SECRET", "public": False}]}


def is_local(self):
    return "X-Test-Far" not in self.headers


class ThisComputer(unittest.TestCase):
    """Which callers are the machine the server runs on."""

    def test_by_loopback_or_its_own_address_and_nobody_else(self):
        for caller, reached, here in (("127.0.0.1", "127.0.0.1", True), ("::1", "::1", True),
                                      ("localhost", "127.0.0.1", True),
                                      ("192.168.1.20", "192.168.1.20", True),
                                      ("192.168.1.31", "192.168.1.20", False),
                                      ("", "", False)):
            handler = serve.Handler.__new__(serve.Handler)
            handler.client_address = (caller, 5)
            handler.connection = mock.Mock(getsockname=lambda r=reached: (r, 7801))
            self.assertIs(serve.Handler._is_local(handler), here, caller)
        # A connection that is gone cannot say where it reached us.
        handler.client_address = ("10.0.0.5", 5)
        handler.connection.getsockname = mock.Mock(side_effect=OSError)
        self.assertIs(serve.Handler._is_local(handler), False)
        del handler.connection
        self.assertIs(serve.Handler._is_local(handler), False)


class AnotherDevice(LiveServer):
    """Every request with FAR comes from a phone; the rest from this computer."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(QuietHandler, "_is_local", is_local)
        patch.start()
        self.addCleanup(patch.stop)
        self.put("/api/campaigns/c", CAMPAIGN)
        self.put("/api/characters/kim", {"id": "kim", "name": "Kim"})
        self.post("/api/events", [{"type": "journal", "summary": "SECRET"}])

    def far(self, method, path, body=None, **kw):
        return self.request(method, path, body, headers=FAR, **kw)

    def closed(self, res, what=""):
        self.assertEqual((res.status, (res.body or {}).get("error")),
                         (403, "The table is closed."), what)

    def assert_waiting(self):
        table_said = self.far("GET", "/api/table").body
        self.assertIs(table_said["waiting"], True)
        self.assertNotIn("open", table_said)
        for path in ("/api/campaigns", "/api/campaigns/c"):
            res = self.far("GET", path)
            self.assertEqual(res.status, 200)
            self.assertNotIn(b"SECRET", res.raw)
        self.assertEqual(self.far("GET", "/api/characters").body, [])
        for path in ("/api/characters/kim", "/api/events?limit=0", "/api/events?cursor=",
                     "/api/copies", "/api/shelf", "/api/library"):
            self.closed(self.far("GET", path), path)
        for kind in sorted(serve.KINDS):
            self.closed(self.far("PUT", f"/api/{kind}/c", {"id": "c"}), kind)
            self.closed(self.far("DELETE", f"/api/{kind}/c"), kind)
        for path in ("/api/events", "/api/events/restore", "/api/copies/restore", "/api/pdf",
                     "/api/shelf", "/api/shelf/remove", "/api/llm", "/api/keys",
                     "/api/table/claim", "/api/table/grant"):
            self.closed(self.far("POST", path, {"type": "roll"}), path)
        for path in ("/api/table/open", "/api/table/close", "/api/quit"):
            self.assertEqual(self.far("POST", path, {}).status, 403, path)
        self.assertEqual(self.get("/api/campaigns/c").body["lore"], CAMPAIGN["lore"])
        self.assertEqual(len(self.get("/api/characters").body), 1)

    def test_before_and_after_a_table(self):
        self.assert_waiting()
        dm = self.open_table()
        self.assertTrue(self.far("GET", "/api/table").body["open"])
        self.assertNotIn("waiting", self.far("GET", "/api/table").body)
        kim = self.join(dm["code"], "Kim")
        self.assertEqual(self.post("/api/table/close", {}, token=dm["token"]).status, 200)
        self.assert_waiting()
        self.closed(self.far("PUT", "/api/characters/kim", {"id": "kim"}, token=kim["token"]))
        self.closed(self.far("DELETE", "/api/campaigns/c", token=dm["token"]))

    def test_this_computer_is_as_before(self):
        self.assertIs(self.get("/api/table").body["open"], False)
        self.assertNotIn("waiting", self.get("/api/table").body)
        self.assertEqual(self.put("/api/characters/new", {"id": "new"}).status, 200)
        self.assertEqual(self.delete("/api/characters/new").status, 200)
        self.assertEqual(self.post("/api/table/open", {}).status, 200)

    def test_the_connection_survives_a_refusal(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        for _ in range(2):
            conn.request("POST", "/api/events", json.dumps([{"type": "roll"}]), FAR)
            res = conn.getresponse()
            self.assertEqual((res.status, json.loads(res.read())["waiting"]), (403, True))
        conn.close()

    def test_solo_lan_lets_a_second_device_play_alone(self):
        with mock.patch.object(serve, "SOLO_LAN", True):
            self.assertIs(self.far("GET", "/api/table").body["open"], False)
            self.assertIn(b"SECRET", self.far("GET", "/api/campaigns/c").raw)
            self.assertEqual(self.far("PUT", "/api/characters/kim", {"id": "kim"}).status, 200)
            self.assertEqual(self.far("DELETE", "/api/characters/kim").status, 200)
            self.assertEqual(self.far("POST", "/api/table/open", {}).status, 403)
            # A damaged table is not a closed one: there may be five people at it.
            (self.sandbox.data / "table.json").write_bytes(bytes(300))
            self.assert_not_let_in()

    def test_a_damaged_table_is_locked_and_the_dm_can_host_again(self):
        self.open_table()
        for bad in (bytes(300), b"[]", b'{"open": true, "tokens": 7}', b"\xff\xfe"):
            path = self.sandbox.data / "table.json"
            path.write_bytes(bad)
            self.assert_not_let_in()
            self.assertEqual(self.post("/api/table/open", {}).status, 200)
            self.assertTrue(table.read()["open"])
            kept = [p.read_bytes() for p in (self.sandbox.data / "copies/damaged").iterdir()]
            self.assertIn(bad, kept, "the damaged one is kept, not written over")

    def assert_not_let_in(self):
        self.assertTrue(self.far("GET", "/api/table").body["waiting"])
        self.assertNotIn(b"SECRET", self.far("GET", "/api/campaigns").raw)
        self.closed(self.far("DELETE", "/api/campaigns/c"))


class NoSeat(LiveServer):
    def test_a_device_without_a_seat_writes_nothing_in_the_story(self):
        hit = [{"type": "damage_taken", "characterId": "kim", "payload": {"amount": 9999}}]
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        for token in (None, "made-up"):
            res = self.post("/api/events", hit, token=token)
            self.assertEqual((res.status, res.body["needsJoin"]), (401, True))
        self.assertEqual(self.get("/api/events", token=dm["token"]).body, [])
        self.assertEqual(self.post("/api/events", hit, token=kim["token"]).status, 200)
        self.assertEqual(self.post("/api/events", hit, token=dm["token"]).status, 200)


class ComingBack(LiveServer):
    """Leaving, and the DM moving a hero from one player to another."""

    def setUp(self):
        super().setUp()
        self.dm = self.open_table()
        # `ownerId` as well as the claim: a hero names its owner in two places.
        self.sandbox.write_record("characters", "h", {"id": "h", "name": "H", "hp": {"current": 9}})

    def claim(self, token, **more):
        return self.post("/api/table/claim", {"characterId": "h", **more}, token=token)

    def test_leave_frees_the_hero(self):
        kim = self.join(self.dm["code"], "Kim")
        self.assertEqual(self.claim(kim["token"]).status, 200)
        self.sandbox.write_record("characters", "h", {"id": "h", "ownerId": kim["profile"]["id"]})
        ren = self.join(self.dm["code"], "Ren")
        self.assertEqual(self.claim(ren["token"]).status, 409)
        self.assertEqual(self.post("/api/table/leave", {}, token=kim["token"]).status, 200)
        self.assertEqual([p["name"] for p in self.get("/api/table").body["profiles"]], ["DM", "Ren"])
        again = self.join(self.dm["code"], "Kim")
        self.assertEqual(self.claim(again["token"]).status, 200)
        self.assertEqual(self.put("/api/characters/h", {"id": "h"}, token=again["token"]).status, 200)
        self.assertEqual(self.put("/api/characters/h", {"id": "h"}, token=kim["token"]).status, 401)

    def test_the_dm_leaving_does_not_take_the_seat_away(self):
        self.post("/api/table/leave", {}, token=self.dm["token"])
        self.assertIn("p-dm", table.read()["profiles"])

    def test_the_dm_hands_a_hero_over_in_one_step(self):
        kim, ren = (self.join(self.dm["code"], n) for n in ("Kim", "Ren"))
        self.claim(kim["token"])
        self.sandbox.write_record("characters", "h", {"id": "h", "ownerId": kim["profile"]["id"]})
        self.assertEqual(self.claim(ren["token"], profileId=ren["profile"]["id"]).status, 409,
                         "only the DM may")
        self.assertEqual(self.claim(self.dm["token"], profileId=ren["profile"]["id"]).status, 200)
        for who, status in ((ren, 200), (kim, 403)):
            res = self.put("/api/characters/h?changed=hp", {"id": "h", "hp": {"current": 3}},
                           token=who["token"])
            self.assertEqual(res.status, status, who["profile"]["name"])


class AlreadyRunning(LiveServer):
    """`--lan` beside a running solo app used to do nothing and not say so."""

    def test_the_dm_is_told_what_to_do(self):
        def start(*args):
            said = io.StringIO()
            with mock.patch.object(sys, "argv", ["run.py", "--no-browser", "--port",
                                                 str(self.port), *args]), \
                    contextlib.redirect_stdout(said):
                code = run.main()
            return code, said.getvalue()
        self.assertIs(self.get("/api/health").body["lan"], False)
        for flag in ("--lan", "--solo-lan"):
            code, said = start(flag)
            self.assertEqual(code, 1)
            self.assertIn("Phones cannot join", said)
            self.assertIn(f"--stop --port {self.port}", said)
            self.assertIn(f"--lan --port {self.port}", said)
        code, said = start()
        self.assertEqual(code, 0)
        self.assertNotIn("Phones", said)
        self.assertFalse(run.closed_to_phones({"lan": True}, 7801))


class Started(unittest.TestCase):
    """serve.py as a program: the flag, and the line that warns about it."""

    def test_solo_lan_warns(self):
        # Asked for its help only: starting it would use the real data folder.
        out = subprocess.run([sys.executable, str(ROOT / "serve.py"), "--help"],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertIn("--solo-lan", out.stdout)

    def main(self, *args):
        tmp = _tmp()
        self.addCleanup(tmp.cleanup)
        said, box = io.StringIO(), Path(tmp.name)
        with mock.patch.object(sys, "argv", ["serve.py", "--port", "0", *args]), \
                mock.patch.multiple(serve, DATA=box / "data", INBOX=box / "inbox", SOLO_LAN=False,
                                    LIBRARY=box / "library", EXTRACTED=box / "library/extracted",
                                    EVENT_LOG=box / "data/events.jsonl", copy_all=lambda: None), \
                mock.patch.object(serve.Server, "serve_forever", lambda s: time.sleep(0)), \
                contextlib.redirect_stdout(said):
            serve.main()
            return serve.SOLO_LAN, said.getvalue()

    def test_the_warning_is_one_line_and_only_with_the_flag(self):
        on, said = self.main("--solo-lan")
        self.assertTrue(on)
        self.assertEqual(said.count("WARNING"), 1)
        on, said = self.main()
        self.assertFalse(on)
        self.assertNotIn("WARNING", said)


def _tmp():
    import tempfile
    return tempfile.TemporaryDirectory(prefix="toon-anvil-test-")


if __name__ == "__main__":
    unittest.main()
