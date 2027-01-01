"""A feature of somebody's own is made into something to press, from its words:
app/core/featurecards.js, and useAction() in app/core/heroacts.js.

What no rule covers was only text on the sheet, and the DM did it all by hand.
Every feature here is our own.
"""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests import _phone_pack as pack
from tests.doors import hero_page
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.test_v37_fight import MID, FALLS, Table, shoot

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

BURST = {"id": "burst", "name": "Lantern Burst", "level": 3, "effects": [], "text": "At 3rd level, as an action, you can make your lantern flare. Each creature within 15 feet of you "
         "must make a Constitution saving throw (DC 8 + your proficiency bonus + your Constitution modifier). On a failed save a creature takes 2d6 radiant damage and is blinded until "
         "the end of your next turn, or half as much damage on a successful one. The damage increases to 3d6 at 11th level.\n\nYou can use this feature a number of times equal to your "
         "Constitution modifier (minimum of once), and you regain all expended uses when you finish a long rest."}
OIL = {"id": "oil", "name": "Warm Oil", "level": 3, "effects": [], "text": "As a bonus action, you regain hit points equal to 1d8 + your fighter level. Once you use this feature, you can't use "
       "it again until you finish a short or long rest."}
WICK = {"id": "wick", "name": "Trimmed Wick", "level": 3, "effects": [], "text": "At 3rd level, when you roll initiative, you know which way the wind blows."}
CREED = {"id": "creed", "name": "Tenets of the Lamp", "level": 3, "effects": [], "text": "**Shine.** Leave no friend in the dark."}
LAMP = {"id": "lamp-guard", "name": "Lamp Guard", "kind": "subclass", "class": "fighter", "source": "My own", "features": [BURST, OIL, WICK, CREED]}


def cards(*features):
    return ask("const { cardsOf } = await import(app + 'core/featurecards.js');"
               f"console.log(JSON.stringify({json.dumps(features)}.map(([cls, name, text]) => cardsOf({{ name, text }}, cls).map(({{ text, ...c }}) => c))));")


