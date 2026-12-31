"""Pages of the World book (3.5 plan, B1): what a player is sent of one, asked
for by hand; and lore becoming pages, with two DM screens, a stop half way and
older copies put back, in a browser."""
from __future__ import annotations

import json
import os
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import ROOT, serve, table
from tests.test_handouts import LATE
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

PAGE = {"id": "pg-x", "campaignId": "c", "kind": "place", "name": "The Weir", "shown": True,
        "regionId": "r1", "order": 2, "createdAt": "T0", "source": "SECRETBOOK", "tags": ["SECRETTAG"],
        "parts": [{"id": "pt-a", "text": "For all", "who": "party", "why": "SECRETWHY"},
                  {"id": "pt-b", "text": "SECRETDM", "who": "dm"},
                  {"id": "pt-c", "text": "For Ann", "who": ["ann", "zed"]},
                  {"id": "pt-d", "text": "SECRETNOBODY", "who": []},
                  {"id": "pt-e", "text": "SECRETODD"}]}


class WhoReads(Seated):
    def file(self, **more):
        res = self.put("/api/pages/pg-x", {**PAGE, **more}, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def seen_by(self, token):
        one, all_ = self.get("/api/pages/pg-x", token=token), self.get("/api/pages", token=token)
        self.assertEqual(all_.body, [one.body] if one.status == 200 else [])
        return one.body if one.status == 200 else None

    def test_a_player_gets_only_the_fields_and_parts_for_them(self):
        self.file()
        plain = {"id": "pg-x", "campaignId": "c", "kind": "place", "name": "The Weir", "shown": True,
                 "regionId": "r1", "createdAt": "T0"}
        both = {"id": "pt-a", "text": "For all", "who": "party"}
        self.assertEqual(self.seen_by(self.ann), {**plain, "parts": [
            both, {"id": "pt-c", "text": "For Ann", "who": ["ann"]}]}, "and not who else can read it")
        self.assertEqual(self.seen_by(self.bo), {**plain, "parts": [both]})
        self.assertEqual(self.get("/api/pages/pg-x", token=self.dm).body["parts"], PAGE["parts"])

    def test_the_hero_decides_and_not_the_seat(self):
        self.file()
        self.post("/api/table/leave", {}, token=self.ann)
        again = self.join(self.code, "Ann")
        self.assertEqual(len(self.seen_by(again["token"])["parts"]), 1)
        table.set_owner(again["profile"]["id"], "ann")
        self.assertEqual(len(self.seen_by(again["token"])["parts"]), 2)

    def test_what_is_not_shown_is_not_there(self):
        for more in ({"shown": False}, {"shown": None}, {"shown": "true"}, {"shown": 1}, {"kind": "note"}, {"kind": ["lore"]}):
            with self.subTest(more):
                self.file(**more)
                missing = self.get("/api/pages/pg-none", token=self.ann)
                for token in (self.ann, None):
                    res = self.get("/api/pages/pg-x", token=token)
                    self.assertEqual((res.status, res.raw), (404, missing.raw))
                    for q in ("", "?light=1"):
                        self.assertEqual(self.get(f"/api/pages{q}", token=token).body, [])
                    self.assertNotIn(b"pg-x", self.get("/api/changes?since=0", token=token).raw)
                self.assertEqual(self.get("/api/pages/pg-x", token=self.dm).status, 200)
        bare = {k: v for k, v in PAGE.items() if k != "shown"}
        self.sandbox.write_record("pages", "pg-x", bare)
        self.assertIsNone(self.seen_by(self.ann))

    def test_nobody_without_a_seat_reads_one(self):
        self.file()
        self.assertIsNone(self.seen_by(None))
        self.assertIn(b"pg-x", self.get("/api/changes?since=0", token=self.ann).raw)
        self.assertNotIn(b"pg-x", self.get("/api/changes?since=0").raw)

    def test_odd_and_damaged_pages_give_nothing_away(self):
        self.file(name={"SECRET": 1}, order=True, regionId=["SECRET"], picture=7, parts=[
            None, "SECRET", {"text": "SECRET", "who": "Party"}, {"text": "SECRET", "who": [["ann"]]},
            {"text": "SECRET", "who": {"ann": 1}}, {"text": ["SECRET"], "who": "party"}, {"text": "ok", "who": "party"}])
        self.assertEqual(self.seen_by(self.ann), {"id": "pg-x", "campaignId": "c", "kind": "place", "shown": True,
                                                  "createdAt": "T0", "parts": [{"id": "", "text": "ok", "who": "party"}]})
        self.file(parts="SECRET")
        self.assertEqual(self.seen_by(self.ann)["parts"], [])
        (self.sandbox.data / "pages/pg-x.json").write_text("{", encoding="utf-8")
        self.assertIsNone(self.seen_by(self.ann))
        self.assertEqual(self.get("/api/pages?light=1", token=self.dm).body[0]["_error"], "unreadable")

    def test_a_player_writes_none_and_cannot_feel_for_one(self):
        self.file(shown=False)
        for q in ("", "?new=1", "?changed=shown"):
            there, not_there = (self.put(f"/api/pages/{i}{q}", {"shown": True}, token=self.ann) for i in ("pg-x", "pg-none"))
            self.assertEqual((there.status, there.raw), (403, not_there.raw))
        self.assertEqual(self.delete("/api/pages/pg-x", token=self.ann).status, 403)
        self.assertNotIn("pages", self.get("/api/health", token=self.ann).body.get("counts", {}))
        self.assertEqual(self.get("/api/health", token=self.dm).body["counts"]["pages"], 1)

    def test_the_light_list(self):
        self.file()
        light = {"id": "pg-x", "kind": "place", "name": "The Weir", "shown": True, "campaignId": "c"}
        dm = self.get("/api/pages?light=1", token=self.dm).body
        self.assertEqual({k: v for k, v in dm[0].items() if k != "updatedAt"}, light)
        self.assertEqual(self.get("/api/pages?light=1", token=self.ann).body, [light])

    def test_a_list_read_twice_is_the_newest(self):
        self.file()
        for name in ("The Mill", "The Bell"):                    # as long as each other
            self.file(name=name)
            self.assertEqual(self.seen_by(self.ann)["name"], name)
        self.delete("/api/pages/pg-x", token=self.dm)
        self.assertIsNone(self.seen_by(self.ann))

    def test_a_new_one_never_replaces(self):
        self.file()
        res = self.put("/api/pages/pg-x?new=1", {"name": "Other"}, token=self.dm)
        self.assertEqual((res.status, res.body["record"]["name"]), (409, "The Weir"))
        self.assertEqual(self.put("/api/pages/pg-y?new=1", {"name": "Other"}, token=self.dm).status, 200)

    def test_the_browser_knows_the_same_kinds(self):
        src = (ROOT / "app/core/pages.js").read_text(encoding="utf-8")
        self.assertIn("PAGE_KINDS = [" + ", ".join(f"'{k}'" for k in table.PAGE_KINDS) + "]", src)


LORE = [{"title": "The Flood", "text": "It came at night.", "source": "ingest"},
        {"title": "Twin", "text": "Same"}, {"title": "Twin", "text": "Same"},
        *({"title": f"Legend {i}", "text": f"Text {i}"} for i in range(9))]
NAMES = sorted(e["title"] for e in LORE)


class LoreMoves(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**CAMPAIGN, "lore": LORE})

    def written(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "pages").glob("*.json")]

    def names(self):
        return sorted(p["name"] for p in self.written())

    def lore(self):
        return self.disk("campaigns", "c")["lore"]

    def desk(self, mode="dm-book", **kw):
        page = self.open(mode, role="dm", **kw)
        page.set_viewport_size({"width": 1280, "height": 900})
        return page

    def test_two_screens_at_once_make_each_page_once(self):
        one, two = self.desk("dm-world"), self.desk("dm-world")
        held = []
        for page in (one, two):              # both have made all their pages before either tells the campaign
            page.route("**/api/campaigns/**", lambda r: held.append(r) if r.request.method == "PUT" else r.fallback())
            page.evaluate("() => { location.hash = 'dm-book'; }")
        self.came(lambda: one.evaluate("1") + two.evaluate("1") + len(held), 4)
        self.assertEqual((self.names(), len(self.lore())), (NAMES, len(LORE)), "nothing is taken off before it is a page")
        for r in held:
            r.fallback()
        for page in (one, two):
            self.shows(page, f"Pages {len(LORE)}", ".book-list")
        self.came(self.lore, [])
        self.assertEqual(self.names(), NAMES)
        self.assertEqual({(p["kind"], p["shown"], p["parts"][0]["who"], p["campaignId"]) for p in self.written()},
                         {("lore", False, "dm", "c")})
        for p in self.written():
            self.assertNotRegex(p["id"].lower(), "flood|twin|legend")

    def test_a_stop_half_way_loses_nothing_and_goes_on(self):
        page = self.desk("dm-world")
        let = [3]

        def some(route):
            if route.request.method == "PUT" and "/api/pages/" in route.request.url:
                let[0] -= 1
                if let[0] < 0:
                    return route.abort()
            return route.fallback()
        page.route("**/api/**", some)
        page.evaluate("() => { location.hash = 'dm-book'; }")
        self.shows(page, "not in the list yet. Nothing is lost.", ".book-list")
        left = self.lore()
        self.assertEqual(sorted([*self.names(), *(e["title"] for e in left)]), NAMES, "each is in one place")
        self.assertEqual(len(left), len(LORE) - 3)
        page.unroute("**/api/**")
        self.press(page, "Try again")
        self.came(self.lore, [])
        self.assertEqual(self.names(), NAMES)
        self.until(page, "() => !document.querySelector('.book-notice[role=status]')")

    def test_the_campaign_as_it_was_is_kept_and_can_come_back(self):
        page = self.desk()
        self.came(self.lore, [])
        self.press(page, "Pages 12")
        page.click(".book-row:has(strong:text-is('The Flood'))")
        page.get_by_label("Text", exact=True).fill("It came at noon.")
        page.keyboard.press("Tab")
        self.came(lambda: any(p["parts"][0]["text"] == "It came at noon." for p in self.written()), True)
        row = next(r for r in self.get("/api/copies").body["copies"] if r["kind"] == "campaigns")
        kept = next(d for d in row["days"] if d.get("time"))
        self.assertEqual(self.post("/api/copies/restore", {"kind": "campaigns", "id": "c", "day": kept["day"],
                                                           "time": kept["time"]}).status, 200)
        # What 3.0.1 would read now, and then what this version makes of it.
        self.came(self.lore, [])
        self.assertEqual(self.names(), NAMES)
        flood = next(p for p in self.written() if p["name"] == "The Flood")
        self.assertEqual([p["text"] for p in flood["parts"]], ["It came at noon."])

    def test_a_campaign_whose_copy_cannot_be_kept_is_not_changed(self):
        self.put("/api/campaigns/c", {**CAMPAIGN, "lore": LORE})
        with mock.patch.object(serve, "keep_replaced", side_effect=OSError(28, "No space left on device")):
            res = self.put("/api/campaigns/c?changed=lore", {"lore": []})
        self.assertEqual((res.status, self.lore()), (500, LORE))


