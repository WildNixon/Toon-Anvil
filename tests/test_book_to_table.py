"""From a book to an evening: docs/ACTION-PLAN-BOOK-TO-TABLE.md.

Every sentence and every name in here is made up for these tests.
"""
from __future__ import annotations

import json
import unittest

import tests.test_v361_adventure as adventure
from tests.test_items import NODE, ask

setUpModule, tearDownModule = adventure.setUpModule, adventure.tearDownModule

# A small adventure with everything in it that went wrong with a big one.
text, part, beast = adventure.text, adventure.part, adventure.beast
GLASS = {
    "sections.json": [
        part("intro", "Introduction", 1, text("An adventure for four characters of 3rd level. The Warden of the City of Bells, Osric Vane, asks the characters to find the lost seal. He pays 200 gp.")),
        part("one", "Chapter 1: The City of Bells", 3, text("The City of Bells lies on a cold lake.\n\nThree ember wardens guard the north gate. The gate warden Tilda Marsh hates them and wants them gone. She sells maps.")),
        part("glass", "The Glasshouse", 5, text("The map shows the house."), {"kind": "map", "title": "The Glasshouse", "page": 5}, text("**Random Encounters**"),
             text("| d6 | Who comes |\n|---|---|\n| 1-3 | 1d4 + 2 ember wardens |\n| 4-6 | one ogre |", "table")),
        part("g1", "1. Porch", 6, text("A 20-foot-square porch of iron and glass. A door in the east wall leads to area 2."), parent="glass"),
        part("g2", "2. Long Hall", 6, text("This hall is 20 feet wide and 60 feet long. 1d4 + 2 ember wardens attack anybody who comes in. A narrow stair to the north leads down to area 3, and a secret door in the south wall opens to area 4."), parent="glass"),
        part("g3", "3. Cellar", 7, text("Thick webs fill this room. An ogre sleeps here. A tunnel leads back to area 2."), parent="glass"),
        part("g4", "4. Vault", 7, text("Two wolves fight alongside the characters here, if nobody harmed them."), text("The seal lies on a stone table. A pit trap opens before it (DC 13 Dexterity saving throw)."), parent="glass"),
    ],
    "monster.json": [
        {"id": "hag", "title": "Mire Hag Sister", "page": 9, "text": beast("Mire Hag Sister", "Medium fey, neutral evil", 13, 40, "2"), "record": None},
    ],
    "magic_item.json": [],
}

HEAD = """
const { linker, foesOn, tableFoes, countSaid, diceSaid } = await import(app + 'core/adventure.js');
const srd = (await read('compendium/monsters.json')).filter((m) => !m.legacy);
const link = linker([{ id: 'own-mire', name: 'Mire Hag Sister' }], srd);
const page = (text, kind = 'text') => ({ id: 'p', parts: [{ id: 'a', kind, text: link(text) }] });
"""


@unittest.skipUnless(NODE, "node is needed")
class HowMany(unittest.TestCase):
    def test_the_number_of_the_dice_has_what_is_added_to_them(self):
        got = ask(HEAD + """
console.log(JSON.stringify([['1d4 + 2 '], ['1d4+2 '], ['2d4 '], ['1d6 \\u2212 1 '], ['three wary '], ['a dozen '], ['(2d6) ']].map(([w]) => [countSaid(w), diceSaid(w)])));""")
        self.assertEqual(got, [[5, "1d4+2"], [5, "1d4+2"], [5, "2d4"], [3, "1d6-1"], [3, None], [12, None], [7, "2d6"]])

    def test_the_dice_come_with_the_foes_of_a_scene(self):
        got = ask(HEAD + """
console.log(JSON.stringify(foesOn(page('Behind the door wait 1d4 + 2 ogres, and two wolves sleep.'))));""")
        self.assertEqual(got, [{"id": "ogre", "count": 5, "dice": "1d4+2"}, {"id": "wolf", "count": 2}])


