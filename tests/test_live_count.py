"""How much of a homebrew subclass is live: homebrew/live.js.

A feature is live only when each rule in its words is carried out, by the sheet,
by a button, or by the table where nobody has a number to remember. What nobody
has read is not live. Every feature here is our own, and counted by hand.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ROOT, ask

COUNT = """
const { liveCount } = await import(app + 'homebrew/live.js');
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const spells = ['Light', 'Fear', 'Haste'];
const brew = (cls, features) => ({ id: 'b', name: 'Path of Tests', class: cls, features });
console.log(JSON.stringify(CASES.map(([cls, level, name, text]) => {
  const c = liveCount(acceptSuggestions(suggestAll(brew(cls, [{ name, level, text }]))), { spells });
  return { live: c.live === 1, states: c.each[0].rules.map((r) => (r.state === 'missing' ? r.why : r.state)) };
})));
"""

# class, level, name, words, live, what each clause is
BY_HAND = [
    ("fighter", 3, "Cold Blood", "You have resistance to cold damage.", True, ["self"]),
    ("fighter", 3, "Cold Blood", "Starting at 3rd level, frost is your friend. You gain resistance to cold damage.", False, ["unread", "self"]),
    ("fighter", 3, "Cold Blood", "You gain resistance to cold damage, and you can breathe underwater.", False, ["self", "unread"]),
    ("fighter", 3, "Cold Blood", "You gain resistance to cold damage for 1 minute.", False, ["time"]),
    ("fighter", 3, "Cold Blood", "At 9th level, you gain resistance to cold damage.", False, ["sheet"]),
    ("fighter", 9, "Cold Blood", "At 9th level, you gain resistance to cold damage.", True, ["self"]),
    ("barbarian", 3, "Hot Blood", "While you're raging, you have resistance to fire damage.", True, ["self"]),
    ("monk", 3, "Hot Blood", "While you're raging, you have resistance to fire damage.", False, ["time"]),
    ("paladin", 7, "Warm Hearth", "You and allies within 10 feet of you have resistance to cold damage.", False, ["sheet"]),
    ("fighter", 3, "Old Songs", "You are proud of the old songs, and the river remembers your name.", False, ["unread"]),
    ("fighter", 3, "Student", "You gain proficiency in two skills of your choice.", True, ["self"]),
    ("fighter", 3, "Student", "You gain proficiency in Stealth. Your proficiency bonus is doubled for checks with it.", False, ["self", "sheet"]),
    ("fighter", 3, "Student", "You learn one language of your choice.", False, ["choice"]),
    ("fighter", 5, "Extra Attack", "Starting at 5th level, you can attack twice, instead of once, whenever you take the Attack action on your turn.", True, ["self"]),
    ("fighter", 5, "Twin Blows", "You can attack twice, instead of once, whenever you take the Attack action on your turn.", False, ["amend"]),
    ("fighter", 3, "Keen Edge", "Your weapon attacks score a critical hit on a roll of 19 or 20.", True, ["self"]),
    ("fighter", 3, "Keen Edge", "Your weapon attacks score a critical hit on a roll of 4 or 20.", False, ["dice"]),
    ("fighter", 3, "Ember", "Once per turn when you hit a creature with a weapon attack, you can deal an extra 1d6 fire damage to the target.", True, ["press"]),
    ("fighter", 3, "Ember", "When you hit a prone creature, you can deal an extra 1d6 fire damage to it.", False, ["dice"]),
    ("fighter", 3, "Ember", "You add your Strength modifier to the damage of your thrown torches.", False, ["dice"]),
    ("bard", 3, "Side Door", "As a bonus action, you can teleport up to 30 feet to an unoccupied space you can see.", True, ["table"]),
    ("bard", 3, "Side Door", "As a bonus action, you can teleport up to 30 feet to an unoccupied space you can see. Once you use this feature, "
                             "you can't use it again until you finish a short or long rest.", True, ["press", "press"]),
    ("bard", 3, "Side Door", "As a bonus action, you can teleport up to 30 feet, and you regain 5 hit points.", False, ["table", "dice"]),
    ("monk", 3, "Wall Walk", "You can spend 2 ki points to move along walls.", True, ["press"]),
    ("monk", 3, "Wall Walk", "You can spend 1 or more ki points to move along walls.", False, ["price"]),
    ("bard", 3, "Lantern", "You shed bright light in a 10-foot radius and dim light for an additional 10 feet.", True, ["table"]),
    ("sorcerer", 3, "Spark", "You learn the light cantrip. It counts as a sorcerer cantrip for you, but it doesn't count against the number "
                            "of cantrips you know.", True, ["self", "self", "self"]),
    ("sorcerer", 3, "Spark", "You learn the glowmoth cantrip.", False, ["spell"]),
    ("sorcerer", 3, "Spark", "You learn one cantrip of your choice.", False, ["choice"]),
    ("ranger", 3, "Trail Magic", "You learn an additional spell when you reach certain levels in this class. Ranger Level Spell 3rd fear 5th haste",
     True, ["self", "self"]),
    ("bard", 3, "Dread Tune", "Each creature within 10 feet must succeed on a Wisdom saving throw or be frightened of you.", False, ["save"]),
    ("bard", 3, "Warm Tune", "As an action, you touch a creature. It regains 2d8 hit points.", False, ["unread", "dice"]),
    ("bard", 3, "Quick Tune", "When a creature hits you, you can use your reaction to add 2 to your armor class.", False, ["time"]),
    ("druid", 3, "Friend of Moss", "You summon a moss hound. It obeys your commands.", False, ["companion", "companion"]),
    ("cleric", 3, "Smith", "You can craft a lantern worth 20 gp.", False, ["making"]),
    ("fighter", 3, "Second Skin", "While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.", True, ["self"]),
    ("fighter", 3, "Steady", "You can't be charmed or frightened.", True, ["self"]),
    ("fighter", 3, "Steady", "You can't be frightened while your banner stands.", False, ["time"]),
    ("fighter", 3, "No Words", "", False, ["unread"]),
    ("fighter", 3, "Glorp", "Your blorp is treated as a zmarf.", False, ["unread"]),
    ("tinker", 3, "Cold Blood", "You have resistance to cold damage.", False, ["class"]),
    (None, 3, "Cold Blood", "You have resistance to cold damage.", False, ["class"]),
    ("cleric", 8, "Cold Hand", "At 8th level, you gain the ability to infuse your weapon strikes with the cold of the deep. Once on each of your turns when "
                               "you hit a creature with a weapon attack, you can cause the attack to deal an extra 1d8 cold damage to the target.",
     True, ["words", "press"]),
    ("bard", 3, "Side Door", "As a bonus action, you can teleport up to 30 feet to a space you can see. You can use this feature twice, and you regain all "
                             "expended uses when you finish a long rest. You can also expend a use of your Bardic Inspiration to regain one use.",
     False, ["press", "press", "press", "price"]),
    ("bard", 6, "Extra Attack", "You can attack twice, instead of once, whenever you take the Attack action on your turn. Once you use this feature, you can't "
                                "use it again until you finish a long rest.", False, ["self", "uses"]),
]

# A benefit with a limit put in words nobody listed, and sloppy notes. None of them may ever be live.
NEVER = [
    "At night, you gain a flying speed of 60 feet.",
    "With both wings unfurled, you have a flying speed of 60 feet.",
    "On holy ground you can't be frightened.",
    "In sunlight you have resistance to fire damage.",
    "In darkness, you have resistance to fire damage.",
    "Against fiends, you have resistance to fire damage.",
    "Underwater; you have resistance to fire damage.",
    "From dusk to dawn, you have proficiency in Stealth.",
    "In forests, you have advantage on Stealth checks.",
    "When you enter the forest, you have advantage on Stealth checks.",
    "You have a flying speed of 60 feet, provided you carry nothing heavy.",
    "You have resistance to fire damage, except from dragons.",
    "You have resistance to fire damage or you have resistance to cold damage.",
    "Your weapon attacks score a critical hit on a roll of 19 or 20 with longswords.",
    "In moonlight, while you aren't wearing armor, your AC equals 16 + your Dexterity modifier.",
    "In fury, your unarmed strikes deal 1d10 damage.",
    "Those who love you have resistance to fire damage.",
    "Flight.", "Evasion.", "Uncanny dodge.", "Pack tactics.", "resist fire + cold", "Dash for free.", "Free Dash or Disengage.",
    "You strike first.", "You breath fire.", "Your blade hits harder.", "You triple your carrying load.", "Flames do not hurt you.",
    "You shrug off poison.", "Lightning arcs from your blade to a second victim.", "Thunder answers your shout, deafening all nearby.",
    "Opportunity strikes against you miss.", "A ghostly hound fights at your side.", "Undead flee you.",
    "You have a flying speed of 60 feet. Iron chains rob you of it.",
    "You put on the mask. You have a flying speed of 60 feet.",
    "You learn to unleash fire on all who hit you. You have resistance to fire damage.",
    "Your song mends the wounded. You can use this feature three times per long rest.",
    "You have resistance to fire damage. You can use this feature twice, and you regain all expended uses when you finish a long rest.",
    "The mask decides.\n\u2022 Ash. You have resistance to fire damage.\n\u2022 Ice. You have resistance to cold damage.",
    "\u2022 Ash. You have resistance to fire damage.\n\u2022 Ice. You have resistance to cold damage.",
    "You have resistance to cold damage. Or you have resistance to fire damage.",
    "You have resistance to fire damage and your shield must be raised.",
    "You have a flying speed of 30 feet. Once per long rest, you can do so.",
    "You learn the light cantrip. It counts against the number of spells known.",
    "No creature can move within 5 feet of you.",
    "You always have the listed spells prepared, once for each level.\n\n| Fighter Level | Spells |\n|---|---|\n| 3 | Light |",
    "You have the listed spells prepared in Winter.\n\n| Fighter Level | Spells |\n|---|---|\n| 3 | Light |",
    "You always have the Reaper's Light spell prepared.",
]
# Every limit on every gift, in front and behind.
GIFTS = ["you have resistance to fire damage", "you have a flying speed of 60 feet", "you can't be charmed", "you have proficiency in Stealth",
         "you have advantage on Stealth checks", "you learn the light cantrip", "you are immune to poison damage",
         "your weapon attacks score a critical hit on a roll of 19 or 20", "your unarmed strikes deal 1d8 damage"]
BEFORE = ["Near water,", "Beneath the open sky,", "On a full stomach", "By the grace of the moon,", "Alone,", "Once angered,", "Among friends,", "Mounted,",
          "With the banner raised,", "Outside of towns", "Fasting,", "Every other day,", "Among those beside", "In a pinch, by a coin toss,", "When you finish a long rest,",
          "In darkness,", "Within 5 feet of a wall,"]
AFTER = [" near water", ", save in armor", ", but only at night", " (once per day)", " from sunrise on", ", given a clear sky", " in a pinch", " with nobody near",
         ", or so they say", "; armor stops this", " and lose it at dusk", ". Oil robs you of it", ". Rain ends it"]
LIMITED = [f"{b} {g}." for b in BEFORE for g in GIFTS] + [f"{g[0].upper()}{g[1:]}{a}." for a in AFTER for g in GIFTS]


@unittest.skipUnless(NODE, "needs node")
class TheCount(unittest.TestCase):
    def test_features_counted_by_hand(self):
        got = ask(COUNT.replace("CASES", json.dumps([r[:4] for r in BY_HAND]), 1))
        for (_, _, name, text, live, states), g in zip(BY_HAND, got):
            with self.subTest(name=name, text=text):
                self.assertEqual((g["live"], g["states"]), (live, states))

    def test_a_limit_in_any_words_is_never_live(self):
        """The word the button for the whole library trusts. The gifts by themselves are live, so it is the limit that is seen."""
        rows = [["fighter", 3, "Gift", t] for t in NEVER + LIMITED]
        rows += [["fighter", 6, name, text] for name, text in (
            ("Extra Attack", "Once per short rest, you can attack twice, instead of once, whenever you take the Attack action on your turn."),
            ("Extra Attack (Bow)", "Using a bow, you can attack twice, instead of once, whenever you take the Attack action on your turn."))]
        got = ask(COUNT.replace("CASES", json.dumps(rows), 1))
        self.assertEqual([r[3] for r, g in zip(rows, got) if g["live"]], [])
        whole = [["fighter", 3, "Gift", f"{g[0].upper()}{g[1:]}."] for g in GIFTS]
        self.assertEqual([r[3] for r, g in zip(whole, ask(COUNT.replace("CASES", json.dumps(whole), 1))) if not g["live"]], [])

    def test_a_story_waits_for_a_person_who_says_so(self):
        out = ask("""
