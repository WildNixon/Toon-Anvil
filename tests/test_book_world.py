"""The world of a book (app/core/book-world.js): the factions, regions and quests
of an adventure, looked over, brought in, set moving, and taken back; and what a
player is told of them, which is nothing. Every name in here is invented."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import tests.test_v361_adventure as adventure
import tests.test_words as words
from tests._harness import LiveServer
from tests.test_v361_adventure import MILL, Mill, part, text
from tests.test_words import Screens
import extras
import split_pdf

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

MINE = {**MILL, "sections.json": [
    part("how", "How to Run This", 1, text("The Rules Council says so. The Rules Council is right."), front=True),
    part("background", "Background", 2, text("The Ash Cult has taken the well, and the Ash Cult and the Lantern Watch are at war. "
                                             "The Grey Company works with the Ash Cult. In the village of Saltmere nobody asks the Grey Company why. The village of Saltmere is by the sea.")),
    part("factions", "Factions of the Fen", 3),
    part("watch", "The Lantern Watch", 3, text("They patrol the walls and protect the village. The captain wants to keep the peace. Only a handful are left."), parent="factions"),
    part("cult", "The Ash Cult", 3, text("Every mill thug in the valley follows them. They plan to awaken the Bell with a forbidden ritual."), parent="factions"),
    part("fen", "Chapter 1: The Black Fen", 4, text("A swamp of black water.")),
    part("room", "1. The Council Chamber", 4, text("A table and three mill thugs."), parent="fen"),
    part("bell", "Side Quest: The Lost Bell", 5, text("The Lantern Watch asks the heroes to stop the Ash Cult. The captain offers a reward of 200 gp."), parent="fen"),
    part("hooks", "Adventure Hooks", 6, text("- A Dead Letter. The Grey Company asks for help in Saltmere.\n- Somebody stole the only boat on the whole long coast.")),
]}
NAMES = ("Ash Cult", "Lantern Watch", "Grey Company", "Black Fen", "Saltmere", "Lost Bell", "Dead Letter", "awaken")


class Reading(Screens):
    def ask(self, js, arg=None):
        page = self.open("dm-deck", role="dm")
        return page.evaluate("""async ([body, arg]) => new Function('B', 'arg', `return (${body})`)(await import('/core/book-world.js'), arg)""", [js, arg])

    def test_ordinary_headings_are_nothing(self):
        dull = ["Treasure", "Developments", "2. The Council Chamber", "Order of Events", "Random Encounters", "Appendix: Creatures", "Map 1: The Weir",
                "The Guild Hall", "Rewards", "The Watch Tower", "Introduction", "Running the Adventure", "", "Quests"]
        self.assertEqual(self.ask("arg.map((t) => B.looksLike(t, 'The door is locked.'))", dull), [None] * len(dull))
        self.assertEqual(self.ask("arg.map((t) => B.looksLike(t, ''))", ["The Iron Guild", "House Merrow", "Village of Ebb", "The Sour Marsh", "Quest: Go"]),
                         ["faction", "faction", "region", "region", "quest"])

    def test_a_damaged_or_empty_book_is_an_empty_world(self):
        got = self.ask("[[], [{}], [{ title: null, text: 7, depth: 0 }], [{ title: 'The (Iron [Guild', text: '((( the (iron [guild', depth: 3 }]].map((s) => B.worldOf(s).quests.length)")
        self.assertEqual(got, [0, 0, 0, 0])

    def test_a_long_book_is_read_at_once(self):
        got = self.ask("""(() => {
          const s = Array.from({ length: 1500 }, (_, i) => ({ key: `k${i}`, title: `Part ${i}`, depth: i % 4,
            text: `The Iron Guild of ${'Ab '.repeat(200)} hates the Ash Cult. The Ash Cult asks. `.repeat(3) }));
          const t = performance.now(); B.worldOf(s); return performance.now() - t; })()""")
        self.assertLess(got, 5000)


    @unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
    def test_out_of_a_real_pdf(self):
        from tests import pdfs    # noqa: PLC0415
        p = pdfs.Press(cols=2, size=10, title="The Dry Bell")
        p.head("The Dry Bell", 24, wide=True)
        p.para("An adventure for four characters of 3rd level.")
        for title, size, *paras in (
                ("Background", 16, "The Ash Cult has taken the well. The Ash Cult and the Lantern Watch are at war, and nobody in the village of Saltmere sleeps. "
                                   "The village of Saltmere stands on the coast."),
                ("Factions", 16, "Two of them matter here, and both of them will speak to strangers."),
                ("The Lantern Watch", 13, "They protect the village and patrol the walls at night. The captain wants to keep the peace, whatever it costs the others."),
                ("The Ash Cult", 13, "Skeletons and zombies dig for them. They plan to awaken the Bell with a forbidden ritual under the hill before the winter."),
                ("Adventure Hooks", 16, "- The Lost Bell. The Lantern Watch asks the heroes to stop the Ash Cult, and offers 200 gp for it.",
                 "- The Empty Boat. A boat came back to Saltmere with nobody in it, and the lamp was still burning."),
                ("Chapter 1: The Black Fen", 16, "A swamp of black water lies between the village and the hill, and there is one path through it.")):
            p.head(title, size)
            for one in paras:
                p.para(one)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "bell.pdf").write_bytes(p.done())
            split_pdf.split(Path(td) / "bell.pdf", Path(td) / "out")
            read = {"sections": json.loads((Path(td) / "out" / "sections.json").read_text(encoding="utf-8")), "monsters": [], "items": [], "about": {}}
        page = self.open("dm-deck", role="dm")
        got = page.evaluate("async (read) => (await (await import('/core/adventure.js')).reviewOf(read, { book: 'b', name: 'B' })).world", read)
        self.assertEqual({f["name"]: (f["aim"], f["folk"]) for f in got["factions"]}, {"The Lantern Watch": ("order", "humanoid"), "The Ash Cult": ("secret", "undead")})
        self.assertEqual({r["name"]: r["terrain"] for r in got["regions"]}, {"The Black Fen": "swamp", "Saltmere": "coast"})
        self.assertEqual([(q["name"], q["helps"], q["crosses"], q["region"]) for q in got["quests"]],
                         [("The Lost Bell", "The Lantern Watch", "The Ash Cult", None), ("The Empty Boat", None, None, "Saltmere")])


class FromTheBookToTheMovingWorld(Mill, LiveServer):
    told_all = adventure.NothingReachesAPhone.told_all

    def setUp(self):
        super().setUp()
        self.shelve(MINE)
        got = self.open_table("DM")
        self.dm = got["token"]
        self.kim = self.join(got["code"], "Kim")["token"]

    def camp(self):
        return self.disk("campaigns", "c")

    def quests(self):
        return {q["name"]: q for q in self.all("pages") if q["kind"] == "quest"}

    def test_looked_over_brought_in_set_moving_and_told_to_nobody(self):
        before = self.camp()
        page = self.review(token=self.dm)
        said = page.locator(".adv").inner_text()
        self.assertNotIn("Rules Council", "\n".join(page.locator(".adv [data-world]").all_inner_texts()))
        self.assertIn("rival of The Ash Cult", said)
        self.assertEqual(self.camp(), before)              # nothing is saved by looking
        self.assertEqual(page.get_by_label("Who fights for it: The Ash Cult").input_value(), "humanoid")
        page.get_by_label("Who fights for it: The Ash Cult").select_option("undead")
        page.locator("[data-world='Grey Company'] input[type=checkbox]").uncheck()
        self.bring(page)
        self.shows(page, "2 factions, 2 regions, 3 quests", ".adv")

        camp = self.camp()
        new = {f["name"]: f for f in camp["factions"] if f.get("adventure")}
        self.assertEqual(set(new), {"The Ash Cult", "The Lantern Watch"})
        watch, cult = new["The Lantern Watch"], new["The Ash Cult"]
        self.assertEqual((cult["power"], watch["power"]), ({"aim": "secret", "folk": "undead", "strength": 2}, {"aim": "order", "folk": "humanoid", "strength": 1}))
        self.assertEqual((cult["agenda"], cult["public"]), ("They plan to awaken the Bell with a forbidden ritual.", False))
        # Whichever of the two holds it, there is one tie, and it is a grudge.
        self.assertEqual([(t["words"], t["feeling"], t["shown"]) for f in (cult, watch) for t in f.get("ties", [])], [("rival of", -1, False)])
        regions = {r["name"]: r for r in camp["regions"] if r.get("adventure")}
        self.assertEqual({n: (r["terrain"], r["shown"]) for n, r in regions.items()}, {"The Black Fen": ("swamp", False), "Saltmere": ("coast", False)})
        bell = self.quests()["The Lost Bell"]
        self.assertEqual((bell["state"], bell["shown"], bell["helpsId"], bell["crossesId"], bell["regionId"]),
                         ("rumour", False, watch["id"], cult["id"], regions["The Black Fen"]["id"]))
        self.assertIn("200 gp", bell["reward"])
        self.assertIsNone(self.quests()["A Dead Letter"].get("helpsId"))         # its faction was left out

        for token in (self.kim, None):
            told = self.told_all(token)
            for name in NAMES:
                self.assertNotIn(name, told)

        # The world moves begins from what the book said, and hears of the quest.
        page.get_by_role("button", name="Back to the world").click()
        page.locator("[data-keep='open:moves']").click()
        self.press(page, "Let them move")
        self.shows(page, "The Ash Cult", ".moves-panel")
        self.assertEqual(page.get_by_label("Who fights for The Ash Cult").input_value(), "undead")
        page.locator(f"[data-keep='quest:open:{bell['id']}']").click()
        page.locator(f"[data-keep='quest:done:{bell['id']}']").click()
        self.shows(page, "which crossed them", ".moves-panel")
        page.locator("[data-keep='moves:work']").click()
        self.shows(page, "What came of", ".moves-panel")
        self.assertIn(cult["id"], [o["factionId"] for o in self.camp()["moves"]["open"] if o["kind"] == "deed"])

        # The party goes there, and now it has a name for the players: that one alone.
        self.put("/api/campaigns/c", {**self.camp(), "currentRegionId": regions["Saltmere"]["id"]}, token=self.dm)
        told = self.told_all(self.kim)
        self.assertIn("Saltmere", told)
        self.assertNotIn("Black Fen", told)
        self.assertNotIn("nobody asks", told)
        self.assertEqual(page.crashed, [])

    def test_no_way_round_the_hidden_name_of_a_region(self):
        page = self.review(token=self.dm)
        self.bring(page)
        camp = self.camp()
        fen = next(r for r in camp["regions"] if r["name"] == "The Black Fen")
        # The campaign has no other region and no place set: still nobody told them.
        self.put("/api/campaigns/c", {**camp, "currentRegionId": None, "board": [
            {"id": "b1", "metric": "prices", "title": "Prices", "who": [fen["id"]], "shown": True},
            {"id": "b2", "metric": "prices", "title": "The Black Fen", "who": "all", "shown": True}]}, token=self.dm)
        self.put("/api/pages/pg-x", {"id": "pg-x", "campaignId": "c", "kind": "lore", "name": "X", "shown": True,
                                     "parts": [{"id": "a", "text": f"To [the old name](places/{fen['id']})", "who": "party"}]}, token=self.dm)
        self.post("/api/events", {"id": "ev-price", "type": "price_changed", "campaignId": "c", "summary": "The Black Fen: prices x1.2",
                                  "payload": {"regionId": fen["id"], "name": "The Black Fen", "value": 1.2}}, token=self.dm)
        self.assertNotIn("Black Fen", self.told_all(self.kim))
        self.assertIn("Black Fen", self.told_all(self.dm))

    def test_twice_is_once_and_back_is_as_it_was(self):
        self.keep("campaigns", {**self.camp(), "factions": [{"id": "own", "name": "the ash cult", "standing": 3, "agenda": "MINE", "public": False}]})
        before = self.camp()
        page = self.review(token=self.dm)
        self.shows(page, "You have one of this name", ".adv")
        self.bring(page)
        camp = self.camp()
        self.assertEqual(camp["factions"][0], before["factions"][0])
        self.assertEqual(self.quests()["The Lost Bell"]["crossesId"], "own")
        again = self.review(token=self.dm)
        self.bring(again)
        self.shows(again, "All of it was in", ".adv")
        self.assertEqual({k: v for k, v in self.camp().items() if k != "updatedAt"}, {k: v for k, v in camp.items() if k != "updatedAt"})
        # What the DM worked on stays, and the rest goes.
        watch = next(f for f in camp["factions"] if f["name"] == "The Lantern Watch")
        watch["agenda"] = "My own."
        self.keep("campaigns", camp)
        page = self.brought(token=self.dm)
        page.get_by_role("button", name="Take it all back").click()
        self.told(page, "The Lantern Watch")
        self.came(lambda: [f["name"] for f in self.camp()["factions"]], ["the ash cult", "The Lantern Watch"])
        self.assertEqual(self.camp()["regions"], before["regions"])
        self.assertEqual(self.quests(), {})

    def test_a_setting_filed_section_by_section(self):
        page = self.desk(token=self.dm)
        page.get_by_label("Setting text").fill("# The Lantern Watch\n\nThey protect the walls and keep the law.\n\n# The Sour Marsh\n\nMud.\n\n"
                                               "# Quest: The Dry Well\n\nThe Lantern Watch asks for help.\n")
        page.get_by_role("button", name="Split the text").click()
        page.get_by_role("button", name="faction: The Lantern Watch (looks like one)").click()
        self.came(lambda: [f.get("power", {}).get("aim") for f in self.camp()["factions"]][-1:], ["order"])
        page.get_by_role("button", name="quest: Quest: The Dry Well (looks like one)").click()
        self.came(lambda: [q["helpsId"] == self.camp()["factions"][-1]["id"] for q in self.quests().values()], [True])
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
