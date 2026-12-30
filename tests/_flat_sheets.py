"""Invented character sheets whose boxes were flattened into the page, as "print to PDF" leaves them.

Each design first prints all of its labels and then all the values, as a flattened form does: the order of the
words says nothing, only their place does. FIRST were drawn before the reader by place was written, to measure it by.
"""
from __future__ import annotations

import io

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
NAMES = dict(zip(ABILITIES, ("Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma")))
SKILLS = {"Acrobatics": "dex", "Animal Handling": "wis", "Arcana": "int", "Athletics": "str", "Deception": "cha", "History": "int", "Insight": "wis",
          "Intimidation": "cha", "Investigation": "int", "Medicine": "wis", "Nature": "int", "Perception": "wis", "Performance": "cha", "Persuasion": "cha",
          "Religion": "int", "Sleight of Hand": "dex", "Stealth": "dex", "Survival": "wis"}

NERIS = dict(name="Neris Tollhouse", player="Kit", cls="Wizard", level=5, sub="Evoker", species="Gnome", background="Sage", scores=(8, 14, 14, 18, 12, 10), prof=3, hp=32, now=19, ac=12, speed=30,
             skills=("Arcana", "History", "Investigation", "Medicine"), expert=(), cast="int", coins=dict(cp=12, sp=7, ep=0, gp=145, pp=2),
             gear=(("Quarterstaff", 1, "4 lb."), ("Spellbook", 1, "3 lb."), ("Backpack", 1, "5 lb."), ("Rations", 6, "12 lb."), ("Potion of Healing", 2, "1 lb.")),
             attacks=(("Quarterstaff", "+2", "1d6-1 Bludgeoning"),),
             spells=((0, "Fire Bolt"), (0, "Light"), (0, "Mage Hand"), (1, "Shield"), (1, "Magic Missile"), (1, "Detect Magic"), (2, "Misty Step"), (3, "Fireball")))
OSK = dict(name="Osk Barrowman", player="Lee", cls="Rogue", level=9, sub="Thief", species="Halfling", background="Criminal", scores=(10, 20, 14, 12, 13, 8), prof=4, hp=66, now=66, ac=17, speed=30,
           skills=("Acrobatics", "Investigation", "Perception", "Sleight of Hand", "Stealth", "Insight"), expert=("Stealth", "Sleight of Hand"), cast=None, coins=dict(cp=0, sp=31, ep=0, gp=88, pp=0),
           gear=(("Shortsword", 2, "4 lb."), ("Shortbow", 1, "2 lb."), ("Studded Leather Armor", 1, "13 lb."), ("Thieves' Tools", 1, "1 lb."), ("Rope", 1, "5 lb.")),
           attacks=(("Shortsword", "+9", "1d6+5 Piercing"), ("Shortbow", "+9", "1d6+5 Piercing")), spells=())
VARDA = dict(name="Varda Quill", player="Jo", cls="Cleric", level=7, sub="Life Domain", species="Dwarf", background="Acolyte", scores=(14, 8, 16, 10, 18, 12), prof=3, hp=66, now=40, ac=18, speed=30,
             skills=("Insight", "Religion", "Medicine", "Persuasion"), expert=(), cast="wis", coins=dict(cp=0, sp=0, ep=0, gp=61, pp=0),
             gear=(("Mace", 1, "4 lb."), ("Chain Mail", 1, "55 lb."), ("Shield", 1, "6 lb."), ("Holy Water", 3, "3 lb.")),
             attacks=(("Mace", "+5", "1d6+2 Bludgeoning"),),
             spells=((0, "Guidance"), (0, "Sacred Flame"), (1, "Bless"), (1, "Cure Wounds"), (2, "Spiritual Weapon"), (3, "Spirit Guardians"), (4, "Banishment")))

# What a sheet prints of the rules: it names spells and gear that are not the hero's.
RULES = ["Magic Initiate. You learn two cantrips of your choice from a class,", "such as Sacred Flame or Eldritch Blast, and one spell such as Hex.",
         "Second Wind. You can use a Bonus Action to regain Hit Points equal", "to 1d10 plus your level. A Longsword, a Greataxe or a Longbow has", "a mastery property. With a Shield your Armor Class rises by 2.",
         "Ritual Adept. You can cast Alarm and Find Familiar as rituals.", "Weapon Mastery. Pick from Halberd, Maul, Pike and Warhammer.", "Darkvision. You have Darkvision with a range of 60 feet.", "While you wear Plate Armor you have Disadvantage on Stealth checks."]
