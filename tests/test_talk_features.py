"""The features of a hero in a talk: app/core/talkhelp.js with talkOf() of
featurecards.js, the phone's roll (sceneside.js) and the DM's panel (social.js).

A phone still moves no clock: what a feature brings is said beside the roll, by
name, and the DM can leave it out. Every feature here is our own.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_scene_screens import FALLS, SMALL, WIDE, Evening, TALK, shoot, speak

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

SMOOTH = {"id": "smooth", "name": "Smooth Words", "level": 3, "effects": [], "text": "At 3rd level, whenever you make a Charisma (Persuasion) check, you gain a bonus to the check equal to your Wisdom modifier."}
FOLK = {"id": "folk", "name": "River Folk", "level": 3, "effects": [], "text": "You have advantage on Charisma checks related to boats and those who own them."}
CALM = {"id": "calm", "name": "Calm Hand", "level": 3, "effects": [], "text": "As a bonus action, you grant yourself a +5 bonus to Charisma (Persuasion) checks for the next 10 minutes. "
        "Once you use this feature, you can't use it again until you finish a long rest."}
LANTERN = {"id": "lantern", "name": "Lantern Gaze", "level": 3, "effects": [], "text": "As an action, choose one creature within 5 feet of you. It must succeed on a Wisdom saving throw "
           "(DC 8 + your proficiency bonus + your Wisdom modifier) or be charmed by you for 1 minute. Once you use this feature, you can't use it again until you finish a long rest."}
MIND = {"id": "mind", "name": "Open Door", "level": 3, "effects": [], "text": "You can speak telepathically to any creature you can see within 30 feet of you."}
FERRY = {"id": "ferry-guard", "name": "Ferry Guard", "kind": "subclass", "class": "fighter", "source": "My own", "features": [SMOOTH, FOLK, CALM, LANTERN, MIND]}


@unittest.skipUnless(NODE, "needs node")
class FromTheWords(unittest.TestCase):
    def read(self, *texts):
        return ask("const { talkOf } = await import(app + 'core/featurecards.js');"
                   f"console.log(JSON.stringify({json.dumps(texts)}.map((text) => talkOf({{ name: 'X', text }}))));")

    def test_what_a_check_gets(self):
        face = ["persuasion", "deception", "intimidation", "performance"]
        for text, skills, what, sometimes in (
                (SMOOTH["text"], ["persuasion"], {"add": {"dice": [], "flat": "wis"}}, False),
                (FOLK["text"], face, {"up": True}, True),
                ("You have advantage on all Charisma checks.", face, {"up": True}, False),
                ("You have advantage on Wisdom (Insight) checks while you hold a lamp.", ["insight"], {"up": True}, True),
                ("When you make a Charisma (Deception) check, you can treat a roll of 7 or lower on the d20 as an 8.", ["deception"], {"least": 8}, False),
                ("You add double your proficiency bonus to all Charisma (Persuasion) checks.", ["persuasion"], {"twice": True}, False),
                ("When you make a Charisma (Intimidation) check, you can expend one superiority die and add the superiority die to the check.", ["intimidation"],
                 {"add": {"pool": "Superiority Dice"}, "cost": {"resource": "Superiority Dice", "amount": 1}}, False),
                (CALM["text"], ["persuasion"], {"add": {"dice": [], "flat": "5"}, "lasting": True}, True)):
            with self.subTest(text=text):
                got, = self.read(text)
                self.assertEqual(len(got), 1, got)
                self.assertEqual([got[0]["skills"], {k: v for k, v in got[0].items() if k not in ("name", "skills", "only")}, "only" in got[0]], [skills, what, sometimes])

    def test_what_is_none_of_a_talks(self):
        for text in ("You have advantage on Strength (Athletics) checks.", "You gain proficiency in the Persuasion skill.", "Wisdom (Insight) checks made against you have disadvantage.",
                     "Your proficiency bonus is doubled for any ability check you make that uses either of those skills.", "Your lamp has advantage on ability checks.",
                     "You gain a +1 bonus to your Armor Class, and you like Persuasion checks."):
            with self.subTest(text=text):
                self.assertEqual(self.read(text), [[]])


SHEET = """
const { derive } = await import(app + 'core/derive.js'); const { enlivened } = await import(app + 'core/featurecards.js');
const { talkHelps, withHelps, talkFeatures } = await import(app + 'core/talkhelp.js'); const { ownRoll } = await import(app + 'core/scenes.js');
const src = { classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'), species: [], backgrounds: [], feats: [], equipment: [] };
const sheet = (features, more = {}) => derive({ id: 'k', name: 'Kim', abilities: { str: 14, dex: 12, con: 14, int: 10, wis: 16, cha: 10 }, classes: [{ class: 'fighter', subclass: 'x', level: 5 }], hp: { current: 5 }, inventory: [], ...more },
  { ...src, homebrew: [enlivened({ id: 'x', name: 'X', kind: 'subclass', class: 'fighter', features })] });
const helps = (d, skill) => talkHelps(d, skill, ownRoll(d, skill));
"""


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_what_always_holds_is_on_and_the_rest_is_asked(self):
        got = ask(SHEET + f"""const d = sheet({json.dumps(FERRY["features"])}); const all = helps(d, 'persuasion');
console.log(JSON.stringify([all.map((h) => [h.name, h.says, h.on, h.pays, h.left]), withHelps(ownRoll(d, 'persuasion'), all).up, withHelps(ownRoll(d, 'persuasion'), all).extra,
  helps(d, 'investigation').length, talkFeatures(d).acts.map((a) => a.name), talkFeatures(d).told.map((f) => f.name)]));""")
        self.assertEqual(got, [[["Smooth Words", "+3", True, None, None], ["River Folk", "Advantage", False, None, None], ["Calm Hand", "+5", False, {"resource": "Calm Hand", "amount": 1}, 1]],
                               ["River Folk"], [{"from": "Smooth Words", "n": 3}, {"from": "Calm Hand", "n": 5}], 0, ["Lantern Gaze"], ["Open Door"]])

    def test_what_the_sheet_counts_already_is_not_there_twice(self):
        got = ask(SHEET + f"""const f = {{ ...{json.dumps(FOLK)}, effects: [{{ type: 'advantage_rule', mode: 'advantage', on: 'Charisma (Persuasion) checks' }}] }};
const d = sheet([f]); console.log(JSON.stringify([ownRoll(d, 'persuasion').up, helps(d, 'persuasion').length, helps(d, 'deception').length]));""")
        self.assertEqual(got, [["River Folk"], 0, 1])


class AtTheTable(Evening):
    def setUp(self):
        super().setUp()
        self.keep("homebrew", FERRY)
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "fighter", "subclass": "ferry-guard", "level": 5}],
                                 "abilities": {"str": 16, "dex": 12, "con": 14, "int": 10, "wis": 16, "cha": 10}})

    def test_a_roll_with_what_the_features_add(self):
        dm = self.opened()
        kim = self.phone()
        kim.evaluate(FALLS, 0.72)                     # both dice are 15
        self.way(kim, "Bargain")
        box = ".frame.is-talk-way"
        self.shows(kim, "Smooth Words: +3", box)
        self.assertTrue(kim.is_checked(".talk-helps label:has-text('Smooth Words') input"))
        self.assertFalse(kim.is_checked(".talk-helps label:has-text('River Folk') input"))
        self.shows(kim, "related to boats", box)
        kim.check(".talk-helps label:has-text('River Folk') input")
        kim.check(".talk-helps label:has-text('Calm Hand') input")
        self.assertEqual([kim.evaluate(WIDE, box), kim.evaluate(SMALL, box)], [[], []])
        shoot(kim, "talk-features", box)
        kim.click(".talk-send")
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {"Calm Hand": 0})
        self.came(lambda: [(e["payload"]["added"], e["payload"]["from"], e["payload"]["lean"]["up"]) for e in self.story("social_move")],
                  [(8, "Smooth Words, Calm Hand", ["River Folk"])])
        self.shows(dm, "Advantage: River Folk", ".talk-move")
        self.shows(dm, "+8 from Smooth Words, Calm Hand", ".talk-move")
        # 15 on the die, 0 of their own, 8 from the features.
        self.shows(dm, "That is 23", ".talk-move")
        self.press(dm, "Use it", ".talk-move")
        self.came(lambda: [(t["total"]) for t in self.scene()["turns"]], [23])
        # What lasts ten minutes is paid once in a talk.
        self.shows(kim, "The DM used it", ".talk-card")
        self.way(kim, "Bargain")
        self.shows(kim, "Paid for", box)
        self.assertEqual(dm.crashed + kim.crashed, [])

    def test_a_charm_and_what_comes_of_it(self):
        dm = self.opened()
        kim = self.phone()
        kim.wait_for_selector(".frame.is-talk")
        kim.click("[data-keep='talk:more']")
        kim.click(".action-sheet summary:text-is('Your features here')")
        self.shows(kim, "Open Door", ".action-sheet")
        shoot(kim, "talk-gaze", ".action-sheet")
        kim.click(".action-sheet button[aria-label='Use Lantern Gaze']")
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {"Lantern Gaze": 0})
        self.shows(dm, "Kim Ironhand used Lantern Gaze", ".talk-move")
        self.shows(dm, "Old Tom makes a WIS save, DC 14", ".talk-move")
        shoot(dm, "talk-used", ".talk-move")
        self.press(dm, "The save failed: it works", ".talk-move")
        self.came(lambda: self.scene()["leans"].get("kim", {}).get("up"), ["Charmed by Kim Ironhand"])
        self.came(lambda: dm.locator("[data-talk-used]").count(), 0)
        # The phone hears that it was seen to, and not how it went.
        self.assertEqual([h["what"] for h in self.scene()["heard"]], ["passed"])
        # The charm counts at the next roll, by the rules of a talk.
        self.assertEqual(dm.crashed + kim.crashed, [])

    def test_a_charm_that_is_saved_against_changes_nothing(self):
        dm = self.opened()
        kim = self.phone()
        kim.wait_for_selector(".frame.is-talk")
        kim.click("[data-keep='talk:more']")
        kim.click(".action-sheet summary:text-is('Your features here')")
        kim.click(".action-sheet button[aria-label='Use Lantern Gaze']")
        self.shows(dm, "Old Tom makes a WIS save, DC 14", ".talk-move")
        self.press(dm, "They saved", ".talk-move")
        self.came(lambda: [h["what"] for h in self.scene()["heard"]], ["passed"])
        self.came(lambda: dm.locator("[data-talk-used]").count(), 0)
        self.assertNotIn("Charmed", json.dumps(self.scene().get("leans") or {}))
        self.assertEqual(self.disk("characters", "kim").get("resourceState"), {"Lantern Gaze": 0}, "it is spent all the same")
        self.assertEqual(dm.crashed + kim.crashed, [])

    def test_somebody_at_the_table_has_them_too(self):
        dm = self.opened()
        dm.click(".talk-panel [data-keep='talk:way:bargain']")
        self.shows(dm, "Smooth Words: +3", ".talk-panel")
        self.assertNotIn("Calm Hand: +5", dm.inner_text(".talk-panel"))
        dm.evaluate(FALLS, 0.72)
        dm.click(f"[data-keep='talk:roll:{TALK['id']}']")
        self.came(lambda: [t["total"] for t in self.scene()["turns"]], [18])


if __name__ == "__main__":
    unittest.main()
