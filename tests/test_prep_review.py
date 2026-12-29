"""What the review of the prep sheet, the recap and the next session found, and
the presses that were lost on a player's screens because another was on its way."""
from __future__ import annotations

import datetime
import json
import os
import time
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import serve, table
from tests.test_prep import RECAP, Prep, WhoReads, line

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Rules(WhoReads):
    def play(self, i=1):
        self.log(line(i, "choice_made", {"what": "a"}), token=self.ann)
        return table.read()["sessionId"]

    def again(self, campaign=None):
        """The table is closed and another one opened."""
        table.close_table()
        got = table.open_table("DM", campaign)
        self.code, self.dm = got["code"], got["token"]
        self.ann = self.sit("Ann", "ann")

    def quiet(self, hours):
        then = time.time() - hours * 3600
        os.utime(serve.EVENT_LOG, (then, then))

    def opens(self, **more):
        self.file("pages", RECAP, **more)
        got = self.get("/api/pages/pg-r", token=self.ann)
        self.assertNotIn(b"shownIn", got.raw)
        return got.body["opens"]

    def test_a_table_opened_again_the_same_evening_is_the_same_session(self):
        first = self.play()
        self.again()
        self.assertFalse(self.opens(sessionId=first))
        self.assertEqual(self.play(2), first)
        self.again("another")
        self.assertNotEqual(self.play(3), first, "another campaign is another session")

    def test_the_next_evening_is_another_session(self):
        first = self.play()
        self.quiet(20)                    # the table was left open overnight, and is closed now
        self.assertTrue(self.opens(sessionId=first))
        self.again()
        self.assertTrue(self.opens(sessionId=first))
        self.assertNotEqual(self.play(2), first)

    def test_closing_up_the_morning_after_does_not_make_it_tonight(self):
        first = self.play()
        self.quiet(20)
        self.log({**line(2, "session_end", {}), "characterId": None})
        self.again()
        self.assertTrue(self.opens(sessionId=first))
        self.assertNotEqual(self.play(3), first)

    def test_a_recap_shown_during_a_session_waits_for_the_next(self):
        now = self.play()
        self.assertTrue(self.opens(sessionId="old"))
        self.assertFalse(self.opens(sessionId="old", shownIn=now))
        self.assertTrue(self.opens(sessionId="old", shownIn="older"))

    def test_the_session_is_told_to_the_dm_only(self):
        now = self.play()
        self.assertEqual(self.get("/api/table", token=self.dm).body["sessionId"], now)
        for token in (self.ann, None):
            self.assertNotIn(b"sessionId", self.get("/api/table", token=token).raw)

    def test_no_name_gives_a_seat_that_means_something_else(self):
        self.assertFalse(self.join(self.code, "DM")["ok"], "that is what the DM is called")
        for name in ("Everybody", "everybody!"):
            got = self.join(self.code, name)
            self.assertNotIn(got["profile"]["id"], ("p-everybody", "p-dm"))
            table.set_owner(got["profile"]["id"], f"hero-{got['profile']['id']}")
        self.assertEqual(table.seat_of("p-everybody")["characterIds"], [])

    def test_a_stream_says_nothing_of_a_sheet_that_is_saved(self):
        import http.client
        heard = {}
        for who, token in (("ann", self.ann), ("dm", self.dm)):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("GET", "/api/stream", headers={"X-Toon-Token": token})
            res = conn.getresponse()
            res.readline(), res.readline()              # hello
            heard[who] = (conn, res)
        self.file("preps", {"id": "prep-1", "campaignId": "c", "n": 1, "lines": []})
        time.sleep(0.3)
        self.file("shops", {"id": "s9", "name": "Wick's"})
        first = {}
        for who, (conn, res) in heard.items():
            first[who] = json.loads(res.readline()[6:])["changes"]
            conn.close()
        self.assertEqual([c["kind"] for c in first["dm"]], ["preps"])
        self.assertEqual([c["kind"] for c in first["ann"]], ["shops"], "the first she hears is the shop")