WEAPONS = "Dagger, Dart, Sling, Light Crossbow, Rapier, Longsword"
TOOLS = "Calligrapher's Supplies, Thieves' Tools"


def mod(n):
    return (n - 10) // 2


def signed(n):
    return f"+{n}" if n >= 0 else str(n)


def bonus(h, skill):
    return mod(h["scores"][ABILITIES.index(SKILLS[skill])]) + h["prof"] * (2 if skill in h["expert"] else 1 if skill in h["skills"] else 0)


class Sheet:
    """Labels at once, values when the page is done."""

    def __init__(self, size=(612, 792)):
        from reportlab.pdfgen import canvas
        self.out = io.BytesIO()
        self.c = canvas.Canvas(self.out, pagesize=size)
        self.later = []

    def put(self, x, y, words, size, how, font="Helvetica"):
        self.c.setFont(font, size)
        {"left": self.c.drawString, "mid": self.c.drawCentredString, "right": self.c.drawRightString}[how](x, y, str(words))

    def label(self, x, y, words, size=6, how="left"):
        self.put(x, y, words, size, how, "Helvetica-Bold")

    def value(self, x, y, words, size=10, how="left"):
        self.later.append((x, y, words, size, how))

    def frame(self, x, y, w, h):
        self.c.rect(x, y, w, h)

    def page(self):
        for row in self.later:
            self.put(*row)
        self.later = []
        self.c.showPage()

    def pdf(self):
        self.page()
        self.c.save()
        return self.out.getvalue()


