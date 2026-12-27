"""An adventure from a book: looked over, brought in, played, and taken back.

The adventure is invented. The reading of the PDF is another test's; here the
server holds what the reader leaves behind (core/adventure.js says what).
"""
from __future__ import annotations

import json
import os
import unittest
from unittest import mock

import serve
import shelf
import tests.test_words as words
from tests._harness import LiveServer
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


def beast(name, kind, ac, hp, cr, more=""):
    return (f"{name}\n{kind}\nArmor Class {ac}\nHit Points {hp} (5d8 + 10)\nSpeed 30 ft.\nSTR DEX CON INT WIS CHA\n"
            f"14 (+2) 12 (+1) 14 (+2) 10 (+0) 11 (+0) 12 (+1)\nSenses passive Perception 10\nLanguages Common\nChallenge {cr} (100 XP)\n"
            f"Actions\nMace. Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 5 (1d6 + 2) bludgeoning damage.\n{more}")


def text(words_, kind="text", **more):
    return {"kind": kind, "text": words_, **more}


def part(rid, title, page, *parts, parent=None, front=False):
    return {"id": rid, "parent": parent, "depth": int(parent is not None), "title": title, "front": front, "page": page, "lastPage": page, "parts": list(parts), "text": ""}


BOX = "The wheel turns, and there is no water. Two mill thugs look up."
YARD, WHEEL = "part-1-the-mill/1-the-traitors-yard", "part-1-the-mill/2-the-wheel"
# As the reader leaves it (scratchpad: the fields agreed with the PDF side): three files and a row in the library.
MILL = {
    "sections.json": [
        part("how-to-run-this", "How to Run This", 1, text("LEAGUERULES say so."), front=True),
        part("background", "Background", 2, text("SECRETPAST. Ilse sold the mill.\n\n- First the bell\n- Then the flood")),
        part("part-1-the-mill", "Part 1. The Mill", 3),
        part(YARD, "1. The Traitor's Yard", 3, text(BOX, "read"),
             text("Three mill thugs and two wolves wait. <img src=x onerror=\"window.hacked=1\">"),
             text("| d6 | Find |\n| --- | --- |\n| 1 | A SECRETKEY |", "sidebar", title="In the straw"),
             {"kind": "monster", "id": "mill-thug", "name": "Mill Thug"}, parent="part-1-the-mill"),
        part(WHEEL, "2. The Wheel", 4, text("Ellison Marsh is here."), parent="part-1-the-mill"),
        part("rewards", "Rewards", 9, text("The Lamp of Ebb."), {"kind": "item", "id": "lamp", "name": "Lamp of Ebb"},
             {"kind": "map", "title": "The Mill", "page": 11}, {"kind": "map", "title": "The Weir", "page": 12})],
    "monster.json": [
        {"id": "mill-thug", "title": "Mill Thug", "page": 8, "text": beast("Mill Thug", "Medium humanoid (human), neutral evil", 11, 32, "1/2")},
        {"id": "ellison", "title": "Ellison Marsh, Bandit Captain", "page": 8, "text": "", "record": {
            "id": "ellison", "name": "Ellison Marsh, Bandit Captain", "size": "Medium", "type": "humanoid", "ac": 15, "hp": 65, "hitDice": "10d8 + 20", "speed": "30 ft.",
            "cr": 2, "crText": "2", "xp": 450, "abilities": {k: {"score": 14, "mod": 2, "save": 2} for k in ("str", "dex", "con", "int", "wis", "cha")},
            "traits": [], "actions": [{"name": "Hook", "text": "It hurts."}], "bonusActions": [], "reactions": [], "legendaryActions": []}},
        {"id": "reed", "title": "Reed Horror", "page": 9, "text": "Reed Horror\nLarge plant, unaligned\nHit Points 40 (6d10 + 7)\nSpeed 20 ft."}],
    "magic_item.json": [{"id": "lamp", "title": "Lamp of Ebb", "page": 9, "text": "", "record": {
        "id": "lamp", "name": "Lamp of Ebb", "category": "Wondrous item", "rarity": "Rare", "attunement": None, "text": "Water draws back from its light."}}],
}
TELLS = ("SECRET", "LEAGUE", "Traitor", "Drowned Mill", "Marsh", "Mill Thug", "mill thug", "Lamp of Ebb", "Reed Horror", "wheel turns")


