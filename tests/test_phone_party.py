"""The Party and the talk in a player's hand: one frame of 360 by 640, each door and its way back,
and that what is given, helped, answered and said is still written as before."""
from __future__ import annotations

import json
import time
import unittest
from datetime import datetime, timezone

import tests.test_words as words
from tests.test_phone_play import SMALL, Play, setUpModule, tearDownModule  # noqa: F401
from tests.test_scene_screens import FALLS, OLD_TOM, TALK
from tests.test_words import CAMPAIGN

NEXT = {"id": "ns-1", "at": "2099-01-09T18:00:00.000Z", "zone": "Europe/Berlin", "hours": 4, "place": "At Bo's"}
LONG = "Maximiliana von Hohenzollern-Sigmaringen"
GOLD = {"id": "party", "campaignId": None, "currency": {"gp": 12}, "inventory": [
    {"id": f"x{i}", "name": name, "qty": 1} for i, name in enumerate(["Rope", "A very long name for a very old and very heavy thing", *(f"Torch {n}" for n in range(12))])]}


class Party(Play):
    def twice(self, page, what, gap=60, low=.5):
        """Two taps in one place, as a thumb that bounces. `low` is how far down on it they land."""
        box = page.locator(what).first.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] * low
        page.mouse.click(x, y)
        page.wait_for_timeout(gap)
        page.mouse.click(x, y)

    def shown(self, **page):
        page = {"id": "pg-n", "campaignId": "c", "name": "", "shown": True, "parts": [{"id": "a", "text": "The mill burned", "who": "party"}], **page}
        res = self.request("PUT", f"/api/pages/{page['id']}", page, token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def heroes(self, many, since=2):
        """Kim and Bo have their seats; the rest join. The third has the longest name and a lot on her."""
        for i in range(since, many):
            more = {"conditions": ["Poisoned", "Prone"], "concentration": "Spirit Guardians"} if i == 2 else {}
            self.keep("characters", {**words.hero(f"c{i}", LONG if i == 2 else f"Hero {i}"), **more})
            self.seat(f"Player {i}", f"c{i}")

    def table(self, token=None):
        page = self.phone("table", token=token, size=(SMALL["width"], SMALL["height"]))
        page.wait_for_selector(".frame.is-party")
        return page

    def door(self, page, name):
        page.click(f".frame.is-party [data-door='{name}']")

    def hub(self, page):
        self.until(page, "() => document.querySelector('.frame.is-party') && !document.querySelector('.action-sheet')")
        self.assertIn("#table", page.url)


class TheHub(Party):
    def test_it_fits_with_two_heroes_and_with_six(self):
        page = self.table()
        for since, many, high in ((2, 2, 68), (2, 4, 68), (4, 6, 56)):
            self.heroes(many, since)
            page.reload()
            self.until(page, "(n) => document.querySelectorAll('.p-hero').length === n", many)
            self.fits(page, f"{many} heroes")
            tall = page.evaluate("() => [...document.querySelectorAll('.p-heroes > li')].map((r) => Math.round(r.getBoundingClientRect().height))")
            self.assertEqual({abs(t - high) <= 1 for t in tall}, {True}, tall)
            self.assertEqual(page.locator(".p-hero").first.get_attribute("data-hero"), "kim", "your own stands first")
            for one in page.locator(".f-door").all():
                self.assertGreaterEqual(one.bounding_box()["height"], 48)
        # The last hero can be moved clear of the quick button.
        page.evaluate("() => { document.querySelector('.f-scroll').scrollTop = 9999; }")
        self.assertLess(page.locator(".p-hero").last.bounding_box()["y"] + 56, page.locator("#quick").bounding_box()["y"] + 1)
        said = page.locator("[data-hero='c2']").inner_text()
        for want in (LONG, "Poisoned", "AC 11"):
            self.assertIn(want, said)
        self.assertEqual(page.crashed, [])

    def test_the_wide_screen_and_the_dm_have_theirs(self):
        page = self.table()
        page.set_viewport_size({"width": 1280, "height": 900})
        page.wait_for_selector(".party-cols .hero-card")
        self.assertEqual(page.locator(".frame").count(), 0)
        page.set_viewport_size(SMALL)
        page.wait_for_selector(".frame.is-party")
        desk = self.open("dm-stage", role="dm", token=self.dm)
        desk.set_viewport_size(SMALL)
        desk.wait_for_timeout(500)
        self.assertEqual(desk.locator(".frame").count(), 0)

    def test_every_door_leads_there_and_back_comes_home(self):
        self.keep("campaigns", {**CAMPAIGN, "nextSession": NEXT, "factions": [{"id": "f1", "name": "The Veil", "standing": -2, "public": True}],
                                "clocks": [{"id": "k1", "label": "The siege", "size": 4, "filled": 1, "public": True}]})
        self.keep("pages", {"id": "pg-l", "campaignId": "c", "kind": "lore", "name": "The drowned bell", "shown": True, "parts": [{"id": "a", "text": "It rings at low tide.", "who": "party"}]})
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "Bring back the bell", "state": "open", "shown": True, "parts": []})
        self.keep("pages", {"id": "pg-e", "campaignId": "c", "kind": "event", "name": "", "shown": True, "day": 11, "parts": [{"id": "b", "text": "The mill burned", "who": "party"}]})
        self.keep("chests", GOLD)
        page = self.table()
        self.shows(page, "Salt March", ".f-world")
        for name, holds in (("numbers", ["The party", "Bo Reed", "Saving throws"]), ("dice", ["No rolls yet"]),
                            ("chest", ["12 GP", "Rope", "Torch 11"]), ("world", ["The siege", "The Veil", "Next session", "The mill burned"]),
                            ("notes", ["Bring back the bell", "The drowned bell", "Write a word"])):
            for back in (lambda: page.click(".f-back"), page.go_back):
                self.door(page, name)
                for want in holds:
                    self.shows(page, want, f".frame.is-party-{name}")
                self.fits(page, name)
                back()
                self.hub(page)
        for name, title in (("help", "Help a friend"), ("next", "Next session")):
            self.door(page, name)
            self.shows(page, title, ".action-sheet")
            self.assertEqual(page.locator(".action-sheet").count(), 1)
            self.fits(page, name)
            page.go_back()
            self.hub(page)
        self.assertEqual(page.crashed, [])

    def test_the_line_is_the_way_to_the_fight(self):
        page = self.table()
        self.shows(page, "No fight running.", ".f-say")
        self.fight(turn=1)
        self.in_room(page)
        self.quiet(page)
        page.click("#modes [data-place='party']")
        self.shows(page, "Bo Reed is up", ".f-say")
        self.shows(page, "Up now", "[data-hero='bo']")
        self.fits(page, "in a fight")
        self.fight(turn=0)
        self.shows(page, "Your turn!", ".f-say")
        self.door(page, "fight")
        self.in_room(page)

    def test_nobody_yet_and_no_campaign(self):
        for one in ("kim", "bo"):
            (self.sandbox.data / "characters" / f"{one}.json").unlink()
        (self.sandbox.data / "campaigns" / "c.json").unlink()
        page = self.table(token=self.seat("Zoe"))
        self.shows(page, "No heroes yet", ".is-party")
        self.fits(page, "nobody")
        self.door(page, "help")
        self.shows(page, "Pick a hero of your own first.", ".action-sheet")
        page.go_back()
        self.hub(page)
        self.door(page, "chest")
        self.shows(page, "Whoever has a hero can put things in", ".frame")
        self.assertEqual(page.crashed, [])


    def test_a_double_tap_goes_one_step_and_not_two(self):
        self.heroes(6)
        page = self.table()
        self.until(page, "() => document.querySelectorAll('.p-hero').length === 6")
        for what, title in (("[data-door='help']", "Help a friend"), ("[data-hero='kim']", "Kim Ironhand"), ("[data-hero='bo']", "Bo Reed")):
            for gap in (60, 250):
                self.twice(page, what, gap)
                page.wait_for_timeout(200)
                self.assertEqual(page.locator(".action-sheet h3").all_inner_texts(), [title])
                page.wait_for_timeout(300)
                page.go_back()
                self.hub(page)
        self.twice(page, "[data-door='chest']")
        page.wait_for_selector(".frame.is-party-chest")
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(".action-sheet").count(), 0)
        # The way back is one step too, and a tap somewhere else is no bounce.
        self.twice(page, ".f-back")
        page.wait_for_timeout(200)
        self.hub(page)
        self.door(page, "help")
        page.click("[data-for='word']")
        page.get_by_label("What you say").wait_for()

    def test_a_quest_that_was_read_is_not_new_any_more(self):
        page = self.table()
        self.shown(kind="quest", name="Bring back the bell", state="open")
        self.shows(page, "1 new", "[data-door='notes']")
        self.door(page, "notes")
        self.shows(page, "New", "[data-quest='pg-n']")
        page.click("[data-quest='pg-n'] > summary")
        self.shows(page, "The mill burned", "[data-quest='pg-n']")
        page.wait_for_timeout(200)             # nobody reads it faster
        page.go_back()
        self.hub(page)
        self.assertNotIn("new", page.locator("[data-door='notes']").inner_text())
        self.shown(kind="quest", name="Bring back the bell", state="open", parts=[{"id": "a", "text": "The mill burned", "who": "party"}, {"id": "b", "text": "So did the barn", "who": "party"}])
        self.shows(page, "1 new", "[data-door='notes']")

    def test_read_it_opens_an_event_where_it_stands(self):
        for n in range(24):
            self.keep("pages", {"id": f"pg-{n}", "campaignId": "c", "kind": "event", "name": "", "shown": True, "day": 11, "parts": [{"id": "a", "text": f"Rain, {n}", "who": "party"}]})
        page = self.phone("pack", size=(360, 640))
        page.wait_for_timeout(500)
        self.shown(kind="event", day=2)
        page.click("button:text-is('Read it')")
        page.wait_for_selector(".frame.is-party-world")
        self.shows(page, "The mill burned", ".party-timeline")
        page.wait_for_timeout(300)
        box, look = page.locator("[data-event='pg-n']").bounding_box(), page.locator(".f-look").bounding_box()
        self.assertTrue(look["y"] - 1 <= box["y"] <= look["y"] + look["height"], (box, look))
        page.go_back()
        self.hub(page)
        self.shown(id="pg-m", kind="event", day=3)
        self.shows(page, "in the Timeline", "body")
        page.click("#modes [data-place='pack']")
        self.shown(id="pg-l", kind="lore", name="The drowned bell")
        page.click("button:text-is('Read it')")
        page.wait_for_selector(".frame.is-party-notes")
        self.assertEqual(page.crashed, [])


