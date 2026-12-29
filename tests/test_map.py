"""The campaign map: its picture is sent once, and a pin gives nothing away.

The first half asks the server by hand, as a curious player would. The second
drives two screens at one table and counts what goes over the wire.
"""
from __future__ import annotations

import base64
import json
import random
import struct
import unittest
import zlib

import serve
import tests.test_link as link
from tests._harness import LiveServer
from tests.test_words import CAMPAIGN, Screens, setUpModule, tearDownModule  # noqa: F401

SVG = "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='200'><script>alert(1)</script></svg>"


def png(w, h):
    """A picture that does not pack small, the way a real map does not."""
    def part(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    rnd = random.Random(1)
    rows = b"".join(b"\0" + rnd.randbytes(w * 3) for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(rows, 1)) + part(b"IEND", b""))


def data_url(body, kind="image/png"):
    return f"data:{kind};base64,{base64.b64encode(body).decode()}"


SMALL = png(4, 4)


def pin(rid, **more):
    return {"id": rid, "x": 0.5, "y": 0.5, "kind": "npc", "label": rid, "note": "NOTE",
            "regionId": None, "linkId": None, "revealed": True, **more}


def a_map(rid="map-c", image=None, pins=(), **more):
    return {"id": rid, "name": "Salt March", "image": image or data_url(SMALL),
            "w": 4, "h": 4, "pins": list(pins), **more}


