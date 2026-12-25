"""A check, weighed: its chance, its floor, a tool's part in it, and what a tool makes.

The chances are counted again here, roll by roll, by a program that shares
nothing with the app. The tools are held to the words of their own entries, and
the crafting to the SRD's own examples.
"""
from __future__ import annotations

import itertools
import json
import re
import unittest
from fractions import Fraction

from tests.test_items import NODE, ask, data

START = """
const { d20, rollOwn, fmt } = await import(app + 'core/dice.js');
const fight = await import(app + 'core/fight.js');
const feats = await import(app + 'core/feats.js');
const { derive } = await import(app + 'core/derive.js');
const { SKILLS } = await import(app + 'core/rules2024.js');
const equipment = await read('compendium/equipment.json');
const sources = { equipment, classes: await read('compendium/classes.json'), srdEffects: await read('srd-effects.json'),
  backgrounds: [], species: [], feats: [], homebrew: [] };
const sheet = (hero, more = {}) => derive({ abilities: { str: 16, dex: 14, con: 10, int: 12, wis: 8, cha: 13 }, ...hero }, { ...sources, ...more });
const rogue = (level, more) => sheet({ classes: [{ class: 'rogue', level }], skills: ['stealth', 'sleight of hand'], ...more });
const always = (...n) => ({ die: () => n.shift() });
const say = (x) => console.log(JSON.stringify(x));
"""

EQUIPMENT = data("compendium/equipment.json")
TOOLS = {g["name"]: g["text"] for g in EQUIPMENT["gear"] if g.get("category") == "Tools"}
SHORT = {"Strength": "str", "Dexterity": "dex", "Constitution": "con", "Intelligence": "int", "Wisdom": "wis", "Charisma": "cha"}