const { liveCount, clauseKey } = await import(app + 'homebrew/live.js');
const text = 'You are proud of the old songs.';
const of = (said) => { const c = liveCount({ class: 'fighter', features: [{ name: 'Gift', level: 3, text, said }] }); return [c.live, c.next, c.each[0].rules[0].next || null]; };
console.log(JSON.stringify([of(undefined), of({ [clauseKey(text)]: 'words' })]));
""")
        self.assertEqual(out, [[0, {"yes": 0, "words": 1, "write": 0, "app": 0}, "words"], [1, {"yes": 0, "words": 0, "write": 0, "app": 0}, None]])

    def test_a_spell_of_the_library_keeps_its_own_name(self):
        out = ask("""
const { liveCount } = await import(app + 'homebrew/live.js');
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const text = "You always have the Bigby's Hand spell prepared.";
const brew = { class: 'fighter', features: [{ name: 'Gift', level: 3, text }] };
const of = (spells) => { const b = acceptSuggestions(suggestAll(brew, { spells })); return [b.features[0].effects[0].byLevel[3][0], liveCount(b, { spells }).live]; };
const older = acceptSuggestions(suggestAll(brew));
console.log(JSON.stringify([of(['Arcane Hand']), of([{ name: 'Arcane Hand' }, { name: "Bigby's Hand" }]), liveCount(older, { spells: ['Arcane Hand', "Bigby's Hand"] }).live]));
""")
        self.assertEqual(out, [["Arcane Hand", 1], ["Bigby's Hand", 1], 1])

    def test_a_spell_the_dm_left_out_holds_no_feature_back(self):
        out = ask("""
