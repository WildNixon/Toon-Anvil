"""PDFs for the tests, drawn in the shapes people's own tools give them.

Every word is made up here. A case is (file name, bytes, what should be read);
the page is drawn from the same words that are looked for afterwards, so a text
that is cut short, or has a line of the next column in it, is not equal.
"""
from __future__ import annotations

import io
import random
import zlib

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

BODY, BOLD, ITALIC, BOTH = "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"
SANS, SANS_BOLD = "Helvetica", "Helvetica-Bold"


class Press:
    """Sets type in columns and goes on to the next column and page by itself."""

    def __init__(self, cols=1, size=10, page=(612, 792), edge=54, gutter=24, font=BODY, header=None, footer=None,
                 hyphens=False, indent=0, title="", seed=1, password=None, producer=None):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=page, invariant=1, encrypt=password)
        self.c.setTitle(title)
        if producer:
            self.c.setProducer(producer)
        self.cols, self.size, self.page, self.edge, self.gutter = cols, size, page, edge, gutter
        self.font, self.header, self.footer, self.hyphens, self.indent = font, header, footer, hyphens, indent
        self.width = (page[0] - 2 * edge - (cols - 1) * gutter) / cols
        self.rand, self.number, self.top = random.Random(seed), 1, page[1] - edge
        self.col, self.y, self.band = 0, self.top, False
        self.furnish()

    def furnish(self):
        w, h = self.page
        if self.header:
            self.c.setFont(self.font, 8)
            self.c.drawCentredString(w / 2, h - 26, self.header)
        if self.footer:
            self.c.setFont(self.font, 8)
            self.c.drawRightString(w - 40, 24, self.footer.replace("#", str(self.number)))

    @property
    def x(self):
        return self.edge + self.col * (self.width + self.gutter)

    def next_page(self):
        self.c.showPage()
        self.number += 1
        self.col, self.y, self.top = 0, self.page[1] - self.edge, self.page[1] - self.edge
        self.furnish()

    def next_col(self):
        self.col += 1
        self.y = self.top
        if self.col >= self.cols:
            self.next_page()

    def room(self, height):
        if self.y - height < self.edge:
            self.next_col()

    def words(self, runs, indent=0, first=0, x=0, size=None, lead=1.2, keep=1):
        """runs: [(text, font)] set as one paragraph."""
        size = size or self.size
        width = self.width - x - indent
        line, used, lines = [], first, []
        for text, font in runs:
            for word in text.split():
                space = stringWidth(" ", font, size) if line else 0
                w = stringWidth(word, font, size)
                left = width - used - space
                if w > left:
                    cut = self.cut(word, left, font, size) if self.hyphens else 0
                    if cut:
                        line.append((word[:cut] + "-", font))
                        word = word[cut:]
                        w = stringWidth(word, font, size)
                    lines.append(line)
                    line, used, space = [], 0, 0
                line.append((word, font))
                used += space + w
        lines.append(line)
        self.room(size * lead * keep)
        for i, line in enumerate(lines):
            self.room(size * lead)
            self.y -= size * lead
            if self.band:                # each line lies on a grey strip of its own
                self.strip(self.y - 0.3 * size, size * lead, 0.9)
            at = self.x + x + indent + (first if i == 0 else 0)
            for j, (word, font) in enumerate(line):
                self.c.setFont(font, size)
                text = word + (" " if j + 1 < len(line) else "")
                self.c.drawString(at, self.y, text)
                at += stringWidth(text, font, size)

    def cut(self, word, left, font, size):
        if len(word) < 8 or not word.isalpha():
            return 0
        return next((n for n in range(len(word) - 3, 2, -1) if stringWidth(word[:n] + "-", font, size) <= left), 0)

    def head(self, text, size=14, font=BOLD, before=8, after=2, wide=False, small_caps=False, stay=40):
        """A title. `wide` runs over all the columns at the head of a page."""
        if wide:
            self.y -= size
            self.c.setFont(font, size)
            self.c.drawString(self.edge, self.y, text)
            self.top = self.y = self.y - after - 4
            return
        self.room(before + size * 1.2 + stay)
        self.y -= before if self.y < self.top else 0
        if small_caps:
            self.y -= size
            at = self.x
            for word in text.split():
                for i, ch in enumerate(word.upper()):
                    s = size if i == 0 else size * 0.8
                    self.c.setFont(font, s)
                    self.c.drawString(at, self.y, ch)
                    at += stringWidth(ch, font, s)
                at += size * 0.3
        else:
            self.words([(text, font)], size=size, lead=1.1)
        self.y -= after

    def para(self, text, after=4, font=None):
        if text.startswith("- "):
            self.room(self.size * 1.2)
            self.c.setFont(self.font, self.size)
            self.c.drawString(self.x + 4, self.y - self.size * 1.2, "\u2022")
            self.words([(text[2:], font or self.font)], indent=14)
        else:
            self.words([(text, font or self.font)], first=self.indent)
        self.y -= after

    def table(self, rows, at=(0, 60)):
        self.room(len(rows) * self.size * 1.4 + 6)
        self.y -= 4
        for i, row in enumerate(rows):
            self.y -= self.size * 1.35
            self.c.setFont(BOLD if i == 0 else self.font, self.size)
            for x, cell in zip(at, row):
                self.c.drawString(self.x + x, self.y, cell)
        self.y -= 6

    def strip(self, y, height, grey):
        self.c.setFillGray(grey)
        self.c.rect(self.x - 2, y, self.width + 4, height, stroke=0, fill=1)
        self.c.setFillGray(0)

    def sidebar(self, title, paras):
        self.y -= 14
        was, self.size, self.band, self.indent = (self.size, self.band, self.indent), self.size - 0.5, True, 12
        self.words([(title, BOLD)], size=self.size + 1.5, keep=3)
        for t in paras:
            if t.startswith("- "):
                self.words([("\u2022 " + t[2:], SANS)])
            else:
                self.words([(t, SANS)], first=0 if t is paras[0] else 12)
        self.size, self.band, self.indent = was
        self.y -= 14

    def read_aloud(self, text):
        self.room(len(text) / 4)
        self.y -= 12
        self.strip(self.y, 0.7, 0)
        self.y -= 6
        self.words([(text, SANS)], size=self.size - 0.5, lead=1.5)
        self.y -= 10
        self.strip(self.y, 0.7, 0)
        self.y -= 12

    def done(self):
        self.c.save()
        return self.buf.getvalue()


