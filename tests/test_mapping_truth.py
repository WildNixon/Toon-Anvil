"""homebrew/mapping.js takes no rule that the words do not give.

A price, a condition of being met, a condition that is cured and a save of the
hero's own were each read as a free rule once. Every sentence here is our own,
and the bundled classes, whose rules were written by hand (srd-effects.json),
hold the reader to what it may take of them.
"""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask
from tests.test_mapping_words import read


def rider(text, cls="fighter"):
    """(taken, once a turn) of the extra damage in these words, or None."""
    got = read([cls, 3, text])[0]
    on = [e for e in got["on"] if e["type"] == "damage_rider"]
    return (True, bool(on[0].get("oncePerTurn"))) if on else (False, None) if "damage_rider" in got["off"] else None


@unittest.skipUnless(NODE, "needs node")
class NoWrongRules(unittest.TestCase):
    def riders(self, rows):
        got = read(*[["fighter", 3, t] for t, _ in rows])
        for (text, want), g in zip(rows, got):
            with self.subTest(text=text):
                # What it costs and the stance it waits for stand behind it, or it would look free here.
                on = [(e["dice"], e["trigger"], bool(e.get("oncePerTurn")), *[e[k] for k in ("cost", "requiresToggle") if e.get(k)]) for e in g["on"] if e["type"] == "damage_rider"]
                self.assertEqual(on, [want] if want else [])
                if not want:
                    self.assertIn("damage_rider", g["off"], "it is offered, not lost")

    def test_damage_on_every_hit_is_taken_only_where_it_is_so(self):
        self.riders([
            ("When you hit a creature with a weapon attack, you deal an extra 1d6 fire damage.", ("1d6", "on_hit", False)),
            ("Your weapon attacks deal an extra 1d6 cold damage.", ("1d6", "on_hit", False)),
            ("Whenever you hit a creature with a weapon, the target takes an extra 1d8 cold damage in addition to the weapon's damage.", ("1d8", "on_hit", False)),
            ("When you hit with an unarmed strike, you deal an extra 1d4 cold damage.", ("1d4", "unarmed_hit", False)),
            ("Once per turn when you hit a creature with a weapon attack, you can deal an extra 1d6 fire damage.", ("1d6", "on_hit", True)),
            ("The first time you hit a creature on each of your turns, you deal an extra 1d6 fire damage.", ("1d6", "on_hit", True)),
            ("The first time each turn you hit a creature with a weapon attack, you deal an extra 1d6 fire damage.", ("1d6", "on_hit", True)),
            ("Your blade carries the frost of the pass. Cold Edge. Your weapon attacks deal an extra 1d6 cold damage. Cold Blood. You have resistance to cold damage.", ("1d6", "on_hit", False)),
            ("Your blade carries one of two gifts. Cold Edge. Your weapon attacks deal an extra 1d6 cold damage. Hot Edge. Your weapon attacks deal an extra 1d6 fire damage.", None),
            # Paid, counted, or grown by a slot.
            ("When you hit a creature with a weapon attack, you can expend a spell slot to deal an extra 2d8 fire damage.", ("2d8", "on_hit", False, {"slot": 1})),
            ("When you hit a creature with a weapon attack, you can deal an extra 2d8 fire damage. Doing so costs 1 Cinder Point.", None),
            ("You can spend one Cinder Point. When you hit a creature with a weapon attack, you deal an extra 1d8 fire damage.", None),
            ("When you hit a creature with a weapon attack, you deal an extra 1d8 fire damage. You can do so three times.", None),
            ("When you hit a creature with a weapon attack, you can deal an extra 1d8 fire damage. Once you use this feature, you can't use it again until you finish a long rest.", ("1d8", "on_hit", False, {"resource": "Gift of Tests", "amount": 1})),
            ("When you hit a creature with a weapon attack, you deal an extra 2d6 fire damage, plus an additional 1d6 fire damage for each slot level above 1st.", None),
            # Only at times.
            ("While you are flying, your weapon attacks deal an extra 1d6 cold damage.", None),
            ("At night, when you hit a creature with a weapon attack, you deal an extra 1d6 cold damage.", None),
            ("As a Bonus Action, you wreathe yourself in ash for 1 minute. While wreathed, your weapon attacks deal an extra 1d6 fire damage.", ("1d6", "on_hit", False, "gift-of-tests-stance:on")),
            ("When you hit a creature you have wounded before, you deal an extra 1d8 fire damage.", None),
            ("Your hound's weapon attacks deal an extra 1d6 cold damage.", None),
        ])
        self.assertEqual(rider("When you hit a creature with a weapon attack, you deal an extra 1d6 fire damage, and you can spend 10 minutes to clean the blade."), (True, False), "time is no price")

    def buttons(self, field, rows):
        got = read(*[["fighter", 3, t] for t, _ in rows])
        for (text, want), g in zip(rows, got):
            with self.subTest(text=text):
                self.assertEqual([e.get(field) for e in g["on"] if e["type"] == "action_option"], [want])

    def test_a_condition_is_taken_only_where_it_is_laid_on_a_foe(self):
        save = "As an action, choose a creature within 30 feet. It must make a Wisdom saving throw. "
        self.buttons("conditions", [
            (save + "On a failed save, the target is frightened until the end of your next turn.", ["frightened"]),
            (save + "If it fails, it has the Restrained condition for 1 minute.", ["restrained"]),
            ("As an action, each creature within 10 feet must succeed on a Strength saving throw or be knocked prone.", ["prone"]),
            ("As an action, a creature that can hear you must succeed on a Wisdom saving throw against your spell save DC or be charmed by you.", ["charmed"]),
            (save + "On a failed save, it is blinded and deafened.", ["blinded", "deafened"]),
            (save + "On a failed save, it is charmed or frightened.", ["charmed"]),
            ("As a bonus action, make a melee attack against a creature. On a hit, the target is poisoned.", ["poisoned"]),
            # Cured, asked for, ruled out, or the hero's own.
            ("As an action, you can touch a creature and end the poisoned condition on it.", None),
            (save + "A creature that is immune to being charmed ignores it.", None),
            (save + "It takes 2d6 cold damage if it isn't incapacitated.", None),
            (save + "While it is frightened, it whispers.", None),
            (save + "If the target is charmed, it laughs.", None),
            ("As an action, you become invisible until you are incapacitated.", None),
            ("As a bonus action, you fall prone and roll away.", None),
            ("As an action, your hound growls until it is knocked prone.", None),
            ("As an action, you wake an ally. Your ally is stunned for a moment.", None),
        ])

    def test_a_condition_nothing_can_stop_is_offered(self):
        got = read(["fighter", 3, "As an action, choose a creature within 30 feet. The target is paralyzed until the end of your next turn."])[0]
        self.assertEqual((got["on"], got["off"]), ([], ["action_option"]))

    def test_a_save_is_one_that_a_foe_is_told_to_make(self):
        wis = {"ability": "wis", "dc": "spell"}
        got = ask("""
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify([
  'As an action, a creature within 30 feet must make a Wisdom saving throw. It takes 2d6 cold damage on a failure.',
  'As an action, you force a creature to make a Wisdom saving throw or take 2d6 cold damage.',
  'As an action, each enemy near you must succeed on a DC 13 Wisdom saving throw or take 2d6 cold damage.',
  'As a bonus action, you gain advantage on the next Wisdom saving throw you make.',
  'As an action, you hum. When you are forced to make a Wisdom saving throw, you take no damage.',
  'As an action, you must make a Wisdom saving throw or fall asleep.',
  'As an action, one ally can make a Wisdom saving throw at once.',
  'As an action, you grow fangs. While you have them, a creature you bite must make a Wisdom saving throw.',
  'As an action, you hum. Whenever a creature makes a Wisdom saving throw, you hear it.',
].map((text) => suggestForFeature({ name: 'G', level: 3, text }, { class: 'fighter' }).find((s) => s.effect.type === 'action_option' && isOn(s))?.effect.save)));""")
        self.assertEqual(got, [wis] * 2 + [{**wis, "dc": 13}] + [None] * 6)

    def test_damage_that_comes_later_is_not_dealt_at_once(self):
        lead = "As an action, each creature within 10 feet must make a Constitution saving throw. "
        self.buttons("expectedDamage", [
            (lead + "It takes 4d6 fire damage on a failure.", 14),
            (lead + "On a failure it takes 4d6 fire damage and is blinded until the end of your next turn.", 14),
            (lead + "It takes 4d6 fire damage at the end of your next turn on a failure.", None),
            (lead + "The next time it is struck, it takes 4d6 fire damage.", None),
        ])

    def test_two_powers_make_no_one_button(self):
        got = read(
            ["fighter", 3, "As an action, one creature must make a Wisdom saving throw or be frightened. Another creature must make a Strength saving throw or be knocked prone."],
            ["fighter", 3, "**Growl.** As an action, one creature must make a Wisdom saving throw or be frightened.\n\n**Bite.** One creature takes 2d6 cold damage."],
            ["fighter", 3, "**Growl.** As an action, one creature must make a Wisdom saving throw or be frightened.\n\n**Doze.** You sleep well."],
        )
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [[], ["action_option"], ["action_option"]], "under headings of their own the first is a button, and only the first")

    def test_the_names_in_a_table_of_spells(self):
        got = ask("""
const { spellTableFrom } = await import(app + 'homebrew/mapping.js');
const known = new Set(['Fly', 'Haste', 'Bless', 'Shield']);
const t = (head, ...rows) => `| ${head} |\\n|---|---|\\n${rows.map((r) => `| ${r} |`).join('\\n')}`;
console.log(JSON.stringify([
  spellTableFrom(t('Paladin Level | Spells', '3rd | PH Fly, XG Haste', '5th | PH Glimmerquill, Bless'), known),
  spellTableFrom(t('Paladin Level | Spells', '3rd | PH Fly'), null),
  spellTableFrom(t('Level | Feature', '3rd | Fly, Haste', '5th | PH Bless'), known),
  spellTableFrom(t('Level | Feature', '3rd | Fly, Haste', '5th | Extra Attack'), known),
  spellTableFrom(t('Level | Feature', '3rd | Fly, Haste'), null),
  spellTableFrom(`${t('Level | Feature', '3rd | Glory')}\\n\\n${t('Level | Spells', '3rd | Shield')}`, known),
]));""")
        self.assertEqual(got[0]["3"], ["Fly", "Haste"])
        self.assertEqual(got[0]["5"][1], "Bless")
        self.assertIn("Glimmerquill", got[0]["5"][0], "a name nobody knows stays as it was written")
        self.assertNotEqual(got[0]["5"][0], "Glimmerquill")
        self.assertNotEqual(got[1], {"3": ["Fly"]}, "with no list to ask, nothing is cut off")
        self.assertEqual(got[2:], [{"3": ["Fly", "Haste"], "5": ["Bless"]}, {}, {}, {"3": ["Shield"]}])

    def test_the_bench_says_so_of_free_damage_with_a_price(self):
        got = ask("""
const { unpaidWords } = await import(app + 'homebrew/mapping.js');
const paid = { name: 'Ember', text: 'When you hit a creature with a weapon attack, you can expend a spell slot to deal an extra 2d8 fire damage.' };
const free = { name: 'Ember', text: 'When you hit a creature with a weapon attack, you deal an extra 1d8 fire damage.' };
const e = { type: 'damage_rider', dice: '2d8', trigger: 'on_hit' };
console.log(JSON.stringify([unpaidWords(e, paid), unpaidWords(e, free), unpaidWords({ ...e, cost: { resource: 'Embers', amount: 1 } }, paid), unpaidWords({ type: 'resource' }, paid)]));""")
        self.assertIn("name a price", got[0])
        self.assertEqual(got[1:], [None, None, None])