const { liveCount } = await import(app + 'homebrew/live.js');
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const brew = acceptSuggestions(suggestAll({ class: 'fighter', features: [{ name: 'Gift', level: 3, text: 'You always have the Old Fire spell prepared.' }] }));
const of = (more) => { const c = liveCount(brew, { spells: ['Bless'], ...more }); return [c.live, c.left.flatMap((l) => l.spells || [])]; };
console.log(JSON.stringify([of({}), of({ leftOut: ['old fire'] }), of({ leftOut: ['Bless'] })]));
""")
        self.assertEqual(out, [[0, ["Old Fire"]], [1, []], [0, ["Old Fire"]]])

    def test_a_rule_nobody_ticked_waits_and_one_that_cannot_act_is_not_live(self):
        out = ask("""
const { liveCount } = await import(app + 'homebrew/live.js');
const { suggestAll } = await import(app + 'homebrew/mapping.js');
const of = (effects, text, cls = 'fighter') => liveCount({ class: cls, features: [{ name: 'Gift', level: 3, text, effects }] }).each[0].rules
  .map((r) => [r.state, r.why || null]);
const cold = 'You have resistance to cold damage.';
const bench = suggestAll({ class: 'fighter', features: [{ name: 'Gift', level: 3, text: cold }] });
const ticked = liveCount(bench).live;
bench.features[0].suggestions[0].on = false;
const price = { type: 'action_option', name: 'Gift', action: 'free', cost: { resource: 'Heat', amount: 1 } };
console.log(JSON.stringify([ticked, liveCount(bench).left[0].why,
  of([{ type: 'narrative_only' }], cold), of([{ type: 'resistance', types: ['cold'] }], cold),
  of([{ type: 'resistance', types: ['fire'] }], cold),
  of([{ type: 'resource', name: 'Second Wind', max: '1', recharge: 'long' }], "Once you use this feature, you can't use it again until you finish a long rest.")]));
