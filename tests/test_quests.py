"""Quests the DM owns (3.5 plan, B7): what a player is sent of one, asked for by
hand; and the board, the Stage, the players' own threads, the reward and the
words typed about something removed elsewhere, in a browser."""
from __future__ import annotations

import json
import time
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_map import a_map, data_url, pin, png
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

ALL = ["state", "giver", "where", "reward"]
QUEST = {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The lost keeper", "shown": True, "createdAt": "T0",
         "parts": [], "state": "open", "giverId": "npc-SECRETGIVER", "regionId": "SECRETREGION", "placeId": "pg-SECRETPLACE",
         "reward": "SECRETGOLD", "told": [], "why": "SECRETWHY", "questsLeft": ["SECRETLEFT"],
         "steps": [{"id": "st-a", "text": "Find the boat", "done": True, "shown": True, "why": "SECRETWHY"},
                   {"id": "st-b", "text": "SECRETSTEP", "done": False, "shown": False}],
         "threads": [{"key": "quest:SECRETKEY", "kind": "quest"},
                     {"key": "SECRETBOAT", "kind": "promise", "stepId": "st-b"},
                     {"key": "SECRETOFBO", "kind": "secret", "characterId": "bo"}]}
BARE = {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The lost keeper", "shown": True, "createdAt": "T0",
        "parts": [], "steps": [{"id": "st-a", "text": "Find the boat", "done": True}]}
GIVER = {"id": "npc-SECRETGIVER", "campaignId": "c", "name": "Ilse", "shown": True}
PLACE = {"id": "pg-SECRETPLACE", "campaignId": "c", "kind": "place", "name": "The light", "shown": True, "parts": []}