@unittest.skipUnless(NODE, "needs node")
class FromTheWords(unittest.TestCase):
    def one(self, text, cls="fighter", name="Cinder"):
        got, = cards([cls, name, text])
        self.assertEqual(len(got), 1, got)
        return got[0]

    def test_a_blast_with_a_save(self):
        c = self.one(BURST["text"])
        self.assertEqual([c["when"], c["save"], c["uses"], c["conditions"]],
                         ["action", {"ability": "con", "dc": "con", "half": True}, {"max": "con", "min": 1, "recharge": "long"}, ["blinded"]])
        self.assertEqual(c["rolls"], [{"to": "damage", "dice": ["2d6"], "flat": None, "least": 0, "type": "radiant", "steps": [[11, "3d6"]]}])

    def test_what_waits_for_an_attack_that_hits(self):
        texts = (("When you hit a creature with a weapon attack, you deal an extra 1d8 radiant damage.", True),
                 ("Once per turn when you hit with a melee attack, you can deal 5 extra force damage.", True),
                 ("As a Bonus Action, make a melee spell attack against a creature within 5 feet. On a hit, it takes 2d8 necrotic damage.", True),
                 ("As an action, you can make a ranged spell attack. If it hits, the target takes 2d6 cold damage.", True),
                 ("As an action, you hurl a spark at a creature within 30 feet. It takes 2d6 lightning damage.", False),
                 ("When you are hit by a melee attack, you can use your reaction to deal 5 fire damage to the attacker.", False),
                 ("When a creature hits you, you can use your reaction. It takes 2d6 thunder damage.", False),
                 ("As an action, each foe within 10 feet takes fire damage equal to half your hit points.", False))
        got = ask("const { waitsForHit } = await import(app + 'core/featurecards.js');"
                  f"console.log(JSON.stringify({json.dumps([t for t, _ in texts])}.map(waitsForHit)));")
        self.assertEqual(got, [waits for _, waits in texts])

    def test_how_often(self):
        rest = " and you regain all expended uses when you finish a long rest."
        for text, uses in (
                ("As an action, you glow. Once you use this feature, you can't use it again until you finish a short or long rest.", {"max": "1", "recharge": "short"}),
                ("As an action, you glow. You can use this feature twice" + "," + rest, {"max": "2", "recharge": "long"}),
                ("As an action, you glow. You can use this feature a number of times equal to your proficiency bonus," + rest, {"max": "pb", "min": 1, "recharge": "long"}),
                ("As an action, you glow. You can use it a number of times equal to half your fighter level," + rest, {"max": "classlevel/2", "min": 1, "recharge": "long"}),
                ("As an action, you glow. You must finish a long rest before you can do so again.", {"max": "1", "recharge": "long"}),
                ("As an action, you glow until you finish a long rest.", None),
                ("As an action, you glow.", None)):
            with self.subTest(text=text):
                self.assertEqual(self.one(text).get("uses"), uses)

    def test_what_it_costs(self):
        for cls, text, cost, again in (
                ("monk", "As a bonus action, you can spend 2 ki points to glow.", {"resource": "Focus Points", "amount": 2}, None),
                ("sorcerer", "You can spend 3 sorcery points to glow as an action.", {"resource": "Sorcery Points", "amount": 3}, None),
                ("druid", "As an action, you can expend a use of your Wild Shape to glow.", {"resource": "Wild Shape", "amount": 1}, None),
                ("fighter", "When you hit a creature, you can expend one superiority die to dazzle it.", {"resource": "Superiority Dice", "amount": 1}, None),
                ("sorcerer", "As an action, you glow. Once you use this feature, you can't use it again until you finish a long rest, unless you spend 5 sorcery points to use it again.",
                 None, {"resource": "Sorcery Points", "amount": 5})):
            with self.subTest(text=text):
                c = self.one(text, cls)
                self.assertEqual([c.get("cost"), c.get("again")], [cost, again])

    def test_what_is_rolled_and_for_whom(self):
        for text, rolls in (
                ("As an action, you regain hit points equal to 2d8 + your Wisdom modifier.", [("heal", ["2d8"], "wis", True)]),
                ("As an action, a creature you touch regains 2d8 hit points.", [("heal", ["2d8"], None, False)]),
                ("As a bonus action, you gain temporary hit points equal to your fighter level + your Constitution modifier.", [("temp", [], "classlevel+con", True)]),
                ("When you are hit, you can use your reaction to reduce the damage by 1d10 + your Dexterity modifier.", [("less", ["1d10"], "dex", None)])):
            with self.subTest(text=text):
                self.assertEqual([(r["to"], r["dice"], r["flat"], r.get("mine")) for r in self.one(text)["rolls"]], rolls)
        self.assertEqual(self.one("When you hit a creature, it takes an extra 1d6 cold, fire, or lightning damage.")["rolls"][0]["types"], ["cold", "fire", "lightning"])

    def test_what_is_no_button(self):
        quiet = ["You have advantage on Wisdom (Perception) checks.", "You gain proficiency with lamps.", "Your rage lasts for 1 minute.",
                 "When you finish a long rest, you may name a star."]
        self.assertEqual(cards(*[["fighter", "Quiet", t] for t in quiet]), [[]] * len(quiet))
        # The hero's own saving throw is asked of nobody.
        self.assertNotIn("save", self.one("When you make a Dexterity saving throw, you can use your reaction to glow."))
        # When it ends is not what it does.
        self.assertNotIn("conditions", self.one("As an action, you glow for 1 minute, or until you are incapacitated."))

    def test_several_in_one_feature(self):
        got, = cards(["monk", "Lamp Tricks", "You learn one of the following tricks of your choice.\n\n**Flash.** As an action, you can spend 1 ki point to glow.\n\n"
                      "**Smoke.** As a bonus action, you can spend 2 ki points to vanish."])
        self.assertEqual([(c["name"], c["when"], c["cost"]["amount"], c["chosen"]) for c in got], [("Flash", "action", 1, True), ("Smoke", "bonus", 2, True)])

    def test_a_pool_of_its_own(self):
        got = ask("const { poolIn } = await import(app + 'core/featurecards.js'); console.log(JSON.stringify(poolIn('You have four ember dice, which are d8s. You regain them all when you "
                  "finish a short or long rest. You gain another ember die at 7th level and one more at 15th level.', 3)));")
        self.assertEqual(got, {"name": "Ember Dice", "max": [[3, 4], [7, 5], [15, 6]], "recharge": "short", "die": "1d8"})

    def test_the_rest_is_a_reminder(self):
        got = ask("const { withCards, noteOf } = await import(app + 'core/featurecards.js');"
                  f"console.log(JSON.stringify({json.dumps([WICK, CREED])}.map((f) => noteOf(withCards(f, 'fighter')).remind)));")
        self.assertEqual(got, [{"when": "When you roll Initiative", "words": "When you roll initiative, you know which way the wind blows."}, {"story": True}])

    def test_what_a_review_is_told_of_it(self):
        made = ask("const { madeOf } = await import(app + 'core/featurecards.js');"
                   "const f = { name: 'Salt Spray', level: 3, effects: [], cards: false, text: 'As a bonus action, each creature within 10 feet of you must make a Dexterity saving throw "
                   "(DC 8 + your proficiency bonus + your Wisdom modifier) or take 2d6 cold damage.' }; console.log(JSON.stringify(madeOf(f, 'monk').cards));")
        self.assertEqual(made, [["Salt Spray", "Bonus Action", "2d6 cold damage", "DEX save"]])