""")
        self.assertEqual(out, [1, "yes", [["missing", "yes"]], [["self", None]], [["missing", "yes"]], [["missing", "yes"]]])

    def test_what_a_person_said(self):
        """words and table are believed where there is no number, a rule while it stands, and new words are a new question."""
        out = ask("""
const { liveCount, clauseKey, tableFits } = await import(app + 'homebrew/live.js');
const of = (text, said, effects = []) => { const r = liveCount({ class: 'fighter', features: [{ name: 'Gift', level: 3, text, effects, said }] }).each[0].rules[0];
  return r.why || r.state; };
const gills = 'You can breathe underwater.';
const hits = 'Your torches hit for 1d6 fire damage.';
const kick = 'Your kick is a horse of its own and counts as one.';
const by = { by: { type: 'unarmed_strike' } };
const fist = [{ type: 'unarmed_strike', die: '1d8' }];
console.log(JSON.stringify({
  open: of(gills), table: of(gills, { [clauseKey(gills)]: 'table' }), words: of(gills, { [clauseKey(gills)]: 'words' }),
  spaced: of('You  can breathe\\nunderwater.', { [clauseKey(gills)]: 'table' }), changed: of('You can breathe under sand.', { [clauseKey(gills)]: 'table' }),
  dice: of(hits, { [clauseKey(hits)]: 'table' }), fits: [tableFits(gills), tableFits(hits), tableFits('Two uses come back when you finish a long rest.')],
  ruled: of(kick, { [clauseKey(kick)]: by }, fist), stronger: of(kick, { [clauseKey(kick)]: by }, [{ ...fist[0], die: '1d10' }]), gone: of(kick, { [clauseKey(kick)]: by }),
}));
""")
        self.assertEqual(out, {"open": "unread", "table": "table", "words": "words", "spaced": "table", "changed": "unread",
                               "dice": "dice", "fits": [True, False, False], "ruled": "self", "stronger": "self", "gone": "unread"})

    def test_a_subclass_and_a_book_add_up(self):
        out = ask("""