class ThePicture(LiveServer):
    def setUp(self):
        super().setUp()
        table = self.open_table()
        self.dm = table["token"]
        self.kim = self.join(table["code"], "Kim")["token"]

    def disk(self, rid="map-c"):
        return json.loads((self.sandbox.data / "maps" / f"{rid}.json").read_text(encoding="utf-8"))

    def test_the_record_says_where_the_picture_is_and_the_picture_is_there(self):
        # Two maps, as 3.0.0 wrote them: nothing here may count on one.
        self.sandbox.write_record("maps", "map-c", a_map())
        self.sandbox.write_record("maps", "other", a_map("other", data_url(png(5, 5))))
        for seat in (self.dm, self.kim):
            got = self.get("/api/maps/map-c", token=seat)
            self.assertNotIn("image", got.body)
            self.assertNotIn(b"base64", got.raw)
            res = self.get(got.body["picture"]["url"], token=seat)
            self.assertEqual((res.status, res.raw), (200, SMALL))
            self.assertEqual(res.headers["Content-Type"], "image/png")
            self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
            # Kept, and asked about each time: a seat can be given up.
            self.assertEqual(res.headers["Cache-Control"], "private, no-cache")
            again = self.get(got.body["picture"]["url"], token=seat,
                             headers={"If-None-Match": res.headers["ETag"]})
            self.assertEqual((again.status, again.raw), (304, b""))
        other = self.get("/api/maps/other", token=self.kim).body["picture"]
        self.assertNotEqual(other["v"], got.body["picture"]["v"])
        # An address without the version, or with an old one, is the same.
        for url in ("/api/maps/map-c/picture", "/api/maps/map-c/picture?v=old"):
            self.assertIn("no-cache", self.get(url, token=self.kim).headers["Cache-Control"])

    def test_a_save_without_a_picture_does_not_lose_it(self):
        whole = a_map(pins=[pin("a")])
        self.put("/api/maps/map-c", whole, token=self.dm)
        light = self.get("/api/maps/map-c", token=self.dm).body
        for path in ("?changed=image", "?changed=image,pins", "?changed=picture", ""):
            for more in ({}, {"image": None}, {"image": ""}):
                with self.subTest(path, **more):
                    res = self.put(f"/api/maps/map-c{path}", {**light, **more}, token=self.dm)
                    self.assertEqual((res.status, self.disk()["image"]), (200, whole["image"]))
                    self.assertEqual(res.body["record"]["picture"] if path else light["picture"], light["picture"])
        other = data_url(png(5, 5))
        self.put("/api/maps/map-c?changed=image", {"image": other}, token=self.dm)
        self.assertEqual(self.disk()["image"], other)

    def test_no_seat_no_picture_by_any_address(self):
        self.sandbox.write_record("maps", "map-c", a_map())
        url = self.get("/api/maps/map-c", token=self.kim).body["picture"]["url"]
        for token in (None, "made-up"):
            res = self.get(url, token=token)
            self.assertEqual(res.status, 403)
            self.assertNotIn(SMALL, res.raw)
            for path in ("/api/maps", "/api/maps/map-c"):
                self.assertNotIn(b"base64", self.get(path, token=token).raw, path)
        self.assertEqual(self.get("/api/maps/nothing/picture", token=self.kim).status, 404)
        self.assertEqual(self.get("/api/maps/..%2Fcampaigns%2Fc/picture", token=self.kim).status, 400)

    def test_a_picture_that_can_hold_a_script_is_never_served_as_one(self):
        cases = {"svg": data_url(SVG.encode(), "image/svg+xml"),
                 "svg-plain": "data:image/svg+xml;charset=utf-8," + SVG.replace("<", "%3C"),
                 "html": data_url(SVG.encode(), "text/html"),
                 "xml": data_url(SVG.encode(), "application/xhtml+xml")}
        for rid, image in cases.items():
            with self.subTest(rid):
                self.sandbox.write_record("maps", rid, a_map(rid, image))
                got = self.get(f"/api/maps/{rid}", token=self.kim).body
                res = self.get(got["picture"]["url"], token=self.kim)
                self.assertEqual((res.status, res.raw.decode()), (200, SVG))
                self.assertEqual(res.headers["Content-Type"], "application/octet-stream")
                self.assertEqual(res.headers["Content-Disposition"], "attachment")
                self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
                self.assertIn("sandbox", res.headers["Content-Security-Policy"])
        # An address on the web, and one nobody can read, stay as they are.
        for rid, image in (("web", "https://example.com/map.png"), ("odd", "data:image/png;base64,@@")):
            self.sandbox.write_record("maps", rid, a_map(rid, image))
            self.assertEqual(self.get(f"/api/maps/{rid}", token=self.kim).body["image"], image)
            self.assertEqual(self.get(f"/api/maps/{rid}/picture", token=self.kim).status, 404)

    def test_saving_a_map_read_without_its_picture_keeps_the_picture(self):
        whole = a_map(pins=[pin("a")])
        self.assertEqual(self.put("/api/maps/map-c", whole, token=self.dm).status, 200)
        light = self.get("/api/maps/map-c", token=self.dm).body
        for path in ("/api/maps/map-c?changed=pins", "/api/maps/map-c"):
            light["pins"][0]["x"] = light["pins"][0]["x"] / 2
            res = self.put(path, light, token=self.dm)
            self.assertEqual(res.status, 200)
            self.assertNotIn(b"base64", res.raw)
            held = self.disk()
            self.assertEqual(held["image"], whole["image"])
            self.assertEqual(held["pins"][0]["x"], light["pins"][0]["x"])
            self.assertNotIn("picture", held)       # 3.0.0's shape, and no other
        # Two hands on one pin: the answer to the second is light as well.
        res = self.put("/api/maps/map-c?changed=pins", {**light, "_was": {"pins": []}}, token=self.dm)
        self.assertEqual(res.status, 409)
        self.assertNotIn(b"base64", res.raw)
        self.assertEqual(res.body["record"]["picture"], light["picture"])

    def test_a_backup_holds_the_whole_map_and_puts_it_back(self):
        whole = a_map(pins=[pin("a", tell="An inn")])
        self.put("/api/maps/map-c", whole, token=self.dm)
        saved = self.get("/api/maps", token=self.dm).body
        self.assertEqual({k: v for k, v in saved[0].items() if k != "updatedAt"}, whole)
        self.delete("/api/maps/map-c", token=self.dm)
        self.put("/api/maps/map-c", saved[0], token=self.dm)
        self.assertEqual(self.disk()["image"], whole["image"])


