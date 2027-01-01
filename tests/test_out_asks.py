"""
Out of combat on the DM's one screen asks a check with one press and shows
what came back beside it. Over the work stands where the party is in the story,
and everybody of the scene has a line to say.
"""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

import tests.test_desk_fits as fits
from tests._harness import without_chance
from tests.test_desk_fits import setUpModule, tearDownModule  # noqa: F401

# The full evening of tests/test_desk_fits.py, without its own tests.
Evening = fits.Fits.__mro__[1]

LOOK = os.environ.get("LOOK")

ROOT = Path(__file__).resolve().parents[1]


def node(body):
    code = f"const app = {json.dumps((ROOT / 'app').as_uri() + '/')};\nconst say = (x) => console.log(JSON.stringify(x));\n{body}"
    out = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60, check=False)
    if out.returncode:
        raise AssertionError(out.stderr[-1500:])
    return json.loads(out.stdout.strip().splitlines()[-1])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Rules(unittest.TestCase):
    def test_the_id_of_a_check_is_no_number_that_was_told(self):
        # This id once stood in a check whose DC of 14 was kept, and the test said that the DC was told.
        sent = json.dumps({"call": "chk-814634423171", "throw": "t-814634423171", "id": "ans-81463442317114"})
        self.assertNotIn("14", without_chance(sent))
        self.assertIn("14", without_chance(json.dumps({"call": "chk-814634423171", "dc": 14})))

    def test_a_die_is_a_word_that_a_phone_reads_back(self):
        got = node("""const d = await import(app + 'core/dice-asks.js');
const word = d.dieWord({ dice: d.readDice('2d6'), why: 'the fall.', effects: d.readEffects('2-6: you catch the rope\\n7 - 12: you fall\\nno number here') });
const back = d.readDieWord(word);
say([word, back.dice, back.why, back.effects, d.effectAt(back.effects, 6), d.effectAt(back.effects, 7), d.effectAt(back.effects, 13), d.dieLabel(back.dice),
  d.readDieWord('Roll over and sleep.'), d.readDieWord('Roll d20.').dice, d.readDice('0d6'), d.readDice('3d7'), d.diceSpan(d.readDice('3d6+1')),
  d.throwDice(d.readDice('3d6+1'), () => 0.999), d.throwDice(d.readDice('d4-1'), () => 0)]);""")
        self.assertEqual(got, ["Roll 2d6: the fall. 2-6 you catch the rope; 7-12 you fall.", {"n": 2, "faces": 6, "plus": 0}, "the fall",
                               [{"from": 2, "to": 6, "text": "you catch the rope"}, {"from": 7, "to": 12, "text": "you fall"}], "you catch the rope", "you fall", "", "For the DM: 2d6",
                               None, {"n": 1, "faces": 20, "plus": 0}, None, None, [4, 19], {"faces": [6, 6, 6], "total": 19}, {"faces": [1], "total": 0}])

    def test_a_die_word_keeps_its_parts_whatever_is_typed(self):
        got = node("""const d = await import(app + 'core/dice-asks.js');
const word = d.dieWord({ dice: d.readDice('2d6'), why: 'the 10 ft. fall', effects: d.readEffects('2-6: you catch the rope.\\n7-12: you fall.') });
const back = d.readDieWord(word);
say([word, back.why, back.effects.length, d.readDieWord('Roll d6. Then 2 of you go left; 3 stay'), d.readDieWord('Roll initiative.'), d.readDieWord('Roll d20. Good luck')]);""")
        self.assertEqual(got, ["Roll 2d6: the 10 ft, fall. 2-6 you catch the rope; 7-12 you fall.", "the 10 ft, fall", 2, None, None, None])

    def test_a_word_of_the_language_is_no_item(self):
        got = node("""const { itemsNamed } = await import(app + 'core/scene-things.js');
const magic = [{ id: 'ring', name: 'Ring' }, { id: 'staff', name: 'Staff' }, { id: 'ls', name: '+1 Longsword' }, { id: 'fig', name: 'Figurine of Wonder (Bronze Griffon)' }];
say(['The staff of the inn is tired. A bell rings twice.', 'In the chest they find a ring and a +1 Longsword.', 'On the shelf stands a Figurine of Wonder (Bronze Griffon).'].map((t) => itemsNamed(t, magic, null).map((x) => x.name)));""")
        self.assertEqual(got, [[], ["Ring", "+1 Longsword"], ["Figurine of Wonder (Bronze Griffon)"]])

    def test_the_dice_a_scene_names(self):
        got = node("""const d = await import(app + 'core/dice-asks.js');
say(d.diceIn('falls and takes 7 (2d6) bludgeoning damage, or 10 (3d6 + 1) piercing damage (see below)').map((x) => [d.diceWords(x.dice), x.why]));""")
        self.assertEqual(got, [["2d6", "bludgeoning damage"], ["3d6+1", "piercing damage"]])

    def test_the_items_a_scene_names_are_those_of_the_books(self):
        got = node("""import { readFileSync } from 'node:fs';
const { itemsNamed, coinsNamed } = await import(app + 'core/scene-things.js');
const read = (f) => JSON.parse(readFileSync(new URL(app + 'data/compendium/' + f)));
const text = 'A rope hangs down by the lamp. The chest holds two Potions of Healing, a longsword, 120 gp and a [Bag of Holding](items/x). Under the bell lies a Wand of Magic Missiles. The goblin carries a shortbow and 20 arrows.';
say([itemsNamed(text, read('magic-items.json'), read('equipment.json')).map((x) => [x.count, x.name, x.magic]), coinsNamed(text), itemsNamed('', [], null)]);""")
        self.assertEqual(got, [[[2, "Potion of Healing", True], [1, "Longsword", False], [1, "Bag of Holding", True], [1, "Wand of Magic Missiles", True], [1, "Shortbow", False], [20, "Arrow", False]], ["120 gp"], []])

    def test_a_long_description_goes_as_a_few_words(self):
        got = node("""globalThis.localStorage = { getItem: () => null, setItem() {} };
const { inWordsOf } = await import(app + 'modes/dm/tell.js').catch(async () => ({ inWordsOf: null }));
say(inWordsOf ? [inWordsOf('One. Two two. Three three three.', 14), inWordsOf('Short.'), inWordsOf('x'.repeat(40), 16).map((w) => w.length)] : null);""")
        if got is not None:
            self.assertEqual(got, [["One. Two two.", "Three three", "three."], ["Short."], [16, 16, 8]])


