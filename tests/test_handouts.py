"""Handouts on the players' phones, and what a player suggests to the DM (3.5
plan, B6 and B9).

The first half asks the server by hand, as a curious player would: whose the
picture is, and that nobody can tell a suggestion was made. The second drives a
DM's desk and players' phones at one table, and one device with no server.
"""
from __future__ import annotations

import base64
import json
import time
import unittest

import tests.test_words as words
from tests.test_map import SVG, data_url, png
from tests.test_private import Seated
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SMALL = png(4, 4)
PLAIN = data_url(SMALL)
HANDOUT = {"id": "pg-h", "campaignId": "c", "kind": "handout", "name": "SECRETLETTER", "shown": True,
           "picture": PLAIN, "parts": [{"id": "pt-a", "text": "Dear all", "who": "dm"}]}
AT = "/api/pages/pg-h"


class WhoseThePictureIs(Seated):
    def file(self, **more):
        self.sandbox.write_record("pages", "pg-h", {**HANDOUT, **more})

    def disk(self):
        return json.loads((self.sandbox.data / "pages/pg-h.json").read_text(encoding="utf-8"))

    def change(self, keys, **fields):
        res = self.put(f"{AT}?changed={keys}", fields, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)
        return res

    def test_it_travels_by_its_own_address_and_in_nothing_else(self):
        self.file(pictureWho="party")
        b64 = PLAIN.split(",")[1].encode()
        said = [self.get(p, token=t) for t in (self.dm, self.ann)
                for p in ("/api/pages", "/api/pages?light=1", AT, "/api/changes?since=0")]
        said += [self.change("name", name="A letter"), self.put(f"{AT}?new=1", HANDOUT, token=self.dm),
                 self.put(f"{AT}?changed=name", {"name": "x", "_was": {"name": "old"}}, token=self.dm)]
        for res in said:
            self.assertNotIn(b64, res.raw)
        self.assertEqual([r.status for r in said[-2:]], [409, 409])
        for seat in (self.dm, self.ann):
            picture = self.get(AT, token=seat).body["picture"]
            res = self.get(picture["url"], token=seat)
            self.assertEqual((res.status, res.raw, res.headers["Content-Type"]), (200, SMALL, "image/png"))
            self.assertEqual(res.headers["Cache-Control"], "private, no-cache")
            again = self.get(picture["url"], token=seat, headers={"If-None-Match": res.headers["ETag"]})
            self.assertEqual((again.status, again.raw), (304, b""))

    def test_the_picture_has_readers_of_its_own_and_none_is_the_dm(self):
        open_ = [{"id": "pt-a", "text": "Dear all", "who": "party"}]
        none = self.get("/api/pages/pg-none/picture", token=self.ann)
        for who, ann, bo in ((None, 0, 0), ("dm", 0, 0), ("party", 1, 1), (["ann"], 1, 0), (["zed"], 0, 0),
                             ([], 0, 0), ({"ann": 1}, 0, 0), ("Party", 0, 0), (True, 0, 0)):
            self.file(pictureWho=who, parts=open_)
            for token, may in ((self.ann, ann), (self.bo, bo), (None, 0)):
                with self.subTest(who=who, may=may):
                    page, res = self.get(AT, token=token), self.get(f"{AT}/picture", token=token)
                    self.assertEqual((res.status, b"picture" in page.raw), (200, True) if may else (404, False))
                    if not may:
                        self.assertEqual(res.raw, none.raw, "as if there were none")
                    self.assertNotIn(b"pictureWho", page.raw)
        self.file(pictureWho="party", shown=False)
        self.assertEqual(self.get(f"{AT}/picture", token=self.ann).status, 404)
        self.assertEqual(self.get(f"{AT}/picture", token=self.dm).raw, SMALL)

    def test_a_letter_to_one_hero_is_not_announced_to_the_rest(self):
        self.file(pictureWho=["ann"], given={"id": "gv-1", "at": "T1", "who": ["ann"]})
        self.assertEqual(self.get(AT, token=self.ann).body["name"], "SECRETLETTER")
        self.change("order", order=3)
        none = self.get("/api/pages/pg-none", token=self.bo)
        res = self.get(AT, token=self.bo)
        self.assertEqual((res.status, res.raw), (404, none.raw))
        for p in ("/api/pages", "/api/pages?light=1", "/api/changes?since=0", "/api/health", "/api/campaigns"):
            for word in (b"SECRETLETTER", b"pg-h", b"gv-1"):
                self.assertNotIn(word, self.get(p, token=self.bo).raw, p)
        self.assertIn(b"pg-h", self.get("/api/changes?since=0", token=self.ann).raw)

    def test_a_link_to_a_handout_reads_its_name_only_for_whom_it_is(self):
        for who, sees in (({"pictureWho": ["ann"]}, b"Letter"), ({"pictureWho": ["bo"]}, b"..."),
                          ({"parts": [{"id": "a", "text": "x", "who": ["ann"]}]}, b"Letter"),
                          ({"parts": [{"id": "a", "text": "x", "who": ["bo"]}]}, b"..."), ({}, b"...")):
            self.sandbox.write_record("pages", "pg-t", {"id": "pg-t", "kind": "handout", "name": "Letter", "shown": True,
                                                        "picture": data_url(png(4, 4)), "pictureWho": "dm", "parts": [], **who})
            self.sandbox.write_record("pages", "pg-l", {"id": "pg-l", "kind": "lore", "name": "L", "shown": True,
                                                        "parts": [{"id": "p", "text": "See [Letter](pages/pg-t).", "who": "party"}]})
            raw = self.get("/api/pages/pg-l", token=self.ann).body["parts"][0]["text"].encode()
            self.assertIn(b"See " + sees + b".", raw.replace(b"[", b"").replace(b"](pages/pg-t)", b""), who)

    def test_when_it_was_given_is_told_to_whom_it_was_given(self):
        self.file(pictureWho="party")
        self.assertNotIn("given", self.get(AT, token=self.ann).body)
        self.change("given", given={"id": "gv-2", "at": "T2", "who": ["ann", "zed"]})
        given = self.get(AT, token=self.ann).body["given"]
        self.assertEqual((given["id"], given["at"], sorted(given)), ("gv-2", "T2", ["ago", "at", "id"]))
        self.assertLess(given["ago"], 5)
        for path in (AT, "/api/pages", "/api/pages?light=1"):
            self.assertNotIn(b"gv-2", self.get(path, token=self.bo).raw)
            self.assertIn(b"gv-2", self.get(path, token=self.ann).raw)
            self.assertNotIn(b"zed", self.get(path, token=self.ann).raw)
        # From before this server started, nobody can say how long ago.
        self.file(pictureWho="party", given={"id": "gv-old", "at": "T0", "who": "party"})
        self.assertEqual(self.get(AT, token=self.bo).body["given"], {"id": "gv-old", "at": "T0"})

    def test_a_page_saved_without_its_picture_keeps_it(self):
        self.file(pictureWho="party")
        page = self.get(AT, token=self.dm).body
        self.change("name", **{**page, "name": "A letter"})
        self.assertEqual((self.disk()["picture"], self.disk()["name"]), (PLAIN, "A letter"))
        self.put(AT, page, token=self.dm)
        self.assertEqual(self.disk()["picture"], PLAIN, "saved whole, with the address it came with")
        self.assertEqual(self.change("order", order=1, _was={}).body["record"]["picture"], page["picture"])
        # Two screens: the second had seen the picture that is there now.
        other = data_url(png(5, 5))
        self.change("picture", picture=other, _was={"picture": page["picture"]})
        late = self.put(f"{AT}?changed=picture", {"picture": PLAIN, "_was": {"picture": page["picture"]}}, token=self.dm)
        self.assertEqual((late.status, self.disk()["picture"]), (409, other))
        self.change("picture", picture=None)
        self.assertEqual(self.get(f"{AT}/picture", token=self.dm).status, 404)

    def test_a_backup_holds_it_and_only_the_dm_asks_for_one(self):
        self.file(pictureWho=["ann"], source="SECRETSOURCE")
        self.assertEqual(self.get("/api/pages?whole=1", token=self.dm).body[0]["picture"], PLAIN)
        for token in (self.ann, self.bo):
            self.assertEqual(self.get("/api/pages?whole=1", token=token).raw, self.get("/api/pages", token=token).raw)

    def test_a_drawing_that_may_hold_a_script_is_only_a_file(self):
        self.file(pictureWho="party", picture=data_url(SVG.encode(), "image/svg+xml"))
        res = self.get(f"{AT}/picture", token=self.ann)
        self.assertEqual((res.headers["Content-Type"], res.headers["Content-Disposition"]),
                         ("application/octet-stream", "attachment"))


