"""A character out of words: homemade sheets, notes, stat blocks and stories, all invented.

The reader is app/core/sheetwords.js. HELD_OUT in tests/_sheet_words_heldout.py was written before it.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._harness import ROOT
from tests._sheet_words_heldout import HELD_OUT, SECOND, THIRD
import handin

NODE = r"""
import { readFileSync } from 'node:fs';
const { readSheet } = await import('./app/core/sheetread.js');
const pack = (n) => JSON.parse(readFileSync(`./app/data/compendium/${n}.json`, 'utf8'));
const eq = pack('equipment');
const { pages, homebrew } = JSON.parse(readFileSync(0, 'utf8'));
const lists = { classes: pack('classes'), species: pack('species'), backgrounds: [...pack('backgrounds'), ...(homebrew?.backgrounds || [])], spells: pack('spells'),
  items: [...eq.weapons, ...eq.armor, ...eq.gear, ...pack('magic-items')], homebrew: [] };
readSheet({ text: 'Warm' }, lists);
console.log(JSON.stringify(pages.map((page) => {
  const t = performance.now();
  const read = readSheet(typeof page === 'string' ? { text: page } : page, lists);
  return { ...read, ms: performance.now() - t, items: Object.fromEntries([...read.items.map((i) => [i.item.name, i.qty]), ...read.loose.map((i) => [i.name, i.qty])]) };
})));
"""


def read(pages, homebrew=None):
    done = subprocess.run(["node", "--input-type=module", "-e", NODE], cwd=ROOT, input=json.dumps({"pages": pages, "homebrew": homebrew}),
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr[-3000:])
    return json.loads(done.stdout)


def judge(got, want):
    """[(fact, right?, what came)], one for each thing that is asked of a text."""
    out = []
    for k, v in want.get("sure", {}).items():
        if k == "classes":
            came = [(c["class"], c["level"]) for c in got["classes"]] if "level" not in got["missing"] else "level not known"
        elif k == "subclass":
            came = v if v in [c["subclass"] for c in got["classes"]] else [c["subclass"] for c in got["classes"]]
        elif k in ("hp", "ac", "speed"):
            came = got["said"].get(k)
        elif k in ("skills", "expertise", "spells"):
            came, v = sorted(got[k]), sorted(v)
        elif k == "items":
            came = {n: got["items"].get(n) for n in v}
        else:
            came = got[k]
        out.append((k, came == v, came))
    for k, v in want.get("ask", {}).items():
        rows = got["likely"].get(k) or [{}]
        rows = rows if isinstance(rows, list) else [rows]
        field = {"classes": "class"}.get(k, k)
        good = rows[0].get("value") == v and bool(rows[0].get("quote")) and field in got["missing"]
        out.append((f"ask {k}", good, [got[k], rows]))
    for k, v in want.get("never", {}).items():
        came = [c["class"] for c in got["classes"]] if k == "classes" else [got[k]] if isinstance(got[k], (str, type(None))) else got[k]
        likely = [r["value"] for r in got["likely"].get(k) or []] if k in ("classes", "species", "background", "name") else []
        out.append((f"never {k}", not set(v) & {*came, *likely[:1]}, [came, likely]))
    for v in want.get("story", []):
        out.append(("story", v in " ".join(got["story"].split()), got["story"][:200]))
    for v in want.get("missing", []):
        out.append((f"asks {v}", v in got["missing"], got["missing"]))
    for v in want.get("strange", []):
        out.append(("not known", v in got["strange"], got["strange"]))
    return out


def score(cases, show=True):
    right = total = whole = 0
    for (title, _, want), got in zip(cases, read([c[1] for c in cases])):
        rows = judge(got, want)
        good = sum(r[1] for r in rows)
        right, total, whole = right + good, total + len(rows), whole + (good == len(rows))
        if show and good < len(rows):
            print(f"{title}: {good}/{len(rows)}")
            for r in rows:
                if not r[1]:
                    print("   ", r[0], "->", r[2])
    return right, total, whole


def six(*n):
    return dict(zip(("str", "dex", "con", "int", "wis", "cha"), n))


KNOWN = [
    ("a table with its labels in one row", """Class   Level   Species   Background
Monk    6       Human     Sage

STR   DEX   CON   INT   WIS   CHA
12    18    14    10    16    8
+1    +4    +2    +0    +3    -1
""", dict(sure=dict(classes=[("monk", 6)], species="human", background="sage", scores=six(12, 18, 14, 10, 16, 8)), missing=["name", "skills"])),

    ("single spaces and no signs", """Name: Odo Quickwater Class: Wizard Level: 4
