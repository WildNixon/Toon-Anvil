"""Pause and stop on every tab of the DM's Screen, the Party tab with a page for
each hero, and a word to their player from wherever the DM looks at them.

PICTURES=<folder> also leaves a picture of each.
"""
from __future__ import annotations

import os
from pathlib import Path

import tests.test_desk_fits as fits
from tests.test_desk_fits import HEROES, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)
from tests._harness import LiveServer

_Desk = fits.Fits.__bases__[0]          # the evening without its tests
TABS = {"main": "Main", "combat": "Combat", "out": "Out of combat", "talk": "Talk", "campaign": "Campaign", "party": "Party"}


class ThePause(LiveServer):
    def test_only_the_dm_pauses_and_a_new_start_ends_it(self):
        opened = self.open_table()
        dm, ann = opened["token"], self.join(opened["code"], "Ann")["token"]
        paused = lambda t: self.get("/api/table", token=t).body["paused"]          # noqa: E731
        self.assertEqual(self.post("/api/table/pause", {"paused": True}, token=dm).status, 409)      # nothing is played yet
        self.post("/api/table/start", {}, token=dm)
        self.assertIn(self.post("/api/table/pause", {"paused": True}, token=ann).status, (401, 403))
        self.assertFalse(paused(ann))
        self.assertEqual(self.post("/api/table/pause", {"paused": True}, token=dm).status, 200)
        self.assertEqual([paused(dm), paused(ann)], [True, True])
        self.post("/api/table/pause", {"paused": False}, token=dm)
        self.assertFalse(paused(ann))
        self.post("/api/table/pause", {}, token=dm)
        self.post("/api/table/start", {}, token=dm)
        self.assertFalse(paused(ann))


class TheHeldFight(LiveServer):
    FIGHT = {"id": "current", "fightId": "x", "name": "The Mill", "started": True, "round": 3, "turn": 0, "edit": 1, "by": "x",
             "combatants": [{"id": "f", "name": "Ogre", "side": "enemy", "kind": "monster", "hp": 9, "hpMax": 68, "ac": 11, "conditions": []}]}

    def test_it_waits_where_only_the_dm_reads_of_it(self):
        opened = self.open_table()
        self.assertEqual(self.put("/api/encounters/current", self.FIGHT, token=opened["token"]).status, 200)
        self.post("/api/table/close", {"hold": True}, token=opened["token"])
        opened = self.open_table()
        dm, ann = opened["token"], self.join(opened["code"], "Ann")["token"]
        self.assertEqual(self.get("/api/table", token=dm).body["heldFight"], {"id": "x", "name": "The Mill", "round": 3, "foes": 1})
        self.assertNotIn("heldFight", self.get("/api/table", token=ann).body)
        self.assertIn(self.post("/api/table/held", {"do": "bring"}, token=ann).status, (401, 403))
        # Another fight that is there is never written over.
        self.put("/api/encounters/current", {**self.FIGHT, "fightId": "y"}, token=dm)
        self.assertEqual(self.post("/api/table/held", {"do": "bring"}, token=dm).status, 409)
        self.assertEqual(self.post("/api/table/held", {"do": "forget"}, token=dm).status, 200)
        self.assertIsNone(self.get("/api/table", token=dm).body["heldFight"])
        self.assertEqual(self.post("/api/table/held", {"do": "bring"}, token=dm).status, 404)