const { liveCount, bookCount, clauseKey, rulesOf, REASONS, STATES } = await import(app + 'homebrew/live.js');
const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const brew = (id, ...texts) => acceptSuggestions(suggestAll({ id, name: id, class: 'sorcerer',
  features: texts.map((text, i) => ({ name: 'Gift ' + i, level: 3, text, said: { [clauseKey('The moon is kind.')]: 'words' } })) }));
const whole = brew('whole', 'You have resistance to cold damage.');
const half = brew('half', 'You learn the glowmoth cantrip.', 'You have resistance to fire damage. The moon is kind.');
const book = bookCount([whole, half], { spells: ['Light'] });
const one = liveCount(half, { spells: [{ name: 'Light' }] });
const written = bookCount([whole, half], { spells: ['Light', 'Glowmoth'] });
console.log(JSON.stringify({ written: [written.live, written.spells], book: [book.subclasses, book.ready, book.features, book.live, book.mapped, book.rules, book.why, book.spells, book.next],
  ready: book.each.map((c) => c.ready), one: [one.features, one.live, one.rules, one.left.map((l) => [l.at, l.feature, l.clause, l.reason, l.spells])],
  same: JSON.stringify(rulesOf(half, 1, {})) === JSON.stringify(one.each[1].rules), none: liveCount({ class: 'fighter' }).features,
  empty: bookCount([{ class: 'fighter', features: [] }]).ready, reasons: Object.keys(REASONS), states: Object.keys(STATES) }));
""")
        rules = {"self": 2, "press": 0, "table": 0, "words": 1, "missing": 1}
        self.assertEqual(out["book"], [2, 1, 3, 2, 3, rules, {"spell": 1}, {"Glowmoth": 1}, {"yes": 0, "words": 0, "write": 1, "app": 0}])
        self.assertEqual(out["written"], [3, {}], "a spell somebody wrote makes it live")
        self.assertEqual(out["ready"], [True, False])
        self.assertEqual(out["one"], [2, 1, {**rules, "self": 1}, [[0, "Gift 0", "You learn the glowmoth cantrip.",
                                                                 "a spell the app does not have", ["Glowmoth"]]]])
        self.assertEqual((out["same"], out["none"], out["empty"]), (True, 0, 0))
        self.assertEqual(out["states"], ["self", "press", "table", "words", "missing"])
        self.assertIn("unread", out["reasons"])

    def test_a_subclass_of_a_class_of_the_tables_own(self):
        """Its class is in the app once it is made: named by its record, its own pool pays and is not made twice."""
        out = ask("""
