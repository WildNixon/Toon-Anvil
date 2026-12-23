"""What an independent review of the table got past the server, one test each.

Every one of these was done to a running server first. They are the requests
the app never sends: another website's, a stranger's, a crafted hero.
"""
from __future__ import annotations

import json
import unittest

from tests._harness import LiveServer, serve, table


class OtherWebsites(LiveServer):
    """A page open in the DM's browser arrives from 127.0.0.1, like the DM."""

    EVIL = {"Origin": "https://evil.example"}

    def test_a_page_from_elsewhere_gets_nothing(self):
        self.put("/api/characters/kim", {"id": "kim"})
        for method, path, body in (
                ("GET", "/api/table", None), ("POST", "/api/table/open", {}),
                ("GET", "/api/campaigns", None), ("DELETE", "/api/characters/kim", None),
                ("PUT", "/api/characters/kim", {"id": "kim", "name": "x"}),
                ("POST", "/api/quit", {}), ("OPTIONS", "/api/table/open", None)):
            with self.subTest(path):
                res = self.request(method, path, body, headers=self.EVIL)
                self.assertEqual(res.status, 403)
                self.assertNotIn("Access-Control-Allow-Origin", res.headers)
        self.assertEqual(self.get("/api/characters/kim").status, 200, "still here, still running")
        self.assertFalse(table.read()["open"])

    def test_other_ways_of_being_elsewhere(self):
        for headers in ({"Origin": "null"}, {"Origin": "http://127.0.0.1:1"},
                        {"Origin": f"https://evil.example:{self.port}"},
                        # A site that has pointed its own name at this machine.
                        {"Host": f"evil.example:{self.port}",
                         "Origin": f"http://evil.example:{self.port}"},
                        {"Host": f"evil.example:{self.port}"}):
            with self.subTest(headers):
                self.assertEqual(self.get("/api/table", headers=headers).status, 403)

    def test_the_app_itself_is_let_in(self):
        p = self.port
        for host, origin in ((f"127.0.0.1:{p}", f"http://127.0.0.1:{p}"),
                             (f"localhost:{p}", f"http://localhost:{p}"),
                             (f"127.0.0.1:{p}", f"http://localhost:{p}"),
                             (f"192.168.1.20:{p}", f"http://192.168.1.20:{p}"),
                             (f"dms-laptop:{p}", f"http://dms-laptop:{p}"),
                             (f"dms-laptop.local:{p}", f"http://dms-laptop.local:{p}"),
                             (f"[::1]:{p}", f"http://[::1]:{p}"),
                             (f"127.0.0.1:{p}", None)):
            with self.subTest(origin):
                headers = {"Host": host, **({"Origin": origin} if origin else {})}
                self.assertEqual(self.get("/api/table", headers=headers).status, 200)
        ext = {"Origin": "chrome-extension://abcdef"}
        res = self.get("/api/health", headers=ext)
        self.assertEqual((res.status, res.headers.get("Access-Control-Allow-Origin")),
                         (200, ext["Origin"]))
        # Every header the app adds has to be on the list, or the browser
        # refuses the call before it is made.
        asked = self.request("OPTIONS", "/api/health", None, headers=ext)
        allowed = asked.headers["Access-Control-Allow-Headers"].lower()
        for name in ("X-Toon-Token", "X-Toon-Client", "X-Filename"):
            self.assertIn(name.lower(), allowed)


class Hidden(LiveServer):
    def setUp(self):
        super().setUp()
        self.dm = self.open_table()
        self.kim = self.join(self.dm["code"], "Kim")

    def test_a_region_does_not_carry_the_page_it_came_from(self):
        self.put("/api/campaigns/c", {"id": "c", "regions": [
            {"id": "r", "name": "Mill", "terrain": "forest", "note": "THE DUKE IS THE LICH"}]},
            token=self.dm["token"])
        for token in (self.kim["token"], None):
            for path in ("/api/campaigns", "/api/campaigns/c"):
                res = self.get(path, token=token)
                self.assertNotIn(b"LICH", res.raw)
                self.assertIn(b"Mill", res.raw, "the region itself is no secret")
        self.assertIn(b"LICH", self.get("/api/campaigns/c", token=self.dm["token"]).raw)

    def test_books_are_the_dms(self):
        for path in ("/api/library", "/api/drop", "/api/shelf", "/api/shelf/sections/x",
                     "/library/extracted/x/y.json", "/library/inbox/x.txt", "/drop/drop/x.txt"):
            with self.subTest(path):
                self.assertEqual(self.get(path).status, 401)
                self.assertEqual(self.get(path, token=self.kim["token"]).status, 403)
                self.assertNotIn(self.get(path, token=self.dm["token"]).status, (401, 403))

    def test_closing_the_table_ends_its_fight(self):
        self.put("/api/encounters/current", {"id": "current", "round": 4}, token=self.dm["token"])
        self.put("/api/encounters/saved", {"id": "saved"}, token=self.dm["token"])
        self.post("/api/table/close", {}, token=self.dm["token"])
        self.assertEqual(self.get("/api/encounters/current").status, 404)
        self.assertEqual(self.get("/api/encounters/saved").status, 200)