PLAY = f"""
const {{ derive }} = await import(app + 'core/derive.js'); const {{ enlivened }} = await import(app + 'core/featurecards.js'); const acts = await import(app + 'core/heroacts.js');
const classes = await read('compendium/classes.json'); const srdEffects = await read('srd-effects.json');
const brew = {json.dumps(LAMP)}; const low = {{ die: () => 1 }};
const play = (features, level = 5, more = {{}}) => {{
  const ch = {{ id: 'k', name: 'Kim', abilities: {{ str: 14, dex: 12, con: 14, int: 10, wis: 10, cha: 10 }}, classes: [{{ class: 'fighter', subclass: 'lamp-guard', level }}], hp: {{ current: 5, temp: 0 }}, inventory: [], ...more }};
  return [ch, derive(ch, {{ classes, species: [], backgrounds: [], feats: [], srdEffects, equipment: [], homebrew: [enlivened({{ ...brew, features }})] }})]; }};
"""


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_a_press_pays_rolls_and_asks_the_dm(self):
        got = ask(PLAY + """
const [ch, d] = play(brew.features); const a = d.actions.find((x) => x.name === 'Lantern Burst'); const r = acts.useAction(a, ch, d, low);
const spent = play(brew.features, 5, { resourceState: { 'Lantern Burst': 0 } });
console.log(JSON.stringify([acts.cardSays(a, d), r.patch, r.events.at(-1), acts.useAction(spent[1].actions.find((x) => x.name === 'Lantern Burst'), ...spent, low).error,
  acts.cardDice(a, a.card.rolls[0], play(brew.features, 11)[1])]));""")
        self.assertEqual(got[0], ["Action", "2d6 radiant damage", "CON save DC 13, half", "blinded", "15 feet", "until the end of your next turn"])
        self.assertEqual(got[1], {"resourceState": {"Lantern Burst": 1}})
        self.assertEqual(got[2], {"type": "spell_cast", "payload": {"spell": "Lantern Burst", "feature": True, "result": "2 radiant damage (2d6)",
                                  "ask": {"save": "con", "dc": 13, "half": True, "damage": [{"amount": 2, "type": "radiant"}]}}})
        self.assertEqual(got[3], "No Lantern Burst left")

    def test_the_dice_grow_with_the_level(self):
        got = ask(PLAY + """console.log(JSON.stringify([5, 11].map((n) => { const [, d] = play(brew.features, n); const a = d.actions.find((x) => x.name === 'Lantern Burst'); return acts.cardDice(a, a.card.rolls[0], d); })));""")
        self.assertEqual(got, ["2d6", "3d6"])

    def test_what_heals_the_hero_heals_them(self):
        got = ask(PLAY + """const [ch, d] = play(brew.features); const r = acts.useAction(d.actions.find((x) => x.name === 'Warm Oil'), ch, d, low);
console.log(JSON.stringify([r.patch.hp.current, r.events.map((e) => e.type)]));""")
        self.assertEqual(got, [11, ["resource_spent", "homebrew_trigger", "healed"]])

    def test_a_rule_somebody_wrote_comes_first(self):
        """What is counted already is not counted twice, and its name, price and save stand."""
        got = ask(PLAY + """
const own = [{ type: 'resource', name: 'Lantern Burst', max: 7, recharge: 'long' }, { type: 'action_option', name: 'Lantern Burst', action: 'action', cost: { resource: 'Lantern Burst', amount: 2 }, save: { ability: 'dex', dc: 17 } }];
const [ch, d] = play([{ ...brew.features[0], effects: own }]); const off = play([{ ...brew.features[0], cards: false }])[1];
const same = { ...brew, features: brew.features };
console.log(JSON.stringify([d.resources.filter((r) => r.name === 'Lantern Burst').map((r) => r.max), d.actions.filter((a) => a.name === 'Lantern Burst').map((a) => [a.save, a.saveDc, a.cost]),
  off.actions.length, enlivened(same) === enlivened(same), JSON.stringify(same) === JSON.stringify(brew)]));""")
        self.assertEqual(got[0], [7])
        self.assertEqual(len(got[1]), 1)
        self.assertEqual(got[1][0][:2], [{"ability": "dex", "dc": 17}, 17])
        self.assertEqual(got[2:], [0, True, True])

    def test_no_words_can_break_it(self):
        got = ask("const { withCards } = await import(app + 'core/featurecards.js'); let n = 0;"
                  "for (const f of [{}, { name: 'x' }, { text: null }, { text: 7 }, { text: '**' }, { text: '|a|b|' }, { name: 5, text: 'As an action, d6 d6 + your + + modifier' }, { text: 'd'.repeat(20000) },"
                  " { text: 'as an action, '.repeat(3000) }, { text: '( minimum of '.repeat(3000) }]) { withCards(f, undefined); withCards(f, 'monk'); n += 1; } console.log(n);")
        self.assertEqual(got, 10)

    def test_it_counts_as_no_spell(self):
        got = ask("const { describe, summarise } = await import(app + 'core/events.js');"
                  "const p = { spell: 'Lantern Burst', feature: true, result: '7 radiant damage' }; console.log(JSON.stringify([describe('spell_cast', p),"
                  " summarise([{ type: 'spell_cast', ts: '2026-01-01T00:00:00Z', payload: p }]).spellsCast]));")
        self.assertEqual(got, ["Used Lantern Burst: 7 radiant damage", 0])


