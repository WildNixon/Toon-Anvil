"""The prep sheet, the recap and the next session (3.5 plan, C1, C2 and C6):
what a player is sent of each, asked for by hand, and the screens in a browser."""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import time
import unittest

import tests.test_words as words
from tests._harness import serve, table
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens, hero

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SHEET = {"id": "prep-SECRETID-1", "campaignId": "c", "n": 1, "shown": True, "who": "party", "createdAt": "T0",
         "lines": [{"id": "l1", "step": "clues", "text": "SECRETCLUE", "shown": True, "who": "party"}]}
RECAP = {"id": "pg-r", "campaignId": "c", "kind": "recap", "name": "Night 1", "shown": True, "night": 1, "sessionId": "SECRETSESSION",
         "createdAt": "T0", "why": "SECRETWHY", "parts": [{"id": "pt-a", "text": "They met [Vex](people/npc-SECRETVEX).", "who": "party"},
                                                          {"id": "pt-b", "text": "SECRETPART", "who": "dm"}]}


def line(i, kind, payload, who="ann", **more):
    return {"id": f"e{i}", "ts": f"2026-12-24T10:00:{i:02d}.000Z", "type": kind, "characterId": who, "campaignId": "c", "v": 2,
            "cat": "rp", "summary": f"{kind} {json.dumps(payload)}", "payload": payload, **more}


def a_week_on(self):
    """Nothing was logged for a week. A table closed and opened the same evening is the same session."""
    then = time.time() - 7 * 86400
    os.utime(serve.EVENT_LOG, (then, then))