@unittest.skipUnless(NODE, "needs node")
class TheBundledClasses(unittest.TestCase):
    """What the reader takes of the features that come with the app, beside their hand-written rules."""

    # The only ones of the bundled 232 that lay a condition by a button, or have a foe save.
    CONDITIONS = {"Intimidating Presence": ["frightened"], "Stunning Strike": ["stunned"], "Abjure Foes": ["frightened"]}
    SAVES = {"Intimidating Presence": "wis", "Land's Aid": "con", "Abjure Foes": "wis", "Stunning Strike": "con", "Quivering Palm": "con"}
    # Simply on for the hero, so a wrong one stands on the sheet all day.
    ALWAYS = ("damage_rider", "resistance", "immunity", "condition_immunity", "crit_range", "ac_formula", "unarmed_strike", "speed_grant",
              "initiative_bonus", "save_bonus", "attack_bonus", "damage_bonus", "hp_bonus", "ac_bonus", "spell_dc", "speed_bonus", "extra_attacks", "half_proficiency", "choice")

    def test_nothing_false_is_taken_of_them(self):
        got = ask("""
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
const classes = await read('compendium/classes.json'); const truth = await read('srd-effects.json'); const spells = await read('compendium/spells.json');
const out = [];
for (const c of classes) for (const [id, f] of [...c.features.map((x) => [c.id, x]), ...c.subclasses.flatMap((s) => s.features.map((x) => [s.id, x]))]) {
  const on = suggestForFeature(f, { class: c.id }, { spells }).filter((s) => isOn(s)).map((s) => s.effect);
  out.push([`${id}: ${f.name}`, f.name, on.map((e) => [e.type, e.conditions || null, e.save?.ability || null]), (truth[c.id]?.[f.name] || []).map((e) => e.type)]);
}
console.log(JSON.stringify(out));""")
        self.assertGreater(len(got), 200)
        conditions, saves, false = {}, {}, []
        for where, name, on, truth in got:
            for kind, laid, save in on:
                if kind.endswith("_option"):
                    if laid:
                        conditions[name] = laid
                    if save:
                        saves[name] = save
                elif kind in self.ALWAYS and kind not in truth:
                    false.append((where, kind))
        self.assertEqual(conditions, self.CONDITIONS)
        self.assertEqual(saves, self.SAVES)
        self.assertEqual(false, [])


if __name__ == "__main__":
    unittest.main()