class Mill(Screens):
    """The book is on the shelf, as the reader leaves it."""

    def setUp(self):
        super().setUp()
        for mod in (serve, shelf):
            home = mock.patch.object(mod, "EXTRACTED", self.sandbox.data.parent / "extracted")
            home.start()
            self.addCleanup(home.stop)
        self.shelve(MILL)

    def shelve(self, read, doc="drowned-mill"):
        home = serve.EXTRACTED / doc
        home.mkdir(parents=True, exist_ok=True)
        for name, rows in read.items():
            (home / name).write_text(json.dumps(rows), encoding="utf-8")
        about = {"title": "The Drowned Mill", "levels": [3, 5], "sections": 6, "front": 1, "url": f"/library/extracted/{doc}/sections.json"}
        self.library = {"documents": [{"name": doc, "adventure": about}]}
        book = {"name": "Drowned_Mill.pdf", "hash": "abc", "slug": doc, "document": doc, "category": "adventures",
                "pages": 12, "written": {"monster": 3, "unclassified": 6}, "extractedOk": True, "origin": "upload"}
        self.shelf = {"ok": True, "categories": {"settings": [], "adventures": [book], "options": [], "bestiaries": [], "unsorted": []}}

    def desk(self, mode="dm-deck", token=None, wide=True):
        page = self.page(role="dm", last="kim", token=token)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.route("**/api/shelf", lambda r: r.fulfill(json=self.shelf) if r.request.method == "GET"
                   else r.fulfill(json={**self.shelf["categories"]["adventures"][0], "ok": True, "subclasses": [], "kinds": [],
                                        "adventure": self.library["documents"][0]["adventure"]}))
        page.route("**/api/library*", lambda r: r.fulfill(json=self.library))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        page.evaluate("""() => { window.said = []; new MutationObserver(() => {
          const t = document.querySelector('#toast'); if (t && !t.hidden) window.said.push(t.innerText.trim());
        }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        if wide:
            page.set_viewport_size({"width": 1300, "height": 900})
        return page

    def review(self, **kw):
        page = self.desk(**kw)
        page.locator(".shelf").get_by_role("button", name="Open this adventure").click()
        page.locator(".adv-rows").first.wait_for()
        return page

    def bring(self, page):
        page.locator(".adv").get_by_role("button", name="Bring in").first.click()
        page.get_by_role("button", name="Take it all back").wait_for()

    def brought(self, **kw):
        page = self.review(**kw)
        self.bring(page)
        page.get_by_role("button", name="Open it in the World book").click()
        page.locator(".adv-contents").wait_for()
        return page

    def all(self, kind):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.sandbox.data / kind).glob("*.json"))]

    def pages(self):
        """What came with the adventure, in its order: (depth, name)."""
        rows = sorted((p for p in self.all("pages") if p.get("within") and not p.get("boxOf")), key=lambda p: p["order"])
        return [(p["depth"], p["name"]) for p in rows]

    def one(self, name):
        return next(p for p in self.all("pages") if p["name"] == name)

    def row(self, page, key):
        return page.locator(f".adv-row[data-row={json.dumps(key)}]")

    def turn(self, page, name):
        """To one page from the contents, or from wherever this is."""
        if not page.locator(".adv-contents").count():
            page.locator(".adv-way button").first.click()
        page.locator(".adv-contents").get_by_role("button", name=name, exact=True).click()
        self.until(page, "(n) => document.querySelector('.book-pane h3')?.textContent === n", name)


TREE = [(1, "Background"), (1, "Part 1. The Mill"), (2, "1. The Traitor's Yard"), (2, "2. The Wheel"), (1, "Rewards")]


class FromTheDropToTheFight(Mill):
    def test_dropped_on_setup_looked_over_and_fought(self):
        page = self.desk("dm-setup")
        with page.expect_file_chooser() as chosen:
            page.locator(".hb-drop").click()
        chosen.value.set_files({"name": "Drowned_Mill.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4"})
        page.locator(".hb-report").get_by_role("button", name="Open this adventure").click()
        page.locator(".adv-rows").first.wait_for()
        self.assertFalse(self.row(page, "how-to-run-this").locator("input").is_checked(), "front matter is left out")
        said = page.locator(".adv").inner_text()
        for part in ("Bring in 5 parts, 3 monsters, 1 item, 1 person", "pages 11 and 12", "CR 1/2, AC 11, 32 hit points", "could not be read: AC",
                     "1 part is about running the book", "Levels 3 to 5"):
            self.assertIn(part, said)
        self.bring(page)
        self.assertEqual(self.pages(), TREE)
        page.get_by_role("button", name="Open it in the World book").click()
        page.locator(".adv-contents").wait_for()
        self.turn(page, "1. The Traitor's Yard")
        # The boxes look like boxes, a table is a table, and the book's own code is only words.
        self.came(lambda: page.locator(".adv-box.is-read .link-view").inner_text().strip(), BOX)
        self.assertEqual(page.locator(".adv-box.is-side td").all_inner_texts(), ["1", "A SECRETKEY"])
        self.assertIn("<img", page.locator(".book-pane").inner_text())
        self.assertIsNone(page.evaluate("() => window.hacked ?? null"))
        # A name in the text opens the stat block.
        page.locator(".link-view .ref", has_text="mill thugs").first.click()
        page.locator(".action-sheet .statblock").wait_for()
        self.assertIn("AC 11 · HP 32", page.locator(".action-sheet").inner_text())
        page.get_by_role("button", name="Close", exact=True).click()
        # And the scene goes into the fight, as many as it says.
        fight = page.locator(".adv-fight")
        self.assertEqual(sorted(fight.locator("input").evaluate_all("(l) => l.map((n) => [n.getAttribute('aria-label'), n.value])")),
                         [["How many: Mill Thug", "3"], ["How many: Wolf", "2"]])
        fight.get_by_label("How many: Wolf").fill("0")
        fight.get_by_role("button", name="Put them in the fight").evaluate("(b) => { b.click(); b.click(); }")
        self.told(page, "In the fight: 3 Mill Thug")
        fight.get_by_role("button", name="Open the Stage").click()
        page.wait_for_selector("main [data-rendered='dm-stage']")
        self.until(page, "() => /Mill Thug 3/.test(document.querySelector('main').innerText)")
        self.assertNotIn("Mill Thug 4", page.locator("main").inner_text())
        self.assertEqual(page.crashed, [])
        self.assertEqual([p["text"] for p in self.one("Rewards")["parts"]], [
            "The Lamp of Ebb.", "**Lamp of Ebb**\n\nWondrous item, Rare\n\nWater draws back from its light.",
            "The map is on page 11 of the book.\n\nThe map is on page 12 of the book."])

    def test_a_scene_kept_as_a_prepared_fight(self):
        page = self.brought()
        self.turn(page, "1. The Traitor's Yard")
        page.get_by_role("button", name="Keep as a prepared fight").click()
        self.told(page, "Prepared: 1. The Traitor's Yard")
        kept, = self.disk("campaigns", "c")["encounterTemplates"]
        self.assertEqual(sorted(m["count"] for m in kept["monsters"]), [2, 3])
        # Taken back, the stat block that fight needs stays.
        page.locator(".adv-way button").first.click()
        page.get_by_role("button", name="Take it all back").click()
        self.told(page, "gone again")
        self.assertEqual([m["name"] for m in self.all("custom-monsters")], ["Mill Thug"])

    def test_the_places_of_a_book_of_rules_come_in_without_the_rest_of_it(self):
        """A book of classes with a chapter of places: the shelf offers the places, and the creatures that stand nowhere in them stay out."""
        about = {**self.library["documents"][0].pop("adventure"), "mostly": False}
        self.library["documents"][0]["places"] = about
        book, = self.shelf["categories"]["adventures"]
        self.shelf["categories"].update(adventures=[], options=[{**book, "category": "options", "adventure": False, "places": True}])
        page = self.desk()
        shelf_ = page.locator(".shelf")
        shelf_.get_by_role("button", name="Open its places").wait_for()
        self.assertEqual(shelf_.get_by_role("button", name="Open this adventure").count(), 0)
        shelf_.get_by_role("button", name="Open its places").click()
        page.locator(".adv-rows").first.wait_for()
        said = page.locator(".adv").inner_text()
        self.assertIn("places out of a book", said.lower())
        self.assertIn("Mill Thug", said)
        self.assertNotIn("Reed Horror", said)

    def test_into_a_new_campaign(self):
        page = self.review()
        page.get_by_label("Which campaign it goes into").select_option("new")
        page.get_by_label("Name of the new campaign").fill("Water Nights")
        self.bring(page)
        camp = next(c for c in self.all("campaigns") if c["name"] == "Water Nights")
        self.assertTrue(camp["active"])
        self.assertEqual({p["campaignId"] for p in self.all("pages")}, {camp["id"]})

    def test_kept_in_this_browser(self):
        page = self.desk()
        page.evaluate("() => localStorage.setItem('toonanvil.dataSource', 'local')")
        page.reload()
        page.get_by_role("button", name="Open this adventure").click()
        page.get_by_label("Name of the new campaign").wait_for()   # there is none yet to put it in
        self.bring(page)
        count = """async () => { const { db } = await import('/core/db.js');
          return [db.mode, ...await Promise.all(['pages', 'custom-monsters', 'custom-items', 'npcs'].map(async (k) => (await db.list(k)).length))]; }"""
        self.assertEqual(page.evaluate(count), ["local", 6, 3, 1, 1])
        page.get_by_role("button", name="Take it all back").click()
        page.locator(".adv").wait_for(state="detached")
        self.assertEqual(page.evaluate(count), ["local", 0, 0, 0, 0])
        self.assertEqual(self.all("pages"), [])

    def test_a_book_read_before_there_were_trees(self):
        for old in (serve.EXTRACTED / "drowned-mill").iterdir():
            old.unlink()
        self.shelve({"unclassified.json": [{"title": "The Bell", "text": "It rings.", "page": 2}],
                     "monster.json": [{"title": "Mill Thug", "text": MILL["monster.json"][0]["text"], "page": 3}]})
        page = self.review()
        self.shows(page, "before the app knew parts and boxes", ".adv")
        self.bring(page)
        self.assertEqual((self.pages(), [m["ac"] for m in self.all("custom-monsters")]), ([(1, "The Bell")], [11]))


class PutRight(Mill):
    def test_before_it_comes_in(self):
        page = self.review()
        look = lambda key: self.row(page, key).get_by_role("button", name="Look at").click()   # noqa: E731
        look("background")
        page.get_by_label("Name", exact=True).fill("What came before")
        page.get_by_role("button", name="Move down").click()
        # A title over two lines: the second half joins the first.
        look(YARD)
        page.get_by_role("button", name="Join with the one above").click()
        look("rewards")
        page.get_by_role("button", name="Put inside the one above").click()
        self.row(page, WHEEL).locator("input[type=checkbox]").uncheck()
        page.locator(".adv-row", has_text="Reed Horror").locator("input").first.uncheck()
        page.get_by_text("Also among your people: Ellison Marsh").click()
        self.bring(page)
        self.assertEqual(self.pages(), [(1, "Part 1. The Mill 1. The Traitor's Yard"), (1, "What came before"), (2, "Rewards")])
        self.assertEqual(sorted(m["name"] for m in self.all("custom-monsters")), ["Ellison Marsh, Bandit Captain", "Mill Thug"])
        self.assertEqual(self.all("npcs"), [])

    def test_afterwards_in_the_world_book(self):
        page = self.brought()
        self.turn(page, "2. The Wheel")
        page.get_by_text("Its place in the adventure").click()
        page.get_by_role("button", name="Move up").click()
        self.came(self.pages, [TREE[0], TREE[1], TREE[3], TREE[2], TREE[4]])
        # Both numbers are saved, and the page knows: what comes before is another now.
        page.get_by_role("button", name="Next: 1. The Traitor's Yard").wait_for()
        self.turn(page, "1. The Traitor's Yard")
        page.get_by_text("Its place in the adventure").click()
        page.get_by_role("button", name="Join with the one before").click()
        self.came(self.pages, [TREE[0], TREE[1], TREE[3], TREE[4]])
        texts = [p["text"] for p in self.one("2. The Wheel")["parts"]]
        self.assertEqual((len(texts), texts[1]), (5, "**1. The Traitor's Yard**"))
        self.assertEqual(page.crashed, [])
        # Brought in again, what was joined does not come a second time.
        again = self.review()
        self.bring(again)
        self.assertEqual(self.pages(), [TREE[0], TREE[1], TREE[3], TREE[4]])


class Again(Mill):
    def files(self):
        return {str(p): p.read_bytes() for k in ("pages", "npcs", "custom-monsters", "custom-items") for p in (self.sandbox.data / k).glob("*.json")}

    def test_twice_adds_nothing_and_writes_over_nothing(self):
        self.keep("pages", {"id": "pg-mine", "campaignId": "c", "kind": "lore", "name": "Background", "shown": False, "parts": [{"id": "a", "text": "MINE", "who": "dm"}]})
        page = self.brought()
        self.turn(page, "2. The Wheel")
        page.locator(".book-pane .link-view").first.click(position={"x": 200, "y": 30})
        page.keyboard.type(" And my own words.")
        page.keyboard.press("Tab")
        self.came(lambda: "And my own words." in self.one("2. The Wheel")["parts"][0]["text"], True)
        before = self.files()
        again = self.review()
        self.shows(again, "5 parts are in", ".adv")
        self.bring(again)
        self.shows(again, "All of it was in", ".adv")
        self.assertEqual(self.files(), before)
        # Taken back: all but what the DM wrote.
        again.get_by_role("button", name="Take it all back").click()
        self.told(again, "1 you changed stayed.")
        self.assertEqual(sorted(p["name"] for p in self.all("pages")), ["2. The Wheel", "Background"])
        self.assertEqual((self.all("npcs"), self.all("custom-monsters"), self.all("custom-items")), ([], [], []))

    def test_cut_off_half_way_it_goes_on(self):
        page = self.review()
        left = [4]

        def few(route):
            if route.request.method == "PUT":
                left[0] -= 1
                if left[0] < 0:
                    route.abort()
                    return
            route.fallback()
        page.route("**/api/pages/**", few)
        page.locator(".adv").get_by_role("button", name="Bring in").first.click()
        self.shows(page, "Press again and it goes on", ".adv")
        self.assertLess(len(self.pages()), 5)
        page.unroute("**/api/pages/**")
        self.bring(page)
        self.assertEqual(self.pages(), TREE)


class NothingReachesAPhone(Mill, LiveServer):
    def setUp(self):
        super().setUp()
        got = self.open_table("DM")
        self.dm = got["token"]
        self.kim = self.join(got["code"], "Kim")["token"]

    def told_all(self, token):
        """Everything a player can ask for, in one string."""
        paths = [f"/api/{k}" for k in sorted(serve.KINDS)] + ["/api/pages?light=1", "/api/events", "/api/changes?since=0", "/api/table", "/api/shelf", "/api/library",
                                                              "/library/extracted/drowned-mill/sections.json", "/library/extracted/drowned-mill/monster.json"]
        for kind in ("pages", "npcs", "custom-monsters", "custom-items"):
            paths += [f"/api/{kind}/{r['id']}" for r in self.all(kind)]
        return "\n".join(self.get(p, token=token).raw.decode("utf-8", "replace") for p in paths)

    def test_on_the_wire(self):
        page = self.brought(token=self.dm)
        for token in (self.kim, None):
            said = self.told_all(token)
            for secret in TELLS:
                self.assertNotIn(secret, said)
            for kind in ("custom-monsters", "custom-items"):
                rec = self.all(kind)[0]["id"]
                self.assertEqual(self.get(f"/api/{kind}/{rec}", token=token).status, 404)
                self.assertNotIn(rec, said)
        # One box is shown: those words, and not whose or where.
        self.turn(page, "1. The Traitor's Yard")
        page.get_by_role("button", name="Show to the players").click()
        self.told(page, "These words are on their phones now")
        said = self.told_all(self.kim)
        self.assertIn(BOX, said)
        for secret in TELLS[:6] + TELLS[7:9]:
            self.assertNotIn(secret, said)
        mine, = self.get("/api/pages", token=self.kim).body
        self.assertEqual((mine["name"], sorted(set(mine) - {"id", "campaignId", "kind", "name", "createdAt", "shown", "parts", "given"})), ("What you see", []))
        page.get_by_role("button", name="Hide it again").click()
        self.told(page, "Hidden from players")
        self.assertEqual(self.get("/api/pages", token=self.kim).body, [])

    def test_the_dms_own_monsters_are_still_everybodys(self):
        self.keep("custom-monsters", {"id": "ogre-king", "name": "Ogre King"})
        self.keep("custom-items", {"id": "bell", "name": "Bell", "dmOnly": True})
        self.assertEqual([m["name"] for m in self.get("/api/custom-monsters", token=self.kim).body], ["Ogre King"])
        self.assertEqual(self.get("/api/custom-items", token=self.kim).body, [])
        self.assertEqual(self.put("/api/custom-items/bell", {"id": "bell", "name": "Mine"}, token=self.kim).status, 403)

    def test_a_link_to_a_stat_block_is_words_on_a_phone(self):
        self.keep("pages", {"id": "pg-x", "campaignId": "c", "kind": "lore", "name": "X", "shown": True, "parts": [
            {"id": "a", "text": "Two [mill thugs](monsters/adv-1-mill-thug) and [](monsters/adv-2)", "who": "party"}]})
        got, = self.get("/api/pages", token=self.kim).body
        self.assertEqual(got["parts"][0]["text"], "Two mill thugs and ...")


class Pictures(Mill):
    @unittest.skipUnless(os.environ.get("ADV_SHOTS"), "only for the pictures")
    def test_pictures(self):
        out = os.environ["ADV_SHOTS"]
        yard = [part_ for part_ in MILL["sections.json"] if part_["id"] == YARD][0]
        calm = {**yard, "parts": [yard["parts"][0], text("Three mill thugs and two wolves wait behind the carts."),
                                  text("| d6 | Find |\n| --- | --- |\n| 1 | A rusted key |\n| 2 | A dry eel |", "sidebar", title="In the straw")]}
        self.shelve({"sections.json": [calm if s["id"] == YARD else s for s in MILL["sections.json"]]})
        for wide in (390, 1300):
            page = self.review()
            page.set_viewport_size({"width": wide, "height": 900})
            self.row(page, YARD).get_by_role("button", name="Look at").click()
            page.wait_for_timeout(300)
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), wide)
            small = page.evaluate("() => [...document.querySelectorAll('.adv button, .adv label.adv-tick')].filter((b) => b.offsetHeight < 44).map((b) => b.textContent)")
            if wide == 390:
                self.assertEqual(small, [])
            page.screenshot(path=f"{out}/review-{wide}.png", full_page=True)
            self.bring(page)
            page.get_by_role("button", name="Open it in the World book").click()
            page.locator(".adv-contents").wait_for()
            page.screenshot(path=f"{out}/book-{wide}.png", full_page=True)
            self.turn(page, "1. The Traitor's Yard")
            page.locator(".adv-fight input").first.wait_for()
            page.wait_for_timeout(300)
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), wide)
            page.screenshot(path=f"{out}/scene-{wide}.png", full_page=True)


if __name__ == "__main__":
    unittest.main()