def framed(h):
    """Labels under what they name, big modifiers over small scores, and skills as "+7 Arcana INT"."""
    s = Sheet()
    s.frame(30, 725, 220, 40)
    s.value(40, 742, h["name"], 15)
    s.label(40, 729, "CHARACTER NAME")
    for i, (words, label) in enumerate(((f"{h['cls']} {h['level']}", "CLASS & LEVEL"), (h["background"], "BACKGROUND"), (h["player"], "PLAYER NAME"), (h["species"], "SPECIES"), ("Neutral", "ALIGNMENT"), ("14,000", "EXPERIENCE POINTS"))):
        x, y = 262 + 110 * (i % 3), 750 - 25 * (i // 3)
        s.value(x, y, words, 9)
        s.label(x, y - 8, label, 5)
    for i, a in enumerate(ABILITIES):
        y = 640 - 72 * i
        s.frame(30, y, 56, 62)
        s.label(58, y + 53, NAMES[a].upper(), 5.5, "mid")
        s.value(58, y + 25, signed(mod(h["scores"][i])), 20, "mid")
        s.value(58, y + 6, h["scores"][i], 9, "mid")
    s.value(104, 683, signed(h["prof"]), 12, "mid")
    s.label(122, 685, "PROFICIENCY BONUS")
    for i, a in enumerate(ABILITIES):
        s.value(118, 650 - 12 * i, signed(mod(h["scores"][i])), 8, "right")
        s.label(124, 650 - 12 * i, NAMES[a], 7)
    s.label(150, 575, "SAVING THROWS", 6, "mid")
    for i, (skill, a) in enumerate(SKILLS.items()):
        y = 550 - 13 * i
        s.c.circle(98, y + 3, 2.5, fill=int(skill in h["skills"]))
        s.value(118, y, signed(bonus(h, skill)), 8, "right")
        s.label(124, y, skill, 7)
        s.label(196, y, a.upper(), 5)
    s.label(150, 312, "SKILLS", 6, "mid")
    s.value(40, 200, 10 + bonus(h, "Perception"), 12)
    s.label(62, 203, "PASSIVE WISDOM (PERCEPTION)")
    for i, (n, label) in enumerate(((h["ac"], "ARMOR CLASS"), (signed(mod(h["scores"][1])), "INITIATIVE"), (h["speed"], "SPEED"))):
        x = 225 + 58 * i
        s.frame(x, 655, 52, 50)
        s.value(x + 26, 674, n, 20, "mid")
        s.label(x + 26, 660, label, 5.5, "mid")
    s.frame(225, 590, 168, 58)
    s.label(231, 638, "Hit Point Maximum", 6)
    s.value(292, 638, h["hp"], 9)
    s.value(309, 612, h["now"], 18, "mid")
    s.label(309, 594, "CURRENT HIT POINTS", 6, "mid")
    s.label(309, 540, "TEMPORARY HIT POINTS", 6, "mid")
    s.value(250, 510, f"{h['level']}d8", 12)
    s.label(250, 498, "HIT DICE", 5.5)
    s.label(228, 470, "NAME", 5)
    s.label(300, 470, "ATK BONUS", 5)
    s.label(340, 470, "DAMAGE/TYPE", 5)
    for i, (n, atk, dmg) in enumerate(h["attacks"]):
        s.value(228, 455 - 14 * i, n, 8)
        s.value(302, 455 - 14 * i, atk, 8)
        s.value(340, 455 - 14 * i, dmg, 6)
    s.label(309, 400, "ATTACKS & SPELLCASTING", 6, "mid")
    for i, (k, n) in enumerate(h["coins"].items()):
        s.label(231, 370 - 20 * i, k.upper(), 6)
        s.value(262, 369 - 20 * i, n, 10, "mid")
    for i, (n, q, _) in enumerate(h["gear"]):
        s.value(285, 372 - 13 * i, f"{q} {n}" if q > 1 else n, 8)
    s.label(309, 270, "EQUIPMENT", 6, "mid")
    for i, line in enumerate(RULES):
        s.value(405, 690 - 11 * i, line, 5.5)
    s.label(500, 560, "FEATURES & TRAITS", 6, "mid")
    s.value(40, 160, "Weapons: " + WEAPONS, 7)
    s.value(40, 148, "Tools: " + TOOLS, 7)
    s.label(120, 130, "OTHER PROFICIENCIES & LANGUAGES", 6, "mid")
    if h["cast"]:
        s.page()
        a = mod(h["scores"][ABILITIES.index(h["cast"])])
        for i, (n, label) in enumerate(((h["cast"].upper(), "SPELLCASTING ABILITY"), (8 + h["prof"] + a, "SPELL SAVE DC"), (signed(h["prof"] + a), "SPELL ATTACK BONUS"))):
            s.value(300 + 95 * i, 745, n, 14, "mid")
            s.label(300 + 95 * i, 728, label, 5.5, "mid")
        for lv in range(5):
            x, y = 40 + 185 * (lv % 3), 690 - 220 * (lv // 3)
            s.label(x, y, lv, 11)
            s.label(x + 20, y, "CANTRIPS" if not lv else "SPELL NAME", 6)
            for i, n in enumerate(n for w, n in h["spells"] if w == lv):
                s.value(x + 12, y - 18 - 14 * i, n, 9)
    return s.pdf()


def ledger(h):
    """Labels over their values, abilities in one row with the label under, skills with their numbers far to the right, and a pack with columns."""
    s = Sheet((595, 842))
    s.label(40, 812, "Name", 7)
    s.value(40, 796, h["name"], 13)
    for i, (label, words) in enumerate((("Class", h["cls"]), ("Subclass", h["sub"]), ("Level", h["level"]), ("Species", h["species"]), ("Background", h["background"]))):
        s.label(220 + 72 * i, 812, label, 7)
        s.value(220 + 72 * i, 798, words, 9)
    for i, a in enumerate(ABILITIES):
        x = 65 + 92 * i
        s.frame(x - 30, 715, 70, 55)
        s.value(x, 738, h["scores"][i], 22, "mid")
        s.value(x + 26, 756, signed(mod(h["scores"][i])), 9, "mid")
        s.label(x, 721, NAMES[a], 7, "mid")
    s.label(40, 690, "Skill", 7)
    s.label(170, 690, "Total", 7)
    for i, (skill, a) in enumerate(SKILLS.items()):
        s.label(40, 674 - 15 * i, f"{skill} ({a.capitalize()})", 8)
        s.value(185, 674 - 15 * i, signed(bonus(h, skill)), 9, "right")
    cells = [("Armor Class", h["ac"]), ("Speed", f"{h['speed']} ft."), ("Initiative", signed(mod(h["scores"][1]))), ("Current HP", h["now"]), ("Max HP", h["hp"]), ("Temp HP", ""), ("Proficiency Bonus", signed(h["prof"])),
             ("Hit Dice", f"{h['level']}d6"), ("Passive Perception", 10 + bonus(h, "Perception"))]
    if h["cast"]:
        a = mod(h["scores"][ABILITIES.index(h["cast"])])
        cells += [("Spell Save DC", 8 + h["prof"] + a), ("Spell Attack", signed(h["prof"] + a))]
    for i, (label, n) in enumerate(cells):
        x, y = 220 + 90 * (i % 4), 688 - 46 * (i // 4)
        s.frame(x - 5, y - 28, 84, 40)
        s.label(x, y, label, 7)
        s.value(x, y - 20, n, 14)
    s.label(220, 545, "Weapon", 7)
    s.label(320, 545, "Hit", 7)
    s.label(360, 545, "Damage", 7)
    for i, (n, atk, dmg) in enumerate(h["attacks"]):
        s.value(220, 530 - 14 * i, n, 9)
        s.value(320, 530 - 14 * i, atk, 9)
        s.value(360, 530 - 14 * i, dmg, 9)
    s.label(220, 480, "Class Features", 8)
    for i, line in enumerate(RULES):
        s.value(220, 466 - 12 * i, line, 7)
    s.label(40, 380, "Weapon proficiencies", 7)
    s.value(40, 368, WEAPONS, 7)
    s.label(40, 350, "Tool proficiencies", 7)
    s.value(40, 338, TOOLS, 7)
    s.label(40, 310, "Equipment", 10)
    for x, words in ((40, "Name"), (180, "Qty"), (215, "Weight")):
        s.label(x, 296, words, 7)
    for i, (n, q, w) in enumerate(h["gear"]):
        s.value(40, 282 - 14 * i, n, 9)
        s.value(188, 282 - 14 * i, q, 9, "mid")
        s.value(215, 282 - 14 * i, w, 9)
    s.label(330, 310, "Coins", 10)
    for i, (k, n) in enumerate(h["coins"].items()):
        s.label(338 + 40 * i, 296, k.upper(), 7, "mid")
        s.value(338 + 40 * i, 280, n, 10, "mid")
    if h["spells"]:
        s.page()
        s.label(40, 800, "Spells", 12)
        for x, words in ((40, "Level"), (80, "Name"), (220, "Time"), (290, "Range")):
            s.label(x, 784, words, 7)
        for i, (lv, n) in enumerate(h["spells"]):
            s.value(48, 768 - 15 * i, lv or "C", 9, "mid")
            s.value(80, 768 - 15 * i, n, 9)
            s.value(220, 768 - 15 * i, "Action", 9)
            s.value(290, 768 - 15 * i, "60 ft.", 9)
    return s.pdf()


FIRST = [("framed", framed, NERIS), ("framed", framed, OSK), ("ledger", ledger, VARDA), ("ledger", ledger, OSK)]


def wanted(h, design=""):
    """The facts a sheet has to give, in the words of tests/test_sheet_words.py."""
    said = dict(hp=h["hp"], ac=h["ac"], speed=h["speed"], initiative=mod(h["scores"][1]), prof=h["prof"])
    if h["cast"]:
        said["dc"] = 8 + h["prof"] + mod(h["scores"][ABILITIES.index(h["cast"])])
    return dict(name=h["name"], classes=[(h["cls"].lower(), h["level"])], species=h["species"].lower(), background=h["background"].lower(), **{f"score {a}": n for a, n in zip(ABILITIES, h["scores"])},
                **{f"said {k}": v for k, v in said.items()}, skills=sorted(x.lower() for x in h["skills"]), expertise=sorted(x.lower() for x in h["expert"]),
                spells=sorted(n.lower().replace(" ", "-") for _, n in h["spells"]), items={n: q for n, q, _ in h["gear"]}, coins={k: n for k, n in h["coins"].items() if n})
