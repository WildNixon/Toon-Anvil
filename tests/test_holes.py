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


if __name__ == "__main__":
    unittest.main()
