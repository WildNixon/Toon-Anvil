"""Days with names, the timeline, and clocks that do something (3.5 plan, C3 to
C5): what a player is sent of each, asked for by hand; and the DM's screens and
the players', in a browser."""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

CALENDAR = {"months": [{"name": "Thaw", "days": 20}, {"name": "Reaping", "days": 25}], "weekdays": ["Oneday", "Twoday", "Restday"],
            "moons": [{"name": "Pale", "cycle": 10, "full": 5}], "start": {"year": 700, "month": 0, "date": 1}, "weekday": 0, "era": "of the bell",
            "festivals": [{"id": "fest-1", "name": "Lantern night", "month": 0, "date": 14, "shown": True},
                          {"id": "fest-2", "name": "SECRETFEAST", "month": 0, "date": 15, "shown": False}]}
CLOCK = {"id": "k1", "label": "The siege", "size": 4, "filled": 1, "public": True, "advanceOnDay": False, "factionId": None}
STRIKES = [{"id": "s1", "kind": "standing", "factionId": "SECRETFACTION", "by": -2},
           {"id": "s2", "kind": "quest", "questId": "SECRETQUEST", "state": "failed"},
           {"id": "s3", "kind": "reminder", "text": "SECRETWORDS", "after": 1}]
EVENT = {"id": "pg-e", "campaignId": "c", "kind": "event", "name": "", "shown": True, "createdAt": "T0", "day": 20,
         "parts": [{"id": "pt-a", "text": "The tax collector comes", "who": "party"}, {"id": "pt-b", "text": "SECRETPART", "who": "dm"}],
         "clock": "SECRETCLOCK:1", "why": "SECRETWHY"}


