"""Links between entries, and where an entry is written of (3.5 plan, B2).

First by hand: what a player is sent where the DM wrote a link. Then in a
browser: picking a name, reading a text, the way back, and a large world."""
from __future__ import annotations

import json
import os
import random
import unittest

import tests.test_words as words
from tests._harness import table
from tests.test_link import hero
from tests.test_private import Seated
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

VEX = "[Baron Vex](people/npc-baron-vex)"
CAMP = {**CAMPAIGN, "mapId": "m1",
        "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1, "note": ""}],
        "factions": [{"id": "fac-veiled", "name": "The Veiled Hand", "standing": 0, "agenda": "", "public": False},
                     {"id": "f2", "name": "Harbour Guild", "standing": 0, "agenda": "", "public": True}]}


def page(rid, name, *texts, shown=True, who="party", **more):
    return {"id": rid, "campaignId": "c", "kind": "lore", "name": name, "shown": shown, "updatedAt": "2026-01-01T00:00:00+00:00",
            "parts": [{"id": f"p{i}", "text": t, "who": who} for i, t in enumerate(texts)], **more}


class WhatAPlayerReads(Seated):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", CAMP)
        self.keep("npcs", {"id": "npc-baron-vex", "name": "Baron Vex", "campaignId": "c", "shown": False})
        self.keep("npcs", {"id": "npc-ilse", "name": "Dockmaster Ilse", "campaignId": "c", "shown": True})
        self.keep("pages", page("pg-hid", "The Flood", shown=False))
        self.keep("pages", page("pg-weir", "The Weir"))
        self.keep("maps", {"id": "m1", "name": "The coast", "pins": []})
        self.keep("maps", {"id": "m2", "name": "The cellar", "shown": False, "pins": []})
        self.keep("characters", hero("ann", "Ann Ironhand"))

    def keep(self, kind, rec):
        self.sandbox.write_record(kind, rec["id"], rec)

    def text(self, said, token=None):
        """What Ann is sent of a page that says this. Never a link, whatever it was."""
        self.keep("pages", page("pg-t", "T", said))
        one = self.get("/api/pages/pg-t", token=token or self.ann)
        all_ = self.get("/api/pages", token=token or self.ann)
        self.assertEqual([p for p in all_.body if p["id"] == "pg-t"], [one.body])
        self.assertNotIn(b"](", one.raw)
        return one.body["parts"][0]["text"]

    def test_the_name_now_or_three_dots(self):
        for link, reads in (
                (VEX, "..."), ("[Old](people/npc-ilse)", "Dockmaster Ilse"),
                ("[The Flood](pages/pg-hid)", "..."), ("[Old](pages/pg-weir)", "The Weir"),
                ("[The cellar](maps/m2)", "..."), ("[Old](maps/m1)", "The coast"),
                ("[Hand](factions/fac-veiled)", "..."), ("[Old](factions/f2)", "Harbour Guild"),
                ("[Old](places/r1)", "Salt March"), ("[Old](heroes/ann)", "Ann Ironhand"),
                ("[Traitor](people/npc-gone)", "..."), ("[X](places/r9)", "..."), ("[X](factions/f9)", "..."),
                ("[X](people/../npcs/npc-ilse)", "..."), ("[X](people/npc-ilse/..)", "..."), ("[X](people/Zoë)", "..."),
                ("[](people/npc-baron-vex)", "...")):
            with self.subTest(link):
                self.assertEqual(self.text(f"He met {link} there."), f"He met {reads} there.")
        self.assertEqual(self.text(f"{VEX}{VEX} and [Old](people/npc-ilse)"), "...... and Dockmaster Ilse")

    def test_other_words_are_left_alone(self):
        for said in ("[a note] (aside)", "see [this](https://example.com/a)", "[ ] buy rope", "a](b", "x" * 40):
            self.keep("pages", page("pg-t", "T", said))
            self.assertEqual(self.get("/api/pages/pg-t", token=self.ann).body["parts"][0]["text"], said)

    def test_hidden_and_gone_look_the_same_and_showing_it_says_the_name(self):
        self.keep("pages", page("pg-t", "T", f"Met {VEX}"))
        read = lambda: self.get("/api/pages/pg-t", token=self.ann).body["parts"][0]["text"]
        hidden = self.get("/api/pages/pg-t", token=self.ann).raw
        (self.sandbox.data / "npcs/npc-baron-vex.json").unlink()
        self.assertEqual(self.get("/api/pages/pg-t", token=self.ann).raw, hidden)
        self.keep("npcs", {"id": "npc-baron-vex", "name": "Lord Vex", "shown": True})
        self.assertEqual(read(), "Met Lord Vex")
        (self.sandbox.data / "npcs/npc-baron-vex.json").write_text("{", encoding="utf-8")
        self.assertEqual(read(), "Met ...")

    def test_a_name_cannot_carry_another_link(self):
        self.keep("npcs", {"id": "npc-ilse", "name": f"Ilse {VEX}", "shown": True})
        self.keep("pages", page("pg-t", "T", "By [I](people/npc-ilse)."))
        self.assertNotIn(b"](", self.get("/api/pages/pg-t", token=self.ann).raw)
        self.assertNotIn(b"](", self.get("/api/npcs/npc-ilse", token=self.ann).raw)
        self.keep("pages", page("pg-loop", "[me](pages/pg-loop)", "x"))
        self.assertEqual(self.get("/api/pages/pg-loop", token=self.ann).status, 200)

    def test_every_text_of_the_dms_that_a_player_is_sent(self):
        secret = f"{VEX} and [Hand](factions/fac-veiled)"
        self.keep("npcs", {"id": "npc-ilse", "name": "Ilse", "shown": True, "want": secret, "where": secret, "notes": [secret]})
        self.keep("maps", {"id": "m1", "name": "The coast", "pins": [
            {"id": "p", "label": secret, "tell": secret, "note": secret, "revealed": True, "x": 0, "y": 0}]})
        self.keep("campaigns", {**CAMP, "motto": secret, "clocks": [{"id": "k", "label": secret, "public": True}],
                                "regions": [{**CAMP["regions"][0], "sky": [{"text": secret}]}]})
        self.sandbox.write_record("encounters", "current", {"id": "current", "round": 1, "combatants": [
            {"id": "a", "kind": "npc", "name": secret, "hp": 1, "hpMax": 2}]})
        rows = [{"id": f"e{i}", "ts": f"2026-01-01T00:00:0{i}Z", "type": t, "cat": "world", "campaignId": "c",
                                    "summary": secret, "payload": {"text": secret, "deep": [{"a": secret}]}}
                for i, t in enumerate(("journal", "day_advanced", "handout_shown"))]
        (self.sandbox.data / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in rows), encoding="utf-8")
        for path in ("npcs", "npcs/npc-ilse", "maps", "maps/m1", "maps?light=1", "campaigns", "campaigns/c",
                     "encounters", "encounters/current", "events", "events?cursor=", "events?limit=0", "pages?light=1"):
            for token in (self.ann, None):
                with self.subTest(path, seated=bool(token)):
                    raw = self.get(f"/api/{path}", token=token).raw
                    for leak in (b"Vex", b"npc-baron-vex", b"Hand]", b"fac-veiled", b"]("):
                        self.assertNotIn(leak, raw)
        for path in ("npcs/npc-ilse", "maps/m1", "campaigns/c", "events"):
            self.assertIn(VEX.encode(), self.get(f"/api/{path}", token=self.dm).raw, "the DM has it as written")
        self.assertIn("... and ...", self.get("/api/maps/m1", token=self.ann).body["pins"][0]["tell"])
        self.assertIn(VEX, (self.sandbox.data / "npcs/npc-ilse.json").read_text(encoding="utf-8"))

    def test_nobody_without_a_seat_learns_a_page_from_a_link(self):
        self.keep("maps", {"id": "m1", "name": "The coast", "pins": [
            {"id": "p", "label": "L", "tell": "[W](pages/pg-weir)", "revealed": True, "x": 0, "y": 0}]})
        self.assertEqual(self.get("/api/maps/m1", token=self.ann).body["pins"][0]["tell"], "The Weir")
        self.assertEqual(self.get("/api/maps/m1").body["pins"][0]["tell"], "...")