# --------------------------------------------------------------------------
# words
# --------------------------------------------------------------------------

WHO = ["a creature within thirty feet", "one ally you can see", "every foe beside you", "the target of the blow", "a willing companion"]
DOES = ["loses its footing until the end of its next turn", "takes an extra 1d6 fire damage", "gains temporary hit points equal to your proficiency bonus",
        "cannot take reactions before your next turn", "has advantage on the next saving throw it makes"]
WHEN = ["Whenever you strike true", "Once on each of your turns", "As a bonus action", "While you are not incapacitated", "When the lantern burns low"]
ALSO = ["You can do so a number of times equal to your proficiency bonus, and you regain all uses when you finish a long rest.",
        "The embers remember the mountain, and those who carry them seldom sleep without dreaming of smoke.",
        "If the creature is larger than you, it has advantage on the saving throw against this effect.",
        "This benefit lasts for one minute, or until you dismiss it without using an action."]


def prose(rand, n=2):
    return " ".join(f"{rand.choice(WHEN)}, {rand.choice(WHO)} {rand.choice(DOES)}. {rand.choice(ALSO)}" for _ in range(n))


def subclass(name, cls, titles, seed=3, start="At {}, you learn something new.", paras=2, bullets=()):
    """{name, class, lede, features: [(title, level, [paragraphs])]}"""
    rand = random.Random(seed)
    feats = []
    for i, (title, level) in enumerate(titles):
        text = [f"{start.format(nth(level) + ' level')} {prose(rand, 1)}" if start else prose(rand, 1)]
        text += [prose(rand, 1) for _ in range(paras - 1)]
        if i in bullets:
            text += ["You choose one of these:", "- " + prose(rand, 1), "- The air grows warm and still around you."]
        feats.append((title, level, text))
    return {"name": name, "class": cls, "lede": [f"Those who follow this road guard the high passes. {prose(rand, 1)}"], "features": feats}