def suggestion(i, hero="ann", text="I think the baron is lying", **more):
    return {"id": f"sg-{i}", "ts": f"2026-12-24T10:00:{i % 60:02d}.000Z", "type": "suggestion", "characterId": hero,
            "campaignId": "c", "payload": {"text": text}, **more}


def answered(i, as_="kept", hero="ann"):
    return {"id": f"an-{i}", "ts": "2026-12-24T11:00:00.000Z", "type": "suggestion_answered", "characterId": hero,
            "payload": {"id": f"sg-{i}", "ts": suggestion(i)["ts"], "as": as_}}


class WhoHearsOfASuggestion(Seated):
    ASK = "/api/events?limit=0&type=suggestion,suggestion_answered"

    def say(self, *events, token=None, want=200):
        res = self.post("/api/events", list(events), token=token or self.ann)
        self.assertEqual(res.status, want, res.raw)
        return res

    def test_only_its_writer_and_the_dm_read_it(self):
        self.say(suggestion(1, summary="SECRETSUM", tags=["SECRETTAG"], payload={"text": " lying ", "why": "SECRETWHY", "pageId": "pg-x"}))
        self.say(answered(1), token=self.dm)
        self.assertEqual(self.seen(self.dm, path=self.ASK), ["sg-1", "an-1"])
        self.assertEqual(self.seen(self.ann, path=self.ASK), ["sg-1", "an-1"])
        raw = self.get(self.ASK, token=self.ann)
        self.assertNotIn(b"SECRET", raw.raw, "only what is known of one is kept")
        rows = raw.body["events"] if isinstance(raw.body, dict) else raw.body
        self.assertEqual(rows[0]["payload"], {"text": "lying", "pageId": "pg-x"})
        for token in (self.bo, None):
            for extra in ("", "&own=ann", "&own=*", "&characterId=ann"):
                self.assertNotIn(b"sg-1", self.get(self.ASK + extra, token=token).raw)

    def test_it_is_in_no_story_and_no_total(self):
        before = {t: self.get("/api/events?limit=0&own=x", token=t).raw for t in (self.bo, self.dm, self.ann)}
        self.say(suggestion(1))
        self.say(answered(1), token=self.dm)
        for path in ("/api/events?limit=0&own=x", "/api/events?limit=0", "/api/events?limit=0&own=ann"):
            for token in before:
                self.assertNotIn(b"suggestion", self.get(path, token=token).raw)
        rows = json.loads(self.get("/api/events?limit=0&own=x", token=self.bo).raw)
        was = json.loads(before[self.bo])
        drop = lambda r: {k: v for k, v in r.items() if k != "cursor"} if isinstance(r, dict) else r   # noqa: E731
        self.assertEqual(drop(rows), drop(was), "not even as a line held back")
        self.assertIn(b"sg-1", self.get("/api/events?limit=0&own=*", token=self.dm).raw, "a backup has it")

    def test_nobody_is_told_that_one_was_made(self):
        def news(act):
            since = self.get("/api/changes?since=0", token=self.bo).body["rev"]
            act()
            got = self.get(f"/api/changes?since={since}", token=self.bo).body["changes"]
            return [{k: v for k, v in c.items() if k not in ("rev", "at", "ts")} for c in got]
        hidden = news(lambda: self.put("/api/pages/pg-q", {"kind": "lore", "name": "x"}, token=self.dm))
        self.assertEqual(len(hidden), 1)
        self.assertEqual(news(lambda: self.say(suggestion(1))), hidden)
        self.assertEqual(news(lambda: self.say(answered(1), token=self.dm)), hidden)

    def test_a_player_writes_only_in_the_name_of_their_hero_and_never_the_answer(self):
        self.say(suggestion(1), token=self.bo, want=403)
        self.say(suggestion(1), token=self.dm, want=403)
        self.say(suggestion(1, hero=None), want=403)
        self.say(suggestion(1, text="   "), want=403)
        self.say(suggestion(1, text="x" * 601), want=403)
        self.say(suggestion(1))
        self.say(answered(1), want=403)
        self.say(answered(1, as_="refused"), token=self.dm, want=403)
        moved = {"id": "m", "ts": "2026-12-24T12:00:00.000Z", "type": "readers_changed", "characterId": "ann",
                 "payload": {"id": "sg-1", "ts": suggestion(1)["ts"], "for": "party"}}
        self.post("/api/events", [moved], token=self.ann)
        self.assertNotIn(b"sg-1", self.get(self.ASK, token=self.bo).raw, "not even its writer can hand it round")
        self.post("/api/events", [{**suggestion(2), "for": "party"}], token=self.ann)
        self.assertNotIn(b"sg-2", self.get(self.ASK, token=self.bo).raw)

    def test_one_seat_can_only_pile_up_so_many(self):
        self.say(*[suggestion(i) for i in range(6)])
        self.say(*[suggestion(i) for i in range(6, 12)], want=429)
        self.say(*[suggestion(i) for i in range(6, 10)])
        self.say(suggestion(10), want=429)
        self.say(suggestion(1), want=200)                        # the same one again: a reply was lost
        self.say(suggestion(10, hero="bo"), token=self.bo)
        self.say(answered(3, "read"), token=self.dm)
        self.say(suggestion(10))
        self.say(suggestion(11), want=429)


