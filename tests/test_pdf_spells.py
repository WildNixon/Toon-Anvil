"""The spells of a PDF: each one whole, every line of it in its place. Every spell here is made up."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from tests._harness import ROOT   # noqa: F401  (puts tools/ on the path)
import extras
import split_pdf

if not extras.missing(extras.WRITE_PDF):
    from tests.pdfs import BODY, BOLD, BOTH, ITALIC, Press, nth

NEEDS = unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")


def spell(name, level, school, text, time="1 action", reach="60 feet", components="V, S", material=None, duration="Instantaneous", classes=("Wizard",),
          higher=None, upgrade=None, ritual=False, table=None, **more):
    return {"name": name, "level": level, "school": school, "text": text, "castingTime": time, "range": reach, "components": components, "material": material,
            "duration": duration, "classes": list(classes), "higherLevel": higher, "cantripUpgrade": upgrade, "ritual": ritual, "table": table, **more}


LONG = ("You draw a slow breath, and the lantern light within range bends toward you until the corners of the room are dark. "
        "A creature that stands in the dark corners must succeed on a Wisdom saving throw or have the Frightened condition until the spell ends. ")
MORE = ("As a bonus action on later turns you can let the light go again. It returns to its lamps with a sound like poured sand, and each creature that was afraid can repeat the saving throw.")
WARD = spell("Lantern Ward", 3, "Abjuration", [LONG.strip(), MORE], material="a wick that burned for a whole night, worth at least 25 gp", components="V, S, M",
             duration="Concentration, up to 10 minutes", classes=("Cleric", "Wizard"), higher="When you cast this spell using a spell slot of 4th level or higher, the range increases by 10 feet for each slot level above 3rd.")
PEBBLE = spell("Pebble Dart", 0, "Conjuration", ["A pebble leaps from your palm. Make a ranged spell attack against a creature in range. On a hit, the target takes 1d6 bludgeoning damage."],
               classes=("Druid", "Tinker"), upgrade="This spell's damage increases by 1d6 when you reach 5th level (2d6), 11th level (3d6), and 17th level (4d6).")
MOOD = spell("Weather of the Heart", 2, "Enchantment", ["You touch a creature and stir what it feels. Roll a d4 on the table below.", "TABLE", "The mood lasts until the creature takes damage."],
             reach="Touch", duration="1 minute", classes=("Bard",), ritual=True, table=[["d4", "Mood"], ["1", "Glad"], ["2", "Grim"], ["3", "Calm"], ["4", "Homesick"]])
SHAPES = spell("Three Doors", 5, "Transmutation", ["You mark a wall within reach, and it becomes one of the following:", "- A door that opens to your knock and to no other, for as long as the spell lasts upon that wall.",
                                                   "- A window through which sound does not pass.", "- A plain wall again, with nothing behind it."], reach="Touch", duration="8 hours")
SMOKE = spell("Smoke Between", 1, "Illusion", ["You become hard to see. Attack rolls against you have disadvantage until the start of your next turn."], time="1 reaction", reach="Self", components="S")
ALL = [WARD, PEBBLE, MOOD, SHAPES, SMOKE]


def text_of(s):
    return "\n\n".join("\n".join(["| " + " | ".join(s["table"][0]) + " |", "|---|---|", *("| " + " | ".join(r) + " |" for r in s["table"][1:])]) if t == "TABLE" else t for t in s["text"])


def level_line(s, way):
    school, asks = s["school"].lower(), " (ritual)" if s["ritual"] else ""
    if way == "2024":
        who = f" ({', '.join(s['classes'])})"
        return (f"{s['school']} Cantrip" if s["level"] == 0 else f"Level {s['level']} {s['school']}") + who
    if way == "caps":
        return (f"{s['school']} Cantrip" if s["level"] == 0 else f"{nth(s['level'])} Level {school}") + asks
    return (f"{s['school']} cantrip" if s["level"] == 0 else f"{nth(s['level'])}-level {school}") + asks


def set_spell(p, s, way="2014", title=13, order="tcrd", font=None, label=None, classes="over", dots=False, colon=":"):
    """One spell in a manner that people print them in."""
    font, label = font or ITALIC, label or BOLD
    p.head(s["name"], title, before=10, after=1, stay=110 if way != "cut" else 0)
    lead = {"t": ("Casting Time", s["castingTime"] + (" or Ritual" if way == "2024" and s["ritual"] else "")), "r": ("Range", s["range"]),
            "c": ("Components", s["components"] + (f" ({s['material']})" if s["material"] else "")), "d": ("Duration", s["duration"])}
    if way == "labels":
        p.words([("Level", label), (": ".strip(), label), (nth(s["level"]), p.font)])
        p.words([("School:", label), (s["school"], p.font)])
    elif classes != "under":
        p.words([(level_line(s, way), font)])
    if classes == "over" and way != "2024":
        p.words([("Classes:", label), (", ".join(s["classes"]), p.font)])
    for k in order:
        name, value = lead[k]
        text = f"\u2022 {name}{colon}" if dots else f"{name}{colon}"
        p.words([(text, label), (value, p.font)], indent=8, first=-8)
    if classes == "under":
        p.words([(level_line(s, way), font)])
        p.words([(", ".join(s["classes"]), font)])
    p.y -= 5
    for t in s["text"]:
        if t == "TABLE":
            p.table(s["table"], at=(4, 40))
        else:
            p.para(t)
    up = s["higherLevel"] or s["cantripUpgrade"]
    if up:
        words = "Using a Higher-Level Spell Slot." if way == "2024" and s["higherLevel"] else "Cantrip Upgrade." if way == "2024" else "At Higher Levels."
        p.words(([(words, BOTH)] if s["higherLevel"] or way == "2024" else []) + [(up, p.font)], first=p.indent)
        p.y -= 4
    if classes == "last":
        p.words([("Spell Lists.", BOTH), (", ".join(s["classes"]), p.font)])


def read(data, name="lamps.pdf"):
    with tempfile.TemporaryDirectory() as td:
        pdf, out = Path(td) / name, Path(td) / "out"
        pdf.write_bytes(data)
        report = split_pdf.split(pdf, out)
        return report, {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json")}


FIELDS = ("name", "level", "school", "classes", "castingTime", "range", "components", "material", "duration", "ritual", "higherLevel", "cantripUpgrade")


@NEEDS
class Pages(unittest.TestCase):
    maxDiff = None

    def whole(self, data, want, **change):
        report, files = read(data)
        got = [r["record"] for r in files.get("spell", [])]
        self.assertEqual([r["name"] for r in got], [s["name"] for s in want])
        for r, s in zip(got, want):
            s = {**s, **change.get(s["name"].split()[0].lower(), {})}
            self.assertEqual({k: r[k] for k in FIELDS}, {k: s[k] for k in FIELDS})
            self.assertEqual(r["text"], text_of(s))
            self.assertEqual(r["concentration"], "Concentration" in s["duration"])
        return report, files

    def test_the_2014_manner_in_two_columns(self):
        p = Press(cols=2, size=9.5, indent=9, footer="#", title="Lamps")
        p.head("Spells", 24)
        for s in ALL + [{**s, "name": f"Greater {s['name']}"} for s in ALL]:
            set_spell(p, s)
        report, files = self.whole(p.done(), ALL + [{**s, "name": f"Greater {s['name']}"} for s in ALL])
        self.assertIn("10 spells", report["say"])
        # Nothing of a spell is listed beside it.
        self.assertNotIn("Casting Time", json.dumps(files.get("unclassified", [])))

    def test_the_2024_manner(self):
        p = Press(cols=2, size=9.5, indent=9)
        for s in ALL:
            set_spell(p, s, "2024")
        self.whole(p.done(), ALL, weather={"castingTime": "1 action or Ritual"})

    def test_a_word_file_in_one_column(self):
        p = Press(cols=1, size=11)
        p.para("These are the spells of the lamplighters.")
        for s in ALL:
            set_spell(p, s, "caps", title=11, font=BODY, classes="last")
        self.whole(p.done(), ALL)

    def test_the_lines_in_another_order(self):
        for order in ("drct", "crtd", "rdtc"):
            with self.subTest(order):
                p = Press(cols=2, size=9.5)
                for s in ALL:
                    set_spell(p, s, order=order, dots=order == "crtd")
                self.whole(p.done(), ALL)

    def test_level_and_classes_under_the_four_lines(self):
        want = [WARD, SMOKE]
        p = Press(size=10)
        for s in want:
            set_spell(p, s, classes="under", order="tcrd")
        self.whole(p.done(), want)

    def test_level_and_school_with_labels_of_their_own(self):
        want = [WARD, SHAPES, SMOKE]
        p = Press(size=10)
        for s in want:
            set_spell(p, s, "labels")
        self.whole(p.done(), want)

    def test_one_type_for_everything(self):
        p = Press(size=11)
        want = [WARD, PEBBLE, SMOKE]
        for s in want:
            p.y -= 14
            p.words([(s["name"], BODY)])
            set_spell_plain(p, s)
        self.whole(p.done(), want)

    def test_no_colons_after_the_labels(self):
        want = [WARD, SMOKE]
        p = Press(size=10)
        for s in want:
            set_spell(p, s, colon="")
        self.whole(p.done(), want)

    def test_a_list_of_classes_over_two_lines(self):
        wide = {**WARD, "classes": ["Bard", "Cleric", "Druid", "Paladin", "Ranger", "Sorcerer", "Warlock", "Wizard"]}
        p = Press(cols=2, size=10, indent=9)
        for s in (SMOKE, wide):
            set_spell(p, s, "2024")
        self.whole(p.done(), [SMOKE, wide])

    def test_a_table_of_dice_with_long_rows_on_strips(self):
        """What a row says over several lines stays its own, and is not taken for a note in a box."""
        rows = [("1", "The lamp goes out, and the creature that carried it cannot light another until the sun has come up again over the town."), ("2-3", "Nothing happens."),
                ("4", "The lamp burns blue. Each creature that can see it has disadvantage on the next attack roll it makes before the end of its turn.")]
        p = Press(cols=2, size=10, indent=9)
        set_spell(p, MOOD | {"text": MOOD["text"][:1]})
        p.words([("d4 Lamp", BOLD)], size=9)
        for n, (die, says) in enumerate(rows):
            p.band = n % 2 == 0
            p.words([(die, BODY), (says, BODY)], indent=26, first=-20, size=9)
            p.band = False
        p.y -= 6
        p.para(MOOD["text"][2])
        self.whole(p.done(), [MOOD | {"table": [["d4", "Lamp"], *map(list, rows)]}])

    def test_the_last_words_at_the_head_of_a_page(self):
        """The same words head several pages, as a running title does. They are the end of a spell all the same."""
        p, want = Press(size=10, page=(420, 400), edge=40), []
        for n in range(6):
            up = {**WARD, "name": f"Ward of Lamp {'ABCDEF'[n]}", "text": [LONG.strip()]}
            set_spell(p, {**up, "higherLevel": None})
            p.y = p.edge + 12.5
            p.words([("At Higher Levels.", BOTH), (WARD["higherLevel"], BODY)])
            want.append(up)
            p.next_page()
        self.whole(p.done(), want)

    def test_a_spell_over_a_page_break(self):
        long = {**WARD, "text": [LONG * 2 + MORE, *[MORE] * 14]}
        p = Press(cols=2, size=10, page=(420, 500), edge=40, indent=9, footer="#")
        for s in (SMOKE, long, PEBBLE):
            set_spell(p, s)
        report, files = self.whole(p.done(), [SMOKE, long, PEBBLE])
        first, last = files["spell"][1]["pages"]
        self.assertLess(first, last)

    def test_a_note_in_a_box_is_kept_apart(self):
        p = Press(cols=2, size=10, indent=9)
        set_spell(p, WARD)
        p.sidebar("Lamps at the Table", ["A lamplighter of ours used this ward to find a door. It was a cupboard.", "Say how many lamps there are before the dice are rolled."])
        set_spell(p, SMOKE)
        _, files = self.whole(p.done(), [WARD, SMOKE])
        self.assertIn("It was a cupboard", json.dumps(files["unclassified"]).replace("\\n", " "))

    def test_marks_that_are_drawn_and_not_written(self):
        p = Press(cols=2, size=10, indent=9)
        plain = {**SHAPES, "text": SHAPES["text"][:1]}
        set_spell(p, plain)
        for t in SHAPES["text"][1:]:
            p.words([(t[2:], BODY)], indent=14)
            lines = 1 if "window" in t or "plain" in t else 2
            p.c.circle(p.x + 6, p.y + 12 * (lines - 1) + 3, 1.6, stroke=0, fill=1)
        set_spell(p, SMOKE)
        self.whole(p.done(), [SHAPES, SMOKE])

    def test_the_first_letter_large(self):
        p = Press(size=10)
        set_spell(p, {**SMOKE, "text": []})
        size = 10 * 3 * 1.18 / 0.72
        words = ("ou become hard to see. " + SMOKE["text"][0][24:] + " Smoke follows you for the rest of the hour, and clings to all that you touch in that time, but it does no harm to it.")
        p.y -= 12
        p.c.setFont(BOLD, size)
        p.c.drawString(p.x, p.y - 0.72 * size + 9, "Y")
        p.y += 12
        p.words([(words, BODY)], indent=30)
        self.whole(p.done(), [{**SMOKE, "text": ["Y" + words]}])


def set_spell_plain(p, s):
    p.words([(level_line(s, "2014"), BODY)])
    p.words([(f"Classes: {', '.join(s['classes'])}", BODY)])
    for name, key in (("Casting Time", "castingTime"), ("Range", "range")):
        p.words([(f"{name}: {s[key]}", BODY)])
    p.words([(f"Components: {s['components']}" + (f" ({s['material']})" if s["material"] else ""), BODY)])
    p.words([(f"Duration: {s['duration']}", BODY)])
    p.y -= 8
    for t in [*s["text"], *([f"At Higher Levels. {s['higherLevel']}"] if s["higherLevel"] else []), *([s["cantripUpgrade"]] if s["cantripUpgrade"] else [])]:
        p.para(t, after=8)


def beast(p, name, ac="Armor Class 12 + the level of the spell", challenge=None, big=16, kind="Medium construct, unaligned"):
    p.head(name, big, font=SANS_B, stay=150)
    p.words([(kind, ITALIC)])
    p.y -= 5
    for t in (ac, "Hit Points 20 + 10 for each spell level above 2nd", "Speed 30 ft."):
        p.words([(t, SANS_)])
    p.table([["STR", "DEX", "CON", "INT", "WIS", "CHA"], ["14 (+2)", "10 (+0)", "14 (+2)", "3 (-4)", "10 (+0)", "5 (-3)"]], at=(0, 38, 76, 114, 152, 190))
    p.words([("Languages understands the words you speak", SANS_)])
    if challenge:
        p.words([(f"Challenge {challenge}", SANS_)])
    p.y -= 5
    p.words([("Wick.", BOTH), ("The lamp sheds bright light in a 20-foot radius.", SANS_)])
    p.head("Actions", 12, font=SANS_B)
    p.words([("Hot Oil.", BOTH), ("Melee Weapon Attack: your spell attack modifier to hit, reach 5 ft., one target. Hit: 1d8 + 2 fire damage.", SANS_)])


@NEEDS
class Drawn(unittest.TestCase):
    def test_a_table_in_two_halves_with_drawn_cells_is_one_table_of_its_spell(self):
        from tests.test_pdf_looks import shaded
        p, rows = Press(cols=2, size=9.5), [["d8", "Mood"], *([str(i), w] for i, w in enumerate("Glad Grim Calm Homesick Proud Shy Loud Sleepy".split(), 1))]
        whole = {**MOOD, "table": rows}
        set_spell(p, {**whole, "text": whole["text"][:1]})
        at = p.y
        shaded(p, [rows[0], *rows[1:5]], (24, 80))
        p.y = at
        shaded(p, [rows[0], *rows[5:]], (24, 80), x=113)
        p.y -= 4
        p.para(whole["text"][2])
        set_spell(p, SMOKE)
        _, files = read(p.done())
        self.assertEqual([(s["title"], s["record"]["text"]) for s in files["spell"]], [(s["name"], text_of(s)) for s in (whole, SMOKE)])

    def test_the_part_on_higher_slots_keeps_the_name_the_page_gives_it(self):
        for way, words in (("2024", "Using a Higher-Level Spell Slot. When"), ("2014", "At Higher Levels. When")):
            p = Press(cols=2, size=9.5)
            set_spell(p, WARD, way)
            _, files = read(p.done())
            self.assertIn(words, files["spell"][0]["text"])
            self.assertEqual(files["spell"][0]["record"]["higherLevel"], WARD["higherLevel"])


SANS_, SANS_B = "Helvetica", "Helvetica-Bold"
CALL = spell("Call the Lamp", 2, "Conjuration", ["You call a spirit of light into an open space. It uses the Walking Lamp stat block, and it goes when the spell ends."], duration="Concentration, up to 1 hour",
             higher="When you cast this spell using a spell slot of 3rd level or higher, use the higher level wherever the spell's level is in the stat block.")


@NEEDS
class StatBlocks(unittest.TestCase):
    def test_a_book_of_classes_spells_and_creatures_keeps_all_three(self):
        from tests.test_pdf_looks import whole
        p = Press(cols=2, size=10)
        p.head("Classes", 30, wide=True)
        whole(p)
        p.next_page()
        p.head("Spells", 30, wide=True)
        set_spell(p, CALL)
        beast(p, "Walking Lamp")
        set_spell(p, SMOKE)
        p.next_page()
        p.head("Creatures", 30, wide=True)
        beast(p, "Salt Hound", ac="Armor Class 13", challenge="1 (200 XP)", kind="Medium beast, unaligned")
        beast(p, "Tar Hen", ac="Armor Class 11", challenge="1/4 (50 XP)", kind="Small beast, unaligned")
        report, files = read(p.done())
        self.assertEqual([c["title"] for c in files["class"]], ["Mariner"])
        self.assertEqual({(s["name"], s["class"]) for s in files["subclasses"]}, {("Path of the Kiln", "mariner"), ("Path of the Reed", "mariner")})
        self.assertEqual([s["title"] for s in files["spell"]], ["Call the Lamp", "Smoke Between"])
        self.assertEqual([(m["title"], m["record"]["ac"], m["record"]["crText"]) for m in files["monster"]], [("Salt Hound", 13, "1"), ("Tar Hen", 11, "1/4")])
        self.assertIn("2 monsters", report["say"])

    def test_a_block_belongs_to_the_spell_that_names_it(self):
        """It stands after the next spell, and is still the first one's."""
        p = Press(cols=2, size=9.5, indent=9)
        set_spell(p, CALL)
        set_spell(p, SMOKE)
        p.next_col()
        beast(p, "Walking Lamp")
        p.next_page()
        set_spell(p, WARD)
        _, files = read(p.done())
        self.assertNotIn("monster", files)
        rows = files["spell"]
        self.assertEqual([r["title"] for r in rows], ["Call the Lamp", "Smoke Between", "Lantern Ward"])
        block = rows[0]["statBlocks"][0]
        self.assertEqual(block["title"], "Walking Lamp")
        for t in ("Armor Class 12 + the level of the spell", "| 14 (+2) | 10 (+0) | 14 (+2) | 3 (-4) | 10 (+0) | 5 (-3) |", "**Wick.** The lamp sheds", "**Hot Oil.** Melee Weapon Attack", "1d8 + 2 fire damage."):
            self.assertIn(t, block["text"])
        record = rows[0]["record"]
        self.assertEqual(record["text"], f"{CALL['text'][0]}\n\n{block['text']}")
        self.assertEqual(record["higherLevel"], CALL["higherLevel"])
        self.assertEqual([r["record"]["text"] for r in rows[1:]], [text_of(SMOKE), text_of(WARD)])

    def test_the_scores_of_a_2024_block(self):
        p = Press(size=10)
        set_spell(p, CALL, "2024")
        p.head("Walking Lamp", 16, font=SANS_B, stay=150)
        p.words([("Medium Construct, Unaligned", ITALIC)])
        for t in ("AC 12 + the spell's level", "HP 20 + 10 for each spell level above 2", "Speed 30 ft.", "Str 14 +2 +2 Dex 10 +0 +0 Con 14 +2 +2", "Int 3 -4 -4 Wis 10 +0 +0 Cha 5 -3 -3",
                  "Immunities Poison; Charmed", "Senses Passive Perception 10", "CR None (XP 0; PB equals your Proficiency Bonus)"):
            p.words([(t, BODY)])
        p.head("Actions", 12, font=SANS_B)
        p.words([("Hot Oil.", BOTH), ("Melee Attack Roll: Bonus equals your spell attack modifier, reach 5 ft. Hit: 1d8 plus the spell's level Fire damage.", BODY)])
        set_spell(p, SMOKE, "2024", title=16)
        _, files = read(p.done())
        self.assertNotIn("monster", files)
        self.assertEqual([r["title"] for r in files["spell"]], ["Call the Lamp", "Smoke Between"])
        block = files["spell"][0]["statBlocks"][0]["text"].split("\n\n")
        self.assertEqual(block[5:9], ["|  | STR | DEX | CON | INT | WIS | CHA |\n|---|---|---|---|---|---|---|\n| Score | 14 | 10 | 14 | 3 | 10 | 5 |\n| Mod | +2 | +0 | +2 | -4 | +0 | -3 |\n| Save | +2 | +0 | +2 | -4 | +0 | -3 |",
                                       "Immunities Poison; Charmed", "Senses Passive Perception 10", "CR None (XP 0; PB equals your Proficiency Bonus)"])

    def test_a_block_that_stands_alone_is_a_monster(self):
        p = Press(size=10)
        set_spell(p, SMOKE, title=16)
        p.next_page()
        beast(p, "Lamp Eater", ac="Armor Class 13", challenge="1 (200 XP)")
        _, files = read(p.done())
        self.assertEqual([m["title"] for m in files["monster"]], ["Lamp Eater"])
        self.assertEqual([r["record"]["text"] for r in files["spell"]], [text_of(SMOKE)])