def reached(faces, lean, floor, dice, dcs):
    """{dc: chance}, by going through every roll there is, for a bonus of 3."""
    two = lean != "plain"
    pick = {"advantage": max, "disadvantage": min}.get(lean, max)
    counts, rolls = {}, 0
    for first in range(1, faces + 1):
        for second in (range(1, faces + 1) if two else [first]):
            used = max(floor, pick(first, second))
            for added in itertools.product(*(range(1, n + 1) for n, _ in dice)):
                total = used + 3 + sum(-v if less else v for v, (_, less) in zip(added, dice))
                counts[total] = counts.get(total, 0) + 1
                rolls += 1
    return {dc: Fraction(sum(n for t, n in counts.items() if t >= dc), rolls) for dc in dcs}


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class Chances(unittest.TestCase):
    def test_every_roll_counted_out(self):
        dice = {"none": [], "one more": [(4, False)], "one less": [(6, True)], "two": [(4, False), (4, False)],
                "one each way": [(8, False), (4, True)]}
        cases = [(lean, floor, name) for lean in ("plain", "advantage", "disadvantage", "both") for floor in (0, 10) for name in dice]
        asked = [{"mod": 3, "advantage": lean in ("advantage", "both"), "disadvantage": lean in ("disadvantage", "both"),
                  **({"floor": {"at": floor, "from": "Reliable Talent"}} if floor else {}),
                  "dice": [{"from": "x", "dice": f"1d{n}", "less": less} for n, less in dice[name]]} for lean, floor, name in cases]
        got = ask(START + f"const list = {json.dumps(asked)};" + """
say(list.map((own) => Array.from({ length: 46 }, (_, i) => fight.checkChance(own, i - 5))));""")
        for (lean, floor, name), row in zip(cases, got):
            want = reached(20, "plain" if lean == "both" else lean, floor, dice[name], range(-5, 41))
            for dc, p in zip(range(-5, 41), row):
                with self.subTest(lean=lean, floor=floor, dice=name, dc=dc):
                    self.assertAlmostEqual(p, float(want[dc]), delta=1e-12)
                    # What is sure is said as sure, and nothing else is.
                    self.assertEqual((p == 0, p == 1), (want[dc] == 0, want[dc] == 1))

    def test_the_published_example_and_the_save(self):
        got = ask(START + """
const own = { mod: 0, dice: [{ from: 'Guidance', dice: '1d4' }] };
const off = [];
for (const mod of [-3, 0, 7]) for (let dc = -5; dc <= 40; dc += 1) for (const mode of [{}, { advantage: true }, { disadvantage: true }, { advantage: true, disadvantage: true }]) {
  if (fight.checkChance({ mod }, dc, mode) !== fight.saveChance(mod, dc, mode)) off.push([mod, dc, mode]);
  if (fight.checkChance({ mod, ...mode }, dc) !== fight.saveChance(mod, dc, mode)) off.push([mod, dc, mode, 'own']);
}
say([fight.checkChance(own, 7), off, fight.checkChance({ mod: 5, advantage: true }, 15, { disadvantage: true })]);""")
        self.assertAlmostEqual(got[0], 66 / 80, delta=1e-12)
        self.assertEqual(got[1], [])
        self.assertEqual(got[2], 0.55, "advantage and disadvantage cancel, wherever each came from")

    def test_a_group(self):
        ps = [0.55, 0.3, 0.8, 0.05, 1, 0]
        got = ask(START + f"""const ps = {json.dumps(ps)};
say([[1, 2, 3, 4, 5, 6].map((n) => fight.groupChance(ps, n)), fight.groupChance(ps), fight.groupChance([0.5, 0.5, 0.5]), fight.groupChance([1, 1, 0.3]), fight.groupChance([0, 0, 0.9])]);""")
        def count(need):
            out = 0
            for made in itertools.product((0, 1), repeat=len(ps)):
                if sum(made) >= need:
                    p = 1
                    for up, chance in zip(made, ps):
                        p *= chance if up else 1 - chance
                    out += p
            return out
        for need, p in enumerate(got[0], 1):
            self.assertAlmostEqual(p, count(need), delta=1e-12)
        self.assertAlmostEqual(got[1], count(3), delta=1e-12)
        self.assertAlmostEqual(got[2], 0.5, delta=1e-12)
        self.assertEqual(got[3:], [1, 0])

    def test_a_chance_in_words(self):
        got = ask(START + "say([0, 0.0025, 0.05, 0.3, 0.55, 0.8, 0.95, 0.991, 0.9975, 1].map(fight.chanceWords));")
        self.assertEqual([(x["figure"], x["words"]) for x in got], [
            ("0%", "cannot"), ("under 1%", "almost never"), ("5%", "almost never"), ("30%", "unlikely"), ("55%", "about even"),
            ("80%", "likely"), ("95%", "almost certain"), ("99%", "almost certain"), ("over 99%", "almost certain"), ("100%", "certain")])

    def test_the_ladder(self):
        self.assertEqual([(x["dc"], x["words"]) for x in ask(START + "say(fight.DC_LADDER);")],
                         [(5, "Very easy"), (10, "Easy"), (15, "Medium"), (20, "Hard"), (25, "Very hard"), (30, "Nearly impossible")])


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class Foes(unittest.TestCase):
    def test_every_monsters_skills(self):
        got = ask(START + """
const all = await read('compendium/monsters.json');
say(all.map((m) => [Object.keys(SKILLS).map((s) => fight.skillMod(m, s)), fight.passiveOf(m, 'perception'), fight.passiveOf(m, 'stealth')]));""")
        skills = {"acrobatics": "dex", "animal handling": "wis", "arcana": "int", "athletics": "str", "deception": "cha", "history": "int",
                  "insight": "wis", "intimidation": "cha", "investigation": "int", "medicine": "wis", "nature": "int", "perception": "wis",
                  "performance": "cha", "persuasion": "cha", "religion": "int", "sleight of hand": "dex", "stealth": "dex", "survival": "wis"}
        for m, (mods, seen, hidden) in zip(data("compendium/monsters.json"), got):
            said = {p.rsplit(" ", 1)[0].strip().lower(): int(p.rsplit(" ", 1)[1]) for p in (m["skills"] or "").split(",") if p}
            want = [said.get(s, m["abilities"][ab]["mod"]) for s, ab in skills.items()]
            with self.subTest(monster=m["name"]):
                self.assertEqual(mods, want)
                self.assertEqual(seen, int(re.search(r"Passive Perception (\d+)", m["senses"]).group(1)))
                self.assertEqual(hidden, 10 + want[-2])

    def test_a_block_that_says_little(self):
        got = ask(START + """
const m = { skills: 'Stealth +-1', abilities: { wis: { mod: 2 } } };
say([fight.skillMod(m, 'Stealth'), fight.passiveOf(m, 'perception'), fight.skillMod(m, 'arcana'), fight.passiveOf(m, 'arcana'), fight.skillMod({}, 'nonsense'), fight.skillMod(null, 'stealth')]);""")
        self.assertEqual(got, [-1, 12, None, None, None, None])


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class Tools(unittest.TestCase):
    def test_all_the_tools_against_their_entries(self):
        self.assertEqual(len(TOOLS), 25)
        got = ask(START + f"say({json.dumps(list(TOOLS))}.map((n) => feats.toolFacts(n, equipment)));")
        for (name, text), facts in zip(TOOLS.items(), got):
            with self.subTest(tool=name):
                self.assertEqual(facts["name"], name)
                self.assertEqual(facts["ability"], SHORT[re.search(r"Ability:\*\* (\w+)", text).group(1)])
                self.assertEqual([t["dc"] for t in facts["tasks"]], [int(n) for n in re.findall(r"\(DC (\d+)\)", text)])
                # Put together again they are the line of the book.
                line = re.search(r"Utilize:\*\* (.+)", text).group(1)
                self.assertEqual(", or ".join(f"{t['what']} (DC {t['dc']})" for t in facts["tasks"]).lower(), line.lower())
                craft = re.search(r"Craft:\*\* (.+)", text)
                self.assertEqual(", ".join(facts["crafts"]), craft.group(1).replace("_", "") if craft else "")

    def test_one_of_a_kind_and_a_name_nobody_knows(self):
        got = ask(START + """say(['Lute', 'pan flute', 'Dice', 'Playing Cards', 'Three-Dragon Ante', "thieves' tools", 'Spoon', '', "Artisan's Tools"]
  .map((n) => { const f = feats.toolFacts(n, equipment); return f && [f.name, f.ability, f.tasks.length, f.tasks[0]]; }));""")
        tune, cheat = {"what": "Play a known tune", "dc": 10}, {"what": "Discern whether someone is cheating", "dc": 10}
        self.assertEqual(got, [["Lute", "cha", 2, tune], ["Pan flute", "cha", 2, tune], ["Dice", "wis", 2, cheat], ["Playing cards", "wis", 2, cheat],
                               ["Three-dragon ante", "wis", 2, cheat], ["Thieves' Tools", "dex", 2, {"what": "Pick a lock", "dc": 15}], None, None, None])

    def test_what_they_make(self):
        got = dict(zip(TOOLS, ask(START + f"say({json.dumps(list(TOOLS))}.map((n) => feats.craftsOf(n, equipment)));")))
        made = {name: {x["name"]: x for x in list_} for name, list_ in got.items()}
        smith, carver = made["Smith's Tools"], made["Woodcarver's Tools"]
        # The book's own two examples.
        self.assertEqual((smith["Plate Armor"]["materialsCp"], smith["Plate Armor"]["days"]), (75000, 150))
        self.assertEqual((carver["Heavy Crossbow"]["costCp"], carver["Heavy Crossbow"]["days"]), (5000, 5))
        self.assertEqual((made["Herbalism Kit"]["Potion of Healing"]["materialsCp"], made["Herbalism Kit"]["Potion of Healing"]["days"]), (2500, 1))
        scroll = made["Calligrapher's Supplies"]["Spell Scroll"]
        self.assertEqual(sorted(scroll), ["name", "note"], "a scroll's price goes by its spell, so no number is made up")

        melee = {w["name"] for w in EQUIPMENT["weapons"] if "Melee" in w["category"]} - {"Club", "Greatclub", "Quarterstaff", "Whip"}
        medium = {"Chain Shirt", "Scale Mail", "Breastplate", "Half Plate Armor"}
        heavy = {"Ring Mail", "Chain Mail", "Splint Armor", "Plate Armor"}
        rest = {"Ball Bearings", "Bucket", "Caltrops", "Chain", "Crowbar", "Firearm Bullets", "Grappling Hook", "Iron Pot", "Iron Spikes", "Sling Bullets"}
        self.assertEqual(set(smith), melee | medium | heavy | rest)
        ranged = {w["name"] for w in EQUIPMENT["weapons"] if "Ranged" in w["category"]} - {"Pistol", "Musket", "Sling"}
        self.assertLessEqual(ranged, set(carver))
        self.assertFalse({"Pistol", "Musket", "Sling"} & set(carver))
        self.assertEqual({k: (v["materialsCp"], v["days"], v["note"]) for k, v in carver.items() if k in ("Arrows", "Needles")},
                         {"Arrows": (50, 1, "Makes 20"), "Needles": (50, 1, "Makes 50")})
        self.assertEqual([k for k in made["Jeweler's Tools"] if k.startswith("Holy Symbol")],
                         ["Holy Symbol (amulet)", "Holy Symbol (emblem)", "Holy Symbol (reliquary)"])
        priced = {x["id"]: x for part in ("weapons", "armor", "gear") for x in EQUIPMENT[part]}
        for tool, things in made.items():
            for name, x in things.items():
                with self.subTest(tool=tool, thing=name):
                    if name == "Spell Scroll":
                        continue
                    book = priced[x["id"]]
                    cost = (book.get("bundle") or book)["costCp"]
                    self.assertEqual((x["costCp"], x["materialsCp"]), (cost, cost // 2))
                    self.assertEqual(x["days"], 1 if name == "Potion of Healing" else -(-cost // 1000))


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class Checks(unittest.TestCase):
    def test_a_floor(self):
        got = ask(START + """
const own = { mod: 5, floor: { at: 10, from: 'Reliable Talent' } };
const adv = d20({ advantage: true, floor: own.floor, rng: always(3, 7) });
say([rollOwn(own, {}, always(4)), fmt(rollOwn(own, {}, always(4))), rollOwn(own, {}, always(10)), rollOwn({ mod: 5 }, {}, always(4)), adv]);""")
        self.assertEqual([(r["total"], r["nat"], r["faces"], r.get("lifted")) for r in (got[0], got[2], got[3], got[4])], [
            (15, 4, [4], {"from": 4, "to": 10}), (15, 10, [10], None), (9, 4, [4], None), (10, 7, [3, 7], {"from": 7, "to": 10})])
        self.assertEqual(got[1], "15 (d20:4 counts as 10 +5)")

    def test_reliable_talent(self):
        got = ask(START + """
const at = (level) => { const d = rogue(level); return [d.skills.stealth.floor, d.skills.arcana.floor, d.checkFor({ tool: "Thieves' Tools" }).floor,
  d.checkFor({ ability: 'dex' }).floor, d.checkFor({ skill: 'arcana' }).floor, d.checkFor({ skill: 'stealth' }).floor].map((f) => f || null); };
const brew = { id: 'steady', kind: 'subclass', name: 'Steady', class: 'fighter', features: [{ name: 'Steady Hand', level: 3, text: 'x', effects: [{ type: 'check_floor', value: 8 }] }] };
const own = sheet({ classes: [{ class: 'fighter', level: 5, subclass: 'steady' }], skills: ['athletics'] }, { homebrew: [brew] });
say([at(6), at(7), own.skills.athletics.floor]);""")
        ten = {"at": 10, "from": "Reliable Talent"}
        self.assertEqual(got, [[None] * 6, [ten, None, ten, None, None, ten], {"at": 8, "from": "Steady Hand"}])

    def test_a_skill_asked_for_is_the_skill_on_the_sheet(self):
        got = ask(START + """
const cloak = (rules) => [{ id: 'g', name: 'Guidance', from: { name: 'Ann' }, rules }];
const heroes = { plain: rogue(9, { expertise: ['stealth'], conditions: ['Poisoned'], exhaustion: 2 }),
  bard: sheet({ classes: [{ class: 'bard', level: 5 }], skills: ['arcana'], inventory: [{ name: 'Plate Armor', kind: 'armor', equipped: true, category: 'Heavy Armor' }] }),
  raging: sheet({ classes: [{ class: 'barbarian', level: 3 }], toggles: { rage: 'raging' } }),
  helped: rogue(3, { effects: cloak([{ type: 'roll_die', on: 'Stealth checks', dice: '1d4' }, { type: 'check_bonus', value: 2 }]) }) };
const off = []; let dice = 0;
for (const [who, d] of Object.entries(heroes)) for (const s of Object.keys(SKILLS)) {
  const c = d.checkFor({ skill: s });
  for (const [k, v] of Object.entries(d.skills[s])) if (!['from', 'other'].includes(k) && JSON.stringify(c[k]) !== JSON.stringify(v)) off.push([who, s, k]);
  if (c.parts.reduce((n, x) => n + x.n, 0) !== c.mod) off.push([who, s, 'parts']);
  if (d.skills[s].passive !== 10 + c.mod + (c.advantage ? 5 : 0) - (c.disadvantage ? 5 : 0)) off.push([who, s, 'passive']);
  dice += c.dice.length;
}
const p = heroes.plain;
say([off, dice, p.checkFor({ skill: 'stealth' }).parts, p.passivePerception === p.skills.perception.passive, p.checkFor({ skill: 'Sleight of Hand' }).label,
  Object.keys(p).includes('checkFor'), 'checkFor' in structuredClone({ ...p }),
  [{ skill: 'cooking' }, { tool: 'Lute' }, { tool: 'Spoon' }, { ability: 'luck' }, { skill: 'toString' }, {}, undefined].map((x) => p.checkFor(x))]);""")
        self.assertEqual(got[0], [])
        self.assertEqual(got[1], 1, "the die counted for Stealth and nothing else")
        self.assertEqual(got[2], [{"n": 2, "what": "DEX"}, {"n": 8, "what": "expertise"}, {"n": -4, "what": "exhausted"}])
        # The sheet's own cap() writes it with a small h, and old rolls are under that name.
        self.assertEqual(got[3:], [True, "Sleight of hand", False, False, [None] * 7])

    def test_a_tool(self):
        got = ask(START + """
const d = rogue(5, { expertise: ['stealth'], conditions: [], effects: [{ id: 'g', name: 'Guidance', from: { name: 'Ann' },
  rules: [{ type: 'roll_die', on: 'Sleight of Hand checks', dice: '1d4' }] }] });
const t = "Thieves' Tools";
const cut = (c) => [c.label, c.ability, c.mod, c.advantage, c.tilt.up, c.dice.length, c.expertise, c.half, c.parts.map((p) => `${p.n} ${p.what}`).join(' ')];
say([{ tool: t }, { tool: t, skill: 'sleight of hand' }, { tool: t, skill: 'stealth' }, { tool: t, skill: 'arcana' }, { tool: t, ability: 'int' },
  { tool: t, skill: 'sleight of hand', ability: 'int' }].map((x) => cut(d.checkFor(x))));""")
        t = "Thieves' Tools"
        self.assertEqual(got, [
            [t, "dex", 5, False, [], 0, False, 0, "2 DEX 3 prof"],
            [f"{t} with Sleight of Hand", "dex", 5, True, ["Sleight of Hand too"], 1, False, 0, "2 DEX 3 prof"],
            [f"{t} with Stealth", "dex", 8, True, ["Stealth too"], 0, True, 0, "2 DEX 6 expertise"],
            [f"{t} with Arcana", "dex", 5, False, [], 0, False, 0, "2 DEX 3 prof"],
            [f"{t} with Intelligence", "int", 4, False, [], 0, False, 0, "1 INT 3 prof"],
            [f"{t} with Sleight of Hand and Intelligence", "int", 4, True, ["Sleight of Hand too"], 1, False, 0, "1 INT 3 prof"]])

    def test_half_proficiency_and_a_skills_own_bonus(self):
        got = ask(START + """
const bard = sheet({ classes: [{ class: 'bard', level: 5 }], skills: [], choices: { 'tool-bard-1': 'lute' },
  inventory: [{ name: 'Gloves of Thievery', id: 'gloves-of-thievery', kind: 'magic', equipped: true, effects: [{ type: 'skill_bonus', skills: ['sleight of hand'], value: 5 }] }] });
const of = (x) => { const c = bard.checkFor(x); return c && [c.mod, c.half, c.bonus, c.label]; };
say([bard.tools.map((t) => t.name), of({ ability: 'dex' }), of({ skill: 'stealth' }), of({ skill: 'sleight of hand' }), of({ tool: 'lute' }), of({ tool: 'Lute', skill: 'sleight of hand', ability: 'dex' })]);""")
        self.assertEqual(got, [["Lute"], [2, 0, 0, "Dexterity check"], [3, 1, 0, "Stealth"], [8, 1, 5, "Sleight of hand"],
                               [4, 0, 0, "Lute"], [10, 0, 5, "Lute with Sleight of Hand and Dexterity"]])

    def test_strength_while_raging(self):
        got = ask(START + """
const who = (level, rage, more) => sheet({ classes: [{ class: 'barbarian', level }], skills: ['intimidation'], toggles: { rage }, ...more });
const other = (d) => Object.fromEntries(Object.entries(d.skills).filter(([, s]) => s.other).map(([k, s]) => [k, s.other]));
const d = who(3, 'raging'); const c = d.checkFor({ skill: 'intimidation', ability: d.skills.intimidation.other.ability });
const plate = who(3, 'calm', { conditions: ['Poisoned'], inventory: [{ name: 'Plate Armor', kind: 'armor', equipped: true, category: 'Heavy Armor' }] }).checkFor({ skill: 'intimidation', ability: 'str' });
say([other(d), other(who(3, 'calm')), other(who(2, 'raging')), [c.label, c.mod, c.advantage, c.tilt.up], [d.skills.intimidation.mod, d.skills.intimidation.advantage], plate.tilt.down]);""")
        strong = {"ability": "str", "from": "Primal Knowledge"}
        self.assertEqual(got[0], {s: strong for s in ("acrobatics", "intimidation", "perception", "stealth", "survival")})
        self.assertEqual(got[1:3], [{}, {}])
        self.assertEqual(got[3:5], [["Intimidation with Strength", 5, True, ["Rage"]], [3, False]])
        self.assertEqual(got[5], ["armour without training", "Poisoned"])

    def test_armour_that_rattles_and_what_only_dexterity_minds(self):
        got = ask(START + """
const wear = (name, more) => [{ name, kind: 'armor', equipped: true, ...more }];
const who = (inventory, more) => sheet({ classes: [{ class: 'paladin', level: 5 }], skills: ['stealth'], inventory, ...more });
const see = (d) => [d.skills.stealth.disadvantage, d.skills.stealth.tilt.down, d.skills.stealth.passive - d.skills.stealth.mod];
const plate = who(wear('Plate Armor', { stealth: 'Disadvantage' }));
const off = [];
for (const a of equipment.armor) for (const it of [{ ...a, kind: 'armor' }, { name: a.name, kind: 'armor' }, { name: `Old ${a.name}`, base: a.name, kind: 'armor' }]) {
  if (who([{ ...it, equipped: true }]).skills.stealth.tilt.down.includes(it.name) !== (a.stealth === 'Disadvantage')) off.push(it);
}
const rage = who(wear('Scale Mail'), { classes: [{ class: 'barbarian', level: 5 }], toggles: { rage: 'raging' } });
say([see(plate), fight.checkChance(plate.checkFor({ skill: 'stealth' }), 15), off, see(who(wear('Plate Armor', { magic: 'Mithral Armor', stealth: 'Disadvantage' }))),
  see(who([{ ...wear('Plate Armor')[0], equipped: false }])), rage.checkFor({ skill: 'stealth', ability: 'str' }).disadvantage, rage.skills.stealth.disadvantage,
  plate.skills.acrobatics.disadvantage, plate.checkFor({ ability: 'dex' }).disadvantage, plate.checkFor({ skill: 'stealth', ability: 'int' }).disadvantage]);""")
        self.assertEqual(got[0], [True, ["Plate Armor"], 5])
        self.assertAlmostEqual(got[1], 0.3025, delta=1e-12)
        self.assertEqual(got[2], [])
        self.assertEqual(got[3:], [[False, [], 10], [False, [], 10], False, True, False, False, False])

    def test_an_order_is_for_intelligence_alone(self):
        got = ask(START + """
const of = (cls, key, pick, skill) => { const d = sheet({ classes: [{ class: cls, level: 1 }], choices: { [key]: pick }, abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 18, cha: 10 } });
  return [d.skills[skill].mod, d.skills[skill].bonus, d.checkFor({ skill, ability: 'wis' }).mod, d.checkFor({ skill, ability: 'wis' }).bonus]; };
const key = (cls, d) => d.choices.find((c) => c.options.some((o) => ['thaumaturge', 'magician'].includes(o.key))).key;
const [c, dr] = ['cleric', 'druid'].map((cls) => key(cls, sheet({ classes: [{ class: cls, level: 1 }] })));
say([of('cleric', c, 'thaumaturge', 'arcana'), of('cleric', c, 'thaumaturge', 'religion'), of('druid', dr, 'magician', 'nature')]);""")
        self.assertEqual(got, [[4, 4, 4, 0]] * 3)
        text = " ".join(f["text"] for c in data("compendium/classes.json") for f in c["features"])
        for said in ("Intelligence (Arcana or Religion) checks", "Intelligence (Arcana or Nature) checks"):
            self.assertIn(said, text)

    def test_what_no_chance_has_in_it_is_named(self):
        got = ask(START + """
const species = await read('compendium/species.json');
const who = (cls, level, kin) => sheet({ classes: [{ class: cls, level }], species: kin }, { species });
const see = (d) => ['athletics', 'stealth'].map((s) => d.skills[s].unsaid || null);
say([see(who('barbarian', 18)), see(who('barbarian', 17)), see(who('bard', 1, 'halfling')), see(who('barbarian', 18, 'halfling')), who('barbarian', 18).checkFor({ skill: 'stealth', ability: 'str' }).unsaid]);""")
        might = ["Indomitable Might"]
        self.assertEqual(got[:3] + got[4:], [[might, None], [None, None], [["Luck"], ["Luck"]], might])
        self.assertEqual([sorted(x) for x in got[3]], [["Indomitable Might", "Luck"], ["Luck"]])

    def test_the_rules_are_in_the_books_words(self):
        text = {f["name"]: f["text"] for c in data("compendium/classes.json") for f in c["features"] if f["name"] in ("Reliable Talent", "Primal Knowledge")}
        self.assertIn("one of your skill or tool proficiencies, you can treat a d20 roll of 9 or lower as a 10", text["Reliable Talent"])
        swap = next(e for e in data("srd-effects.json")["barbarian"]["Primal Knowledge"] if e["type"] == "skill_ability")
        said = re.search(r"different ability: ([^.]+)\.", text["Primal Knowledge"]).group(1)
        self.assertEqual(swap["skills"], [s.lower() for s in re.split(r", (?:or )?", said)])


if __name__ == "__main__":
    unittest.main()