class Phones(Prep):
    def setUp(self):
        super().setUp()
        soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3)).isoformat()
        self.camp(nextSession={"id": "ns-1", "at": soon, "zone": "UTC", "hours": 4, "place": ""})

    def answers(self):
        return [(e["payload"]["answer"], e["payload"]["word"]) for e in self.story("session_answer")]

    def test_cannot_after_a_word_is_what_the_dm_reads(self):
        desk = self.desk()
        for hold in (0, 120, 700):
            phone = self.open("table", token=self.kim)
            phone.click("[data-door='next']")
            self.press(phone, "Coming")
            self.shows(desk, "Kim Ironhand coming", ".next-answers")
            phone.locator(".next-own [aria-pressed=true]").wait_for()
            phone.locator(".next-own input").click()
            phone.locator(".next-own input").select_text()
            phone.keyboard.type(f"I am ill {hold}")
            at = phone.locator(".next-own").get_by_role("button", name="Cannot").bounding_box()
            phone.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
            phone.mouse.down()
            phone.wait_for_timeout(hold)
            phone.mouse.up()
            self.came(lambda: self.answers()[-1], ("no", f"I am ill {hold}"))   # noqa: B023
            self.shows(desk, f"Kim Ironhand cannot: I am ill {hold}", ".next-answers")
            phone.wait_for_timeout(300)
            self.assertEqual(phone.locator(".next-own [aria-pressed=true]").inner_text(), "Cannot")
            self.assertEqual(self.answers()[-1][0], "no", "and nothing came after it")

    def test_every_press_is_sent_and_the_last_one_last(self):
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='next']")
        phone.evaluate("""() => { const real = window.fetch; window.fetch = async (u, o) => {
          if (o?.method === 'POST' && String(u).includes('/api/events')) await new Promise((r) => setTimeout(r, 300));
          return real(u, o); }; }""")
        for name in ("Coming", "Not sure", "Cannot", "Cannot"):
            self.press(phone, name)
        # The word goes with what was pressed last, and not with what the screen still says.
        phone.locator(".next-own input").fill("I am ill")
        phone.locator(".next-own input").blur()
        self.came(self.answers, [("yes", ""), ("maybe", ""), ("no", ""), ("no", "I am ill")])
        phone.locator(".next-own [aria-pressed=true]").wait_for()
        self.assertEqual(phone.locator(".next-own [aria-pressed=true]").inner_text(), "Cannot")

    def test_a_press_that_was_let_go_elsewhere_still_sends_the_word(self):
        phone = self.open("table", token=self.kim)
        phone.click("[data-door='next']")
        self.press(phone, "Coming")
        phone.locator(".next-own [aria-pressed=true]").wait_for()
        phone.locator(".next-own input").click()
        phone.keyboard.type("Late")
        at = phone.locator(".next-own").get_by_role("button", name="Cannot").bounding_box()
        phone.mouse.move(at["x"] + 5, at["y"] + 5)
        phone.mouse.down()
        phone.mouse.move(at["x"] + 5, at["y"] + 300)
        phone.mouse.up()
        self.came(self.answers, [("yes", ""), ("yes", "Late")])

    def test_a_phone_a_day_ahead_does_not_have_the_last_word(self):
        for i, (ts, answer) in enumerate((("9999-12-31T00:00:00.000Z", "yes"), ("2026-12-24T10:00:00.000Z", "no"))):
            ev = {**line(i, "session_answer", {"nextId": "ns-1", "answer": answer, "word": ""}, "kim"), "ts": ts}
            self.assertEqual(self.post("/api/events", [ev], token=self.kim).status, 200)
        self.shows(self.desk(), "Kim Ironhand cannot", ".next-answers")

    def test_two_things_bought_at_once_are_both_bought(self):
        shop = self.disk("shops", "s1")
        self.keep("shops", {**shop, "stock": [*shop["stock"], {"key": "k2", "name": "Lantern", "kind": "gear", "priceCp": 200, "qty": 3}]})
        phone = self.open("shop", token=self.kim)
        # Two buttons at once are on a wide screen; the phone has one thing in its sheet, and tests/test_phone_pack.py presses that twice.
        phone.set_viewport_size({"width": 1300, "height": 900})
        phone.click("main .shop-sign button")
        phone.locator("[aria-label^='Buy Rope']").wait_for()
        phone.evaluate("() => { for (const name of ['Rope', 'Lantern', 'Lantern']) document.querySelector(`[aria-label^=\"Buy ${name}\"]`).click(); }")
        self.came(lambda: sorted(i["name"] for i in self.disk("characters", "kim")["inventory"]), ["Javelin", "Lantern", "Rope"])

    def test_another_weapon_is_another_attack(self):
        phone = self.open("sheet", token=self.kim)
        got = phone.evaluate("""async () => {
          const { swing } = await import('/modes/sheet/extras.js');
          const d = (await import('/core/store.js')).getState().derived;
          const atk = d.attacks[0];
          const all = await Promise.all([swing(atk, d), swing({ ...atk, id: 'other', name: 'Other' }, d), swing(atk, d)]);
          return all.map(Boolean); }""")
        self.assertEqual(got, [True, True, False])