class WhatAPinOpens(LiveServer):
    def test_a_link_to_something_hidden_is_not_sent(self):
        t = self.open_table()
        kim = self.join(t["code"], "Kim")["token"]
        keep = self.sandbox.write_record
        keep("npcs", "npc-tom", {"id": "npc-tom", "name": "Tom"})
        keep("npcs", "npc-ann", {"id": "npc-ann", "name": "Ann", "shown": True})
        keep("npcs", "npc-vex-traitor", {"id": "npc-vex-traitor", "name": "Vex", "shown": False})
        keep("npcs", "npc-odd-spy", {"id": "npc-odd-spy", "name": "Odd", "shown": None})
        keep("campaigns", "c", {"id": "c", "regions": [{"id": "reg-vale", "name": "Vale"}], "factions": [
            {"id": "fac-wardens", "name": "Wardens", "public": True},
            {"id": "fac-veil", "name": "Veil", "public": False}]})
        cases = [("npc", "npc-tom", True), ("npc", "npc-ann", True), ("npc", "npc-vex-traitor", False),
                 ("npc", "npc-odd-spy", False), ("npc", "npc-gone", False), ("npc", "../campaigns/c", False),
                 ("region", "reg-vale", True), ("region", "reg-gone", False),
                 ("faction", "fac-wardens", True), ("faction", "fac-veil", False),
                 ("page", "npc-tom", False), (None, "npc-vex-traitor", False), ("npc", ["npc-tom"], False)]
        keep("maps", "map-c", a_map(pins=[
            *(pin(f"p{i}", linkKind=k, linkId=rid, tell="An inn") for i, (k, rid, _) in enumerate(cases)),
            pin("unshown", revealed=False, tell="HIDDENTELL", linkKind="npc", linkId="npc-tom")]))
        for path in ("/api/maps/map-c", "/api/maps"):
            res = self.get(path, token=kim)
            for secret in ("vex", "spy", "veil", "gone", "NOTE", "HIDDENTELL", "unshown"):
                self.assertNotIn(secret, res.raw.decode(), path)
            pins = (res.body[0] if path == "/api/maps" else res.body)["pins"]
            self.assertEqual(len(pins), len(cases))
            for (kind, rid, open_), got in zip(cases, pins):
                self.assertEqual(got["tell"], "An inn")
                self.assertEqual((got.get("linkKind"), got.get("linkId")),
                                 (kind, rid) if open_ else (None, None))
                self.assertEqual("linkId" in got, open_)
        mine = self.get("/api/maps/map-c", token=t["token"]).body["pins"]
        self.assertEqual(mine[2]["linkId"], "npc-vex-traitor")
        self.assertEqual(mine[2]["note"], "NOTE")


class Drawn(Screens):
    """A desk and a phone at one table, and what goes between them."""

    def setUp(self):
        super().setUp()
        self.host()
        self.kim = self.seat("Kim")
        self.keep("npcs", {"id": "npc-tom", "name": "Tom Reed", "where": "The winch house"})
        self.keep("campaigns", {**CAMPAIGN, "mapId": "map-c",
                                "factions": [{"id": "fac-veil", "name": "The Veil", "standing": 0}]})

    def wire(self, page):
        """Every request from here on that got its answer."""
        seen = []
        page.on("requestfinished", lambda r: seen.append(r))
        return seen

    def paths(self, seen):
        return [r.url.removeprefix(self.base) for r in seen]

    def size(self, seen):
        """Bytes both ways, without the heads."""
        return sum(s["responseBodySize"] + s["requestBodySize"] for s in (r.sizes() for r in list(seen)))

    def drawn(self, page):
        page.wait_for_function("() => document.querySelector('.map-img')?.naturalWidth > 1")

    def fight(self, n):
        self.put("/api/encounters/current", {
            "id": "current", "name": "F", "started": True, "round": n, "turn": 0, "combatants": [
                {"id": "c1", "name": "Goblin", "side": "enemy", "kind": "monster", "hp": 20 - n,
                 "hpMax": 20, "init": 3, "x": 0.1, "y": 0.1, "conditions": []}]}, token=self.dm)

    def big(self, pins):
        self.keep("maps", a_map(image=data_url(png(1000, 1000)), pins=pins) | {"w": 1000, "h": 1000})