# What a picture on the clipboard is to the page.
PASTE = """async ([sel, b64, type]) => { const d = new DataTransfer();
  d.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], 'a.png', { type }));
  document.querySelector(sel).dispatchEvent(new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true })); }"""


# Slow wifi: what this screen saves is on its way for a while. `[ms, path]`, in the page's quick time.
LATE = """([ms, path]) => { const own = window.fetch; window.fetch = async (u, o) => {
  if ((o?.method || 'GET') !== 'GET' && String(u).includes(path)) await new Promise((ok) => setTimeout(ok, ms));
  return own(u, o); }; }"""


class AtTheTable(Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", {**words.hero("bo", "Bo Reed")})
        self.host()
        self.kim, self.bo = self.seat("Kim", "kim"), self.seat("Bo", "bo")

    def write(self, **more):
        self.keep("pages", {**HANDOUT, "name": "The letter", "parts": [
            {"id": "pt-a", "text": "Come alone.", "who": "dm"}, {"id": "pt-b", "text": "DMONLY", "who": "dm"}], **more})

    def desk(self, mode="dm-book"):
        return self.open(mode, role="dm", token=self.dm)

    def entry(self, page):
        self.press(page, "Pages 1")
        page.click(".book-list button:has-text('The letter')")
        self.shows(page, "Picture", ".book-pane")

    def give(self, desk, *heroes, also=()):
        desk.click(".handout-now button:text-matches('^Show it')")
        for name in heroes:
            desk.get_by_label(name).check()
        for name in also:
            desk.get_by_label(name).check()
        self.press(desk, "Show it")

    def up(self, page, yes=True):
        self.until(page, f"() => Boolean(document.querySelector('.handout')) === {json.dumps(yes)}")

    def test_shown_on_two_phones_kept_in_their_chronicle_and_taken_back(self):
        self.write(picture=None)
        phones = [self.open("sheet", token=self.kim), self.open("table", token=self.bo)]
        desk = self.desk()
        self.entry(desk)
        desk.evaluate(PASTE, ["main h3", base64.b64encode(png(2400, 300)).decode(), "image/png"])
        self.came(lambda: str(self.disk("pages", "pg-h")["picture"])[:15], "data:image/jpeg")
        self.until(desk, "() => document.querySelector('.handout-thumb img')?.naturalWidth === 1800")
        self.assertFalse(phones[0].locator(".handout").count())
        copy = desk.evaluate("async () => JSON.stringify(await (await import('/core/transfer.js')).makeBackup((await import('/core/db.js')).db))")
        self.assertIn(self.disk("pages", "pg-h")["picture"], copy, "a backup holds the picture")
        began = time.monotonic()
        self.give(desk, also=["Part 1: Come alone."])
        for phone in phones:
            phone.wait_for_function("() => document.querySelector('.handout .map-img')?.naturalWidth === 1800", timeout=8000)
        took = time.monotonic() - began
        self.assertLess(took, 2, "two phones within two seconds")
        for phone in phones:
            self.assertIn("Come alone.", phone.inner_text(".handout"))
            self.assertNotIn("DMONLY", phone.content())
            self.assertLessEqual(phone.evaluate("() => document.querySelector('.handout .map-img').getBoundingClientRect().width"), 391,
                                 "all of it in sight")
        phones[0].keyboard.press("Escape")
        self.up(phones[0], False)
        phones[0].goto(f"{self.base}/#chronicle")
        phones[0].click("[data-door='dm']")
        self.shows(phones[0], "The letter", ".chron-handouts")
        self.press(phones[0], "The letter", ".chron-handouts")
        self.up(phones[0])
        self.press(desk, "Take it back")
        for phone in phones:
            self.up(phone, False)
        self.until(phones[0], "() => !document.querySelector('.chron-handouts')")
        self.until(phones[1], "() => !document.querySelector('.dm-notes')")
        self.assertEqual([p.crashed for p in (*phones, desk)], [[], [], []])

    def test_chosen_heroes_and_nobody_else(self):
        # Written for the party and not out yet: it does not slip out with the rest.
        self.write(shown=False, pictureWho="party", parts=[{"id": "pt-a", "text": "Come alone.", "who": "party"},
                                                           {"id": "pt-b", "text": "DMONLY", "who": "party"}])
        kim, bo = self.open("table", token=self.kim), self.open("table", token=self.bo)
        desk = self.desk()
        self.entry(desk)
        desk.click(".handout-now button:text-is('Show it now')")
        desk.get_by_label("Kim Ironhand").check()
        desk.get_by_label("Part 2: DMONLY").uncheck()
        self.press(desk, "Show it")
        self.up(kim)
        self.heard_all(bo)
        self.assertEqual((bo.locator(".handout, .handout-notice").count(), "The letter" in bo.content()), (0, False))
        kept = self.disk("pages", "pg-h")
        self.assertEqual((kept["pictureWho"], [p["who"] for p in kept["parts"]]), (["kim"], [["kim"], "dm"]))
        self.give(desk, "Bo Reed", also=[])
        self.up(bo)
        self.came(lambda: self.disk("pages", "pg-h")["pictureWho"], ["kim", "bo"])

    def test_taken_back_while_it_is_still_being_shown(self):
        self.write()
        kim, bo = self.open("table", token=self.kim), self.open("table", token=self.bo)
        desk = self.desk()
        self.entry(desk)
        desk.evaluate(LATE, [2400, "/api/"])
        # Two heroes, one straight after the other: both get it.
        self.give(desk, "Kim Ironhand")
        self.up(kim)
        self.give(desk, "Bo Reed")
        self.up(bo)
        self.press(desk, "Take it back")
        self.up(kim, False)
        self.up(bo, False)
        self.assertEqual(self.disk("pages", "pg-h")["shown"], False)
        self.until(desk, "() => !document.querySelector('.handout-now').innerText.includes('Take it back')")
        self.assertEqual(desk.locator(".reveal-done").count(), 0, "nothing says that it is shown")
        self.assertEqual([p.crashed for p in (kim, bo, desk)], [[], [], []])

    def test_a_line_that_is_long_on_its_way_reaches_the_open_chronicle(self):
        self.write()
        bo, desk = self.open("chronicle", token=self.bo), self.desk()
        self.entry(desk)
        desk.evaluate(LATE, [4000, "/api/events"])
        self.give(desk)
        self.up(bo)
        bo.keyboard.press("Escape")
        self.shows(bo, "From the DM: The letter", "main")

    def test_one_line_one_notice_and_one_undo(self):
        self.write(shown=False, pictureWho="party", tonight=True)
        kim, bo = self.open("table", token=self.kim), self.open("chronicle", token=self.bo)
        desk = self.desk("dm-stage")
        desk.click("[aria-label='Show it now: The letter']")
        desk.click("[data-ready] [aria-label='Only to Kim Ironhand']")
        self.up(kim)
        self.shows(desk, "Shown now to Kim Ironhand.", "[data-ready]")
        self.came(lambda: [(e["for"], e["payload"]["what"]) for e in self.story("note_shown")], [(["kim"], ["picture"])])
        self.heard_all(bo)
        self.assertEqual(kim.evaluate("() => window.said"), [], "it is open, and nothing says so as well")
        self.assertEqual((bo.evaluate("() => window.said"), "The letter" in bo.content()), ([], False))
        self.press(desk, "Undo")
        self.up(kim, False)
        self.came(lambda: [self.disk("pages", "pg-h")[k] for k in ("shown", "pictureWho", "tonight")], [False, "party", True])
        # To everybody. The Chronicle that stands open gets the handout and the line by itself.
        desk.click("[aria-label='Show it now: The letter']")
        self.press(desk, "To everybody", "[data-ready]")
        self.up(bo)
        bo.keyboard.press("Escape")
        self.shows(bo, "From the DM: The letter", "main")
        self.assertFalse(self.disk("pages", "pg-h")["tonight"])

    def test_two_shown_running_both_reach_the_open_chronicle(self):
        """The line of the first is not the one of the second."""
        for i, name in enumerate(("Alpha note", "Beta note")):
            self.keep("pages", {**HANDOUT, "id": f"pg-{i}", "name": name, "tonight": True, "shown": False, "pictureWho": "party", "parts": []})
        bo, desk = self.open("chronicle", token=self.bo), self.desk("dm-stage")
        desk.evaluate(LATE, [2400, "/api/events"])
        for name in ("Alpha note", "Beta note"):
            desk.click(f"[aria-label='Show it now: {name}']")
        desk.evaluate("() => [...document.querySelectorAll('[data-ready] button')].filter((b) => b.textContent === 'To everybody').forEach((b) => b.click())")
        for name in ("Alpha note", "Beta note"):
            self.until(bo, f"() => document.querySelector('main').textContent.includes('From the DM: {name}')")

    def test_shown_taken_back_and_shown_again_is_shown(self):
        self.write()
        kim, desk = self.open("table", token=self.kim), self.desk()
        self.entry(desk)
        desk.evaluate(LATE, [8000, "/api/events"])
        self.give(desk, "Kim Ironhand")
        self.up(kim)
        self.press(desk, "Take it back")
        self.give(desk, "Kim Ironhand")
        self.came(lambda: len(self.story("note_shown")), 2)
        self.assertTrue(self.disk("pages", "pg-h")["shown"])

    def test_the_line_in_the_story_fails_and_the_way_back_is_there(self):
        self.write(shown=False)
        desk = self.desk()
        self.entry(desk)
        desk.route("**/api/events", lambda r: r.abort() if r.request.method == "POST" else r.fallback())
        self.give(desk)
        self.told(desk, "the line in the Story was not written")
        self.assertTrue(self.disk("pages", "pg-h")["shown"])
        self.press(desk, "Undo")
        self.came(lambda: self.disk("pages", "pg-h")["shown"], False)

    def test_a_quest_for_one_hero(self):
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "Lost keeper", "state": "open", "shown": False,
                            "parts": [{"id": "pt-q", "text": "DMONLY", "who": "dm"}], "steps": [], "told": []})
        kim, bo = self.open("table", token=self.kim), self.open("table", token=self.bo)
        desk = self.desk()
        self.press(desk, "Pages 1")
        desk.click(".book-list button:has-text('Lost keeper')")
        desk.click("[aria-label='Show to some heroes: Lost keeper']")
        desk.get_by_label("Kim Ironhand", exact=True).check()
        self.press(desk, "Show to Kim Ironhand")
        self.told(kim, "The DM has something for you")
        self.shows(kim, "1 new", "[data-door='notes']")
        kim.click("[data-door='notes']")
        bo.click("[data-door='notes']")
        self.shows(kim, "Lost keeper", ".party-quests")
        self.shows(desk, "Kim Ironhand can see this now.", ".book-pane")
        self.heard_all(bo)
        self.assertEqual((bo.evaluate("() => window.said"), "Lost keeper" in bo.content()), ([], False))
        self.came(lambda: [(e["for"], e["payload"]["what"]) for e in self.story("note_shown")], [(["kim"], ["page"])])
        self.press(desk, "Undo")
        self.until(kim, "() => !document.querySelector('.party-quests')")
        self.assertEqual(self.get("/api/events?limit=0&type=note_shown", token=self.kim).body, [])

    def test_a_page_put_back_has_its_picture(self):
        self.write(picture=data_url(png(40, 30)))
        desk = self.desk()
        self.entry(desk)
        self.until(desk, "() => document.querySelector('.handout-thumb img')?.naturalWidth === 40")
        was = self.disk("pages", "pg-h")["picture"]
        self.cut(desk)
        desk.get_by_label("Part 1", exact=True).fill("Come with a friend.")
        desk.keyboard.press("Tab")
        self.told(desk, "ot saved")
        self.request("DELETE", "/api/pages/pg-h", token=self.dm)
        self.mend(desk)
        desk.click("button:has-text('Add it again')")
        self.until(desk, "() => Boolean(document.querySelector('.handout-thumb'))")
        self.assertEqual((self.disk("pages", "pg-h")["picture"], self.disk("pages", "pg-h")["parts"][0]["text"]), (was, "Come with a friend."))

    def test_somebody_typing_or_rolling_gets_a_quiet_line(self):
        self.write()
        kim = self.open("chronicle", token=self.kim)
        kim.click(".s-write")                                    # the journal is a sheet on a phone
        kim.fill(".action-sheet textarea", "We lost the")
        bo = self.open("table", token=self.bo)
        bo.evaluate("() => { const d = document.createElement('div'); d.className = 'rollcard'; document.body.append(d); }")
        desk = self.desk()
        self.entry(desk)
        self.give(desk)
        for phone in (kim, bo):
            self.shows(phone, "The DM is showing you: The letter", ".handout-notice")
            self.assertEqual(phone.locator(".handout").count(), 0)
        kim.keyboard.type(" mule")
        self.assertEqual(kim.input_value(".action-sheet textarea"), "We lost the mule")
        self.press(kim, "Back", ".action-sheet")                 # the line waits under the sheet, as every card does
        self.press(kim, "Look")
        self.up(kim)
        self.press(kim, "Close", ".handout")
        self.assertEqual(kim.locator(".handout, .handout-notice").count(), 0)
        self.shows(kim, "We lost the mule", ".s-write")
        kim.click(".s-write")
        self.assertEqual(kim.input_value(".action-sheet textarea"), "We lost the mule")
        self.press(desk, "Take it back")
        self.until(bo, "() => !document.querySelector('.handout-notice')")

    def test_a_phone_that_comes_late_finds_it_in_the_notes(self):
        self.write(pictureWho="party", given={"id": "gv-1", "at": "2026-12-24T20:00:00.000Z", "who": "party"})
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='notes']")
        self.shows(phone, "The letter", ".dm-notes")
        self.assertEqual(phone.locator(".handout").count(), 0)
        asked = []
        phone.on("request", lambda r: "/picture" in r.url and asked.append(r.url))
        phone.wait_for_timeout(200)
        self.assertEqual(asked, [], "a picture nobody looks at is not asked for")
        phone.click(".dm-notes summary")
        self.until(phone, "() => document.querySelector('.dm-notes .handout-thumb img')?.naturalWidth === 4")
        phone.click(".dm-notes .handout-thumb")
        self.up(phone)
        self.assertEqual(len(asked), 1)

    def test_two_fingers_make_it_bigger(self):
        self.write(picture=data_url(png(600, 600)), pictureWho="party")
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='notes']")
        phone.click(".dm-notes summary")
        phone.click(".dm-notes .handout-thumb")
        self.up(phone)
        width = "() => document.querySelector('.handout .map-img').getBoundingClientRect().width"
        self.until(phone, f"() => Math.abs(({width})() - 390) < 2")
        cdp = phone.context.new_cdp_session(phone)
        cdp.send("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 2})

        def touch(kind, *xs):
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [
                {"x": x, "y": 400, "id": i} for i, x in enumerate(xs)]})
        touch("touchStart", 150)
        touch("touchStart", 150, 250)
        touch("touchMove", 100, 300)
        touch("touchEnd")
        self.assertAlmostEqual(phone.evaluate(width), 780, delta=20)
        # One finger moves it again afterwards.
        left = "() => document.querySelector('.handout .map-img').getBoundingClientRect().left"
        was = phone.evaluate(left)
        touch("touchStart", 200)
        touch("touchMove", 230)
        touch("touchMove", 260)
        touch("touchEnd")
        self.assertAlmostEqual(phone.evaluate(left) - was, 60, delta=15)

    def test_a_suggestion_reaches_the_dm_and_nobody_else(self):
        self.write(kind="lore", name="The baron", picture=None, parts=[{"id": "pt-a", "text": "A kind man.", "who": "party"}])
        self.keep("npcs", {"id": "n1", "name": "Ilse", "campaignId": "c", "notes": ["Old"]})
        self.post("/api/events", [{"id": "e1", "ts": "2026-12-24T10:00:00.000Z", "type": "journal", "characterId": "kim",
                                   "payload": {"text": "We sailed"}, "for": "party"}], token=self.kim)
        desk, deck = self.desk("dm-story"), self.desk("dm-deck")
        bo = self.open("table", token=self.bo)
        kim = self.open("table", token=self.kim)
        kim.click("[data-door='notes']")
        bo.click("[data-door='notes']")
        bo.wait_for_selector(".dm-notes")
        self.shows(bo, "No words for you yet.", "main")        # the page is whole
        before = bo.inner_text("main")
        kim.click(".dm-notes summary")

        def send(text):
            kim.locator(".suggest summary").first.click()
            kim.fill(".suggest textarea", text)
            self.press(kim, "Send to the DM")
            self.shows(kim, text, ".suggested")
        self.refuse(kim)
        kim.click(".suggest summary")
        kim.fill(".suggest textarea", "I think he is lying")
        self.press(kim, "Send to the DM")
        self.told(kim, "Not saved")
        self.assertEqual(kim.input_value(".suggest textarea"), "I think he is lying")
        self.mend(kim)
        self.press(kim, "Send to the DM")
        for page in (desk, deck):
            self.shows(page, "Kim Ironhand: I think he is lying", ".dm-suggested")
        self.shows(kim, "Sent", ".suggested")
        self.press(desk, "Keep as a page")
        self.shows(kim, "Kept", ".suggested")
        self.until(deck, "() => !document.querySelector('.dm-suggested')")
        made = [p for p in self.get("/api/pages", token=self.dm).body if p["id"] != "pg-h"]
        self.assertEqual([(p["name"], p["shown"], p["parts"][0]["who"], p["source"]) for p in made],
                         [("I think he is lying", False, "dm", "Suggested by Kim Ironhand")])
        send("Ilse knows him")
        self.shows(deck, "Ilse knows him", ".dm-suggested")
        self.press(deck, "Add to a person")
        self.press(deck, "Add it")
        self.came(lambda: self.disk("npcs", "n1")["notes"], ["Old", "Kim Ironhand suggests: Ilse knows him"])
        send("Is it raining?")
        self.shows(desk, "Is it raining?", ".dm-suggested")
        self.press(desk, "Dismiss")
        self.shows(kim, "Read", ".suggested")
        self.heard_all(bo)
        self.assertEqual(bo.inner_text("main"), before)
        self.assertEqual([p.crashed for p in (kim, bo, desk, deck)], [[]] * 4)

    def test_a_journal_line_can_be_suggested(self):
        page = self.open("chronicle", token=self.kim)
        page.click(".s-write")
        page.fill("[data-keep^='chronicle:journal']", "The mill is empty at night")
        self.press(page, "Add to tonight")
        page.click(".s-thing:has-text('The mill is empty')")      # the line opens in a sheet
        page.click(".action-sheet .suggest summary")
        self.assertEqual(page.input_value(".action-sheet .suggest textarea"), "The mill is empty at night")
        self.press(page, "Send to the DM", ".action-sheet")
        self.shows(page, "Sent", ".suggested")
        self.assertEqual(len(self.story("suggestion")), 1)


class OnOneDevice(Screens):
    def test_no_table_shows_it_here(self):
        page = self.page(role="dm", last="kim")
        page.goto(f"{self.base}/?local=1#dm-book")
        page.wait_for_selector("main button:visible")
        self.keep("pages", {**HANDOUT, "name": "The letter"})
        page.goto(f"{self.base}/#dm-book")
        page.reload()
        self.press(page, "Pages 1")
        page.click(".book-list button:has-text('The letter')")
        self.press(page, "Show it now")
        self.press(page, "Show it")
        self.until(page, "() => document.querySelector('.handout .map-img')?.naturalWidth === 4")
        page.keyboard.press("Escape")
        self.until(page, "() => !document.querySelector('.handout')")
        self.shows(page, "Shown to the whole party", ".handout-now")


if __name__ == "__main__":
    unittest.main()