def lamps(s, name):
    return {**s, "name": name}


@NEEDS
class WhatIsLeft(unittest.TestCase):
    """Nothing but the spells is taken out of the other lists."""

    def test_a_line_of_an_item_that_a_spell_has_too(self):
        same = "until the corners of the room are dark, and stays so"
        p = Press(size=10)
        set_spell(p, {**WARD, "text": ["You draw a slow breath, and the lantern light within range bends toward you", same, MORE]})
        words = ["The lamp holds nine charges, and gives a warm light to those who hold it by the handle.", same, "It regains them all when the sun comes up over the town."]
        p.head("On the Same Page", 13)
        for t in words:
            p.words([(t, BODY)])
        for _ in range(4):
            p.next_page()
        p.head("Lamp of Nine", 13)
        for t in words:
            p.words([(t, BODY)])
        _, files = read(p.done())
        rows = [r for k, part in files.items() if k not in ("spell", "_report") for r in part]
        for page in (1, 5):
            mine = [" ".join(r["text"].split()) for r in rows if r["page"] == page and "nine charges" in r["text"]]
            self.assertEqual([t[-len(" ".join(words)):] for t in mine], [" ".join(words)])
        self.assertNotIn("Casting Time", json.dumps(rows))

    def test_a_monster_whose_name_lies_in_the_words_of_a_spell(self):
        """"Ant" is in "can't", and a wolf may be spoken of in passing."""
        soft = {**SMOKE, "text": ["You walk as quietly as a wolf in snow, and you can't be heard."]}
        for name in ("Ant", "Wolf"):
            p = Press(size=10)
            set_spell(p, soft, title=16)
            p.next_page()
            beast(p, name, ac="Armor Class 13", challenge="1/4 (50 XP)")
            _, files = read(p.done())
            self.assertEqual([m["title"] for m in files["monster"]], [name])
            self.assertEqual([r["record"]["text"] for r in files["spell"]], [text_of(soft)])

    def test_a_monster_that_a_spell_borrows_stays_a_monster(self):
        call = {**CALL, "text": ["You call a wolf out of the lamplight. It uses the Wolf stat block."]}
        p = Press(size=10)
        set_spell(p, call, title=16)
        p.next_page()
        beast(p, "Wolf", ac="Armor Class 13", challenge="1/4 (50 XP)")
        _, files = read(p.done())
        self.assertEqual([m["title"] for m in files["monster"]], ["Wolf"])
        self.assertNotIn("statBlocks", files["spell"][0])

    def test_a_block_of_more_than_one_size(self):
        p = Press(size=10)
        set_spell(p, CALL)
        beast(p, "Walking Lamp", kind="Huge or Smaller Construct, Unaligned")
        _, files = read(p.done())
        self.assertEqual([b["title"] for b in files["spell"][0]["statBlocks"]], ["Walking Lamp"])