@unittest.skipUnless(NODE, "node is needed")
class WhoIsHere(unittest.TestCase):
    def foes(self, *texts):
        return ask(HEAD + f"""
console.log(JSON.stringify({json.dumps(texts)}.map((t) => foesOn(page(t)).map((f) => [f.id, f.count, Boolean(f.named), Boolean(f.with)]))));""")

    def test_one_monster_of_the_rules_is_linked_after_a(self):
        got = self.foes("An ogre blocks the stair.", "The ogre snores.", "A single hungry troll waits.", "A troll guards the ford.",
                        "A guard nods at you. A cat purrs.", "A shadow falls over the yard.")
        self.assertEqual(got, [[["ogre", 1, False, False]], [], [], [["troll", 1, False, False]], [], []])

    def test_a_likeness_and_a_dead_one_are_nobody(self):
        got = self.foes("A statue of an ogre stands here.", "The idol is as tall as an ogre.", "An ogre lies dead in the ditch.", "An ogre lies in wait here.")
        self.assertEqual(got, [[], [], [], [["ogre", 1, False, False]]])

    def test_who_stands_with_the_party_is_no_foe(self):
        got = self.foes("Two ogres fight alongside the characters here.", "Three ogres are friendly to the party.",
                        "Two ogres attack unless they are friendly to the party.", "Two ogres and their allies hold the gate.",
                        "Two ogres fight alongside the party. Two ogres hold the gate.")
        self.assertEqual(got, [[["ogre", 1, True, True]], [["ogre", 1, True, True]], [["ogre", 2, False, False]], [["ogre", 2, False, False]],
                               [["ogre", 2, False, False]]])

    def test_what_a_table_brings_is_offered_row_by_row(self):
        got = ask(HEAD + """
const p = page('| d6 | Who comes |\\n|---|---|\\n| 1-2 | 1d4 + 2 ogres |\\n| 3-4 | two trolls and a Mire Hag Sister |\\n| 5-6 | nobody |', 'table');
console.log(JSON.stringify([foesOn(p), tableFoes(p)]));""")
        self.assertTrue(all(f["named"] for f in got[0]))
        self.assertEqual([(r["text"], [(f["id"], f["count"], f.get("dice")) for f in r["foes"]]) for r in got[1]],
                         [("1-2 \u00b7 1d4 + 2 ogres", [("ogre", 5, "1d4+2")]), ("3-4 \u00b7 two trolls and a Mire Hag Sister", [("troll", 2, None), ("own-mire", 1, None)])])


@unittest.skipUnless(NODE, "node is needed")
class TheParty(unittest.TestCase):
    def test_who_counts(self):
        got = ask("""
const { partyOf, partyNow } = await import(app + 'core/party.js');
const all = [{ id: 'a', campaignId: 'c1' }, { id: 'b', campaignId: 'c2' }, { id: 'c' }, { id: 'd', _error: 'x' }];
const ids = (x) => x.map((h) => h.id).join('');
const both = (camp, seats = []) => { const p = partyOf(all, camp, new Set(seats)); return [ids(p.party), ids(p.others)]; };
console.log(JSON.stringify([both({ id: 'c1' }), both({ id: 'c1', aside: ['c'] }), both({ id: 'c1' }, ['b']), both(null), ids(partyNow(all.slice(1, 2), { id: 'c1' }, new Set()))]));""")
        self.assertEqual(got, [["ac", "b"], ["a", "bc"], ["ab", "c"], ["abc", ""], "b"])



@unittest.skipUnless(NODE, "node is needed")
class WithoutABlock(unittest.TestCase):
    def test_who_is_found_and_who_is_not(self):
        got = ask(HEAD + """
const { lackingIn, standIns, oneOf } = await import(app + 'core/lacking.js');
const known = srd.map((m) => m.name);
const texts = ['Three ember wardens guard the gate.', 'Two grim ember wardens wait.', 'Two chairs and three barrels stand here.', 'Six wolves sleep.', 'A warden of the order is mentioned.',
  'Four **glimmerkin** hang from the roof.', 'Two hundred soldiers left years ago.', 'Two cave bears (use the polar bear statistics) attack.'].map((t, i) => ({ text: t, at: i }));
console.log(JSON.stringify({ got: lackingIn(texts, known).map((x) => [x.name, x.places, x.most]), near: standIns('Cave bear', srd, { line: texts[7].text })[0].name, one: ['wolves', 'watchmen', 'witches', 'harpies', 'goblins'].map(oneOf) }));""")
        self.assertEqual(sorted(got["got"]), [["Cave bear", 1, 2], ["Ember warden", 2, 3], ["Glimmerkin", 1, 4]])
        self.assertEqual((got["near"], got["one"]), ("Polar Bear", ["wolf", "watchman", "witch", "harpy", "goblin"]))

    def test_the_challenge_is_counted_from_the_numbers(self):
        got = ask(HEAD + """
const { blankFoe, foeFrom, measures } = await import(app + 'core/lacking.js');
const sizes = measures(srd); const ogre = srd.find((m) => m.id === 'ogre');
const make = (more) => foeFrom({ ...blankFoe('Ash Brute', ogre), ...more }, ogre, sizes, { id: 'c' });
const [same, big] = [make({}), make({ hp: 180, ac: 17, times: 3 })];
console.log(JSON.stringify({ same: [same.cr, same.name, same.madeFor, same.basedOn], big: big.cr, text: big.actions.map((a) => a.text) }));""")
        self.assertEqual(got["same"][1:], ["Ash Brute", "c", "ogre"])
        self.assertLessEqual(abs(got["same"][0] - 2), 1)
        self.assertGreater(got["big"], 5)
        self.assertEqual(got["text"][0], "The ash brute makes three attacks.")


