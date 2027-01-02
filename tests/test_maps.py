"""Several maps, one inside another (3.5 plan, B8): which of them a player may
know of, asked for by hand; and the DM's desk, the Stage and a phone, in a
browser, going between them.
"""
from __future__ import annotations

import base64
import json
import time
import unittest

from tests._harness import table
from tests.test_map import Drawn, a_map, data_url, pin, png
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, setUpModule, tearDownModule  # noqa: F401

PIC = png(6, 6)
# As big as a map is on a phone, since a pin hangs on the picture's edges.
SHEETS = [data_url(png(320 + n, 240)) for n in range(4)]


def crypt(pins=None, **more):
    return a_map("map-crypt-of-vex", data_url(PIC), pins or [pin("bones", label="Vex's bones")],
                 **{"name": "Crypt of Vex", "campaignId": "c", "shown": False, "order": 1, **more})


def to(rid, kind="map"):
    return {"linkKind": kind, "linkId": rid}


class WhichMaps(Seated):
    def setUp(self):
        super().setUp()
        self.keep = self.sandbox.write_record
        self.keep("maps", "map-c", a_map(pins=[pin("door", **to("map-crypt-of-vex"))]))
        self.keep("campaigns", "c", {**CAMPAIGN, "mapId": "map-c"})

    def file(self, **more):
        res = self.put("/api/maps/map-crypt-of-vex", crypt(**more), token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def no_vex(self, res):
        for word in (b"vex", b"Vex", base64.b64encode(PIC), PIC):
            self.assertNotIn(word, res.raw)

    def test_a_hidden_map_is_not_there_by_any_address(self):
        self.file()
        self.assertEqual(len(self.get("/api/maps", token=self.dm).body), 2)
        for token in (self.ann, None):
            for path in ("", "/map-crypt-of-vex", "/map-crypt-of-vex/picture", "/map-crypt-of-vex/picture?v=x"):
                res, none = (self.get("/api/maps" + p, token=token) for p in (path, path.replace("crypt-of-vex", "none")))
                self.no_vex(res)
                self.assertEqual((res.status, res.raw), (none.status, none.raw), path)
            for path in ("/api/maps?light=1", "/api/maps/map-c", "/api/changes?since=0", "/api/health"):
                self.no_vex(self.get(path, token=token))
            self.assertNotIn("maps", self.get("/api/health", token=token).body.get("records", {}))
        self.assertIn("maps", [c["kind"] for c in self.get("/api/changes?since=0", token=self.ann).body["changes"]])
        # Neither may a player write to find out.
        for method in (self.put, self.delete):
            args = [crypt()] if method == self.put else []
            self.no_vex(method("/api/maps/map-crypt-of-vex", *args, token=self.ann))
        self.assertEqual(self.get("/api/maps/map-crypt-of-vex", token=self.dm).body["name"], "Crypt of Vex")

    def test_only_a_plain_yes_shows_it_and_one_from_before_is_as_it_was(self):
        for value, there in ((True, 2), (False, 1), (None, 1), ("true", 1), (1, 1)):
            self.file(shown=value)
            self.assertEqual(len(self.get("/api/maps", token=self.ann).body), there, value)
            pins = self.get("/api/maps/map-c", token=self.ann).body["pins"]
            self.assertEqual(pins[0].get("linkId"), "map-crypt-of-vex" if there == 2 else None)
        self.file(shown=True)
        self.assertIn(b"map-crypt-of-vex", self.get("/api/changes?since=0", token=self.ann).raw)
        self.assertEqual(self.get(self.get("/api/maps/map-crypt-of-vex", token=self.ann).body["picture"]["url"],
                                  token=self.ann).raw, PIC)

    def test_a_damaged_one_is_not_named(self):
        self.file()
        (self.sandbox.data / "maps/map-crypt-of-vex.json").write_text("{", encoding="utf-8")
        self.no_vex(self.get("/api/maps", token=self.ann))
        self.no_vex(self.get("/api/maps?light=1", token=self.ann))
        self.assertEqual(self.get("/api/maps/map-crypt-of-vex", token=self.ann).status, 404)

    def test_the_campaign_and_the_fight_do_not_name_it(self):
        self.file()
        self.keep("campaigns", "c", {**CAMPAIGN, "mapId": "map-crypt-of-vex"})
        self.keep("encounters", "current", {"id": "current", "started": True, "combatants": [
            {"id": "c1", "kind": "pc", "name": "Ann", "x": .3, "y": .4, "mapId": "map-crypt-of-vex"},
            {"id": "c2", "kind": "monster", "name": "Rat", "x": .1, "y": .2, "mapId": "map-c"},
            {"id": "c3", "kind": "monster", "name": "Bat", "x": .5, "y": .6}]})
        for path in ("/api/campaigns", "/api/campaigns/c", "/api/encounters", "/api/encounters/current"):
            self.no_vex(self.get(path, token=self.ann))
        self.assertIsNone(self.get("/api/campaigns/c", token=self.ann).body["mapId"])
        them = self.get("/api/encounters/current", token=self.ann).body["combatants"]
        self.assertEqual([(c.get("x"), c.get("mapId")) for c in them], [(None, None), (.1, "map-c"), (.5, None)])
        self.file(shown=True)
        self.assertEqual(self.get("/api/campaigns/c", token=self.ann).body["mapId"], "map-crypt-of-vex")
        self.assertEqual(self.get("/api/encounters/current", token=self.ann).body["combatants"][0]["x"], .3)

    def test_the_light_list(self):
        self.file(pins=[pin("up", **to("map-c")), pin("hid", revealed=False, **to("map-z")), pin("us", kind="party")])
        rows = {m["id"]: m for m in self.get("/api/maps?light=1", token=self.dm).body}
        self.assertEqual(rows["map-c"], {"id": "map-c", "name": "Salt March", "opens": ["map-crypt-of-vex"], "party": False})
        self.assertEqual({k: v for k, v in rows["map-crypt-of-vex"].items() if k != "updatedAt"},
                         {"id": "map-crypt-of-vex", "name": "Crypt of Vex", "campaignId": "c", "shown": False,
                          "order": 1, "opens": ["map-c", "map-z"], "party": True})
        mine = self.get("/api/maps?light=1", token=self.ann).body
        self.assertEqual([(m["id"], m["opens"]) for m in mine], [("map-c", [])])
        self.file(shown=True, pins=[pin("hid", revealed=False, **to("map-c")), pin("us", kind="party", revealed=False)])
        mine = self.get("/api/maps?light=1", token=self.ann).body
        self.assertEqual([(m["id"], m["opens"], m["party"]) for m in mine],
                         [("map-c", ["map-crypt-of-vex"], False), ("map-crypt-of-vex", [], False)])

    def test_a_pin_opens_a_page_by_the_rule_of_pages(self):
        page = {"campaignId": "c", "kind": "place", "name": "The Weir", "parts": []}
        for rid, more in (("pg-weir", {"shown": True}), ("pg-vex", {"shown": False}), ("pg-old-vex", {})):
            self.keep("pages", rid, {"id": rid, **page, **more})
        self.keep("maps", "map-c", a_map(pins=[pin(x, **to(x, "page")) for x in ("pg-weir", "pg-vex", "pg-old-vex", "pg-none")]))
        res = self.get("/api/maps/map-c", token=self.ann)
        self.assertEqual([p.get("linkId") for p in res.body["pins"]], ["pg-weir", None, None, None])
        self.assertNotIn(b'"pg-vex","linkKind', res.raw)
        # A person's id under "page" is no page.
        self.keep("npcs", "npc-tom", {"id": "npc-tom", "name": "Tom"})
        self.assertFalse(table._opens_for_players(to("npc-tom", "page"), {"role": "player"}, {}))


class GoingBetween(Drawn):
    """World, Town and Cellar: a desk, a Stage and a phone."""

    def world(self, *names, **more):
        base = {"campaignId": "c", "shown": False}
        maps = {"world": a_map("map-c", SHEETS[0], [pin("town", label="Gate", x=.3, y=.3, **to("map-t"))], name="World"),
                "town": a_map("map-t", SHEETS[1], [pin("trap", label="Trapdoor", x=.6, y=.6, **to("map-l"))],
                              name="Town", order=1, **base),
                "cellar": a_map("map-l", SHEETS[2], [], name="Cellar", order=2, **base)}
        for name in names or maps:
            self.keep("maps", {**maps[name], "w": 320, "h": 240, **more.get(name, {})})

    def desk(self):
        page = self.open("dm-deck", role="dm", token=self.dm)
        self.drawn(page)
        return page

    def phone(self):
        page = self.open("table", token=self.kim)
        page.click("[data-door='map']")
        self.drawn(page)
        return page

    def trail(self, page):
        return page.evaluate("() => [...document.querySelectorAll('.map-trail button, .map-trail [aria-current]')].map((x) => x.innerText)")

    def on_table(self):
        return self.disk("campaigns", "c")["mapId"]

    def pinned(self, page, name, timeout=12000):
        page.wait_for_selector(f".map-pin[title^='{name}']", timeout=timeout)

    def follow(self, page, words):
        page.locator(".map-pin").first.click()
        self.press(page, words)

    def test_down_by_pins_up_by_the_trail_and_nobody_else_moves(self):
        self.world()
        desk, phone = self.desk(), self.phone()
        # The player's pin leads nowhere yet, and says nothing of it.
        phone.locator(".map-pin").first.click()
        self.shows(phone, "Gate", ".map-editor")
        self.assertNotIn("Go to", phone.inner_text("main"))
        self.follow(desk, "Go to Town")
        self.pinned(desk, "Trapdoor")
        self.follow(desk, "Go to Cellar")
        desk.wait_for_function("() => document.querySelectorAll('.map-trail button').length === 2")
        self.assertEqual(self.trail(desk), ["World", "Town", "Cellar"])
        self.press(desk, "Town", ".map-trail")
        desk.wait_for_function("() => document.querySelectorAll('.map-trail button').length === 1")
        self.assertEqual((self.on_table(), self.disk("maps", "map-t")["shown"]), ("map-c", False))
        self.pinned(phone, "Gate")
        self.assertNotIn("Town", phone.content())
        # On the table: shown, and the phone is there within two seconds.
        self.press(desk, "Put on the table")
        self.came(self.on_table, "map-t")
        self.pinned(phone, "Trapdoor", timeout=2000)
        self.assertEqual(self.trail(phone), ["World", "Town"])
        # The player looks at the world, and moves nobody.
        self.press(phone, "World", ".map-trail")
        self.shows(phone, "The table is on Town.", "main")
        desk.wait_for_timeout(300)
        self.assertEqual(self.on_table(), "map-t")
        self.press(phone, "Go to Town")          # the card is still open, as it was left
        self.pinned(phone, "Trapdoor")
        self.assertNotIn("The table is on", phone.inner_text("main"))
        # Wherever they are, the next map on the table takes them along.
        self.press(phone, "World", ".map-trail")
        self.shows(phone, "The table is on Town.", "main")
        desk.locator(".map-list button", has_text="Cellar").click()
        self.press(desk, "Put on the table")
        phone.wait_for_function("() => document.querySelectorAll('.map-trail button').length === 2", timeout=2000)
        self.assertEqual(self.trail(phone), ["World", "Town", "Cellar"])
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_a_map_hidden_while_it_is_looked_at_is_gone(self):
        self.world(town={"shown": True})
        desk, phone = self.desk(), self.phone()
        self.follow(phone, "Go to Town")
        self.shows(phone, "The table is on World.", "main")
        desk.locator(".map-list button", has_text="Town").click()
        self.press(desk, "Hide from players")
        self.pinned(phone, "Gate")
        self.assertNotIn("Town", phone.inner_text("main"))
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_added_is_said_when_the_new_map_is_there_to_be_named(self):
        """It was said before the desk had read the maps again. The name field
        was still the old map's, so that is the one that got the new name."""
        self.keep("maps", a_map("map-c", SHEETS[0], [], name="World"))
        desk = self.desk()
        desk.evaluate("""() => { const real = window.fetch; window.fetch = async (url, opts) => {
          if (/api.maps/.test(url) && (opts?.method || 'GET') === 'GET') await new Promise((r) => setTimeout(r, 600));
          return real(url, opts); }; }""")
        desk.click("summary:text-is('Add another map')")
        desk.fill("input[aria-label='Map image URL']", SHEETS[1])
        self.press(desk, "Use this image")
        self.told(desk, "Players cannot see it yet")
        desk.fill("input[aria-label='Map name']", "Crypt of Vex")
        desk.press("input[aria-label='Map name']", "Tab")
        names = lambda: sorted(json.loads(f.read_text())["name"] for f in (self.sandbox.data / "maps").glob("*.json"))  # noqa: E731
        self.came(names, ["Crypt of Vex", "World"])

    def test_add_name_order_and_remove(self):
        self.keep("maps", a_map("map-c", SHEETS[0], [pin("gate", label="Gate")], name="World"))
        desk, phone = self.desk(), self.phone()
        heard = self.wire(phone)
        desk.click("summary:text-is('Add another map')")
        desk.fill("input[aria-label='Map image URL']", SHEETS[1])
        self.press(desk, "Use this image")
        self.told(desk, "Players cannot see it yet")
        new = next(m for m in (json.loads(f.read_text()) for f in (self.sandbox.data / "maps").glob("*.json")) if m["id"] != "map-c")
        self.assertEqual((new["shown"], new["campaignId"], new["order"]), (False, "c", 0))
        self.assertEqual((self.on_table(), self.disk("maps", "map-c")["campaignId"]), ("map-c", "c"))
        desk.fill("input[aria-label='Map name']", "Crypt of Vex")
        desk.press("input[aria-label='Map name']", "Tab")
        self.came(lambda: self.disk("maps", new["id"])["name"], "Crypt of Vex")
        self.assertNotIn("ex", new["id"].replace("-", " ").split()[0], "an id is not made of a name")
        # A name that was not saved stays in its field.
        self.cut(desk)
        desk.fill("input[aria-label='Map name']", "Crypt")
        desk.press("input[aria-label='Map name']", "Tab")
        self.told(desk, "Not saved")
        self.assertEqual(desk.input_value("input[aria-label='Map name']"), "Crypt")
        self.mend(desk)
        desk.press("input[aria-label='Map name']", "Enter")
        desk.focus("input[aria-label='Map name']")
        desk.press("input[aria-label='Map name']", "Tab")
        self.came(lambda: self.disk("maps", new["id"])["name"], "Crypt")
        names = lambda: [t.split("\n")[0].replace("on the table", "").replace("hidden", "").strip()  # noqa: E731
                         for t in desk.locator(".map-list button").all_inner_texts()]
        self.came(names, ["World", "Crypt"])
        self.press(desk, "Move earlier")
        self.came(names, ["Crypt", "World"])
        self.assertEqual([self.disk("maps", i)["order"] for i in (new["id"], "map-c")], [0, 1])
        # The pin on the world opens it, and is a plain pin when it is gone.
        desk.locator(".map-list button", has_text="World").click()
        self.pinned(desk, "Gate")
        desk.click(".map-pin")
        desk.select_option("select[aria-label='Opens']", f"map:{new['id']}")
        self.came(lambda: self.disk("maps", "map-c")["pins"][0].get("linkId"), new["id"])
        self.press(desk, "Go to Crypt")
        self.shows(desk, "Move later", "main")
        phone.wait_for_timeout(300)
        for word in ("Crypt", new["id"]):
            self.assertNotIn(word, phone.content())
            for r in list(heard):
                self.assertNotIn(word, r.url)
        asked = []
        desk.once("dialog", lambda d: asked.append(d.message))
        self.press(desk, "Remove map")
        self.came(lambda: (self.sandbox.data / "maps" / f"{new['id']}.json").exists(), False)
        self.assertIn("Gate (World)", asked[0])
        left = self.disk("maps", "map-c")["pins"][0]
        self.assertEqual((left["label"], left["linkKind"], left["linkId"]), ("Gate", None, None))
        self.assertEqual(self.on_table(), "map-c")
        self.pinned(desk, "Gate")
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_tokens_stay_on_their_own_map(self):
        self.world()
        self.fight(1)                                   # a goblin placed before there were several
        desk = self.desk()
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='map']")
        self.drawn(phone)
        self.assertEqual(phone.locator(".map-token").count(), 1)
        desk.locator(".map-list button", has_text="Cellar").click()
        self.press(desk, "Put on the table")
        self.came(self.on_table, "map-l")
        self.came(lambda: self.disk("encounters", "current")["combatants"][0].get("mapId"), "map-c")
        phone.wait_for_function("() => !document.querySelector('.map-token')")
        stage = self.open("dm-stage", role="dm", token=self.dm)
        self.drawn(stage)
        self.assertEqual(stage.evaluate("() => document.querySelector('.map-token').style.top"), "94%", "in the row, not placed")
        stage.locator(".map-frame").scroll_into_view_if_needed()
        box = stage.locator(".map-token").bounding_box()
        stage.mouse.move(box["x"] + 8, box["y"] + 8)
        stage.mouse.down()
        stage.mouse.move(box["x"] + 60, box["y"] - 40, steps=4)
        stage.mouse.up()
        self.came(lambda: self.disk("encounters", "current")["combatants"][0]["mapId"], "map-l")
        phone.wait_for_function("() => document.querySelectorAll('.map-token').length === 1")
        self.assertEqual(phone.crashed + desk.crashed + stage.crashed, [])

    def test_the_party_has_one_flag(self):
        self.world(world={"pins": [pin("us", kind="party", label="The lanterns", note="Tired")]})
        desk = self.desk()
        desk.locator(".map-list button", has_text="Town").click()
        self.shows(desk, "its flag is on World", "main")
        self.press(desk, "+ party")
        desk.locator(".map-frame").scroll_into_view_if_needed()
        desk.locator(".map-frame").click(position={"x": 40, "y": 40})
        flags = lambda: [[(p["label"], p["note"]) for p in self.disk("maps", m)["pins"] if p["kind"] == "party"]  # noqa: E731
                         for m in ("map-c", "map-t")]
        self.came(flags, [[], [("The lanterns", "Tired")]])
        # Asked for again on the same map, it moves.
        self.press(desk, "+ party")
        desk.locator(".map-frame").click(position={"x": 120, "y": 90})
        desk.wait_for_timeout(500)
        self.assertEqual(len(flags()[1]), 1)
        self.assertEqual(desk.crashed, [])

    def test_a_pin_moves_with_the_arrow_keys(self):
        self.world()
        desk = self.desk()
        where = lambda: (lambda p: (round(p["x"], 3), round(p["y"], 3)))(self.disk("maps", "map-c")["pins"][0])  # noqa: E731
        saves = self.wire(desk)
        # Leaving the pin is what saves it here, and not the pause after a move.
        desk.evaluate("() => { const own = window.setTimeout; window.setTimeout = (fn, ms, ...a) => (ms === 2000 ? 0 : own(fn, ms, ...a)); }")
        desk.focus(".map-pin")
        for key in ("ArrowRight", "ArrowRight", "ArrowUp", "Shift+ArrowDown"):
            desk.keyboard.press(key)
        self.assertEqual(desk.evaluate("() => document.activeElement.className").split()[0], "map-pin")
        self.assertEqual(where(), (.3, .3), "not saved while it is still held")
        desk.keyboard.press("Tab")
        self.came(where, (.32, .34))
        desk.wait_for_timeout(300)
        self.assertEqual(len([p for p in self.paths(saves) if "changed=pins" in p]), 1)
        # A player's pins do not move.
        phone = self.phone()
        phone.focus(".map-pin")
        phone.keyboard.press("ArrowRight")
        self.assertEqual(phone.evaluate("() => document.querySelector('.map-pin').style.left"), "32%")
        self.assertEqual(phone.crashed + desk.crashed, [])

    def test_a_page_opens_on_the_card(self):
        self.world("world", world={"pins": [pin("weir", label="Weir", **to("pg-weir", "page"))]})
        self.keep("pages", {"id": "pg-weir", "campaignId": "c", "kind": "place", "name": "The Weir", "shown": False,
                            "parts": [{"id": "a", "text": "Cold water.", "who": "party"}, {"id": "b", "text": "A body.", "who": "dm"}]})
        phone = self.phone()
        phone.click(".map-pin")
        self.shows(phone, "Weir", ".map-editor")
        self.assertNotIn("The Weir", phone.inner_text(".map-editor"))
        self.put("/api/pages/pg-weir?changed=shown", {"shown": True}, token=self.dm)
        self.shows(phone, "Cold water.", ".map-editor")
        self.assertNotIn("A body", phone.content())
        self.assertEqual(phone.crashed, [])

    def test_four_maps_of_three_megabytes(self):
        big = data_url(png(1000, 1000))
        self.assertGreater(len(big), 3_000_000)
        self.world(world={"image": big}, town={"image": big, "shown": True}, cellar={"image": big})
        self.keep("maps", a_map("map-x", big, [], name="Extra", campaignId="c", shown=False, order=3))
        self.fight(0)
        self.get("/api/maps?light=1", token=self.dm)
        began = time.monotonic()
        res = self.get("/api/maps?light=1", token=self.dm)
        self.assertLess(len(res.raw), 2_000)
        self.assertLess(time.monotonic() - began, .5)
        phone = self.open("table", token=self.kim)
        first = self.wire(phone)
        phone.click("[data-door='map']")
        self.drawn(phone)
        phone.wait_for_timeout(300)
        self.assertEqual(len([p for p in self.paths(first) if "/picture" in p]), 1, "only the one looked at")
        blows = self.wire(phone)
        for n in range(1, 7):
            self.fight(n)
            phone.wait_for_timeout(300)
        self.assertLess(self.size(blows), 100_000)
        desk = self.desk()
        # On a busy computer the page is still opening here, and its own files are not the pin's.
        opening, had, since = self.wire(desk), -1, time.monotonic()
        while time.monotonic() - since < 1 and time.monotonic() - began < 60:
            if len(opening) != had:
                had, since = len(opening), time.monotonic()
            desk.wait_for_timeout(50)
        moved, seen = self.wire(desk), self.wire(phone)
        desk.focus(".map-pin")
        desk.keyboard.press("ArrowRight")
        desk.keyboard.press("Tab")
        phone.wait_for_function("() => document.querySelector('.map-pin').style.left === '31%'")
        desk.wait_for_timeout(500)
        self.assertLess(self.size(moved), 20_000)
        self.assertLess(self.size(seen), 20_000)
        # Showing, ordering and naming one never carry a picture either.
        shown = self.wire(desk)
        desk.locator(".map-list button", has_text="Extra").click()
        self.press(desk, "Show to players")
        self.came(lambda: self.disk("maps", "map-x")["shown"], True)
        desk.wait_for_timeout(500)
        self.assertLess(self.size([r for r in shown if "/picture" not in r.url and "/data/compendium/" not in r.url]), 40_000)
        self.assertEqual(self.disk("maps", "map-x")["image"], big)
        self.assertEqual(phone.crashed + desk.crashed, [])


if __name__ == "__main__":
    unittest.main()