const { liveCount, clauseKey } = await import(app + 'homebrew/live.js');
const tinker = { id: 'tinker', kind: 'class', custom: true, name: 'Tinker', features: [{ name: 'Sparks', level: 1,
  effects: [{ type: 'resource', name: 'Sparks', max: 'level', recharge: 'long' }, { type: 'toggle', key: 'overdrive', label: 'Overdrive' }] }] };
const pay = { type: 'action_option', name: 'Jolt', action: 'bonus', cost: { resource: 'Sparks', amount: 1 }, description: 'A jolt.' };
const pool = { type: 'resource', name: 'Sparks', max: 'level', recharge: 'long' };
const bites = 'The wire bites.';
const brew = (...more) => ({ id: 'b', name: 'Way of Wire', class: 'tinker', features: [{ name: 'Cold Wire', level: 3, text: 'You have resistance to cold damage.' + (more.length ? ' ' + bites : ''),
  effects: [{ type: 'resistance', types: ['cold'] }, ...more], said: more.length ? { [clauseKey(bites)]: { by: { type: more[0].type, name: more[0].name } } } : {} }] });
const states = (b, sources) => { const c = liveCount(b, sources); return [c.live, c.each[0].rules.map((r) => (r.state === 'missing' ? r.why : r.state))]; };
console.log(JSON.stringify({ unknown: states(brew(), {}), named: states(brew(), { classes: ['fighter', 'tinker'] }), record: states(brew(), { classes: [{ id: 'fighter' }, tinker] }),
  pays: states(brew(pay), { classes: [tinker] }), lacks: states(brew(pay), { classes: ['tinker'] }),
  twice: states(brew(pool), { classes: [tinker] }), once: states(brew(pool), { classes: ['tinker'] }),
  other: states(brew(), { classes: [{ ...tinker, id: 'other' }] }) }));
""")
        self.assertEqual(out["unknown"], [0, ["class"]])
        self.assertEqual(out["named"], [1, ["self"]])
        self.assertEqual(out["record"], [1, ["self"]])
        self.assertEqual(out["pays"], [1, ["self", "press"]], "the pool of the class itself pays")
        self.assertEqual(out["lacks"], [0, ["self", "price"]], "a bare id brings no pool")
        self.assertEqual(out["twice"], [0, ["self", "uses"]], "a second pool of the class's own name is not live")
        self.assertEqual(out["once"][1][0], "self")
        self.assertNotIn("uses", out["once"][1])
        self.assertEqual(out["other"], [0, ["class"]])

    def test_what_was_saved_long_ago_still_counts(self):
        """Records without suggestions, without words, with kinds and marks nobody knows: counted, never live by it."""
        out = ask("""
const { liveCount } = await import(app + 'homebrew/live.js');
const old = [
  {}, { class: 'fighter', features: null }, { class: 'Fighter', features: [{ name: 'A' }] },
  { class: 'monk', features: [{ name: 'A', level: '3', text: null, effects: null, said: 'x' }, { level: 3, text: 'You hum.' }] },
  { class: 'monk', features: [{ name: 'A', level: 3, text: 'You gain a glow of 5.', effects: [{ type: 'no_such_rule' }, null, {}], said: { a: { by: null } } }] },
  { class: 'bard', spellTable: { byLevel: { 3: ['Light'] } }, rollTables: [{ name: 'T', die: 'd4', entries: [] }], features: [{ name: 'Spells', level: 3, text: 'x' }] },
  { class: 'bard', features: [{ name: 'A', level: 3, text: 'You gain 5.', costs: [{ raw: '1 Heat', resource: 'Heat', amount: 1 }], suggestions: [{ effect: { type: 'resource' }, confidence: 1 }] }] },
];
console.log(JSON.stringify(old.map((b) => { const c = liveCount(b); return [c.features, c.live]; })));
""")
        self.assertEqual([x[0] for x in out], [0, 0, 1, 2, 1, 1, 1])
        self.assertEqual([x[1] for x in out], [0, 0, 0, 0, 0, 0, 0])

    def test_the_shell_carries_it(self):
        self.assertIn("'./homebrew/live.js'", (ROOT / "app" / "sw.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