class AtTheDesk(adventure.Mill):
    def hero(self, hid, **more):
        """One like Kim, of another name."""
        rec = {**json.loads((self.sandbox.data / "characters" / "kim.json").read_text(encoding="utf-8")), "id": hid, "name": hid.title(), **more}
        (self.sandbox.data / "characters" / f"{hid}.json").write_text(json.dumps(rec), encoding="utf-8")

    def tabs(self, page, label):
        return [t.split(" ")[0] for t in page.locator(f".hero-tabs[aria-label='{label}'] button").all_inner_texts()]

    def test_others_do_not_count_and_one_is_removed(self):
        self.hero("zed", campaignId="somewhere-else")
        page = self.desk()
        page.click("#modes [data-place='party']")
        page.locator(".hero-tabs").first.wait_for()
        self.assertNotIn("Zed", self.tabs(page, "Whose page"))
        self.assertEqual(self.tabs(page, "Others on this computer"), ["Zed"])
        page.click("[data-keep='hero:tab:zed']")
        page.click("[data-keep='hero:aside:zed']")
        self.until(page, "() => document.querySelector(\".hero-tabs[aria-label='Whose page']\")?.innerText.includes('Zed')")
        self.assertNotEqual(self.one_hero("zed")["campaignId"], "somewhere-else")
        page.click("[data-keep='hero:aside:zed']")
        self.until(page, "() => document.querySelector(\".hero-tabs[aria-label='Others on this computer']\")?.innerText.includes('Zed')")
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Cancel").click()
        self.assertTrue((self.sandbox.data / "characters" / "zed.json").exists())
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Remove without a file").click()
        self.until(page, "() => !document.querySelector(\"[data-keep='hero:tab:zed']\")")
        self.assertFalse((self.sandbox.data / "characters" / "zed.json").exists())
        self.assertEqual(page.crashed, [])

    def glass(self):
        self.shelve(GLASS)
        return self.brought()

    def test_a_creature_without_a_stat_block_gets_one(self):
        self.shelve(GLASS)
        page = self.review()
        row = page.locator("[data-lacking='ember warden']")
        self.assertIn("up to 5", row.inner_text())
        self.assertEqual(page.locator("[data-lacking]").count(), 1)
        row.get_by_role("button", name="Make a stat block: Ember warden").click()
        self.assertIn("challenge", page.inner_text(".foe-form"))
        page.fill("[data-foe='hp']", "52")
        page.fill("[data-foe='ac']", "15")
        page.click("[data-foe='keep']")
        page.locator("[data-stands='ember warden']").wait_for()
        made = next(m for m in self.all("custom-monsters") if m["name"] == "Ember warden")
        self.assertEqual([made["hp"], made["ac"], made["dmOnly"]], [52, 15, True])
        self.assertGreater(made["cr"], 0.25)
        self.bring(page)
        self.assertIn(f"[ember wardens](monsters/{made['id']})", self.one("2. Long Hall")["parts"][0]["text"])
        self.assertEqual(page.crashed, [])

    def test_it_is_said_once_for_what_came_in_already_and_can_be_undone(self):
        page = self.glass()
        was = {p["id"]: p for p in self.all("pages")}
        page.click("[data-keep^='adv-lacks:'] summary")
        row = page.locator("[data-lacking='ember warden']")
        row.get_by_role("button", name="Ember warden: use Guard", exact=True).click()
        page.locator("[data-stands='ember warden']").wait_for()
        hall = self.one("2. Long Hall")["parts"][0]["text"]
        self.assertIn("[ember wardens](monsters/guard)", hall)
        self.assertEqual(hall.replace("[ember wardens](monsters/guard)", "ember wardens"), was[self.one("2. Long Hall")["id"]]["parts"][0]["text"])
        page.click("[data-keep='lack:undo']")
        row.wait_for()
        for p in self.all("pages"):
            self.assertEqual([x["text"] for x in p["parts"]], [x["text"] for x in was[p["id"]]["parts"]], p["name"])
        self.assertEqual(page.crashed, [])

    def one_hero(self, hid):
        return json.loads((self.sandbox.data / "characters" / f"{hid}.json").read_text(encoding="utf-8"))

    def test_the_lobby_lets_go_of_one_that_nobody_plays(self):
        self.hero("zed")
        opened = self.open_table()
        ann = self.join(opened["code"], "Ann")["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": "kim"}, token=ann).status, 200)
        page = self.desk("lobby", token=opened["token"])
        page.click(".lobby-heroes summary")
        self.assertEqual(page.locator("[data-keep='hero:remove:kim']").count(), 0)
        self.assertIn("Ann plays", page.inner_text(".lobby-heroes"))
        page.click("[data-keep='hero:remove:zed']")
        page.get_by_role("button", name="Remove without a file").click()
        self.until(page, "() => !document.querySelector(\"[data-keep='hero:remove:zed']\")")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