Species: Gnome Background: Sage
STR 8 DEX 14 CON 13 INT 18 WIS 12 CHA 10
HP 22 AC 12 Speed 30
""", dict(sure=dict(name="Odo Quickwater", classes=[("wizard", 4)], species="gnome", background="sage", scores=six(8, 14, 13, 18, 12, 10), hp=22, ac=12, speed=30))),

    ("the value over its label", """Bettany Crook
CHARACTER NAME
Warlock 5
CLASS & LEVEL
Criminal
BACKGROUND
Sam
PLAYER NAME
Tiefling
RACE
8
-1
STRENGTH
14
+2
DEXTERITY
14
+2
CONSTITUTION
12
+1
INTELLIGENCE
10
+0
WISDOM
18
+4
CHARISMA
""", dict(sure=dict(name="Bettany Crook", classes=[("warlock", 5)], species="tiefling", background="criminal", scores=six(8, 14, 14, 12, 10, 18)))),

    ("two rows without a sign", """Ability scores
STR DEX CON INT WIS CHA
3 1 2 -1 0 1
16 12 15 8 10 13
Fighter 3, Champion, Orc
""", dict(sure=dict(classes=[("fighter", 3)], subclass="champion", species="orc", scores=six(16, 12, 15, 8, 10, 13)))),

    ("a stat block of the new kind", """Hesper Vane
Medium Humanoid (Elf), Neutral
AC 15 Initiative +3 (13)
HP 44 (8d8 + 8)
Speed 30 ft.
MOD SAVE MOD SAVE MOD SAVE
Str 8 -1 -1 Dex 16 +3 +3 Con 12 +1 +1
Int 10 +0 +0 Wis 18 +4 +7 Cha 13 +1 +4
Skills Nature +3, Perception +7, Stealth +6
Hesper is an 8th-level druid of the Circle of the Land.
""", dict(sure=dict(name="Hesper Vane", classes=[("druid", 8)], subclass="circle-of-the-land", species="elf", scores=six(8, 16, 12, 10, 18, 13), hp=44, ac=15, speed=30,
                    skills=["nature", "perception", "stealth"]))),

    ("half-elf is not known here", """Notes for Tamsin Reed: 8th-level half-elf bard, STR 10 DEX 16 CON 14 INT 12 WIS 8 CHA 18.
""", dict(sure=dict(name="Tamsin Reed", classes=[("bard", 8)], scores=six(10, 16, 14, 12, 8, 18), species=None), never=dict(species=["elf", "human"]), strange=["Species: half-elf"])),

    ("a story about her, in the past", """Rowena Thatch was born to a family of millers. When the river dried up she left with one bag and a stolen mule.
For ten years she lived among smugglers on the coast, stealing what she could carry and learning every lock in town.
Now she is a halfling rogue of 4th level, and the coast guard still has her picture on the wall.
Her brother Tam is a paladin. He has not spoken to her since the trial.
""", dict(sure=dict(name="Rowena Thatch", classes=[("rogue", 4)], species="halfling"), ask=dict(background="criminal"),
          never=dict(classes=["paladin"]), story=["family of millers", "since the trial"])),

    ("numbers in words", """I am a dwarf paladin of the third level called Brom Underhill. My Strength is sixteen, my Dexterity ten, my Constitution fifteen, my Intelligence eight, my Wisdom twelve and my Charisma fourteen.
I wear chain mail and carry a warhammer and a shield. I have 28 hit points.
""", dict(sure=dict(name="Brom Underhill", classes=[("paladin", 3)], species="dwarf", scores=six(16, 10, 15, 8, 12, 14), hp=28, items={"Chain Mail": 1, "Warhammer": 1, "Shield": 1}))),

    ("a markdown page", """# Vesna Korr
**Class:** Sorcerer 3
**Race:** Dragonborn
**Background:** Soldier

| STR | DEX | CON | INT | WIS | CHA |
|-----|-----|-----|-----|-----|-----|
| 10  | 14  | 14  | 8   | 12  | 17  |

## Skills
* Athletics
* Intimidation
* Persuasion

## Equipment
* Spear
* 2 Dagger
* Torch x5
* 12 gp