class OnTheTable(Drawn):
    """Two screens, one map of 3 MB."""

    def test_six_blows_and_a_pin_drop_send_no_picture(self):
        self.big([pin("mill", label="Old mill", x=0.1, y=0.2)])
        self.fight(0)
        phone = self.open("table", token=self.kim)
        first = self.wire(phone)
        phone.click("[data-door='map']")
        self.drawn(phone)
        phone.wait_for_timeout(300)
        self.assertEqual(len([p for p in self.paths(first) if "/picture" in p]), 1)
        sent = self.wire(phone)
        for n in range(1, 7):
            self.fight(n)
            phone.wait_for_timeout(400)
        self.assertGreaterEqual(len([p for p in self.paths(sent) if "encounters" in p]), 6, "the blows arrived")
        self.assertLess(self.size(sent), 100_000)
        self.assertEqual([p for p in self.paths(sent) if "/maps" in p], [])

        desk = self.open("dm-deck", role="dm", token=self.dm)
        self.drawn(desk)
        desk.locator(".map-frame").scroll_into_view_if_needed()
        box = desk.locator(".map-pin").bounding_box()
        moved, seen = self.wire(desk), self.wire(phone)
        desk.mouse.move(box["x"] + 8, box["y"] + 8)
        desk.mouse.down()
        desk.mouse.move(box["x"] + 60, box["y"] + 60, steps=4)
        desk.mouse.up()
        self.came(lambda: self.disk("maps", "map-c")["pins"][0]["x"] > 0.1, True)
        phone.wait_for_function("() => parseFloat(document.querySelector('.map-pin').style.left) > 11")
        desk.wait_for_timeout(500)
        self.assertTrue([p for p in self.paths(moved) if "/maps/map-c?changed=pins" in p], "it was saved")
        # Not the rulebook: Campaign is on the one screen now, which reads the spells once.
        self.assertLess(self.size([r for r in moved if "/data/compendium/" not in r.url]), 20_000)
        self.assertLess(self.size(seen), 20_000)
        self.assertEqual(len(base64.b64decode(self.disk("maps", "map-c")["image"].split(",")[1])),
                         len(png(1000, 1000)))
        # With the server gone, the map stays through a redraw.
        self.press(phone, "Later", ".card-up")                  # that there is a fight
        phone.route("**/api/**", lambda r: r.abort())
        phone.click(".f-back")
        phone.click("[data-door='numbers']")
        phone.click(".f-back")
        phone.click("[data-door='map']")
        self.drawn(phone)
        phone.unroute("**/api/**")
        # And after a reload it is there again.
        phone.reload()
        phone.click("[data-door='map']")
        self.drawn(phone)
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_a_browser_that_left_cannot_open_the_picture_again(self):
        self.keep("maps", a_map())
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='map']")
        self.drawn(phone)
        url = self.get("/api/maps/map-c", token=self.kim).body["picture"]["url"]
        ask = """([url, seat]) => fetch(url, { headers: seat ? { 'X-Toon-Token': seat } : {} })
                 .then((r) => r.status)"""
        self.assertEqual(phone.evaluate(ask, [url, self.kim]), 200)
        for seat in (None, self.kim):
            if seat:
                self.post("/api/table/leave", {}, token=seat)
            self.assertEqual(phone.evaluate(ask, [url, seat]), 403)

    def test_an_older_svg_map_still_shows_and_not_as_the_app(self):
        self.keep("maps", a_map(image=data_url(SVG.encode(), "image/svg+xml")))
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='map']")
        self.drawn(phone)
        self.assertTrue(phone.get_attribute(".map-img", "src").startswith("data:image/svg+xml"))

    def test_a_picture_that_did_not_come_can_be_asked_for_again(self):
        self.big([])
        phone = self.page(token=self.kim, last="kim")
        phone.route("**/picture?**", lambda r: r.abort())
        phone.goto(f"{self.base}/#table")
        phone.click("[data-door='map']")
        self.shows(phone, "The picture of the map did not load.", "main")
        phone.unroute("**/picture?**")
        self.press(phone, "Try again")
        self.drawn(phone)

    def test_a_note_and_what_a_pin_opens(self):
        self.big([pin("mill", label="Old mill", kind="location", x=0.2, y=0.2, note="")])
        desk = self.open("dm-deck", role="dm", token=self.dm)
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='map']")
        for page in (desk, phone):
            self.drawn(page)
            page.locator(".map-pin").focus()
            page.keyboard.press("Enter")
        now = lambda: self.disk("maps", "map-c")["pins"][0]             # noqa: E731
        desk.fill("textarea[aria-label='Your note']", "Smugglers below")
        # Somebody else's change redraws the Deck, and the words stay.
        self.post("/api/table/join", {"code": self.code, "name": "Bo"})
        self.put("/api/campaigns/c?changed=day", {"day": 40}, token=self.dm)
        self.shows(desk, "40", "main")
        self.assertEqual(desk.input_value("textarea[aria-label='Your note']"), "Smugglers below")
        # Not saved: it says so, and leaving the field again sends it.
        self.cut(desk)
        desk.press("textarea[aria-label='Your note']", "Tab")
        self.told(desk, "Not saved")
        self.assertEqual(desk.input_value("textarea[aria-label='Your note']"), "Smugglers below")
        self.mend(desk)
        desk.focus("textarea[aria-label='Your note']")
        desk.press("textarea[aria-label='Your note']", "Tab")
        self.came(lambda: now()["note"], "Smugglers below")
        desk.fill("textarea[aria-label='What players read']", "A wheel that never turns.")
        desk.press("textarea[aria-label='What players read']", "Tab")
        desk.select_option("select[aria-label='Opens']", "npc:npc-tom")
        self.came(lambda: (now().get("linkKind"), now().get("linkId")), ("npc", "npc-tom"))
        # The player has the card open through all of it.
        self.shows(phone, "A wheel that never turns.", ".map-editor")
        self.shows(phone, "Tom Reed", ".map-editor")
        self.assertIn("Place", phone.inner_text(".map-editor"))
        self.assertNotIn("Smugglers", phone.content())
        # A faction they do not know of: the card names nothing.
        desk.select_option("select[aria-label='Opens']", "faction:fac-veil")
        phone.wait_for_function("() => !document.querySelector('.map-editor').innerText.includes('Tom Reed')")
        self.assertNotIn("eil", phone.inner_text(".map-editor"))
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_a_note_left_while_the_deck_is_reading_is_saved(self):
        self.big([pin("mill", note="")])
        desk = self.open("dm-deck", role="dm", token=self.dm)
        self.drawn(desk)
        desk.click(".map-pin")
        desk.fill("textarea[aria-label='Your note']", "Smugglers below")
        # The newer map has been read, and the screen waits for the log.
        held = []
        desk.route("**/api/events?**", lambda r: held.append(r))
        self.put("/api/campaigns/c?changed=day", {"day": 40}, token=self.dm)
        self.came(lambda: len(held) > 0, True)
        desk.press("textarea[aria-label='Your note']", "Tab")
        self.came(lambda: self.disk("maps", "map-c")["pins"][0]["note"], "Smugglers below")
        desk.unroute("**/api/events?**")          # which lets them through
        self.shows(desk, "40", "main")
        desk.wait_for_timeout(400)
        self.assertEqual(desk.input_value("textarea[aria-label='Your note']"), "Smugglers below")
        self.assertEqual(desk.crashed, [])


if __name__ == "__main__":
    unittest.main()