class WhoReads(Seated):
    def file(self, store="pages", record=None, **more):
        rec = {**(record or QUEST), **more}
        self.assertEqual(self.put(f"/api/{store}/{rec['id']}", rec, token=self.dm).status, 200)

    def seen_by(self, token):
        one, all_ = self.get("/api/pages/pg-q", token=token), self.get("/api/pages?kind=quest", token=token)
        self.assertEqual(all_.body, [one.body] if one.status == 200 else [])
        return one.body if one.status == 200 else None

    def test_nothing_is_told_until_the_dm_says_so(self):
        for told in ([], None, "state", {"state": 1}, [["state"]], ["State"], [1]):
            with self.subTest(told):
                self.file(told=told)
                for token in (self.ann, self.bo):
                    self.assertEqual(self.seen_by(token), BARE)
        self.file()
        for path in ("/api/pages", "/api/pages?light=1", "/api/changes?since=0"):
            self.assertNotIn(b"SECRET", self.get(path, token=self.ann).raw, path)
        self.assertEqual(self.get("/api/pages/pg-q", token=self.dm).body["reward"], "SECRETGOLD")

    def test_each_field_by_itself(self):
        self.file("npcs", GIVER)
        self.file(record=PLACE)
        for told, more in {"state": {"state": "open", "threads": [{"key": "quest:SECRETKEY", "kind": "quest"}]},
                           "giver": {"giverId": GIVER["id"]}, "reward": {"reward": "SECRETGOLD"},
                           "where": {"regionId": "SECRETREGION", "placeId": PLACE["id"]}}.items():
            with self.subTest(told):
                self.file(told=[told])
                self.assertEqual(self.seen_by(self.ann), {**BARE, **more})

    def test_a_giver_or_a_place_that_is_hidden_is_not_named(self):
        self.file(told=ALL)                                      # neither is there at all
        want = {**BARE, "state": "open", "reward": "SECRETGOLD", "regionId": "SECRETREGION",
                "threads": [{"key": "quest:SECRETKEY", "kind": "quest"}]}
        self.assertEqual(self.seen_by(self.ann), want)
        self.file("npcs", GIVER, shown=False)
        self.file(record=PLACE, shown=False)
        self.assertEqual(self.seen_by(self.ann), want)
        self.file(record=PLACE, kind="quest")                    # only a place is a place
        self.assertEqual(self.get("/api/pages/pg-q", token=self.ann).body, want)
        self.file(record=PLACE, shown=False)
        self.file(placeId="pg-q", told=ALL)                      # and a quest in itself does not hang
        self.assertEqual(self.seen_by(self.ann), want)

    def test_whose_threads(self):
        self.file(told=["state"])
        self.assertEqual([t["key"] for t in self.seen_by(self.bo)["threads"]], ["quest:SECRETKEY", "SECRETOFBO"])
        self.assertNotIn(b"SECRETOFBO", self.get("/api/pages", token=self.ann).raw)
        # Over: the thread that was a hidden step is over too, with no word of the step.
        self.file(told=["state"], state="done")
        self.assertEqual(self.seen_by(self.ann)["threads"], [
            {"key": "quest:SECRETKEY", "kind": "quest"}, {"key": "SECRETBOAT", "kind": "promise"}])

    def test_a_hidden_quest_is_not_there(self):
        self.file(shown=False, told=ALL)
        for token in (self.ann, None):
            self.assertIsNone(self.seen_by(token))
            for path in ("/api/pages?light=1", "/api/changes?since=0", "/api/pages?kind=quest&light=1"):
                self.assertNotIn(b"pg-q", self.get(path, token=token).raw, path)

    def test_the_fields_are_a_quests_alone(self):
        for kind in ("lore", "place", "handout"):
            self.file(kind=kind, told=ALL)
            got = self.get("/api/pages/pg-q", token=self.ann).body
            self.assertEqual(set(got) & {"state", "steps", "reward", "giverId", "placeId", "threads", "told"}, set(), kind)

    def test_damaged_fields_give_nothing_away(self):
        self.file(told=ALL, state="SECRET", reward={"SECRET": 1}, giverId=["SECRET"], regionId=7, placeId={}, threads="SECRET",
                  steps=["SECRET", None, {"text": "SECRET", "shown": 1}, {"text": ["SECRET"], "shown": True}, {"text": " ", "shown": True}])
        self.assertEqual(self.seen_by(self.ann), {**BARE, "steps": []})
        self.file(told=ALL, steps="SECRET", state=["open"], threads=[None, {"key": 7}, {"key": "SECRET", "kind": "odd"}])
        self.assertEqual({k: v for k, v in self.seen_by(self.ann).items() if k not in ("reward", "regionId")}, {**BARE, "steps": []})

    def test_the_line_in_the_story(self):
        line = {"id": "q1", "ts": "2026-12-24T10:00:00.000Z", "type": "quest_state", "cat": "world", "campaignId": "c",
                "summary": "SECRETSUMMARY", "payload": {"questId": "pg-q", "state": "done", "day": 3, "name": "SECRETNAME"}}
        self.assertEqual(self.post("/api/events", [line], token=self.ann).status, 403)
        self.assertEqual(self.post("/api/events", [line], token=self.dm).status, 200)

        def read(token):
            return self.get("/api/events?limit=0", token=token)
        for more in ({"shown": False, "told": ALL}, {"told": []}, {"told": ["reward"]}, {"told": ALL, "kind": "lore"}):
            self.file(**more)
            self.assertNotIn(b"q1", read(self.ann).raw, more)
        self.file(told=["state"])
        got = [e for e in (read(self.ann).body if isinstance(read(self.ann).body, list) else read(self.ann).body["events"])]
        self.assertEqual([(e["summary"], e["payload"]) for e in got if e["id"] == "q1"],
                         [("The lost keeper: done", {"questId": "pg-q", "state": "done"})])
        self.assertNotIn(b"SECRET", read(self.ann).raw)
        self.delete("/api/pages/pg-q", token=self.dm)
        self.assertNotIn(b"q1", read(self.ann).raw)
        self.assertIsNone(table._quest_line({"payload": {"questId": "../campaigns/c", "state": "done"}}, {"role": "player"}, {}))

    def test_what_the_dm_left_stays_with_the_dm(self):
        self.file("campaigns", {**CAMPAIGN, "questsLeft": ["SECRETKEY"]})
        for path in ("/api/campaigns", "/api/campaigns/c"):
            self.assertNotIn(b"questsLeft", self.get(path, token=self.ann).raw)
            self.assertIn(b"questsLeft", self.get(path, token=self.dm).raw)


def wrote(i, kind, payload, **more):
    return {"id": f"e{i}", "ts": f"2026-12-20T10:00:{i:02d}.000Z", "type": kind, "cat": "rp", "characterId": "kim",
            "campaignId": "c", "v": 2, "summary": payload.get("what") or f"{payload['quest']}: {payload['step']}", "payload": payload, **more}


KEEPER = wrote(1, "quest_step", {"quest": "Lost keeper", "step": "Found the boat", "threadKey": "quest:lost keeper"})
OIL = wrote(2, "promise_made", {"to": "Ilse", "what": "Bring lamp oil", "threadKey": "Ilse:Bring lamp oil"})
HIDDEN = wrote(3, "secret_learned", {"what": "The keeper drowned", "threadKey": "The keeper drowned"}, **{"for": "dm"})
ELSEWHERE = wrote(4, "promise_made", {"to": "Vex", "what": "Another table", "threadKey": "x"}, campaignId="other")