## Backstory
Vesna deserted after the siege. She has not slept a whole night since.
""", dict(sure=dict(name="Vesna Korr", classes=[("sorcerer", 3)], species="dragonborn", background="soldier", scores=six(10, 14, 14, 8, 12, 17),
                    skills=["athletics", "intimidation", "persuasion"], items={"Spear": 1, "Dagger": 2, "Torch": 5}, coins=dict(gp=12)), story=["deserted after the siege", "a whole night since"])),

    ("three classes by slashes", """Ash // Fighter 2/Rogue 3/Wizard 1 // Human // Criminal
Str 14 | Dex 16 | Con 12 | Int 14 | Wis 10 | Cha 8
""", dict(sure=dict(name="Ash", classes=[("fighter", 2), ("rogue", 3), ("wizard", 1)], species="human", background="criminal", scores=six(14, 16, 12, 14, 10, 8)))),

    ("a table of skills with every bonus", """Class: Ranger 5   Species: Elf   Name: Lorn Hask
STR 10 (+0) DEX 18 (+4) CON 14 (+2) INT 10 (+0) WIS 16 (+3) CHA 8 (-1)
Acrobatics +4
Animal Handling +6
Arcana +0
Athletics +3
Deception -1
History +0
Insight +3
Intimidation -1
Investigation +0
Medicine +3
Nature +3
Perception +6
Performance -1
Persuasion -1
Religion +0
Sleight of Hand +4
Stealth +10
Survival +6
""", dict(sure=dict(classes=[("ranger", 5)], species="elf", name="Lorn Hask", skills=["animal handling", "athletics", "nature", "perception", "stealth", "survival"], expertise=["stealth"]))),

    ("a level that is not said", """Name: Quill
Class: Bard
Species: Human
Background: Lamplighter
""", dict(sure=dict(name="Quill", species="human"), missing=["level", "background"], strange=["Background: Lamplighter"])),

    ("a letter", """Dear table,

I would like to bring Marrow Finch. She is a quiet goliath cleric (Life Domain), level 6, and she grew up in a monastery where nobody spoke after sunset.
STR 14, DEX 8, CON 16, INT 10, WIS 18, CHA 12. AC 18, 51 hit points.
She prepares Bless, Cure Wounds and Spirit Guardians, and she knows Sacred Flame.
She carries a mace, a shield and 30 gp.
See you on Friday the 13th!
""", dict(sure=dict(name="Marrow Finch", classes=[("cleric", 6)], subclass="life-domain", species="goliath", scores=six(14, 8, 16, 10, 18, 12), hp=51, ac=18,
                    spells=["bless", "cure-wounds", "sacred-flame", "spirit-guardians"], items={"Mace": 1, "Shield": 1}, coins=dict(gp=30)), ask=dict(background="acolyte"), story=["nobody spoke after sunset"])),

    ("numbers before the labels in one line", """Gruk the orc barbarian, level 2
17 STR, 13 DEX, 16 CON, 7 INT, 11 WIS, 9 CHA
25 HP, 14 AC, 40 ft speed
""", dict(sure=dict(name="Gruk", classes=[("barbarian", 2)], species="orc", scores=six(17, 13, 16, 7, 11, 9), hp=25, ac=14, speed=40))),

    ("only the bonuses", """Name: Wick