class ForAFriend(Party):
    def slowly(self, page):
        """The chest answers when the caller says so."""
        held = []
        page.route("**/api/chests/**", lambda route: held.append(route))

        def let_go():
            for route in list(held):
                route.continue_()
            page.unroute("**/api/chests/**")
        return held, let_go

    def roll(self, page, total):
        self.request("POST", "/api/events", {"type": "roll", "characterId": "bo", "summary": "x", "payload": {"label": "Stealth check", "total": total, "natural": 5}}, token=self.bo)
        page.wait_for_timeout(600)

    def test_a_die_that_rolls_while_the_chest_is_read_loses_nothing(self):
        self.keep("chests", GOLD)
        page = self.phone("pack", size=(360, 640))
        held, let_go = self.slowly(page)
        page.click("#modes [data-place='party']")
        page.wait_for_selector(".frame.is-party")
        self.roll(page, 17)
        self.assertTrue(held)
        let_go()
        self.shows(page, "14 things, 12 GP", "[data-door='chest']")
        self.shows(page, "a 17", "[data-door='dice']")
        # The same with its page open, and more in it than before.
        held, let_go = self.slowly(page)
        self.door(page, "chest")
        page.wait_for_timeout(300)
        self.keep("chests", {**GOLD, "currency": {"gp": 17}})
        self.roll(page, 9)
        let_go()
        self.shows(page, "17 GP", ".p-coin")

    def test_a_tap_on_a_hero_gives_to_that_hero(self):
        page = self.table()
        page.click("[data-hero='bo']")
        self.shows(page, "played by Bo", ".action-sheet")
        self.fits(page, "somebody else's")
        self.assertEqual(self.disk("characters", "kim")["currency"], {"gp": 50})
        page.click("[data-for='give']")
        self.shows(page, "Kim Ironhand gives", ".action-sheet")
        self.assertEqual(page.locator(".action-sheet").count(), 1)
        self.assertEqual(page.locator(".action-sheet select").first.evaluate("(n) => n.selectedOptions[0].textContent"), "Bo Reed")
        page.go_back()
        self.hub(page)
        self.assertEqual(self.story("trade"), [])

    def test_your_own_opens_the_sheet(self):
        page = self.table()
        page.click("[data-hero='kim']")
        self.press(page, "Open the sheet", ".action-sheet")
        self.until(page, "() => location.hash === '#sheet'")

    def test_a_word_and_a_potion_still_land(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "inventory": [{"id": "i1", "name": "Potion of Healing", "qty": 2}], "hp": {**hero["hp"], "current": 3}})
        page = self.table()
        self.door(page, "help")
        self.assertEqual(self.disk("characters", "kim")["inventory"][0]["qty"], 2)
        page.wait_for_timeout(500)             # longer than a thumb that bounces
        self.press(page, "Drink", ".action-sheet")
        self.came(lambda: self.disk("characters", "kim")["inventory"][0]["qty"], 1)
        self.until(page, "() => !document.querySelector('.action-sheet') || document.querySelector('.action-sheet .p-drink')?.innerText.includes('Potion of Healing')")
        page.keyboard.press("Escape")
        self.hub(page)
        page.click("[data-hero='bo']")
        page.click("[data-for='word']")
        self.assertEqual(page.get_by_label("To", exact=True).evaluate("(n) => n.selectedOptions[0].textContent"), "Bo Reed")
        page.get_by_label("What you say").fill("Watch the baker")
        page.click("button:text-is('Send it')")
        bo = self.table(token=self.bo)
        self.door(bo, "notes")
        self.shows(bo, "Watch the baker", ".words-list")

    def test_help_with_a_check_asks_who_and_is_spent_by_the_press(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "skills": ["arcana"]})
        page = self.table()
        page.click("[data-hero='bo']")
        page.click("[data-for='help']")
        self.shows(page, "Bo Reed", ".action-sheet")
        self.assertEqual(page.locator(".action-sheet").count(), 1)
        self.assertFalse((self.disk("characters", "bo").get("effects") or []))
        page.go_back()
        self.hub(page)

    def test_the_chest_is_opened_with_the_chest(self):
        self.keep("chests", GOLD)
        page = self.table()
        self.shows(page, "14 things, 12 GP", "[data-door='chest']")
        self.door(page, "chest")
        self.press(page, "Put in or take out", ".frame")
        self.assertIn("chest", page.locator(".action-sheet select").first.evaluate("(n) => n.selectedOptions[0].textContent").lower())
        page.go_back()
        self.assertEqual(page.locator(".frame.is-party-chest").count(), 1, "Back shuts the sheet, and the page stays")

    def test_an_answer_for_the_next_session_lands(self):
        self.keep("campaigns", {**CAMPAIGN, "nextSession": NEXT})
        page = self.table()
        self.shows(page, "Are you coming?", ".f-say")
        self.door(page, "next")
        page.wait_for_timeout(300)
        self.press(page, "Coming", ".action-sheet")
        self.came(lambda: [e["payload"]["answer"] for e in self.story("session_answer")], ["yes"])
        page.keyboard.press("Escape")
        self.shows(page, "Who comes, and your calendar", ".f-say")

    def test_the_last_roll_stands_on_its_door(self):
        page = self.table()
        self.shows(page, "No rolls yet", "[data-door='dice']")
        res = self.request("POST", "/api/events", {"type": "roll", "characterId": "bo", "summary": "Stealth check 17",
                                                    "payload": {"label": "Stealth check", "total": 17, "natural": 15}}, token=self.bo)
        self.assertEqual(res.status, 200, res.body)
        self.shows(page, "Last: Bo Reed, a 17", "[data-door='dice']")
        self.door(page, "dice")
        self.shows(page, "17", ".frame.is-party-dice")

    def bo_rolls(self, total):
        res = self.request("POST", "/api/events", {"type": "roll", "characterId": "bo", "summary": f"Stealth check {total}",
                                                    "payload": {"label": "Stealth check", "total": total, "natural": 9}}, token=self.bo)
        self.assertEqual(res.status, 200, res.body)

    def test_a_roll_in_the_second_the_table_was_opened_is_of_this_table(self):
        # Opened a moment after a full second, and rolled in that same second.
        opened = int(time.time()) + 4.2
        at = self.sandbox.data / "table.json"
        table = json.loads(at.read_text(encoding="utf-8"))
        table["createdAt"] = datetime.fromtimestamp(opened, timezone.utc).isoformat(timespec="milliseconds")
        at.write_text(json.dumps(table), encoding="utf-8")
        page = self.table()
        self.shows(page, "No rolls yet", "[data-door='dice']")
        time.sleep(max(0, opened + .1 - time.time()))
        self.bo_rolls(17)
        self.shows(page, "Last: Bo Reed, a 17", "[data-door='dice']")

    def test_a_roll_whose_reading_was_lost_is_read_again(self):
        page = self.table()
        self.shows(page, "No rolls yet", "[data-door='dice']")
        self.heard_all(page)
        lost = self.drop(page, r"/api/events\?type=roll", times=1)
        self.bo_rolls(12)
        self.shows(page, "Last: Bo Reed, a 12", "[data-door='dice']")
        self.assertEqual(len(lost), 1)