class WhoReads(Seated):
    def file(self, store, record, **more):
        rec = {**record, **more}
        self.assertEqual(self.put(f"/api/{store}/{rec['id']}", rec, token=self.dm).status, 200)

    def everything(self, token):
        return b"\n".join(self.get(p, token=token).raw for p in (
            "/api/campaigns", "/api/campaigns/c", "/api/pages", "/api/pages?light=1", "/api/pages?kind=event",
            "/api/pages?kind=event&light=1", "/api/changes?since=0", "/api/events?limit=0"))

    def test_a_hidden_event_is_not_there(self):
        for shown in (False, None, 1, "true"):
            self.file("pages", EVENT, shown=shown)
            for token in (self.ann, None):
                self.assertNotIn(b"pg-e", self.everything(token), shown)
                self.assertEqual(self.get("/api/pages/pg-e", token=token).status, 404)
        self.assertEqual(self.get("/api/pages/pg-e", token=self.dm).body["day"], 20)

    def test_a_shown_event_is_its_line_and_its_day(self):
        self.file("pages", EVENT)
        self.assertEqual(self.get("/api/pages/pg-e", token=self.ann).body, {
            "id": "pg-e", "campaignId": "c", "kind": "event", "name": "", "shown": True, "createdAt": "T0", "day": 20,
            "parts": [{"id": "pt-a", "text": "The tax collector comes", "who": "party"}]})
        self.assertNotIn(b"SECRET", self.everything(self.ann))
        self.file("pages", EVENT, day="SECRET", year=True, when={"a": "SECRET"})
        got = self.get("/api/pages/pg-e", token=self.ann).body
        self.assertEqual(set(got) & {"day", "year", "when"}, set())
        self.file("pages", EVENT, kind="lore", year=3, when="SECRET")
        got = self.get("/api/pages/pg-e", token=self.ann).body
        self.assertEqual(set(got) & {"day", "year", "when", "clock"}, set())

    def test_a_calendar_is_sent_without_its_hidden_festivals(self):
        self.file("campaigns", CAMPAIGN, calendar={**CALENDAR, "note": "SECRETNOTE", "months": [
            {**CALENDAR["months"][0], "why": "SECRETWHY"}, CALENDAR["months"][1]]}, heard={"day": 12, "at": "SECRETHEARD"})
        got = self.get("/api/campaigns/c", token=self.ann).body
        self.assertEqual(got["calendar"], {**CALENDAR, "festivals": [
            {"name": "Lantern night", "month": 0, "date": 14, "shown": True}]})
        self.assertNotIn("heard", got)
        self.assertNotIn(b"SECRET", self.everything(self.ann))
        self.assertIn(b"SECRETFEAST", self.everything(self.dm))

    def test_a_damaged_calendar_gives_nothing_away(self):
        for cal in ("SECRET", ["SECRET"], {"months": "SECRET", "festivals": {"SECRET": 1}, "weekdays": [{"a": "SECRET"}], "moons": ["SECRET"],
                    "start": "SECRET", "weekday": "SECRET", "era": ["SECRET"]},
                    {"festivals": [{"name": "SECRET", "shown": 1}, {"name": "SECRET", "shown": "true"}, "SECRET"]}):
            with self.subTest(cal):
                self.file("campaigns", CAMPAIGN, calendar=cal)
                self.assertNotIn(b"SECRET", self.everything(self.ann))
                self.assertEqual(self.get("/api/campaigns/c", token=self.ann).status, 200)

    def test_what_a_clock_does_is_the_dms(self):
        self.file("campaigns", CAMPAIGN, clocks=[
            {**CLOCK, "strikes": STRIKES, "dueDay": 31, "fired": {"id": "k1:1", "todo": STRIKES}, "note": "SECRETNOTE"},
            {**CLOCK, "id": "k2", "label": "SECRETLABEL", "public": False, "strikes": STRIKES}])
        got = self.get("/api/campaigns/c", token=self.ann).body
        self.assertEqual([set(c) for c in got["clocks"]], [{"id", "label", "size", "filled", "public", "advanceOnDay"}])
        self.assertNotIn(b"SECRET", self.everything(self.ann))

    def test_a_secret_clock_is_seen_as_the_standing_alone(self):
        self.file("campaigns", CAMPAIGN, factions=[{"id": "f1", "name": "The Veil", "standing": -2, "public": True}],
                  clocks=[{**CLOCK, "public": False, "strikes": STRIKES}])

        def line(i, kind, payload):
            return {"id": i, "ts": "2026-12-24T10:00:00.000Z", "type": kind, "cat": "world", "campaignId": "c",
                    "summary": "SECRETSUMMARY" if kind == "clock_effect" else "", "payload": payload}
        lines = [line("e1", "faction_standing", {"factionId": "f1", "public": True, "value": -2, "day": 12}),
                 line("hidden-line", "clock_effect", {"clockId": "k1", "standing": [{"factionId": "f1", "by": -2}], "quests": [], "reminders": 1, "day": 12})]
        self.assertEqual(self.post("/api/events", lines[1:], token=self.ann).status, 403)
        self.assertEqual(self.post("/api/events", lines, token=self.dm).status, 200)
        raw = self.get("/api/events?limit=0", token=self.ann).raw
        self.assertIn(b"e1", raw)
        for word in (b"hidden-line", b"clock_effect", b"k1", b"SECRET"):
            self.assertNotIn(word, raw)
        self.assertIn(b"clock_effect", self.get("/api/events?limit=0", token=self.dm).raw)

    def test_an_older_campaign_is_sent_as_it_was(self):
        self.file("campaigns", CAMPAIGN)
        self.assertNotIn("calendar", self.get("/api/campaigns/c", token=self.ann).body)