class OnTheDesk(_Desk):
    def shoot(self, page, name):
        if os.environ.get("PICTURES"):
            page.wait_for_timeout(300)
            page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def hero(self, hid="kim"):
        return self.disk("characters", hid)

    def test_pause_is_on_every_tab_and_the_phone_says_so(self):
        dm = self.full("main", size=(1280, 680))
        phone = self.page(token=self.seat("Kim", "kim"), last="kim")
        phone.goto(self.base)
        phone.wait_for_selector("#ribbon:not([hidden])")
        for tab, label in TABS.items():
            dm.click(f"#modes [data-place='{tab}']")
            dm.wait_for_selector(f".scr-body[aria-label='{label}']")
            self.assertTrue(dm.is_visible("[data-keep='scr:pause']"), tab)
            self.assertTrue(dm.is_visible("[data-keep='scr:close']"), tab)
            self.assertRegex(dm.inner_text(".scr-kept"), r"^Saved ")
            self.shoot(dm, f"bar-{tab}")
        was = self.disk("encounters", "current")
        dm.click("[data-keep='scr:pause']")
        phone.wait_for_selector("#paused:has-text('The DM goes on in a moment')")
        dm.wait_for_selector("[data-keep='scr:pause'][aria-pressed='true']")
        self.assertFalse(dm.is_visible("#paused"))
        self.shoot(phone, "phone-paused")
        now = self.disk("encounters", "current")
        self.assertEqual([now[k] for k in ("started", "round", "turn")], [was[k] for k in ("started", "round", "turn")])
        dm.click("[data-keep='scr:pause']")
        phone.wait_for_selector("#paused", state="hidden")
        # Stopped for tonight, the fight waits as it is.
        dm.click("[data-keep='scr:close']")
        self.came(lambda: self.get("/api/table").body["open"], False)
        self.assertFalse((self.sandbox.data / "encounters" / "current.json").exists())
        dm.click("#modes [data-place='main']")
        dm.click("[data-keep='scr:start']")
        dm.wait_for_selector(".scr-held:has-text('The Bell Tower waits at round 2. 2 foes stand.')")
        self.shoot(dm, "held")
        dm.click("[data-keep='scr:held:bring']")
        dm.wait_for_selector(".combatant")
        now = self.disk("encounters", "current")
        self.assertEqual([now[k] for k in ("started", "round", "turn", "fightId")], [was[k] for k in ("started", "round", "turn", "fightId")])
        self.assertEqual([c["hp"] for c in now["combatants"]], [c["hp"] for c in was["combatants"]])
        self.assertEqual(dm.locator(".scr-held").count(), 0)
        self.assertEqual(dm.crashed + phone.crashed if hasattr(phone, "crashed") else dm.crashed, [])

    def test_a_page_for_each_hero(self):
        wizard = {**self.hero(), "id": "ada", "name": "Ada Thornbury", "classes": [{"class": "wizard", "subclass": None, "level": 3}],
                  "abilities": {"str": 8, "dex": 14, "con": 12, "int": 16, "wis": 12, "cha": 10}, "spells": {"known": ["fire-bolt"], "prepared": ["shield"]}}
        dm = self.full("main", fight=False)
        self.keep("characters", wizard)
        dm.reload()
        dm.click("#modes [data-place='party']")
        dm.click("[data-keep='hero:tab:kim']")
        dm.wait_for_selector(".hero-head h3:text-is('Kim Ironhand')")
        self.shoot(dm, "party-fighter")
        hp = self.hero()["hp"]["current"]
        dm.fill("[data-keep='hero:hp:kim']", "5")
        dm.click("[data-keep='hero:harm:kim']")
        self.came(lambda: self.hero()["hp"]["current"], hp - 5)
        dm.fill("[data-keep='hero:hp:kim']", "2")
        dm.click("[data-keep='hero:heal:kim']")
        self.came(lambda: self.hero()["hp"]["current"], hp - 3)
        dm.fill("[data-keep='hero:temp:kim']", "4")
        dm.click("[data-keep='hero:temp:put:kim']")
        self.came(lambda: self.hero()["hp"]["temp"], 4)
        dm.select_option("[data-keep='hero:mark:kim']", "Prone")
        dm.click("[data-keep='hero:mark:put:kim']")
        self.came(lambda: self.hero().get("conditions"), ["Prone"])
        dm.click("[data-keep='hero:off:kim:Prone']")
        self.came(lambda: self.hero().get("conditions"), [])
        dm.click("[data-keep='hero:tire:more:kim']")
        self.came(lambda: self.hero().get("exhaustion"), 1)
        dm.click("[data-keep='hero:less:kim:pool:Second Wind']")
        self.came(lambda: "Second Wind" in (self.hero().get("resourceState") or {}), True)
        # The next one, who casts.
        dm.click("[data-keep='hero:tab:ada']")
        dm.wait_for_selector(".hero-head h3:text-is('Ada Thornbury')")
        dm.wait_for_selector("[data-keep='hero:spell:ada:shield']")
        self.shoot(dm, "party-wizard")
        dm.click("[data-keep='hero:less:ada:slot:1']")
        self.came(lambda: (self.hero("ada").get("slotState") or {}).get("1"), 1)
        dm.click("[data-keep='hero:back:ada:slot:1']")
        self.came(lambda: self.hero("ada")["slotState"]["1"], 0)
        dm.fill("[data-keep='hero:newspell:ada']", "magic missile")
        dm.click("[data-keep='hero:addspell:ada']")
        self.came(lambda: self.hero("ada")["spells"]["prepared"], ["shield", "magic-missile"])
        dm.click("[data-keep='hero:unspell:ada:shield']")
        self.came(lambda: self.hero("ada")["spells"]["prepared"], ["magic-missile"])
        dm.click("[data-keep='hero:pack:ada']")
        dm.wait_for_selector(".packdesk")
        self.assertEqual(dm.crashed, [])

    def test_write_to_them_from_their_page_a_row_and_the_party(self):
        dm = self.full("combat")
        dm.wait_for_selector(".combatant")
        dm.click("#modes [data-place='party']")
        dm.click("[data-keep='hero:tab:kim']")
        dm.wait_for_selector("[data-keep='hero:write']:disabled")
        kim = self.seat("Kim", "kim")
        dm.wait_for_selector("[data-keep='hero:write']:enabled")
        words = lambda: [e["payload"]["text"] for e in self.get("/api/events?type=word", token=kim).body if e["payload"].get("text")]          # noqa: E731

        def say(text):
            dm.wait_for_selector(".action-sheet textarea")
            self.assertEqual(dm.input_value(".action-sheet select"), "kim")
            dm.fill(".action-sheet textarea", text)
            dm.click(".action-sheet .sheet-act")
            self.came(lambda: text in words(), True)
            dm.wait_for_selector(".action-sheet", state="detached")
        dm.click("[data-keep='hero:write']")
        say("You hear a bell.")
        dm.click("[data-keep='party:write:kim']")
        say("It was not a bell.")
        dm.click("#modes [data-place='combat']")
        dm.click("[data-who='p0']")
        self.shoot(dm, "row-menu-hero")
        dm.click(".row-menu [role=menuitem]:has-text('Write to them')")
        say("Run.")
        dm.click("[data-who='p1']")
        self.assertTrue(dm.is_disabled(".row-menu [role=menuitem]:has-text('Write to them')"))
        dm.click(".row-menu [role=menuitem]:has-text('Their page')")
        dm.wait_for_selector(f".hero-head h3:text-is('{HEROES[1][1]}')")
        self.assertEqual(dm.crashed, [])