def card(p, s, rows):
    """Each row of labels over its words."""
    p.head(s["name"], 14, stay=200)
    for row in rows:
        for font, size, down, words in ((BOLD, 8, 14, [a for a, _ in row]), (BODY, 10, 11, [b for _, b in row])):
            p.y -= down
            p.c.setFont(font, size)
            for n, t in enumerate(words):
                p.c.drawString(p.x + n * p.width / len(row), p.y, t)
    p.y -= 6


@NEEDS
class OtherHeads(Pages):
    """What stands over the text of a spell, set in ways that once went wrong."""

    # The tests of Pages are not run twice.
    for _name in [n for n in dir(Pages) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def test_the_last_label_fills_its_line(self):
        full = ["Bard", "Cleric", "Druid", "Sorcerer", "Warlock", "Wizard"]
        want = [{**s, "classes": full} for s in (SMOKE, lamps(WARD, "Old Ward"), lamps(SMOKE, "New Smoke"))]
        for size, gap in ((10, 0), (10.5, 0), (10.5, 3), (11, 0), (11, 3)):
            with self.subTest(size=size, gap=gap):
                p = Press(cols=2, size=size)
                for s in want:
                    p.head(s["name"], 14, stay=250)
                    p.words([(level_line(s, "2014"), ITALIC)])
                    four(p, s)
                    p.words([("Classes:", BOLD), (", ".join(full), BODY)])
                    p.y -= gap
                    tale(p, s)
                self.whole(p.done(), want)

    def test_the_duration_is_last_and_fills_its_line(self):
        want = [{**lamps(s, f"{n} {s['name']}"), "duration": "Concentration, up to 1 minute", "classes": []} for n in ("Old", "New") for s in (SMOKE, WARD)]
        for size in (9.5, 10):
            with self.subTest(size=size):
                p = Press(cols=3, size=size, gutter=18, edge=40)
                for s in want:
                    p.head(s["name"], 13, stay=200)
                    p.words([(level_line(s, "2014"), ITALIC)])
                    four(p, s)
                    tale(p, s)
                self.whole(p.done(), want)

    def test_labels_of_the_books_own_among_the_others(self):
        p, want = Press(size=10), [WARD, SMOKE]
        for s in want:
            p.head(s["name"], 13)
            p.words([(level_line(s, "2014"), ITALIC)])
            for name, value in (("Casting Time", s["castingTime"]), ("Range", s["range"]), ("Target", "One surface"), ("Components", asks(s)), ("Duration", s["duration"]),
                                ("Saving Throw", "Wisdom"), ("Classes", ", ".join(s["classes"]))):
                p.words([(f"{name}:", BOLD), (value, BODY)])
            p.y -= 5
            tale(p, s)
        own = "**Target:** One surface\n\n**Saving Throw:** Wisdom"
        self.whole(p.done(), [{**s, "text": [own, *s["text"]]} for s in want])

    def test_all_four_in_one_running_line(self):
        for mark in (";", ",", " |"):
            with self.subTest(mark):
                p, want = Press(size=11), [WARD, SMOKE]
                for s in want:
                    p.head(s["name"], 13)
                    p.words([(level_line(s, "2014"), BODY)])
                    p.words([(f"{mark} ".join((f"Casting Time: {s['castingTime']}", f"Range: {s['range']}", f"Components: {asks(s)}", f"Duration: {s['duration']}")), BODY)])
                    p.words([(f"Classes: {', '.join(s['classes'])}", BODY)])
                    p.y -= 5
                    tale(p, s)
                self.whole(p.done(), want)

    def test_a_card_with_its_labels_over_the_words(self):
        p, want = Press(cols=2, size=10), [{**SMOKE, "classes": ["Cleric", "Wizard"]}, {**WARD, "components": "V, S", "material": None, "duration": "10 minutes", "classes": ["Druid"]}]
        for s in want:
            card(p, s, [])
            p.words([(level_line(s, "2014"), ITALIC)])
            for pair in ((("CASTING TIME", s["castingTime"]), ("RANGE", s["range"])), (("COMPONENTS", s["components"]), ("DURATION", s["duration"]))):
                for font, size, down, words in ((BOLD, 7.5, 12, [a for a, _ in pair]), (BODY, 10, 10.5, [b for _, b in pair])):
                    p.y -= down
                    p.c.setFont(font, size)
                    for n, t in enumerate(words):
                        p.c.drawString(p.x + n * p.width / 2, p.y, t)
            p.y -= 6
            tale(p, s)
            p.words([(", ".join(s["classes"]), BODY)])
        self.whole(p.done(), want)

    def test_a_page_of_the_web_with_level_and_school_over_their_words(self):
        p, want = Press(size=11), [lamps(WARD, "Old Ward") | {"higherLevel": None, "material": "a wick"}, SMOKE, SHAPES]
        for s in want:
            card(p, s, [[("LEVEL", nth(s["level"])), ("CASTING TIME", s["castingTime"]), ("RANGE/AREA", s["range"]), ("COMPONENTS", s["components"] + (" *" if s["material"] else ""))],
                        [("DURATION", s["duration"].replace("Concentration, up", "Up")), ("SCHOOL", s["school"]), ("ATTACK/SAVE", "WIS Save"), ("DAMAGE/EFFECT", "Darkness")]])
            tale(p, s)
            if s["material"]:
                p.para(f"* - ({s['material']})")
            p.words([("Available For:", BOLD), (", ".join(s["classes"]), BODY)])
        own = "**ATTACK/SAVE:** WIS Save\n\n**DAMAGE/EFFECT:** Darkness"
        self.whole(p.done(), [{**s, "duration": s["duration"].replace("Concentration, up", "Up"), "text": [own, *s["text"]]} for s in want])

    def test_a_table_of_spells_is_no_card(self):
        p = Press(size=10)
        p.head("Spells of the Lamp", 16)
        p.table([["Level", "School", "Casting Time", "Range"], ["1st", "Illusion", "1 action", "Self"], ["3rd", "Abjuration", "1 action", "60 feet"], ["2nd", "Illusion", "1 minute", "Touch"]], at=(0, 90, 200, 320))
        _, files = read(p.done())
        self.assertFalse([r for r in files.get("spell", []) if r.get("record")])

    def test_a_line_of_flavour_over_the_level_or_under_it(self):
        for over in (True, False):
            with self.subTest(over=over):
                p, want = Press(cols=2, size=10), [WARD, SMOKE]
                for s in want:
                    p.head(s["name"], 13, stay=150)
                    lines = ["A song heard under the stairs", level_line(s, "2014")]
                    for t in lines if over else lines[::-1]:
                        p.words([(t, ITALIC)])
                    p.words([("Classes:", BOLD), (", ".join(s["classes"]), BODY)])
                    four(p, s)
                    p.y -= 5
                    tale(p, s)
                _, files = self.whole(p.done(), want)
                self.assertEqual([r["flavour"] for r in files["spell"]], ["A song heard under the stairs"] * 2)

    def test_a_table_of_two_columns_without_colons(self):
        p, want = Press(size=11), [WARD, SMOKE]
        for s in want:
            p.head(s["name"], 14)
            p.words([(level_line(s, "2014"), ITALIC)])
            for name, value in (("Casting Time", s["castingTime"]), ("Range", s["range"]), ("Components", asks(s)), ("Duration", s["duration"]), ("Classes", ", ".join(s["classes"]))):
                p.y -= 16
                p.c.setFont(BOLD, 11)
                p.c.drawString(p.x + 4, p.y, name)
                p.c.setFont(BODY, 11)
                p.c.drawString(p.x + 120, p.y, value)
            p.y -= 6
            tale(p, s)
        self.whole(p.done(), want)

    def test_the_letters_of_the_alphabet_over_the_spells(self):
        p, want = Press(cols=2, size=10), [CALL, WARD, SMOKE]
        for s in want:
            p.head(s["name"][0], 20)
            set_spell(p, s)
        self.whole(p.done(), want)

    def test_a_hyphen_that_belongs_to_the_word(self):
        p = Press(size=10)
        set_spell(p, {**SMOKE, "text": []})
        for t in ("The smoke thins to one-", "quarter of itself, and shows a long-", "dead lamplighter on a 10-foot-by-", "20-foot floor under a 40-foot-", "high tower. Those who re-", "member him nod."):
            p.words([(t, BODY)])
        self.whole(p.done(), [{**SMOKE, "text": ["The smoke thins to one-quarter of itself, and shows a long-dead lamplighter on a 10-foot-by-20-foot floor under a 40-foot-high tower. Those who remember him nod."]}])


def asks(s):
    return s["components"] + (f" ({s['material']})" if s["material"] else "")


def four(p, s):
    for name, value in (("Casting Time", s["castingTime"]), ("Range", s["range"]), ("Components", asks(s)), ("Duration", s["duration"])):
        p.words([(f"{name}:", BOLD), (value, BODY)])


def tale(p, s):
    for t in s["text"]:
        p.para(t)
    if s["higherLevel"]:
        p.words([("At Higher Levels.", BOTH), (s["higherLevel"], BODY)])
        p.y -= 4


def set_under_chapter(p, s, mark=" - ", label=None, size=11, tint=False):
    """A spell whose level stands nowhere but in the title of its chapter: one line with name, school and classes, then the four lines."""
    label = label or ITALIC
    who = [c + "s" for c in s["classes"]]
    p.words([(f"{s['name']}{mark}{s['school']} ({', '.join(who)})", label)], size=size)
    for name, value in (("Casting Time", s["castingTime"]), ("Range", s["range"]), ("Components", s["components"] + (f" ({s['material']})" if s["material"] else "")), ("Duration", s["duration"])):
        p.words([(f"{name}: {value}", label)], indent=30, size=size)
    p.band = tint                           # paper of another colour behind each paragraph of the text, as a word processor shades it
    for t in s["text"]:
        p.para(t, after=9 if tint else 4)
    up = s["higherLevel"] or s["cantripUpgrade"]
    if up:
        p.para(("At Higher Levels. " if s["higherLevel"] else "") + up)
    p.band = False
    p.y -= 14


@NEEDS
class LevelOverTheChapter(unittest.TestCase):
    """LIB-41: the level of a spell stands only in the title of the chapter it is in."""
    maxDiff = None
    FLAT = [s for s in ALL if not s["table"] and not any(t.startswith("- ") for t in s["text"])]

    def book(self, chapters=(("Cantrips", 0), ("1st Level", 1), ("2nd Level", 2), ("3rd Level", 3)), **how):
        p = Press(cols=1, size=9.5, font=ITALIC)
        want = []
        for title, level in chapters:
            p.head(title, 30, font=BODY, before=30, after=16)
            for s in self.FLAT:
                mine = {**s, "name": f"{s['name']} {'of the ' + nth(level).capitalize() if level else 'Minor'}", "level": level}
                mine["cantripUpgrade" if level else "higherLevel"] = None
                set_under_chapter(p, mine, **how)
                want.append(mine)
        return p.done(), want

    def test_each_spell_has_the_level_of_its_chapter(self):
        data, want = self.book()
        report, files = read(data)
        got = files.get("spell", [])
        self.assertEqual([(r["record"]["name"], r["record"]["level"], r["record"]["school"]) for r in got], [(s["name"], s["level"], s["school"]) for s in want])
        for r, s in zip(got, want):
            self.assertEqual(r["record"]["classes"], [c if c in ("Cleric", "Wizard", "Druid", "Bard") else c + "s" for c in s["classes"]])
            self.assertEqual(r["record"]["castingTime"], s["castingTime"])
            self.assertTrue(r["record"]["text"].startswith(s["text"][0][:40]), r["record"]["text"][:60])
        # The title of a chapter is no spell and no subclass, and no spell holds the next chapter's title.
        self.assertFalse(files.get("subclasses"))
        self.assertNotIn("Level", " ".join(r["title"] for r in got if "of the" not in r["title"]))
        self.assertFalse([r["title"] for r in got if re.search(r"\b\d(?:st|nd|rd|th) Level$", r["record"]["text"].strip())])
        self.assertIn(f"{len(want)} spells", report["say"])

    def test_the_text_on_tinted_paper_is_the_spells_own(self):
        data, want = self.book(tint=True)
        _, files = read(data)
        got = files.get("spell", [])
        self.assertEqual([r["record"]["name"] for r in got], [s["name"] for s in want])
        for r, s in zip(got, want):
            self.assertEqual(r["record"]["text"], "\n\n".join(s["text"]))
            self.assertEqual(r["record"]["higherLevel"], s["higherLevel"])
            self.assertEqual(r["missing"], [])

    def test_a_name_that_begins_with_a_mark(self):
        p = Press(cols=1, size=9.5, font=ITALIC)
        p.head("2nd Level", 30, font=BODY)
        set_under_chapter(p, {**SMOKE, "name": "'Ard Luck"})
        set_under_chapter(p, WARD)
        _, files = read(p.done())
        self.assertEqual([(r["title"], r["record"]["level"]) for r in files.get("spell", [])], [("'Ard Luck", 2), ("Lantern Ward", 2)])

    def test_the_list_of_those_who_cast_it_runs_on_into_a_second_line(self):
        p = Press(cols=1, size=9.5, font=ITALIC)
        p.head("2nd Level", 30, font=BODY)
        p.words([("Smoke Between - Illusion (Bards, Kiln Clerics, Druids,", ITALIC)], size=11)
        p.words([("Rangers, Weir Wardens [Only By Night], Wizards)", ITALIC)], size=11)
        for line in ("Casting Time: 1 action", "Range: Self", "Components: V, S", "Duration: 1 minute"):
            p.words([(line, ITALIC)], indent=30, size=11)
        p.para(SMOKE["text"][0])
        set_under_chapter(p, WARD)
        _, files = read(p.done())
        got = files["spell"][0]
        self.assertEqual((got["title"], got["record"]["level"], got["record"]["text"]), ("Smoke Between", 2, SMOKE["text"][0]))
        self.assertEqual(got["record"]["classes"], ["Bard", "Kiln Clerics", "Druid", "Ranger", "Weir Wardens [Only By Night]", "Wizard"])
        self.assertEqual(files["spell"][1]["title"], "Lantern Ward")

    def test_a_label_printed_twice_by_a_slip(self):
        """"Duration: V, S" over "Duration: 1 minute": the first is the components."""
        p = Press(cols=1, size=9.5, font=ITALIC)
        p.head("2nd Level", 30, font=BODY)
        p.words([("Smoke Between - Illusion (Wizards)", ITALIC)], size=11)
        for line in ("Casting Time: 1 action", "Range: Self", "Duration: V, S", "Duration: 1 minute"):
            p.words([(line, ITALIC)], indent=30, size=11)
        p.para(SMOKE["text"][0])
        set_under_chapter(p, WARD)
        _, files = read(p.done())
        got = files["spell"][0]["record"]
        self.assertEqual((got["components"], got["duration"], got["text"]), ("V, S", "1 minute", SMOKE["text"][0]))

    def test_other_words_for_the_chapters(self):
        for chapters in ((("Cantrips (0 Level)", 0), ("Level 1 Spells", 1), ("Level 2 Spells", 2)), (("First-Level Spells", 1), ("Second-Level Spells", 2)), (("Spells of 4th Level", 4), ("Spells of 5th Level", 5))):
            data, want = self.book(chapters, mark=" \u2013 ")
            _, files = read(data)
            self.assertEqual([(r["record"]["name"], r["record"]["level"]) for r in files.get("spell", [])], [(s["name"], s["level"]) for s in want], chapters)

    def test_no_chapter_says_a_level_and_there_is_no_spell(self):
        """A school and four lines under a title that names no level: nothing says which level it is, so nothing is made up."""
        data, _ = self.book((("Powers of the Lamp", 0), ("Greater Powers", 1)))
        _, files = read(data)
        self.assertFalse(files.get("spell"))

    def test_a_level_in_a_sentence_is_no_chapter(self):
        p = Press(cols=1, size=9.5, font=ITALIC)
        p.head("Powers of the Lamp", 30, font=BODY)
        p.para("A lamplighter of 3rd level learns the powers below, and those who know 2nd level spells may trade one of them.")
        for s in self.FLAT:
            set_under_chapter(p, s)
        _, files = read(p.done())
        self.assertFalse(files.get("spell"))


@NEEDS
class AboveNinth(unittest.TestCase):
    """LIB-47: a book for play past 20th level has spells of 10th level and higher."""
    def test_spells_of_tenth_and_eleventh_level(self):
        p = Press(cols=2, size=9.5, indent=9)
        p.head("Greater Magic", 24)
        want = [{**s, "level": level, "name": f"{s['name']} {word}"} for level, word in ((10, "Unbound"), (11, "Eternal")) for s in (WARD, SMOKE, SHAPES)]
        for s in want:
            set_spell(p, s)
        _, files = read(p.done())
        got = [r["record"] for r in files.get("spell", [])]
        self.assertEqual([(r["name"], r["level"], r["school"]) for r in got], [(s["name"], s["level"], s["school"]) for s in want])
        self.assertTrue(files["spell"][0]["text"].startswith("10th-level abjuration"), files["spell"][0]["text"][:40])
        self.assertTrue(got[0]["higherLevel"])
        self.assertFalse(files.get("subclasses"))

    def test_a_feature_of_a_high_level_is_no_spell(self):
        p = Press(size=10)
        for name, line in (("Reed Step", "14th-level Lamplighter feature"), ("Mud Hands", "18th-level technique")):
            p.head(name, 13)
            p.words([(line, ITALIC)])
            for label, value in (("Casting Time", "1 action"), ("Range", "30 feet"), ("Components", "V"), ("Duration", "1 round")):
                p.words([(f"{label}:", BOLD), (value, BODY)])
            p.para(LONG)
        _, files = read(p.done())
        self.assertFalse([r for r in files.get("spell", []) if r.get("record")])


@NEEDS
class NoSpells(unittest.TestCase):
    def test_a_list_of_names_is_no_spell(self):
        p = Press(cols=2, size=10)
        p.head("Spells by Level", 20)
        for level in ("Cantrips", "1st Level", "2nd Level"):
            p.head(level, 12)
            for s in ALL:
                p.words([(s["name"], BODY)])
        p.next_page()
        p.table([["Spell", "Casting Time", "Range"], ["Lantern Ward", "1 action", "60 feet"], ["Pebble Dart", "1 action", "60 feet"]], at=(0, 90, 170))
        p.next_page()
        set_spell(p, SMOKE)
        _, files = read(p.done())
        self.assertEqual([r["title"] for r in files["spell"]], ["Smoke Between"])

    def test_a_power_with_no_level_is_no_spell(self):
        p = Press(size=10)
        p.head("Mind Lamp", 13)
        p.words([("Lamplighter Power", ITALIC)])
        for name, value in (("Casting Time", "1 action"), ("Range", "30 feet"), ("Duration", "1 round")):
            p.words([(f"{name}:", BOLD), (value, BODY)])
        p.para(LONG)
        _, files = read(p.done())
        self.assertFalse([r for r in files.get("spell", []) if r.get("record")])

    def test_a_power_with_a_level_is_no_spell(self):
        """Only a spell has components."""
        p = Press(cols=2, size=10)
        for name, line in (("Reed Step", "1st-level technique"), ("Mud Hands", "5th-level discipline"), ("Low Tide", "2nd-level invocation"), ("Lamp Trade", "3rd-level lampmancy")):
            p.head(name, 13)
            p.words([(line, ITALIC)])
            for label, value in (("Casting Time", "1 action"), ("Range", "30 feet"), ("Duration", "1 round")):
                p.words([(f"{label}:", BOLD), (value, BODY)])
            p.para(LONG)
        _, files = read(p.done())
        self.assertFalse([r for r in files.get("spell", []) if r.get("record")])

    def test_a_chapter_that_explains_the_lines_is_no_spell(self):
        p = Press(size=10)
        p.head("An Example", 13)
        p.words([("3rd-level evocation", ITALIC)])
        for label, value in (("Casting Time", "how long you need"), ("Range", "how far it goes"), ("Components", "what you hold"), ("Duration", "how long it lasts")):
            p.words([(f"{label}:", BOLD), (value, BODY)])
        p.para(LONG)
        _, files = read(p.done())
        self.assertFalse([r for r in files.get("spell", []) if r.get("record")])

    def test_a_school_of_the_books_own_is_a_guess(self):
        p = Press(size=10)
        set_spell(p, {**SMOKE, "school": "Lampmancy"})
        set_spell(p, WARD)
        _, files = read(p.done())
        self.assertEqual([(r["title"], r["record"]["school"]) for r in files["spell"]], [("Smoke Between", None), ("Lantern Ward", "Abjuration")])
        self.assertLess(files["spell"][0]["confidence"], 0.6)
        self.assertIn("Lampmancy".lower(), files["spell"][0]["note"].lower())


class OneLine(unittest.TestCase):
    def test_level_and_school_in_any_order_and_spelling(self):
        import pdf_spells
        for line, want in {
            "3rd-level evocation": (3, "evocation"), "3rd Level Evocation": (3, "evocation"), "Level 3 Evocation (Bard, Wizard)": (3, "evocation"), "Evocation, 3rd level": (3, "evocation"),
            "Third-level evocation spell": (3, "evocation"), "evocation cantrip": (0, "evocation"), "Cantrip (Evocation)": (0, "evocation"), "Cantrip, evocation": (0, "evocation"),
            "4th Level transmutaton": (4, "transmutation"), "2nd-level illusion (ritual)": (2, "illusion"), "*1st-level abjuration*": (1, "abjuration"), "5th-level lampmancy": (5, None),
            "10th-level abjuration": (10, "abjuration"), "Level 11 Evocation (Wizard)": (11, "evocation"), "12th-level evocation": (12, "evocation"),
        }.items():
            head = pdf_spells.head_of(line)
            self.assertEqual((head["level"], head["school"]), want, line)
        self.assertEqual(pdf_spells.head_of("Level 3 Evocation (Bard, Lampwright)")["classes"], ["Bard", "Lampwright"])
        self.assertEqual(pdf_spells.head_of("5th-level conjuration (lampcraft, ritual)"), {
            "level": 5, "school": "conjuration", "classes": [], "tags": ["lampcraft"], "ritual": True, "odd": None})
        for line in ("At 3rd level, you learn an evocation", "3rd-level spell slot", "Evocation", "3rd-level Lamplighter feature", "You cast an evocation cantrip at the lamp",
                     "1st Level", "2nd-level invocation", "2nd-level convocation", "4th-level domain", "3rd-level maneuver", "Level 2 Dungeon", "School of Evocation", "Lamplighter Power", "12th-level lampmancy", "21st-level evocation", "14th-level evokation"):
            self.assertIsNone(pdf_spells.head_of(line), line)


if __name__ == "__main__":
    unittest.main()
