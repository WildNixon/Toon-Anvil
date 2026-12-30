"""The clock of the world: the hour beside the day, a thin row under the life row
(core/worldtime.js, core/passing.js, ui/clock-row.js).

First what is worked out, alone in Node, and on the server. Then the row in a
browser: that midnight does what "Advance the day" does, once, also with two
windows of the DM's; that Back undoes a press; and what a player gets of it.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_private import Seated
from tests.test_screen import APP, Bell
from tests.test_words import CAMPAIGN
from tools import giving

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

CLOCK = {"id": "k1", "label": "The tide", "size": 4, "filled": 2, "public": False, "advanceOnDay": True, "factionId": None}
VEIL = {"id": "f1", "name": "The Veil", "standing": 1, "public": True}
STRIKES = [{"id": "s1", "kind": "standing", "factionId": "f1", "by": -3}, {"id": "s3", "kind": "reminder", "text": "The gates are shut", "after": 0}]
FAKE = ("globalThis.localStorage = { getItem: () => null, setItem() {} }; globalThis.document = { addEventListener() {}, createElement: () => ({}), querySelector: () => null };"
        "globalThis.addEventListener = () => {}; globalThis.window = globalThis; globalThis.location = { hash: '', origin: 'http://x', protocol: 'http:' };")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Worked(unittest.TestCase):
    def js(self, body):
        code = (f"{FAKE} const p = await import({json.dumps((APP / 'core/passing.js').as_uri())}); const w = await import({json.dumps((APP / 'core/worldtime.js').as_uri())});"
                f"const k = {json.dumps(CLOCK)}; const camp = (more) => ({{ id: 'c', day: 12, clocks: [k], ...more }});"
                f"const out = await (async () => {{ {body} }})(); console.log(JSON.stringify(out)); process.exit(0);")
        got = subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr[-1500:])
        return json.loads(got.stdout.splitlines()[-1])

    def test_the_hours_have_names_and_a_campaign_without_one_has_none(self):
        got = self.js("""return [[0, 299, 300, 480, 720, 800, 990, 1100, 1300].map(w.partOfDay), w.clockWords(485), w.hourWords({ day: 3 }), w.hourWords({ time: 990 }),
          [undefined, null, -1, 1440, 7.5, '480'].map((time) => w.hourOf({ time })), [w.worldDay({ day: 12 }), w.worldDay({ day: 12, time: 480 }), w.worldDay({ day: 13, time: 0 })]];""")
        self.assertEqual(got[0], ["Night", "Night", "Dawn", "Morning", "Midday", "Afternoon", "Late afternoon", "Evening", "Night"])
        self.assertEqual(got[1:4], ["08:05", "", ", late afternoon"])
        self.assertEqual(got[4], [None] * 6)
        self.assertEqual(got[5][:2], [12, 12])
        self.assertAlmostEqual(got[5][2], 12 + 2 / 3)

    def test_midnight_is_passed_once_and_back_undoes_it(self):
        got = self.js("""const c = camp({ time: 1430, heard: { day: 12, at: 'T' } }); const was = JSON.stringify(c);
          const one = p.pass(c, 10), at = [c.day, c.time, c.clocks[0].filled];
          const two = p.pass(c, 10), later = [c.day, c.time, c.clocks[0].filled];
          const id = c.timeBack.id, no = p.unpass(c, 'another'); p.unpass(c, id); const once = [c.day, c.time, p.lastPress(c), p.unpass(c, id)];
          const d = JSON.parse(was); p.pass(d, 1440); const day = [d.day, d.time, d.clocks[0].filled]; p.unpass(d, d.timeBack.id);
          return { one: one.days, at, two: two.days, later, no, once, day, same: JSON.stringify(d) === was };""")
        self.assertEqual(got, {"one": 1, "at": [13, 0, 3], "two": 0, "later": [13, 10, 3], "no": None, "once": [13, 0, None, None], "day": [13, 1430, 3], "same": True})

    def test_the_first_press_starts_at_morning_and_back_leaves_no_hour(self):
        got = self.js("""const c = camp(); const was = JSON.stringify(c); p.pass(c, 60); const at = [c.day, c.time]; p.unpass(c, c.timeBack.id); return [at, JSON.stringify(c) === was];""")
        self.assertEqual(got, [[12, 540], True])

    def test_what_somebody_changed_since_is_kept(self):
        got = self.js("""const s = await import(%s); const c = camp({ time: 1430 }); p.pass(c, 10); c.clocks[0].filled = 1; const id = c.timeBack.id; p.unpass(c, id);
          const d = camp({ time: 1430 }); p.pass(d, 10); s.turnDay(d); return [c.clocks[0].filled, p.lastPress(d)];""" % json.dumps((APP / "core/strikes.js").as_uri()))
        self.assertEqual(got, [1, None])

    def test_back_keeps_what_was_read_since(self):
        got = self.js("""const t = await import(%s); const c = camp({ time: 600, heard: { day: 11, at: 'A' } }); p.pass(c, 10); t.hear(c); p.unpass(c, c.timeBack.id); const same = c.heard.day;
          const d = camp({ time: 1430, heard: { day: 11, at: 'A' } }); p.pass(d, 10); t.hear(d); p.unpass(d, d.timeBack.id); const over = d.heard.day;
          const n = camp({ time: 1430 }); p.pass(n, 10); p.unpass(n, n.timeBack.id); return [same, over, 'heard' in n];""" % json.dumps((APP / "core/timeline.js").as_uri()))
        self.assertEqual(got, [12, 12, False], "read today stays read, and tomorrow comes again")

    def test_a_minute_out_of_a_fight_is_coming_due(self):
        got = self.js("""const on = (e) => p.comingDue(camp({ time: 540 }), { heroes: [{ id: 'a', name: 'Kim', effects: [{ id: 'e', name: 'Bright', day: 12, ...e }] }] });
          return [on({ time: { rounds: 10 } }), on({ time: { rounds: 3 } }), on({ time: { rounds: 10 }, left: 4 })].flat();""")
        self.assertEqual(got, ["Bright on Kim: 1 minute left", "Bright on Kim: 3 rounds left", "Bright on Kim: 4 rounds left"])

    def test_what_is_coming_due(self):
        got = self.js("""const c = camp({ time: 540, clocks: [{ ...k, filled: 3 }, { ...k, id: 'k2', label: 'Far', filled: 1 }, { ...k, id: 'k3', label: 'Full', filled: 4 }, { ...k, id: 'k4', label: 'Bells', filled: 0, dueDay: 16 }],
            calendar: { months: [{ name: 'Thaw', days: 30 }], start: { year: 1, month: 0, date: 1 }, festivals: [{ id: 'f', name: 'Market day', month: 0, date: 14 }] } });
          const events = [{ kind: 'event', name: '', day: 20, parts: [{ text: 'The tax collector comes' }] }, { kind: 'event', name: '', day: 3, parts: [{ text: 'Past' }] }];
          const heroes = [{ id: 'a', name: 'Ada', campaignId: 'c', effects: [{ id: 'e1', name: 'Bless', time: { minutes: 60 }, day: 12 + 20 / 1440 }, { id: 'e2', name: 'Gone', time: { minutes: 60 }, day: 12, over: { why: 'day' } }] },
            { id: 'b', name: 'Kim', campaignId: 'other', effects: [{ id: 'e3', name: 'Elsewhere', time: { minutes: 600 }, day: 12 }] },
            { id: 'd', name: 'Brom', concentration: 'Far Sight', concentrationId: 'x', concentrationClock: { id: 'x', name: 'Far Sight', time: { minutes: 480 }, day: 12 } }];
          const fight = { started: true, fightId: 'f', round: 2, turn: 0, combatants: [{ id: 'r1', name: 'Ogre' }, { id: 'r2', name: 'Ada', characterId: 'a' }],
            timers: [{ on: 'r1', name: 'Prone', at: 'end', whose: 'r1', turns: 1 }, { on: 'r2', name: 'Slowed', at: 'end', whose: 'r2', turns: 3 }, { on: 'r2', name: 'Always', at: 'never', whose: 'r2', turns: 1 }] };
          return [p.comingDue(c, { events, heroes }), p.comingDue(c, { events, heroes, fight }), p.comingDue(camp())];""")
        self.assertEqual(got[0], ["The tide: 3 of 4, full at midnight", "Market day in 2 days", "Bless on Ada: 20 minutes left", "Far Sight on Brom: 7 hours left"])
        self.assertEqual(got[1], ["Prone on Ogre: this turn", "Slowed on Ada: 3 rounds left", "Bless on Ada: 20 minutes left", "Far Sight on Brom: 7 hours left", "The tide: 3 of 4, full at midnight"])
        self.assertEqual(got[2], [])

    def test_a_midnight_taken_back_gives_no_short_rest_back(self):
        got = self.js("""const h = await import(%s); const r = { type: 'rest_short', characterId: 'a' }, day = { type: 'day_advanced', payload: { day: 13 } }, back = { type: 'day_advanced', payload: { day: 12, back: true } };
          return [[r, day], [r, day, r, back], [r, r, day, back, r]].map((x) => h.shortRestsToday(x, 'a'));""" % json.dumps((APP / "core/heroacts.js").as_uri()))
        self.assertEqual(got, [0, 2, 3])


class Lasts(unittest.TestCase):
    """What lasts so many minutes goes by the hour, on the server."""

    def over(self, minutes, laid, now):
        e = {"id": "e", "key": "own:x", "name": "X", "time": {"minutes": minutes}, "day": giving.world_day(laid)}
        out, ended, _ = giving.settle([e], "hero:a", None, lambda _: None, day=giving.world_day(now))
        return bool(ended)

    def test_midnight_is_no_whole_day(self):
        late = {"day": 12, "time": 1430}
        self.assertFalse(self.over(60, late, {"day": 13, "time": 0}))
        self.assertTrue(self.over(60, late, {"day": 13, "time": 50}))
        self.assertTrue(self.over(10, late, {"day": 13, "time": 0}))
        self.assertFalse(self.over(1440, late, {"day": 13, "time": 1420}))

    def test_without_an_hour_it_is_as_it_was(self):
        self.assertFalse(self.over(60, {"day": 12}, {"day": 12}))
        self.assertTrue(self.over(1440, {"day": 12}, {"day": 13}))
        self.assertFalse(self.over(2880, {"day": 12}, {"day": 13}))
        self.assertEqual([giving.world_day(c) for c in ({"day": 12}, {"day": 12, "time": 480}, {"day": 12, "time": True}, {"day": "12"}, None)], [12, 12, 12, None, None])


class WhoReads(Seated):
    def test_a_player_gets_the_hour_and_not_what_a_press_moved(self):
        for sent, time in ((990, 990), ("SECRET", None), (True, None), (1440, None), ({"a": "SECRET"}, None)):
            camp = {**CAMPAIGN, "time": sent, "clocks": [{**CLOCK, "label": "SECRETCLOCK"}],
                    "timeBack": {"id": "SECRETBACK", "from": {"day": 11, "time": 0}, "clocks": [{"id": "SECRET", "was": 1, "now": 2}]}}
            self.assertEqual(self.put("/api/campaigns/c", camp, token=self.dm).status, 200)
            got = self.get("/api/campaigns/c", token=self.ann)
            self.assertEqual((got.body.get("time"), "timeBack" in got.body), (time, False))
            for path in ("/api/campaigns", "/api/campaigns/c", "/api/changes?since=0"):
                self.assertNotIn(b"SECRET", self.get(path, token=self.ann).raw, path)
            self.assertIn("timeBack", self.get("/api/campaigns/c", token=self.dm).body)

    def test_only_the_dm_moves_it(self):
        self.put("/api/campaigns/c", {**CAMPAIGN, "time": 600}, token=self.dm)
        self.assertEqual(self.put("/api/campaigns/c", {**CAMPAIGN, "time": 700}, token=self.ann).status, 403)
        self.assertEqual(self.get("/api/campaigns/c", token=self.dm).body["time"], 600)


class Row(Bell):
    def setUp(self):
        super().setUp()
        self.camp()
        got = self.open_table("DM")
        self.dm = got["token"]
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.kim = seat["token"]
        self.assertTrue(self.post("/api/table/start", {"started": True}, token=self.dm).body.get("ok"))

    def camp(self, **more):
        self.keep("campaigns", {**CAMPAIGN, "factions": [VEIL], "clocks": [CLOCK], **more})

    def desk(self, part="main"):
        page = self.open("dm-screen", role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.click(f"#modes [data-place='{part}']")
        page.wait_for_selector("#hour .clock-now")
        return page

    def now(self):
        return self.disk("campaigns", "c")

    def at(self):
        now = self.now()
        return now["day"], now.get("time"), now["clocks"][0]["filled"]

    def press(self, page, name):
        page.click(f"#hour .clock-presses button:text-is('{name}')")

    def says(self, page, *say):
        for w in say:
            self.until(page, "(w) => document.querySelector('#hour').innerText.includes(w)", w)

    def fight(self, page):
        page.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); r.addCustom({ name: 'Reed Wolf' }); r.addCustom({ name: 'Marsh Eel' }); r.rollInitiative();
          await r.startFight(); await r.addEffect(r.state.combatants[0].id, 'Slowed', { at: 'end', whose: r.state.combatants[0].id, turns: 3 }); }""")
        page.click("#modes [data-place='out']")
        page.click("#modes [data-place='combat']")

    def test_an_old_campaign_starts_at_morning_and_nothing_is_written_before_a_press(self):
        page = self.desk()
        self.says(page, "Day 12, 08:00", "morning")
        self.assertNotIn("time", self.now())
        self.assertTrue(page.is_disabled("[data-keep='clock:back']"))
        self.press(page, "+1 hour")
        self.says(page, "Day 12, 09:00")
        self.press(page, "+10 minutes")
        self.came(self.at, (12, 550, 2))
        self.assertEqual(self.story("day_advanced"), [])
        page.click("[data-keep='clock:back']")
        self.came(self.at, (12, 540, 2))
        self.until(page, "() => document.querySelector(\"[data-keep='clock:back']\").disabled")
        self.assertEqual(page.crashed, [])

    def test_midnight_does_what_a_day_does_and_back_takes_all_of_it_back(self):
        self.camp(time=1430, clocks=[{**CLOCK, "filled": 3, "strikes": STRIKES}])
        page = self.desk()
        self.says(page, "The tide: 3 of 4, full at midnight")
        self.press(page, "+10 minutes")
        self.came(lambda: (*self.at(), self.now()["factions"][0]["standing"], (self.now()["clocks"][0].get("fired") or {}).get("todo")), (13, 0, 4, -2, []))
        self.came(lambda: [e["payload"]["day"] for e in self.story("day_advanced")], [13])
        self.shows(page, "The gates are shut", ".due-strip")
        self.says(page, "Day 13, 00:00", "night")
        page.click("[data-keep='clock:back']")
        self.came(lambda: (*self.at(), self.now()["factions"][0]["standing"]), (12, 1430, 3, 1))
        self.came(lambda: [e["parts"] for e in self.get("/api/pages?kind=event", token=self.dm).body], [])
        self.came(lambda: [(e["payload"]["day"], bool(e["payload"].get("back"))) for e in self.story("day_advanced")], [(13, False), (12, True)])
        self.assertNotIn("timeBack", self.now())
        self.assertEqual(page.crashed, [])

    def test_back_leaves_a_clock_that_was_emptied_after_it_struck(self):
        self.camp(time=1430, clocks=[{**CLOCK, "filled": 3, "strikes": STRIKES}])
        page = self.desk()
        self.press(page, "+10 minutes")
        self.came(lambda: (*self.at(), (self.now()["clocks"][0].get("fired") or {}).get("todo")), (13, 0, 4, []))
        page.evaluate("""async () => { const { changeCampaign } = await import('/core/campaign.js'); const { fillClock } = await import('/core/strikes.js'); const { db } = await import('/core/db.js');
          await changeCampaign(await db.get('campaigns', 'c'), (c) => { fillClock(c, 'k1', 0); }); }""")
        self.assertEqual(self.at(), (13, 0, 0))
        page.click("[data-keep='clock:back']")
        self.told(page, "The tide was changed since, so it stays as it is.")
        self.came(lambda: (*self.at(), self.now()["factions"][0]["standing"]), (12, 1430, 0, 1))

    def slowly(self, page):
        """What is saved of the campaign waits until the function answered is called."""
        held, free = [], []

        def hold(route):
            if free or route.request.method == "GET":
                route.fallback()
            else:
                held.append(route)

        def go():
            free.append(1)
            for route in held:
                route.fallback()
        page.route("**/api/campaigns/c*", hold)
        return held, go

    def test_back_takes_back_the_press_that_is_not_saved_yet(self):
        for first in (True, False):
            with self.subTest(first=first):
                self.camp()
                page = self.desk()
                if not first:
                    self.press(page, "+10 minutes")
                    self.came(self.at, (12, 490, 2))
                    self.says(page, "08:10")
                held, go = self.slowly(page)
                self.press(page, "+1 hour")
                page.click("[data-keep='clock:back']", timeout=8000)
                for _ in range(200):
                    if held:
                        break
                    page.wait_for_timeout(50)
                go()
                self.told(page, "An hour taken back")
                self.came(self.at, (12, None if first else 490, 2))
                page.context.close()

    def test_back_after_a_press_that_was_not_saved_takes_back_nothing_else(self):
        page = self.desk()
        self.press(page, "+10 minutes")
        self.came(self.at, (12, 490, 2))
        self.says(page, "08:10")
        held = []
        page.route("**/api/campaigns/c*", lambda r: held.append(r) if r.request.method != "GET" else r.fallback())
        self.press(page, "+1 hour")
        page.click("[data-keep='clock:back']")
        for _ in range(200):
            if held:
                break
            page.wait_for_timeout(50)
        held[0].fulfill(status=400, content_type="application/json", body='{"error": "No room"}')
        self.until(page, "() => window.said.some((s) => s.includes('No room'))")
        page.unroute("**/api/campaigns/c*")
        # The next press waits for all that was asked before it.
        self.press(page, "+10 minutes")
        self.came(self.at, (12, 500, 2))

    def test_an_event_added_on_the_screen_is_coming_due_at_once(self):
        page = self.desk("campaign")
        page.wait_for_selector("[data-keep='cal:day:14']", state="attached")
        page.evaluate("() => { for (let n = document.querySelector(\"[data-keep='cal:day:14']\"); n; n = n.parentElement) if (n.matches('details')) n.open = true; }")
        page.click("[data-keep='cal:day:14']")
        page.fill("[data-keep='cal:add:14:what']", "The gallows go up")
        page.press("[data-keep='cal:add:14:what']", "Enter")
        self.says(page, "The gallows go up in 2 days")

    def test_two_windows_pass_one_midnight(self):
        self.camp(time=1430)
        page, other = self.desk(), self.desk("talk")
        for screen in (page, other):
            screen.locator("#hour [data-keep='clock:10']").dispatch_event("click")
        self.came(self.at, (13, 10, 3))
        for screen in (page, other):
            self.says(screen, "Day 13, 00:10")
        self.came(lambda: len(self.story("day_advanced")), 1)
        # And the last press is taken back once, from whichever window it is asked.
        for screen in (page, other):
            screen.locator("#hour [data-keep='clock:back']").dispatch_event("click")
        self.came(self.at, (13, 0, 3))
        page.wait_for_timeout(400)
        self.assertEqual(self.at(), (13, 0, 3))
        self.assertEqual((page.crashed, other.crashed), ([], []))

    def test_a_slow_save_of_ours_never_brings_an_older_hour_back(self):
        """How the book is written is saved by the page itself. The answer comes when another window has moved the clock."""
        self.camp(time=600)
        page = self.page(role="dm", token=self.dm)
        page.set_viewport_size({"width": 1366, "height": 768})
        held = []
        page.route("**/api/campaigns/c?*", lambda r: held.append((r, r.fetch())) if "changed=voice" in r.request.url else r.continue_())
        page.goto(f"{self.base}/#dm-screen")
        page.wait_for_selector("#hour .clock-now")
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertEqual(len(held), 1)
        other = self.desk()
        self.press(other, "+10 minutes")
        self.says(page, "10:10")
        route, answer = held[0]
        route.fulfill(response=answer)
        page.wait_for_timeout(500)
        self.assertIn("10:10", page.inner_text("#hour"))
        self.assertEqual(other.crashed, [])

    def test_a_long_rest_rests_nobody_and_says_so(self):
        self.camp(time=1320)
        before = self.disk("characters", "kim")
        page, phone = self.desk(), self.open("table", token=self.kim)
        self.press(page, "A long rest")
        self.came(self.at, (13, 360, 3))
        self.shows(page, "no hero is rested by it", ".clock-said")
        self.assertEqual(self.disk("characters", "kim").get("hp"), before.get("hp"))
        self.assertEqual(self.story("rest_long"), [])
        page.click(".clock-said button:text-is('Tell the players')")
        self.shows(phone, "You can take a long rest now", "body")
        self.until(page, "() => !document.querySelector('.clock-said p')")
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_t_opens_the_presses_and_not_while_somebody_types(self):
        page = self.desk()
        page.keyboard.press("t")
        page.wait_for_selector("#hour .clock-list button:focus")
        self.assertEqual([x.split("\n")[0] for x in page.locator("#hour .clock-list button").all_inner_texts()], ["Ten minutes", "An hour", "A long rest", "A day"])
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        self.came(self.at, (12, 540, 2))
        self.assertEqual(page.locator("#hour .clock-list").count(), 0)
        page.keyboard.press("t")
        page.keyboard.press("Escape")
        self.assertEqual(page.locator("#hour .clock-list").count(), 0)
        self.assertTrue(page.evaluate("() => document.activeElement.matches('#hour .clock-now')"))
        self.assertIn("T", page.inner_text("#hour .clock-now kbd"))
        page.evaluate("() => { const i = document.createElement('input'); i.id = 'typing'; document.querySelector('main').prepend(i); i.focus(); }")
        page.keyboard.press("t")
        self.assertEqual((page.input_value("#typing"), page.locator("#hour .clock-list").count()), ("t", 0))
        # A window too narrow for the buttons still has all of them under the key.
        page.set_viewport_size({"width": 1000, "height": 768})
        self.assertFalse(page.is_visible("#hour .clock-presses"))
        page.click("#hour .clock-now")
        page.click("#hour .clock-list button:has-text('Take back an hour')")
        self.came(lambda: self.now().get("time"), None)
        self.assertEqual(page.crashed, [])

    def test_t_does_nothing_under_the_menu_of_campaigns(self):
        page = self.desk()
        page.click("[data-keep='life:campaign']")
        page.wait_for_selector(".life-list button")
        page.keyboard.press("t")
        self.assertEqual((page.locator(".clock-list").count(), page.locator(".life-list").count()), (0, 1))
        page.keyboard.press("Escape")
        page.keyboard.press("t")
        page.wait_for_selector(".clock-list button:focus")

    def test_in_a_fight_it_says_the_round_and_what_runs_out(self):
        page = self.desk("combat")
        self.fight(page)
        self.says(page, "Round 1", "Slowed on", ": 3 rounds left", "Day 12, morning")
        self.assertFalse(page.is_visible("#hour .clock-presses"))
        page.evaluate("() => document.activeElement.blur()")
        page.keyboard.press("t")
        self.assertEqual(page.locator("#hour .clock-list").count(), 0)
        page.keyboard.press("n")
        page.keyboard.press("n")
        self.says(page, "Round 2", "6 seconds in")
        self.assertNotIn("time", self.now())
        self.assertEqual(page.crashed, [])

    def test_it_is_a_thin_row_on_the_five_tabs_and_only_in_a_session(self):
        self.camp(clocks=[{**CLOCK, "filled": 3, "label": "A clock with a rather long name that goes on"}, {**CLOCK, "id": "k2", "filled": 3, "label": "Another that has much to say"}])
        page = self.desk()
        for width in (1920, 1366, 1200, 1100, 800, 390):
            page.set_viewport_size({"width": width, "height": 768})
            for place in ("main", "combat", "out", "talk", "campaign"):
                page.click(f"#modes [data-place='{place}']")
                got = page.evaluate("""() => { const r = document.querySelector('#hour'), l = document.querySelector('#life'), line = r.querySelector('.clock-row-line');
                  return { over: Math.max(document.documentElement.scrollWidth - innerWidth, line.scrollWidth - line.clientWidth), h: Math.round(r.getBoundingClientRect().height), under: Math.round(r.getBoundingClientRect().top - l.getBoundingClientRect().bottom),
                    small: [...r.querySelectorAll('button')].filter((b) => b.offsetWidth && b.offsetHeight < 24).length, font: Math.min(...[...r.querySelectorAll('button, span, kbd')].filter((n) => n.offsetWidth).map((n) => parseFloat(getComputedStyle(n).fontSize))) }; }""")
                self.assertEqual((got["over"] <= 0, got["h"] <= (45 if width <= 720 else 33), got["under"], got["small"], got["font"] >= 13), (True, True, 0, 0, True), (width, place, got))
        page.set_viewport_size({"width": 1366, "height": 768})
        self.assertTrue(page.is_visible("#hour .clock-presses"))
        page.evaluate("() => { location.hash = '#dm-prep'; }")
        page.wait_for_selector("main [data-rendered='dm-prep']")
        self.assertFalse(page.is_visible("#hour"))
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        page.wait_for_selector("#hour", state="visible")
        self.post("/api/table/close", {}, token=self.dm)
        self.until(page, "() => !document.querySelector('#hour')?.getClientRects().length")
        self.assertEqual(page.crashed, [])

    def test_a_player_hears_the_hour_in_words_and_no_list(self):
        self.camp(time=1000, clocks=[{**CLOCK, "filled": 3, "label": "SECRETTIDE"}])
        phone = self.open("table", token=self.kim)
        self.shows(phone, "Day 12, late afternoon", "main")
        phone.click("[data-door='world']")
        self.shows(phone, "Day 12, late afternoon", ".world")
        self.assertNotIn("SECRETTIDE", phone.inner_text("body"))
        self.assertEqual(phone.locator("#hour").count(), 0)
        page = self.desk()
        self.press(page, "A long rest")
        self.shows(phone, "Day 13, night", ".world")
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_what_lasts_an_hour_is_over_after_an_hour_and_back_brings_it(self):
        self.camp(time=600)
        self.keep("characters", {**self.disk("characters", "kim"), "campaignId": "c"})
        page = self.desk()
        got = self.post("/api/give", {"do": "give", "act": "act-coat-0001", "to": [{"hero": "kim"}], "time": {"minutes": 60}, "own": {"name": "Warm Coat", "rules": [{"type": "ac_bonus", "value": 1}]}}, token=self.dm)
        self.assertEqual(got.status, 200, got.body)
        self.says(page, "Warm Coat on Kim Ironhand: 60 minutes left")
        on = lambda: [bool(e.get("over")) for e in self.disk("characters", "kim").get("effects", [])]                # noqa: E731
        self.press(page, "+10 minutes")
        self.says(page, "Warm Coat on Kim Ironhand: 50 minutes left")
        self.press(page, "+1 hour")
        self.came(on, [True])
        self.until(page, "() => !document.querySelector('#hour').innerText.includes('Warm Coat')")
        page.click("[data-keep='clock:back']")
        self.came(on, [False])
        self.says(page, "Warm Coat on Kim Ironhand: 50 minutes left")
        self.assertRegex(page.inner_text("#hour"), re.compile("11:10|10:10"))


if __name__ == "__main__":
    unittest.main()