class AtTheTable(Table):
    """The player presses it, and the DM's fight has it."""

    def setUp(self):
        super().setUp()
        self.sandbox.write_record("homebrew", "lamp-guard", LAMP)
        self.sandbox.write_record("characters", "kim", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "fighter", "subclass": "lamp-guard", "level": 5}]})

    def test_from_the_button_to_the_foe(self):
        dm = self.desk()
        dm.evaluate(FALLS, MID)
        self.fight(dm, ("Ogre", 1))
        kim = self.open("sheet", token=self.kim)
        hero_page(kim, "features")
        button = "button[aria-label='Use Lantern Burst']"
        kim.wait_for_selector(button)
        self.shows(kim, "CON save DC 13, half", ".deed")
        self.shows(kim, "2 of 2 left", ".deed")
        self.shows(kim, "When you roll Initiative", ".remind-panel")
        shoot(kim, "feature-cards", ".deed")
        kim.locator(button).first.click()
        self.shows(kim, "1 of 2 left", ".deed")
        self.came(lambda: self.disk("characters", "kim").get("resourceState"), {"Lantern Burst": 1})
        self.shows(dm, "Kim Ironhand used Lantern Burst: CON save DC 13", ".cast-call")
        dm.click("button[aria-label='Ask for the save against Lantern Burst, used by Kim Ironhand']")
        dm.wait_for_selector(".call-form")
        self.assertEqual(dm.input_value("[data-keep^='call:type:']"), "radiant")
        self.assertEqual(dm.crashed + kim.crashed, [])


if __name__ == "__main__":
    unittest.main()