class OnTheScreens(Screens):
    HOSTILE = "**Bold** <img src=x onerror=\"window.pwned=1\"><script>window.pwned=1</script>\n\n[a](javascript:window.pwned=1)"

    def desk(self, **kw):
        page = self.open("dm-book", role="dm", **kw)
        page.set_viewport_size({"width": 1280, "height": 900})
        return page

    def pages(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "pages").glob("*.json")]

    def test_hidden_again_while_it_is_still_being_shown(self):
        self.host()
        self.keep("pages", {**PAGE, "shown": False})
        phone, page = self.open("table", token=self.seat("Kim", "kim")), self.desk(token=self.dm)
        phone.click("[data-door='notes']")
        self.press(page, "Pages 1")
        page.click(".book-row:has-text('The Weir')")
        page.evaluate(LATE, [2400, "/api/"])
        self.press(page, "Players can see this page")
        self.shows(phone, "Notes from the DM", "main")
        self.press(page, "Hidden from players")
        self.until(phone, "() => !document.querySelector('.dm-notes')")
        self.assertEqual(self.pages()[0]["shown"], False)
        self.until(page, "() => document.querySelector('.book-shown [aria-pressed=true]').textContent === 'Hidden from players'")

    def test_the_dm_writes_one_and_a_player_reads_it(self):
        self.host()
        kim = self.seat("Kim", "kim")
        phone = self.open("table", token=kim)
        phone.click("[data-door='notes']")
        self.assertNotIn("Notes from the DM", phone.inner_text("main"))
        page = self.desk(token=self.dm)
        self.press(page, "Pages 0")
        self.press(page, "Places 0")
        page.click("summary:text-is('Add to the book')")
        self.assertEqual(page.input_value("[aria-label='What to add']"), "place")
        page.fill("[aria-label='Name of the new entry']", "The Weir")
        self.press(page, "Add")
        self.shows(page, "Hidden from players", ".book-pane")
        page.get_by_label("Region", exact=True).select_option("r1")
        self.came(lambda: self.pages()[0].get("regionId"), "r1")
        page.get_by_label("Text", exact=True).fill(self.HOSTILE)
        page.keyboard.press("Tab")
        page.select_option("[aria-label='Who can read: Text']", "party")
        self.shows(page, "Players can see this once the page is shown", ".book-pane")
        self.press(page, "Add a part")
        page.get_by_label("Part 2", exact=True).fill("DMONLYWORDS")
        page.keyboard.press("Tab")
        self.came(lambda: [(x["who"], x["text"]) for x in self.pages()[0]["parts"]],
                  [("party", self.HOSTILE), ("dm", "DMONLYWORDS")])
        self.assertNotIn("Notes from the DM", phone.inner_text("main"))
        self.press(page, "Players can see this page")
        self.shows(phone, "Notes from the DM", "main")
        phone.click(".dm-notes summary")
        said = phone.inner_text(".dm-notes")
        self.assertIn("<script>window.pwned=1</script>", said)
        self.assertNotIn("DMONLY", said)
        self.assertEqual(phone.evaluate("() => [window.pwned, document.querySelectorAll('.dm-notes img, .dm-notes script, .dm-notes a').length,"
                                        " document.querySelector('.dm-notes strong').textContent]"), [None, 0, "Bold"])
        self.assertLessEqual(phone.evaluate("() => document.documentElement.scrollWidth"), 390)
        self.assertGreaterEqual(phone.evaluate("() => document.querySelector('.dm-notes summary').offsetHeight"), 44)
        shots = os.environ.get("PAGES_SHOTS")
        if shots:
            for name, p in (("phone", phone), ("desk", page)):
                for scheme in ("light", "dark"):
                    p.evaluate("(s) => { document.documentElement.dataset.theme = s; }", scheme)
                    p.wait_for_timeout(300)
                    p.screenshot(path=f"{shots}/{name}-{scheme}.png", full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.screenshot(path=f"{shots}/desk-phone.png", full_page=True)
        self.press(page, "Hidden from players")
        self.until(phone, "() => !document.querySelector('.dm-notes')")
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_a_hidden_page_saved_does_not_redraw_a_phone(self):
        self.host()
        phone = self.open("table", token=self.seat("Kim", "kim"))
        phone.evaluate("() => { document.querySelector('.p-heroes').dataset.mine = '1'; }")
        with phone.expect_response("**/api/pages") as asked:
            self.put("/api/pages/pg-h", {"kind": "lore", "name": "H", "shown": False, "parts": []}, token=self.dm)
        self.assertEqual(asked.value.json(), [])
        phone.wait_for_timeout(300)
        self.assertEqual(phone.locator(".p-heroes[data-mine]").count(), 1)

    def test_two_screens_write_in_two_parts(self):
        self.keep("pages", {"id": "pg-1", "campaignId": "c", "kind": "lore", "name": "The Flood", "shown": False,
                            "parts": [{"id": "a", "text": "One", "who": "dm"}, {"id": "b", "text": "Two", "who": ["kim"]}]})
        one, two = self.desk(), self.desk()
        for page in (one, two):
            page.route("**/api/changes**", lambda r: r.abort())
            page.route("**/api/stream**", lambda r: r.abort())
            page.evaluate("async () => (await import('/core/live.js')).stop()")
            page.click(".book-row:has(strong:text-is('The Flood'))")
        self.shows(one, "Only Kim Ironhand can see this, once the page is shown", ".book-pane")
        for page, label in ((one, "Part 1"), (two, "Part 2")):
            page.get_by_label(label, exact=True).fill(f"By {label}")
            page.keyboard.press("Tab")
        self.came(lambda: [(x["text"], x["who"]) for x in self.disk("pages", "pg-1")["parts"]],
                  [("By Part 1", "dm"), ("By Part 2", ["kim"])])

    def test_only_what_changed_is_read_again(self):
        for i in range(60):
            self.keep("pages", {"id": f"pg-{i}", "campaignId": "c", "kind": "lore", "name": f"Legend {i}", "shown": False,
                                "updatedAt": "2026-01-01T00:00:00+00:00", "parts": [{"id": "a", "text": "word " * 200, "who": "dm"}]})
        page = self.desk()
        self.shows(page, "Pages 60", ".book-list")
        asked = []
        page.on("request", lambda r: asked.append(r.url.split("/api/")[1]) if "/api/pages" in r.url else None)
        self.put("/api/pages/pg-7", {**self.disk("pages", "pg-7"), "name": "Changed elsewhere"})
        page.fill("[data-keep='book-search']", "elsewhere")
        self.shows(page, "Changed elsewhere", ".book-rows")
        self.assertEqual(asked, ["pages/pg-7"])


class OlderTab(Screens):
    def test_an_older_tab_is_asked_to_close_and_the_app_goes_on(self):
        page = self.page(role="player", last="kim")
        page.goto(f"{self.base}/manifest.webmanifest")
        # As 3.0.0 leaves it: version 1, open, and deaf to a newer one.
        page.evaluate("""() => new Promise((done, bad) => {
          localStorage.setItem('toonanvil.dataSource', 'local');
          const req = indexedDB.open('toon-anvil', 1);
          req.onupgradeneeded = () => {
            for (const k of ['characters', 'campaigns', 'homebrew', 'npcs', 'shops', 'maps', 'encounters',
              'custom-monsters', 'custom-items', 'custom-spells', 'profiles']) req.result.createObjectStore(k, { keyPath: 'id' });
            const ev = req.result.createObjectStore('events', { keyPath: 'seq', autoIncrement: true });
            for (const i of ['characterId', 'campaignId', 'ts']) ev.createIndex(i, i);
          };
          req.onsuccess = () => { window.old = req.result;
            const t = req.result.transaction(['characters', 'campaigns'], 'readwrite');
            t.objectStore('characters').put({ id: 'far', name: 'Far Rider', classes: [{ class: 'fighter', level: 1 }],
              abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 }, hp: { max: 10, current: 10, temp: 0 } });
            t.objectStore('campaigns').put({ id: 'old', name: 'Old world', active: true, day: 1, regions: [], factions: [],
              lore: [{ title: 'The Flood', text: 'It came at night.' }] });
            t.oncomplete = () => done(); };
          req.onerror = () => bad(req.error); })""")
        new = page.context.new_page()
        new.goto(f"{self.base}/#table")
        self.shows(new, "Close the other Toon Anvil tab", "main")
        page.close()
        self.shows(new, "Far Rider")
        got = new.evaluate("""async () => { const { db } = await import('/core/db.js');
          const { moveLore } = await import('/core/pages.js');
          await moveLore(await db.get('campaigns', 'old')); await moveLore(await db.get('campaigns', 'old'));
          return [db.mode, (await db.list('pages')).map((p) => p.name), (await db.get('campaigns', 'old')).lore]; }""")
        self.assertEqual(got, ["local", ["The Flood"], []])


del Screens, Seated          # so that nothing of theirs runs twice

if __name__ == "__main__":
    unittest.main()
