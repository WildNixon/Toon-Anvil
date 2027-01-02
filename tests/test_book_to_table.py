"""From a book to an evening: docs/ACTION-PLAN-BOOK-TO-TABLE.md.

Every sentence and every name in here is made up for these tests.
"""
from __future__ import annotations

import json
import unittest

import tests.test_v361_adventure as adventure
from tests.test_items import NODE, ask

setUpModule, tearDownModule = adventure.setUpModule, adventure.tearDownModule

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