class Desk(Prep):
    def on_disk(self):
        rows = [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "preps").glob("*.json")]
        return [(s["n"], bool(s.get("over")), [x["text"] for x in s["lines"]]) for s in sorted(rows, key=lambda s: s["n"])]

    def start(self):
        self.post("/api/table/start", {"started": True}, token=self.dm)

    def test_a_dm_on_another_device_closes_the_table(self):
        self.sheet(("clues", "Vex paid"))
        self.start()
        page = self.desk("lobby")
        with mock.patch.object(serve.Handler, "_is_local", lambda h: False):
            self.press(page, "Close the table")
            self.told(page, "The table is closed. 1 clue carried over")
            self.assertEqual(self.on_disk(), [(1, True, ["Vex paid"])])

    def test_a_sheet_that_was_not_ended_is_said(self):
        self.sheet(("clues", "Vex paid"))
        self.start()
        page = self.desk("lobby")
        page.route("**/api/preps/**", lambda r: r.abort() if r.request.method == "PUT" else r.fallback())
        self.press(page, "Close the table")
        self.told(page, "Your prep sheet was not ended")
        self.shows(page, 'Press "That session is over" on Prep', "main")

    def test_ending_it_twice_ends_it_once(self):
        self.sheet(("clues", "Vex paid"))
        self.start()
        one, two = self.desk(), self.desk()
        # Both at once, before either has heard of the other.
        for page in (one, two):
            page.evaluate("() => { const b = document.querySelector('[data-keep=\"prep:end\"]'); window.old = b; }")
        for page in (one, two, two):
            page.evaluate("() => window.old.click()")
            self.told(page, "1 clue carried over")
        self.assertEqual(self.on_disk(), [(1, True, ["Vex paid"])])
        one.locator("[data-step='start'] .prep-add textarea").fill("Next opening")
        one.get_by_role("button", name="Add to A strong start").click()
        self.came(self.on_disk, [(1, True, ["Vex paid"]), (2, False, ["Vex paid", "Next opening"])])
        one.evaluate("() => { location.hash = '#lobby'; }")
        self.press(one, "Close the table")
        self.shows(one, "1 clue and 1 other line carried over", "main")
        self.assertEqual([s[:2] for s in self.on_disk()], [(1, True), (2, False)], "what was made for next time is still for next time")

    def test_one_odd_line_does_not_stop_the_recap(self):
        self.start()
        odd = [{"items": "a rope"}, {"items": [None, {"a": 1}, "a lamp"]}, {"items": {"a": 1}}, {"items": 7}]
        rows = [line(i, "item_gained", p, "kim") for i, p in enumerate(odd)]
        rows += [line(10 + i, kind, {k: {"x": ["y"]} for k in ("what", "to", "name", "text", "quest", "step", "level", "regionName", "amount", "outcome", "threadKey")}, "kim")
                 for i, kind in enumerate(("npc_met", "promise_made", "promise_kept", "choice_made", "quest_step", "quest_complete", "journal",
                                           "level_up", "encounter_end", "damage_dealt", "downed", "kill", "secret_learned", "location_visited"))]
        rows += [{**line(40, "choice_made", {}, "kim"), "payload": "odd", "summary": {"a": 1}}, line(41, "npc_met", {"name": "Ilse"}, "kim")]
        got = self.post("/api/events", rows, token=self.kim)
        self.assertEqual(got.status, 200, got.raw)
        page = self.desk()
        self.press(page, "Write a recap")
        text = page.get_by_label("The recap", exact=True)
        text.wait_for()
        self.assertIn("Kim Ironhand gained a rope. Kim Ironhand gained a lamp.", text.input_value())
        self.assertIn("Kim Ironhand met Ilse.", text.input_value())
        self.assertNotIn("[object", text.input_value() + page.get_by_label("Name of the recap").input_value())

    def old_night(self):
        ev = {**line(1, "npc_met", {"name": "Ilse"}, "kim"), "ts": "2026-12-10T10:00:00.000Z", "sessionId": "s-old"}
        (self.sandbox.data / "events.jsonl").write_text(json.dumps(ev) + "\n", encoding="utf-8")

    def test_the_dm_is_told_when_it_opens(self):
        self.old_night()
        self.start()
        self.post("/api/events", [{**line(2, "session_start", {}), "characterId": None, "ts": datetime.datetime.now(datetime.timezone.utc).isoformat()}], token=self.dm)
        page = self.desk()
        page.get_by_label("Which night").select_option("1")
        phone = self.open("sheet", token=self.kim)
        self.press(page, "Write a recap")
        self.press(page, "Show to players")
        self.told(page, "It opens on each phone at the next session")
        self.shows(page, "at the next session, once.", ".recap-write")
        self.shows(page, "what you change here they read at once", ".recap-write")
        self.heard_all(phone)
        phone.wait_for_timeout(400)
        self.assertEqual(phone.locator(".handout").count(), 0)

    def test_before_the_start_it_opens_now(self):
        self.old_night()
        then = time.time() - 14 * 86400
        os.utime(serve.EVENT_LOG, (then, then))
        page, phone = self.desk(), self.open("sheet", token=self.kim)
        self.press(page, "Write a recap")
        self.press(page, "Show to players")
        self.told(page, "It opens on each phone now")
        self.shows(phone, "Ilse", ".handout")

    def test_a_reveal_that_is_half_saved_says_which_half(self):
        self.sheet(("clues", "Vex paid"))
        page = self.desk("dm-stage")
        self.press(page, "Prep sheet")
        page.route("**/api/preps/**", lambda r: r.abort() if r.request.method == "PUT" else r.fallback())
        page.get_by_label("Reveal: Vex paid").click()
        page.locator(".prep-stage").get_by_role("button", name="Everybody").click()
        self.told(page, "Everybody can read this now. Only the tick on your sheet was not saved.")
        self.assertFalse([s for s in page.evaluate("() => window.said") if "Not saved" in s])
        self.assertIn(b"Vex paid", self.get("/api/pages", token=self.kim).raw)
        page.locator(".prep-stage").get_by_role("button", name="Undo").click()
        self.told(page, "Taken back from Everybody.")
        self.assertNotIn(b"Vex paid", self.get("/api/pages", token=self.kim).raw)

    def test_words_in_a_line_that_was_removed_are_kept(self):
        self.sheet(("clues", "Vex paid"), ("clues", "The bell"))
        one, two = self.desk(), self.desk()
        field = one.locator("[data-step='clues'] .prep-line textarea").first
        field.fill("Vex paid the ferryman twice")
        two.get_by_label("Remove: Vex paid").click()
        self.came(lambda: [x[1] for x in self.lines()], ["The bell"])
        field.blur()
        self.until(one, "() => document.querySelector(\"[data-step='clues'] .prep-add textarea\").value === 'Vex paid the ferryman twice'")
        self.told(one, "Your words are in the field under Secrets and clues.")
        # And the way back for whoever removed it.
        two.locator("[data-step='clues']").get_by_role("button", name="Undo").click()
        self.came(lambda: [x[1] for x in self.lines()], ["Vex paid", "The bell"])

    def test_words_in_a_line_that_went_while_they_were_typed(self):
        self.sheet(("clues", "Vex paid"), ("clues", "The bell"))
        one, two = self.desk(), self.desk()
        one.locator("[data-step='clues'] .prep-line textarea").first.fill("Vex paid the ferryman twice")
        two.get_by_label("Remove: Vex paid").click()
        # Nobody leaves the field: the news of it takes the line away.
        self.until(one, "() => document.querySelectorAll(\"[data-step='clues'] .prep-line\").length === 1", timeout=25)
        self.assertEqual(one.locator("[data-step='clues'] .prep-add textarea").input_value(), "Vex paid the ferryman twice")

    def test_odd_dates(self):
        page = self.desk()
        page.get_by_label("Day", exact=True).fill("2062-01-08")
        page.get_by_label("Hours", exact=True).fill("500")
        self.press(page, "Ask who comes")
        self.came(lambda: (self.disk("campaigns", "c").get("nextSession") or {}).get("hours"), 24)
        self.shows(page, "2062", ".next-when")
        got = page.evaluate("""async () => { const m = await import('/core/nextsession.js');
          return m.icsOf({ id: 'ns-1', at: '2027-01-08T18:00:00Z', hours: 500, place: 'a\\rb\\r\\nc\\nd' }, { name: 'x' }); }""")
        self.assertIn("LOCATION:a\\nb\\nc\\nd\r\n", got)
        self.assertIn("DTEND:20270109T180000Z", got)
        self.assertNotRegex(got, r"\r(?!\n)")


for _base in (WhoReads, Prep):             # their own tests run in their own file
    for _name in [n for n in dir(_base) if n.startswith("test_")]:
        for _here in (Rules, Phones, Desk):
            if issubclass(_here, _base):
                setattr(_here, _name, None)
del _base, _name, _here, WhoReads, Prep


if __name__ == "__main__":
    unittest.main()