class Days(Screens):
    def setUp(self):
        super().setUp()
        self.camp()
        got = self.open_table("DM")
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.dm, self.kim = got["token"], seat["token"]

    def camp(self, **more):
        self.keep("campaigns", {**CAMPAIGN, "factions": [{"id": "f1", "name": "The Veil", "standing": 1, "public": True}], **more})

    def desk(self, mode="dm-deck"):
        return self.open(mode, role="dm", token=self.dm)

    def now(self):
        return self.disk("campaigns", "c")

    def events(self):
        return self.get("/api/pages?kind=event", token=self.dm).body

    def event(self, i, text, shown=False, **at):
        self.keep("pages", {"id": f"pg-{i}", "campaignId": "c", "kind": "event", "name": "", "shown": shown, "createdAt": f"2026-12-20T10:00:{i % 60:02d}.000Z",
                            "parts": [{"id": "pt", "text": text, "who": "party"}], **at})

    def test_a_calendar_names_the_days_and_moves_nothing(self):
        page = self.desk()
        sky = page.locator(".today").inner_text()
        self.assertIn("of the campaign", page.locator(".today").inner_text().lower())
        self.assertEqual(page.locator(".cal-head h3").inner_text(), "Days 1 to 30")
        page.locator(".cal-setup > summary").click()
        page.get_by_role("button", name="Twelve months").click()
        self.until(page, "() => !/of the campaign/i.test(document.querySelector('.today').innerText)")
        now = self.now()
        self.assertEqual((now["day"], now["seed"], len(now["calendar"]["months"])), (12, 7, 12))
        after = page.locator(".today").inner_text()
        self.assertEqual(sky.split("\n")[3:6], after.split("\n")[3:6], "the sky of the day is the same")
        # What was typed wrong says which line, and is still there.
        page.get_by_label("Months", exact=True).fill("Thaw 20\nReaping many")
        page.keyboard.press("Tab")
        self.told(page, '"Reaping many" cannot be read')
        self.assertEqual(page.get_by_label("Months", exact=True).input_value(), "Thaw 20\nReaping many")
        page.get_by_label("Months", exact=True).fill("Thaw 20\nReaping 25")
        page.keyboard.press("Tab")
        self.came(lambda: self.now()["calendar"]["months"], CALENDAR["months"])
        page.get_by_role("button", name="Numbered days").click()
        self.came(lambda: ("calendar" in self.now(), self.now()["day"]), (False, 12))
        self.assertEqual(page.crashed, [])

    def test_reminders_are_said_when_several_days_pass_and_once(self):
        self.event(1, "The tax collector comes", day=14)
        self.event(2, "The bridge opens", day=13)
        self.event(3, "Not yet", day=40)
        self.event(4, "Long before", day=3)
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "shown": True})
        self.event(5, "[Somebody](people/n1) waits", day=15)
        page, stage = self.desk(), self.desk("dm-stage")
        self.assertEqual(page.locator(".due-strip").count(), 0)
        page.locator("[data-day='16']").click()
        page.get_by_role("button", name="Make this today").click()
        self.shows(page, "The tax collector comes", ".due-strip")
        said = page.locator(".due-strip").inner_text()
        self.assertLess(said.index("The bridge opens"), said.index("The tax collector comes"))
        self.assertNotIn("Not yet", said)
        self.assertNotIn("Long before", said)
        self.shows(stage, "The bridge opens", ".due-strip")
        self.shows(stage, "Ilse", ".due-strip .ref")
        stage.get_by_role("button", name="I have read it").click()
        for screen in (stage, page):
            self.until(screen, "() => !document.querySelector('.due-strip')")
        page.reload()
        page.wait_for_selector(".calendar-panel")
        self.assertEqual(page.locator(".due-strip").count(), 0)
        self.assertEqual((page.crashed, stage.crashed), ([], []))

    def test_something_is_planned_on_a_day(self):
        page = self.desk()
        page.locator("[data-day='20']").click()
        page.get_by_label("Add something on Day 20").fill("The tax collector comes")
        page.keyboard.press("Enter")
        self.shows(page, "The tax collector comes", ".cal-card .event-row")
        self.assertEqual([(e["day"], e["shown"]) for e in self.events()], [(20, False)])
        self.assertIn("1 of your lines", page.locator("[data-day='20']").get_attribute("aria-label"))
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='world']")
        phone.wait_for_selector(".frame .world")
        self.assertEqual(phone.locator(".party-timeline").count(), 0)
        page.get_by_role("button", name="Show to players").click()
        self.shows(phone, "The tax collector comes", ".party-timeline")
        phone.click(".f-back")
        phone.click("[data-door='notes']")
        self.assertEqual(phone.locator(".dm-notes").count(), 0, "it is not a note as well")
        phone.click(".f-back")
        phone.click("[data-door='world']")
        self.shows(phone, "The tax collector comes", ".party-timeline")
        page.get_by_role("button", name="Shown to players").click()
        self.until(phone, "() => !document.querySelector('.party-timeline')")
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def clock(self, **more):
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The light", "shown": False, "parts": [], "state": "open",
                            "told": [], "steps": [], "threads": []})
        self.camp(clocks=[{**CLOCK, "public": False, "filled": 3, "strikes": [
            {"id": "s1", "kind": "standing", "factionId": "f1", "by": -20}, {"id": "s2", "kind": "quest", "questId": "pg-q", "state": "failed"},
            {"id": "s3", "kind": "reminder", "text": "The gates are shut", "after": 0}], **more}])

    def quest(self):
        return self.disk("pages", "pg-q")["state"]

    def did(self):
        now = self.now()
        return now["factions"][0]["standing"], self.quest(), len(self.events()), now["clocks"][0]["filled"]

    def test_a_clock_strikes_once_with_two_screens_and_is_taken_back(self):
        self.clock(advanceOnDay=True)
        page, other = self.desk(), self.desk()
        plan = page.locator(".strike-plan").inner_text()
        for says in ("The Veil: standing -20, from Neutral (+1) to Hostile (-10)", "The light: failed", "The gates are shut"):
            self.assertIn(says, plan)
        for screen in (page, other):
            screen.get_by_text("Advance the day").first.dispatch_event("click")
        self.came(self.did, (-10, "failed", 1, 4))
        self.came(lambda: self.now()["clocks"][0]["fired"]["todo"], [])
        self.came(lambda: len(self.story("day_advanced")), 2)
        self.came(lambda: len(self.story("clock_effect")), 1)
        self.assertEqual([e["payload"]["value"] for e in self.story("faction_standing")], [-10])
        self.assertNotIn("k1", json.dumps(self.story("faction_standing")))
        self.shows(page, "The gates are shut", ".due-strip")
        self.shows(other, "It struck. The Veil: standing -11, to Hostile (-10)", ".strike-did")
        story = self.desk("dm-story")
        self.shows(story, "The siege did its work: The Veil -11, now Hostile (-10); The light: failed; a reminder", "main")
        page.get_by_role("button", name="Take back what The siege did").dispatch_event("click")
        other.get_by_role("button", name="Take back what The siege did").dispatch_event("click")
        self.came(self.did, (1, "open", 0, 3))
        self.came(lambda: [bool(e["payload"].get("undone")) for e in self.story("clock_effect")], [False, True])
        self.came(lambda: [e["payload"]["value"] for e in self.story("faction_standing")], [-10, 1])
        self.assertEqual((page.crashed, other.crashed, story.crashed), ([], [], []))

    def test_what_another_did_since_is_not_taken_back(self):
        self.clock(advanceOnDay=True)
        page = self.desk()
        page.get_by_text("Advance the day").first.click()
        self.came(self.did, (-10, "failed", 1, 4))
        self.came(lambda: self.now()["clocks"][0]["fired"]["todo"], [])
        quest = self.disk("pages", "pg-q")
        self.put("/api/pages/pg-q", {**quest, "state": "done"}, token=self.dm, headers={"X-Toon-Client": "tablet"})
        now = self.now()
        now["factions"][0]["standing"] = -8
        self.put("/api/campaigns/c", now, token=self.dm, headers={"X-Toon-Client": "tablet"})
        self.shows(page, "It struck.", ".strike-did")
        page.get_by_role("button", name="Take back what The siege did").click()
        self.came(self.did, (3, "done", 0, 3))

    def strike(self, page, fired=1):
        page.get_by_text("Advance the day").first.click()
        self.came(lambda: ((self.now()["clocks"][0].get("fired") or {}).get("n"), self.now()["clocks"][0].get("fired", {}).get("todo")), (fired, []))

    def test_a_reminder_that_was_written_in_since_is_left(self):
        for change in ({"parts": "The gates are shut. LONG NOTES"}, {"shown": True}, {"day": 30}):
            with self.subTest(change):
                for e in self.events():
                    (self.sandbox.data / f"pages/{e['id']}.json").unlink()
                self.clock(advanceOnDay=True)
                page = self.desk()
                self.strike(page)
                now = self.events()[0]
                now.update({**change, **({"parts": [{**now["parts"][0], "text": change["parts"]}]} if "parts" in change else {})})
                self.put(f"/api/pages/{now['id']}", now, token=self.dm, headers={"X-Toon-Client": "tablet"})
                page.get_by_role("button", name="Take back what The siege did").click()
                self.told(page, "The reminder was changed since, so it stays as it is.")
                self.came(self.did, (1, "open", 1, 3))
                self.assertEqual({k: self.events()[0][k] for k in ("parts", "shown", "day")}, {k: now[k] for k in ("parts", "shown", "day")})
                self.assertEqual(page.crashed, [])
                page.close()

    def test_one_thing_that_cannot_be_done_stops_none_of_the_others(self):
        self.clock(advanceOnDay=True)
        broken = self.sandbox.data / "pages/pg-q.json"
        broken.write_text("{broken", encoding="utf-8")
        page = self.desk()
        self.strike(page)
        self.came(lambda: len(self.events()), 1)
        self.shows(page, "could not be set to failed", ".strike-failed")
        page.reload()
        self.shows(page, "could not be set to failed", ".strike-failed")
        page.get_by_role("button", name="Take back what The siege did").click()
        self.came(lambda: (self.now()["factions"][0]["standing"], len(self.events()), self.now()["clocks"][0]["filled"]), (1, 0, 3))
        self.assertEqual(broken.read_text(encoding="utf-8"), "{broken")
        self.assertEqual(page.crashed, [])

    def test_a_day_that_has_passed_is_not_promised_again(self):
        self.clock(filled=0, dueDay=15)
        page = self.desk()
        page.locator("[data-day='20']").click()
        page.get_by_role("button", name="Make this today").click()
        self.came(self.did, (-10, "failed", 1, 4))
        page.get_by_role("button", name="Take back what The siege did").click()
        self.shows(page, "Day 15 has passed", ".strike-passed")
        self.assertNotIn("Strikes on Day 15", page.locator(".strike-part").inner_text())
        page.get_by_role("button", name="Choose a new day for The siege").click()
        field = page.get_by_label("The day The siege strikes")
        self.assertEqual((field.input_value(), page.evaluate("() => document.activeElement.ariaLabel")), ("", "The day The siege strikes"))
        page.keyboard.type("day 21")
        page.keyboard.press("Tab")
        self.shows(page, "Strikes on Day 21", ".strike-plan")
        self.assertEqual(page.locator(".strike-passed").count(), 0)
        page.get_by_text("Advance the day").first.click()
        self.came(self.did, (-10, "failed", 1, 4))
        self.assertEqual(page.crashed, [])

    def test_a_second_strike_does_what_the_first_had_left(self):
        left = [{"id": "s2", "kind": "quest", "questId": "pg-q", "state": "failed"}, {"id": "s0", "kind": "reminder", "text": "The first bell", "after": 2}]
        self.clock(strikes=[{"id": "s3", "kind": "reminder", "text": "The second bell", "after": 0}], advanceOnDay=True)
        # Emptied and filled again on a screen that had saved the clock and not
        # yet the rest: as a press on a slow line leaves it.
        page = self.desk()
        now = self.now()
        now["clocks"][0]["fired"] = {"id": "k1:1", "n": 1, "day": 12, "from": 3, "standing": [], "did": [], "todo": left, "again": True}
        hold = lambda route: route.abort()                                        # noqa: E731
        page.route("**/api/pages**", hold)
        page.route("**/api/pages/**", hold)
        self.put("/api/campaigns/c", now, token=self.dm, headers={"X-Toon-Client": "tablet"})
        self.came(lambda: "fired" in self.now()["clocks"][0], True)
        self.until(page, "() => /The siege/.test(document.querySelector('main').innerText)")
        page.get_by_text("Advance the day").first.click()
        self.came(lambda: self.now()["clocks"][0]["fired"]["n"], 2)
        self.assertEqual([(t["id"], t.get("of")) for t in self.now()["clocks"][0]["fired"]["todo"]],
                         [("s2", {"id": "k1:1", "day": 12}), ("s0", {"id": "k1:1", "day": 12}), ("s3", None)])
        page.unroute_all(behavior="wait")
        page.reload()
        self.came(lambda: (self.quest(), sorted((e["parts"][0]["text"], e["day"]) for e in self.events())),
                  ("failed", [("The first bell", 14), ("The second bell", 13)]))
        self.came(lambda: self.now()["clocks"][0]["fired"]["todo"], [])
        # Taking the second back takes back its own work and not the first's.
        page.get_by_role("button", name="Take back what The siege did").click()
        self.came(lambda: (self.quest(), [e["parts"][0]["text"] for e in self.events()]), ("failed", ["The first bell"]))
        self.assertEqual(page.crashed, [])

    def test_a_strike_left_half_done_is_finished_by_the_next_screen(self):
        self.clock(filled=4, fired={"id": "k1:1", "n": 1, "day": 12, "from": 3, "standing": [], "did": [], "todo": [
            {"id": "s2", "kind": "quest", "questId": "pg-q", "state": "failed"}, {"id": "s3", "kind": "reminder", "text": "The gates are shut", "after": 0}]})
        page = self.desk()
        self.came(self.did, (1, "failed", 1, 4))
        self.came(lambda: self.now()["clocks"][0]["fired"]["todo"], [])
        self.shows(page, "The gates are shut", ".due-strip")

    def test_a_clock_with_a_day_strikes_when_it_is_passed(self):
        self.clock(filled=0, dueDay=15)
        page, phone = self.desk(), self.open("table", token=self.kim)
        phone.click("[data-door='world']")
        self.assertIn("Strikes on Day 15", page.locator(".strike-plan").inner_text())
        page.locator("[data-day='20']").click()
        page.get_by_role("button", name="Make this today").click()
        self.came(self.did, (-10, "failed", 1, 4))
        seen = self.get("/api/events?limit=0", token=self.kim).raw + self.get("/api/campaigns", token=self.kim).raw
        self.assertIn(b"faction_standing", seen)
        for word in (b"k1", b"siege", b"gates", b"The light", b"clock_effect"):
            self.assertNotIn(word, seen)
        self.assertNotIn("siege", phone.locator("main").inner_text())
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_what_a_clock_does_is_set_on_the_deck(self):
        self.camp(clocks=[CLOCK])
        page = self.desk()
        page.locator(".strike-edit > summary").click()
        page.get_by_label("Which faction").select_option("f1")
        page.get_by_label("By how much").fill("-3")
        page.locator(".strike-add").get_by_role("button", name="Add").click()
        self.came(lambda: [(s["kind"], s["factionId"], s["by"]) for s in self.now()["clocks"][0].get("strikes", [])], [("standing", "f1", -3)])
        self.shows(page, "The Veil: standing -3, from Neutral (+1) to Unfriendly (-2)", ".strike-plan")
        page.get_by_label("The day The siege strikes").fill("in 3 days")
        page.keyboard.press("Tab")
        self.came(lambda: self.now()["clocks"][0].get("dueDay"), 15)
        self.shows(page, "Strikes on Day 15", ".strike-plan")
        page.locator(".strike-row button").first.click()
        self.came(lambda: self.now()["clocks"][0]["strikes"], [])
        self.assertEqual(page.crashed, [])

    def test_the_timeline_of_the_story(self):
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "shown": True})
        page = self.desk("dm-story")
        add = page.get_by_label("What happened, or will")
        for when, what in (("long ago", "The bell was cast"), ("day 20", "The tax collector comes"), ("day -5", "[Ilse](people/n1) came ashore")):
            page.get_by_label("When it is").fill(when)
            add.fill(what)
            page.locator(".timeline-panel").get_by_role("button", name="Add", exact=True).click()
            self.shows(page, what.split("]")[0].strip("["), ".timeline-rows")
        rows = page.locator(".timeline-rows li").all_inner_texts()
        self.assertEqual([next(i for i, r in enumerate(rows) if w in r) for w in ("bell was cast", "came ashore", "Today", "tax collector")], [0, 1, 2, 3])
        self.assertTrue(all(e["shown"] is False for e in self.events()))
        page.close()
        page = self.desk("dm-story")                             # and from the first, not only after a change
        self.shows(page, "Ilse", ".timeline-rows .ref")
        add = page.get_by_label("What happened, or will")
        self.assertEqual(page.locator(".timeline-rows .ref").count(), 1)
        add.fill("With no day")
        page.get_by_label("When it is").fill("")
        page.locator(".timeline-panel").get_by_role("button", name="Add", exact=True).click()
        self.told(page, "Say when it is first")
        self.assertEqual(add.input_value(), "With no day")
        page.get_by_role("button", name="Coming", exact=True).click()
        self.until(page, "() => !/bell was cast/.test(document.querySelector('.timeline-rows').innerText)")
        self.assertEqual(page.crashed, [])

    def test_the_book_changes_when(self):
        self.event(1, "The tax collector comes", day=20)
        page = self.desk("dm-book")
        page.locator(".book-row", has_text="The tax collector comes").click()
        when = page.locator(".book-pane").get_by_label("When", exact=True)
        self.assertEqual(when.input_value(), "Day 20")
        when.fill("long ago")
        page.keyboard.press("Tab")
        self.came(lambda: [(e.get("day"), e.get("when")) for e in self.events()], [(None, "long ago")])
        self.assertEqual(page.crashed, [])

    def test_five_hundred_events(self):
        self.camp(day=250, calendar=CALENDAR)
        for i in range(500):
            self.event(i, f"Thing number {i}", shown=True, day=i + 1)
        for mode, role, token, where in (("dm-story", "dm", self.dm, ".timeline-panel"), ("table", "player", self.kim, ".party-timeline")):
            page = self.open(mode, role=role, token=token)
            page.set_viewport_size({"width": 390, "height": 844})
            if mode == "table":
                page.click("[data-door='world']")
            self.shows(page, "Thing number 249", where)
            self.assertLessEqual(page.locator(f"{where} .timeline-rows li").count(), 41)
            page.locator(where).get_by_text("Earlier: 230 more").click()
            self.shows(page, "Thing number 171", where)
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)
            self.assertEqual(page.crashed, [])
        self.assertRegex(page.locator(".world-where").inner_text(), r"\d+ (Thaw|Reaping)")
        self.assertNotIn("SECRETFEAST", page.locator("main").inner_text())


if __name__ == "__main__":
    unittest.main()