class Bodies(LiveServer):
    def test_a_number_no_browser_can_read_is_refused(self):
        for bad in (b'{"id":"kim","hp":NaN}', b'{"id":"kim","hp":-Infinity}',
                    b'{"id":"kim","hp":1e999}', b'{"id":"kim","name":"\\ud83d"}',
                    b'{"a":' * 100000):
            with self.subTest(bad[:40]):
                self.assertEqual(self.put("/api/characters/kim", raw=bad).status, 400)
                self.assertEqual(self.post("/api/events", raw=bad).status, 400)
        res = self.put("/api/characters/kim", raw=b'{"id":"kim","name":"\\ud83d\\ude00","x":1.5}')
        self.assertEqual(res.status, 200, "a whole emoji is fine")

    def test_odd_values_get_an_answer(self):
        self.assertEqual(self.post("/api/events", {"type": ["roll"]}).status, 400)
        dm = self.open_table()
        res = self.post("/api/table/join", {"code": dm["code"], "name": 7})
        self.assertEqual((res.status, res.body["profile"]["name"]), (200, "7"))
        self.assertEqual(self.post("/api/table/join", {"code": 7, "name": "x"}).status, 403)


class Owners(LiveServer):
    def setUp(self):
        super().setUp()
        self.dm = self.open_table()
        self.alice = self.join(self.dm["code"], "Alice")
        self.bob = self.join(self.dm["code"], "Bob")
        self.sandbox.write_record("characters", "h", {
            "id": "h", "ownerId": self.alice["profile"]["id"],
            "classes": [{"class": "fighter", "level": 3}]})

    def claim(self, who, **more):
        return self.post("/api/table/claim", {"characterId": "h", **more}, token=who["token"]).status

    def hit(self, who):
        return self.put("/api/characters/h?changed=hp", {"id": "h", "hp": {"current": 1}},
                        token=who["token"]).status

    def test_a_hero_that_names_an_owner_is_not_up_for_grabs(self):
        self.assertEqual((self.claim(self.bob), self.hit(self.bob)), (409, 403))
        self.assertEqual((self.claim(self.alice), self.hit(self.alice)), (200, 200))

    def test_a_handover_leaves_one_owner(self):
        self.assertEqual(self.claim(self.dm, profileId=self.bob["profile"]["id"]), 200)
        self.assertEqual((self.hit(self.bob), self.hit(self.alice)), (200, 403))

    def test_the_address_names_the_hero(self):
        self.put("/api/characters/h", {"id": "other", "name": "x"}, token=self.dm["token"])
        self.assertEqual(self.get("/api/characters/h").body["id"], "h")

    def test_a_grant_counts_only_real_levels(self):
        self.claim(self.alice)
        table.set_forge(False)
        self.assertTrue(table.grant_level("h", 4)["ok"] if hasattr(table, "grant_level")
                        else self.post("/api/table/grant", {"characterId": "h", "level": 4},
                                       token=self.dm["token"]).body["ok"])

        def level(*levels):
            return self.put("/api/characters/h?changed=classes", {"id": "h", "classes": [
                {"class": f"c{i}", "level": n} for i, n in enumerate(levels)]},
                token=self.alice["token"]).status
        for odd in ((20, -16), ("20.5",), (3.5,), (None,), (0,), (21,), (True, 3)):
            with self.subTest(odd):
                self.assertEqual(level(*odd), 403)
        self.assertEqual(level(4), 200)


class OnTheWifi(unittest.TestCase):
    """The loopback test is an address, so these ask the handler as a phone."""

    def test_only_the_dms_machine_writes_the_tools_files(self):
        case = LiveServer()
        case.setUp()
        try:
            here = serve.Handler._is_local
            serve.Handler._is_local = lambda self: False
            dm = case.open_table()
            kim = case.join(dm["code"], "Kim")
            for path in ("/api/variant", "/api/vectors", "/api/sim", "/api/appgym"):
                for token in (None, kim["token"]):
                    case.assertEqual(case.post(path, {"id": "x"}, token=token).status, 403, path)
            case.assertEqual(case.post("/api/sim", {"label": "x"}, token=dm["token"]).status, 200)
            case.assertEqual(case.post("/api/pdf", {"sheet": {}}).status, 401)
            case.assertNotEqual(case.post("/api/pdf", {"sheet": {"name": "Kim"}},
                                          token=kim["token"]).status, 401)
        finally:
            serve.Handler._is_local = here
            case.tearDown()


if __name__ == "__main__":
    unittest.main()
