"""Invented character sheets whose boxes were flattened into the page, as "print to PDF" leaves them.

Each design first prints all of its labels and then all the values, as a flattened form does: the order of the
words says nothing, only their place does. FIRST, SECOND and THIRD were each drawn before the
reader had seen them, to measure it by; OWN is the PDF that this app makes itself.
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


BRAM = dict(name="Bram Oxley", player="Sam", cls="Fighter", level=3, sub="Champion", species="Human", background="Soldier", scores=(17, 13, 15, 8, 12, 10), prof=2, hp=28, now=11, ac=18, speed=30,
            skills=("Athletics", "Perception", "Intimidation", "Survival"), expert=(), cast=None, coins=dict(cp=5, sp=0, ep=0, gp=23, pp=0),
            gear=(("Greatsword", 1, "6 lb."), ("Chain Mail", 1, "55 lb."), ("Handaxe", 4, "8 lb."), ("Torch", 10, "10 lb.")),
            attacks=(("Greatsword", "+5", "2d6+3 Slashing"), ("Handaxe", "+5", "1d6+3 Slashing")), spells=())
SORREL = dict(name="Sorrel Finch", player="Ari", cls="Bard", level=11, sub="College of Lore", species="Elf", background="Entertainer", scores=(8, 16, 12, 13, 10, 20), prof=4, hp=69, now=69, ac=15, speed=30,
              skills=("Performance", "Persuasion", "Deception", "Arcana", "History", "Stealth"), expert=("Persuasion", "Performance"), cast="cha", coins=dict(cp=0, sp=14, ep=0, gp=1250, pp=9),
              gear=(("Rapier", 1, "2 lb."), ("Lute", 1, "2 lb."), ("Leather Armor", 1, "10 lb."), ("Candle", 5, "--"), ("Rope", 1, "5 lb.")),
              attacks=(("Rapier", "+7", "1d8+3 Piercing"),),
              spells=((0, "Vicious Mockery"), (0, "Light"), (1, "Healing Word"), (1, "Faerie Fire"), (2, "Invisibility"), (3, "Hypnotic Pattern"), (3, "Fear"), (4, "Greater Invisibility"), (5, "Hold Monster"), (6, "Mass Suggestion")))


def grouped(h):
    """Skills in a block under their ability, the score small beside a big modifier, and the hit points in one frame with short labels under."""
    s = Sheet()
    s.frame(20, 700, 330, 75)
    s.value(30, 755, h["name"], 12)
    s.label(30, 746, "CHARACTER NAME", 5)
    for x, y, words, label in ((30, 732, h["background"], "BACKGROUND"), (190, 732, h["cls"], "CLASS"), (30, 710, h["species"], "SPECIES"), (190, 710, h["sub"], "SUBCLASS")):
        s.value(x, y, words, 9)
        s.label(x, y - 8, label, 5)
    s.value(372, 748, h["level"], 16, "mid")
    s.label(372, 737, "LEVEL", 5, "mid")
    s.value(372, 718, "2700", 8, "mid")
    s.label(372, 708, "XP", 5, "mid")
    s.label(420, 768, "ARMOR", 6, "mid")
    s.label(420, 761, "CLASS", 6, "mid")
    s.value(420, 732, h["ac"], 18, "mid")
    s.label(420, 712, "SHIELD", 5, "mid")
    s.label(500, 768, "HIT POINTS", 6, "mid")
    s.value(475, 738, h["now"], 14, "mid")
    s.label(475, 712, "CURRENT", 5, "mid")
    s.label(520, 748, "TEMP", 5, "mid")
    s.value(520, 722, h["hp"], 10, "mid")
    s.label(520, 712, "MAX", 5, "mid")
    s.label(570, 768, "HIT DICE", 6, "mid")
    s.value(570, 738, f"{h['level']}d10", 9, "mid")
    s.label(570, 728, "SPENT", 5, "mid")
    s.label(70, 685, "PROFICIENCY BONUS", 6, "mid")
    s.value(70, 662, signed(h["prof"]), 16, "mid")
    ys = {0: 640, 1: 640}
    for i, a in enumerate(ABILITIES):
        col = 0 if i < 3 else 1
        mine = [k for k, v in SKILLS.items() if v == a]
        y, x = ys[col], 20 + 115 * col
        tall = 72 + 12 * (len(mine) + 1)
        s.frame(x, y - tall, 108, tall)
        s.label(x + 54, y - 10, NAMES[a].upper(), 6.5, "mid")
        s.value(x + 36, y - 40, signed(mod(h["scores"][i])), 20, "mid")
        s.label(x + 36, y - 52, "MODIFIER", 4.5, "mid")
        s.value(x + 82, y - 36, h["scores"][i], 11, "mid")
        s.label(x + 82, y - 52, "SCORE", 4.5, "mid")
        for j, k in enumerate(["Saving Throw", *mine]):
            s.c.circle(x + 8, y - 64 - 12 * j, 2.5, fill=int(k in h["skills"]))
            s.value(x + 28, y - 66 - 12 * j, signed(bonus(h, k) if j else mod(h["scores"][i])), 8, "right")
            s.label(x + 33, y - 66 - 12 * j, k, 7)
        ys[col] = y - tall - 8
    for i, (n, label) in enumerate(((signed(mod(h["scores"][1])), "INITIATIVE"), (h["speed"], "SPEED"), ("Medium", "SIZE"), (10 + bonus(h, "Perception"), "PASSIVE PERCEPTION"))):
        s.frame(260 + 85 * i, 640, 78, 44)
        s.label(299 + 85 * i, 675, label, 6, "mid")
        s.value(299 + 85 * i, 650, n, 14, "mid")
    s.label(420, 622, "WEAPONS & DAMAGE CANTRIPS", 7, "mid")
    for x, words in ((265, "Name"), (370, "Atk Bonus / DC"), (440, "Damage & Type"), (530, "Notes")):
        s.label(x, 610, words, 5)
    for i, (n, atk, dmg) in enumerate(h["attacks"]):
        s.value(265, 596 - 14 * i, n, 8)
        s.value(372, 596 - 14 * i, atk, 8)
        s.value(440, 596 - 14 * i, dmg, 8)
    s.label(420, 500, "CLASS FEATURES", 7, "mid")
    for i, line in enumerate(RULES):
        s.value(265, 486 - 11 * i, line, 7)
    s.label(420, 370, "SPECIES TRAITS", 7, "mid")
    s.value(265, 356, "Resourceful. You gain Heroic Inspiration when you finish a Long Rest.", 7)
    s.label(420, 320, "EQUIPMENT TRAINING & PROFICIENCIES", 7, "mid")
    s.label(265, 306, "WEAPONS", 5)
    s.value(265, 296, WEAPONS, 7)
    s.label(265, 280, "TOOLS", 5)
    s.value(265, 270, TOOLS, 7)
    s.page()
    s.label(490, 770, "EQUIPMENT", 7, "mid")
    for i, (n, q, _) in enumerate(h["gear"]):
        s.value(410, 752 - 13 * i, f"{n} x{q}" if q > 1 else n, 8)
    s.label(490, 420, "COINS", 7, "mid")
    for i, (k, n) in enumerate(h["coins"].items()):
        s.label(425 + 34 * i, 405, k.upper(), 6, "mid")
        s.value(425 + 34 * i, 388, n, 9, "mid")
    s.label(130, 770, "SPELLCASTING ABILITY", 6)
    s.label(130, 740, "SPELL SAVE DC", 6)
    s.label(130, 710, "SPELL ATTACK BONUS", 6)
    return s.pdf()


def tables(h):
    """Three pages with little frames, "+7 Arcana INT" read across, spells in a wide table, and pages of rules. The whole is drawn at half size and scaled up, with a mark on its side."""
    s = Sheet()

    def start():
        s.c.saveState()
        s.c.rotate(90)
        s.c.setFont("Helvetica", 7)
        s.c.drawString(300, -14, "Armor Class 99 Hit Points 1")
        s.c.restoreState()
        s.c.scale(2, 2)

    def label(x, y, words, size=6, how="left"):
        s.label(x / 2, y / 2, words, size / 2, how)

    def value(x, y, words, size=9, how="left"):
        s.value(x / 2, y / 2, words, size / 2, how)
    start()
    value(50, 740, h["name"], 14)
    label(50, 728, "CHARACTER NAME", 5)
    for i, (words, name) in enumerate(((f"{h['cls']} {h['level']}", "CLASS & LEVEL"), (h["player"], "PLAYER NAME"), (h["species"], "SPECIES"), (h["background"], "BACKGROUND"), ("(Milestone)", "EXPERIENCE POINTS"))):
        x, y = 270 + 110 * (i % 3), 750 - 24 * (i // 3)
        value(x, y, words, 9)
        label(x, y - 8, name, 5)
    for i, a in enumerate(ABILITIES):
        y = 690 - 68 * i
        label(50, y, NAMES[a].upper(), 6, "mid")
        value(50, y - 26, signed(mod(h["scores"][i])), 18, "mid")
        value(50, y - 41, h["scores"][i], 9, "mid")
    for i, a in enumerate(ABILITIES):
        value(112, 670 - 12 * i, signed(mod(h["scores"][i]) + (h["prof"] if a in ("dex", "cha") else 0)), 8, "mid")
        label(126, 670 - 12 * i, NAMES[a], 7)
    label(150, 590, "SAVING THROWS", 6, "mid")
    label(98, 565, "PROF", 4)
    label(118, 565, "MOD", 4)
    label(142, 565, "SKILL", 4)
    label(205, 565, "BONUS", 4)
    for i, (skill, a) in enumerate(SKILLS.items()):
        y = 552 - 13 * i
        value(102, y, "E" if skill in h["expert"] else "P" if skill in h["skills"] else "", 6, "mid")
        label(118, y, a.upper(), 6)
        label(142, y, skill, 7)
        value(213, y, signed(bonus(h, skill)), 8, "mid")
    label(150, 308, "SKILLS", 6, "mid")
    for i, k in enumerate(("Perception", "Insight", "Investigation")):
        value(60, 262 - 22 * i, 10 + bonus(h, k), 11, "mid")
        label(82, 264 - 22 * i, f"PASSIVE {k.upper()}", 6)
    value(250, 680, signed(mod(h["scores"][1])), 14, "mid")
    label(250, 664, "INITIATIVE", 5, "mid")
    value(300, 680, h["ac"], 18, "mid")
    label(300, 668, "ARMOR", 5, "mid")
    label(300, 661, "CLASS", 5, "mid")
    value(350, 680, signed(h["prof"]), 14, "mid")
    label(350, 664, "PROFICIENCY BONUS", 4, "mid")
    value(250, 630, f"{h['speed']} ft. (Walking)", 8, "mid")
    label(250, 616, "SPEED", 5, "mid")
    label(290, 645, "Max HP", 5)
    label(325, 645, "Current HP", 5)
    label(365, 645, "Temp HP", 5)
    value(298, 626, h["hp"], 13, "mid")
    value(376, 626, "--", 10, "mid")
    label(290, 600, "Total", 5)
    value(310, 600, f"{h['level']}d8", 8)
    label(330, 590, "HIT DICE", 5, "mid")
    for x, words in ((240, "NAME"), (320, "HIT"), (350, "DAMAGE/TYPE"), (430, "NOTES")):
        label(x, 560, words, 5)
    for i, (n, atk, dmg) in enumerate(h["attacks"]):
        value(240, 546 - 14 * i, n, 8)
        value(320, 546 - 14 * i, atk, 8)
        value(350, 546 - 14 * i, dmg, 8)
        value(430, 546 - 14 * i, "Martial, Finesse", 7)
    label(330, 430, "WEAPON ATTACKS & CANTRIPS", 6, "mid")
    for i, line in enumerate(("=== ARMOR ===", "Light Armor", "=== WEAPONS ===", "Rapier, Longsword, Shortsword", "=== TOOLS ===", "Lute, Flute, Drum", "=== LANGUAGES ===", "Common, Elvish")):
        value(430, 690 - 11 * i, line, 7)
    label(500, 590, "PROFICIENCIES & LANGUAGES", 6, "mid")
    s.page()
    start()
    label(150, 770, "FEATURES & TRAITS", 6, "mid")
    for i, line in enumerate((*RULES, *RULES)):
        value(40 + 270 * (i // 9), 750 - 11 * (i % 9), line, 7)
    label(150, 420, "EQUIPMENT", 6, "mid")
    for col in (0, 1):
        for x, words in ((40, "NAME"), (180, "QTY"), (215, "WEIGHT")):
            label(x + 270 * col, 405, words, 5)
    for i, (n, q, w) in enumerate(h["gear"]):
        x, y = 40 + 270 * (i // 3), 390 - 14 * (i % 3)
        value(x, y, n, 8)
        value(x + 146, y, q, 8, "mid")
        value(x + 175, y, w, 8)
    for i, (k, n) in enumerate(h["coins"].items()):
        label(40, 300 - 16 * i, k.upper(), 6)
        value(80, 300 - 16 * i, f"{n:,}", 9, "mid")
    s.page()
    start()
    a = mod(h["scores"][ABILITIES.index(h["cast"])])
    for i, (n, name) in enumerate(((h["cls"], "SPELLCASTING CLASS"), (h["cast"].upper(), "SPELLCASTING ABILITY"), (8 + h["prof"] + a, "SPELL SAVE DC"), (signed(h["prof"] + a), "SPELL ATTACK BONUS"))):
        value(100 + 130 * i, 750, n, 13, "mid")
        label(100 + 130 * i, 736, name, 5, "mid")
    for x, words in ((30, "PREP"), (55, "SPELL NAME"), (190, "SOURCE"), (250, "SAVE/ATK"), (310, "TIME"), (350, "RANGE"), (400, "COMP"), (450, "DURATION")):
        label(x, 700, words, 5)
    y, was = 684, None
    for lv, n in h["spells"]:
        if lv != was:
            value(55, y, f"=== {'CANTRIPS' if not lv else f'LEVEL {lv}'} ===", 8)
            y, was = y - 14, lv
        value(34, y, "O", 8)
        for x, words in ((55, n), (190, h["cls"]), (250, f"WIS {8 + h['prof'] + a}"), (310, "1A"), (350, "60 ft."), (400, "V,S"), (450, "Instantaneous")):
            value(x, y, words, 8)
        y -= 14
    return s.pdf()


def apart(h):
    """Labels at the left and their numbers far off at the right, no modifiers, letters of the title set apart."""
    s = Sheet((595, 842))
    s.label(200, 812, "C H A R A C T E R   S H E E T", 12)
    rows = [("Character Name", h["name"]), ("Class", h["cls"]), ("Level", h["level"]), ("Species", h["species"]), ("Background", h["background"]), ("Alignment", "Neutral Good"), ("Armor Class", h["ac"]), ("Hit Point Maximum", h["hp"]),
            ("Current Hit Points", h["now"]), ("Speed", h["speed"]), ("Initiative", signed(mod(h["scores"][1]))), ("Proficiency Bonus", signed(h["prof"]))]
    for i, (label, n) in enumerate(rows):
        s.label(40, 780 - 17 * i, label, 9)
        s.value(170, 780 - 17 * i, n, 10)
    for i, a in enumerate(ABILITIES):
        s.label(40, 560 - 17 * i, NAMES[a], 9)
        s.value(170, 560 - 17 * i, h["scores"][i], 10)
    for i, skill in enumerate(SKILLS):
        s.label(330, 780 - 17 * i, skill, 9)
        s.value(500, 780 - 17 * i, signed(bonus(h, skill)), 10)
    s.label(40, 440, "Inventory", 11)
    for i, (n, q, _) in enumerate(h["gear"]):
        s.value(40, 424 - 14 * i, f"{q} x {n}" if q > 1 else n, 9)
    s.label(330, 440, "Money", 11)
    for i, (k, n) in enumerate(h["coins"].items()):
        s.label(330, 424 - 14 * i, k.upper(), 9)
        s.value(400, 424 - 14 * i, n, 9)
    s.label(40, 320, "Rules to remember", 11)
    for i, line in enumerate(RULES):
        s.value(40, 304 - 12 * i, line, 8)
    s.label(330, 320, "Backstory", 11)
    for i, line in enumerate((f"{h['name'].split()[0]} left the harbour at sixteen with", "a borrowed coat. She never gave it back,", "and she still looks for its owner.")):
        s.value(330, 304 - 12 * i, line, 8)
    return s.pdf()


SECOND = [("grouped", grouped, BRAM), ("tables", tables, SORREL), ("apart", apart, BRAM), ("grouped", grouped, OSK), ("apart", apart, OSK)]


TOLLA = dict(name="Tolla Reedmark", player="Max", cls="Paladin", level=6, sub="Oath of Devotion", species="Orc", background="Soldier", scores=(18, 10, 14, 9, 13, 16), prof=3, hp=52, now=30, ac=20, speed=30,
             skills=("Athletics", "Intimidation", "Persuasion", "Religion"), expert=(), cast="cha", coins=dict(cp=0, sp=8, ep=0, gp=310, pp=1),
             gear=(("Warhammer", 1, "5 lb."), ("Plate Armor", 1, "65 lb."), ("Shield", 1, "6 lb."), ("Javelin", 5, "10 lb."), ("Torch", 3, "3 lb.")),
             attacks=(("Warhammer", "+7", "1d8+4 Bludgeoning"),), spells=((1, "Bless"), (1, "Cure Wounds"), (1, "Heroism"), (2, "Aid"), (2, "Zone of Truth")))


def card(h):
    """A wide page: scores as "16 (+3)", the numbers of the fight in a line with their labels at the left, skills in two columns, spells under the name of their level."""
    s = Sheet((842, 595))
    s.value(40, 560, h["name"], 18)
    s.value(40, 544, f"{h['species']} {h['cls']} {h['level']} ({h['sub']})", 10)
    s.label(400, 560, "Background:", 8)
    s.value(455, 560, h["background"], 9)
    s.label(560, 560, "Player:", 8)
    s.value(595, 560, h["player"], 9)
    x = 40
    for label, n in (("Armor Class", h["ac"]), ("Hit Points", f"{h['now']}/{h['hp']}"), ("Speed", f"{h['speed']} ft"), ("Initiative", signed(mod(h["scores"][1]))), ("Proficiency Bonus", signed(h["prof"])), ("Hit Dice", f"{h['level']}d10")):
        s.label(x, 515, label, 8)
        s.value(x + len(label) * 4.6 + 8, 515, n, 11)
        x += len(label) * 4.6 + 60
    for i, a in enumerate(ABILITIES):
        s.label(40 + 60 * i, 490, a.upper(), 9)
        s.value(40 + 60 * i, 475, f"{h['scores'][i]} ({signed(mod(h['scores'][i]))})", 10)
    for i, k in enumerate(SKILLS):
        s.label(40 + 150 * (i // 9), 445 - 14 * (i % 9), k, 8)
        s.value(150 + 150 * (i // 9), 445 - 14 * (i % 9), signed(bonus(h, k)), 9, "right")
    s.label(420, 490, "Attacks", 10)
    for i, (n, atk, dmg) in enumerate(h["attacks"]):
        s.value(420, 474 - 14 * i, n, 9)
        s.value(530, 474 - 14 * i, atk, 9)
        s.value(570, 474 - 14 * i, dmg, 9)
    s.label(420, 430, "Equipment", 10)
    s.value(420, 416, ", ".join(f"{q} {n}" if q > 1 else n for n, q, _ in h["gear"]), 8)
    s.label(420, 395, "Coins", 10)
    for i, (k, n) in enumerate(h["coins"].items()):
        s.value(420 + 50 * i, 380, n, 9)
        s.label(440 + 50 * i, 380, k, 8)
    s.label(420, 350, "Features", 10)
    for i, line in enumerate(RULES):
        s.value(420, 336 - 11 * i, line, 7)
    s.label(420, 220, "Weapon Proficiencies", 8)
    s.value(420, 209, WEAPONS, 7)
    if h["spells"]:
        a = mod(h["scores"][ABILITIES.index(h["cast"])])
        s.label(40, 190, "Spells", 11)
        s.label(110, 190, "Save DC", 8)
        s.value(150, 190, 8 + h["prof"] + a, 10)
        for lv in sorted({w for w, _ in h["spells"]}):
            s.label(40 + 120 * lv, 170, f"Level {lv}" if lv else "Cantrips", 9)
            for i, n in enumerate(n for w, n in h["spells"] if w == lv):
                s.value(40 + 120 * lv, 156 - 13 * i, n, 9)
    return s.pdf()


def stacked(h):
    """Labels of two lines over their frames, a score with its modifier in a small circle under it, all skills in three columns with the number before a dotted line."""
    s = Sheet()
    for i, (label, n) in enumerate((("Hero Name", h["name"]), ("Race", h["species"]), ("Class / Level", f"{h['cls']} / {h['level']}"), ("Background", h["background"]))):
        s.label(36 + 140 * i, 760, label, 8)
        s.frame(34 + 140 * i, 736, 130, 20)
        s.value(38 + 140 * i, 742, n, 11)
    for i, a in enumerate(ABILITIES):
        x, y = 70 + 95 * (i % 3), 690 - 90 * (i // 3)
        s.label(x, y, a.upper(), 10, "mid")
        s.value(x, y - 32, h["scores"][i], 24, "mid")
        s.value(x, y - 52, signed(mod(h["scores"][i])), 10, "mid")
    for i, (a, b, n) in enumerate((("ARMOR", "CLASS", h["ac"]), ("HIT", "POINTS", h["hp"]), ("", "SPEED", h["speed"]), ("", "INITIATIVE", signed(mod(h["scores"][1]))), ("PROFICIENCY", "BONUS", signed(h["prof"])))):
        x = 335 + 58 * i
        s.label(x, 700, a, 6, "mid")
        s.label(x, 692, b, 6, "mid")
        s.frame(x - 24, 655, 48, 32)
        s.value(x, 664, n, 18, "mid")
    s.label(310, 635, "Skills", 9)
    for i, k in enumerate(SKILLS):
        x, y = 310 + 95 * (i // 6), 620 - 16 * (i % 6)
        s.value(x + 14, y, signed(bonus(h, k)), 9, "right")
        s.label(x + 20, y, k, 7)
    s.label(36, 480, "Gear", 10)
    s.label(200, 480, "Money", 10)
    for i, (n, q, _) in enumerate(h["gear"]):
        s.value(36, 466 - 13 * i, f"{n} ({q})" if q > 1 else n, 9)
    for i, (k, n) in enumerate(h["coins"].items()):
        s.value(215, 466 - 13 * i, n, 9, "right")
        s.label(222, 466 - 13 * i, k.upper(), 8)
    s.label(320, 480, "Feats & Features", 10)
    for i, line in enumerate(RULES):
        s.value(320, 466 - 12 * i, line, 7)
    s.label(36, 330, "Languages & Proficiencies", 10)
    s.value(36, 316, "Common, Elvish. " + WEAPONS, 7)
    if h["spells"]:
        a = mod(h["scores"][ABILITIES.index(h["cast"])])
        s.label(36, 290, "Spell Save DC", 7)
        s.value(100, 290, 8 + h["prof"] + a, 10)
        s.label(36, 270, "Spells Known", 10)
        for i, (_, n) in enumerate(h["spells"]):
            s.value(36 + 130 * (i % 3), 255 - 13 * (i // 3), n, 9)
    return s.pdf()


THIRD = [("card", card, TOLLA), ("stacked", stacked, NERIS), ("card", card, SORREL), ("stacked", stacked, TOLLA)]


def own(h):
    """The PDF this app itself makes of a hero (tools/make_pdf.py)."""
    import tempfile
    from pathlib import Path

    import make_pdf
    a = {x: mod(n) for x, n in zip(ABILITIES, h["scores"])}
    sheet = dict(name=h["name"], className=f"{h['cls']} {h['level']}", level=h["level"], ruleset="2024", about=f"{h['species']}, {h['background']}", ac=h["ac"], acSource="", hp=h["hp"], hitDie=8, initiative=a["dex"], speed=h["speed"],
                 proficiencyBonus=h["prof"], passivePerception=10 + bonus(h, "Perception"), abilities={x: dict(score=n, mod=a[x], save=a[x]) for x, n in zip(ABILITIES, h["scores"])},
                 attacks=[dict(name=n, bonus=int(atk), damage=dmg.split("+")[0].split("-")[0], damageBonus=3, types=["Piercing"]) for n, atk, dmg in h["attacks"]],
                 skills=[dict(name=k, mod=bonus(h, k), proficient=k in h["skills"], expertise=k in h["expert"]) for k in SKILLS], tools=["Thieves' Tools"], resources=[dict(name="Second Wind", max=2, recharge="short")],
                 features=[dict(name="Weapon Mastery", level=1, origin=h["cls"]), dict(name="Light", level=1, origin="A gift")],
                 spells=dict(cantrips=[n for w, n in h["spells"] if not w], prepared=[n for w, n in h["spells"] if w]), pack=[f"{n} x{q}" if q > 1 else n for n, q, _ in h["gear"]], coins=[f"{n} {k.upper()}" for k, n in h["coins"].items() if n])
    if h["cast"]:
        sheet["spellcasting"] = dict(ability=h["cast"], saveDc=8 + h["prof"] + a[h["cast"]], attackBonus=h["prof"] + a[h["cast"]], slots=[4, 2])
    with tempfile.TemporaryDirectory() as tmp:
        return make_pdf.build(sheet, Path(tmp) / "own.pdf").read_bytes()


OWN = [("own", own, NERIS), ("own", own, OSK)]


def wanted(h):
    """The facts a sheet has to give, in the words of tests/test_sheet_words.py."""
    said = dict(hp=h["hp"], ac=h["ac"], speed=h["speed"], initiative=mod(h["scores"][1]), prof=h["prof"])
    if h["cast"]:
        said["dc"] = 8 + h["prof"] + mod(h["scores"][ABILITIES.index(h["cast"])])
    out = dict(name=h["name"], classes=[(h["cls"].lower(), h["level"])], species=h["species"].lower(), background=h["background"].lower(), **{f"score {a}": n for a, n in zip(ABILITIES, h["scores"])},
                **{f"said {k}": v for k, v in said.items()}, skills=sorted(x.lower() for x in h["skills"]), expertise=sorted(x.lower() for x in h["expert"]),
                spells=sorted(n.lower().replace(" ", "-") for _, n in h["spells"]), items={n: q for n, q, _ in h["gear"]}, coins={k: n for k, n in h["coins"].items() if n})
    if h["background"] == "Entertainer":            # not in the free rules: it is told, and no value
        out["background"] = None
    return out
