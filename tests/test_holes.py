"""The holes that docs/PROPOSAL-UNFINISHED.md lists under step 2: each was tried on a server first."""
from __future__ import annotations

import http.client
import json
import unittest
from unittest import mock

from tests._harness import LiveServer, serve, table

FAR = "8.8.4.4"


class ThroughATunnel(LiveServer):
    """B7: a tunnel on the DM's computer calls from 127.0.0.1, like the DM."""

    def test_nothing_it_brings_is_answered(self):
        for name in (*serve.Handler.PASSED_ON, "X-Forwarded-Proto", "Cf-Ray", "Tailscale-User-Login"):
            for ask in (lambda h: self.post("/api/table/open", {"name": "me"}, headers=h),
                        lambda h: self.post("/api/table/join", {"code": "x", "name": "me"}, headers=h),
                        lambda h: self.get("/", headers=h), lambda h: self.get("/api/characters", headers=h)):
                with self.subTest(name):
                    res = ask({name: FAR})
                    self.assertEqual((res.status, res.body), (403, {"error": serve.Handler.THROUGH}))
        self.assertFalse(table.read()["open"])

    def test_an_empty_or_a_local_claim_is_not_believed_either(self):
        for said in ("", "127.0.0.1", "localhost"):
            self.assertEqual(self.get("/api/health", headers={"X-Forwarded-For": said}).status, 403)

    def test_one_that_says_nothing_brings_another_address(self):
        for host in (f"{FAR}:{self.port}", FAR, f"[2001:4860:4860::8844]:{self.port}"):
            with self.subTest(host):
                self.assertEqual(self.post("/api/table/open", {}, headers={"Host": host}).status, 403)
        self.assertFalse(table.read()["open"])

    def test_this_computer_goes_on(self):
        for host in ("localhost", "127.0.0.1", "[::1]", "0.0.0.0", "192.168.1.20", "dm-laptop", "dm-laptop.local"):
            with self.subTest(host):
                self.assertEqual(self.get("/api/health", headers={"Host": f"{host}:{self.port}"}).status, 200)
        self.assertEqual(self.post("/api/table/open", {}).status, 200)

    def test_the_wifi_goes_on(self):
        """A phone calls from its own address, by the address or the name of this computer."""
        dm = self.open_table()
        with mock.patch.object(serve.Handler, "_is_local", lambda _: False):
            for host in ("192.168.1.20", "dm-laptop.local", "dm-laptop"):
                with self.subTest(host):
                    res = self.post("/api/table/join", {"code": dm["code"], "name": "Kim"}, headers={"Host": f"{host}:{self.port}"})
                    self.assertEqual(res.status, 200, res.raw)


class TheNameOfTheAdventure(LiveServer):
    """B5: whoever has not joined does not learn what is played, by its name or by an id made of it."""

    ID, NAME = "camp-the-amber-throne-1a2b", "The Amber Throne"

    def setUp(self):
        super().setUp()
        keep = self.sandbox.write_record
        keep("campaigns", self.ID, {"id": self.ID, "name": self.NAME, "active": True, "day": 3})
        keep("characters", "ann", {"id": "ann", "name": "Ann", "campaignId": self.ID, "making": {"id": "m", "campaignId": self.ID}})
        keep("maps", "m1", {"id": "m1", "name": "Coast", "campaignId": self.ID})
        keep("shops", "s1", {"id": "s1", "name": "Smith", "campaignId": self.ID})
        self.dm = table.open_table("DM", self.ID, self.NAME)
        self.post("/api/events", {"id": "e1", "type": "roll", "payload": {}, "campaignId": self.ID}, token=self.dm["token"])
        self.put(f"/api/campaigns/{self.ID}?changed=day", {"day": 4}, token=self.dm["token"])

    ASKED = ("table", "changes?since=0", "events", "events?cursor=", *sorted(serve.KINDS), "characters/ann", "maps/m1", "shops/s1")

    def test_a_stranger_does_not_hear_it(self):
        for path in self.ASKED:
            with self.subTest(path):
                res = self.get(f"/api/{path}")
                self.assertEqual(res.status, 200)
                self.assertNotIn("amber", res.raw.decode().lower())
        for res in (self.get("/api/campaigns").body[0], self.get(f"/api/campaigns/{self.ID}").body):
            self.assertEqual((res["id"], res["name"], res["day"]), ("the-adventure", "The adventure", 4))
        self.assertEqual(self.get("/api/characters/ann").body["name"], "Ann", "the heroes are there to choose from")
        self.assertIn("campaigns", [c["kind"] for c in self.get("/api/changes?since=0").body["changes"]], "that something changed is said")

    def test_a_seat_does(self):
        token = self.join(self.dm["code"], "Kim")["token"]
        said = self.get("/api/table", token=token).body
        self.assertEqual((said["campaignName"], said["campaignId"]), (self.NAME, self.ID))
        self.assertEqual(self.get("/api/campaigns", token=token).body[0]["name"], self.NAME)
        self.assertEqual(self.get("/api/characters/ann", token=token).body["campaignId"], self.ID)
        self.assertEqual(self.get("/api/events", token=token).body[0]["campaignId"], self.ID)


if __name__ == "__main__":
    unittest.main()