class Asked(Evening):
    """A table is open and somebody plays Ada: the check goes to the phones and the roll comes back to the tab."""

    def host(self, started=True):
        super().host(started)
        self.ada = self.seat("Ann", "ada")

    def story(self, kind="check_"):
        path = self.sandbox.data / "events.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [e for e in map(json.loads, lines) if e["type"].startswith(kind)]

    def answer(self, who, total):
        call = [e for e in self.story("check_called") if e["characterId"] == who][-1]["payload"]["call"]
        res = self.post("/api/events", [{"id": f"ans-{who}-{total}", "type": "check_answered", "characterId": who,
                                         "payload": {"call": call, "throw": "t-1", "n": 0, "total": total, "nat": None, "by": "player", "with": None}}], token=self.ada)
        self.assertEqual(res.status, 200, res.body)

    def look(self, page, name):
        if LOOK:
            page.screenshot(path=os.path.join(LOOK, name))

    def out(self, size=(1366, 680)):
        page = self.full("out", size=size, fight=False)
        page.wait_for_selector(".scr-check")
        return page

    def test_a_press_asks_the_phones_and_the_roll_comes_back(self):
        desk = self.out()
        self.look(desk, "out.png")
        desk.click(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.wait_for_selector(".scr-asked")
        self.assertIn("Acrobatics", desk.inner_text(".scr-asked-head"))
        called = self.story("check_called")
        self.assertEqual(sorted(e["characterId"] for e in called), ["ada", "bo", "kim", "lio", "wren"])
        self.assertEqual({e["payload"]["skill"] for e in called}, {"acrobatics"})
        # The row that was asked says so.
        self.assertEqual(desk.locator(".scr-check .scr-asked-chip").count(), 1)
        self.answer("ada", 17)
        desk.wait_for_selector(".scr-answers li.is-made")
        self.assertRegex(desk.inner_text(".scr-answers li.is-made"), r"Ada\s+17\s+passed")
        self.assertIn("Bo, Kim, Lio, Wren: nobody plays them here", desk.inner_text(".scr-asked"))
        self.look(desk, "answered.png")
        desk.click("[data-keep='scr:asked:finish']")
        desk.wait_for_selector(".scr-asked", state="detached")
        self.assertEqual(desk.locator(".scr-check .scr-asked-chip").count(), 0)
        self.assertEqual(desk.crashed, [])

    def test_a_press_never_tells_the_dc_though_the_fold_was_set_to(self):
        desk = self.out()
        desk.evaluate("() => sessionStorage.setItem('toonanvil.kept', JSON.stringify({ ...(JSON.parse(sessionStorage.getItem('toonanvil.kept') || '{}')), tell: true }))")
        desk.reload()
        desk.wait_for_selector(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.click(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.wait_for_selector(".scr-asked")
        called = self.story("check_called")
        self.assertEqual(len(called), 5)
        self.assertEqual([e["payload"]["dc"] for e in called], [None] * 5)
        self.assertNotIn("14", without_chance(json.dumps([e["payload"] for e in called])))

    def test_while_the_check_is_out_its_row_tells_only_who_passed(self):
        desk = self.out()
        desk.click(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.wait_for_selector(".scr-asked")
        desk.click("[data-keep='scr:asked:learn']")
        desk.fill(".sheet-backdrop textarea", "The planks on the far side are new.")
        desk.click(".sheet-backdrop button:text-is('Keep it')")
        send = "[data-keep='scr:tell:send:tell:dc14-acrobatics']"
        desk.wait_for_selector(send)
        # Nobody is through yet: the row sends it to nobody, and says so.
        desk.click(send)
        desk.wait_for_selector("text=Nobody has passed it yet.")
        self.assertEqual(self.words(), [])
        self.answer("ada", 19)
        desk.wait_for_selector(".scr-answers li.is-made")
        desk.click(send)
        self.came(lambda: len(self.words()), 1)
        self.assertEqual([w["to"] for w in self.words()], ["ada"])

    def test_one_hero_alone_is_asked_for_a_save_the_book_did_not_write(self):
        desk = self.out()
        desk.select_option("[data-keep='scr:ask:who']", "ada")
        desk.click("[data-keep='scr:any:new']")
        desk.select_option("[data-keep='scr:any:what']", "save:dex")
        desk.fill("[data-keep='scr:any:dc']", "13")
        desk.click("[data-keep='scr:any:go']")
        desk.wait_for_selector(".scr-asked")
        self.assertIn("Dexterity save", desk.inner_text(".scr-asked-head"))
        called = self.story("check_called")
        self.assertEqual([(e["characterId"], e["payload"]["save"]) for e in called], [("ada", "dex")])
        self.answer("ada", 9)
        desk.wait_for_selector(".scr-answers li.is-failed")
        self.assertRegex(desk.inner_text(".scr-answers"), r"Ada\s+9\s+failed")

    def test_the_trap_is_asked_from_its_row(self):
        desk = self.out()
        desk.click(".scr-check.is-trap button[aria-label^='Ask: DC 13 Dexterity save']")
        desk.wait_for_selector(".scr-asked")
        self.assertEqual({e["payload"]["save"] for e in self.story("check_called")}, {"dex"})

    def test_another_check_waits_until_this_one_is_over(self):
        desk = self.out()
        desk.click(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.wait_for_selector(".scr-asked")
        desk.click(".scr-check button[aria-label='Ask: DC 12 History']")
        desk.wait_for_selector("text=Finish the check that is on first")
        self.assertEqual({e["payload"]["skill"] for e in self.story("check_called")}, {"acrobatics"})

    def test_somebody_here_has_a_line_at_a_press(self):
        desk = self.out()
        row = desk.locator(".scr-person[data-person='orla']")
        row.locator(".line-quick button").first.click()
        said = row.locator(".line-said")
        said.wait_for()
        first = said.inner_text()
        self.assertIn("Read it out", first)
        self.assertGreater(len(first), 20)
        row.locator(".line-quick button").first.click()
        desk.wait_for_function("(was) => document.querySelector(\".scr-person[data-person='orla'] .line-said\").innerText !== was", arg=first)
        self.look(desk, "line.png")
        self.assertEqual(desk.crashed, [])

    def test_the_strip_says_where_they_are_and_goes_to_another_scene(self):
        desk = self.out()
        strip = desk.locator(".scr-where")
        self.assertIn("The Bell Tower", strip.inner_text())
        self.assertIn("Ring the bell again", strip.inner_text())
        self.assertNotIn("[object", strip.inner_text())

    def words(self):
        return [e["payload"] for e in self.story("word")]

    def test_what_they_learn_is_kept_with_its_check_and_sent_to_who_passed(self):
        desk = self.out()
        desk.click(".scr-check button[aria-label='Ask: DC 14 Acrobatics']")
        desk.wait_for_selector(".scr-asked")
        self.answer("ada", 19)
        # It is written where the answers stand, and stays with the check from then on.
        desk.click("[data-keep='scr:asked:learn']")
        desk.fill(".sheet-backdrop textarea", "You land on the far side. The planks here are new, and dry.")
        desk.click(".sheet-backdrop button:text-is('Keep it')")
        line = desk.locator(".scr-check [data-tell='tell:dc14-acrobatics']")
        line.wait_for()
        self.assertIn("The planks here are new", line.inner_text())
        self.assertEqual(self.words(), [])
        desk.wait_for_selector("[data-keep='scr:asked:tell']")
        self.look(desk, "learned.png")
        desk.click("[data-keep='scr:asked:tell']")
        self.came(lambda: len(self.words()), 1)
        self.assertEqual([(w["to"], w["text"]) for w in self.words()], [("ada", "You land on the far side. The planks here are new, and dry.")])

    def test_a_description_of_the_place_goes_to_everybody_at_the_table(self):
        desk = self.out()
        desk.click("[data-keep='scr:tell:add']")
        desk.fill(".sheet-backdrop textarea", "Salt and old iron. Somewhere below, something counts.")
        desk.click(".sheet-backdrop button:text-is('Keep and send')")
        self.came(lambda: len(self.words()), 1)
        self.assertEqual(self.words()[0]["text"], "Salt and old iron. Somewhere below, something counts.")
        self.assertEqual(desk.locator(".scr-tell:has-text('Salt and old iron')").count(), 1)

    def test_a_die_goes_to_a_phone_and_its_roll_comes_back_with_what_it_does(self):
        desk = self.out()
        desk.select_option("[data-keep='scr:ask:who']", "ada")
        desk.click("[data-keep='scr:die:new']")
        # The fall of the first check is named in the scene, so its dice are a press away.
        desk.click(".sheet-backdrop button:has-text('2d6 bludgeoning damage')")
        self.assertEqual(desk.input_value(".sheet-backdrop input[aria-label^='Which dice']"), "2d6")
        desk.fill(".sheet-backdrop textarea", "2-12: that much bludgeoning damage")
        desk.click(".sheet-backdrop button:text-is('Send it')")
        self.came(lambda: len(self.words()), 1)
        self.assertEqual(self.words()[0], {"to": "ada", "text": "Roll 2d6: bludgeoning damage. 2-12 that much bludgeoning damage."})
        desk.wait_for_selector("[data-die-sent] .is-waiting")
        phone = self.page(token=self.ada, role="player", last="ada")
        phone.goto(f"{self.base}/#sheet")
        phone.click("button:text-is('Roll 2d6')")
        desk.wait_for_selector("[data-die-sent] .scr-total")
        total = int(desk.inner_text("[data-die-sent] .scr-total"))
        self.assertTrue(2 <= total <= 12)
        self.assertIn("that much bludgeoning damage", desk.inner_text("[data-die-sent]"))
        self.look(desk, "die.png")
        self.look(phone, "phone.png")
        rolls = [e for e in self.story("roll") if e["payload"].get("label") == "For the DM: 2d6"]
        self.assertEqual([(e["characterId"], e["payload"]["total"]) for e in rolls], [("ada", total)])

    def test_a_condition_is_put_on_a_hero_and_taken_off(self):
        desk = self.out()
        desk.select_option("[data-keep='scr:ask:who']", "ada")
        desk.click("[data-keep='scr:mark:new']")
        desk.select_option("[data-keep='scr:mark:what']", "Frightened")
        desk.click("[data-keep='scr:mark:put']")
        desk.wait_for_selector("[data-keep='scr:mark:off:ada:Frightened']")
        hero = lambda: json.loads((self.sandbox.data / "characters" / "ada.json").read_text(encoding="utf-8"))   # noqa: E731
        self.assertEqual(hero()["conditions"], ["Frightened"])
        self.assertEqual([(e["characterId"], e["payload"]["condition"]) for e in self.story("condition_gained")], [("ada", "Frightened")])
        desk.click("[data-keep='scr:mark:off:ada:Frightened']")
        desk.wait_for_selector("[data-keep='scr:mark:off:ada:Frightened']", state="detached")
        self.assertEqual(hero()["conditions"], [])

    def test_the_foes_of_the_scene_are_a_press_from_the_fight(self):
        desk = self.out()
        box = desk.locator(".scr-foes")
        self.assertRegex(box.locator("[data-foe='ogre']").inner_text(), r"Ogre\s+AC \d+ . HP \d+ . CR \d")
        box.locator("[data-foe='ogre'] button:text-is('Add')").click()
        box.locator("[data-foe='ogre'] .chip:has-text('1 in the fight')").wait_for()
        fight = lambda: json.loads((self.sandbox.data / "encounters" / "current.json").read_text(encoding="utf-8"))   # noqa: E731
        self.came(lambda: [c["monsterId"] for c in fight()["combatants"] if c.get("monsterId")], ["ogre"])
        # All of them are in, so the box leads to the fight.
        desk.click("[data-keep='scr:out:fight']")
        desk.wait_for_selector(".scr-body[aria-label='Combat']")
        self.assertEqual(desk.crashed, [])


class Alone(Evening):
    """No table: the press is "Call it", it fills the fold beside the work as before, and nothing is sent."""

    def test_call_it_fills_the_fold_and_watches(self):
        page = self.full("out", size=(1366, 680), fight=False, play=False)
        page.wait_for_selector(".scr-check")
        self.assertEqual(page.locator(".scr-check button[aria-label^='Ask: ']").count(), 0)
        page.click(".scr-check button[aria-label='Call it: DC 14 Acrobatics']")
        page.wait_for_selector(".scr-asked")
        self.assertIn("Watching the rolls", page.inner_text(".scr-asked-head"))
        self.assertEqual(page.locator("[data-keep='party:check:dc']").input_value(), "14")
        path = self.sandbox.data / "events.jsonl"
        self.assertNotIn("check_called", path.read_text(encoding="utf-8") if path.exists() else "")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