class WhoReads(Seated):
    def file(self, store, record, **more):
        rec = {**record, **more}
        res = self.put(f"/api/{store}/{rec['id']}", rec, token=self.dm)
        self.assertEqual(res.status, 200, res.raw)

    def log(self, *events, token=None, status=200):
        res = self.post("/api/events", list(events), token=token or self.dm)
        self.assertEqual(res.status, status, res.raw)

    # ---- the sheet ----

    def test_no_player_reads_a_sheet_or_hears_of_one(self):
        def news(token):
            return self.get("/api/changes?since=0", token=token).body["changes"]
        before = {t: news(t) for t in (self.ann, None)}
        self.file("preps", SHEET)
        rid = SHEET["id"]
        for token in (self.ann, None):
            self.assertEqual(self.get("/api/preps", token=token).body, [])
            self.assertEqual(self.get(f"/api/preps/{rid}", token=token).raw, self.get("/api/preps/prep-nobody", token=token).raw)
            self.assertEqual(news(token), before[token], "not even that something was saved")
            for path in ("/api/health", "/api/table", "/api/events", "/api/pages", "/api/campaigns", f"/api/copies?kind=preps&id={rid}"):
                self.assertNotIn(b"SECRET", self.get(path, token=token).raw, path)
                self.assertNotIn(b"preps", self.get(path, token=token).raw, path)
        self.assertEqual([s["id"] for s in self.get("/api/preps", token=self.dm).body], [rid])
        self.assertIn("preps", [c["kind"] for c in news(self.dm)])
        self.assertEqual(self.get("/api/preps?as=ann", token=self.dm).body, [])

    def test_no_player_writes_or_removes_one(self):
        self.file("preps", SHEET)
        for token in (self.ann, None):
            self.assertIn(self.put("/api/preps/prep-new", {**SHEET, "id": "prep-new"}, token=token).status, (401, 403))
            self.assertIn(self.put(f"/api/preps/{SHEET['id']}?changed=n", {**SHEET, "n": 9}, token=token).status, (401, 403))
            self.assertIn(self.delete(f"/api/preps/{SHEET['id']}", token=token).status, (401, 403))
        self.assertEqual(self.get(f"/api/preps/{SHEET['id']}", token=self.dm).body["n"], 1)

    def test_a_damaged_sheet_is_not_there_either(self):
        self.sandbox.write_record("preps", "prep-bad", {})
        (self.sandbox.data / "preps" / "prep-bad.json").write_text("{SECRET", encoding="utf-8")
        self.assertEqual(self.get("/api/preps", token=self.ann).body, [])
        self.assertEqual(self.get("/api/preps/prep-bad", token=self.ann).status, 404)

    # ---- the recap ----

    def test_a_recap_is_there_once_it_is_shown_and_field_by_field(self):
        self.file("npcs", {"id": "npc-SECRETVEX", "name": "SECRETVEX", "shown": False})
        for shown in (False, None, "true", ["bo"]):
            self.file("pages", RECAP, shown=shown)
            self.assertEqual(self.get("/api/pages", token=self.ann).body, [], shown)
        self.file("pages", RECAP)
        self.assertEqual(self.get("/api/pages/pg-r", token=self.ann).body, {
            "id": "pg-r", "campaignId": "c", "kind": "recap", "name": "Night 1", "shown": True, "createdAt": "T0", "night": 1, "opens": True,
            "parts": [{"id": "pt-a", "text": "They met ....", "who": "party"}]})
        self.file("pages", RECAP, kind="lore")
        self.assertEqual(set(self.get("/api/pages/pg-r", token=self.ann).body) & {"night", "opens"}, set())

    def test_it_opens_at_another_session_than_its_own(self):
        self.log(line(1, "choice_made", {"what": "a"}), token=self.ann)
        now = table.read()["sessionId"]
        self.file("pages", RECAP, sessionId=now)
        self.assertIs(self.get("/api/pages/pg-r", token=self.ann).body["opens"], False)
        a_week_on(self)
        self.post("/api/table/close", {}, token=self.dm)
        self.open()
        self.assertIs(self.get("/api/pages/pg-r", token=self.ann).body["opens"], True)

    def test_the_draft_is_read_as_somebody_with_no_hero(self):
        self.file("campaigns", CAMPAIGN, clocks=[{"id": "k", "label": "SECRETCLOCK", "size": 4, "filled": 4, "public": False}],
                  factions=[{"id": "f", "name": "SECRETFACTION", "public": False}])
        self.file("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "SECRETQUEST", "shown": ["ann"], "told": ["state"], "state": "done", "parts": []})
        self.log(line(1, "secret_learned", {"what": "SECRETDM"}, **{"for": "dm"}), line(2, "secret_learned", {"what": "SECRETME"}, **{"for": "me"}),
                 line(3, "journal", {"text": "SECRETJOURNAL"}, **{"for": "dm"}), line(4, "journal", {"text": "All may read this"}, **{"for": "party"}),
                 line(5, "npc_met", {"name": "Ilse"}), token=self.ann)
        self.log(line(6, "clock_advanced", {"clockId": "k", "clock": "SECRETCLOCK"}, None), line(7, "faction_standing", {"factionId": "f", "name": "SECRETFACTION"}, None),
                 line(8, "encounter_start", {"name": "SECRETAMBUSH", "combatants": ["SECRETMONSTER"]}, None), line(9, "quest_state", {"questId": "pg-q", "state": "done"}, None),
                 line(10, "section_filed", {"title": "SECRETLORE"}, None))
        self.log({**line(11, "session_answer", {"nextId": "ns-1", "answer": "no", "word": "SECRETWORD"})}, token=self.ann)
        ask = "/api/events?as=p-everybody&limit=0&campaign=c"
        raw = self.get(ask, token=self.dm).raw
        self.assertIn(b"All may read this", raw)
        self.assertIn(b"Ilse", raw)
        self.assertNotIn(b"SECRET", raw)
        self.assertIn(b"SECRETDM", self.get("/api/events?limit=0", token=self.dm).raw)
        for token in (self.ann, None):
            self.assertEqual(self.get(ask, token=token).status, 403)
        # What one player may read, and everybody not, is never in it.
        everybody = {e["id"] for e in self.get(ask, token=self.dm).body}
        for token in (self.ann, self.bo):
            self.assertLessEqual(everybody, {e["id"] for e in self.get("/api/events?limit=0&campaign=c", token=token).body})

    # ---- the next session ----

    def test_a_campaign_sends_its_next_session_field_by_field(self):
        nxt = {"id": "ns-1", "at": "2027-01-08T18:00:00.000Z", "zone": "Europe/Amsterdam", "hours": 4, "place": "At Kim's"}
        self.file("campaigns", CAMPAIGN, nextSession={**nxt, "note": "SECRETNOTE"})
        self.assertEqual(self.get("/api/campaigns/c", token=self.ann).body["nextSession"], nxt)
        for odd in ("SECRET", ["SECRET"], {"id": ["SECRET"], "at": {"a": "SECRET"}, "hours": True, "place": 4}):
            self.file("campaigns", CAMPAIGN, nextSession=odd)
            self.assertNotIn(b"SECRET", self.get("/api/campaigns/c", token=self.ann).raw)
        self.file("campaigns", CAMPAIGN)
        self.assertNotIn("nextSession", self.get("/api/campaigns/c", token=self.ann).body)

    def answer(self, i=1, who="ann", **more):
        return line(i, "session_answer", {"nextId": "ns-1", "answer": "maybe", "word": "Late", **more}, who)

    def test_a_phone_answers_for_its_own_hero_only(self):
        self.log(self.answer(), token=self.ann)
        for token, ev in ((self.ann, self.answer(who="bo")), (self.ann, self.answer(who="zed")), (self.ann, self.answer(who=None)),
                          (self.dm, self.answer()), (self.ann, self.answer(answer="SURE")), (self.ann, self.answer(word="x" * 201)),
                          (self.ann, self.answer(word=["x"])), (self.ann, self.answer(nextId="../x")), (self.ann, {**self.answer(), "payload": "yes"})):
            self.log(ev, token=token, status=403)
        self.assertEqual(self.post("/api/events", [self.answer()], token=None).status, 401)
        self.assertEqual(len(self.get("/api/events?type=session_answer", token=self.dm).body), 1)

    def test_an_answer_is_the_writers_and_the_dms(self):
        def news(token):
            return self.get("/api/changes?since=0", token=token).body["changes"]
        self.log({**self.answer(), "for": "party", "summary": "SECRETSUMMARY", "note": "SECRETNOTE"}, token=self.ann)
        ask = "/api/events?type=session_answer"
        self.assertEqual(self.seen(self.ann, path=ask), ["e1"])
        self.assertEqual(self.seen(self.dm, path=ask), ["e1"])
        self.assertEqual(self.seen(self.bo, path=ask), [])
        self.assertNotIn(b"SECRET", self.get(ask, token=self.dm).raw)
        for token in (self.ann, self.bo, self.dm):
            self.assertEqual(self.seen(token), [], "it is no part of the Story")
        self.log({"id": "m", "ts": "2026-12-24T11:00:00.000Z", "type": "readers_changed", "characterId": "ann",
                  "payload": {"id": "e1", "ts": self.answer()["ts"], "for": "party"}}, token=self.ann)
        self.assertEqual(self.seen(self.bo, path=ask), [])
        self.assertEqual([c["id"] for c in news(self.bo) if c["kind"] == "pages"], [None], "as for any page that is hidden")
        self.assertEqual([c["id"] for c in news(self.dm) if c["kind"] == "pages"], ["suggested"])


class Prep(Screens):
    def setUp(self):
        super().setUp()
        self.camp()
        self.keep("npcs", {"id": "npc-vex", "name": "Baron Vex", "campaignId": "c", "shown": False})
        self.keep("characters", hero("bo", "Bo Reed"))
        got = self.open_table("DM")
        self.dm, self.kim, self.bo = got["token"], self.sit(got["code"], "Kim", "kim"), self.sit(got["code"], "Bo", "bo")

    def sit(self, code, name, who):
        got = self.join(code, name)
        table.set_owner(got["profile"]["id"], who)
        return got["token"]

    def camp(self, **more):
        self.keep("campaigns", {**CAMPAIGN, "encounterTemplates": [{"id": "t1", "name": "Wolves at the ford", "monsters": [{"monsterId": "wolf", "count": 2}]}], **more})

    def desk(self, mode="dm-prep"):
        return self.open(mode, role="dm", token=self.dm)

    def sheets(self):
        return sorted(self.get("/api/preps", token=self.dm).body, key=lambda s: s["n"])

    def lines(self, i=-1):
        got = self.sheets()
        return [(x["step"], x["text"], bool(x.get("used"))) for x in got[i]["lines"]] if got else None

    def sheet(self, *rows, **more):
        page = self.desk("lobby")
        rid = page.evaluate("async () => { const p = await import('/core/prep.js'); return p.openSheet([], { id: 'c' }).id; }")
        self.keep("preps", {"id": rid, "campaignId": "c", "n": 1, "createdAt": "2026-12-20T10:00:00.000Z",
                            "lines": [{"id": f"pt-{i}", "step": step, "text": text, **(extra[0] if extra else {})} for i, (step, text, *extra) in enumerate(rows)], **more})
        page.close()
        return rid

    def test_a_sheet_is_filled_by_a_line_and_by_a_pick(self):
        page = self.desk()
        self.assertEqual(page.locator(".prep-step").count(), 8)
        self.assertEqual(self.sheets(), [], "looking writes nothing")
        box = page.locator("[data-step='clues']")
        box.locator("textarea").fill("The bell is cracked")
        box.get_by_role("button", name="Add to Secrets and clues").click()
        self.came(self.lines, [("clues", "The bell is cracked", False)])
        for step, name in (("Important people", "Baron Vex"), ("Monsters", "Wolves at the ford")):
            page.get_by_label(f"Pick for {step}").select_option(label=name)
            page.get_by_role("button", name=f"Add to {step}").click()
        self.came(lambda: [x[1] for x in self.lines()], ["The bell is cracked", "[Baron Vex](people/npc-vex)", "Wolves at the ford"])
        self.assertEqual(self.sheets()[0]["lines"][2]["fight"], "t1")
        page.locator("[data-step='people'] .ref").wait_for()
        # A line is changed where it stands, and what was half typed elsewhere stays.
        page.locator("[data-step='scenes'] textarea").fill("half a sce")
        first = page.locator("[data-step='clues'] .prep-line textarea")
        first.fill("The bell is hollow")
        first.blur()
        self.came(lambda: self.lines()[0][1], "The bell is hollow")
        self.assertEqual(page.locator("[data-step='scenes'] textarea").input_value(), "half a sce")
        self.assertEqual(page.crashed, [])

    def test_two_screens_begin_one_sheet(self):
        one, two = self.desk(), self.desk()
        for page, text in ((one, "First"), (two, "Second")):
            page.locator("[data-step='start'] textarea").fill(text)
        for page in (one, two):
            page.evaluate("() => document.querySelector(\"[data-step='start'] .prep-add button\").click()")
        self.came(lambda: sorted(x[1] for x in self.lines() or []), ["First", "Second"])
        self.assertEqual(len(self.sheets()), 1)

    def test_the_heroes_with_little_to_do_and_their_threads(self):
        rows = [line(i, "attack", {"target": "a rat"}, "kim") for i in range(1, 6)]
        rows += [line(7, "attack", {"target": "a rat"}, "bo"), line(8, "promise_made", {"to": "Ilse", "what": "the ledger"}, "kim")]
        self.assertEqual(self.post("/api/events", rows, token=self.dm).status, 200)
        page = self.desk()
        self.assertIn("the ledger", page.locator("[data-hero='kim']").inner_text())
        self.assertNotIn("Little to do", page.locator("[data-hero='kim']").inner_text())
        self.assertIn("Little to do lately", page.locator("[data-hero='bo']").inner_text())

    def test_on_the_stage_in_two_taps(self):
        self.sheet(("clues", "Vex paid the ferryman"), ("scenes", "The ferry sinks"), ("monsters", "Wolves at the ford", {"fight": "t1"}))
        page = self.desk("dm-stage")
        self.assertFalse(page.locator(".prep-stage").is_visible())
        self.press(page, "Prep sheet")
        page.get_by_label("To the fight: Wolves at the ford").click()
        self.until(page, "() => document.querySelector('main').innerText.includes('Wolf')")
        self.came(self.lines, [("clues", "Vex paid the ferryman", False), ("scenes", "The ferry sinks", False), ("monsters", "Wolves at the ford", True)])
        self.assertTrue(page.locator(".prep-stage").is_visible(), "it stays open beside the fight")
        page.get_by_label("Played: The ferry sinks").click()
        self.came(lambda: self.lines()[1][2], True)
        self.assertEqual(page.evaluate("() => document.querySelector('main input[type=number]').closest('.prep-stage')"), None)
        self.assertEqual(page.crashed, [])

    def test_a_clue_is_told_to_one_hero_and_taken_back(self):
        self.sheet(("clues", "Vex paid the ferryman"), ("clues", "SECRETOTHER"))
        page = self.desk("dm-stage")
        self.press(page, "Prep sheet")
        page.get_by_label("Reveal: Vex paid the ferryman").click()
        page.locator(".prep-stage").get_by_role("button", name="Kim Ironhand").click()

        def reads(token):
            return [[x["text"] for x in p["parts"]] for p in self.get("/api/pages", token=token).body]
        self.came(lambda: reads(self.kim), [["Vex paid the ferryman"]])
        self.assertEqual(reads(self.bo), [])
        self.assertNotIn(b"SECRETOTHER", self.get("/api/pages", token=self.kim).raw)
        self.assertNotIn("SECRETOTHER", json.dumps(self.get("/api/pages", token=self.dm).body), "a clue not told is on no page")
        self.came(lambda: self.lines()[0][2], True)
        page.locator(".prep-stage").get_by_role("button", name="Undo").click()
        self.came(lambda: reads(self.kim), [])
        self.came(lambda: self.lines()[0][2], False)
        # And to everybody, once more.
        page.get_by_label("Reveal: Vex paid the ferryman").click()
        page.locator(".prep-stage").get_by_role("button", name="Everybody").click()
        self.came(lambda: reads(self.bo), [["Vex paid the ferryman"]])

    def test_ending_the_session_carries_over_clues_first(self):
        self.sheet(("scenes", "The ferry sinks"), ("people", "Ilse", {"used": "2026-12-24T10:00:00Z"}), ("clues", "Vex paid"), ("clues", "Found one", {"used": "x"}))
        self.post("/api/table/start", {"started": True}, token=self.dm)
        self.post("/api/events", [line(1, "choice_made", {"what": "Let her go"}, "kim")], token=self.kim)
        page = self.desk("lobby")
        self.press(page, "Close the table")
        self.shows(page, "1 clue and 1 other line carried over", "main")
        self.assertTrue(self.sheets()[0]["over"])
        self.press(page, "Write the recap")
        page.locator(".recap-write").wait_for()
        rows = page.evaluate("() => [...document.querySelectorAll('.prep-line textarea')].map((t) => t.value)")
        self.assertEqual(sorted(rows), ["The ferry sinks", "Vex paid"])
        self.assertEqual(len(self.sheets()), 1, "the next one is saved when it is changed")
        page.locator("[data-step='start'] textarea").fill("A storm")
        page.get_by_role("button", name="Add to A strong start").click()
        # The table is closed: this computer reads for itself.
        self.came(lambda: [(x["text"], x.get("from")) for x in self.disk_sheet(2)], [("Vex paid", 1), ("The ferry sinks", 1), ("A storm", None)])

    def disk_sheet(self, n):
        for path in (self.sandbox.data / "preps").glob("*.json"):
            rec = json.loads(path.read_text(encoding="utf-8"))
            if rec["n"] == n:
                return rec["lines"]
        return []

    def test_the_recap_is_drafted_shown_and_opens_once(self):
        self.post("/api/table/start", {"started": True}, token=self.dm)
        self.post("/api/events", [line(1, "npc_met", {"name": "Ilse", "where": "the inn"}, "kim"),
                                  line(2, "secret_learned", {"what": "SECRETWORDS"}, "kim", **{"for": "dm"})], token=self.kim)
        self.keep("pages", {"id": "pg-h", "campaignId": "c", "kind": "lore", "name": "SECRETPAGE", "shown": False, "parts": []})
        page = self.desk()
        self.press(page, "Write a recap")
        text = page.get_by_label("The recap", exact=True)
        text.wait_for()
        draft = text.input_value()
        self.assertIn("Kim Ironhand met Ilse in the inn.", draft)
        self.assertNotIn("SECRET", draft + page.get_by_label("Name of the recap").input_value())
        text.fill(draft + "\n\nAnd it rained.")
        text.blur()
        recap = lambda: [p for p in self.get("/api/pages", token=self.dm).body if p["kind"] == "recap"][0]   # noqa: E731
        self.came(lambda: "And it rained." in recap()["parts"][0]["text"], True)
        phone = self.open("sheet", token=self.kim)
        self.press(page, "Show to players")
        self.came(lambda: recap()["shown"], True)
        self.heard_all(phone)
        phone.wait_for_timeout(400)
        self.assertEqual(phone.locator(".handout").count(), 0, "not while that session is still on")
        self.assertFalse(any("Notes from the DM" in s for s in phone.evaluate("() => window.said")), "and no word of it either")
        # The next session: another table, another evening.
        a_week_on(self)
        self.post("/api/table/close", {}, token=self.dm)
        got = self.open_table("DM")
        kim = self.sit(got["code"], "Kim", "kim")
        phone = self.open("sheet", token=kim)
        self.shows(phone, "And it rained.", ".handout")
        self.press(phone, "Close")
        phone.reload()
        phone.wait_for_selector("main [data-rendered='sheet'] button:visible")
        phone.wait_for_timeout(700)
        self.assertEqual(phone.locator(".handout").count(), 0, "once")
        phone.evaluate("() => { location.hash = '#chronicle'; }")
        phone.click("[data-door='dm']")
        self.shows(phone, "And it rained.", ".chron-recaps")

    def soon(self):
        return (datetime.datetime.now() + datetime.timedelta(days=3)).strftime("%Y-%m-%d")

    def test_the_next_session_is_asked_and_answered(self):
        desk = self.desk()
        desk.get_by_label("Day", exact=True).fill(self.soon())
        desk.get_by_label("Where", exact=True).fill("At Kim's")
        self.press(desk, "Ask who comes")
        self.came(lambda: (self.disk("campaigns", "c").get("nextSession") or {}).get("place"), "At Kim's")
        for mode in ("table", "lobby"):
            phone = self.open(mode, token=self.kim)
            if mode == "table":
                self.shows(phone, "Are you coming?", "[data-door='next']")
                phone.click("[data-door='next']")
            self.shows(phone, "At Kim's", ".next-session")
            self.assertEqual(phone.locator(".next-own").count(), 1, "for their own hero, and nobody else's")
        phone.locator(".next-own input").fill("Half an hour late")
        self.press(phone, "Coming")
        self.shows(desk, "Kim Ironhand coming: Half an hour late", ".next-answers")
        self.shows(desk, "No answer yet: Bo Reed", ".next-answers")
        self.press(phone, "Cannot")
        self.shows(desk, "Kim Ironhand cannot", ".next-answers")
        self.assertEqual(desk.locator(".next-answers [data-answer]").count(), 1, "the newest one counts")
        other = self.open("table", token=self.bo)
        other.click("[data-door='world']")
        self.shows(other, "At Kim's", ".next-session")
        self.assertNotIn("Kim Ironhand cannot", other.locator("main").inner_text())
        with phone.expect_download() as got:
            self.press(phone, "Save to my calendar")
        ics = pathlib.Path(got.value.path()).read_bytes().decode("utf-8")
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n"))
        self.assertIn("LOCATION:At Kim's\r\n", ics)
        self.assertRegex(ics, r"\r\nDTSTART:\d{8}T\d{6}Z\r\nDTEND:\d{8}T\d{6}Z\r\n")

    def test_it_is_gone_when_it_is_over(self):
        ago = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)).isoformat()
        for hours, there in ((4, 0), (6, 1)):
            self.camp(nextSession={"id": "ns-1", "at": ago, "zone": "UTC", "hours": hours, "place": ""})
            for mode in ("table", "lobby"):
                phone = self.open(mode, token=self.kim)
                if mode == "table":
                    self.assertEqual(phone.locator("[data-door='next']").count(), there, (mode, hours))
                    phone.click("[data-door='world']")
                self.assertEqual(phone.locator(".next-session").count(), there, (mode, hours))


if __name__ == "__main__":
    unittest.main()