Class: Rogue 2
Str -1, Dex +3, Con +1, Int +2, Wis +0, Cha +1
""", dict(sure=dict(name="Wick", classes=[("rogue", 2)], scores={}), ask=dict(scores=six(8, 16, 12, 14, 10, 12)))),
]

TRAPS = [
    ("her brother's class", "Mira grew up in the hills. Her brother, a wizard, taught her to read. Her brother is an elf at heart, he says.\n", dict(never=dict(classes=["wizard"], species=["elf"]), missing=["class", "species"])),
    ("raised by", "Kett is a human who was raised by dwarves and trained by an old dwarf monk.\n", dict(sure=dict(species="human", classes=[]), never=dict(classes=["monk"], species=["dwarf"]))),
    ("who she hates and whom he killed", "She hates elves, and one elf wizard most of all. Last year she killed the paladin of Greywater.\n", dict(sure=dict(classes=[], species=None), never=dict(classes=["paladin", "wizard"], species=["elf"]))),
    ("a wish", "Pim is a farmhand. He wants to become a warlock. One day he will be a great wizard.\n", dict(sure=dict(classes=[]), never=dict(classes=["warlock", "wizard"]))),
    ("what they were", "I used to be a cleric. I am no longer a cleric, and I am not a paladin either.\n", dict(sure=dict(classes=[]), never=dict(classes=["cleric", "paladin"]))),
    ("two that do not agree", "Class: Wizard\nLevel: 3\nNotes: I am a fighter 5.\n", dict(sure=dict(classes=[]), missing=["class"])),
    ("numbers that are no scores", "Strength saving throw DC 15. The sword deals 2d6 + 3 damage. Dexterity save +5. Page 12 of 18, 14 March 1492. He is 17 years old and owes 50 gp.\n",
     dict(sure=dict(scores={}, coins={}, said={}), missing=["scores"])),
    ("a hunter of wizards", "I am a wizard hunter. I am the sorcerer's apprentice. I am an elf-friend.\n", dict(sure=dict(classes=[], species=None), never=dict(classes=["wizard", "sorcerer"], species=["elf"]))),
    ("what people think", "Everybody thinks I am a witch or a druid. They say that I am an elf. I tell them nothing.\n", dict(sure=dict(classes=[], species=None))),
    ("a blank form", "CHARACTER NAME\nCLASS & LEVEL\nBACKGROUND\nPLAYER NAME\nRACE\nALIGNMENT\nEXPERIENCE POINTS\nSTRENGTH\nDEXTERITY\nCONSTITUTION\nINTELLIGENCE\nWISDOM\nCHARISMA\nARMOR CLASS\nINITIATIVE\nSPEED\nHit Point Maximum\n"
     "Acrobatics (Dex)\nArcana (Int)\nStealth (Dex)\nEQUIPMENT\nIDEALS\nBONDS\nFLAWS\n", dict(sure=dict(name="", classes=[], species=None, background=None, scores={}, skills=[], said={}, items={}, story=""), missing=["name", "class", "species", "background", "scores", "skills"])),
    ("the others of the party", "Name: Joss Arden\nClass: Rogue 3\n\nParty:\nBorin, dwarf cleric 5\nElia, elf wizard 5\n", dict(sure=dict(name="Joss Arden", classes=[("rogue", 3)], species=None), never=dict(species=["dwarf", "elf"]))),
    ("somebody else's numbers", "I am a human fighter 2. My horse has 19 hit points and an Armor Class of 11. My sister is a level 9 wizard with Intelligence 20.\n",
     dict(sure=dict(classes=[("fighter", 2)], species="human", scores={}, said={}))),
    ("a feat with a class in it", "Name: Oona\nClass: Fighter 1\nFeats: Magic Initiate (Cleric)\nLanguages: Common, Elvish, Dwarvish\n", dict(sure=dict(classes=[("fighter", 1)], species=None))),
    ("a score that its modifier does not fit", "STR 16 (+3) DEX 14 (+4) CON 12 (+1) INT 10 (+0) WIS 8 (-1) CHA 13 (+1)\n", dict(sure=dict(scores=dict(str=16, con=12, int=10, wis=8, cha=13)), ask=dict(scores=dict(dex=14)))),
    ("what armour asks for", "Plate Armor needs Strength 15. A belt that makes your Strength 21 would be nice.\n", dict(sure=dict(scores={}, classes=[]))),
    ("speech", '"I am a paladin of the sun," said the man at the gate. Nella did not believe him.\n', dict(sure=dict(classes=[]), never=dict(classes=["paladin"]))),
    ("what the town says", "Half the town says Nell Barrow is an elf. Nell is a human druid, level 2.\n", dict(sure=dict(name="Nell Barrow", species="human", classes=[("druid", 2)]))),
    ("a friend's calling", "When I was a boy I wanted to be a soldier. I am a human bard of level 2, and my best friend is a soldier.\n", dict(sure=dict(species="human", classes=[("bard", 2)], background=None), never=dict(background=["soldier"]))),
    ("another life", "Tessa Wren was a dwarf in a former life. She is a human now.\n", dict(sure=dict(species=None), missing=["species"])),
    ("whose son he is", "Aldo Finch is the son of an elf wizard and a human bard. He is a level 3 rogue.\n", dict(sure=dict(species=None, classes=[("rogue", 3)]))),
    ("a rival with numbers of his own", "Human Fighter 4\n\nHis rival Kade is an orc barbarian 6. Kade has Strength 20.\nStrength 16 Dexterity 12 Constitution 14 Intelligence 10 Wisdom 11 Charisma 9\n",
     dict(sure=dict(species="human", classes=[("fighter", 4)], scores=six(16, 12, 14, 10, 11, 9)))),
    ("names nobody knows here", "Class: Artificer 3\nSpecies: Warforged\nName: Tock\n", dict(sure=dict(name="Tock", classes=[], species=None), strange=["Class: Artificer 3", "Species: Warforged"])),
    ("a quiet man who knows nothing", "He is not proficient in Stealth. He is good with nature and has a long history of losing things.\n", dict(sure=dict(skills=[], expertise=[]))),
]




class ReadsWords(unittest.TestCase):
    def all_right(self, cases):
        for (title, _, want), got in zip(cases, read([c[1] for c in cases])):
            for fact, right, came in judge(got, want):
                with self.subTest(text=title, fact=fact):
                    self.assertTrue(right, came)

    def test_the_layouts_it_was_made_with(self):
        self.all_right(KNOWN)

    def test_those_written_before_it(self):
        self.all_right(HELD_OUT + SECOND + THIRD)

    def test_nothing_is_taken_for_the_heros_that_is_not(self):
        self.all_right(TRAPS)

    def test_a_background_of_the_table_is_known_and_its_name_in_a_story_is_a_hint(self):
        own = {"backgrounds": [{"id": "hb-lamp", "name": "Lamplighter (Old Town) $1.*"}, {"id": "hb-bell", "name": "Bell Ringer"}]}
        sure, hint = read(["Background: Bell Ringer\n", "For years I was the bell ringer of Low Fen, and I hear them still.\n"], own)
        self.assertEqual((sure["background"], hint["background"], hint["likely"]["background"][0]["value"]), ("hb-bell", None, "hb-bell"))

    def test_the_story_box_of_a_sheet_says_what_its_boxes_do_not(self):
        story = "She grew up in a temple by the sea, copying prayers. She is a quiet elf who misses the bells."
        boxes = {"CharacterName": "Ilse Varrow", "ClassLevel": "Wizard 3", "STR": "8", "DEX": "14", "CON": "14", "INT": "17", "Backstory": story}
        whole, odd, none = read([{"boxes": boxes}, {"boxes": {**boxes, "Race": "Moonling"}}, {"boxes": {k: v for k, v in boxes.items() if k != "Backstory"} | {"WIS": "12"}, "text": "Class & Level\nRace: Elf"}])
        self.assertEqual((whole["species"], whole["background"], whole["likely"]["background"][0]["value"], whole["story"]), ("elf", None, "acolyte", story))
        # What a box says and nobody knows is not put right in silence.
        self.assertEqual((odd["species"], odd["strange"], odd["likely"]["species"][0]["value"]), (None, ["Species: Moonling"], "elf"))
        self.assertEqual((none["species"], none["story"], none["likely"]), (None, "", {}))

    def test_long_and_hostile_text_is_read_in_no_time(self):
        words = "Mira walked on, and the elf who ran the ferry said nothing of the wizard. "
        pages = [words * 1600, "a" * 120_000, "Name " * 24_000, "A " * 60_000, "Strength 10 " * 10_000, "+1 -1 " * 20_000, " " * 120_000 + "x", "- * # " * 20_000, "(" * 120_000, '"' * 120_000, "Ab-" * 40_000, "Mira's " * 17_000,
                 "level level " * 10_000, ". " * 60_000, "\n" * 120_000, "12 / " * 24_000, "Class: " * 17_000, "I am a " * 17_000, "of the " * 17_000, "Skills: Stealth +7, " * 6_000, "a, " * 40_000, "is a wizard, " * 9_000, "one\n" * 30_000]
        for page, got in zip(pages, read(pages)):
            with self.subTest(page=page[:20]):
                self.assertLess(got["ms"], 1500)

    def test_a_long_story_is_kept_and_a_very_long_one_is_cut(self):
        [some, much] = read(["She kept the light, and the light kept her. " * 700, "She kept the light, and the light kept her. " * 2600])
        self.assertGreater(len(some["story"]), 30_000)
        self.assertTrue(much["story"].endswith("...") and len(much["story"]) <= 60_003)


@unittest.skipUnless(importlib.util.find_spec("pypdf") and importlib.util.find_spec("reportlab"), "needs pypdf and reportlab")
class OutOfAPdf(unittest.TestCase):
    """Real PDFs, through tools/handin.py."""

    def page(self, draw):
        from reportlab.pdfgen import canvas
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.pdf"
            c = canvas.Canvas(str(path))
            c.setFont("Helvetica", 11)
            draw(c)
            c.save()
            return handin.read_pdf(path, lambda n: None)

    def columns(self, left, right):
        def draw(c):
            c.drawString(60, 790, "The tale of Mira Dunn")
            for i in range(max(len(left), len(right))):
                for x, side in ((60, left), (320, right)):
                    if i < len(side):
                        c.drawString(x, 750 - i * 16, side[i])
        return self.page(draw)

    def test_every_text_as_a_page_of_its_own(self):
        cases = [c for c in KNOWN + HELD_OUT if "one word" not in c[0]]
        pages = []
        for _, text, _ in cases:
            def draw(c, text=text):
                c.setFont("Courier", 7)
                for i, line in enumerate(text.split("\n")):
                    c.drawString(20, 810 - i * 11, line)
            pages.append(self.page(draw))
        for (title, _, want), got in zip(cases, read(pages)):
            for fact, right, came in judge(got, want):
                with self.subTest(text=title, fact=fact):
                    self.assertTrue(right, came)

    def test_two_columns_of_a_story_do_not_run_through_each_other(self):
        out = self.columns(["Mira Dunn grew up in a temple by the", "sea. She is a halfling rogue of", "the third level, and she misses", "the bells."],
                           ["Her brother is a wizard. He has", "not written in years and no one", "in the village knows where he", "has gone."])
        self.assertIn("rogue of\nthe third level", out["text"])
        [got] = read([out])
        self.assertEqual(([(c["class"], c["level"]) for c in got["classes"]], got["species"], got["likely"]["background"][0]["value"]), ([("rogue", 3)], "halfling", "acolyte"))
        self.assertIn("no one in the village knows where he has gone.", got["story"])

    def test_two_columns_of_a_sheet(self):
        [got] = read([self.columns(["Name: Tovi Marrek", "Class: Cleric 5", "Species: Dwarf", "Background: Acolyte", "Strength 14", "Dexterity 10", "Constitution 16", "Intelligence 8", "Wisdom 18", "Charisma 12"],
                                   ["Armor Class 18", "Hit Points 43", "Speed 30 ft.", "Skills", "Insight", "Religion", "Medicine", "", "Equipment", "2 Handaxe"])])
        self.assertEqual((got["name"], got["scores"], got["said"], sorted(got["skills"]), got["items"]),
                         ("Tovi Marrek", six(14, 10, 16, 8, 18, 12), {"hp": 43, "ac": 18, "speed": 30}, ["insight", "medicine", "religion"], {"Handaxe": 2}))

    def test_a_table_of_labels_and_values_and_boxes_for_the_scores(self):
        def draw(c):
            for i, (k, v) in enumerate([("Name", "Ash Hollow"), ("Class", "Wizard"), ("Level", "7"), ("Species", "Gnome"), ("Background", "Sage")]):
                c.drawString(60, 780 - i * 18, k)
                c.drawString(300, 780 - i * 18, v)
            for i, (k, n) in enumerate(zip("STR DEX CON INT WIS CHA".split(), (8, 14, 13, 18, 12, 10))):
                c.drawString(60 + i * 70, 600, k)
                c.drawString(60 + i * 70, 580, str(n))
                c.drawString(60 + i * 70, 560, f"{(n - 10) // 2:+d}")
        [got] = read([self.page(draw)])
        self.assertEqual((got["name"], [(c["class"], c["level"]) for c in got["classes"]], got["species"], got["background"], got["scores"]),
                         ("Ash Hollow", [("wizard", 7)], "gnome", "sage", six(8, 14, 13, 18, 12, 10)))

    def test_each_word_drawn_by_itself(self):
        def draw(c):
            for n, line in enumerate(["Mira Dunn is a human rogue of the third level.", "She stole bread and later purses and spent a year in prison."]):
                for i, w in enumerate(line.split()):
                    c.drawString(20 + i * 48, 750 - n * 20, w)
        [got] = read([self.page(draw)])
        self.assertEqual((got["name"], [(c["class"], c["level"]) for c in got["classes"]], got["species"], got["likely"]["background"][0]["value"]), ("Mira Dunn", [("rogue", 3)], "human", "criminal"))

    def test_a_page_that_cannot_be_laid_out_has_its_words(self):
        with mock.patch("pypdf.PageObject._layout_mode_text", side_effect=KeyError("x")):
            out = self.page(lambda c: c.drawString(60, 700, "Class: Bard 2"))
        self.assertEqual((out["text"].strip(), out["laid"].strip()), ("Class: Bard 2", ""))


if __name__ == "__main__":
    if "score" in sys.argv:
        for title, cases in (("held out", HELD_OUT), ("second", SECOND), ("third", THIRD), ("known", KNOWN), ("traps", TRAPS)):
            print(title, score(cases), "of", len(cases))
    else:
        sys.exit(unittest.main())