class TheTalk(Party):
    def setUp(self):
        super().setUp()
        self.keep("npcs", OLD_TOM)
        self.post("/api/table/campaign", {"campaignId": "c"}, token=self.dm)
        self.heroes(4)

    def opened(self, **more):
        now = {**TALK, "campaignId": self.get("/api/table", token=self.dm).body.get("campaignId"), **more, "state": "live"}
        res = self.request("PUT", f"/api/scenes/{TALK['id']}", now, token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        page = self.phone("now", size=(360, 640))
        page.wait_for_selector(".frame.is-talk")
        return page

    def test_the_person_the_patience_and_four_ways_fit(self):
        page = self.opened()
        for want in ("A talk: The toll at the bridge", "Old Tom", "Plenty of patience", "I gave my word", "You are talking to Old Tom"):
            self.shows(page, want, ".frame.is-talk")
        self.fits(page, "the talk")
        self.assertEqual(page.locator(".talk-card").count(), 1)
        self.assertEqual(page.locator(".f-act .talk-pick").count(), 4)
        self.assertEqual(page.locator(".frame .f-tabs, .frame .end-turn").count(), 0)
        for what in (".talk-cast .is-speaking", ".talk-band"):
            box, look = page.locator(what).bounding_box(), page.locator(".f-look").bounding_box()
            self.assertLessEqual(box["y"] + box["height"], look["y"] + look["height"], what)
        page.click("[data-keep='talk:more']")
        page.wait_for_selector(".action-sheet .talk-pick")
        self.fits(page, "more ways")
        # Every way is there once: three on the screen, the rest behind More.
        names = page.locator(".frame .talk-pick:not(.is-more) strong, .action-sheet .talk-pick strong").all_inner_texts()
        self.assertEqual(sorted(names), ["Appeal", "Bargain", "Deceive", "Present evidence", "Probe", "Threaten"])
        page.click(".action-sheet .talk-pick:has-text('Deceive')")
        page.wait_for_selector(".frame.is-talk-way")
        self.assertEqual(page.locator(".action-sheet").count(), 0)
        self.fits(page, "deceive")
        self.assertEqual(page.crashed, [])

    def test_the_best_way_for_this_hero_stands_first(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "abilities": {**(hero.get("abilities") or {}), "cha": 10, "int": 18}})
        page = self.opened()
        self.assertIn("Present evidence", page.locator(".f-act .talk-pick").first.inner_text())
        self.assertIn("Investigation +4", page.locator(".f-act .talk-pick").first.inner_text())

    def test_nothing_is_sent_before_the_button_and_one_throw_after_it(self):
        page = self.opened()
        page.click(".f-act .talk-pick:has-text('Appeal')")
        self.shows(page, "Nothing is sent until you press the button.", ".f-say")
        page.fill("[data-keep^='talk:say:']", "Think of the children")
        page.go_back()
        page.wait_for_selector(".frame.is-talk")
        self.assertEqual(self.story("social_move"), [])
        page.click(".f-act .talk-pick:has-text('Appeal')")
        self.assertEqual(page.input_value("[data-keep^='talk:say:']"), "Think of the children")
        page.evaluate(FALLS, 0.6)
        page.evaluate("() => { const b = document.querySelector('.talk-send'); b.click(); b.click(); }")
        self.shows(page, "Sent. The DM has it.", ".f-say")
        self.fits(page, "sent")
        self.came(lambda: [e["payload"]["say"] for e in self.story("social_move")], ["Think of the children"])
        page.click("[data-keep='talk:back']")
        self.shows(page, "Sent. The DM has it.", ".frame.is-talk .f-say")
        self.fits(page, "it waits")
        page.click("[data-keep='talk:see']")
        self.shows(page, "Send this instead", ".f-foot")

    def test_a_thumb_that_bounces_throws_no_dice(self):
        page = self.opened()
        for place in range(3):
            for gap in (60, 200, 350):
                page.wait_for_timeout(500)
                self.twice(page, f".f-act .talk-pick >> nth={place}", gap, .75)
                page.wait_for_selector(".frame.is-talk-way")
                page.wait_for_timeout(300)
                self.shows(page, "Roll and send", ".f-foot")
                self.twice(page, ".f-back")
                page.wait_for_selector(".frame.is-talk")
        self.assertEqual(self.story("social_move"), [])

    def test_a_hero_who_is_down_listens_and_keeps_the_death_saves(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "hp": {**hero["hp"], "current": 0}})
        now = {**TALK, "campaignId": self.get("/api/table", token=self.dm).body.get("campaignId"), "state": "live"}
        self.assertEqual(self.request("PUT", f"/api/scenes/{TALK['id']}", now, token=self.dm).status, 200)
        page = self.phone("now", size=(360, 640))
        page.wait_for_selector(".frame.is-play .talk-door")
        self.shows(page, "Death save", ".frame")
        self.fits(page, "down")
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(".card-up").count(), 0, "the line says it already")
        page.click("#modes [data-place='party']")
        self.shows(page, "Listen to it", ".is-party .f-say")
        self.door(page, "talk")
        self.shows(page, "You are listening to Old Tom. You are down", ".frame.is-talk")
        self.fits(page, "listening")
        self.assertEqual(page.locator(".talk-pick").count(), 0)
        page.go_back()
        page.wait_for_selector(".frame.is-play .talk-door")
        self.shows(page, "Death save", ".frame")
        # Whoever goes down in the middle of it gets the death saves, and not the talk.
        self.request("PUT", "/api/characters/kim", {**self.disk("characters", "kim"), "hp": {**hero["hp"], "current": 5}}, token=self.kim)
        page.wait_for_selector(".frame.is-talk .talk-pick")
        self.request("PUT", "/api/characters/kim", {**self.disk("characters", "kim"), "hp": {**hero["hp"], "current": 0}}, token=self.kim)
        page.wait_for_selector(".frame.is-play .talk-door")
        self.assertEqual(page.crashed, [])

    def test_a_fight_shuts_the_other_ways_and_says_nothing_untrue(self):
        page = self.opened()
        page.click("[data-keep='talk:more']")
        page.wait_for_selector(".action-sheet .talk-pick")
        self.fight()
        page.wait_for_selector(".frame.is-play .talk-door")
        self.until(page, "() => !document.querySelector('.action-sheet')")
        self.assertNotIn("The talk is over", page.locator("body").inner_text())
        self.assertEqual(page.crashed, [])

    def test_who_leaves_it_finds_the_way_back(self):
        page = self.opened()
        for back in (lambda: page.click("[data-keep='talk:leave']"), page.go_back):
            back()
            page.wait_for_selector(".frame.is-play .talk-door")
            self.assertIn("#now", page.url)
            self.fits(page, "left")
            page.click(".talk-door > summary")
            page.wait_for_selector(".frame.is-talk")
        # Another screen and back: it is still there, and the Party says it once.
        page.click("#modes [data-place='party']")
        self.shows(page, "A talk: The toll at the bridge", ".is-party .f-say")
        self.until(page, "() => !document.querySelector('.card-up')")
        self.door(page, "talk")
        page.wait_for_selector(".frame.is-talk")
        page.go_back()
        page.wait_for_selector(".frame.is-play .talk-door")

    def test_the_fight_comes_first_and_a_save_lies_over_the_talk(self):
        page = self.opened()
        self.fight()
        self.in_room(page)
        self.quiet(page)
        page.wait_for_selector(".frame.is-play .talk-door")
        page.click(".talk-door > summary")
        self.shows(page, "Your turn!", ".frame.is-talk .f-back")
        self.fight(call={"id": "call-1", "ability": "dex", "dc": 13, "targets": ["p0"], "answers": {}, "label": "Dexterity save"})
        page.wait_for_selector(".frame.is-talk .save-ask")
        self.fits(page, "a save")
        page.click(".frame.is-talk .f-back")
        page.wait_for_selector(".frame.is-play .end-turn")
        self.assertEqual(page.crashed, [])

    def test_a_talk_that_ends_gives_the_screen_back(self):
        page = self.opened()
        page.click(".f-act .talk-pick:has-text('Appeal')")
        res = self.request("PUT", f"/api/scenes/{TALK['id']}", {**self.disk("scenes", TALK["id"]), "state": "done"}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        page.wait_for_selector(".frame.is-play .act-bar")
        self.assertEqual(page.locator(".talk-card").count(), 0)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