class Board(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**CAMPAIGN, "factions": [{"id": "f1", "name": "The Veil", "standing": 0, "agenda": "OLD"}],
                                "mapId": "map-c"})
        (self.sandbox.data / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in (KEEPER, OIL, HIDDEN, ELSEWHERE)), encoding="utf-8")
        got = self.open_table("DM")
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.dm, self.kim = got["token"], seat["token"]

    def desk(self, mode="dm-deck"):
        return self.open(mode, role="dm", token=self.dm)

    def quests(self):
        res = self.get("/api/pages?kind=quest", token=self.dm)
        return res.body

    def offers(self, page):
        if page.locator(".quest-offers[open]").count() == 0:
            page.locator(".quest-offers > summary").click()
        return page.locator(".quest-offer")

    def one(self, **more):
        rec = {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The light", "shown": True, "parts": [], "state": "open",
               "told": ["state"], "steps": [], "threads": [], **more}
        self.keep("pages", rec)
        return rec

    def test_an_older_quest_is_adopted_once_and_closing_it_closes_theirs(self):
        phone = self.open("rp", token=self.kim)
        self.shows(phone, "Lost keeper", "[data-threads]")
        page, other = self.desk(), self.desk()
        self.assertEqual(self.offers(page).count(), 3)
        self.offers(other)
        for screen in (page, other):                             # two screens, one quest
            screen.locator(".quest-offer", has_text="Lost keeper").get_by_text("Make it a quest").dispatch_event("click")
        self.came(lambda: [(q["name"], q["shown"], q["told"]) for q in self.quests()], [("Lost keeper", False, ["state"])])
        self.until(page, "() => document.querySelectorAll('.quest-offer').length === 2")
        page.get_by_role("button", name="Show to players: Lost keeper").click()
        self.until(phone, "() => /Lost keeper/.test(document.querySelector('[data-threads]').innerText)")
        page.get_by_role("button", name="Done: Lost keeper").click()
        self.until(phone, "() => /1 settled/.test(document.querySelector('[data-door=past]').innerText)")
        self.assertNotIn("Lost keeper", phone.locator("[data-threads]").inner_text())
        phone.click("[data-door='past']")                        # what is settled has a page of its own on a phone
        self.shows(phone, "Lost keeper", ".is-over")
        self.shows(phone, "Finished", ".is-over")
        self.came(lambda: [e["payload"]["state"] for e in self.story("quest_state")], ["done"])
        self.assertNotIn("Lost keeper", json.dumps(self.story("quest_state")))
        self.assertEqual((page.crashed, phone.crashed, other.crashed), ([], [], []))

    def test_a_ticked_step_closes_their_thread_and_nothing_is_counted_twice(self):
        self.one()
        phone, page = self.open("rp", token=self.kim), self.desk()
        self.offers(page).filter(has_text="Bring lamp oil").locator("select").select_option("pg-q")
        self.shows(page, "Bring lamp oil", ".quest-steps")
        story = self.desk("dm-story")
        # The quest, the quest that is still the player's, and the secret: not the promise again.
        open_ = lambda: sorted(story.locator(".panel", has_text="Open threads").last.locator(".desk-row").all_inner_texts())     # noqa: E731
        self.assertEqual([" ".join(t.split()) for t in open_()], [
            "quest Lost keeper: Found the boat", "quest The light: Bring lamp oil",
            "secret The keeper drowned (only they and you can read this)"])
        page.locator(".quest-step", has_text="Bring lamp oil").click()
        self.until(phone, "() => !/Bring lamp oil/.test(document.querySelector('[data-threads]').textContent)")
        phone.click("[data-door='past']")
        self.shows(phone, "A step of The light", ".is-over")
        self.assertTrue(self.quests()[0]["steps"][0]["done"])
        self.came(lambda: [t.split()[1:] for t in open_()][1], ["The", "light"])

    def test_a_secret_for_the_dm_is_not_named_and_leaving_one_lasts(self):
        page = self.desk()
        self.offers(page).filter(has_text="The keeper drowned").get_by_text("Make it a quest").click()
        self.came(lambda: [q["name"] for q in self.quests()], ["A secret of Kim Ironhand"])
        self.assertEqual([p["who"] for p in self.quests()[0]["parts"]], ["dm"])
        self.offers(page).filter(has_text="Bring lamp oil").get_by_text("Leave it").click()
        self.came(lambda: self.disk("campaigns", "c").get("questsLeft"), ["Ilse:Bring lamp oil"])
        page.reload()
        page.wait_for_selector(".quest-board")
        self.assertEqual(self.offers(page).count(), 1)

    def test_two_taps_on_the_stage(self):
        self.one(steps=[{"id": "st-a", "text": "Climb up", "done": False, "shown": False}])
        page = self.desk("dm-stage")
        page.locator(".quest-step").click()
        self.came(lambda: self.quests()[0]["steps"][0]["done"], True)
        page.get_by_role("button", name="Close it: The light").click()
        page.get_by_role("button", name="Failed: The light").click()
        self.came(lambda: self.quests()[0]["state"], "failed")
        self.assertEqual(page.crashed, [])

    def test_the_party_screen_says_what_is_shown_and_no_more(self):
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "shown": True})
        quest = self.one(told=["state", "giver"], giverId="n1", regionId="r1", reward="200 gp",
                         steps=[{"id": "st-a", "text": "Climb up", "done": True, "shown": True},
                                {"id": "st-b", "text": "Kill the ghost", "done": False, "shown": False}])
        page = self.open("table", token=self.kim)
        page.click("[data-door='notes']")
        page.locator(".party-quests summary").click()
        said = page.locator(".party-quests").text_content()
        for word in ("The light", "Open", "From: Ilse", "Climb up", "(done)"):
            self.assertIn(word, said)
        for word in ("ghost", "200", "Salt March", "Reward"):
            self.assertNotIn(word, said)
        self.assertEqual(page.locator(".dm-notes").count(), 1, "it is not a note as well")
        # A step shown now is there without a reload, and the quest stays open.
        quest["steps"][1]["shown"] = True
        self.put("/api/pages/pg-q", quest, token=self.dm)
        self.shows(page, "Kill the ghost", ".party-quests details[open]")
        self.put("/api/pages/pg-q", {**quest, "shown": False}, token=self.dm)
        self.until(page, "() => !document.querySelector('.party-quests')")

    def test_the_book_edits_every_field(self):
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "shown": True})
        self.one()
        page = self.desk("dm-book")
        page.locator(".book-row", has_text="The light").click()
        field = lambda name: page.locator(".book-pane").get_by_label(name, exact=True)     # noqa: E731
        field("Who gave it").select_option("n1")
        self.came(lambda: self.quests()[0].get("giverId"), "n1")
        field("Region").select_option("r1")
        self.came(lambda: self.quests()[0].get("regionId"), "r1")
        field("Reward").fill("50 gp")
        page.keyboard.press("Tab")
        self.came(lambda: self.quests()[0].get("reward"), "50 gp")
        page.get_by_role("button", name="The reward", exact=True).click()
        self.came(lambda: self.quests()[0]["told"], ["state", "reward"])
        page.get_by_role("button", name="Add a step").click()
        field("Step 1").fill("Climb up")
        page.keyboard.press("Tab")
        self.came(lambda: [(s["text"], s["shown"]) for s in self.quests()[0]["steps"]], [("Climb up", False)])
        page.get_by_role("button", name="Players can see step 1").click()
        self.came(lambda: self.quests()[0]["steps"][0]["shown"], True)
        field("How it stands").select_option("done")
        self.came(lambda: self.quests()[0]["state"], "done")
        self.came(lambda: len(self.story("quest_state")), 1)
        self.assertEqual(page.crashed, [])

    def test_a_choice_made_while_the_last_is_saved_waits_for_it(self):
        self.one()
        page = self.desk("dm-book")
        page.locator(".book-row", has_text="The light").click()
        slow = lambda route: (time.sleep(.4), route.continue_())                   # noqa: E731
        page.route("**/api/pages/**", lambda route: slow(route) if route.request.method != "GET" else route.continue_())
        page.evaluate("""() => {
          const set = (label, value) => { const box = document.querySelector(`.book-pane select[aria-label="${label}"]`);
            box.value = value; box.dispatchEvent(new Event('change')); };
          set('Region', 'r1'); set('How it stands', 'done');
          const add = [...document.querySelectorAll('.book-pane button')].find((b) => b.textContent === 'Add a step');
          add.click(); add.click(); }""")
        self.came(lambda: (self.quests()[0].get("regionId"), self.quests()[0]["state"]), ("r1", "done"))
        self.assertEqual(page.locator(".book-pane").get_by_label("How it stands", exact=True).input_value(), "done")
        self.came(lambda: len(self.quests()[0].get("steps") or []), 1)
        page.unroute_all(behavior="wait")
        page.wait_for_timeout(600)
        self.assertEqual(len(self.quests()[0]["steps"]), 1, "a double press adds one step")
        self.assertEqual(page.crashed, [])

    def test_two_wordings_of_a_step_and_of_a_name_are_both_kept(self):
        self.one(steps=[{"id": "s1", "text": "Climb up", "done": False, "shown": False}])
        self.keep("npcs", {"id": "n1", "campaignId": "c", "name": "Ilse", "where": "The inn", "shown": False})
        for row, label, typed, kind, rid, change, read, want in (
                ("The light", "Step 1", "Climb by day", "pages", "pg-q", lambda r: r["steps"][0].update(text="Swim"), lambda r: r["steps"][0]["text"], "Swim / Climb by day"),
                ("The light", "Name", "The lamp", "pages", "pg-q", lambda r: r.update(name="The beacon"), lambda r: r["name"], "The beacon / The lamp"),
                ("Ilse", "Name", "Ilsa", "npcs", "n1", lambda r: r.update(name="Old Ilse"), lambda r: r["name"], "Old Ilse / Ilsa"),
                ("Old Ilse", "Where", "The quay", "npcs", "n1", lambda r: r.update(where="The mill"), lambda r: r["where"], "The mill / The quay")):
            with self.subTest(label=label, row=row):
                page = self.desk("dm-book")
                page.locator(".book-row", has_text=row).first.click()
                field = page.locator(".book-pane").get_by_label(label, exact=True)
                field.fill(typed)
                rec = self.disk(kind, rid)
                change(rec)
                self.put(f"/api/{kind}/{rid}", rec, token=self.dm, headers={"X-Toon-Client": "tablet"})
                page.keyboard.press("Tab")
                self.came(lambda: read(self.disk(kind, rid)), want)
                self.told(page, "Both wordings are kept")
                self.until(page, f"() => [...document.querySelectorAll('.book-pane input')].some((i) => i.value === {json.dumps(want)})")
                self.assertEqual(page.crashed, [])
                page.close()

    def test_two_steps_ticked_quickly_are_both_done(self):
        self.one(steps=[{"id": "s1", "text": "Climb up", "done": False, "shown": False},
                        {"id": "s2", "text": "Light it", "done": False, "shown": False}])
        page = self.desk()
        page.route("**/api/pages/**", lambda route: (time.sleep(.4), route.continue_()))
        page.evaluate("""() => [...document.querySelectorAll('.quest-board .quest-step')].forEach((b) => { b.click(); b.click(); })""")
        self.came(lambda: [s["done"] for s in self.quests()[0]["steps"]], [True, True])
        page.unroute_all(behavior="wait")
        self.assertEqual(page.crashed, [])

    def test_the_reward_opens_the_treasure_screen_filled_in(self):
        self.one(state="done", reward="1,200 gp, 5 silver and a Bag of Holding, and the thanks of the town")
        page = self.desk()
        page.locator(".quest-board details", has_text="1 finished").locator("summary").first.click()
        page.get_by_text("Give the reward").click()
        page.wait_for_selector("main [data-rendered='dm-world'] button:visible")
        self.shows(page, "the thanks of the town", "main")
        self.shows(page, "Bag of Holding", "main")
        self.shows(page, "Give to Kim", "main")
        self.assertEqual(self.disk("characters", "kim")["currency"], {"gp": 50}, "opening it gives nothing")

    def test_words_about_something_removed_elsewhere_wait_on_the_deck(self):
        self.keep("maps", a_map(image=data_url(png(300, 200)), w=300, h=200, pins=[pin("Keep", note="OLDNOTE")]))
        page = self.desk()
        page.locator("summary", has_text="Agenda").first.click()
        page.get_by_label("The Veil agenda", exact=True).first.fill("They want the bell")
        camp = self.disk("campaigns", "c")
        camp["factions"] = []
        self.put("/api/campaigns/c", camp, token=self.dm, headers={"X-Toon-Client": "tablet"})
        self.shows(page, "They want the bell", ".strip.is-trouble")
        page.get_by_text("Keep it in the World book").click()
        self.came(lambda: [(p["name"], p["shown"], p["parts"][0]["text"]) for p in self.get("/api/pages?kind=lore", token=self.dm).body],
                  [("The Veil", False, "They want the bell")])
        self.until(page, "() => !document.querySelector('[data-lost]')")
        page.locator(".map-pin").first.click()
        page.get_by_label("Your note", exact=True).first.fill("The gate is open")
        rec = self.disk("maps", "map-c")
        rec["pins"] = []
        self.put("/api/maps/map-c", rec, token=self.dm, headers={"X-Toon-Client": "tablet"})
        self.shows(page, "The gate is open", ".strip.is-trouble")
        page.get_by_text("Throw it away").click()
        self.until(page, "() => !document.querySelector('[data-lost]')")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