class Writing(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", CAMP)
        self.keep("npcs", {"id": "npc-baron-vex", "campaignId": "c", "name": "Baron Vex", "where": "The keep", "want": "The crown",
                           "notes": ["Fears the bell."], "shown": False})
        self.keep("npcs", {"id": "npc-ilse", "campaignId": "c", "name": "Dockmaster Ilse", "notes": [], "shown": True})
        self.keep("pages", page("pg-1", "The Flood", "The water came at night.", who="dm", shown=False))
        self.keep("pages", page("pg-2", "The Weir", "Built twice."))
        self.keep("maps", {"id": "m1", "name": "The coast", "order": 0, "pins": [
            {"id": "p1", "x": .5, "y": .5, "kind": "location", "label": "Chapel", "tell": "Bells", "note": "", "revealed": True}]})
        self.keep("maps", {"id": "m2", "name": "The cellar", "campaignId": "c", "order": 1, "shown": False, "pins": [
            {"id": "p2", "x": .9, "y": .1, "kind": "npc", "label": "Vault door", "tell": "", "note": "Trapped", "revealed": False,
             "linkKind": "npc", "linkId": "npc-baron-vex"}]})

    def desk(self, mode="dm-book", **kw):
        got = self.open(mode, role="dm", **kw)
        got.set_viewport_size({"width": 1280, "height": 900})
        return got

    def entry(self, screen, name, wait=True):
        screen.locator(".book-row strong", has_text=name).first.click()
        self.shows(screen, name, ".book-pane h3")
        if wait:
            self.until(screen, "() => { const b = document.querySelector('.book-written'); return b?.children.length && !/Still/.test(b.innerText); }")

    def text_field(self, screen, label="Text"):
        return screen.locator(f".book-field:has(label:text-is('{label}')) textarea").first

    def saved_text(self, rid="pg-1"):
        return self.disk("pages", rid)["parts"][0]["text"]

    def shot(self, screen, name):
        shots = os.environ.get("LINK_SHOTS")
        for scheme in ("light", "dark") if shots else ():
            screen.evaluate("(s) => { document.documentElement.dataset.theme = s; }", scheme)
            screen.wait_for_timeout(250)
            screen.screenshot(path=f"{shots}/{name}-{scheme}.png")

    def test_a_name_is_picked_and_read_by_its_new_name(self):
        screen = self.desk()
        self.entry(screen, "The Flood")
        box = self.text_field(screen)
        box.click()
        screen.keyboard.press("Control+End")
        screen.keyboard.type(" Sent by @vex")
        self.shows(screen, "Baron Vex", ".link-list:not([hidden])")
        self.assertEqual(screen.evaluate("() => document.getElementById(document.activeElement.getAttribute('aria-activedescendant')).innerText.replace(/\\s+/g, ' ')"),
                         "Baron Vex Person, hidden")
        self.shot(screen, "pick-desk")
        screen.keyboard.press("Enter")
        screen.keyboard.type(" and [[weir")
        self.shows(screen, "The Weir", ".link-list:not([hidden])")
        screen.keyboard.press("Tab")
        screen.keyboard.type(". Mail a@b or @nobody at all, @")
        screen.keyboard.press("Escape")
        wrote = f"The water came at night. Sent by {VEX} and [The Weir](pages/pg-2). Mail a@b or @nobody at all, @"
        self.assertEqual(box.input_value(), wrote)
        screen.keyboard.press("Tab")
        self.came(self.saved_text, wrote)
        self.shows(screen, "Sent by Baron Vex and The Weir. Mail", ".link-view:not([hidden])")
        self.shot(screen, "read-desk")
        # Renamed on another screen: the text keeps, and says the new name.
        self.put("/api/npcs/npc-baron-vex", {**self.disk("npcs", "npc-baron-vex"), "name": "Lord <b>Vex</b>"})
        self.shows(screen, "Sent by Lord <b>Vex</b> and", ".link-view:not([hidden])")
        # And here, whose own saves are never in the news.
        self.press(screen, "The Weir", ".link-view")
        self.shows(screen, "The Weir", ".book-pane h3")
        screen.locator(".book-field:has(label:text-is('Name')) input").fill("The Dam")
        screen.keyboard.press("Tab")
        self.came(lambda: self.disk("pages", "pg-2")["name"], "The Dam")
        self.entry(screen, "The Flood")
        self.shows(screen, "and The Dam. Mail", ".link-view:not([hidden])")
        self.assertEqual(self.saved_text(), wrote)
        # Gone: the name it had, as plain words.
        self.delete("/api/npcs/npc-baron-vex")
        self.shows(screen, "Sent by Baron Vex and", ".link-view:not([hidden])")
        self.assertEqual(screen.locator(".link-view .ref").all_inner_texts(), ["The Dam"])
        # Pressing the text is writing in it again.
        screen.locator(".link-view p").first.click(position={"x": 5, "y": 5})
        self.assertEqual(screen.evaluate("() => document.activeElement.value"), wrote)
        self.assertEqual(screen.crashed, [])

    def test_hostile_names(self):
        for i, name in enumerate(("Vex](people/x) [y", "[[a]] (b)", "<img src=x onerror=alert(1)>", "a\n\nb_c_ **d**", "$& $1 \\")):
            self.keep("npcs", {"id": f"npc-h{i}", "campaignId": "c", "name": name, "shown": True, "notes": []})
        screen = self.desk()
        got = screen.evaluate("""async (names) => {
          await import('/ui/links.js'); const { linkTo, md, linked, plainLinks, LINK, refs } = await import('/core/store.js');
          return names.map((n, i) => { const t = `A ${linkTo('people', `npc-h${i}`, n)} z`; refs.known = () => n;
            const div = document.createElement('div'); div.innerHTML = md(t); const two = document.createElement('div'); two.append(...linked(t));
            return [[...t.matchAll(LINK)].length, div.querySelector('.ref')?.textContent === n, two.textContent === `A ${n} z`, plainLinks(t) === `A ${n} z`,
              div.querySelectorAll('img, em, b').length, t]; }); }""",
                              [self.disk("npcs", f"npc-h{i}")["name"] for i in range(5)])
        for row in got:
            self.assertEqual(row[:5], [1, True, True, True, 0], row)
            self.assertEqual(len(table.LINK.findall(row[5])), 1, "and the server reads the same one")

    def test_the_browser_and_the_server_read_the_same_links(self):
        odd = [VEX, "[a](people/b)c)", "[a[b](people/c)", "[a]b](people/c)", "[a\nb](people/c)", "[a](people/)", "[a](People/b)", "[a] (people/b)",
               "[a](people/b c)", "[](maps/x)", "[é](heroes/ü)", "[a](people/b\u00a0c)", "[a](people/[b])", "[a](people/b\tc)", "x[a](pages/b)[c](maps/d)"]
        screen = self.desk()
        got = screen.evaluate("async (all) => { const { LINK } = await import('/core/store.js'); return all.map((t) => [...t.matchAll(LINK)].map((m) => m.slice(1, 4))); }", odd)
        self.assertEqual(got, [[list(m) for m in table.LINK.findall(t)] for t in odd])

    def test_the_dm_is_told_what_players_will_read(self):
        self.keep("pages", page("pg-2", "The Weir", "Built twice.", shown=False))
        screen = self.desk()
        self.entry(screen, "The Weir")
        self.text_field(screen).click()
        screen.keyboard.press("Control+End")
        screen.keyboard.type(" @baron")
        self.shows(screen, "Baron Vex", ".link-list:not([hidden])")
        screen.keyboard.press("Enter")
        says = 'Players will read "..." here: Baron Vex is hidden.'
        self.shows(screen, says, ".link-says:not([hidden])")
        self.shot(screen, "warn-desk")
        screen.keyboard.press("Tab")
        self.came(lambda: VEX in self.saved_text("pg-2"), True)
        # Shown now, on another screen, and there is nothing left to say.
        self.put("/api/npcs/npc-baron-vex", {**self.disk("npcs", "npc-baron-vex"), "shown": True})
        self.until(screen, "() => document.querySelector('.book-field .link-says').hidden !== false")
        self.delete("/api/npcs/npc-baron-vex")
        self.shows(screen, "Baron Vex is gone.", ".link-says:not([hidden])")
        # A text only the DM reads has no such line.
        screen.locator("select[aria-label='Who can read: Text']").select_option("dm")
        self.until(screen, "() => !document.querySelector('.link-says:not([hidden])')")

    def test_names_already_written_are_offered_and_not_changed_unasked(self):
        said = "Baron Vex came. Baron Vexing is another word. I saw Baron Vex, and baron vex."
        self.keep("pages", page("pg-1", "The Flood", said, who="dm", shown=False))
        screen = self.desk()
        self.entry(screen, "The Flood")
        self.shows(screen, "Baron Vex is written here 2 times without a link.", ".link-offers")
        self.assertEqual(self.saved_text(), said)
        self.shot(screen, "offer-desk")
        self.press(screen, "Link them", ".link-offers")
        self.came(self.saved_text, f"{VEX} came. Baron Vexing is another word. I saw {VEX}, and baron vex.")
        self.until(screen, "() => !document.querySelector('.link-offer')")

    def test_where_it_is_written_of(self):
        self.keep("pages", page("pg-1", "The Flood", f"Sent by {VEX}.", who="dm", shown=False))
        self.keep("pages", page("pg-2", "The Weir", "Baron Vex built it."))
        self.keep("campaigns", {**CAMP, "factions": [{**CAMP["factions"][0], "agenda": f"Crown {VEX}"}, CAMP["factions"][1]]})
        ev = lambda i, text, who=None: {"id": f"e{i}", "ts": f"2026-05-01T10:00:0{i}Z", "type": "journal", "cat": "journal", "v": 2, "characterId": "kim",
                                       "campaignId": "c", "summary": text, "payload": {"text": text}, **({"for": who} if who else {})}
        with (self.sandbox.data / "events.jsonl").open("w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(e) + "\n" for e in (ev(1, "We met Baron Vex"), ev(2, "MINEONLY Baron Vex is my father", "me"),
                                                         ev(3, "I owe Baron Vex", "dm"), ev(4, "Slept")))
        screen = self.desk()
        rows = lambda: screen.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.book-written > div')].map((d) => [d.querySelector('h5').innerText,
          [...d.querySelectorAll('.written-row')].map((r) => `${r.querySelector('strong').innerText}: ${r.querySelector('span').innerText}`)]))""")
        self.entry(screen, "Baron Vex")
        self.assertEqual(rows(), {
            "Linked from": ["The Flood: Sent by Baron Vex.", "The Veiled Hand: Crown Baron Vex", "Vault door: This pin opens it"],
            "Named without a link": ["The Weir: Baron Vex built it."],
            "In the Story": ["Kim Ironhand: I owe Baron Vex", "Kim Ironhand: We met Baron Vex"]})
        self.assertNotIn("MINEONLY", screen.inner_text("body"))
        self.shot(screen, "written-desk")
        for name, mode, says, where in (("The Weir", "dm-book", "The Weir", ".book-pane h3"), ("We met", "dm-story", "We met Baron Vex", ".feed-row.is-found"),
                                        ("Vault door", "dm-screen", "Vault door", ".map-editor")):
            self.entry(screen, "Baron Vex")
            screen.locator(".written-row", has_text=name).click()
            self.shows(screen, says, where)
            self.assertEqual(screen.evaluate("async () => (await import('/core/store.js')).getState().mode"), mode)
            screen.evaluate("() => { location.hash = '#dm-book'; }")
            screen.wait_for_selector(".book-row")
        self.assertEqual(screen.crashed, [])

    def test_a_line_made_private_leaves_the_list(self):
        self.host()
        kim = self.seat("Kim", "kim")
        text = "I owe Baron Vex"
        first = {"id": "e9", "ts": "2026-05-01T10:00:09Z", "type": "journal", "cat": "journal", "characterId": "kim", "campaignId": "c",
                 "summary": text, "payload": {"text": text}, "for": "dm"}
        self.assertEqual(self.post("/api/events", [first], token=kim).status, 200)
        screen = self.desk(token=self.dm)
        self.entry(screen, "Baron Vex")
        self.shows(screen, text, ".book-written")
        self.assertEqual(self.post("/api/events", [{"id": "x1", "ts": "2026-05-02T10:00:00Z", "type": "readers_changed", "cat": "journal", "characterId": "kim",
                                                    "campaignId": "c", "payload": {"id": "e9", "ts": first["ts"], "for": "me"}}], token=kim).status, 200)
        self.until(screen, "() => !/I owe/.test(document.querySelector('.book-written').innerText)")

    def test_a_phone_reads_names_and_never_a_link(self):
        self.keep("pages", page("pg-2", "The Weir", f"By {VEX} for [Old](people/npc-ilse)."))
        self.host()
        phone = self.open("table", token=self.seat("Kim", "kim"))
        phone.click("[data-door='notes']")
        phone.click(".dm-notes summary")
        self.shows(phone, "By ... for Dockmaster Ilse.", ".dm-notes")
        self.assertEqual(phone.locator(".ref").count(), 0)
        self.put("/api/npcs/npc-baron-vex", {**self.disk("npcs", "npc-baron-vex"), "shown": True}, token=self.dm)
        self.shows(phone, "By Baron Vex for Dockmaster Ilse.", ".dm-notes")
        self.assertEqual(phone.crashed, [])

    def test_the_players_side_with_no_table(self):
        self.keep("pages", page("pg-2", "The Weir", f"By {VEX} for [Old](people/npc-ilse)."))
        phone = self.open("chronicle", role="player")
        phone.set_viewport_size({"width": 1280, "height": 900})
        phone.keyboard.press("Control+k")
        phone.fill(".find input", "the weir")
        self.shows(phone, "By ... for Dockmaster Ilse.", ".find-read")
        self.assertNotIn("Vex", phone.inner_text(".find"))

    def test_find_opens_the_very_map_and_pin(self):
        self.keep("maps", {**self.disk("maps", "m2"), "shown": True, "pins": [{**self.disk("maps", "m2")["pins"][0], "revealed": True}]})
        self.host()
        def find(screen, said):
            screen.keyboard.press("Control+k")
            screen.wait_for_selector(".find input:focus")
            screen.fill(".find input", said)
            self.until(screen, "() => /found/.test(document.querySelector('.find-status')?.textContent) && !/Still/.test(document.querySelector('.find-status').textContent)")
        screen = self.desk("dm-stage", token=self.dm)
        find(screen, "vault")
        screen.keyboard.press("Enter")
        self.shows(screen, "Vault door", ".map-editor")
        self.assertEqual(screen.evaluate("() => [document.querySelector('.map-list [aria-pressed=true]').innerText.split('\\n')[0], document.activeElement.dataset.id]"),
                         ["The cellar", "p2"])
        # From the Deck itself, to a map and not a pin.
        find(screen, "the coast")
        screen.keyboard.press("Enter")
        self.until(screen, "() => /coast/.test(document.querySelector('.map-list [aria-pressed=true]')?.innerText)")
        phone = self.open("sheet", token=self.seat("Kim", "kim"))
        phone.set_viewport_size({"width": 1280, "height": 900})
        find(phone, "vault")
        phone.keyboard.press("Enter")
        self.shows(phone, "Vault door", ".map-editor")
        find(phone, "the weir")
        phone.keyboard.press("Enter")
        self.shows(phone, "Built twice.", ".dm-notes details[open]")
        self.assertEqual((screen.crashed, phone.crashed), ([], []))

    def test_a_stat_block_has_no_marks_in_it(self):
        screen = self.desk("dm-world")
        got = screen.evaluate("""async () => { const { statBlock } = await import('/modes/dm/world.js'); const { compendium } = await import('/core/db.js');
          const card = statBlock((await compendium('monsters')).find((m) => m.name === 'Goblin Boss')); return [card.innerText || card.textContent, card.querySelectorAll('.statblock-text em').length]; }""")
        self.assertIn("Scimitar. Melee Attack Roll:", got[0])
        self.assertNotIn("_", got[0])
        self.assertGreater(got[1], 1)

    def test_a_pin_on_a_phone_and_the_deck(self):
        screen = self.desk("dm-deck")
        screen.click(".map-pin[data-id=p1]")
        box = screen.locator("textarea[aria-label='What players read']")
        box.fill("Ring for @bar")
        box.press("End")
        screen.keyboard.type("on")
        self.shows(screen, "Baron Vex", ".link-list:not([hidden])")
        screen.locator(".link-row").first.click()
        self.shows(screen, 'Players will read "..." here: Baron Vex is hidden.', ".map-editor .link-says:not([hidden])")
        screen.keyboard.press("Tab")
        self.came(lambda: self.disk("maps", "m1")["pins"][0]["tell"], f"Ring for {VEX}")
        self.shot(screen, "pin-desk")
        phone = self.open("dm-book", role="dm")
        self.entry(phone, "Baron Vex")
        self.shows(phone, "Ring for Baron Vex", ".book-written")
        self.assertLessEqual(phone.evaluate("() => document.documentElement.scrollWidth"), 390)
        phone.locator(".book-written").scroll_into_view_if_needed()
        self.shot(phone, "written-phone")
        box = self.text_field(phone, "New note")
        box.click()
        phone.keyboard.type("Ask @")
        phone.keyboard.type("il")
        self.shows(phone, "Dockmaster Ilse", ".link-list:not([hidden])")
        self.shot(phone, "pick-phone")
        self.assertLessEqual(phone.evaluate("() => document.documentElement.scrollWidth"), 390)
        phone.locator(".link-row").first.click()
        self.press(phone, "Add note")
        self.came(lambda: self.disk("npcs", "npc-baron-vex")["notes"][-1], "Ask [Dockmaster Ilse](people/npc-ilse)")

    def test_a_large_world(self):
        rnd = random.Random(4)
        some = ["".join(rnd.choice(("ka", "ren", "vol", "tis", "mar", "gor")) for _ in range(rnd.randint(1, 4))) for _ in range(2000)]
        text = lambda n: " ".join(rnd.choice(some) for _ in range(n))
        for i in range(2000):
            self.keep("pages", page(f"pg-x{i}", text(2).title(), text(300) + (f" {VEX}" if i % 100 == 0 else " Baron Vex" if i % 101 == 0 else ""),
                                    who="dm", shown=False))
        for i in range(500):
            self.keep("npcs", {"id": f"npc-x{i}", "campaignId": "c", "name": text(2).title(), "shown": False, "notes": [text(50)]})
        with (self.sandbox.data / "events.jsonl").open("w", encoding="utf-8") as fh:
            fh.writelines(json.dumps({"id": f"e{i}", "ts": f"2026-05-01T{i // 3600:02}:{i // 60 % 60:02}:{i % 60:02}Z", "type": "roll", "cat": "combat", "v": 2,
                                      "characterId": "kim", "campaignId": "c", "summary": f"Hit {'Baron Vex' if i % 500 == 0 else text(2)}", "payload": {}}) + "\n"
                          for i in range(50000))
        screen = self.desk()
        self.entry(screen, "Baron Vex")
        took = screen.evaluate("""async () => {
          const L = await import('/ui/links.js');
          const once = (fn) => { const t = performance.now(); const out = fn(); return [performance.now() - t, out]; };
          const [back, got] = once(() => L.writtenOf('people', 'npc-baron-vex'));
          const [other] = once(() => L.writtenOf('people', 'npc-x3'));
          const area = [...document.querySelectorAll('.book-notes textarea')].at(-1); area.focus();
          const keys = [];
          for (const v of ['@', '@k', '@ka', '@karen', '@karne vol', '[[ren', '[[baron']) {
            area.value = v; area.setSelectionRange(v.length, v.length);
            const t = performance.now(); area.dispatchEvent(new Event('input', { bubbles: true }));
            await new Promise((r) => requestAnimationFrame(() => setTimeout(r))); keys.push(performance.now() - t); }
          return { back, other, pick: Math.max(...keys), n: [got.linked.length, got.named.length, got.story.length], last: document.querySelector('.link-row').innerText }; }""")
        if os.environ.get("LINK_SHOTS"):
            print(took)
        self.assertEqual(took["n"], [21, 19, 100])
        self.assertIn("Baron Vex", took["last"])
        # Twice the plan's own bars: a busy test machine is not a stopwatch.
        self.assertLess(took["back"], 600, took)
        self.assertLess(took["pick"], 200, took)


del Screens, Seated      # so that nothing of theirs runs twice

if __name__ == "__main__":
    unittest.main()