def nth(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# --------------------------------------------------------------------------
# the shapes
# --------------------------------------------------------------------------


def set_out(p, sub, title=20, feat=13, mark=None, title_text=None, feat_text=None, caps=False, eyebrow=None, font=BOLD, drop=False):
    p.head(title_text or sub["name"], title, font, small_caps=caps)
    if eyebrow:
        p.words([(eyebrow, ITALIC)])
        p.y -= 4
    for i, t in enumerate(sub["lede"]):
        if drop and i == 0:
            p.c.setFont(BOLD, 34)
            p.c.drawString(p.x, p.y - 26, t[0])
            w = stringWidth(t[0], BOLD, 34) + 2
            cut = 0
            words = t[1:].split(" ")
            for _ in range(2):              # two lines beside the great letter
                line = ""
                while cut < len(words) and stringWidth(line + words[cut] + " ", p.font, p.size) < p.width - w:
                    line += words[cut] + " "
                    cut += 1
                p.y -= p.size * 1.2
                p.c.setFont(p.font, p.size)
                p.c.drawString(p.x + w, p.y, line.rstrip())
            p.words([(" ".join(words[cut:]), p.font)])
            p.y -= 4
        else:
            p.para(t)
    for name, level, text in sub["features"]:
        p.head(feat_text(name, level) if feat_text else name, feat, font, small_caps=caps)
        if mark:
            p.words([(mark(level), ITALIC)])
            p.y -= 3
        for t in text:
            p.para(t)


def homebrewery():
    s = subclass("Ash Warden", "ranger", [("Cinder Mark", 3), ("Warden Magic", 3), ("Smoke Walk", 7), ("Hearth Ward", 11), ("Rekindle", 15)], start="", bullets=(2,))
    p = Press(cols=2, size=9, footer="PART 1 | ASH WARDEN     #", hyphens=True, title="Ash Warden")
    set_out(p, s, 22, 12, lambda n: f"{nth(n)}-level Ash Warden feature", eyebrow="Ranger Archetype", drop=True)
    return p.done(), [s]


def two_pages():
    s = subclass("Oath of the Lantern", "paladin", [("Oath Spells", 3), ("Channel Divinity", 3), ("Aura of Embers", 7), ("Unsleeping Watch", 15), ("Lantern Bearer", 20)], paras=4, bullets=(1, 4))
    p = Press(cols=2, size=10, header="The Lantern Orders", footer="#", hyphens=True, indent=9)
    p.head("Oath of the Lantern", 24, wide=True)
    set_out(p, {**s, "name": "Sacred Oath"}, 15, 13)
    return p.done(), [s]


def word_like():
    s = subclass("Path of the Avalanche", "barbarian", [("Falling Stone", 3), ("Snow Blind", 6), ("Deep Root", 10), ("Landslide", 14)], start="Starting at {}, your body hardens.")
    p = Press(size=11, edge=72, font=SANS)
    set_out(p, s, 16, 13, title_text="Barbarian Subclass: Path of the Avalanche", font=SANS_BOLD)
    return p.done(), [s]


def all_alike():
    s = subclass("Circle of the Tides", "druid", [("Salt Spells", 2), ("Undertow", 2), ("Moon Pull", 6), ("Brine Skin", 10), ("High Water", 14)])
    p = Press(size=11, edge=72, font=SANS)
    set_out(p, s, 11, 11, font=SANS_BOLD)
    return p.done(), [s]


def new_rules():
    s = subclass("Warrior of the Still Pond", "monk", [("Mirror Stance", 3), ("Ripple Step", 6), ("Clear Water", 11), ("Drowned Moon", 17)], start="")
    p = Press(cols=2, size=9)
    set_out(p, s, 18, 11, title_text="WARRIOR OF THE STILL POND (MONK)", feat_text=lambda t, n: f"LEVEL {n}: {t.upper()}")
    return p.done(), [s]


def run_in():
    s = subclass("Tomb Robber", "rogue", [("Dust Hands", 3), ("Trap Sense", 9), ("Grave Luck", 13), ("Last Laugh", 17)], paras=1, start="At {}, you learn a trick.")
    p = Press(size=11, edge=72)
    p.head("Tomb Robber", 18)
    p.words([("Roguish Archetype", ITALIC)])
    p.y -= 4
    p.para(s["lede"][0])
    for name, _, text in s["features"]:
        p.words([(name + ".", BOTH), (text[0], BODY)])
        p.y -= 5
    return p.done(), [s]


def three_in_one():
    subs = [subclass("College of Echoes", "bard", [("Second Voice", 3), ("Long Hall", 6), ("Silence After", 14)], seed=5),
            subclass("Domain of Thresholds", "cleric", [("Door Ward", 1), ("Channel Divinity: Closed Gate", 2), ("Keyholder", 6), ("Divine Strike", 8), ("Open House", 17)], seed=6),
            subclass("School of Small Hours", "wizard", [("Night Savant", 2), ("Candle Trick", 6), ("Hourglass", 10), ("No Tomorrow", 14)], seed=7)]
    p = Press(cols=2, size=9, footer="#", hyphens=True)
    p.head("Three New Subclasses", 26, wide=True)
    for s, over in zip(subs, ("Bard", "Cleric", "Wizard")):
        p.head(over, 20)
        set_out(p, s, 16, 12)
    return p.done(), subs


def by_table():
    s = subclass("Glass Knight", "fighter", [("Clear Edge", 3), ("Splinter", 7), ("Prism Guard", 10), ("Shatterpoint", 15), ("Flawless", 18)], start="")
    p = Press(cols=2, size=10)
    p.head("Glass Knight", 20)
    p.words([("Fighter Martial Archetype", ITALIC)])
    p.y -= 4
    p.para(s["lede"][0])
    p.head("Glass Knight Features", 12)
    p.table([("Fighter Level", "Feature"), *[(nth(n), t) for t, n, _ in s["features"]]], at=(0, 90))
    for name, _, text in s["features"]:
        p.head(name, 12)
        for t in text:
            p.para(t)
    return p.done(), [s]


def one_type():
    s = subclass("Way of the Open Road", "monk", [("Dusty Feet", 3), ("Milestone", 6), ("Far Horizon", 11), ("Journey's End", 17)])
    p = Press(size=10, edge=60, font="Courier")
    set_out(p, s, 10, 10, font="Courier")
    return p.done(), [s]


def machine_read():
    """A scanned page with a program's reading behind it, and that program's faults."""
    s = subclass("Path of the Hollow Drum", "barbarian", [("Skin and Sinew", 3), ("Thunder Within", 3), ("Quick Tempo", 6), ("Last Beat", 10), ("Long Echo", 14)], bullets=(1, 2))
    for _, level, text in s["features"]:
        text[0] = text[0].replace(f"{nth(level)} level,", f"{nth(level)} leveL").replace("At ", "Starting at ", 1)
    s["features"][3][2][1] = "When a blow would reduce you to O hit points (but not kill you outright} you drop to 1 instead."
    s["features"][1][2][1] += " The damage becomes 1 d6 at 5th leveL and 1d8 at 17th level"
    p = Press(cols=2, size=10, edge=48, indent=9, producer="Adobe Acrobat (64-bit) 25 Paper Capture Plug-in", title="Drums: Path of the Hollow Drum (Barbarian)(v1.0)")
    grey = _picture((40, 50))
    p.c.drawImage(grey, 0, 0, 612, 792)
    p.c.drawImage(grey, 320, 0, 292, 330)
    set_out(p, s, 13, 11.5, title_text="Barbarian: Path of the Hollow Drum", caps=True)
    p.c.setFont(BODY, 8)
    p.c.drawString(56, 31, "ART CRLDIT: 'Drums at Niqht ~egu1ar \u2022 oy S-ome Body")
    p.c.drawString(56, 12, "BY NOBODY AT ALL Ge1 More At exampl'e")
    clean = []
    for t, n, text in s["features"]:
        clean.append((t, n, [x.replace("leveL", "level,").replace("to O hit", "to 0 hit").replace("}", ")").replace("1 d6", "1d6") for x in text]))
    return p.done(), [{**s, "features": clean, "version": "1.0", "ocr": True}]


def level_at_the_side():
    s = subclass("The Pale Lighthouse", "warlock", [("Beam", 1), ("Fog Bell", 6), ("Keeper's Stair", 10), ("Wreckers' Night", 14)], start="")
    p = Press(size=11, edge=72)
    p.head("The Pale Lighthouse", 20)
    p.words([("Otherworldly Patron", ITALIC)])
    p.y -= 4
    p.para(s["lede"][0])
    for name, level, text in s["features"]:
        p.head(f"{name} ({nth(level)} Level)", 13)
        for t in text:
            p.para(t)
    return p.done(), [s]


def raised_letters():
    """"3rd" with a raised "rd", fi and fl as one letter each, titles in small capitals."""
    s = subclass("Storm Tongue", "sorcerer", [("First Flash", 1), ("Fire and Flood", 6), ("Gale Sight", 14), ("Final Thunder", 18)], start="", paras=2)
    p = Press(cols=2, size=10)
    p.head("Storm Tongue", 22, small_caps=True)
    p.words([("Sorcerous Origin", ITALIC)])
    p.y -= 4
    p.para(s["lede"][0])
    for name, level, text in s["features"]:
        p.head(name, 14, small_caps=True)
        p.room(14)
        p.y -= 12
        at = p.x
        for text_, size, up in ((str(level), 10, 0), (nth(level)[-2:], 6, 3.5), ("-level Storm Tongue feature", 10, 0)):
            p.c.setFont(ITALIC, size)
            p.c.drawString(at, p.y + up, text_)
            at += stringWidth(text_, ITALIC, size)
        p.y -= 3
        for t in text:
            p.para(t)
    return p.done(), [s]


def landscape():
    s = subclass("Order of the Paper Crane", "artificer", [("Tools of the Fold", 3), ("Crane Flight", 5), ("Thousandfold", 9), ("Wishing Hour", 15)], seed=9, paras=3)
    p = Press(cols=3, size=9, page=(842, 595), edge=40, footer="page #")
    set_out(p, s, 20, 12, title_text="Order of the Paper Crane, an Artificer Specialist")
    return p.done(), [s]


GUARD = {"name": "Mirelle Voss, Lantern Guard", "type": "Medium humanoid (human), lawful neutral", "ac": "16 (chain shirt, shield)", "hp": "39 (6d8 + 12)", "speed": "30 ft.",
         "scores": (14, 12, 15, 10, 13, 11), "fields": [("Saving Throws", "Con +4, Wis +3"), ("Skills", "Perception +3"), ("Senses", "passive Perception 13"), ("Languages", "Common")],
         "cr": "2 (450 XP)", "traits": [("Steady", "The guard has advantage on saving throws against being frightened.")],
         "actions": [("Multiattack", "The guard makes two halberd attacks."), ("Halberd", "Melee Weapon Attack: +4 to hit, reach 10 ft., one target. Hit: 7 (1d10 + 2) slashing damage.")],
         "reactions": [("Turn Aside", "The guard adds 2 to its AC against one melee attack that would hit it.")]}
CROW = {"name": "Soot Crow", "type": "Tiny beast, unaligned", "ac": "13", "hp": "3 (2d4 \u2212 2)", "speed": "10 ft., fly 50 ft.", "scores": (2, 16, 8, 3, 12, 6),
        "fields": [("Senses", "passive Perception 11"), ("Languages", "\u2014")], "cr": "1/8 (25 XP)", "traits": [], "actions": [("Peck", "Melee Weapon Attack: +5 to hit, reach 5 ft., one target. Hit: 1 piercing damage.")], "reactions": []}
MILLER = {"name": "The Miller Who Was", "type": "Large undead, chaotic evil", "ac": "17 (natural armor)", "hp": "142 (15d10 + 60)", "speed": "40 ft.", "scores": (20, 9, 18, 13, 14, 16),
          "fields": [("Saving Throws", "Str +9, Con +8"), ("Damage Resistances", "cold, necrotic; bludgeoning, piercing, and slashing from nonmagical weapons"), ("Condition Immunities", "charmed, exhaustion, frightened"),
                     ("Senses", "darkvision 60 ft., passive Perception 12"), ("Languages", "the languages it knew in life")], "cr": "10 (5,900 XP)",
          "traits": [("Dust to Dust", "Any creature that ends its turn within 10 feet of the miller must succeed on a DC 16 Constitution saving throw or be poisoned until the end of its next turn."),
                     ("Spellcasting", "The miller is a 5th-level spellcaster (spell save DC 15). It has the following spells prepared:\nCantrips (at will): chill touch, light\n1st level (4 slots): fog cloud, shield\n2nd level (3 slots): gust of wind")],
          "actions": [("Grindstone (Recharge 5\u20136)", "Each creature in a 30-foot line must make a DC 16 Dexterity saving throw, taking 27 (6d8) bludgeoning damage on a failed save."),
                      ("Slam", "Melee Weapon Attack: +9 to hit, reach 10 ft., one target. Hit: 16 (2d10 + 5) bludgeoning damage.")], "reactions": [],
          "lead": "The miller can take 3 legendary actions, choosing from the options below. Only one can be used at a time and only at the end of another creature's turn.",
          "legendary": [("Creak", "The miller moves up to half its speed."), ("Slam (Costs 2 Actions)", "The miller makes one slam attack.")]}


def stat_block(p, m):
    p.y -= 26
    p.words([(m["name"], BOLD)], size=17, lead=1.12, keep=5)
    p.words([(m["type"], ITALIC)], size=8, lead=1.6)
    p.y -= 8
    line = lambda label, text: p.words([(label, SANS_BOLD), (text, SANS)], size=8.5)    # noqa: E731
    line("Armor Class", m["ac"])
    line("Hit Points", m["hp"])
    line("Speed", m["speed"])
    p.y -= 8
    p.room(30)
    for row in range(2):
        p.y -= 11
        p.c.setFont(SANS_BOLD if row == 0 else SANS, 8.5)
        for i, n in enumerate(m["scores"]):
            text = ("STR", "DEX", "CON", "INT", "WIS", "CHA")[i] if row == 0 else f"{n} ({(n - 10) // 2:+d})".replace("-", "\u2212")
            p.c.drawCentredString(p.x + 20 + i * 38, p.y, text)
    p.y -= 8
    for label, text in [*m["fields"], ("Challenge", m["cr"])]:
        line(label, text)
    p.y -= 8
    for head, key in (("", "traits"), ("Actions", "actions"), ("Reactions", "reactions"), ("Legendary Actions", "legendary")):
        if not m.get(key):
            continue
        if head:
            p.y -= 6
            p.words([(head, BODY)], size=12, keep=3)
            p.y -= 4
        if key == "legendary":
            p.words([(m["lead"], SANS)], size=8.5)
            p.y -= 5
        for name, text in m[key]:
            for i, part in enumerate(text.split("\n")):
                p.words([(name + ".", SANS_BOLD), (part, SANS)] if i == 0 else [(part, SANS)], size=8.5)
            p.y -= 6


BUYER = "Nobody Atall (Order #40404040)"


def adventure_book():
    """An adventure the way a publisher sets it, sold by a shop that stamps every page."""
    from reportlab.lib.pdfencrypt import StandardEncryption    # noqa: PLC0415
    rand = random.Random(8)
    p = Press(cols=2, size=9, indent=8, password=StandardEncryption("", ownerPassword="shop", canModify=0))
    want = []

    def furnish(p=p):
        w, _ = p.page
        p.c.setFillGray(0.5)
        p.c.setFont(SANS, 6)
        p.c.drawString(5, 5, BUYER)
        p.c.setFillGray(0)
        if p.number > 1:
            p.c.setFont(BODY, 12)
            p.c.drawRightString(w - 58, 44, "The Mill at Low Water")
            p.c.setFont(BODY, 10)
            p.c.drawString(134, 32, "Not for resale. Permission granted to print this page for personal use only.")
            p.c.drawRightString(w - 58, 32, str(p.number))
    p.furnish = furnish
    furnish()

    def part(title, size, depth, *things, front=False, printed=None):
        """Draw a section and note what should be read of it."""
        lines = printed or [title]
        p.room(size * 1.2 * len(lines) + 40)
        p.y -= 12 if p.y < p.top else 0
        for text in lines:
            p.y -= size * 1.1
            p.c.setFont(BODY, size)
            p.c.drawString(p.x, p.y, text)
        p.y -= 4
        parts = []
        for kind, *what in things:
            if kind == "text":
                for t in what[0]:
                    p.para(t, after=0)
                text = "\n\n".join(flat_words(t) for t in what[0])
                if parts and parts[-1][0] == "text":
                    parts[-1] = ("text", parts[-1][1] + "\n\n" + text)
                else:
                    parts.append(("text", text))
            elif kind == "read":
                p.read_aloud(what[0])
                parts.append(("read", what[0]))
            elif kind == "sidebar":
                p.sidebar(*what)
                parts.append(("sidebar", what[0], "\n\n".join(what[1])))
            elif kind == "table":
                if what[0]:
                    p.y -= 6
                    p.words([(what[0], BOLD)], size=10, keep=4)
                p.table(what[1], at=(0, 150))
                parts.append(("table", what[0], what[1]))
        want.append((title, depth, front, parts))

    def say(n=2):
        return prose(rand, n)

    # The cover.
    p.c.setFont(BODY, 36)
    p.c.drawCentredString(306, 480, "The Mill at Low Water")
    p.c.setFont(BODY, 9)
    p.c.drawString(54, 455, "The river has stopped, and something still turns the stones. An adventure for 5th-10th level characters.")
    p.c.setFont(BOLD, 11)
    p.c.drawString(54, 400, "Credits")
    p.c.setFont(BODY, 8.5)
    p.c.drawString(54, 385, "Adventure Design: Nobody Atall")
    p.c.drawString(54, 120, "\u00a9 The Press of Nowhere. All rights reserved.")
    p.next_page()

    part("Introduction", 20, 0, ("text", ["Welcome to this adventure. " + say(1), say(3)]), front=True)
    part("Adjusting the Adventure for the Table", 20, 0, ("text", [say(2), "- Add up the levels of all the heroes", "- Divide by the number of heroes"]),
         ("table", "Party Strength", [["Party", "Strength"], ["3-4 heroes", "Weak"], ["5 heroes", "Average"], ["6-7 heroes", "Strong"]]),
         front=True, printed=["Adjusting the Adventure", "for the Table"])
    part("Downtime", 15, 1, ("text", [say(3)]), ("sidebar", "Priests Among the Heroes", [say(1), say(1)]), front=True)
    part("Adventure Background", 20, 0, ("text", [say(3), say(2)]))
    part("The Dry River", 15, 1, ("text", [say(3), say(3)]), ("sidebar", "Playing the Reeve", [say(2), say(1)]))
    part("Adventure Hook", 20, 0, ("text", [say(2)]), ("read", "\"You came,\" says the reeve, and shuts the door behind you. " + say(1)), ("text", [say(3)]))
    p.next_page()
    part("Part 1: The Road by the Empty River", 24, 0, ("text", [say(2)]), printed=["Part 1: The Road", "by the Empty River"])
    part("At the Weir", 15, 1, ("text", [say(2)]), ("read", "You see a wheel that turns with no water under it. " + say(1)), ("text", [say(3), say(3), say(3)]),
         ("sidebar", "Adjusting the Fight", ["These changes are not cumulative.", "- Weak party: take away one soot crow", "- Strong party: add a lantern guard"]))
    part("Treasure", 12, 2, ("text", ["A search finds a single emerald worth 200 gp."]))
    p.next_page()
    part("Part 2: Under the Stones", 24, 0, ("text", [say(2)]))
    part("1. The Grain Loft", 15, 1, ("text", [say(3), say(4), say(3)]), ("read", "Dust hangs in the air before you, and does not fall. " + say(1)), ("text", [say(3)]))
    part("Developments", 12, 2, ("text", [say(4), say(3)]))
    part("2. The Wheel Pit", 15, 1, ("text", [say(4), say(4), say(3)]))
    part("Developments", 12, 2, ("text", [say(3)]))
    p.next_page()
    part("Rewards", 20, 0, ("text", [say(1)]))
    part("Combat Awards", 12, 1, ("table", "", [["Name of Foe", "XP per Foe"], ["Soot crow", "25"], ["Lantern guard", "450"], ["The miller", "5,900"]]), ("text", [say(1)]))
    part("Coat of Still Water", 12, 1)
    p.words([("Wondrous item, rare (requires attunement)", ITALIC)])
    coat = "While you wear this coat, you can stand on any water that does not move. " + say(1)
    p.words([(coat, BODY)])
    want[-1][3].append(("item", "Coat of Still Water", coat))
    p.next_page()
    part("Appendix: Creatures", 24, 0)
    want[-1][3].extend(("monster", m["name"]) for m in (GUARD, CROW, MILLER))
    for m in (GUARD, CROW, MILLER):
        stat_block(p, m)
    for title in ("Map 1: The Weir", "Map 2: Under the Stones"):
        p.next_page()
        part(title, 20, 0)
        want[-1][3].append(("map", title))
        for i in range(12):
            p.c.circle(200 + 10 * i, 300, 40)
    return p.done(), want


def flat_words(text):
    return " ".join(text.split())


BOOK = [("Conclave of Kites", "ranger", (3, 7, 11, 15)), ("Oath of Salt", "paladin", (3, 7, 15, 20)), ("Path of Bells", "barbarian", (3, 6, 10, 14)),
        ("College of Chalk", "bard", (3, 6, 14)), ("Circle of Moths", "druid", (2, 6, 10, 14)), ("Way of the Loom", "monk", (3, 6, 11, 17))]
PARTS = ["Silver", "Copper", "Winter", "Harvest", "Quiet"]
THINGS = ["Thread", "Bargain", "Footing", "Harbour", "Crown"]


def big_book(pages=60):
    rand = random.Random(11)
    subs = [subclass(n, c, [(f"{PARTS[i]} {THINGS[(i + k) % 5]}", lv) for i, lv in enumerate(levels)], seed=20 + k, paras=4)
            for k, (n, c, levels) in enumerate(BOOK)]
    p = Press(cols=2, size=9, header="The Atlas of Nowhere", footer="#", hyphens=True, indent=8)
    p.head("Contents", 20)
    for i in range(20):
        p.words([(f"Chapter {i + 1} The Road {'.' * 30} {i * 3 + 2}", BODY)])
    p.next_page()
    chapter = 0
    while p.number <= pages:
        chapter += 1
        p.head(f"Chapter {chapter}: The Road Goes On", 24, wide=True)
        for part in range(3):
            p.head(f"{PARTS[(chapter + part) % 5]} Country", 14)
            for _ in range(5):
                p.para(prose(rand, 3))
        if chapter % 2 and subs[chapter // 2:]:
            p.next_page()
            set_out(p, subs[chapter // 2], 18, 12)
        p.next_page()
        if p.number == 9 or p.number == 10:
            p.head("Ember Lash", 12)
            for t in ("2nd-level evocation", "Casting Time: 1 action", "Range: 60 feet", "Components: V, S", "Duration: Instantaneous"):
                p.words([(t, BODY)])
            p.para(prose(rand, 1))
            p.next_page()
    return p.done(), subs


# --------------------------------------------------------------------------
# what is no subclass
# --------------------------------------------------------------------------


def _picture(size=(20, 26)):
    from PIL import Image                       # noqa: PLC0415  (reportlab brings it)
    im = Image.new("L", size, 200)
    im.putpixel((3, 3), 20)
    out = io.BytesIO()
    im.save(out, "PNG")
    out.seek(0)
    return ImageReader(out)


def scan(pages=2):
    p = Press()
    for i in range(pages):
        p.c.drawImage(_picture(), 0, 0, 612, 792)
        if i + 1 < pages:
            p.c.showPage()
    return p.done()


def adventure():
    rand = random.Random(2)
    p = Press(cols=2, size=10, title="The Mill")
    p.head("The Mill at Dusk", 24, wide=True)
    p.para("An adventure for four characters of 3rd level. They should reach 5th level by the end.")
    for t in ("The Road", "The Yard", "The Wheel", "The Cellar"):
        p.head(t, 14)
        p.para("The miller waits here and will not say why. " + prose(rand, 3))
    return p.done()


def locked():
    from reportlab.lib.pdfencrypt import StandardEncryption    # noqa: PLC0415
    p = Press(password=StandardEncryption("secret", ownerPassword="other"))
    p.para("Nobody may read this.")
    return p.done()


# --------------------------------------------------------------------------
# what asks too much
# --------------------------------------------------------------------------


def _raw(objects):
    """A PDF of these objects, the first one the catalog."""
    out, at = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, start=1):
        at.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    table = b"".join(b"%010d 00000 n \n" % x for x in at)
    return (out + b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1) + table
            + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, len(out)))


def _stream(extra, data):
    return b"<< %s /Length %d >>\nstream\n" % (extra, len(data)) + data + b"\nendstream"


PAGE = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F 5 0 R >> /XObject << /X 6 0 R >> >> >>"]
FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"


def endless(deep=12):
    """A drawing that draws ten drawings, each of which draws ten: 10^12 in 3 KB."""
    forms = [_stream(b"/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F 5 0 R >> /XObject << /X %d 0 R >> >>" % (7 + i),
                     b"/X Do\n" * 10) for i in range(deep)]
    last = _stream(b"/Type /XObject /Subtype /Form /BBox [0 0 612 792] /Resources << /Font << /F 5 0 R >> >>", b"BT /F 9 Tf 72 700 Td (again) Tj ET")
    return _raw([*PAGE, _stream(b"", b"/X Do\n" * 10), FONT, *forms, last])


def swollen(megabytes=400):
    """Some hundred kilobytes that unpack to all this."""
    pack = zlib.compressobj(9)
    data = b"".join(pack.compress(b" " * (1 << 20)) for _ in range(megabytes)) + pack.flush()
    return _raw([*PAGE, _stream(b"/Filter /FlateDecode", data), FONT, _stream(b"/Type /XObject /Subtype /Form /BBox [0 0 1 1]", b"")])


# --------------------------------------------------------------------------
# a book of whole classes
# --------------------------------------------------------------------------


def private_font():
    """A title font that keeps its "A" at U+F041, as some small-capitals fonts do."""
    from reportlab.pdfbase import pdfmetrics                  # noqa: PLC0415
    from reportlab.pdfbase.ttfonts import TTFont              # noqa: PLC0415
    if "PrivateCaps" not in pdfmetrics.getRegisteredFontNames():
        font = TTFont("PrivateCaps", "VeraBd.ttf")
        for n in range(0x21, 0x100):
            if n in font.face.charToGlyph:
                font.face.charToGlyph[0xF000 + n] = font.face.charToGlyph[n]
                font.face.charWidths[0xF000 + n] = font.face.charWidths[n]
        pdfmetrics.registerFont(font)
    return "PrivateCaps"


def privately(text):
    return "".join(ch if ch == " " else chr(0xF000 + ord(ch)) for ch in text)


class ClassPress(Press):
    """Titles in private codes with a shadow, a picture of paper under each page, as a browser prints it."""

    def __init__(self, plain=False, paper=False, **more):
        self.plain, self.paper, self.titles = plain, _picture((60, 80)) if paper else None, []
        super().__init__(cols=2, size=9, title="The Book of Small Trades", producer="Skia/PDF m1" if paper else None, **more)

    def furnish(self):
        if self.paper:
            self.c.drawImage(self.paper, -40, -20, self.page[0] + 90, self.page[1] + 60)
        super().furnish()

    def head(self, text, size=14, font=BOLD, wide=False, depth=None, **more):
        self.room(size * 1.3 + 48)
        if not self.plain:
            font, text = private_font(), privately(text)
        if wide:
            super().head(text, size, font, wide=True)
        else:
            self.y -= 8 if self.y < self.top else 0
            at = self.y - size * 1.1
            assert stringWidth(text, font, size) < self.width, text
            for dx, dy in ((0, 0),) if self.plain else ((0.7, -0.7), (0, 0)):
                self.c.setFont(font, size)
                self.c.drawString(self.x + dx, at + dy, text)
            self.y = at - 2

    def wide_table(self, rows, at):
        """Over both columns, each second row on a strip."""
        for i, row in enumerate(rows):
            self.y -= 14
            if i % 2:
                self.c.setFillGray(0.88)
                self.c.rect(self.edge - 4, self.y - 4, self.page[0] - 2 * self.edge + 8, 14, stroke=0, fill=1)
                self.c.setFillGray(0)
            self.c.setFont(SANS_BOLD if i == 0 else SANS, 9)
            for x, cell in zip(at, row):
                self.c.drawString(self.edge + x, self.y, cell)
        self.top = self.y = self.y - 14


# (class, the title over its subclasses, their levels, whether their names are as large as their features,
#  [(subclass, [features])], (the list after them, its entries))
TRADES = [
    ("Monk", "Monastic Traditions", (3, 6, 11, 17), False,
     [("Way of the Loom", ["Threaded Step", "Warp and Weft", "Knot of Breath", "Whole Cloth"]),
      ("The Quiet Mill", ["Turning Stone", "Grist", "Low Water", "Flour in the Air"]),
      ("Way of Tin", ["Dented Guard", "Ring True", "Solder", "Bright Edge"])], None),
    ("Tinker", "Tinker Guilds", (3, 5, 9, 15), True,
     [("Clockhand", ["Wound Spring", "Second Tick", "Escapement", "Noon"]),
      ("Glass Eater", ["Tempered Tongue", "Lens of Ash", "Shatterproof", "Clear Heart"]),
      ("Order of Bellows", ["First Breath", "Coal Song", "Hot Draught", "White Heat"])],
     ("Tinker Gadgets", ["Pocket Ladder", "Singing Kettle", "Folding Lamp", "Polite Trap"])),
    ("Tide Caller", "Tide Paths", (1, 6, 10, 14), False,
     [("Ebb", ["Drawn Back", "Bare Sand", "Far Horizon", "Nothing Left"]),
      ("Flood", ["Rising Damp", "Over the Wall", "Undertow", "The Whole Sea"])],
     ("Tide Murmurs", ["Salt Whisper", "Gull Speech", "Barnacle Grip"])),
]
FEAT_NAMES = ["Early Riser", "Good Boots", "Loud Whistle"]
CLOCKWORK_HEN = {"name": "Clockwork Hen", "type": "Tiny construct, unaligned", "ac": "13 (brass)", "hp": "7 (2d4 + 2)", "speed": "20 ft.", "scores": (4, 14, 12, 3, 10, 5),
                 "fields": [("Senses", "passive Perception 10"), ("Languages", "none")], "cr": "0 (10 XP)",
                 "traits": [("Ticking", "Whoever stands beside the hen hears it.")], "actions": [("Peck", "Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 1 piercing damage.")]}


def whole_classes(contents=False, outline=False, plain=False, paper=False, hen=False, leave_out=(), wrong=()):
    """(pdf, {subclasses, options, feats}). Two of the three classes no other book has.
    `contents` prints a page of them, `outline` puts it into the PDF. `leave_out` are names
    the contents do not have, and `wrong` are lines of it for things that are not there."""
    pages, p_lines = {}, []
    for _ in range(3):                                        # until the numbers in the contents are the pages they stand on
        p = ClassPress(plain=plain, paper=paper, footer="Small Trades     #", seed=4)
        rand, want, options, marks = random.Random(5), [], [], []

        def mark(title, depth):
            pages[title] = p.number
            marks.append((title, p.number, depth))
            if outline and title not in leave_out:
                key = f"k{len(marks)}"
                p.c.bookmarkPage(key)
                p.c.addOutlineEntry(title, key, depth, 0)

        p.head("The Book of Small Trades", 30, wide=True)
        p.next_page()
        if contents:
            p.head("Contents", 22)
            for title, depth in p_lines:
                if title in leave_out:
                    continue
                p.room(16)
                p.y -= 13
                font, x = (SANS_BOLD, 0) if depth == 0 else (SANS, 10)
                p.c.setFont(font, 9)
                p.c.drawString(p.x + x, p.y, title)
                p.c.drawRightString(p.x + p.width, p.y, str(pages.get(title, 9)))
                at = p.x + x + stringWidth(title, font, 9) + 4
                p.c.drawString(at, p.y, "." * int((p.x + p.width - 18 - at) / stringWidth(".", font, 9)))
            p.next_page()
        for name, over, levels, same, subs, extra in TRADES:
            p.head(name if name == "Monk" else f"The {name}", 26, wide=True)
            mark(name, 0)
            own = [("Steady Hands", 1), (f"{name.split()[0]} Magic", 2), ("Second Wind of Work", 7), ("Master's Mark", 20)]
            rows = [("Level", "Bonus", "Features", "Coins", "Marks", "Tools")]
            for n in range(1, 21):
                has = [t for t, lv in own if lv == n] + ([over[:-1] + (" feature" if n > levels[0] else "")] if n in levels else [])
                rows.append((nth(n), f"+{2 + (n - 1) // 4}", ", ".join(has) or "\u2014", str(n), str(n // 2), str(1 + n // 5)))
            p.wide_table(rows, (0, 50, 100, 330, 390, 450))
            p.head(f"Creating a {name}", 14)
            p.para(prose(rand, 1))
            p.head("Class Features", 19)
            p.head("Hit Points", 14)
            p.para(f"Hit Dice: 1d8 per {name.lower()} level")
            p.para("Hit Points at 1st Level: 8 + your Constitution modifier")
            p.head("Proficiencies", 14)
            p.para("Saving Throws: Wisdom, Charisma")
            p.para("Skills: Choose two from Insight, Medicine, and Survival")
            for title, lv in own:
                p.head(title, 14)
                p.para(f"At {nth(lv)} level, you learn something of the trade. {prose(rand, 1)}")
            p.head(over, 14)
            p.para(f"At {nth(levels[0])} level, you choose one of these. Your choice grants you features at {nth(levels[0])} level, and again at "
                   f"{nth(levels[1])}, {nth(levels[2])}, and {nth(levels[3])} level.")
            p.next_page()
            p.head(over, 19)
            p.para(f"Each of these is a way to live by the work of one's hands. {prose(rand, 1)}")
            for k, (title, feats) in enumerate(subs):
                sub = subclass(title, name.lower(), list(zip(feats, levels)), seed=40 + len(want), bullets=(1,))
                p.head(title, 14)
                mark(title, 1)
                for t in sub["lede"]:
                    p.para(t)
                for i, (feat, _, text) in enumerate(sub["features"]):
                    p.head(feat, 14 if same else 12)
                    for t in text:
                        p.para(t)
                if hen and title == "Clockhand":
                    stat_block(p, CLOCKWORK_HEN)
                want.append(sub)
            if extra:
                p.head(extra[0], 19)
                mark(extra[0], 1)
                p.para("Each time you may take one of these.")
                for title in extra[1]:
                    p.head(title, 12)
                    text = prose(rand, 1)
                    p.para(text)
                    options.append((title, name.lower(), text))
            p.next_page()
        p.head("Feats", 26, wide=True)
        mark("Feats", 0)
        feats = []
        for title in FEAT_NAMES:
            p.head(title, 12)
            text = prose(rand, 1)
            p.para(text)
            feats.append((title, text))
        p_lines = [(t, d) for t, _, d in marks]
        for title, under in wrong:
            p_lines.insert(next(i for i, (t, _) in enumerate(p_lines) if t == under) + 1, (title, 1))
        if not contents:
            break
    return p.done(), {"subclasses": want, "options": options, "feats": feats, "pages": pages}


def new_classes(same=False, one=False, at_end=False):
    """(pdf, [(subclass, class, features)]) of whole classes in the words of the 2024 rules: "Core Weaver Traits", "Level 3: ...".
    `same` prints a subclass's name as large as its features, `one` gives the last class one subclass and a fourth class
    none, and `at_end` puts all of them into a part of their own, far from their classes."""
    p, rand, want, late = ClassPress(plain=True, footer="Small Trades   #", seed=4), random.Random(7), [], []
    trades = [("Weaver", [("Loom Walker", ["Threaded Step", "Warp", "Knot", "Cloth"]), ("Silk Circle", ["Fine Hand", "Cocoon", "Moth Wing", "Great Web"])]),
              ("Miller", [("Low Mill", ["Grist", "Stone", "Flour", "Wheel"]), ("High Mill", ["Sail", "Gust", "Creak", "Storm"])]),
              ("Smith", [("Bellows Order", ["Breath", "Coal", "Draught", "White Heat"]), ("Anvil Order", ["Ring", "Dent", "Edge", "Quench"])][:1 if one else 2])]
    at = {1: "Steady Hands", 2: "Quick Fingers", 3: "{} Subclass", 5: "Extra Attack", 6: "Subclass feature", 11: "Subclass feature", 17: "Subclass feature", 20: "Master"}

    def the_subclasses(name, subs):
        p.head(f"{name} Subclasses", 19)
        p.para(f"A {name} subclass is a specialization that grants you features at certain {name} levels.")
        for title, feats in subs:
            p.head(title, 14 if same else 17)
            p.para(f"Live by the work of the hands. {prose(rand, 1)}")
            for feat, lv in zip(feats, (3, 6, 11, 17)):
                p.head(f"Level {lv}: {feat}", 14 if same else 13)
                p.para(f"You learn a thing. {prose(rand, 2)}")
            want.append((title, name.lower(), feats))
        p.next_page()

    for name, subs in [*trades, *([("Cooper", [])] if one else [])]:
        p.head(name, 26, wide=True)
        p.para(prose(rand, 1))
        p.head(f"Core {name} Traits", 13)
        p.table([("Primary Ability", "Dexterity"), ("Hit Point Die", f"D8 per {name} level"), ("Saving Throws", "Dexterity and Wisdom"),
                 ("Skill Proficiencies", "Choose 2: Insight or Survival")], at=(0, 100))
        p.wide_table([("Level", "Proficiency Bonus", "Class Features", "Dice"),
                      *((str(n), f"+{2 + (n - 1) // 4}", at.get(n, "\u2014").format(name), str(n // 2)) for n in range(1, 21))], (0, 50, 150, 400))
        p.head(f"{name} Class Features", 19)
        p.para(f"As a {name}, you gain the following class features when you reach the specified levels.")
        for lv, title in at.items():
            if title != "Subclass feature":
                p.head(f"Level {lv}: {title.format(name)}", 14)
                p.para(f"You learn something of the trade. {prose(rand, 1)}")
        if at_end or not subs:
            late += [(name, subs)] if subs else []
            p.next_page()
        else:
            the_subclasses(name, subs)
    if late:
        p.head("Subclasses", 26, wide=True)
        for name, subs in late:
            the_subclasses(name, subs)
    return p.done(), want


def titles_at_the_head(vows=4):
    """The same title at the head of a column on many pages, and it is no running head."""
    p, want = Press(cols=2, size=9, footer="#"), []
    for k in range(vows):
        s = subclass(f"Oath of {PARTS[k]}", "paladin", [("Oath Spells", 3), ("Channel Divinity", 3), (f"{PARTS[k]} Shield", 7), (f"{PARTS[k]} End", 15)], seed=60 + k)
        first, rest = {**s, "features": s["features"][:1]}, s["features"][1:]
        set_out(p, first, 18, 13)
        p.next_col()
        for title, _, text in rest:
            p.head(title, 13)
            for t in text:
                p.para(t)
        p.next_page()
        want.append(s)
    p.head("The Road", 24)
    while p.number < 24:
        p.para(prose(p.rand, 2))
    return p.done(), want


def two_tables(cut=False):
    """A table whose short cells stand at the middle of a tall one, and words that run off the paper."""
    s = subclass("Path of the Ledger", "barbarian", [("Tally", 3), ("Double Entry", 6), ("Final Sum", 10)], paras=1)
    p = Press(size=10, footer="#")
    set_out(p, {**s, "features": s["features"][:1]}, 20, 13)
    p.y -= 12
    p.c.setFont(SANS_BOLD, 9)
    for x, t in ((0, "d4"), (60, "What the ledger says")):
        p.c.drawString(p.x + x, p.y, t)
    rows = [("1", ["You owe a debt to a mill that", "burned down before you were born."]), ("2", ["Nobody owes you anything."]), ("3", ["The sum is right, and the", "names beside it are not."])]
    p.c.setFont(SANS, 9)
    for n, lines in rows:
        p.y -= 16
        for i, t in enumerate(lines):
            p.c.drawString(p.x + 60, p.y - 11 * i, t)
        p.c.drawString(p.x, p.y - 5.5 * (len(lines) - 1), n)
        p.y -= 11 * (len(lines) - 1)
    p.y -= 14
    if cut:
        for i in range(4):
            p.c.drawString(604, 500 - 12 * i, "Lost words")
    for title, _, text in s["features"][1:]:
        p.head(title, 13)
        for t in text:
            p.para(t)
    return p.done(), s, [(n, " ".join(t)) for n, t in rows]


CASES = {f.__name__: f for f in (homebrewery, two_pages, word_like, all_alike, new_rules, run_in, three_in_one, by_table, one_type,
                                 machine_read, level_at_the_side, raised_letters, landscape, big_book)}
